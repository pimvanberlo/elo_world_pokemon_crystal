"""Steered search v2: CONSTRUCT a Blue-beats-Red battle by choosing injected RNG
bytes adversarially. Depth-first with backtracking + lookahead ranking +
win-oriented scoring. Every probe is a real emulated battle segment under the
detRNG protocol, so a winning plan replays EXACTLY in BGB.

  py -3.10 triage_sim/sb/steered_search.py [attempts] [K] [tag]
"""
import sys, os, json, time, random, shutil
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import detrng_protocol
rom = detrng_protocol.install()
os.environ["SB_ROM"] = rom

import battle_x_as_crystal as bx
import sb_backend
import constants.file_paths as files
import constants.memory as memory
from constants.memory import MemoryAddress
from utils.files import write_file, load_save, get_current_pokemon_index
from utils.demos import generate_demo, select_move, choose_pokemon, select_item, select_switch
from utils.data import get_player_by_class_id

import utils.bgb as ub
detrng_protocol.install_anims_off(bx)
SB_CALL = detrng_protocol.wrap_normalized(sb_backend.call_sameboy)
BGB_CALL = detrng_protocol.wrap_normalized(ub.call_bgb)
call_backend = SB_CALL

def use_backend(fn):
    """Route both the main-segment runner and get_ai_action through one backend.
    Probes use SameBoy (fast, approximate); adopted steps use BGB (canonical)."""
    global call_backend
    call_backend = fn
    bx.call_bgb = fn

SYM = sb_backend.SYM
P_HP = SYM["wPartyMon1HP"][1]
O_HP = SYM["wOTPartyMon1HP"][1]
MON_LEN = 48
# Red moves that are weak or harmless for Blue (status/setup/weak hits):
GOOD_FOR_BLUE = {204, 189, 115, 133, 173, 156, 241, 83, 240, 250}

MAX_TRIES = 3          # luck re-rolls per node before backtracking
# Max KO deficit (blueFaints - redFaints) tolerated before deep-backtracking.
# 1 = proven discipline (h2's win dipped to 1 behind, never 2).
# 0 = strict experiment: Blue must never be behind in the mon race.
DIFF_LIMIT = int(os.environ.get("STEER_DIFF_LIMIT", "1"))
# Max CONSECUTIVE turns Blue may stay behind in the KO race (0 = no limit).
# h2's winning dips lasted 1, 3 and 6 turns -- 7 lets that shape through.
BEHIND_TURNS = int(os.environ.get("STEER_BEHIND_TURNS", "0"))
SEG_BUDGET = 2600      # emulated segments per attempt before hard restart
LOOKAHEAD_TOP = 3


class PlanRNG:
    def __init__(self, pair): self.q = list(pair)
    def randint(self, a, b): return self.q.pop(0) if self.q else a
    def random(self): return 0.0


def inject_stream(path, pair):
    data = bytearray(open(path, "rb").read())
    co = detrng_protocol._bess_core_offset(data)
    hram = int.from_bytes(data[co+188:co+192], "little")
    data[hram + 0x61] = pair[0]
    data[hram + 0x62] = pair[1]
    open(path, "wb").write(data)


def party_state(save, base_addr):
    hps = []
    for i in range(6):
        v = save.get_value(MemoryAddress(base_addr + i * MON_LEN, 2))
        hps.append((v[0] << 8) | v[1])
    return sum(hps), sum(1 for h in hps if h == 0)


def battle_score(save, red_hp0, blue_hp0, act):
    """Win-oriented: all that matters is Red losing mons. Blue losses cost little."""
    red_hp, red_f = party_state(save, P_HP)
    blue_hp, blue_f = party_state(save, O_HP)
    p_mon, _ = bx.get_battle_mons(save)
    pressure = 1.0 - (p_mon[1] / max(p_mon[2], 1))      # Red active mon damage
    sc = (6.0 * red_f + 3.0 * (1 - red_hp / red_hp0) + 0.8 * pressure
          - 1.2 * blue_f - 0.6 * (1 - blue_hp / blue_hp0))
    if act and act[0] == "MOVE" and act[1] in GOOD_FOR_BLUE:
        sc += 0.45
    elif act and act[0] == "ITEM":
        sc -= 0.5
    return sc, red_f, blue_f


