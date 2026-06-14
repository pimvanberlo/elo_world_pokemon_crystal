"""Film the h43 (BGB-verified) win:
Pass A: replay the plan in REAL BGB, dumping every segment's (in-state, demo) —
        this re-verifies the win and yields the canonical state chain.
Pass B: SameBoy renders each segment FROM BGB's canonical in-state (per-segment
        resync), capturing frames+audio; per-segment outcomes are verified
        against Pass A. Finishes with a few seconds of victory text via sb_play.

  py -3.10 triage_sim/sb/replay_resync.py <plan.json>
"""
import sys, os, json, shutil, subprocess, ctypes
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import detrng_protocol
rom = detrng_protocol.install()
os.environ["SB_ROM"] = rom
os.environ.setdefault("SB_DLL", os.path.abspath("triage_sim/sb/sb2.dll"))

import battle_x_as_crystal as bx
import sb_backend
import utils.bgb as ub
import constants.file_paths as files
import constants.memory as memory
from utils.files import write_file, load_save
from utils.demos import generate_demo
import steered_search
from steered_search import Env, PlanRNG, inject_stream, decide_red_action, use_backend, BGB_CALL, SB_CALL

detrng_protocol.install_anims_off(bx)

plan = json.load(open(sys.argv[1]))
name = os.path.splitext(os.path.basename(sys.argv[1]))[0]
work = os.path.abspath("scratch/resync_" + name)
shutil.rmtree(work, ignore_errors=True)
env = Env(work)

# --- battle setup (canonical, identical to search) -----------------------------
base = load_save(files.BASE_SAVE)
use_backend(BGB_CALL)
info = bx.load_trainer_info(env.red["class"], env.red["instance"], base, env.out_save)
battle = bx.set_up_battle_save(base, info, env.blue["class"], env.blue["instance"],
                               env.red["gender"], PlanRNG([0, 0]))
items = bytes(info.get_value(memory.wEnemyTrainerItems))
write_file(env.bsave, battle)
write_file(env.demo, generate_demo([]))
shutil.copyfile(files.EXP_CHEAT, f"{env.sdir}/{files.CHEAT_NAME}")

# --- Pass A: BGB canonical run, dumping the segment chain ----------------------
print("=== Pass A: BGB canonical replay (state dump) ===", flush=True)
segs = []          # (in_state_bytes_with_injection, demo_bytes, out_pc)
for step in plan:
    inject_stream(env.bsave, tuple(step["main"]))
    seg_in = open(env.bsave, "rb").read()
    seg_demo = open(env.demo, "rb").read()
    save = steered_search.run_main_segment(env)
    pc = save.get_program_counter()
    segs.append((seg_in, seg_demo, pc))
    if pc == memory.breakpoints["LostBattle"]:
        print("Pass A: turn %d -> LostBattle  *** BLUE WINS (BGB re-verified) ***" % step["turn"], flush=True)
        break
    if pc == memory.breakpoints["WinTrainerBattle"] or "result" in step:
        sys.exit("Pass A diverged at turn %d (pc=%04x)" % (step["turn"], pc))
    seq, items, act = decide_red_action(env, save, items, tuple(step["ai"]))
    if (act[0], int(act[1])) != (step["act"], int(step["arg"])):
        sys.exit("Pass A action mismatch at turn %d" % step["turn"])
    open(env.demo, "wb").write(seq)
print("Pass A complete: %d segments dumped" % len(segs), flush=True)
final_bgb_state = open(env.bsave, "rb").read()

# --- Pass B: SameBoy renders each segment from the BGB states ------------------
print("=== Pass B: SameBoy resynced recording ===", flush=True)
use_backend(SC := SB_CALL)
out_dir = os.path.abspath(f"output/{name}")
os.makedirs(out_dir, exist_ok=True)
raw_v = os.path.join(out_dir, "video.raw"); raw_a = os.path.join(out_dir, "audio.raw")
lib = sb_backend._lib
lib.sb_play.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]
if lib.sb_record_start(raw_v.encode(), raw_a.encode()) != 0:
    sys.exit("record start failed")

mismatches = 0
for i, (seg_in, seg_demo, pc_a) in enumerate(segs):
    open(env.bsave, "wb").write(seg_in)
    open(env.demo, "wb").write(seg_demo)
    save = steered_search.run_main_segment(env)
    pc_b = save.get_program_counter()
    if pc_b != pc_a:
        mismatches += 1
        print("  seg %d: SameBoy pc=%04x vs BGB pc=%04x (resync covers it)" % (i, pc_b, pc_a), flush=True)

# Victory text tail: play ~9 seconds past LostBattle from BGB's final state.
tail_state = os.path.join(work, "final.sn1")
open(tail_state, "wb").write(final_bgb_state)
tail_demo = os.path.join(work, "tail.dem")
open(tail_demo, "wb").write(bytes(generate_demo([])))
lib.sb_play(tail_state.encode(), tail_demo.encode(), 540)
lib.sb_record_stop()
print("Pass B complete (%d/%d segments matched outcomes)" % (len(segs) - mismatches, len(segs)), flush=True)

# --- mux ------------------------------------------------------------------------
mov = os.path.join(out_dir, name + ".mp4")
subprocess.call(["ffmpeg", "-y",
                 "-f", "rawvideo", "-pix_fmt", "bgr0", "-s", "160x144", "-r", "59.7275", "-i", raw_v,
                 "-f", "s16le", "-ar", "44100", "-ac", "2", "-i", raw_a,
                 "-vf", "scale=960:864", "-sws_flags", "neighbor",
                 "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-b:a", "128k", "-shortest", mov])
print("VIDEO:", mov, flush=True)
