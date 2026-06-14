"""Stage 2 bootstrap: load a BGB BESS savestate into a PyBoy instance.

BGB and PyBoy use different savestate formats, so we parse the BESS blocks
(CPU registers, IO, WRAM/VRAM/HRAM/OAM banks) and write them into PyBoy via its
memory + register API. This is the one-time bootstrap to get PyBoy into the
battle state; per-seed runs will load a PyBoy-native savestate instead (fast).

NOTE: DIV (0xFF04) can't be set by a memory write (hardware resets it), and IME
isn't exposed by PyBoy's register API. Both are noted; the per-seed divider seed
is handled later via PyBoy-savestate surgery.
"""
import sys

REGION_NAMES = ["WRAM", "VRAM", "SRAM", "OAM", "HRAM", "BGpal", "OBJpal"]
# IO registers that must NOT be written verbatim (side effects / hardware resets).
SKIP_IO = {0x04, 0x46, 0x50}  # DIV (resets divider), DMA (triggers OAM DMA), boot-rom disable


def parse_bess(path):
    data = open(path, "rb").read()
    assert data[-4:] == b"BESS", "not a BESS savestate"
    off = int.from_bytes(data[-8:-4], "little")
    blocks = {}
    while True:
        ident = data[off:off + 4]
        if ident == b"END ":
            break
        length = int.from_bytes(data[off + 4:off + 8], "little")
        blocks[ident.decode("ascii")] = (off + 8, length)
        off += 8 + length
    co, cl = blocks["CORE"]
    c = data[co:co + cl]
    u16 = lambda o: int.from_bytes(c[o:o + 2], "little")
    regs = dict(PC=u16(8), AF=u16(10), BC=u16(12), DE=u16(14), HL=u16(16), SP=u16(18),
                IME=c[20], IE=c[21])
    io = c[24:24 + 128]
    regions = {}
    for i, name in enumerate(REGION_NAMES):
        b = 152 + i * 8
        sz = int.from_bytes(c[b:b + 4], "little")
        o = int.from_bytes(c[b + 4:b + 8], "little")
        regions[name] = data[o:o + sz]
    # MBC block: (u16 addr, u8 value) writes that restore banking (ROM bank, RAM enable/bank).
    mbc = []
    if "MBC " in blocks:
        mo, ml = blocks["MBC "]
        mb = data[mo:mo + ml]
        for i in range(0, ml, 3):
            mbc.append((int.from_bytes(mb[i:i + 2], "little"), mb[i + 2]))
    return regs, io, regions, mbc


def _write(mem, start, blob):
    try:
        mem[start:start + len(blob)] = list(blob)
    except TypeError:
        for i, v in enumerate(blob):
            mem[start + i] = v


def inject(pyboy, regs, io, regions, mbc=()):
    m = pyboy.memory
    wram = regions["WRAM"]
    svbk = (io[0x70] & 7) or 1
    vbk = io[0x4F] & 1

    # Restore MBC banking FIRST: writes to ROM space (0x0000-0x7FFF) are MBC register
    # writes (ROM bank select, RAM enable/bank). Without this, PC in the 0x4000-0x7FFF
    # window executes the wrong ROM bank. We temporarily enable RAM to write SRAM, then
    # apply the captured MBC state (which sets the real ROM bank + final RAM enable).
    m[0x0000] = 0x0A  # enable cartridge RAM so SRAM writes land
    _write(m, 0xA000, regions["SRAM"][0:0x2000])  # SRAM bank 0 (battle logic rarely needs more)
    for addr, val in mbc:
        m[addr] = val

    # WRAM: bank 0 fixed at C000-CFFF, banks 1-7 switchable at D000-DFFF via SVBK.
    _write(m, 0xC000, wram[0x0000:0x1000])
    for bank in range(1, 8):
        seg = wram[bank * 0x1000:(bank + 1) * 0x1000]
        if len(seg) == 0x1000:
            m[0xFF70] = bank
            _write(m, 0xD000, seg)
    m[0xFF70] = svbk

    # VRAM banks (8000-9FFF) via VBK.
    vram = regions["VRAM"]
    for bank in range(2):
        seg = vram[bank * 0x2000:(bank + 1) * 0x2000]
        if len(seg) == 0x2000:
            m[0xFF4F] = bank
            _write(m, 0x8000, seg)
    m[0xFF4F] = vbk

    _write(m, 0xFE00, regions["OAM"])      # OAM
    _write(m, 0xFF80, regions["HRAM"])     # HRAM (FF80-FFFE)

    # IO registers FF00-FF7F (skip dangerous ones; SVBK/VBK already set).
    for a in range(0x00, 0x80):
        if a in SKIP_IO or a in (0x70, 0x4F):
            continue
        m[0xFF00 + a] = io[a]
    m[0xFFFF] = regs["IE"]                  # interrupt enable

    rf = pyboy.register_file
    rf.A = regs["AF"] >> 8; rf.F = regs["AF"] & 0xFF
    rf.B = regs["BC"] >> 8; rf.C = regs["BC"] & 0xFF
    rf.D = regs["DE"] >> 8; rf.E = regs["DE"] & 0xFF
    rf.HL = regs["HL"]; rf.SP = regs["SP"]; rf.PC = regs["PC"]


if __name__ == "__main__":
    from pyboy import PyBoy
    bess = sys.argv[1] if len(sys.argv) > 1 else "static_files/base_state_1.sna"
    regs, io, regions, mbc = parse_bess(bess)
    print(f"BESS {bess}: PC={regs['PC']:04x} SP={regs['SP']:04x} IME={regs['IME']} "
          f"WRAM={len(regions['WRAM'])} VRAM={len(regions['VRAM'])} HRAM={len(regions['HRAM'])} "
          f"MBC={['%04x=%02x' % (a, v) for a, v in mbc]}")

    pyboy = PyBoy("static_files/pokecrystal11.gbc", window="null")
    pyboy.tick(60, False)
    inject(pyboy, regs, io, regions, mbc)

    pc = pyboy.register_file.PC
    print(f"PyBoy PC after inject = {pc:04x}  (expected {regs['PC']:04x})  match={pc == regs['PC']}")

    # Verify a WRAM readback round-trips (bank 1 region the harness reads from).
    addr = 0xD000
    expect = regions["WRAM"][addr - 0xC000]
    print(f"WRAM[{addr:04x}] in PyBoy={pyboy.memory[addr]} expected={expect} match={pyboy.memory[addr] == expect}")

    # Coherence: can it execute forward without blowing up?
    try:
        pyboy.tick(120, False)
        print(f"ran 120 frames OK; PC now {pyboy.register_file.PC:04x}")
    except Exception as e:
        print("tick after inject FAILED:", e)
    pyboy.stop()
