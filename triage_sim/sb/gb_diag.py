"""Diff the first divergent segment (intro) between SameBoy and Gambatte."""
import sys, os, shutil
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, "triage_sim/sb")
import detrng_protocol
rom = detrng_protocol.install()
os.environ["SB_ROM"] = rom
import battle_x_as_crystal as bx
import constants.file_paths as files
from utils.files import write_file, load_save
from utils.demos import generate_demo
from utils.hashids import encode_battle
import random
import steered_search
from steered_search import Env, PlanRNG, use_backend, SB_CALL
import gb_backend, gb_state
detrng_protocol.install_anims_off(bx)
GB_CALL = detrng_protocol.wrap_normalized(gb_backend.call_gambatte)

outs = {}
def run_intro(backend, label):
    use_backend(backend)
    work = os.path.abspath("scratch/diag_" + label)
    shutil.rmtree(work, ignore_errors=True)
    env = Env(work)
    from utils.data import get_player_by_class_id
    env.red = get_player_by_class_id(63, 1)
    env.blue = get_player_by_class_id(64, 1)
    base = load_save(files.BASE_SAVE)
    info = bx.load_trainer_info(63, 1, base, env.out_save)
    hashid = encode_battle(63, 1, 64, 1, 0)
    rng = random.Random(hashid)
    rng.randint(0, 999999999)
    init_pair = (rng.randint(0, 255), rng.randint(0, 255))
    textbox = rng.randint(0, 8)
    battle = bx.set_up_battle_save(base, info, 64, 1, "MALE",
                                   PlanRNG([init_pair[0], init_pair[1], textbox]))
    write_file(env.bsave, battle)
    write_file(env.demo, generate_demo([]))
    steered_search.run_main_segment(env)
    outs[label] = open(env.bsave, "rb").read()

run_intro(SB_CALL, "sb")
run_intro(GB_CALL, "gb")

# reverse-symbol map for WRAM
import sb_backend
rev = {}
for name, (bank, addr) in sb_backend.SYM.items():
    if 0xc000 <= addr < 0xe000:
        rev.setdefault((bank, addr), name)
syms_sorted = sorted({a for (_, a) in rev})

a, b = outs["sb"], outs["gb"]
for nm in ("WRAM", "HRAM", "OAM"):
    co_a, ra = gb_state.parse_bess(a)
    co_b, rb = gb_state.parse_bess(b)
    (oa, sz), (ob, _) = ra[nm], rb[nm]
    da, db = a[oa:oa+sz], b[ob:ob+sz]
    diffs = [i for i in range(sz) if da[i] != db[i]]
    print("%s: %d differing bytes" % (nm, len(diffs)))
    base_addr = {"WRAM": 0xc000, "HRAM": 0xff80, "OAM": 0xfe00}[nm]
    shown = 0
    for i in diffs:
        if shown >= 40: print("  ..."); break
        addr = base_addr + (i if nm != "WRAM" else (i % 0x1000))
        if nm == "WRAM":
            virt = 0xc000 + i if i < 0x1000 else 0xd000 + (i - 0x1000) % 0x1000
            # nearest symbol at or below
            import bisect
            j = bisect.bisect_right(syms_sorted, virt) - 1
            symaddr = syms_sorted[j] if j >= 0 else None
            names = [v for (bk, ad), v in rev.items() if ad == symaddr]
            print("  wram+%04x (virt %04x, %s+%d): %02x vs %02x" %
                  (i, virt, names[0] if names else "?", virt - (symaddr or 0), da[i], db[i]))
        else:
            print("  %s+%02x (%04x): %02x vs %02x" % (nm, i, addr, da[i], db[i]))
        shown += 1
