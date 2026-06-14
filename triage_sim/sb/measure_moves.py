"""Measure REAL (emulator) move-usage + switch-in choices for the player-seat
trainer, over COMPLETE battles (no diff>=4 abandonment). Run redp to capture
Red's behaviour, bluep for Blue's. Mirrors fair_hunt's setup so battles are
identical to the hunt's, just played to the end and logged.

  py -3.10 triage_sim/sb/measure_moves.py <redp|bluep> <tag> <start> <count>
"""
import sys, os, time, random, shutil, json, collections
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import detrng_protocol
os.environ.setdefault("FAST_UI", "1")
rom = detrng_protocol.install()
os.environ["SB_ROM"] = rom

import battle_x_as_crystal as bx
import constants.file_paths as files
import constants.memory as memory
import utils.data as udata
from utils.files import write_file, load_save
from utils.demos import generate_demo
from utils.hashids import encode_battle
import steered_search
from steered_search import Env, PlanRNG, decide_red_action, party_state, use_backend, P_HP, O_HP
import gb_backend

detrng_protocol.install_anims_off(bx)
use_backend(detrng_protocol.wrap_normalized(gb_backend.call_gambatte))

RED, BLUE = (63, 1), (64, 1)
BATTLEMENU = 0x6139
ORIENT = sys.argv[1]; TAG = sys.argv[2]
START = int(sys.argv[3]); COUNT = int(sys.argv[4])
P_CLS, E_CLS = (RED, BLUE) if ORIENT == "redp" else (BLUE, RED)
BLUE_HP_BASE = O_HP if ORIENT == "redp" else P_HP
RED_HP_BASE = P_HP if ORIENT == "redp" else O_HP

player = udata.get_player_by_class_id(*P_CLS)
party_species = [m["species"] for m in player["pokemon"]]
def move_name(mid):
    e = udata.moves.get(mid)
    return e["name"] if e else "MOVE_%d" % mid

INTRO_CACHE = os.path.abspath("scratch/fair_cache_" + ORIENT + "_fast")
os.makedirs(INTRO_CACHE, exist_ok=True)
TINFO_CACHE = os.path.join(INTRO_CACHE, "trainer_info.bin")
OUT = os.path.abspath("triage_sim/sb/fair_logs/measure_%s.json" % TAG)

moves = collections.Counter()
switches = collections.Counter()      # key "TYPE species"
items = 0
rf_hist = collections.Counter()
battles = 0


def get_trainer_info(env):
    if os.path.exists(TINFO_CACHE):
        from utils.besssave import BessSave
        return BessSave(bytearray(open(TINFO_CACHE, "rb").read()))
    base = load_save(files.BASE_SAVE)
    info = bx.load_trainer_info(P_CLS[0], P_CLS[1], base, env.out_save)
    open(TINFO_CACHE, "wb").write(bytes(info.save))
    return info


def party_faints(save, base):
    _, f = party_state(save, base)
    return f


def run_nonce(env, info, nonce):
    global items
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
            return None
        tmp = cache_file + ".tmp%d" % os.getpid()
        open(tmp, "wb").write(open(env.bsave, "rb").read())
        os.replace(tmp, cache_file)

    save = load_save(env.bsave)
    its = bytes(info.get_value(memory.wEnemyTrainerItems))
    for turn in range(120):
        pair = (rng.randint(0, 255), rng.randint(0, 255))
        try:
            seq, its, act = decide_red_action(env, save, its, pair)
        except Exception:
            return None
        # record the player-seat action
        try:
            if act[0] == "MOVE":
                moves[move_name(act[1])] += 1
            elif act[0] == "SWITCH":
                switches["SWITCH %s" % party_species[act[1]]] += 1
            elif act[0] == "FORCE_SWITCH":
                switches["FORCE_SWITCH %s" % party_species[act[1]]] += 1
            elif act[0] == "ITEM":
                items += 1
        except Exception:
            pass
        open(env.demo, "wb").write(seq)
        try:
            save = steered_search.run_main_segment(env)
        except Exception:
            return None
        pc = save.get_program_counter()
        if pc in (memory.breakpoints["LostBattle"], memory.breakpoints["WinTrainerBattle"]):
            red_f = party_faints(save, RED_HP_BASE)
            if pc == memory.breakpoints["LostBattle"] and ORIENT == "redp":
                red_f = 6
            if pc == memory.breakpoints["WinTrainerBattle"] and ORIENT == "bluep":
                red_f = 6
            return red_f
    return party_faints(save, RED_HP_BASE)


def flush():
    json.dump({"orient": ORIENT, "battles": battles, "moves": dict(moves),
               "switches": dict(switches), "items": items, "rf_hist": dict(rf_hist)},
              open(OUT, "w"), indent=0)


def main():
    global battles
    work = os.path.abspath("scratch/measure_%s" % TAG)
    shutil.rmtree(work, ignore_errors=True)
    env = Env(work)
    env.red = udata.get_player_by_class_id(*P_CLS)
    env.blue = udata.get_player_by_class_id(*E_CLS)
    info = get_trainer_info(env)
    t0 = time.time()
    for nonce in range(START, START + COUNT):
        rf = run_nonce(env, info, nonce)
        if rf is None:
            continue
        battles += 1
        rf_hist[rf] += 1
        if battles % 100 == 0:
            flush()
            el = time.time() - t0
            print("[%s] %d battles  %.2f/s  rf_hist=%s" %
                  (TAG, battles, battles / el, dict(sorted(rf_hist.items()))), flush=True)
    flush()
    print("[%s] DONE %d battles" % (TAG, battles), flush=True)


if __name__ == "__main__":
    main()
