"""Scan emulator battles for one where Pidgeot beats Pikachu, FAST: abort a
battle the instant Pidgeot faints (it can no longer have beaten Pikachu), so
the ~99.98% of losses cost only a few turns. Stop at the first success (played
to conclusion to see how far Blue got) or after a battle budget.

  py -3.10 triage_sim/sb/find_pidgeot_beats_pikachu.py [start] [budget]
Uses bluep orientation: player = Blue (Pidgeot lead), enemy = Red (Pikachu lead).
"""
import sys, os, time, random, shutil
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detrng_protocol
os.environ.setdefault("FAST_UI", "1")
rom = detrng_protocol.install(); os.environ["SB_ROM"] = rom
import battle_x_as_crystal as bx
import constants.file_paths as files, constants.memory as memory
import utils.data as udata
from utils.files import write_file, load_save
from utils.demos import generate_demo
from utils.hashids import encode_battle, prettify_hashid
import steered_search
from steered_search import Env, PlanRNG, decide_red_action, party_state, use_backend, P_HP, O_HP
import gb_backend
detrng_protocol.install_anims_off(bx)
use_backend(detrng_protocol.wrap_normalized(gb_backend.call_gambatte))

RED, BLUE = (63, 1), (64, 1)
P_CLS, E_CLS = BLUE, RED          # bluep: player=Blue, enemy=Red
BATTLEMENU = 0x6139
MON_LEN = 48
START = int(sys.argv[1]) if len(sys.argv) > 1 else 30000000
BUDGET = int(sys.argv[2]) if len(sys.argv) > 2 else 100000
PIDGEOT_HP = P_HP + 0 * MON_LEN   # Blue slot 0
PIKACHU_HP = O_HP + 0 * MON_LEN   # Red (enemy) slot 0

INTRO_CACHE = os.path.abspath("scratch/fair_cache_bluep_fast")
os.makedirs(INTRO_CACHE, exist_ok=True)
TINFO = os.path.join(INTRO_CACHE, "trainer_info.bin")

def mon_hp(save, addr):
    v = save.get_value(memory.MemoryAddress(addr, 2)); return (v[0] << 8) | v[1]

def get_info(env):
    if os.path.exists(TINFO):
        from utils.besssave import BessSave
        return BessSave(bytearray(open(TINFO, "rb").read()))
    info = bx.load_trainer_info(P_CLS[0], P_CLS[1], load_save(files.BASE_SAVE), env.out_save)
    open(TINFO, "wb").write(bytes(info.save)); return info

def setup_intro(env, info, nonce, rng):
    init_pair = (rng.randint(0, 255), rng.randint(0, 255)); textbox = rng.randint(0, 8)
    key = "%02x%02x_%d" % (init_pair[0], init_pair[1], textbox)
    cf = os.path.join(INTRO_CACHE, key + ".st")
    if os.path.exists(cf):
        open(env.bsave, "wb").write(open(cf, "rb").read())
    else:
        b = bx.set_up_battle_save(load_save(files.BASE_SAVE), info, E_CLS[0], E_CLS[1], "MALE",
                                  PlanRNG([init_pair[0], init_pair[1], textbox]))
        write_file(env.bsave, b); write_file(env.demo, generate_demo([]))
        s = steered_search.run_main_segment(env)
        if s.get_program_counter() != BATTLEMENU: return False
        open(cf, "wb").write(open(env.bsave, "rb").read())
    return True

def main():
    work = os.path.abspath("scratch/findpbp_%d" % START); shutil.rmtree(work, ignore_errors=True)
    env = Env(work)
    env.red = udata.get_player_by_class_id(*P_CLS); env.blue = udata.get_player_by_class_id(*E_CLS)
    info = get_info(env)
    t0 = time.time(); scanned = 0; successes = 0; abort_turns = 0
    for nonce in range(START, START + BUDGET):
        rng = random.Random(encode_battle(P_CLS[0], P_CLS[1], E_CLS[0], E_CLS[1], nonce))
        rng.randint(0, 999999999)
        if not setup_intro(env, info, nonce, rng):
            continue
        save = load_save(env.bsave)
        its = bytes(info.get_value(memory.wEnemyTrainerItems))
        scanned += 1
        beat = False; trace = []
        for turn in range(120):
            pair = (rng.randint(0, 255), rng.randint(0, 255))
            try:
                seq, its, act = decide_red_action(env, save, its, pair)
            except Exception:
                break
            open(env.demo, "wb").write(seq)
            try:
                save = steered_search.run_main_segment(env)
            except Exception:
                break
            pc = save.get_program_counter()
            bf = party_state(save, P_HP)[1]; rf = party_state(save, O_HP)[1]
            trace.append("T%d Blue->%s  (RedKO'd=%d BlueKO'd=%d)" % (turn, act, rf, bf))
            if pc == memory.breakpoints["LostBattle"]:   # player(Blue) lost
                break
            if pc == memory.breakpoints["WinTrainerBattle"]:  # player(Blue) won
                rf = 6; break
            pk = mon_hp(save, PIKACHU_HP); pg = mon_hp(save, PIDGEOT_HP)
            if pk == 0:                       # Pikachu fainted while Pidgeot alive -> success
                beat = True
                if successes == 0:
                    continue                  # play this first one to conclusion
                else:
                    break
            if pg == 0:                       # Pidgeot fainted first -> abort
                abort_turns += turn + 1
                break
        if beat:
            successes += 1
            if successes == 1:
                hashid = encode_battle(P_CLS[0], P_CLS[1], E_CLS[0], E_CLS[1], nonce)
                print("\n*** FIRST: Pidgeot beat Pikachu @ nonce=%d  code=%s ***" %
                      (nonce, prettify_hashid(hashid)), flush=True)
                print("   Blue KO'd %d of Red's 6; %s after %d turns" %
                      (rf, "BLUE WON" if rf == 6 else "Blue then lost", len(trace)))
                for t in trace: print("   " + t)
                print("\nscanned %d battles, %d with Pidgeot-beats-Pikachu, in %.0fs" %
                      (scanned, successes, time.time() - t0), flush=True)
                return
        if scanned % 100 == 0:
            el = time.time() - t0
            with open(os.path.abspath("scratch/findpbp_progress_%d.txt" % START), "w") as pf:
                pf.write("scanned=%d successes=%d batt/s=%.2f elapsed=%.0fs\n" %
                         (scanned, successes, scanned / el, el))
                pf.flush()
    print("\nbudget exhausted: scanned %d, Pidgeot beat Pikachu in %d (%.4f%%), %.0fs" %
          (scanned, successes, 100.0 * successes / max(scanned, 1), time.time() - t0), flush=True)

if __name__ == "__main__":
    main()
