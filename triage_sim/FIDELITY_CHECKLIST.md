# Fidelity checklist — Red-vs-Blue triage sim vs pokecrystal

Tracks every battle/AI logic the sim implements and how rigorously it's been
cross-referenced against the pokecrystal disassembly. The triage verdict (~1.7e-6
Blue win rate) has already swung 0→5→0→5 from fidelity fixes, so each ⚠️/❌ below
is a potential mover. Legend:

- ✅ verified line-by-line against the disassembly
- ⚠️ implemented in the right spirit, not exact (could shift the rate)
- ❌ known wrong / missing — should fix
- 🔵 intentional approximation (triage is not seed-exact by design)

## Combat engine
| Logic | Source | Status | Notes |
|---|---|---|---|
| Stat calc (DV, level, StatExp=0) | data/pokemon/base_stats, stat formula | ✅ | spot-checked vs hand calc |
| Damage formula core | effect_commands.asm `BattleCommand_DamageCalc` | ✅ | order/rounding match; revisit item-boost step (n/a here) |
| Critical hits (flat 1/15, 1/4 high-crit) | `BattleCommand_Critical` + critical_hit_chances.asm | ✅ | |
| Type chart | data/types/type_matchups.asm | ✅ | transcribed in full |
| Phys/special split by type | SPECIAL boundary | ✅ | |
| STAB ×1.5 | `BattleCommand_Stab` | ✅ | |
| Damage variation (217-255) | `DamageVariation` | 🔵 | uses sim PRNG |
| Weather damage mods (sun/rain ±Fire/Water) | HandleWeather/DamageCalc | ⚠️ | verify exact multiplier order |
| Stat-stage multipliers (atk/def) | stat modifier table | ⚠️ | table approximate; verify |
| Accuracy/evasion stages + miss | `BattleCommand_CheckHit` | ⚠️ | accuracy-stage table approximate |
| Multi-hit (Fury Attack 2-5) | `BattleCommand_BeatUp`/hit count | ⚠️ | verify 2-5 distribution (37/37/12/12%) |
| Priority (Quick Attack/ExtremeSpeed +1) | move priority | ⚠️ | confirm ExtremeSpeed priority value |
| Turn order + speed tie + paralysis ¼ | `DetermineMoveOrder` | ⚠️ | tie = 50/50; verify |
| SolarBeam 2-turn / sun skip | move_effects/solar_beam | ⚠️ | |
| Hyper Beam recharge | move_effects | ⚠️ | recharge even on miss? verify |
| Trapping (Fire Spin/Whirlpool dmg+block) | `HandleWrap` | ⚠️ | 1/16 chip, 2-5 turns — verify |
| Giga Drain / Leech Seed drain | leech_seed.asm, ResidualDamage | ⚠️ | 1/8 fractions + order |
| Heal (Rest/Recover/Synthesis weather) | move_effects/heal | ⚠️ | Synthesis weather fractions approximate |
| Force switch (Roar/Whirlwind) | move_effects/force_switch | ⚠️ | random target; cancels victim's queued move |
| Mirror Move | move_effects/mirror_move | ⚠️ | copies last move; simplified |
| Disable | move_effects/disable | ⚠️ | duration 4 (game is variable) |
| Reflect / Light Screen (halve, 5t, crit bypass) | `HandleScreens` | ✅ | crit-bypass confirmed |

## Status conditions
| Logic | Source | Status | Notes |
|---|---|---|---|
| Paralysis (¼ speed, 25% full-para) | status handling | ⚠️ | verify exact |
| Burn (1/8 chip, halve physical Atk) | ResidualDamage | ⚠️ | confirm 1/8 |
| Freeze | `CheckFrozenSolid` (effect_commands.asm ~193) | ❌ | **sim uses 10%/turn natural thaw; Gen-2 has NO natural thaw (only Fire move / Flame Wheel / Sacred Fire). Likely wrong — and freeze is impactful (Blizzard).** |
| Sleep (Rest 2t; Snore-while-asleep) | status handling | ⚠️ | wake-loses-turn approximate |
| Secondary status (no stack, type immunity) | per-move | ⚠️ | Fire-immune-burn, Ice-immune-freeze handled |

