"""Run the triage sim sharded across cores and aggregate the results
(rf histogram + win counts + move/switch behavior tallies).

  py -3.10 triage_sim/run_sharded.py <total_battles> [shards]

Writes the summed behavior dump to scratch/sim_behavior.txt (so
triage_sim/sb/measure_table.py can render the sim-vs-emulator table) and
prints the combined outcome.
"""
import os, sys, subprocess, collections, time

ROOT = os.getcwd()
EXE = os.path.join(ROOT, "triage_sim", "triage.exe")
TOTAL = int(sys.argv[1]) if len(sys.argv) > 1 else 200_000_000
SHARDS = int(sys.argv[2]) if len(sys.argv) > 2 else (os.cpu_count() or 8)

per = TOTAL // SHARDS
plan = []                      # (count, offset)
off = 0
for k in range(SHARDS):
    n = per + (TOTAL - per * SHARDS if k == SHARDS - 1 else 0)
    plan.append((n, off)); off += n

print("launching %d shards x ~%d battles (%d total)" % (SHARDS, per, TOTAL), flush=True)
t0 = time.time()
procs = [(subprocess.Popen([EXE, str(n), str(o)], stdout=subprocess.PIPE, text=True), n, o)
         for (n, o) in plan]

rf = collections.Counter()
red = blue = draw = 0
mv = {"RED": collections.Counter(), "BLUE": collections.Counter()}
item = {"RED": 0, "BLUE": 0}
sw = {"RED": collections.Counter(), "BLUE": collections.Counter()}
beh_battles = 0
wins = []

for p, n, o in procs:
    out, _ = p.communicate()
    for ln in out.splitlines():
        s = ln.split()
        if not s:
            continue
        if ln.startswith("WIN @"):
            wins.append(ln)
        elif len(s) >= 4 and s[1] == "Red" and s[2] == "left:":
            rf[int(s[0])] += int(s[3])
        elif s[0] == "RED" and s[1] == "wins:":
            red += int(s[2])
        elif s[0] == "BLUE" and s[1] == "wins:":
            blue += int(s[2])
        elif s[0] == "DRAWS:":
            draw += int(s[1])
        elif s[0] == "#BEHAVIOR":
            beh_battles += int(s[2].split("=")[1])
        elif s[0] == "#MOVE":
            mv[s[1]][s[2]] += int(s[3])
        elif s[0] == "#ITEM":
            item[s[1]] += int(s[3])
        elif s[0] == "#SWITCH":
            sw[s[1]]["%s %s %s" % (s[1], s[2], s[3])] += int(s[4])

el = time.time() - t0
N = red + blue + draw
print("\n=== %d battles in %.1fs (%.0f/s aggregate) ===" % (N, el, N / el))
print("RED  wins: %d (%.6f%%)" % (red, 100.0 * red / N))
print("BLUE wins: %d (%.6f%%)" % (blue, 100.0 * blue / N))
print("DRAWS:     %d" % draw)
print("\nRed survivors at end (0 = Blue won):")
for k in range(7):
    print("  %d Red left: %12d  (%.5f%%)   [Blue KO'd %d]" % (k, rf[k], 100.0 * rf[k] / N, 6 - k))
if wins:
    print("\n*** %d BLUE WIN(S) ***" % len(wins))
    for w in wins[:20]:
        print("  " + w)

# re-emit summed behavior so measure_table.py can render the comparison
with open(os.path.join(ROOT, "scratch/sim_behavior.txt"), "w") as f:
    f.write("#BEHAVIOR rf<=3 battles=%d\n" % beh_battles)
    for side in ("RED", "BLUE"):
        for name, c in mv[side].items():
            f.write("#MOVE %s %s %d 0\n" % (side, name, c))
        f.write("#ITEM %s FullRestore %d\n" % (side, item[side]))
        for key, c in sw[side].items():
            _, kind, mon = key.split(" ")
            f.write("#SWITCH %s %s %s %d\n" % (side, kind, mon, c))
print("\nbehavior dump -> scratch/sim_behavior.txt (run measure_table.py for the move table)")
