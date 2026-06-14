# Red-vs-Blue AI scoring — implementation checklist

Build spec for a filter-quality reimplementation of the Crystal trainer AI, scoped to
the exact moves Red and Blue carry. Source: pret/pokecrystal `engine/battle/ai/scoring.asm`
(+ `data/moves/moves.asm`). Verify every routine against source before coding.

## Score model (read this first)

- Each move starts at a base score; **lower score = more preferred**. `dec [hl]` = *encourage*,
  `inc [hl]` = *discourage*. The chosen move is picked from the best (lowest) scorers.
- Layer order for Red/Blue (both have the identical 7-flag stack; **`AI_TYPES` and `AI_OFFENSIVE`
  are NOT enabled — skip them**): `AI_Basic` → `AI_Setup` → `AI_Smart` → `AI_Aggressive` →
  `AI_Cautious` → `AI_Status` → `AI_Risky`.
- **RNG ordering is the whole ballgame.** Every `call Random` / helper below consumes the
  in-game RNG in a fixed order. In this project that RNG is the per-turn injected DIV
  (`get_ai_action` → `randomize_rdiv`). To get seed-exact, replayable results the sim must
  reproduce the exact sequence and count of draws. Validate by logging the AI's chosen move
  each turn in sim vs BGB and diffing.

### RNG helpers (thresholds on a 0–255 scale; `X percent` ≈ round(X·255/100))
- `AI_80_20`: `call Random; cp 20 percent - 1` → carry ~20%. Callers `ret c` ⇒ **80% chance to apply**.
- `AI_50_50`: `call Random; cp 50 percent + 1` → carry ~50% ⇒ **50% chance to apply**.
- Inline `call Random; cp 10 percent; ret c` ⇒ **90% chance to apply** (the common "90%" pattern).
- `AIDiscourageMove`: hard-dismiss (sets score very high). No RNG.
- **TODO (not yet extracted, highest priority):** the score *initialization* and the **final
  move-selection** routine (the random tie-break among lowest-scoring moves). This is the single
  biggest RNG consumer per turn — pull it before anything else.

## Deterministic helpers used below (no RNG)
`AICompareSpeed`, `AICheckEnemyHalfHP`, `AICheckEnemyQuarterHP`, `AICheckEnemyMaxHP`,
`AICheckPlayerHalfHP`, `BattleCheckTypeMatchup`/`CheckPlayerMoveTypeMatchups`, `IsInArray`,
`AIDamageCalc` / `EnemyAttackDamage` (the damage predictor — shared by Aggressive, Risky, PriorityHit).

---

## Flag layers

| Layer | Behavior | RNG | Notes for this matchup |
|---|---|---|---|
| `AI_Basic` | Don't use status-only moves that can't land / already-used moves. | none (mostly) | Light: few status-only moves here. |
| `AI_Setup` | Encourage stat-mod moves on turn 1, discourage later. | — | Only **Charm**, **Amnesia** qualify. |
| `AI_Aggressive` | Discourage every damaging move except the highest-damage one (skips `RecklessMoves`). | **none** | Needs `AIDamageCalc`. Core. |
| `AI_Cautious` | After turn 1, 90% discourage `ResidualMoves`. | `Random` vs `90 percent + 1` per residual move | Residuals here: Leech Seed, Fire Spin, Whirlpool. (Has a known bug — see source.) |
| `AI_Status` | Dismiss status moves the player is immune to. | — | **Near no-op** — no status-only moves with type immunity in play. |
| `AI_Risky` | Encourage (−5) any move predicted to KO; 80% exclude `RiskyEffects` unless not at max HP. | `Random` vs `79 percent - 1` per risky move | Needs KO prediction via `AIDamageCalc`. Important for lethal lines. |

`AI_Aggressive` = pick max-damage move (loop over moves, `AIDamageCalc`, `inc [hl]` the losers unless reckless).
`AI_Risky` = loop, if move KOs player `rept 5 dec [hl]`; risky-effect moves 80%-excluded unless enemy below max HP.

---

## AI_Smart handlers (21 needed of ~78)

Score deltas shown as encourage(−)/discourage(+). Conditions abbreviated — confirm against source.

