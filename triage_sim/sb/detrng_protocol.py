"""Shared pieces of the deterministic-RNG battle protocol (PROVEN emulator-
independent; see memory/detrng-architecture.md):
  - the detRNG ROM patch (Random -> link-battle LCG, vblank DIV tick NOP'd)
  - randomize_rdiv redirected to hRandomAdd/hRandomSub (HRAM FFE1/FFE2)
  - per-segment volatile micro-state normalization (DIV/TIMA/IF/hBGMapThird)
Import and call install() before importing battle_x_as_crystal-based runners.
"""
import os

PATCHED_ROM = os.path.abspath("static_files/pokecrystal11_detrng.gbc")


def ensure_patched_rom():
    if os.path.exists(PATCHED_ROM):
        return PATCHED_ROM
    rom = bytearray(open("static_files/pokecrystal11.gbc", "rb").read())
    orig_random = bytes.fromhex("c5f00447f0e188e0e1f00447f0e298e0e2c1c9")
    assert rom[0x2f8c:0x2f8c+19] == orig_random, "Random:: bytes unexpected"
    lcg = bytes.fromhex("c5f0e2478787803ce0e22fe0e12fc1c9")
    rom[0x2f8c:0x2f8c+19] = lcg + b"\x00" * 3
    vbl = bytes.fromhex("f00447f0e188e0e1f00447f0e298e0e2")
    assert rom[0x2b5:0x2b5+16] == vbl, "vblank tick bytes unexpected"
    rom[0x2b5:0x2b5+16] = b"\x00" * 16
    open(PATCHED_ROM, "wb").write(rom)
    return PATCHED_ROM


FAST_ROM = os.path.abspath("static_files/pokecrystal11_detrng_fast.gbc")


def ensure_fast_rom():
    """detRNG ROM + UI-speed patches: instant text (PrintLetterDelay->ret),
    cries skipped, WaitSFX->ret, HP-bar tick delays and the faint/switch
    slide delay NOP'd. None of these routines call Random, so under detRNG
    the nonce->outcome mapping stays deterministic (a NEW protocol variant:
    battles pace differently, so it is a different seed corpus than the
    plain detRNG ROM — wins must be verified/replayed on THIS ROM)."""
    if os.path.exists(FAST_ROM):
        return FAST_ROM
    rom = bytearray(open(ensure_patched_rom(), "rb").read())

    def off(bank, addr):
        return addr if bank == 0 else bank * 0x4000 + (addr - 0x4000)

    for bank, addr in ((0x00, 0x313d),   # PrintLetterDelay
                       (0x00, 0x37b6),   # PlayStereoCry
                       (0x00, 0x37ce),   # PlayMonCry
                       (0x00, 0x3be3),   # PlayCry
                       (0x00, 0x3c55),   # WaitSFX
                       (0x00, 0x0468)):  # DelayFrames (scripted fixed pauses)
        rom[off(bank, addr)] = 0xC9      # ret

    for bank, addr in ((0x03, 0x57ce), (0x03, 0x57d1),   # HPBarAnim_PaletteUpdate
                       (0x03, 0x57fc), (0x03, 0x5806),   # HPBarAnim_BGMapUpdate
                       (0x0f, 0x54a5)):                  # SlideBattlePicOut
        o = off(bank, addr)
        assert rom[o] == 0xCD and rom[o+2] == 0x04 and rom[o+1] in (0x5a, 0x68), \
            "expected call DelayFrame(s) at %02x:%04x" % (bank, addr)
        rom[o:o+3] = b"\x00\x00\x00"     # nop the delay call

    open(FAST_ROM, "wb").write(rom)
    return FAST_ROM


def _bess_core_offset(data):
    off = int.from_bytes(data[-8:-4], "little")
    while True:
        ident = data[off:off+4]
        if ident == b"END ":
            raise ValueError("no CORE block")
        ln = int.from_bytes(data[off+4:off+8], "little")
        if ident == b"CORE":
            return off + 8
        off += 8 + ln


def normalize_state_bytes(data: bytearray) -> bytearray:
    """Zero gameplay-neutral volatile machine state that differs across emulators."""
    co = _bess_core_offset(data)
    io = co + 24
    data[io + 0x04] = 0                      # DIV snapshot (unread under detRNG)
    data[io + 0x05] = 0                      # TIMA (Crystal's Timer ISR is unreferenced)
    data[io + 0x0F] &= 0b11100001            # IF: clear stat/timer/serial pending
    hram_off = int.from_bytes(data[co+188:co+192], "little")
    data[hram_off + 0x55] = 0                # hBGMapThird (vblank tilemap phase)
    return data


def normalize_state_file(path):
    data = normalize_state_bytes(bytearray(open(path, "rb").read()))
    open(path, "wb").write(data)


def install():
    """Apply the detRNG protocol to the harness. Returns the patched ROM path.
    FAST_UI=1 additionally applies the UI-speed patches (instant text, no
    cries, instant HP bar / faint slide) — a distinct seed corpus; the BGB
    verify/replay automatically uses the same ROM."""
    if os.environ.get("FAST_UI") == "1":
        rom = ensure_fast_rom()
    else:
        rom = ensure_patched_rom()

    from utils.besssave import BessSave

    def randomize_rdiv_detrng(self, rng):
        vals = bytes([rng.randint(0, 255) for _ in range(2)])
        core = self.blocks['CORE']
        off = int.from_bytes(core[188:192], 'little')
        o = off + (0xFFE1 - 0xFF80)
        self.save[o:o+2] = vals               # hRandomAdd, hRandomSub
    BessSave.randomize_rdiv = randomize_rdiv_detrng

    import constants.file_paths as files
    files.ROM_IMAGE = rom
    return rom


def wrap_normalized(call_fn):
    """Wrap a call_bgb-compatible backend so every in-state is normalized."""
    def wrapped(in_save, out_save, breakpoint_list, demo=None, movie_context=None, **kw):
        normalize_state_file(in_save)
        call_fn(in_save, out_save, breakpoint_list, demo=demo, movie_context=movie_context, **kw)
    return wrapped


def install_anims_off(bx_module):
    """Set BATTLE_SCENE (wOptions bit 7 = animations OFF) in every battle save.
    A legitimate in-game option; cuts battle frame counts roughly in half.
    Part of the search protocol -- the BGB replay must use it too."""
    from constants.memory import MemoryAddress
    OPTIONS = MemoryAddress(0xcfcc, 1)
    orig = bx_module.set_up_battle_save

    def with_anims_off(*args, **kwargs):
        save = orig(*args, **kwargs)
        save.set_value([save.get_value(OPTIONS)[0] | 0x80], OPTIONS)
        return save
    bx_module.set_up_battle_save = with_anims_off
