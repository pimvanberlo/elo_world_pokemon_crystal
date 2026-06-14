"""Replay a steered Blue-beats-Red plan in real BGB under the detRNG protocol.

The plan JSON is the seed: it lists the exact (main, ai) RNG bytes per turn;
everything else is deterministic. This reproduces a battle that the game's fair
RNG can never generate on its own (the plan injects per-turn RNG), so it is NOT
a shareable battle code, it is a constructed sequence, replayed turn by turn.

  py -3.10 detrng/replay.py detrng/plans/blue_win_plan_h43_0.json [--movie]

Run from the repo root. Needs static_files/pokecrystal11.gbc (the detRNG ROM is
patched from it automatically) and BGB, which ships in static_files/bgb/.
"""
import sys, os, json, shutil

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import harness
from harness import (bx, files, memory, write_file, load_save, generate_demo,
                     Env, PlanRNG, inject_stream, decide_red_action, run_main_segment)
import detrng_protocol

plan_path = sys.argv[1] if len(sys.argv) > 1 else "detrng/plans/blue_win_plan_h43_0.json"
MOVIE = "--movie" in sys.argv
USE_SAMEBOY = "--sameboy" in sys.argv

if USE_SAMEBOY:
    # Optional: requires a compiled SameBoy DLL (not shipped). BGB is the default.
    import sb_backend
    harness.use_backend(detrng_protocol.wrap_normalized(sb_backend.call_sameboy))

plan = json.load(open(plan_path))
name = os.path.splitext(os.path.basename(plan_path))[0]
work = os.path.abspath("scratch/replay_" + name)
shutil.rmtree(work, ignore_errors=True)

env = Env(work)

movie_ctx = None
if MOVIE:
    from utils.movies import MovieContext, build_movie
    movie_dir = f"{work}/movie"; out_dir = os.path.abspath(f"output/{name}")
    os.makedirs(movie_dir, exist_ok=True); os.makedirs(out_dir, exist_ok=True)
    movie_ctx = MovieContext(movie_name=name, movie_index=0,
                             movie_working_dir=movie_dir, movie_output_dir=out_dir)

# Battle setup (identical to how the plan was recorded).
base = load_save(files.BASE_SAVE)
info = bx.load_trainer_info(env.red["class"], env.red["instance"], base, env.out_save)
battle = bx.set_up_battle_save(base, info, env.blue["class"], env.blue["instance"],
                               env.red["gender"], PlanRNG([0, 0]))
items = bytes(info.get_value(memory.wEnemyTrainerItems))
write_file(env.bsave, battle)
write_file(env.demo, generate_demo([]))
shutil.copyfile(files.EXP_CHEAT, f"{env.sdir}/{files.CHEAT_NAME}")

seg_kw = dict(movie_context=movie_ctx, hf=(movie_ctx is None),
              timeout=(600 if movie_ctx else 10))

for step in plan:
    inject_stream(env.bsave, tuple(step["main"]))
    save = run_main_segment(env, **seg_kw)
    pc = save.get_program_counter()
    if pc == memory.breakpoints["LostBattle"]:
        print("turn %-3d -> LostBattle: *** BLUE WINS (replayed in %s) ***" %
              (step["turn"], "SameBoy" if USE_SAMEBOY else "BGB"))
        break
    if pc == memory.breakpoints["WinTrainerBattle"]:
        sys.exit("turn %d -> WinTrainerBattle: RED won, REPLAY DIVERGED" % step["turn"])
    if "result" in step:
        sys.exit("plan exhausted at its win step but battle continues, DIVERGED")
    seq, items, act = decide_red_action(env, save, items, tuple(step["ai"]))
    if (act[0], int(act[1])) != (step["act"], int(step["arg"])):
        sys.exit("turn %d action mismatch: replay %s vs plan %s, DIVERGED" %
                 (step["turn"], act, (step["act"], step["arg"])))
    open(env.demo, "wb").write(seq)
    print("turn %-3d act=%s ok" % (step["turn"], act))
else:
    sys.exit("plan ended without LostBattle, DIVERGED")

if MOVIE:
    build_movie(movie_ctx)
    print("movie written to:", movie_ctx.movie_output_dir)
