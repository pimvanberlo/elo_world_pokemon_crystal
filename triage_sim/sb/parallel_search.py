"""Parallel Red-vs-Blue search: N sb_search.py workers over disjoint nonce ranges.

  py -3.10 triage_sim/sb/parallel_search.py [procs] [start] [count_per_proc]

Logs to triage_sim/sb/search_logs/worker_<i>.log. Prints aggregate progress and
halts everything when any worker reports a Blue win.
"""
import sys, os, time, subprocess, glob, re

PROCS = int(sys.argv[1]) if len(sys.argv) > 1 else 10
START = int(sys.argv[2]) if len(sys.argv) > 2 else 0
PER_PROC = int(sys.argv[3]) if len(sys.argv) > 3 else 1000000

ROOT = os.getcwd()
LOGDIR = os.path.join(ROOT, "triage_sim", "sb", "search_logs")
os.makedirs(LOGDIR, exist_ok=True)

workers = []
for i in range(PROCS):
    lo = START + i * PER_PROC
    log = open(os.path.join(LOGDIR, "worker_%d.log" % i), "a", buffering=1)
    p = subprocess.Popen(
        [sys.executable, "triage_sim/sb/sb_search.py", str(lo), str(PER_PROC)],
        stdout=log, stderr=subprocess.STDOUT, cwd=ROOT)
    workers.append((p, log, lo))
    print("worker %d: nonces %d..%d (pid %d)" % (i, lo, lo + PER_PROC - 1, p.pid), flush=True)

t0 = time.time()
try:
    while True:
        time.sleep(30)
        done = 0
        win = None
        for f in glob.glob(os.path.join(LOGDIR, "worker_*.log")):
            txt = open(f, encoding="utf-8", errors="ignore").read()
            done += len(re.findall(r"winner=", txt))
            m = re.search(r"BLUE WIN FOUND: nonce=(\d+) hashid=(\S+)", txt)
            if m:
                win = (m.group(1), m.group(2), f)
        el = time.time() - t0
        rate = done / el if el else 0
        print("[%.0fmin] %d battles  %.2f/s  (~%dk/day)" % (el / 60, done, rate, int(rate * 86.4)), flush=True)
        if win:
            print("\n*** BLUE WIN: nonce=%s hashid=%s (%s) ***" % win, flush=True)
            break
        if all(p.poll() is not None for p, _, _ in workers):
            print("all workers finished, no Blue win in range", flush=True)
            break
finally:
    for p, log, _ in workers:
        if p.poll() is None:
            p.terminate()
        log.close()
