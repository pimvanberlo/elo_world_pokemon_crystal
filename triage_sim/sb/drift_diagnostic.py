"""Locate the first segment where BGB and SameBoy consume different LCG call
counts (deterministic-RNG ROM). Logs hRandomSub before/after every call_bgb
segment in both runs and compares the sequences. LCG step distance in->out
(mod 256, full-period x->5x+1) approximates the call count."""
import sys, os
sys.path.insert(0, os.getcwd())
sys.path.insert(0, "triage_sim/sb")

PATCHED = os.path.abspath("static_files/pokecrystal11_detrng.gbc")
assert os.path.exists(PATCHED), "run decisive_experiment.py first"

from utils.besssave import BessSave
from utils.files import load_save

def hram(self, addr):
    core = self.blocks['CORE']
    off = int.from_bytes(core[188:192], 'little')
    return self.save[off + (addr - 0xFF80)]

def randomize_rdiv_detrng(self, rng):
    vals = bytes([rng.randint(0, 255) for _ in range(2)])
    core = self.blocks['CORE']
    off = int.from_bytes(core[188:192], 'little')
    o = off + (0xFFE1 - 0xFF80)
    self.save[o:o+2] = vals

BessSave.randomize_rdiv = randomize_rdiv_detrng

def lcg_dist(a, b):
    x = a
    for k in range(256):
        if x == b: return k
        x = (5 * x + 1) & 0xFF
    return -1  # shouldn't happen (full period)

import constants.file_paths as files
files.ROM_IMAGE = PATCHED
import battle_x_as_crystal as bx
import utils.bgb as ub

HASHID = "7!3y3dow"

def make_logger(call_fn, log):
    def wrapped(in_save, out_save, breakpoint_list, demo=None, movie_context=None, **kw):
        si = load_save(in_save)
        call_fn(in_save, out_save, breakpoint_list, demo=demo, movie_context=movie_context, **kw)
        so = load_save(out_save)
        kind = "MAIN" if any("BattleMenu" in b for b in breakpoint_list) else (
               "TRAINER" if any("PlaceCommand" in b for b in breakpoint_list) else "AI")
        log.append((kind, hram(si, 0xFFE2), hram(so, 0xFFE2), so.get_program_counter()))
    return wrapped

# BGB run
log_a = []
bx.call_bgb = make_logger(ub.call_bgb, log_a)
bx.run_battle_from_hashid(HASHID, verbose=False)
print("BGB segments:", len(log_a))

# SameBoy run
os.environ["SB_ROM"] = PATCHED
import sb_backend
log_b = []
bx.call_bgb = make_logger(sb_backend.call_sameboy, log_b)
bx.run_battle_from_hashid(HASHID, verbose=False)
print("SB  segments:", len(log_b))

n = min(len(log_a), len(log_b))
print("\n#  kind     BGB in->out (dist)      SB in->out (dist)     match")
diverged = False
for i in range(n):
    ka, ia, oa, pa = log_a[i]
    kb, ib, ob, pb = log_b[i]
    da, db = lcg_dist(ia, oa), lcg_dist(ib, ob)
    same = (ia == ib and oa == ob)
    mark = "OK" if same else "<-- FIRST DRIFT" if not diverged else "x"
    if not same: diverged = True
    print("%-2d %-8s %02x->%02x (%3d)          %02x->%02x (%3d)         %s" % (i, ka, ia, oa, da, ib, ob, db, mark))
    if diverged and i > min(n - 1, 12):
        break
