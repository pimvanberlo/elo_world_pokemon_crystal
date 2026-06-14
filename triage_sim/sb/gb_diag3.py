"""Sweep gambatte phase/offset against a recorded SameBoy reference.
  record: run nonce-0 battle on SameBoy, pickle all (in,demo,bps,out).
  replay: push each through gambatte, report divergent calls (ignoring
          stack garbage below SP).
"""
import sys, os, shutil, random, pickle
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
import gb_state

MODE = sys.argv[1]
PKL = os.path.abspath(os.environ.get("DIAG_PKL", "scratch/diag_calls.pkl"))

if MODE in ("record", "record_bgb"):
    from steered_search import BGB_CALL
    REC_CALL = BGB_CALL if MODE == "record_bgb" else SB_CALL
    calls = []
    def recorder(in_save, out_save, breakpoint_list, demo=None, **kw):
        inn = open(in_save, "rb").read()
        dm = open(demo, "rb").read() if demo and os.path.exists(demo) else None
        REC_CALL(in_save, out_save, breakpoint_list, demo=demo, **kw)
        calls.append((inn, dm, list(breakpoint_list), open(out_save, "rb").read()))
    use_backend(recorder)
    work = os.path.abspath("scratch/diag3")
    shutil.rmtree(work, ignore_errors=True)
    env = Env(work)
    from utils.data import get_player_by_class_id
    env.red = get_player_by_class_id(63, 1)
    env.blue = get_player_by_class_id(64, 1)
    base = load_save(files.BASE_SAVE)
    info = bx.load_trainer_info(63, 1, base, env.out_save)
    rng = random.Random(encode_battle(63, 1, 64, 1, 0))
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
    pickle.dump(calls, open(PKL, "wb"))
    print("recorded %d calls, %d turns" % (len(calls), turn))
    sys.exit(0)

# replay mode
if MODE == "replay_sb":
    GB_CALL = SB_CALL
else:
    import gb_backend
    GB_CALL = detrng_protocol.wrap_normalized(gb_backend.call_gambatte)
calls = pickle.load(open(PKL, "rb"))
tdir = os.path.abspath("scratch/diag3_gb"); os.makedirs(tdir, exist_ok=True)
fin, fdm, fout = [os.path.join(tdir, x) for x in ("in.sn1", "in.dem", "out.sn1")]
bad = []
for ci, (inn, dm, bps, ref) in enumerate(calls):
    open(fin, "wb").write(inn)
    if dm is not None: open(fdm, "wb").write(dm)
    try:
        GB_CALL(fin, fout, bps, demo=(fdm if dm is not None else None))
    except Exception as e:
        bad.append((ci, "ERR %s" % e)); continue
    got = open(fout, "rb").read()
    co_a, ra = gb_state.parse_bess(ref)
    co_b, rb = gb_state.parse_bess(got)
    pc_a = int.from_bytes(ref[co_a+8:co_a+10], "little")
    pc_b = int.from_bytes(got[co_b+8:co_b+10], "little")
    sp = int.from_bytes(ref[co_a+18:co_a+20], "little")
    msgs = []
    if pc_a != pc_b: msgs.append("PC %04x/%04x" % (pc_a, pc_b))
    for nm in ("WRAM", "HRAM", "OAM", "SRAM"):
        (oa, sz), (ob, _) = ra[nm], rb[nm]
        da, db = ref[oa:oa+sz], got[ob:ob+sz]
        diffs = [i for i in range(sz) if da[i] != db[i]]
        if nm == "WRAM":
            # ignore dead stack below SP and the per-frame audio engine
            diffs = [i for i in diffs if (0xc000 + i) >= sp or (0xc000 + i) >= 0xc100]
            diffs = [i for i in diffs if not (0xc100 <= 0xc000 + i < 0xc300)]
        if nm == "HRAM":
            # hROMBankBackup/hVBlankCounter/hBGMapThird/hSPBuffer: ISR-time
            # scratch + frame parity counters, gameplay-neutral
            diffs = [i for i in diffs if 0xff80 + i not in (0xff8a, 0xff9b, 0xffd5, 0xffd9)]
        if diffs:
            ex = " ".join("%04x:%02x/%02x" % ({"WRAM":0xc000,"HRAM":0xff80,"OAM":0xfe00,"SRAM":0}[nm]+i, da[i], db[i]) for i in diffs[:6])
            msgs.append("%s[%d] %s" % (nm, len(diffs), ex))
    if msgs:
        bad.append((ci, "; ".join(msgs)))
label = sys.argv[2] if len(sys.argv) > 2 else "?"
print("CONFIG %-22s divergent=%d/%d  %s" %
      (label, len(bad), len(calls), "  ".join("c%d(%s)" % (ci, m[:60]) for ci, m in bad[:6])))
