"""Lockstep segment replay: record all SameBoy backend calls for nonce 0,
then push each (in_save, demo) through Gambatte and diff the outputs."""
import sys, os, shutil, random, hashlib
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, "triage_sim/sb")
import detrng_protocol
rom = detrng_protocol.install()
os.environ["SB_ROM"] = rom
import battle_x_as_crystal as bx
import constants.file_paths as files
import constants.memory as memory
from utils.files import write_file, load_save
from utils.demos import generate_demo
from utils.hashids import encode_battle
import steered_search
from steered_search import Env, PlanRNG, decide_red_action, use_backend, SB_CALL
import gb_backend, gb_state
detrng_protocol.install_anims_off(bx)
GB_CALL = detrng_protocol.wrap_normalized(gb_backend.call_gambatte)

calls = []   # (in_bytes, demo_bytes, bps, out_bytes)
def recorder(in_save, out_save, breakpoint_list, demo=None, **kw):
    inn = open(in_save, "rb").read()
    dm = open(demo, "rb").read() if demo and os.path.exists(demo) else None
    SB_CALL(in_save, out_save, breakpoint_list, demo=demo, **kw)
    calls.append((inn, dm, list(breakpoint_list), open(out_save, "rb").read()))

use_backend(recorder)
work = os.path.abspath("scratch/diag2")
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
save = steered_search.run_main_segment(env)
items = bytes(info.get_value(memory.wEnemyTrainerItems))
for turn in range(120):
    pair = (rng.randint(0, 255), rng.randint(0, 255))
    seq, items, act = decide_red_action(env, save, items, pair)
    open(env.demo, "wb").write(seq)
    save = steered_search.run_main_segment(env)
    pc = save.get_program_counter()
    if pc in (memory.breakpoints["LostBattle"], memory.breakpoints["WinTrainerBattle"]):
        break
print("recorded %d backend calls" % len(calls), flush=True)

# replay each through gambatte
tdir = os.path.abspath("scratch/diag2_gb"); os.makedirs(tdir, exist_ok=True)
fin, fdm, fout = [os.path.join(tdir, x) for x in ("in.sn1", "in.dem", "out.sn1")]
import sb_backend
rev = {}
for name, (bank, addr) in sb_backend.SYM.items():
    if 0xc000 <= addr < 0xe000:
        rev.setdefault(addr, name)
syms_sorted = sorted(rev)
import bisect
nbad = 0
for ci, (inn, dm, bps, ref) in enumerate(calls):
    open(fin, "wb").write(inn)
    if dm is not None: open(fdm, "wb").write(dm)
    try:
        GB_CALL(fin, fout, bps, demo=(fdm if dm is not None else None))
    except Exception as e:
        print("call %d: GB error %s" % (ci, e)); nbad += 1; continue
    got = open(fout, "rb").read()
    co_a, ra = gb_state.parse_bess(ref)
    co_b, rb = gb_state.parse_bess(got)
    pc_a = int.from_bytes(ref[co_a+8:co_a+10], "little")
    pc_b = int.from_bytes(got[co_b+8:co_b+10], "little")
    msgs = []
    if pc_a != pc_b: msgs.append("PC %04x vs %04x" % (pc_a, pc_b))
    for nm in ("WRAM", "HRAM", "OAM", "SRAM"):
        (oa, sz), (ob, _) = ra[nm], rb[nm]
        da, db = ref[oa:oa+sz], got[ob:ob+sz]
        diffs = [i for i in range(sz) if da[i] != db[i]]
        if diffs:
            msgs.append("%s %d diffs" % (nm, len(diffs)))
            if nm == "WRAM":
                for i in diffs[:12]:
                    virt = 0xc000 + i
                    j = bisect.bisect_right(syms_sorted, virt) - 1
                    sa = syms_sorted[j] if j >= 0 else 0
                    msgs.append("    %04x (%s+%d): %02x vs %02x" % (virt, rev.get(sa, "?"), virt - sa, da[i], db[i]))
            elif nm == "HRAM":
                for i in diffs[:8]:
                    msgs.append("    ff%02x: %02x vs %02x" % (0x80 + i, da[i], db[i]))
    if msgs:
        nbad += 1
        print("call %d (%s, demo=%s): DIFF  %s" % (ci, bps[0].split("/")[0], "y" if dm else "-", "; ".join(msgs[:20])), flush=True)
        if nbad >= 3: break
print("done; %d divergent calls" % nbad)
