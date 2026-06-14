"""Merge emulator measurement JSONs with the sim behavior dump and print the
sim-vs-emulator comparison tables (move usage + switch-ins), per trainer.
Names are canonicalized so the sim's CamelCase joins the emulator's UPPER_SNAKE."""
import os, glob, json, collections

ROOT = os.getcwd()


def norm(name):
    n = name.upper().replace("_", "")
    if n == "PSYCHICM":
        n = "PSYCHIC"
    return n


# --- sim side (rf<=3 dump) ---
sim_mv = {"RED": collections.Counter(), "BLUE": collections.Counter()}
sim_item = {"RED": 0, "BLUE": 0}
sim_sw = {"RED": collections.Counter(), "BLUE": collections.Counter()}   # "KIND species"
sim_mv_total = {"RED": 0, "BLUE": 0}
sim_battles = 0
for ln in open(os.path.join(ROOT, "scratch/sim_behavior.txt")).read().splitlines():
    p = ln.split()
    if p[0] == "#BEHAVIOR":
        sim_battles = int(p[2].split("=")[1])
    elif p[0] == "#MOVE":
        sim_mv[p[1]][norm(p[2])] += int(p[3]); sim_mv_total[p[1]] += int(p[3])
    elif p[0] == "#ITEM":
        sim_item[p[1]] = int(p[3])
    elif p[0] == "#SWITCH":
        kind = {"VOLUNTARY": "voluntary", "REPLACE": "replace", "FORCED": "forced"}[p[2].upper()]
        sim_sw[p[1]]["%s %s" % (kind, norm(p[3]))] += int(p[4])

# --- emulator side ---
emu_mv = {"redp": collections.Counter(), "bluep": collections.Counter()}
emu_sw = {"redp": collections.Counter(), "bluep": collections.Counter()}
emu_item = {"redp": 0, "bluep": 0}
emu_battles = {"redp": 0, "bluep": 0}
emu_rf = {"redp": collections.Counter(), "bluep": collections.Counter()}
for f in glob.glob(os.path.join(ROOT, "triage_sim/sb/fair_logs/measure_m_*.json")):
    d = json.load(open(f)); o = d["orient"]
    for k, v in d["moves"].items():
        emu_mv[o][norm(k)] += v
    for k, v in d["switches"].items():
        kind, sp = k.split(" ", 1)
        emu_sw[o]["%s %s" % ("voluntary" if kind == "SWITCH" else "replace", norm(sp))] += v
    emu_item[o] += d["items"]; emu_battles[o] += d["battles"]
    for k, v in d["rf_hist"].items():
        emu_rf[o][int(k)] += v

SIDE = {"RED": "redp", "BLUE": "bluep"}
for side in ("RED", "BLUE"):
    o = SIDE[side]
    emv, smv = emu_mv[o], sim_mv[side]
    emtot = sum(emv.values()) or 1
    stot = sim_mv_total[side] or 1
    eb = emu_battles[o] or 1
    print("\n" + "=" * 64)
    print("  %s -- MOVE USAGE   (%% of moves chosen)" % side)
    print("  sim: %d battles (rf<=3)   emu: %d battles  rf_hist=%s" %
          (sim_battles, emu_battles[o], dict(sorted(emu_rf[o].items()))))
    print("=" * 64)
    print("  %-13s %8s %8s   %7s" % ("move", "sim%", "emu%", "delta"))
    for m in sorted(set(smv) | set(emv), key=lambda m: -(emv.get(m, 0) / emtot)):
        sp = 100.0 * smv.get(m, 0) / stot
        ep = 100.0 * emv.get(m, 0) / emtot
        if sp < 0.1 and ep < 0.1:
            continue
        print("  %-13s %7.2f%% %7.2f%%   %+6.2f" % (m, sp, ep, ep - sp))
    print("  Full Restore uses/battle:  sim %.3f   emu %.3f" %
          (sim_item[side] / sim_battles, emu_item[o] / eb))

    print("  --- switch-ins per battle (who the trainer sends in) ---")
    print("  %-26s %8s %8s" % ("kind / mon", "sim", "emu"))
    keys = sorted(set(sim_sw[side]) | set(emu_sw[o]))
    for k in keys:
        sv = sim_sw[side].get(k, 0) / sim_battles
        ev = emu_sw[o].get(k, 0) / eb
        if sv < 0.005 and ev < 0.005:
            continue
        print("  %-26s %8.3f %8.3f" % (k, sv, ev))
