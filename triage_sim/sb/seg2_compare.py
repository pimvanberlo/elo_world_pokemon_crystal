import sys, os; sys.path.insert(0, os.getcwd()); sys.path.insert(0, "triage_sim/sb")
import shutil, battle_x_as_crystal as bx
from utils.bgb import call_bgb as real
from utils.files import load_save
cap = {"n": 0, "saved": False, "bps": None}
def patched(in_save, out_save, breakpoint_list, demo=None, movie_context=None, **kw):
    is_main = any("BattleMenu" in b for b in breakpoint_list)
    if is_main: cap["n"] += 1
    grab = is_main and cap["n"] == 2 and not cap["saved"]
    if grab:
        shutil.copyfile(in_save, "static_files/c2_in.sn1")
        if demo: shutil.copyfile(demo, "static_files/c2.dem")
        cap["bps"] = list(breakpoint_list)
    real(in_save, out_save, breakpoint_list, demo=demo, movie_context=movie_context, **kw)
    if grab:
        shutil.copyfile(out_save, "static_files/c2_bgb_out.sn1"); cap["saved"] = True
        raise SystemExit("captured")
bx.call_bgb = patched
try: bx.run_battle_from_hashid("7!3y3dow", verbose=False)
except SystemExit: pass
def hp(s, a): return (s.save[s.ram_offset+a-0xc000] << 8) | s.save[s.ram_offset+a-0xc000+1]
bo = load_save("static_files/c2_bgb_out.sn1")
import sb_backend
sb_backend.call_sameboy("static_files/c2_in.sn1", "static_files/c2_sb_out.sn1", cap["bps"], demo="static_files/c2.dem")
so = load_save("static_files/c2_sb_out.sn1")
print("SAME combat segment, identical input state + demo:")
print("  BGB out: pc=%04x playerHP=%d enemyHP=%d" % (bo.get_program_counter(), hp(bo,0xc63c), hp(bo,0xd216)))
print("  SB  out: pc=%04x playerHP=%d enemyHP=%d" % (so.get_program_counter(), hp(so,0xc63c), hp(so,0xd216)))
print("  MATCH:", bo.get_program_counter()==so.get_program_counter() and hp(bo,0xc63c)==hp(so,0xc63c) and hp(bo,0xd216)==hp(so,0xd216))
