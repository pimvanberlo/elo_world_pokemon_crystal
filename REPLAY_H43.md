# Replaying the h43 "Blue beats Red" win

This branch (`h43-replay-demo`) preserves the closest-to-a-real Blue-vs-Red win we
produced: trainer **Blue** (Pidgeot lead) defeating trainer **Red** (Pikachu lead)
in Pokémon Crystal, replayable in real **BGB**.

## What this is (and the honest caveat)

The win is a **steered plan**, not a fair hashid. The file
[triage_sim/sb/steered_out/blue_win_plan_h43_0.json](triage_sim/sb/steered_out/blue_win_plan_h43_0.json)
is a list of 31 turns, each recording the exact RNG bytes the battle needs:

```json
{ "turn": 0, "main": [28, 51], "ai": [72, 236], "act": "MOVE", "arg": 87 }
...
{ "turn": 30, "main": [0, 0], "ai": [157, 163], "result": "BLUE_WIN" }
```

`main` = the two RNG bytes injected into the battle engine that turn; `ai` = the
two bytes that drive Red's AI decision. Everything else is deterministic.

> **Important:** this plan works by *injecting* per-turn RNG that the game's fair
> deterministic RNG (a period-256 LCG seeded once at the intro) can never produce
> on its own. So this is **not** a single shareable 8-character battle code — if
> you just loaded a save in BGB and pressed play, the fair RNG would flow naturally
> and you'd get a *different* (losing) battle. The replay script below is what
> reproduces the win, by replaying those injections turn by turn into BGB.

## Prerequisites

Same setup as [running_battles_locally.md](running_battles_locally.md):

* Python 3.10 + `pip install -r requirements.txt`
* `ffmpeg` on your PATH (only needed for `--movie`)
* `static_files/pokecrystal11.gbc` present (md5 `301899B8087289A6436B0A241FBBB474`).
  The detRNG ROM is patched from it automatically on first run.
* BGB ships in `static_files/bgb/` — no separate download.

## Watch it live in BGB

```powershell
py -3.10 triage_sim/sb/replay_plan.py triage_sim/sb/steered_out/blue_win_plan_h43_0.json
```

A BGB window opens and plays the battle. The script prints each turn's action and,
at the end:

```
turn 30  -> LostBattle: *** BLUE WINS (replayed in BGB) ***
```

(`LostBattle` is from Red's point of view — Blue won.)

## Record the video (mp4)

```powershell
py -3.10 triage_sim/sb/replay_plan.py triage_sim/sb/steered_out/blue_win_plan_h43_0.json --movie
```

The rendered movie lands in `output/blue_win_plan_h43_0/`. The pre-rendered copy
from this work is at `output/blue_win_plan_h43_0/blue_win_plan_h43_0.mp4` (~15 MB) —
upload that to share the clip directly.

## The other plan

`blue_win_plan_h2_0.json` is a second steered win, replayable the same way.
