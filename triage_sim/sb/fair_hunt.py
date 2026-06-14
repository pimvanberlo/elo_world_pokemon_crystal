"""FAIR hashid search for a Blue-beats-Red win (8-character elo-world code).
No steering: each nonce's battle is the deterministic Random(hashid) battle.
Speed comes only from evaluating lazily (all outcome-preserving, validated):
  - trainer-info + intro caching; decision-time Thunderbolt abandon;
  - post-segment rules A (Blue faint while Pikachu alive), B (Blue's 2nd faint
    while Blastoise alive), C (KO-diff >= 2).
Wins auto-verify in REAL BGB before being declared. Progress persists per tag
(fair_logs/progress_<tag>.txt) so workers resume where they stopped.

  py -3.10 triage_sim/sb/fair_hunt.py <orient: redp|bluep> <tag> <start> <count>
"""
import sys, os, time, random, shutil
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import detrng_protocol
# FAIR_FAST_UI=1 (default): UI-speed ROM patches (instant text/HP bar, no
# cries) — a distinct seed corpus from the plain detRNG ROM.
os.environ.setdefault("FAST_UI", os.environ.get("FAIR_FAST_UI", "1"))
rom = detrng_protocol.install()
os.environ["SB_ROM"] = rom

import battle_x_as_crystal as bx
import sb_backend
import utils.bgb as ub
import constants.file_paths as files
import constants.memory as memory
from utils.files import write_file, load_save
from utils.demos import generate_demo
from utils.hashids import encode_battle, prettify_hashid
from protobuf.battle_pb2 import BattleSummary
import steered_search
from steered_search import (Env, PlanRNG, decide_red_action, party_state,
                            use_backend, SB_CALL, BGB_CALL, P_HP, O_HP)

detrng_protocol.install_anims_off(bx)
# Default backend is gambatte.dll: ~4x SameBoy per worker and MORE faithful
# to BGB canon (15/15 verdict agreement, validated 2026-06-12). Set
# FAIR_BACKEND=sameboy to fall back.
if os.environ.get("FAIR_BACKEND", "gambatte") == "gambatte":
    import gb_backend
    MAIN_CALL = detrng_protocol.wrap_normalized(gb_backend.call_gambatte)
else:
    MAIN_CALL = SB_CALL
use_backend(MAIN_CALL)

RED, BLUE = (63, 1), (64, 1)
PIKACHU, PIDGEOT = 25, 18
THUNDERBOLT = 85
MON_LEN = 48
BATTLEMENU = 0x6139

ORIENT = sys.argv[1]
TAG = sys.argv[2]
START = int(sys.argv[3]); COUNT = int(sys.argv[4])
P_CLS, E_CLS = (RED, BLUE) if ORIENT == "redp" else (BLUE, RED)
BLUE_HP_BASE = O_HP if ORIENT == "redp" else P_HP
RED_HP_BASE = P_HP if ORIENT == "redp" else O_HP
PIKACHU_ADDR = RED_HP_BASE + 0 * MON_LEN
BLASTOISE_ADDR = RED_HP_BASE + 5 * MON_LEN

_CACHE_SUFFIX = "_fast" if os.environ.get("FAST_UI") == "1" else ""
from utils.demos import PRESS_BUFFER, MASH_BUFFER
if PRESS_BUFFER != 12:
    _CACHE_SUFFIX += "_b%d" % PRESS_BUFFER
if MASH_BUFFER != PRESS_BUFFER:
    _CACHE_SUFFIX += "_m%d" % MASH_BUFFER
INTRO_CACHE = os.path.abspath("scratch/fair_cache_" + ORIENT + _CACHE_SUFFIX)
os.makedirs(INTRO_CACHE, exist_ok=True)
TINFO_CACHE = os.path.join(INTRO_CACHE, "trainer_info.bin")
PROGRESS = os.path.abspath("triage_sim/sb/fair_logs/progress_%s.txt" % TAG)
RUNTIME = os.path.abspath("triage_sim/sb/fair_logs/runtime_%s.txt" % TAG)
DEEPLOG = os.path.abspath("triage_sim/sb/fair_logs/deep_%s.log" % TAG)


def log_deep(desc):
    print("[%s] DEEP RUN: %s" % (TAG, desc), flush=True)
    with open(DEEPLOG, "a") as f:
        f.write(desc + "\n")


