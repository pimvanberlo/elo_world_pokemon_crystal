import sys, os; sys.path.insert(0, os.getcwd()); sys.path.insert(0, "triage_sim/sb")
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
os.environ["SB_ROM"] = files.ROM_IMAGE
import battle_x_as_crystal as bx
import sb_backend
n = {"i": -1}
def patched(in_save, out_save, breakpoint_list, demo=None, **kw):
    n["i"] += 1
    if n["i"] == 3:
        shutil.copyfile(in_save, "static_files/seg3_sb_in.sn1")
        shutil.copyfile(demo, "static_files/seg3_sb.dem")
        raise SystemExit("captured SB seg3 inputs")
    sb_backend.call_sameboy(in_save, out_save, breakpoint_list, demo=demo, **kw)
bx.call_bgb = patched
try: bx.run_battle_from_hashid("7!3y3dow", verbose=False)
except SystemExit as e: print(e)

# Compare demo + WRAM vs the BGB-path captures
from utils.files import load_save
da = open("static_files/seg3.dem","rb").read()
db = open("static_files/seg3_sb.dem","rb").read()
print("demo identical:", da == db, "(len %d vs %d)" % (len(da), len(db)))
if da != db:
    for i,(x,y) in enumerate(zip(da,db)):
        if x != y: print("  first demo diff at byte %d: %02x vs %02x" % (i,x,y)); break

sa = load_save("static_files/seg3_in.sn1")     # BGB path
sb = load_save("static_files/seg3_sb_in.sn1")  # SameBoy path
import constants.memory as m
wa = sa.save[sa.ram_offset:sa.ram_offset+0x2000]
wb = sb.save[sb.ram_offset:sb.ram_offset+0x2000]
diffs = [(i,wa[i],wb[i]) for i in range(0x2000) if wa[i]!=wb[i]]
print("WRAM(C000-DFFF) diffs:", len(diffs))
for i,(o,x,y) in enumerate(diffs[:25]):
    print("  %04x: bgb=%02x sb=%02x" % (0xC000+o,x,y))
print("PC: bgb=%04x sb=%04x" % (sa.get_program_counter(), sb.get_program_counter()))