## AI — move scoring
| Logic | Source | Status | Notes |
|---|---|---|---|
| Score init 20 / unusable 80 | move.asm `AIChooseMove` | ✅ | |
| Layer dispatch by trainer flags | move.asm + attributes.asm | ✅ | Red/Blue = BASIC,SETUP,SMART,AGGRESSIVE,CAUTIOUS,STATUS,RISKY |
| Move selection (decrement + random tie) | move.asm `.DecrementScores` | ✅ | uniform pick among ties |
| AI_Smart handlers (~16 relevant) | scoring.asm | ⚠️ | deltas mapped from source; prob. gates use sim PRNG |
| AI_Aggressive (max damage) | scoring.asm | ⚠️ | uses estimate_damage, not exact AIDamageCalc |
| AI_Risky (encourage KOs) | scoring.asm | ⚠️ | |
| AI_Cautious (90% discourage residual) | scoring.asm | ⚠️ | |
| AI_Status (dismiss immune status) | scoring.asm | ⚠️ | mostly no-op here |
| AI_Basic (redundancy) | scoring.asm | ⚠️ | simplified |
| AI_Setup (turn-1 stat moves) | scoring.asm | ⚠️ | |
| AI draw from DIV RNG | home/random.asm | 🔵 | sim PRNG instead (not seed-exact) |

## AI — items
| Logic | Source | Status | Notes |
|---|---|---|---|
| IsHighestLevel gate (Red heals only Pikachu) | items.asm `.IsHighestLevel` | ✅ | |
| Full Restore HP thresholds (<25% always, 25-50% @50%) | items.asm `.HealItem` | ✅ | |

## AI — switching
| Logic | Source | Status | Notes |
|---|---|---|---|
| switch_style = SWITCH_SOMETIMES | attributes.asm | ✅ | |
| Voluntary switch (score<10, shown moves, counter, ~20%) | switch.asm + items.asm | ⚠️ | faithful spirit; not exact ($10/$20/$30 param nibble probabilities, full CheckAbleToSwitch conditions) |
| Faint replacement (best matchup) | core.asm `FindMonInOTPartyToSwitchIntoBattle`/`ScoreMonTypeMatchups` | ⚠️ | switch_value heuristic, not exact scoring |

## Battle flow
| Logic | Source | Status | Notes |
|---|---|---|---|
| Turn loop / move phase order | core.asm `BattleTurn` | ⚠️ | |
| Win-resolution timing (faint ends battle before residuals) | core.asm L900-906, L219-227 | ❌ | **VERIFIED real behavior, but sim still batches the win-check at end-of-turn — produces phantom "draw" and can hide a genuine Blue win where Blue KOs Red's last mon then dies to residual. Fix: check wiped team after move phase, before residuals.** |
| Between-turn residual order | core.asm `HandleBetweenTurnEffects` + `ResidualDamage` | ⚠️ | real order: FutureSight, Weather, Wrap, PerishSong, then per-mon psn/brn→leech→nightmare→curse; sim batches differently |
| Faint handling / forced switch | core.asm | ⚠️ | |
| Turn cap / "draw" category | sim only | ❌ | draws shouldn't exist; resolve per engine order |

## Out of scope (intentional)
- Seed-exact RNG (DIV/cycle timing) — 🔵 impossible without emulation; Stage 2's job.
- Abilities — none in Gen 2.
- Mechanics absent from these teams (Substitute, Perish, Encore, Counter, Toxic, Curse, etc.).

## Priority fixes (most likely to move the rate)
1. ❌ **Freeze natural-thaw** — remove the 10%/turn; Gen-2 freeze is near-permanent (Blizzard impact).
2. ❌ **Win-resolution timing** — end battle the instant a team is wiped in the move phase; kills phantom draws and uncovers hidden Blue wins.
3. ⚠️ AI_Smart prob. gates / AI_Aggressive damage estimate — tighten toward exact.
4. ⚠️ Weather/stat-stage/accuracy multiplier tables — confirm exact values.
