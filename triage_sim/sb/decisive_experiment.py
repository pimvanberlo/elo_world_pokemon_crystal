"""THE DECISIVE EXPERIMENT: deterministic-RNG ROM patch -> is a battle
emulator-independent (BGB == SameBoy turn-for-turn)?

Patch 1 (0x2f8c, 19 bytes): Random:: -> the game's own link-battle LCG (x*5+1),
  hRandomSub' = 5*hRandomSub+1; hRandomAdd = ~hRandomSub'; returns A=hRandomSub'.
Patch 2 (0x2b5, 16 bytes): the vblank DIV-RNG tick -> NOPs (RNG advances ONLY on
  Random calls, immune to frame-count noise).
Plus: BessSave.randomize_rdiv redirected to write hRandomAdd/hRandomSub (HRAM
  FFE1/FFE2) instead of the (now-unread) divider.
"""
import sys, os
sys.path.insert(0, os.getcwd())
sys.path.insert(0, "triage_sim/sb")

PATCHED = os.path.abspath("static_files/pokecrystal11_detrng.gbc")

# --- 1. Build the patched ROM ------------------------------------------------
rom = bytearray(open("static_files/pokecrystal11.gbc", "rb").read())
orig_random = bytes.fromhex("c5f00447f0e188e0e1f00447f0e298e0e2c1c9")
assert rom[0x2f8c:0x2f8c+19] == orig_random, "Random:: bytes unexpected"
lcg = bytes.fromhex("c5f0e2478787803ce0e22fe0e12fc1c9")  # push bc; a=[FFE2]; b=a; a*=4; a+=b; a+=1; [FFE2]=a; cpl; [FFE1]=a; cpl; pop bc; ret
rom[0x2f8c:0x2f8c+19] = lcg + b"\x00" * 3
vbl_core = bytes.fromhex("f00447f0e188e0e1f00447f0e298e0e2")
assert rom[0x2b5:0x2b5+16] == vbl_core, "vblank tick bytes unexpected"
rom[0x2b5:0x2b5+16] = b"\x00" * 16
open(PATCHED, "wb").write(rom)
print("patched ROM written:", PATCHED)

# --- 2. randomize_rdiv -> write hRandomAdd/hRandomSub in the BESS HRAM region --
from utils.besssave import BessSave

def randomize_rdiv_detrng(self, rng):
    vals = bytes([rng.randint(0, 255) for _ in range(2)])
    core = self.blocks['CORE']
    hram_off = int.from_bytes(core[188:192], 'little')   # region 4 = HRAM
    o = hram_off + (0xFFE1 - 0xFF80)
    self.save[o:o+2] = vals                               # hRandomAdd, hRandomSub

BessSave.randomize_rdiv = randomize_rdiv_detrng

# --- 3. Point the harness at the patched ROM ----------------------------------
import constants.file_paths as files
files.ROM_IMAGE = PATCHED


# --- 3b. Normalize volatile machine micro-state in every in-state (both paths) ---
def normalize_state_file(path):
    data = bytearray(open(path, "rb").read())
    off = int.from_bytes(data[-8:-4], "little")
    blocks = {}
    while True:
        ident = data[off:off+4]
        if ident == b"END ": break
        ln = int.from_bytes(data[off+4:off+8], "little"); blocks[ident.decode()] = off + 8; off += 8 + ln
    co = blocks["CORE"]
    io = co + 24
    data[io + 0x04] = 0                      # DIV snapshot (unread under detRNG)
    data[io + 0x05] = 0                      # TIMA (Timer ISR is unreferenced)
    data[io + 0x0F] &= 0b11100001            # IF: clear stat/timer/serial pending, keep vblank
    hram_off = int.from_bytes(data[co+188:co+192], "little")
    data[hram_off + 0x55] = 0                # hBGMapThird (vblank tilemap scheduler phase)
    open(path, "wb").write(data)

import battle_x_as_crystal as bx
_orig_call = None
def normalized_call(in_save, out_save, breakpoint_list, demo=None, movie_context=None, **kw):
    normalize_state_file(in_save)
    _orig_call(in_save, out_save, breakpoint_list, demo=demo, movie_context=movie_context, **kw)

HASHID = "7!3y3dow"

def sig(log):
    return (int(log.winner), [(t.selected_action, t.selected_move, t.selected_pokemon,
                               t.player_mon.hp, t.enemy_mon.hp) for t in log.turns])

# --- 4. BGB run (patched ROM, real bgb.exe) -----------------------------------
import utils.bgb as ub
_orig_call = ub.call_bgb
bx.call_bgb = normalized_call
try:
    w1, t1 = sig(bx.run_battle_from_hashid(HASHID, verbose=False))
    print("BGB(detRNG):     winner=%d turns=%d" % (w1, len(t1)))
except Exception as e:
    print("BGB(detRNG) FAILED:", repr(e)); w1, t1 = None, None

# --- 5. SameBoy run (same patched ROM, in-process) -----------------------------
os.environ["SB_ROM"] = PATCHED
import sb_backend
_orig_call = sb_backend.call_sameboy
bx.call_bgb = normalized_call
try:
    w2, t2 = sig(bx.run_battle_from_hashid(HASHID, verbose=False))
    print("SameBoy(detRNG): winner=%d turns=%d" % (w2, len(t2)))
except Exception as e:
    print("SameBoy(detRNG) FAILED:", repr(e)); w2, t2 = None, None

# --- 6. Verdict ----------------------------------------------------------------
if t1 is not None and t2 is not None:
    print("MATCH winner:", w1 == w2, "  MATCH all turns:", t1 == t2)
    if t1 != t2:
        for i in range(min(len(t1), len(t2))):
            if t1[i] != t2[i]:
                print("first divergence @turn %d:\n  BGB=%s\n  SB =%s" % (i, t1[i], t2[i]))
                break
        if len(t1) != len(t2):
            print("turn-count differs: BGB=%d SB=%d" % (len(t1), len(t2)))
    else:
        print("*** ARCHITECTURE PROVEN: emulator-independent battle, BGB-replayable ***")