| Handler | Moves | Logic & deltas | RNG draws (in order) |
|---|---|---|---|
| `PriorityHit` | Quick Attack, ExtremeSpeed | If enemy slower → return. Dismiss if player Flying/Underground. If predicted to **KO player → −3**. | none |
| `Thunder` | Thunder | If sunny: 90% **+1** (discourage). | `Random` vs 10% |
| `AlwaysHit` | Swift | If enemy acc ≤ −3 **or** player eva ≥ +3: 80% **−2**. | `AI_80_20` |
| `SpDefenseUp2` | Amnesia | If enemy HP <50% **+1**; if SpDef ≥+3 **+1**; else if SpDef <+2 **and** player special-type: 80% **−2**. | `AI_80_20` |
| `Reflect` (=LightScreen) | Reflect | Unless enemy at max HP: ~92% **+1**. | `Random` vs 8% |
| `Snore` (=SleepTalk) | Snore | Asleep → **−3**; else **+3**. | none |
| `Heal` (=Synthesis=MorningSun=Moonlight) | Rest, Recover, Synthesis | Enemy HP <25%: 90% **−2**; HP >50% **+1**; else nothing. | `Random` vs 10% |
| `SunnyDay` | Sunny Day | Greatly discourage if player Fire-type (good for player) / encourage if Water; else falls through to weather-move encourage block. | via `AIGoodWeatherType`: `AI_50_50` + `Random` vs 70% **(extract tail)** |
| `RainDance` | Rain Dance | Mirror of SunnyDay with Water/Fire swapped. | same as SunnyDay **(extract tail)** |
| `Sandstorm` | Sandstorm | Player immune type (Rock/Ground/Steel) **+2**; player HP <50% **+1**; else 50% **−1**. | `AI_50_50` |
| `Solarbeam` | SolarBeam | Sunny → 80% **−2**; Raining → 90% **+2**. | `AI_80_20` (sun) / `Random` vs 10% (rain) |
| `LeechHit` | Giga Drain | Not-very-effective → 60% **+1**; neutral → nothing; enemy max HP → nothing; else 80% **−1**. | `AI_80_20`; `Random` vs 39%+1 (NVE branch) |
| `LeechSeed` | Leech Seed | Player HP <50% → return; else **+1**. | none |
| `TrapTarget` | Fire Spin, Whirlpool | Player already trapped → 50% **+1**; player toxic/in-love/rollout/identified/nightmare → encourage; player's 1st turn → encourage; else 50% **+1**. Encourage = if enemy >25% HP, 50% **−2**. | `AI_50_50` (×2 along paths) |
| `ForceSwitch` | Whirlwind, Roar | If player hasn't shown a super-effective move (per `CheckPlayerMoveTypeMatchups`) → return; else **+1**. | none |
| `MirrorMove` | Mirror Move | No player move last turn: if enemy faster `AIDiscourageMove`, else nothing. If player used a `UsefulMoves` move: 50% **−1**, then if enemy faster 90% **−1** more. | `AI_50_50`; `Random` vs 10% |
| `Disable` | Disable | If enemy slower → discourage path. If player's last move ∈ `UsefulMoves`: 60% **−1**. Else if move has power → return; else 8% **+1**. | `Random` vs 39%+1; `Random` vs 8% |
| `HyperBeam` | Hyper Beam | Enemy HP >50% → discourage path (16% gate, then **+1**, 50% **+1** more). Enemy HP <25% → 50% **−1**. | `Random` vs 16%; `AI_50_50` (×2 across paths) |
| `Earthquake` (=Magnitude) | Earthquake | Only special vs Dig: player underground & enemy faster **−2**; could-dig & enemy slower 50% **−1**. | `AI_50_50` |
| `Twister` (=Gust) | Twister | Only special vs Fly: player flying & enemy faster **−2**; could-fly & enemy slower 50% **−1**. | `AI_50_50` |

**No `AI_Smart` handler at all** (scored only by Aggressive/Risky/Basic — just need the damage calc):
Wing Attack, Slash, Surf, Hydro Pump, Egg Bomb (`NORMAL_HIT`); Thunderbolt, Body Slam (`PARALYZE_HIT`);
Flamethrower (`BURN_HIT`); Blizzard (`FREEZE_HIT`); Psychic (`SP_DEF_DOWN_HIT`); Mud-Slap
(`ACCURACY_DOWN_HIT` — distinct from the `ACCURACY_DOWN` handler, so none); Rock Slide (`FLINCH_HIT`);
Fury Attack (`MULTI_HIT`); Charm (`ATTACK_DOWN_2`).

---

---

## Move selection & score init (`AIChooseMove`) — extraction #1

Source: `engine/battle/ai/move.asm`. Algorithm (reimplement the behavior; do not copy source):

1. **Score init:** every one of the 4 move slots starts at score **20** (`wEnemyAIMoveScores`).
   Convention reminder: **lower = more preferred**.
2. **Mark unusable:** moves with 0 PP or Disabled are set to **80** — high enough they never win.
   (Encore / rampage lock-in is handled earlier by an `farcall CheckEnemyLockedIn; ret nz` early-return,
   not by scoring.)