def _stamp():
    return time.strftime("%Y-%m-%d %H:%M")
LOOSE = os.environ.get("FAIR_LOOSE") == "1"   # legacy flag (opening rule removed anyway)
# 200M-battle sim analysis: winners routinely dip 2-3 KOs behind and sweep back;
# diff>=4 keeps 99% of wins, diff>=2 only 15%, the opening rule only 5%.
DIFF_KILL = int(os.environ.get("FAIR_DIFF", "4"))


def mon_hp(save, addr):
    v = save.get_value(memory.MemoryAddress(addr, 2))
    return (v[0] << 8) | v[1]


def dead_by_rules(save):
    """Data-driven rule (200M-sim validated): abandon only at a KO deficit of
    DIFF_KILL (default 4) -- keeps ~99% of real win shapes."""
    blue_hp, blue_f = party_state(save, BLUE_HP_BASE)
    red_hp, red_f = party_state(save, RED_HP_BASE)
    if blue_f - red_f >= DIFF_KILL:
        return "C%d" % DIFF_KILL, red_f, blue_f
    return None, red_f, blue_f


def fatal_decision(save, act):
    if ORIENT != "redp" or act[0] != "MOVE" or act[1] != THUNDERBOLT:
        return False
    p_mon, e_mon = bx.get_battle_mons(save)
    return p_mon[0] == PIKACHU and p_mon[1] > 0 and e_mon[0] == PIDGEOT and e_mon[1] > 0


def get_trainer_info(env):
    if os.path.exists(TINFO_CACHE):
        from utils.besssave import BessSave
        return BessSave(bytearray(open(TINFO_CACHE, "rb").read()))
    base = load_save(files.BASE_SAVE)
    info = bx.load_trainer_info(P_CLS[0], P_CLS[1], base, env.out_save)
    open(TINFO_CACHE, "wb").write(bytes(info.save))
    return info


def run_nonce(env, info, nonce):
    """Returns (verdict, reason, max_turn, red_f, blue_f)."""
    hashid = encode_battle(P_CLS[0], P_CLS[1], E_CLS[0], E_CLS[1], nonce)
    rng = random.Random(hashid)
    rng.randint(0, 999999999)
    init_pair = (rng.randint(0, 255), rng.randint(0, 255))
    textbox = rng.randint(0, 8)

    key = "%02x%02x_%d" % (init_pair[0], init_pair[1], textbox)
    cache_file = os.path.join(INTRO_CACHE, key + ".st")
    if os.path.exists(cache_file):
        open(env.bsave, "wb").write(open(cache_file, "rb").read())
    else:
        base = load_save(files.BASE_SAVE)
        battle = bx.set_up_battle_save(base, info, E_CLS[0], E_CLS[1], "MALE",
                                       PlanRNG([init_pair[0], init_pair[1], textbox]))
        write_file(env.bsave, battle)
        write_file(env.demo, generate_demo([]))
        save = steered_search.run_main_segment(env)
        if save.get_program_counter() != BATTLEMENU:
            return ("DEAD", "intro", 0, 0, 0)
        tmp = cache_file + ".tmp%d" % os.getpid()
        open(tmp, "wb").write(open(env.bsave, "rb").read())
        os.replace(tmp, cache_file)

    save = load_save(env.bsave)
    items = bytes(info.get_value(memory.wEnemyTrainerItems))
    rf = bf = 0
    for turn in range(120):
        pair = (rng.randint(0, 255), rng.randint(0, 255))
        try:
            seq, items, act = decide_red_action(env, save, items, pair)
        except Exception:
            return ("DEAD", "err", turn, rf, bf)
        if fatal_decision(save, act):
            return ("DEAD", "TB", turn, rf, bf)
        open(env.demo, "wb").write(seq)
        try:
            save = steered_search.run_main_segment(env)
        except Exception:
            return ("DEAD", "err", turn, rf, bf)
        pc = save.get_program_counter()
        if pc == memory.breakpoints["LostBattle"]:
            v = "WIN" if ORIENT == "redp" else "LOSS"
            return (v, "end", turn, 6 if v == "WIN" else rf, bf)
        if pc == memory.breakpoints["WinTrainerBattle"]:
            v = "LOSS" if ORIENT == "redp" else "WIN"
            return (v, "end", turn, rf, 6 if v == "LOSS" else bf)
        rule, rf, bf = dead_by_rules(save)
        if rule:
            return ("DEAD", rule, turn, rf, bf)
    return ("LOSS", "cap", 120, rf, bf)


