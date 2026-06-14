# Running the fair hunt on another PC

The export zip is self-contained: code, ROMs (incl. the patched detRNG/fast
ROMs), BGB, both emulator DLLs (no runtimes needed), and the gambatte
savestate template. Only Python is installed on the target machine.

## Install (PowerShell, on the new PC)

```powershell
# 1. Python 3.10 (the launcher `py -3.10` must work afterwards)
winget install Python.Python.3.10

# 2. Unzip the export anywhere, then from inside that folder:
py -3.10 -m pip install -r requirements.txt

# 3. Smoke test (one battle range, ~2 min; should end with
#    "range exhausted (50 nonces)" and dead[C4:...])
py -3.10 triage_sim/sb/fair_hunt.py redp smoketest 0 50
Remove-Item triage_sim/sb/fair_logs/progress_smoketest.txt

# 4. Start the fleet. THE NODE NUMBER MATTERS: it shifts the nonce ranges
#    by N*20M so PCs never scan the same seeds. First PC is node 0,
#    so the second PC is node 1 (third PC node 2, ...).
powershell -ExecutionPolicy Bypass ./start_fair.ps1 -Node 1
```

## Monitor / control

```powershell
./fair_stats.ps1 -Node 1     # dashboard (same node number!)
./stop_fair.ps1              # stop all workers (progress persists)
./start_fair.ps1 -Node 1     # resume
```

A win prints `*** FAIR BLUE WIN ... hashid: xxxx xxxx ... BGB-VERIFIED ***`
in one of `triage_sim/sb/fair_logs/fair_*.log` and the worker stops; the
dashboard's WIN CHECK section shows it in green. If a win lands on the
second PC, copy that log line back — the code alone is enough to replay
the battle on the main PC.

## Troubleshooting

- Workers die instantly / `fair_*.err` mentions sb.dll: the SameBoy DLL was
  built with `-march=native` on the first PC. Rebuild it there or ask Claude.
- `bgb_verify` only runs when a win is found; everything else is gambatte.
- Battle counts are per-PC; there is no shared state between machines.