class Env:
    def __init__(self, work):
        sdir = f"{work}/saves"; ddir = f"{work}/demo"
        for d in (sdir, ddir): os.makedirs(d, exist_ok=True)
        self.out_save = f"{sdir}/{files.OUT_SAVE}"; self.ai_in = f"{sdir}/{files.AI_INPUT_SAVE}"
        self.ai_out = f"{sdir}/{files.AI_OUTPUT_SAVE}"; self.bsave = f"{sdir}/{files.BATTLE_SAVE}"
        self.demo = f"{ddir}/{files.OUT_DEMO}"
        self.sdir = sdir
        shutil.copyfile(files.ROM_IMAGE, f"{sdir}/{files.ROM_NAME}")
        shutil.copyfile(files.MEMORY_MAP, f"{sdir}/{files.MEMORY_MAP_NAME}")
        shutil.copyfile(files.CAL_PATCH, f"{sdir}/{files.CHEAT_NAME}")
        self.red = get_player_by_class_id(63, 1)
        self.blue = get_player_by_class_id(64, 1)
        self.segs = 0
        self.red_hp0 = self.blue_hp0 = 1


def run_main_segment(env):
    clocks = load_save(env.bsave).get_total_clocks()
    cond = f"TOTALCLKS!=${clocks:x}"
    call_backend(env.bsave, env.bsave,
                 [f'BattleMenu/{cond}', f'SetUpBattlePartyMenu/{cond}',
                  f'WinTrainerBattle/{cond}', f'LostBattle/{cond},'], demo=env.demo)
    env.segs += 1
    return load_save(env.bsave)


def decide_red_action(env, save, items, ai_pair):
    """Run Red's AI eval (consumes ai_pair) and build the next demo. Returns
    (seq_bytes, items_after, act) -- mirrors run_one_battle's branches."""
    pc = save.get_program_counter()
    if pc == memory.breakpoints["SetUpBattlePartyMenu"]:
        ai = bx.get_ai_action(battle_save=save, base_save=files.BASE_SWITCH_SAVE,
                              working_save=env.ai_in, out_save=env.ai_out,
                              trainer=(env.red["class"], env.red["instance"]), rng=PlanRNG(ai_pair))
        env.segs += 1
        target = ai.get_value(memory.wCurPartyMon)[0]
        return bytes(choose_pokemon(get_current_pokemon_index(save), target)), bytes(items), ("FORCE_SWITCH", int(target))

    ai = bx.get_ai_action(battle_save=save, base_save=files.BASE_AI_SAVE,
                          working_save=env.ai_in, out_save=env.ai_out,
                          trainer=(env.red["class"], env.red["instance"]),
                          current_player_items=bytearray(items), rng=PlanRNG(ai_pair))
    env.segs += 1
    ai_pc = ai.get_program_counter()
    items = bytearray(items)
    if ai_pc in memory.items:
        save.set_value([0x1], memory.wNumItems)
        item_id = memory.items[ai_pc]
        save.set_value([item_id, 0x1, 0xff], memory.wItems)
        seq = select_item(get_current_pokemon_index(save), save.get_value(memory.wCurBattleMon)[0])
        write_file(env.bsave, save)
        items[items.index(item_id)] = 0x0
        return bytes(seq), bytes(items), ("ITEM", int(item_id))
    if ai_pc == memory.breakpoints["AI_Switch"]:
        target = ai.get_value(memory.wEnemySwitchMonIndex)[0] - 1
        seq = select_switch() + choose_pokemon(get_current_pokemon_index(save), target)
        return bytes(seq), bytes(items), ("SWITCH", int(target))
    sel = ai.get_value(memory.wCurEnemyMoveNum)[0]
    seq = select_move(save.get_value(memory.wCurMoveNum)[0], sel)
    move_id = save.get_value(memory.wBattleMonMoves)[sel]
    return bytes(seq), bytes(items), ("MOVE", int(move_id))


