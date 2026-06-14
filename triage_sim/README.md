# triage_sim — Stage-1 approximate Blue-vs-Red simulator

A fast, **approximate** C++ reimplementation of the Gen-2 Red-vs-Blue battle, built
to answer one question: **can trainer_Blue beat trainer_Red at all, and how rare is it?**

It is **not** seed-exact and cannot produce a replayable seed — Gen-2's RNG is
DIV/cycle-timing based and not reproducible outside a cycle-accurate emulator
(see `../memory/gen2-rng-not-seedable.md`). This sim uses its own PRNG and is for
*feasibility triage only*. If triage says a win is achievable, Stage 2 (an
in-process mGBA/PyBoy harness) does the actual seed-finding + recording.

Scope is hardcoded to the two teams (Red class 63/1, Blue class 64/1) from
`../data_files/trainers.json`. The AI spec it implements is `../sim_ai_scoring_checklist.md`.

## Build

Header-only except `main.cpp`. C++17. Toolchain installed: WinLibs MinGW via
`winget install --id BrechtSanders.WinLibs.POSIX.UCRT`.

```
powershell -ExecutionPolicy Bypass -File build.ps1   # builds triage.exe
./triage.exe
```

`build.ps1` uses `g++` from PATH if present, else falls back to the WinLibs install
path (winget doesn't add it to PATH until a new shell/restart). Verified building +
running clean on 2026-06-10.

## Status

| Piece | State |
|---|---|
| Types + full type chart | ✅ `data.hpp` (from `data/types/type_matchups.asm`) |
| 12 species base stats + types | ✅ `data.hpp` |
| 39 moves (effect/power/type/acc/pp/chance) | ✅ `data.hpp` |
| Gen-2 stat calc (DVs, StatExp=0) | ✅ `pokemon.hpp` |
| Red & Blue team builders | ✅ `pokemon.hpp` |
| PRNG | ✅ `rng.hpp` |
| Damage formula (crit/STAB/type/weather/screens/variation) | ✅ `damage.hpp` (approximate; crit rate is a placeholder) |
| Turn loop / battle state machine | ✅ `battle.hpp` |
| AI scoring (handlers + layers + selection) | ✅ `ai.hpp` (approximate gates via sim RNG) |
| Status / weather / trap / heal / force-switch / leech / multi-hit effects | ✅ `battle.hpp` |
| Item AI (Full Restore) + forced-switch replacement | ✅ `battle.hpp` (switch is a damage heuristic, not the real switch AI) |
| Mass-search driver + win-rate + margin histogram | ✅ `main.cpp` |

## Triage result (2026-06-10, after AI-fidelity fixes; ~21k battles/s)

**3,000,000 battles: 5 Blue wins (~1.7e-6).** Blue CAN beat Red, just rarely.
Margin (Red survivors at end): 6 left 11.3% / 5 left 49.4% / 4 left 34.5% / 3 left 4.4% /
2 left 0.34% / 1 left 0.005% / **0 left (Blue win) 0.0002% (5 cases)**.

This REVERSED an initial 0/3M result. Two fidelity fixes flipped it:
1. **Exact Gen-2 crit** (flat 1/15 base, 1/4 high-crit) — my first pass used an inflated
   speed-based rate that skewed margins.
2. **Real matchup-based switching** (`switch_value` favoring mons that resist the foe + carry a
   super-effective move) — the first pass made Red's forced replacement *too optimal*, suppressing Blue.

**Verified win:** `./triage.exe sample 1871038` — Blue's Rhydon walls through with 2 Full Restores
and Red's last mon is Pikachu, which can't damage Rhydon (Electric x0 on Ground). Mechanism-grounded.

**Read:** a Blue win exists at ~1e-6, so **Stage 2 (in-process emulator seed-finder) is justified** —
searching a few million real seeds should surface one.

**Update (switch AI now faithful):** after porting the real voluntary-switch logic (only on bad
matchups vs *shown* moves, score < BASE_AI_SWITCH_SCORE, with a counter mon, ~20% — voluntary
switches dropped from many/battle to ~0, matching real Crystal) and the highest-level item gate,
3M battles give **5 Blue wins (~1.7e-6), 0 draws**. Rate is stable around ~1e-6.

**Caveats:** see `FIDELITY_CHECKLIST.md` for the per-logic verification status. Two known issues still
bias the result: freeze natural-thaw (sim 10%/turn; Gen-2 is near-permanent) and win-resolution timing
(sim batches at end-of-turn, can hide a Blue win / make a phantom draw). The sim is NOT seed-exact — the
winning indices can't be replayed in-game; Stage 2 does the real search.

## Files
- `data.hpp` — static data (types, chart, base stats, moves).
- `rng.hpp` — own PRNG (intentionally not the game's RNG).
- `pokemon.hpp` — Pokemon struct, Gen-2 stat calc, Red/Blue teams.
- `damage.hpp` — damage formula.
- `main.cpp` — scaffold sanity checks (stats + sample damage).

## Known approximations to revisit
- Crit rate is `baseSpeed/512` (normal) / `baseSpeed/64` (high-crit) — not the exact Gen-2 table.
- Earthquake/Twister modeled as plain damaging moves (their AI_Smart vs-Dig/Fly handlers are no-ops here).
- Damage variation uses the sim PRNG, not the DIV RNG (by design).
