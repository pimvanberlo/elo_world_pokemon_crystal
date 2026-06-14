import sys, os; sys.path.insert(0, os.getcwd())
import shutil
from utils.besssave import BessSave

def randomize_rdiv_detrng(self, rng):
    vals = bytes([rng.randint(0, 255) for _ in range(2)])
    core = self.blocks['CORE']
    off = int.from_bytes(core[188:192], 'little')
    self.save[off + (0xFFE1 - 0xFF80): off + (0xFFE1 - 0xFF80) + 2] = vals
BessSave.randomize_rdiv = randomize_rdiv_detrng

import constants.file_paths as files
files.ROM_IMAGE = os.path.abspath("static_files/pokecrystal11_detrng.gbc")
import battle_x_as_crystal as bx
import utils.bgb as ub
n = {"i": -1}
def patched(in_save, out_save, breakpoint_list, demo=None, **kw):
    n["i"] += 1
    if n["i"] == 3:
        shutil.copyfile(in_save, "static_files/seg3_in.sn1")
        shutil.copyfile(demo, "static_files/seg3.dem")
        ub.call_bgb(in_save, out_save, breakpoint_list, demo=demo, **kw)
        shutil.copyfile(out_save, "static_files/seg3_bgb_out.sn1")
        raise SystemExit("captured seg3")
    ub.call_bgb(in_save, out_save, breakpoint_list, demo=demo, **kw)
bx.call_bgb = patched
try: bx.run_battle_from_hashid("7!3y3dow", verbose=False)
except SystemExit as e: print(e)
