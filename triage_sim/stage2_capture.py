import sys, os; sys.path.insert(0, os.getcwd())
"""Capture a real in-battle BGB savestate (at the first BattleMenu) so we can
test whether PyBoy runs actual battle code coherently from it."""
import shutil
import battle_x_as_crystal as bx
from utils.bgb import call_bgb as real_call_bgb

OUT = "static_files/captured_battlemenu.sn1"
state = {"done": False}

def patched(in_save, out_save, breakpoint_list, demo=None, movie_context=None, **kw):
    real_call_bgb(in_save, out_save, breakpoint_list, demo=demo, movie_context=movie_context, **kw)
    if not state["done"] and any("BattleMenu" in b for b in breakpoint_list):
        shutil.copyfile(out_save, OUT)
        state["done"] = True
        raise SystemExit("CAPTURED first BattleMenu state")

bx.call_bgb = patched
try:
    bx.run_battle_from_hashid("7!3y3dow", save_movie=False, verbose=False)
except SystemExit as e:
    print(e)
print("captured:", state["done"])
