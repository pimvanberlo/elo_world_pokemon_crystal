"""Per-call: in-state LY/STAT-mode vs divergence, for the recorded reference."""
import sys, os, pickle
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, "triage_sim/sb")
import detrng_protocol
rom = detrng_protocol.install()
os.environ["SB_ROM"] = rom
import gb_backend, gb_state
GB_CALL = detrng_protocol.wrap_normalized(gb_backend.call_gambatte)
calls = pickle.load(open(os.path.abspath("scratch/diag_calls.pkl"), "rb"))
tdir = os.path.abspath("scratch/diag3_gb"); os.makedirs(tdir, exist_ok=True)
fin, fdm, fout = [os.path.join(tdir, x) for x in ("in.sn1", "in.dem", "out.sn1")]
for ci, (inn, dm, bps, ref) in enumerate(calls):
    co, _ = gb_state.parse_bess(inn)
    ly, stat = inn[co+24+0x44], inn[co+24+0x41] & 3
    halted = inn[co+22]
    open(fin, "wb").write(inn)
    if dm is not None: open(fdm, "wb").write(dm)
    try:
        GB_CALL(fin, fout, bps, demo=(fdm if dm is not None else None))
    except Exception as e:
        print("c%-2d ly=%3d mode=%d halt=%d ERR %s" % (ci, ly, stat, halted, e)); continue
    got = open(fout, "rb").read()
    co_a, ra = gb_state.parse_bess(ref)
    co_b, rb = gb_state.parse_bess(got)
    sp = int.from_bytes(ref[co_a+18:co_a+20], "little")
    ndiff = 0; detail = []
    for nm in ("WRAM", "HRAM"):
        (oa, sz), (ob, _) = ra[nm], rb[nm]
        da, db = ref[oa:oa+sz], got[ob:ob+sz]
        base = 0xc000 if nm == "WRAM" else 0xff80
        for i in range(sz):
            if da[i] != db[i]:
                v = base + i
                if nm == "WRAM" and v < sp:      # dead stack
                    continue
                if nm == "WRAM" and 0xc100 <= v < 0xc300:   # audio
                    continue
                if nm == "HRAM" and v in (0xff9b, 0xffd5):  # vbl ctr, bgmap third
                    continue
                ndiff += 1
                if len(detail) < 4: detail.append("%04x:%02x/%02x" % (v, da[i], db[i]))
    out_ly_a = ref[co_a+24+0x44]
    out_ly_b = got[co_b+24+0x44]
    print("c%-2d in(ly=%3d mode=%d halt=%d) out_ly sb=%3d gb=%3d  %s %s" %
          (ci, ly, stat, halted, out_ly_a, out_ly_b,
           "CLEAN" if ndiff == 0 else "DIFF[%d]" % ndiff, " ".join(detail)), flush=True)
