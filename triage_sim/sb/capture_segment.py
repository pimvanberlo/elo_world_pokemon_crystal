import sys, os; sys.path.insert(0, os.getcwd())
import shutil
import battle_x_as_crystal as bx
from utils.bgb import call_bgb as real
from utils.files import load_save

state = {"done": False}
def patched(in_save, out_save, breakpoint_list, demo=None, movie_context=None, **kw):
    cap = (not state["done"]) and any("BattleMenu" in b for b in breakpoint_list)
    if cap:
        shutil.copyfile(in_save, "static_files/seg_in.sn1")
        if demo: shutil.copyfile(demo, "static_files/seg.dem")
    real(in_save, out_save, breakpoint_list, demo=demo, movie_context=movie_context, **kw)
    if cap:
        shutil.copyfile(out_save, "static_files/seg_out.sn1")
        s = load_save("static_files/seg_out.sn1")
        print("CAPTURED: out PC=%04x  playerHP=%d enemyHP=%d" % (
            s.get_program_counter(),
            (s.save[s.ram_offset+0xc63c-0xc000]<<8)|s.save[s.ram_offset+0xc63d-0xc000],
            (s.save[s.ram_offset+0xd216-0xc000]<<8)|s.save[s.ram_offset+0xd217-0xc000]))
        import os as _o; print("demo size:", _o.path.getsize("static_files/seg.dem"))
        state["done"] = True
        raise SystemExit("done")
bx.call_bgb = patched
try:
    bx.run_battle_from_hashid("7!3y3dow", save_movie=False, verbose=False)
except SystemExit as e:
    print(e)
