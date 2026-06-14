"""Gate 5: full fair battles, SameBoy vs Gambatte, per-segment state digests.
Replicates fair_hunt.run_nonce (redp orientation, no intro cache) and runs
each nonce under both backends, comparing PC + WRAM/HRAM digests after every
emulated segment plus the final verdict."""
import sys, os, random, shutil, hashlib
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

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
import gb_backend
import gb_state

detrng_protocol.install_anims_off(bx)
GB_CALL = detrng_protocol.wrap_normalized(gb_backend.call_gambatte)

RED, BLUE = (63, 1), (64, 1)
P_CLS, E_CLS = RED, BLUE
BATTLEMENU = 0x6139

digests = []
states = []
def logged(fn):
    def w(in_save, out_save, breakpoint_list, demo=None, **kw):
        fn(in_save, out_save, breakpoint_list, demo=demo, **kw)
        raw = open(out_save, "rb").read()
        co, regions = gb_state.parse_bess(raw)
        pc = int.from_bytes(raw[co+8:co+10], "little")
        h = hashlib.sha1()
        off, sz = regions["WRAM"]
        # skip stack page (c000-c0ff), audio engine (c100-c2ff), and the
        # frame-parity counters wTextDelayFrames / wGameTimeSeconds+Frames
        wram = bytearray(raw[off:off+sz])
        for skip in (0xcfb2, 0xd4c3, 0xd4c4, 0xd4c5, 0xd4c6, 0xd4c7, 0xd4c8):
            wram[skip - 0xc000] = 0
        h.update(bytes(wram[0x300:]))
        off, sz = regions["HRAM"]
        hram = raw[off:off+sz]               # ff80..fffe
        h.update(hram[0x20:0x30])            # joypad latches ffa0-ffaf
        h.update(hram[0x61:0x63])            # hRandomAdd/hRandomSub
        off, sz = regions["SRAM"]
        h.update(raw[off:off+sz])
        digests.append((pc, h.hexdigest()[:12]))
        states.append(raw)
    return w


def run_nonce(env, info, nonce):
    hashid = encode_battle(P_CLS[0], P_CLS[1], E_CLS[0], E_CLS[1], nonce)
    rng = random.Random(hashid)
    rng.randint(0, 999999999)
    init_pair = (rng.randint(0, 255), rng.randint(0, 255))
    textbox = rng.randint(0, 8)
    base = load_save(files.BASE_SAVE)
    battle = bx.set_up_battle_save(base, info, E_CLS[0], E_CLS[1], "MALE",
                                   PlanRNG([init_pair[0], init_pair[1], textbox]))
    write_file(env.bsave, battle)
    write_file(env.demo, generate_demo([]))
    save = steered_search.run_main_segment(env)
    if save.get_program_counter() != BATTLEMENU:
        return ("DEAD", "intro", 0)
    items = bytes(info.get_value(memory.wEnemyTrainerItems))
    for turn in range(120):
        pair = (rng.randint(0, 255), rng.randint(0, 255))
        seq, items, act = decide_red_action(env, save, items, pair)
        open(env.demo, "wb").write(seq)
        save = steered_search.run_main_segment(env)
        pc = save.get_program_counter()
        if pc == memory.breakpoints["LostBattle"]:
            return ("BLUEWIN", "end", turn)
        if pc == memory.breakpoints["WinTrainerBattle"]:
            return ("REDWIN", "end", turn)
    return ("CAP", "cap", 120)


def run_with(backend, label, nonces):
    global digests, states
    use_backend(logged(backend))
    work = os.path.abspath("scratch/gate5_" + label)
    shutil.rmtree(work, ignore_errors=True)
    env = Env(work)
    from utils.data import get_player_by_class_id
    env.red = get_player_by_class_id(*P_CLS)
    env.blue = get_player_by_class_id(*E_CLS)
    base = load_save(files.BASE_SAVE)
    info = bx.load_trainer_info(P_CLS[0], P_CLS[1], base, env.out_save)
    results = {}
    for nonce in nonces:
        digests = []
        states = []
        import time
        t0 = time.time()
        res = run_nonce(env, info, nonce)
        results[nonce] = (res, list(digests), time.time() - t0, list(states))
        print("  [%s] nonce=%d %s turns=%d segs=%d %.1fs" %
              (label, nonce, res[0], res[2], len(digests), time.time() - t0), flush=True)
    return results


if __name__ == "__main__":
    from steered_search import BGB_CALL
    nonces = [int(x) for x in sys.argv[1:]] or [0, 1, 2, 3, 4]
    print("=== BGB reference (canon) ===", flush=True)
    sb = run_with(BGB_CALL, "bgb", nonces)
    print("=== Gambatte ===", flush=True)
    gb = run_with(GB_CALL, "gb", nonces)
    print("=== COMPARE ===", flush=True)
    all_ok = True
    for n in nonces:
        (rs, ds, ts, ss), (rg, dg, tg, sg) = sb[n], gb[n]
        match = rs == rg and ds == dg
        all_ok &= match
        print("nonce=%d  %s  verdict %s/%s  segs %d/%d  digests %s  speed %.1fx" %
              (n, "MATCH" if match else "** MISMATCH **", rs[0], rg[0],
               len(ds), len(dg), "identical" if ds == dg else "DIFFER", ts / max(tg, 1e-9)))
        if ds != dg:
            for i, (a, b) in enumerate(zip(ds, dg)):
                if a != b:
                    print("   first divergence at segment %d: sb=%r gb=%r" % (i, a, b))
                    ra, rb = ss[i], sg[i]
                    co_a, reg_a = gb_state.parse_bess(ra)
                    co_b, reg_b = gb_state.parse_bess(rb)
                    sp = int.from_bytes(ra[co_a+18:co_a+20], "little")
                    for nm in ("WRAM", "HRAM", "SRAM"):
                        (oa, sz2), (ob, _) = reg_a[nm], reg_b[nm]
                        da, db = ra[oa:oa+sz2], rb[ob:ob+sz2]
                        base = {"WRAM": 0xc000, "HRAM": 0xff80, "SRAM": 0}[nm]
                        out = []
                        for k in range(sz2):
                            if da[k] == db[k]:
                                continue
                            v = base + k
                            if nm == "WRAM" and (v < sp or 0xc100 <= v < 0xc300 or v == 0xcfb2 or 0xd4c3 <= v <= 0xd4c8):
                                continue
                            if nm == "HRAM" and v in (0xff8a, 0xff9b, 0xffd5, 0xffd9):
                                continue
                            out.append("%04x:%02x/%02x" % (v, da[k], db[k]))
                        if out:
                            print("      %s[%d]: %s" % (nm, len(out), " ".join(out[:14])))
                    break
            else:
                print("   length mismatch: %d vs %d" % (len(ds), len(dg)))
    print("GATE5: %s" % ("PASSED" if all_ok else "FAILED"))
