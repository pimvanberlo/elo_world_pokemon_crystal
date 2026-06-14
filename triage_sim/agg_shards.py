"""Aggregate scratch/shard_*.txt from a sharded triage run."""
import os, glob, collections
ROOT = os.getcwd()
rf = collections.Counter(); red = blue = draw = 0
mv = {"RED": collections.Counter(), "BLUE": collections.Counter()}
item = {"RED": 0, "BLUE": 0}; sw = {"RED": collections.Counter(), "BLUE": collections.Counter()}
wins = []
dp = [0, 0]   # [red<=1 battles, pidgeot-KO-pikachu]
files = sorted(glob.glob(os.path.join(ROOT, "scratch/shard_*.txt")))
for f in files:
    for ln in open(f):
        s = ln.split()
        if not s: continue
        if ln.startswith("WIN @"): wins.append(ln.strip())
        elif len(s) >= 4 and s[1] == "Red" and s[2] == "left:": rf[int(s[0])] += int(s[3])
        elif s[0] == "RED" and s[1] == "wins:": red += int(s[2])
        elif s[0] == "BLUE" and s[1] == "wins:": blue += int(s[2])
        elif s[0] == "DRAWS:": draw += int(s[1])
        elif s[0] == "#MOVE": mv[s[1]][s[2]] += int(s[3])
        elif s[0] == "#ITEM": item[s[1]] += int(s[3])
        elif s[0] == "#SWITCH": sw[s[1]]["%s %s %s" % (s[1], s[2], s[3])] += int(s[4])
        elif s[0] == "#DEEPPIKA": dp[0] += int(s[1].split("=")[1]); dp[1] += int(s[2].split("=")[1])
N = red + blue + draw
print("shards: %d   battles: %d" % (len(files), N))
print("RED  wins: %d (%.7f%%)" % (red, 100.0*red/N))
print("BLUE wins: %d (%.7f%%)" % (blue, 100.0*blue/N))
print("DRAWS:     %d" % draw)
print("\nRed survivors at end (0 = Blue won):")
for k in range(7):
    print("  %d Red left: %14d  (%.6f%%)   [Blue KO'd %d]" % (k, rf[k], 100.0*rf[k]/N, 6-k))
if wins:
    print("\n*** %d BLUE WIN(S) ***" % len(wins))
    for w in wins[:30]: print("  " + w)
print("
=== Red lost or had 1 mon left (Blue KO'd >=5): %d battles ===" % dp[0])
print("   Pidgeot defeated Pikachu in: %d  (%.1f%%)" % (dp[1], 100.0*dp[1]/dp[0] if dp[0] else 0))
beh = sum(rf[k] for k in (3,4,5,6))   # rf<=3 regime
with open(os.path.join(ROOT, "scratch/sim_behavior.txt"), "w") as o:
    o.write("#BEHAVIOR rf<=3 battles=%d\n" % beh)
    for side in ("RED","BLUE"):
        for name,c in mv[side].items(): o.write("#MOVE %s %s %d 0\n" % (side,name,c))
        o.write("#ITEM %s FullRestore %d\n" % (side, item[side]))
        for key,c in sw[side].items():
            _,kind,mon = key.split(" "); o.write("#SWITCH %s %s %s %d\n" % (side,kind,mon,c))
print("\nbehavior -> scratch/sim_behavior.txt")
