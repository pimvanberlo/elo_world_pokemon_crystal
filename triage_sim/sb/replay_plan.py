"""Replay a steered Blue-win plan in REAL BGB (detRNG protocol) and optionally
record the movie. The plan JSON from steered_search.py is the seed: it lists the
exact (main, ai) injections per turn; everything else is deterministic.

  py -3.10 triage_sim/sb/replay_plan.py triage_sim/sb/steered_out/blue_win_plan_X.json [--movie] [--sameboy]
"""
import sys, os, json, shutil
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import detrng_protocol
rom = detrng_protocol.install()
os.environ["SB_ROM"] = rom

import battle_x_as_crystal as bx
import constants.file_paths as files
import constants.memory as memory
from utils.files import write_file, load_save
from utils.demos import generate_demo
from utils.movies import build_movie, MovieContext
from steered_search import Env, PlanRNG, inject_stream, decide_red_action, run_main_segment
import steered_search

detrng_protocol.install_anims_off(bx)

plan_path = sys.argv[1]
MOVIE = "--movie" in sys.argv
SBRECORD = "--sbrecord" in sys.argv
USE_SAMEBOY = "--sameboy" in sys.argv or SBRECORD

if USE_SAMEBOY:
    import sb_backend
    backend = sb_backend.call_sameboy
else:
    import utils.bgb as ub
    backend = ub.call_bgb
steered_search.call_backend = detrng_protocol.wrap_normalized(backend)

plan = json.load(open(plan_path))
name = os.path.splitext(os.path.basename(plan_path))[0]
work = os.path.abspath("scratch/replay_" + name)
shutil.rmtree(work, ignore_errors=True)

env = Env(work)
movie_ctx = None
if MOVIE:
    movie_dir = f"{work}/movie"
    out_dir = os.path.abspath(f"output/{name}")
    os.makedirs(movie_dir, exist_ok=True); os.makedirs(out_dir, exist_ok=True)
    movie_ctx = MovieContext(movie_name=name, movie_index=0,
                             movie_working_dir=movie_dir, movie_output_dir=out_dir)

raw_v = raw_a = None
if SBRECORD:
    import sb_backend as _sbb
    out_dir = os.path.abspath(f"output/{name}")
    os.makedirs(out_dir, exist_ok=True)
    raw_v = os.path.join(out_dir, "video.raw"); raw_a = os.path.join(out_dir, "audio.raw")
    if _sbb._lib.sb_record_start(raw_v.encode(), raw_a.encode()) != 0:
        sys.exit("recording start failed")

# Battle setup (identical to the search's run_attempt).
base = load_save(files.BASE_SAVE)
info = bx.load_trainer_info(env.red["class"], env.red["instance"], base, env.out_save)
battle = bx.set_up_battle_save(base, info, env.blue["class"], env.blue["instance"],
                               env.red["gender"], PlanRNG([0, 0]))
items = bytes(info.get_value(memory.wEnemyTrainerItems))
write_file(env.bsave, battle)
write_file(env.demo, generate_demo([]))
shutil.copyfile(files.EXP_CHEAT, f"{env.sdir}/{files.CHEAT_NAME}")

_orig_run = steered_search.run_main_segment
def run_seg():
    clocks = load_save(env.bsave).get_total_clocks()
    cond = f"TOTALCLKS!=${clocks:x}"
    steered_search.call_backend(env.bsave, env.bsave,
        [f'BattleMenu/{cond}', f'SetUpBattlePartyMenu/{cond}',
         f'WinTrainerBattle/{cond}', f'LostBattle/{cond},'],
        demo=env.demo, movie_context=movie_ctx, hf=(movie_ctx is None),
        timeout=(600 if movie_ctx else 10))
    return load_save(env.bsave)

for step in plan:
    inject_stream(env.bsave, tuple(step["main"]))
    save = run_seg()
    pc = save.get_program_counter()
    if pc == memory.breakpoints["LostBattle"]:
        print("turn %-3d -> LostBattle: *** BLUE WINS (replayed in %s) ***" %
              (step["turn"], "SameBoy" if USE_SAMEBOY else "BGB"))
        break
    if pc == memory.breakpoints["WinTrainerBattle"]:
        print("turn %-3d -> WinTrainerBattle: RED won -- REPLAY DIVERGED!" % step["turn"])
        sys.exit(1)
    if "result" in step:
        print("plan exhausted at its win step but battle continues -- DIVERGED")
        sys.exit(1)
    seq, items, act = decide_red_action(env, save, items, tuple(step["ai"]))
    if (act[0], int(act[1])) != (step["act"], int(step["arg"])):
        print("turn %-3d action mismatch: replay %s vs plan %s -- DIVERGED" %
              (step["turn"], act, (step["act"], step["arg"])))
        sys.exit(1)
    open(env.demo, "wb").write(seq)
    print("turn %-3d act=%s ok" % (step["turn"], act))
else:
    print("plan ended without LostBattle -- DIVERGED")
    sys.exit(1)

if MOVIE:
    build_movie(movie_ctx)
    print("movie written to:", movie_ctx.movie_output_dir)
if SBRECORD:
    import sb_backend as _sbb, subprocess, ctypes
    # Victory-text tail: play ~9s past LostBattle before stopping the capture.
    _sbb._lib.sb_play.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]
    tail_demo = os.path.join(work, "tail.dem")
    open(tail_demo, "wb").write(bytes(generate_demo([])))
    _sbb._lib.sb_play(env.bsave.encode(), tail_demo.encode(), 540)
    _sbb._lib.sb_record_stop()
    mov = os.path.join(os.path.dirname(raw_v), name + ".mp4")
    subprocess.call(["ffmpeg", "-y",
                     "-f", "rawvideo", "-pix_fmt", "bgr0", "-s", "160x144", "-r", "59.7275", "-i", raw_v,
                     "-f", "s16le", "-ar", "44100", "-ac", "2", "-i", raw_a,
                     "-vf", "scale=960:864", "-sws_flags", "neighbor",
                     "-c:v", "libx264", "-crf", "20", "-c:a", "aac", "-b:a", "128k", mov])
    print("recorded video:", mov)
