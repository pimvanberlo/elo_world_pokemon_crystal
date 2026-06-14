"""Minimal battle-harness pieces shared by the detRNG replay.

Extracted from the search tooling, trimmed to exactly what replaying a recorded
plan needs: set up the detRNG protocol, run one battle segment in BGB, and
reproduce Red's AI decision each turn. No SameBoy/DLL dependency, the default
backend is BGB (bgb.exe ships with the repo).

Run scripts that import this from the repo root.
"""
import os, sys, shutil

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import detrng_protocol
# Patch the ROM (Random -> deterministic LCG) and redirect RNG seeding to HRAM.
# Idempotent; safe to call from any entry point before the battle is built.
ROM_IMAGE = detrng_protocol.install()
os.environ.setdefault("SB_ROM", ROM_IMAGE)

import battle_x_as_crystal as bx
import constants.file_paths as files
import constants.memory as memory
from constants.memory import MemoryAddress
from utils.files import write_file, load_save, get_current_pokemon_index
from utils.demos import generate_demo, select_move, choose_pokemon, select_item, select_switch
from utils.data import get_player_by_class_id
import utils.bgb as ub

# Battle animations off (a normal in-game option), the plans were recorded
# with this set, so the replay must use it too.
detrng_protocol.install_anims_off(bx)

# Backend used for the main battle segment. Default is BGB, wrapped so every
# in-state is normalized (gameplay-neutral volatile machine state zeroed), the
# detRNG protocol requires this for emulator-independent reproduction.
call_backend = detrng_protocol.wrap_normalized(ub.call_bgb)


def use_backend(fn):
    global call_backend
    call_backend = fn


# Symbol table (label -> (bank, addr)), parsed straight from the disassembly's
# .sym file, same source the emulator backends use, no DLL required.
def _load_symbols(path):
    sym = {}
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            line = line.strip()
            if not line or ":" not in line.split(" ")[0]:
                continue
            ba, _, name = line.partition(" ")
            name = name.strip()
            try:
                bank, addr = ba.split(":")
                sym.setdefault(name, (int(bank, 16), int(addr, 16)))
            except ValueError:
                pass
    return sym


SYM = _load_symbols(os.path.join(os.getcwd(), "static_files", files.MEMORY_MAP_NAME))
P_HP = SYM["wPartyMon1HP"][1]
O_HP = SYM["wOTPartyMon1HP"][1]
MON_LEN = 48


class PlanRNG:
    """Replays a fixed queue of RNG bytes (the plan's recorded values)."""
    def __init__(self, pair): self.q = list(pair)
    def randint(self, a, b): return self.q.pop(0) if self.q else a
    def random(self): return 0.0


def inject_stream(path, pair):
    """Write the two steered RNG bytes for a turn into the battle save's HRAM."""
    data = bytearray(open(path, "rb").read())
    co = detrng_protocol._bess_core_offset(data)
    hram = int.from_bytes(data[co + 188:co + 192], "little")
    data[hram + 0x61] = pair[0]
    data[hram + 0x62] = pair[1]
    open(path, "wb").write(data)


def party_state(save, base_addr):
    hps = []
    for i in range(6):
        v = save.get_value(MemoryAddress(base_addr + i * MON_LEN, 2))
        hps.append((v[0] << 8) | v[1])
    return sum(hps), sum(1 for h in hps if h == 0)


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


def run_main_segment(env, **kw):
    clocks = load_save(env.bsave).get_total_clocks()
    cond = f"TOTALCLKS!=${clocks:x}"
    call_backend(env.bsave, env.bsave,
                 [f'BattleMenu/{cond}', f'SetUpBattlePartyMenu/{cond}',
                  f'WinTrainerBattle/{cond}', f'LostBattle/{cond},'],
                 demo=env.demo, **kw)
    return load_save(env.bsave)


def decide_red_action(env, save, items, ai_pair):
    """Run Red's AI eval (consuming the plan's ai bytes) and build the next demo.
    Returns (seq_bytes, items_after, act), mirrors run_one_battle's branches."""
    pc = save.get_program_counter()
    if pc == memory.breakpoints["SetUpBattlePartyMenu"]:
        ai = bx.get_ai_action(battle_save=save, base_save=files.BASE_SWITCH_SAVE,
                              working_save=env.ai_in, out_save=env.ai_out,
                              trainer=(env.red["class"], env.red["instance"]), rng=PlanRNG(ai_pair))
        target = ai.get_value(memory.wCurPartyMon)[0]
        return bytes(choose_pokemon(get_current_pokemon_index(save), target)), bytes(items), ("FORCE_SWITCH", int(target))

    ai = bx.get_ai_action(battle_save=save, base_save=files.BASE_AI_SAVE,
                          working_save=env.ai_in, out_save=env.ai_out,
                          trainer=(env.red["class"], env.red["instance"]),
                          current_player_items=bytearray(items), rng=PlanRNG(ai_pair))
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