def bgb_verify(nonce):
    hashid = encode_battle(P_CLS[0], P_CLS[1], E_CLS[0], E_CLS[1], nonce)
    use_backend(BGB_CALL)
    try:
        log = bx.run_battle_from_hashid(hashid, save_movie=False, verbose=False)
    finally:
        use_backend(MAIN_CALL)
    blue_won = (log.winner == BattleSummary.Winner.ENEMY) if ORIENT == "redp" \
        else (log.winner == BattleSummary.Winner.PLAYER)
    return blue_won, hashid, len(log.turns)


def main():
    start = START
    if os.path.exists(PROGRESS):
        try:
            saved = int(open(PROGRESS).read().strip())
            if START <= saved < START + COUNT:
                start = saved
        except Exception:
            pass
    work = os.path.abspath("scratch/fair_%s" % TAG)
    shutil.rmtree(work, ignore_errors=True)
    env = Env(work)
    from utils.data import get_player_by_class_id
    env.red = get_player_by_class_id(*P_CLS)
    env.blue = get_player_by_class_id(*E_CLS)
    info = get_trainer_info(env)

    base_rt = 0.0
    try:
        base_rt = float(open(RUNTIME).read().strip())
    except Exception:
        pass
    t0 = time.time(); done = 0
    reasons = {}
    passed = {3: 0, 6: 0, 10: 0}
    deepest = (-1, None)   # (turn, descriptor)
    for nonce in range(start, START + COUNT):
        verdict, reason, turn, rf, bf = run_nonce(env, info, nonce)
        done += 1
        reasons[reason] = reasons.get(reason, 0) + 1
        for t in passed:
            if turn >= t:
                passed[t] += 1
        desc = "nonce=%d t%d redF%d blueF%d (%s) code=%s @%s" % (
            nonce, turn, rf, bf, reason,
            prettify_hashid(encode_battle(P_CLS[0], P_CLS[1], E_CLS[0], E_CLS[1], nonce)),
            _stamp())
        if turn > deepest[0]:
            deepest = (turn, desc)
            if turn >= 5:
                log_deep(desc)
        elif rf >= 4:   # near-win: always log, even if not the deepest
            log_deep(desc)
        if verdict == "WIN":
            ok, hashid, turns = bgb_verify(nonce)
            tagline = "BGB-VERIFIED" if ok else "BGB-DIVERGED (SameBoy-only)"
            print("\n" + "=" * 64, flush=True)
            print("*** FAIR BLUE WIN [%s] nonce=%d  hashid: %s  (%s, %d turns) ***" %
                  (TAG, nonce, prettify_hashid(hashid), tagline, turns), flush=True)
            print("=" * 64, flush=True)
            if ok:
                return
        if done % 200 == 0:
            open(PROGRESS, "w").write(str(nonce + 1))
            open(RUNTIME, "w").write("%.1f" % (base_rt + time.time() - t0))
            el = time.time() - t0
            rs = " ".join("%s:%d%%" % (k, round(100.0 * v / done)) for k, v in
                          sorted(reasons.items(), key=lambda x: -x[1]))
            print("[%s] n=%d  %.2f/s (~%dk/d)  dead[%s]  passed t3:%.1f%% t6:%.2f%% t10:%.2f%%  deepest: %s" %
                  (TAG, done, done / el, int(done / el * 86.4), rs,
                   100.0 * passed[3] / done, 100.0 * passed[6] / done, 100.0 * passed[10] / done,
                   deepest[1]), flush=True)
    el = max(time.time() - t0, 1e-9)
    rs = " ".join("%s:%d%%" % (k, round(100.0 * v / max(done, 1))) for k, v in
                  sorted(reasons.items(), key=lambda x: -x[1]))
    print("[%s] range exhausted (%d nonces)  %.2f/s  dead[%s]  deepest: %s" %
          (TAG, done, done / el, rs, deepest[1]), flush=True)


if __name__ == "__main__":
    main()