def probe(env, node, K, rng):
    """Try K (main,ai) injections from node's state. Returns ('WIN', main, ai) or
    a list of viable candidate dicts sorted by lookahead-adjusted score."""
    cands = []
    for k in range(K):
        main_pair = (0, 0) if k == 0 else (rng.randrange(256), rng.randrange(256))
        ai_pair = (rng.randrange(256), rng.randrange(256))
        open(env.bsave, "wb").write(node["bsave"])
        open(env.demo, "wb").write(node["demo"])
        inject_stream(env.bsave, main_pair)
        try:
            save = run_main_segment(env)
            pc = save.get_program_counter()
            if pc == memory.breakpoints["LostBattle"]:
                cands.append({"main": main_pair, "ai": ai_pair, "sc": 999.0, "rf": 6, "bf": 0,
                              "bsave": b"", "demo": b"", "items": node["items"],
                              "act": ("WIN_CLAIM", 0), "final": 9999.0})
                continue
            if pc == memory.breakpoints["WinTrainerBattle"]:
                continue
            if node["turn"] == 0 and env.red_hp0 == 1:
                env.red_hp0 = max(party_state(save, P_HP)[0], 1)
                env.blue_hp0 = max(party_state(save, O_HP)[0], 1)
            seq, items_after, act = decide_red_action(env, save, node["items"], ai_pair)
            sc, rf, bf = battle_score(save, env.red_hp0, env.blue_hp0, act)
        except Exception as exc:
            dbg("probe candidate failed (%r), skipping" % (exc,))
            continue
        cands.append({"main": main_pair, "ai": ai_pair, "sc": sc, "rf": rf, "bf": bf,
                      "bsave": open(env.bsave, "rb").read(), "demo": seq,
                      "items": items_after, "act": act})
    if not cands:
        return []
    cands.sort(key=lambda c: -c["sc"])

    # Lookahead: rank the top few by actually playing one more segment (neutral pair).
    for c in cands[:LOOKAHEAD_TOP]:
        if c["act"][0] == "WIN_CLAIM":
            continue
        open(env.bsave, "wb").write(c["bsave"])
        open(env.demo, "wb").write(c["demo"])
        inject_stream(env.bsave, (0, 0))
        try:
            save = run_main_segment(env)
            pc = save.get_program_counter()
        except Exception:
            c["final"] = c["sc"] - 0.1
            continue
        if pc == memory.breakpoints["LostBattle"]:
            c["final"] = 1000.0           # adopting c lets the child win with pair (0,0)
        elif pc == memory.breakpoints["WinTrainerBattle"]:
            c["final"] = -1000.0
        else:
            sc2, _, _ = battle_score(save, env.red_hp0, env.blue_hp0, None)
            c["final"] = 0.45 * c["sc"] + 0.55 * sc2
    for c in cands[LOOKAHEAD_TOP:]:
        if "final" not in c:
            c["final"] = c["sc"] - 0.25   # un-lookaheaded: slight pessimism
    cands.sort(key=lambda c: -c["final"])
    return [c for c in cands if c["final"] > -900]


def canonical_step(env, node, main_pair, ai_pair):
    """Execute the chosen injections in REAL BGB; its outcome is the truth the
    plan records (so the plan replays in BGB by construction)."""
    use_backend(BGB_CALL)
    try:
        open(env.bsave, "wb").write(node["bsave"])
        open(env.demo, "wb").write(node["demo"])
        inject_stream(env.bsave, main_pair)
        try:
            save = run_main_segment(env)
            pc = save.get_program_counter()
            if pc == memory.breakpoints["LostBattle"]:
                return ("WIN",)
            if pc == memory.breakpoints["WinTrainerBattle"]:
                return ("DEAD",)
            if node["turn"] == 0 and env.red_hp0 == 1:
                env.red_hp0 = max(party_state(save, P_HP)[0], 1)
                env.blue_hp0 = max(party_state(save, O_HP)[0], 1)
            seq, items_after, act = decide_red_action(env, save, node["items"], ai_pair)
            sc, rf, bf = battle_score(save, env.red_hp0, env.blue_hp0, act)
        except Exception as exc:
            dbg("canonical step failed (%r) -> re-roll" % (exc,))
            return ("DEAD",)
        return ("STEP", {"bsave": open(env.bsave, "rb").read(), "demo": seq,
                         "items": items_after, "act": act, "sc": sc, "rf": rf, "bf": bf})
    finally:
        use_backend(SB_CALL)


VERBOSE = os.environ.get("STEER_VERBOSE") == "1"
def dbg(m):
    if VERBOSE:
        print(m, flush=True)


