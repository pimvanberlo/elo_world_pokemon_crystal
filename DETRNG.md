# Can Blue actually beat Red? A deterministic-RNG replay of the win the tournament never found

This is an additive contribution (everything lives under [`detrng/`](detrng/). No
existing files are changed). It adds a way to make Crystal battles exactly
reproducible, the investigation that came out of it, and a **replayable,
BGB-verifiable battle where trainer Blue actually beats trainer Red.**

## Why I couldn't let it go

At the end of the Elo World video, Blue has to defend his title against Pokémon
Trainer Red and it goes badly. Blue's Pidgeot opens against Red's Pikachu,
eats a Thunder, and it's 5-on-6 before the battle's even begun. Red just walls the
whole team. So the experiment became: treat them like human players and let
them rematch with fresh random seeds, over and over, hoping the dice eventually
fall Blue's way. **637,788 battles later, Blue had lost every single one, and the
search was called off.** Red, it turns out, is an absurd final boss.

I watched that and couldn't stop wondering: was a Blue win *actually possible*,
just astronomically rare? Were all those battles even going to find anything if ran 
for longer? I had to know, so I went and tried to find out.

## First attempt: a sloppy simulator

I wrote a fast battle simulator (Gen 2 mechanics + the trainer AI) to try and find 
out the actual winrate without wasting hours or even days emulating battles. The 
first results came out to ~1 in a million, which sadly was way too optimistic because 
of a few bugs: the sim let Pidgeot pick moves like **Whirlwind** that the real Gen 2 
AI would never choose in those spots, handing Blue free value. Once I corrected the 
move-selection and faint-replacement logic against the actual pokecrystal disassembly, 
Blue's odds collapsed. The honest estimate landed closer to **one in a billion.** 

And every rare run that got anywhere close to beating red depended on the same incredibly 
lucky sequence at the very start: **Pidgeot had to beat Pikachu first to stand a chance.** 
That meant landing an important sequence of Quick Attack with perfect crit timing 
and damage rolls to KO Pikachu within the perfect window, never dropping below 25% 
and surviving, because if it did, Red's AI would Full Restore it. In the actual 
Elo World battle engine, that exact sequence just never comes up.

## Why it never comes up

To check that rigorously I needed reproducible battles, which Gen 2 normally
doesn't give you. Its `Random` is driven by the `DIV` hardware timer, so a
battle can't be replayed from a seed. So I added a **deterministic-RNG protocol**: 
a pure-Python byte patch of the ROM that replaces `Random` with a deterministic LCG
(`x = 5x + 1 mod 256`) seeded once at the battle intro
(see [`detrng/detrng_protocol.py`](detrng/detrng_protocol.py); no build step).
With it, a battle becomes a pure function of its seed and replays byte-identically
in any accurate emulator.

That immediately revealed *why* the search was hopeless. Because the battle RNG
is seeded once and then flows through a period-256 cycle, the space of fair
battles is small and rigidly structured:

- The opening Pidgeot-vs-Pikachu duel collapses to only **~100 distinct lines**
  total (enumeration saturates and 240k seeds find all ~100 and no more).
- There's a hard **7-turn survival wall**: Pidgeot only lives while Thunder misses, 
  and the longest run of "miss" values is exactly 7. Eight misses in a row is *impossible*.
- **None of those ~100 lines is a win.** The needle the simulator found (long
  miss-run + a perfectly-timed crit KO that beats two Full Restores) simply is
  not findable in the generator.

So the conclusion is stronger than "rare": **a fair Blue win is, to overwhelming
likelihood, impossible in the way these battles are generated**. Not one in a
billion, just absent from the set the RNG can produce.

## The win you *can* watch

A Blue win is still *technically* possible, the game's rules allow it, the
random number generator just never serves it up. So I built a steered run: a
search that **constructs** a battle by choosing the injected RNG bytes each turn,
while still obeying the real in-game AI for every one of Red's decisions. The
result ([`detrng/plans/blue_win_plan_h43_0.json`](detrng/plans/blue_win_plan_h43_0.json))
is a turn-by-turn list of the exact `(main, ai)` RNG bytes. [`detrng/replay.py`](detrng/replay.py)
feeds them back into HRAM, runs each segment in **real BGB**, reproduces Red's AI
move, and reaches `LostBattle` (Red loses) at turn 30. **Blue wins, and you can
verify it frame by frame in BGB.**

To be clear: it's not telling the emulator which moves to use and then declaring
a winner. BGB runs the real battle engine every turn, the plan only injects the
RNG bytes. The moves themselves aren't scripted at all, both trainers still pick
through the game's own engine, and Red's choice is re-derived by actually running
that AI each turn (the replay asserts this, or it bails out as `DIVERGED`). So 
the win is genuinely computed by Crystal's own rules. The only thing I got to 
choose was the luck, and that particular run of luck is just something the fair 
RNG cycle couldn't do.

> **Honest caveat:** this is a *constructed* sequence, not a shareable battle
> code. It injects per-turn RNG that the fair cycle can never produce, so loading
> a save and pressing play would diverge to a loss. It proves a Blue win is real,
> replayable, and rule-legal. It is **not** a "natural" battle you could hand
> someone as a simple seed. That distinction is the whole point of the finding above.

## Replay it

From the repo root, with `static_files/pokecrystal11.gbc` present (the detRNG ROM
is patched from it on first run) and the bundled BGB:

```powershell
py -3.10 detrng/replay.py detrng/plans/blue_win_plan_h43_0.json
```

It prints each turn's action and finishes with:

```
turn 30  -> LostBattle: *** BLUE WINS (replayed in BGB) ***
```

(`LostBattle` is from Red's perspective: Blue won.) Add `--movie` to render an
mp4.

Watch the rendered fight:
https://www.dropbox.com/scl/fi/f0zbg7p41h01icy6e9ynr/blue_win_plan_h43_0.mp4?rlkey=jrnigda1qeay2hxodv58stov9&dl=0

A full turn-by-turn account of this battle is in
[detrng/h43_commentary.md](detrng/h43_commentary.md).

## Files

| File | What it is |
|------|------------|
| `detrng/detrng_protocol.py` | The deterministic-RNG ROM patch + state normalization |
| `detrng/harness.py` | Minimal battle harness (one segment + Red's AI decision); BGB by default, no compiled deps |
| `detrng/replay.py` | Replays a recorded plan in BGB |
| `detrng/plans/*.json` | The recorded steered wins |
| `detrng/h43_commentary.md` | Turn-by-turn commentary of the h43 battle |