3. **Run the enabled layers in flag order** (for Red/Blue: Basic → Setup → Smart → Aggressive →
   Cautious → Status → Risky), each applying its `dec`/`inc` adjustments from the tables above.
   Layer dispatch reads the trainer class's AI-flag bits and calls the matching scoring procedure
   (the `AIScoringPointers` table, up to 16 slots).
4. **Selection (verified against `move.asm`):**
   - `.DecrementScores`: cyclically decrement each present move's score by 1 until the **first** slot
     hits 0 (stops mid-cycle, so it's slot-biased at this instant).
   - `.PickLowestScoreMoves` (lines 146-154): increments the move(s) that were decremented one extra
     time back up, so **every tied-minimum move ends at score 1** — this removes the slot bias.
   - A relabel pass then writes each score-1 move's **move id** into its score slot and **0** into all
     others (and blank moves → 0).
   - `.ChooseMove`: `call Random; maskbits NUM_MOVES` (`AND %11` → slot 0-3); if that slot is nonzero
     (a tied-minimum move) take it (`wCurEnemyMove` = id, `wCurEnemyMoveNum` = slot), else **re-roll**.
     ⇒ genuine **uniform random pick among the tied-best moves**; draw count = number of tied moves.

### RNG consumption per turn (this is the seed-exactness contract)
The in-game RNG is consumed in this order, all from the per-turn injected DIV (`randomize_rdiv`):
1. Each scoring layer's `Random`/`AI_80_20`/`AI_50_50` calls, in layer order, per move slot (see tables).
2. Then the selection's `.ChooseMove` rejection-sampling draws — **a variable number of `Random` calls**
   (one per rejected index until a score-0 slot is hit).
The sim must reproduce this exact sequence *and count*. Best validation: log the AI's chosen move slot
each turn in sim vs BGB and diff over thousands of seeds.

### VERIFIED from local source (`engine/battle/ai/move.asm`, `home/random.asm`, `engine/battle/core.asm`)
- **Tie behavior:** resolved above — `.PickLowestScoreMoves` makes the tie-break a fair uniform pick (no slot bias).
- **Unusable moves:** 0 PP / Disabled → score 80; Encore/lock-in → early `ret`.
- **RNG primitive — the decisive finding:** the selection (and the AI helpers) call **`Random`**, the
  DIV-based hardware RNG: `hRandomAdd += rDIV; hRandomSub -= rDIV; return hRandomSub` (home/random.asm).
  `BattleRandom` uses a buffered PRNG **only in link battles**; in a non-link battle (`wLinkMode == 0`,
  which is what this project runs) it `jp Random` (core.asm:6893). So **AI and combat both reduce to the
  same DIV-based `Random`**.

## RNG reality — why a from-scratch sim can't be seed-exact (read before building)

`Random`'s output depends on `rDIV`, the divider register, which advances by **real CPU cycles** between
calls. Reproducing the exact draw sequence therefore requires cycle-accurate timing of the battle code
(animations/text included, which dominate and vary) — i.e. a cycle-accurate emulator, not a battle-logic
reimplementation. This is the opposite of Gen 4 / Platinum, whose seedable LCG+Mersenne PRNG is *why*
PlatinumSimulator's from-scratch C++ approach works. This project is only deterministic because BGB is
cycle-accurate and it injects `rDIV` into the savestate.

**Architecture decision (chosen): build in two stages.**
1. **Approximate triage sim** — native battle + AI (this doc) using its *own* RNG, NOT seed-exact. Purpose:
   estimate whether Blue can beat Red at all and how rare/what luck it needs. The AI scoring + damage +
   type chart below are exactly what it needs; RNG exactness is intentionally out of scope here.
2. **In-process emulator** — port the breakpoint/savestate harness onto mGBA or PyBoy, driven in-process
   (no per-turn subprocess), to actually find + record a real, replayable seed with BGB-identical RNG.
   This is the seed-finding engine; the native sim only triages.

---

## Remaining extractions before coding
1. ~~Final move-selection + score-init routine~~ — **done above** (verify the 3 flagged items against source).
2. Weather tails: `AIGoodWeatherType`, `AIBadWeatherType`, and the `SunnyDayMoves`/`RainDanceMoves` fall-through block.
3. Helper bodies: `AI_80_20`, `AI_50_50`, `AIDiscourageMove`, `AIDamageCalc`/`AIGetEnemyMove`.
4. Constant tables: `RecklessMoves`, `RiskyEffects`, `ResidualMoves`, `UsefulMoves`.
5. Item-use AI (each trainer has 2× Full Restore) and switch logic (`SWITCH_SOMETIMES`) — separate from move scoring.