def run_attempt(idx, K, rng, work, log):
    env = Env(work)
    base = load_save(files.BASE_SAVE)
    info = bx.load_trainer_info(env.red["class"], env.red["instance"], base, env.out_save)
    env.segs += 1
    battle = bx.set_up_battle_save(base, info, env.blue["class"], env.blue["instance"],
                                   env.red["gender"], PlanRNG([0, 0]))
    items = bytes(info.get_value(memory.wEnemyTrainerItems))
    write_file(env.bsave, battle)
    write_file(env.demo, generate_demo([]))
    shutil.copyfile(files.EXP_CHEAT, f"{env.sdir}/{files.CHEAT_NAME}")

    root = {"turn": 0, "bsave": open(env.bsave, "rb").read(),
            "demo": open(env.demo, "rb").read(), "items": items, "plan": [], "tries": 0,
            "rf": 0, "bf": 0, "behind_run": 0}
    stack = [root]
    best_rf = 0
    # Adaptive budget: progress (Red faints) buys more backtracking room.
    while stack and env.segs < SEG_BUDGET + 800 * best_rf:
        node = stack[-1]
        if node["tries"] >= MAX_TRIES or node["turn"] > 90:
            stack.pop()
            dbg("att %d backtrack to depth %d (segs=%d)" % (idx, len(stack), env.segs))
            continue
        node["tries"] += 1
        result = probe(env, node, K, rng)
        if not result:
            continue                      # all candidates were Red wins: re-roll this node
        best = result[0]
        canon = canonical_step(env, node, best["main"], best["ai"])
        if canon[0] == "WIN":
            return node["plan"] + [{"turn": node["turn"], "main": list(best["main"]),
                                    "ai": list(best["ai"]), "result": "BLUE_WIN"}]
        if canon[0] == "DEAD":
            dbg("att %d turn %-3d canonical=RED-WIN, re-rolling (segs=%d)" % (idx, node["turn"], env.segs))
            continue
        cb = canon[1]
        best_rf = max(best_rf, cb["rf"])
        # Winning lines keep the KO race within 1 (observed in every win-grade
        # trace). A KO difference of 2+ against Blue is a lost cause: deep-backtrack
        # to the most recent node where the difference was <=1; if none survives,
        # the attempt ends and resets.
        behind_run = (node["behind_run"] + 1) if (cb["bf"] - cb["rf"]) >= 1 else 0
        too_long_behind = BEHIND_TURNS and behind_run > BEHIND_TURNS
        if cb["bf"] - cb["rf"] > DIFF_LIMIT or too_long_behind:
            target = 0 if too_long_behind else DIFF_LIMIT
            while stack and (stack[-1]["bf"] - stack[-1]["rf"]) > target:
                stack.pop()
            dbg("att %d DEEP-BACKTRACK to depth %d (bf%d/rf%d at turn %d) segs=%d" %
                (idx, len(stack), cb["bf"], cb["rf"], node["turn"], env.segs))
            if not stack:
                return None
            continue
        child = {"turn": node["turn"] + 1, "bsave": cb["bsave"], "demo": cb["demo"],
                 "items": cb["items"], "tries": 0, "rf": cb["rf"], "bf": cb["bf"],
                 "behind_run": behind_run,
                 "plan": node["plan"] + [{"turn": node["turn"], "main": list(best["main"]),
                                          "ai": list(best["ai"]), "act": cb["act"][0], "arg": cb["act"][1]}]}
        stack.append(child)
        note = "" if cb["act"] == best["act"] else "  (probe said %s)" % (best["act"],)
        log("att %d turn %-3d final=%+.2f redF=%d blueF=%d act=%s segs=%d%s" %
            (idx, node["turn"], best["final"], cb["rf"], cb["bf"], cb["act"], env.segs, note))
    return None


def main():
    attempts = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    K = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    tag = sys.argv[3] if len(sys.argv) > 3 else "t0"
    rng = random.Random("steer-" + tag)
    outdir = "triage_sim/sb/steered_out"
    os.makedirs(outdir, exist_ok=True)
    log = lambda m: print(m, flush=True)
    for a in range(attempts):
        work = os.path.abspath(f"scratch/steered_{tag}_{a}")
        t0 = time.time()
        try:
            plan = run_attempt(a, K, rng, work, log)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        if plan and plan[-1].get("result") == "BLUE_WIN":
            out = f"{outdir}/blue_win_plan_{tag}_{a}.json"
            json.dump(plan, open(out, "w"), indent=1)
            print("\n" + "=" * 60, flush=True)
            print("*** STEERED BLUE WIN [%s] attempt %d (%.0fs) -> %s ***" % (tag, a, time.time() - t0, out), flush=True)
            print("=" * 60, flush=True)
            return
        print("[%s] attempt %d: no win (%.0fs)" % (tag, a, time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
