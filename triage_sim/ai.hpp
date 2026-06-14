// Trainer AI move scoring, approximated from ../sim_ai_scoring_checklist.md.
// Both sides use this (AI vs AI). "self" = the choosing trainer's mon ("enemy"
// in pokecrystal terms), "foe" = the opponent ("player"). Lower score = better.
// Probabilistic gates use the sim RNG (triage, not seed-exact).
#pragma once
#include <array>
#include "battle_state.hpp"

namespace tsim {

inline int eff_speed(const Side& s) {
    int spd = apply_stage(s.mon().spd, s.mon().st_spd);
    if (s.mon().status == Status::PARALYZE) spd /= 4;
    return spd > 0 ? spd : 1;
}

inline bool has_super_effective(const Side& atk, const Side& def) {
    for (MoveId m : atk.mon().moves) {
        if (m == MoveId::NONE) continue;
        const Move& mv = move(m);
        if (mv.power > 0 && type_eff_x100(mv.type, def.mon().t1, def.mon().t2) > 100) return true;
    }
    return false;
}

inline bool is_grass(const Pokemon& p) { return p.t1 == Type::GRASS || p.t2 == Type::GRASS; }
inline bool special_typed(const Pokemon& p) { return is_special_type(p.t1) || is_special_type(p.t2); }

// Switch scoring, in the spirit of engine/battle/ai/switch.asm: favor mons that
// resist the foe and carry a super-effective move against it.
inline int switch_value(const Pokemon& cand, const Pokemon& foe, Weather w) {
    bool se = false; int best = 0;
    for (MoveId m : cand.moves) {
        if (m == MoveId::NONE) continue;
        const Move& mv = move(m);
        if (mv.power > 0) {
            if (type_eff_x100(mv.type, foe.t1, foe.t2) > 100) se = true;
            best = std::max(best, estimate_damage(cand, foe, mv, w, false, false));
        }
    }
    int foebest = 100;
    for (MoveId m : foe.moves) {
        if (m == MoveId::NONE) continue;
        const Move& mv = move(m);
        if (mv.power > 0) foebest = std::max(foebest, type_eff_x100(mv.type, cand.t1, cand.t2));
    }
    int v = best / 10;
    if (se) v += 100;
    if (foebest <= 50) v += 50; else if (foebest >= 200) v -= 50;
    return v;
}

// Faithful port of CheckPlayerMoveTypeMatchups (engine/battle/ai/switch.asm).
// Starts at BASE_AI_SWITCH_SCORE (10); lower = more inclined to switch. Crucially,
// the threat assessment uses only the foe's SHOWN moves (not perfect knowledge);
// if the foe hasn't revealed a move, it falls back to the foe's STAB types.
inline int switch_score(const Side& self, const Side& foe) {
    const Pokemon& me = self.mon();
    const Pokemon& op = foe.mon();
    int score = 10; // BASE_AI_SWITCH_SCORE

    // Part 1: how the foe's known moves fare against my current mon.
    bool any_shown = false;
    for (int i = 0; i < 4; ++i)
        if (foe.shown[i] && op.moves[i] != MoveId::NONE && move(op.moves[i]).power > 0) any_shown = true;

    if (any_shown) {
        int e = 0; bool se = false;
        for (int i = 0; i < 4; ++i) {
            if (!foe.shown[i] || op.moves[i] == MoveId::NONE) continue;
            const Move& mv = move(op.moves[i]);
            if (mv.power == 0) continue;
            int eff = type_eff_x100(mv.type, me.t1, me.t2);
            if (eff > 100) { se = true; break; }
            else if (eff == 100) e = 2;
            else if (eff > 0 && e < 1) e = 1;
        }
        if (se) score--;                 // foe has a SE move shown -> switch
        else if (e == 2) {}              // neutral -> neutral
        else if (e == 1) score++;        // only NVE shown -> stay
        else score += 2;                 // no damaging move shown -> stay
    } else {
        if (type_eff_x100(op.t1, me.t1, me.t2) > 100) score--;
        if (op.t2 != op.t1 && type_eff_x100(op.t2, me.t1, me.t2) > 100) score--;
    }

    // Part 2: how my current mon's moves fare against the foe.
    int c = 0;
    for (MoveId m : me.moves) {
        if (m == MoveId::NONE) continue;
        const Move& mv = move(m);
        if (mv.power == 0) continue;
        int eff = type_eff_x100(mv.type, op.t1, op.t2);
        if (eff == 0) continue;
        else if (eff < 100) c += 1;
        else if (eff == 100) c += 6;
        else { c = 100; break; }
    }
    if (c == 0) score -= 2;              // can't damage foe -> switch
    else if (c < 5) score -= 1;          // only NVE -> lean switch
    else if (c >= 100) score += 1;       // have a SE move -> stay
    return score;
}

// A bench mon that resists the foe AND carries a super-effective move (the kind
// of target CheckAbleToSwitch looks for). Returns index or -1.
inline int find_switch_counter(const Side& s, const Pokemon& foe, Weather w) {
    int bi = -1, bv = -1;
    for (int i = 0; i < 6; ++i) {
        if (i == s.active || s.team[i].fainted()) continue;
        const Pokemon& c = s.team[i];
        int foebest = 100;
        for (MoveId m : foe.moves) {
            if (m == MoveId::NONE) continue;
            const Move& mv = move(m);
            if (mv.power > 0) foebest = std::max(foebest, type_eff_x100(mv.type, c.t1, c.t2));
        }
        bool se = false;
        for (MoveId m : c.moves) {
            if (m == MoveId::NONE) continue;
            const Move& mv = move(m);
            if (mv.power > 0 && type_eff_x100(mv.type, foe.t1, foe.t2) > 100) se = true;
        }
        if (foebest <= 100 && se) { int v = switch_value(c, foe, w); if (v > bv) { bv = v; bi = i; } }
    }
    return bi;
}

// engine/battle/ai/items.asm .IsHighestLevel: the AI only uses items when its
// active mon is the highest-level (or tied) in its party. For Red that's ONLY
// Pikachu (L81), so Red can never heal its other mons.
inline bool is_highest_level(const Side& s) {
    int mx = 0;
    for (const auto& p : s.team) if ((int)p.level > mx) mx = p.level;
    return s.mon().level >= mx;
}

inline int best_bench(const Side& s, const Pokemon& foe, Weather w) {
    int bi = -1, bv = -1000000;
    for (int i = 0; i < 6; ++i) {
        if (i == s.active || s.team[i].fainted()) continue;
        int v = switch_value(s.team[i], foe, w);
        if (v > bv) { bv = v; bi = i; }
    }
    return bi;
}

// Returns chosen move slot 0..3.
inline int ai_choose_move(BattleState& st, Side& self, Side& foe, Rng& rng) {
    const Pokemon& me = self.mon();
    const Pokemon& op = foe.mon();
    std::array<int, 4> score{20, 20, 20, 20};

    auto enc = [&](int i, int n = 1) { score[i] -= n; };  // encourage
    auto dis = [&](int i, int n = 1) { score[i] += n; };  // discourage

    bool faster = eff_speed(self) > eff_speed(foe);
    bool me_q = me.hp * 4 < me.max_hp;     // <25%
    bool me_h = me.hp * 2 < me.max_hp;     // <50%
    bool me_full = me.hp >= me.max_hp;
    bool op_q = op.hp * 4 < op.max_hp;
    bool op_h = op.hp * 2 < op.max_hp;
    bool op_full = op.hp >= op.max_hp;

    // Mark unusable.
    for (int i = 0; i < 4; ++i) {
        if (me.moves[i] == MoveId::NONE || me.pp[i] == 0 || i == self.disabled_idx) score[i] = 80;
    }

    int best_dmg = -1, best_i = -1;
    for (int i = 0; i < 4; ++i) {
        if (score[i] >= 80) continue;
        const Move& mv = move(me.moves[i]);
        if (mv.power > 0) {
            int d = estimate_damage(me, op, mv, st.weather, foe.reflect(), foe.light_screen());
            if (d > best_dmg) { best_dmg = d; best_i = i; }
        }
    }

    for (int i = 0; i < 4; ++i) {
        if (score[i] >= 80) continue;
        const Move& mv = move(me.moves[i]);
        Effect e = mv.effect;
        int dmg = mv.power > 0 ? estimate_damage(me, op, mv, st.weather, foe.reflect(), foe.light_screen()) : 0;
        bool kos = mv.power > 0 && dmg >= op.hp;

        // --- AI_Basic: redundancy ---
        if (e == Effect::REFLECT && self.reflect()) dis(i, 5);
        if (e == Effect::HEAL && me_full) dis(i, 5);
        if (e == Effect::SUNNY_DAY && st.weather == Weather::SUN) dis(i, 5);
        if (e == Effect::RAIN_DANCE && st.weather == Weather::RAIN) dis(i, 5);
        if (e == Effect::SANDSTORM && st.weather == Weather::SANDSTORM) dis(i, 5);

        // --- AI_Setup (scoring.asm): stat-UP encouraged when SELF just came
        // out; stat-DOWN (Charm) encouraged when the FOE just came out. 50%
        // chance to greatly encourage (-2); otherwise 88% chance to discourage
        // (+2). The old code keyed stat-down off self's turn, so Charm never
        // fired (it should fire whenever the opponent sends a fresh mon).
        if (e == Effect::SP_DEF_UP_2) {            // stat-up (Amnesia)
            if (self.turns_out == 0) { if (rng.chance(50)) enc(i, 2); }
            else if (rng.chance(88)) dis(i, 2);
        } else if (e == Effect::ATTACK_DOWN_2) {   // stat-down (Charm)
            if (foe.turns_out == 0) { if (rng.chance(50)) enc(i, 2); }
            else if (rng.chance(88)) dis(i, 2);
        }

        // --- AI_Smart (subset present in this matchup) ---
        switch (e) {
            case Effect::PRIORITY_HIT:
                if (faster && kos) enc(i, 3);
                break;
            case Effect::THUNDER:
                if (st.weather == Weather::SUN && rng.chance(90)) dis(i);
                break;
            case Effect::ALWAYS_HIT:
                if ((me.st_acc <= -3 || op.st_eva >= 3) && rng.chance(80)) enc(i, 2);
                break;
            case Effect::SP_DEF_UP_2:
                if (me_h) dis(i);
                else if (me.st_spdef >= 3) dis(i);
                else if (me.st_spdef < 2 && special_typed(op) && rng.chance(80)) enc(i, 2);
                break;
            case Effect::REFLECT:
                if (!op_full && rng.chance(92)) dis(i);
                break;
            case Effect::SNORE:
                if (me.status == Status::SLEEP) enc(i, 3); else dis(i, 3);
                break;
            case Effect::HEAL:
                if (me_q) { if (rng.chance(90)) enc(i, 2); }
                else if (!me_h) dis(i);
                break;
            case Effect::SUNNY_DAY:
            case Effect::RAIN_DANCE: {
                // AI_Smart_WeatherMove (scoring.asm): greatly discourage (+3) if
                // it favours the player type-wise, or if the user has no synergy
                // move, or if player HP < 50%. Only otherwise ~50% encourage.
                // (GSC bug: SolarBeam is NOT a synergy move, so Exeggutor's Sunny
                // Day is always discouraged -> 0%, matching the emulator.)
                bool sun = (e == Effect::SUNNY_DAY);
                Type bad = sun ? Type::FIRE : Type::WATER;
                Type good = sun ? Type::WATER : Type::FIRE;
                bool player_bad = (op.t1 == bad || op.t2 == bad);
                bool player_good = (op.t1 == good || op.t2 == good);
                bool synergy = false;
                for (MoveId mv2 : me.moves) {
                    if (mv2 == MoveId::NONE) continue;
                    const Move& m2 = move(mv2);
                    // synergy = a damaging move of the boosted type, or Synthesis
                    // (sun). The weather move itself (0 power) must NOT count.
                    if (sun && ((m2.type == Type::FIRE && m2.power > 0) || mv2 == MoveId::SYNTHESIS)) synergy = true;
                    if (!sun && m2.type == Type::WATER && m2.power > 0) synergy = true;
                }
                bool player_half = op.hp * 2 >= op.max_hp;   // player HP >= 50%
                if (player_bad) dis(i, 3);
                else if (player_good && player_half && (foe.turns_out == 0 || self.turns_out == 0)) {
                    if (rng.chance(50)) enc(i, 2);
                } else if (!synergy || !player_half) dis(i, 3);
                else if (rng.chance(50)) enc(i);
                break;
            }
            case Effect::SANDSTORM: {
                bool immune = op.t1 == Type::ROCK || op.t2 == Type::ROCK || op.t1 == Type::GROUND ||
                              op.t2 == Type::GROUND || op.t1 == Type::STEEL || op.t2 == Type::STEEL;
                if (immune) dis(i, 2); else if (op_h) dis(i); else if (rng.chance(50)) enc(i);
                break;
            }
            case Effect::SOLARBEAM:
                if (st.weather == Weather::SUN) { if (rng.chance(80)) enc(i, 2); }
                else if (st.weather == Weather::RAIN) { if (rng.chance(90)) dis(i, 2); }
                break;
            case Effect::LEECH_HIT: {
                int eff = type_eff_x100(mv.type, op.t1, op.t2);
                if (eff < 100) { if (rng.chance(60)) dis(i); }
                else if (eff > 100 && !op_full && rng.chance(80)) enc(i);
                break;
            }
            case Effect::LEECH_SEED:
                if (op_h) dis(i);
                break;
            case Effect::TRAP_TARGET:
                if (self.turns_out == 0 || foe.trap_turns > 0) { if (!op_q && rng.chance(50)) enc(i, 2); }
                else if (rng.chance(50)) dis(i);
                break;
            case Effect::FORCE_SWITCH:
                // Whirlwind / Roar. AI_Smart_ForceSwitch only adds +1 when the
                // foe has no super-effective move shown (scoring.asm), but the
                // final selection (AIChooseMove) picks uniformly among the
                // MINIMUM-score moves, and an attacking move is essentially
                // always encouraged at or below a 0-power phazing move -- so in
                // the real game (and the emulator: 0/20k uses) these trainers
                // never pick Whirlwind/Roar while they have a usable attack.
                // Model phazing as a strict fallback: only viable with no attack.
                {
                    bool has_attack = false;
                    for (int j = 0; j < 4; ++j) {
                        if (score[j] >= 80 || me.moves[j] == MoveId::NONE) continue;
                        if (move(me.moves[j]).power > 0) { has_attack = true; break; }
                    }
                    if (has_attack) dis(i, 60);
                    else if (!has_super_effective(foe, self)) dis(i);
                }
                break;
            case Effect::MIRROR_MOVE:
                if (foe.last_move_idx >= 0) { if (rng.chance(50)) enc(i); if (faster && rng.chance(90)) enc(i); }
                else if (faster) dis(i, 5);
                break;
            case Effect::DISABLE: {
                // AI_Smart_Disable (scoring.asm): if slower, 92% discourage (+1).
                // If faster and the foe's last move is "useful" (a damaging move
                // here), ~61% encourage (-1). If faster but last move not useful,
                // discourage (Disable is 0 power). The old code only discouraged
                // 8% when slow and encouraged 60% unconditionally -> overused.
                bool useful = foe.last_move_idx >= 0 &&
                              move(op.moves[foe.last_move_idx]).power > 0;
                if (!faster) { if (rng.chance(92)) dis(i); }
                else if (useful) { if (rng.chance(61)) enc(i); }
                else if (rng.chance(92)) dis(i);
                break;
            }
            case Effect::HYPER_BEAM:
                if (op_h) { if (rng.chance(16)) { dis(i); if (rng.chance(50)) dis(i); } }
                else if (op_q && rng.chance(50)) enc(i);
                break;
            default: break;
        }

        // --- AI_Cautious: 90% discourage residual moves after turn 1 ---
        if (self.turns_out > 0 &&
            (e == Effect::LEECH_SEED || e == Effect::TRAP_TARGET) && rng.chance(90)) dis(i);

        // --- AI_Status: dismiss status moves the foe is immune to ---
        if (e == Effect::LEECH_SEED && is_grass(op)) dis(i, 10);

        // --- AI_Risky: encourage guaranteed KOs ---
        if (kos) enc(i, 5);
    }

    // --- AI_Aggressive: discourage damaging moves that aren't the strongest ---
    for (int i = 0; i < 4; ++i) {
        if (score[i] >= 80 || i == best_i) continue;
        if (move(me.moves[i]).power > 0) dis(i);
    }

    // Selection: uniform random pick among the usable moves with the lowest score
    // (verified net behavior of AIChooseMove's decrement + PickLowestScoreMoves).
    int lo = 999;
    for (int i = 0; i < 4; ++i) if (score[i] < lo) lo = score[i];
    int cand[4], n = 0;
    for (int i = 0; i < 4; ++i) if (score[i] == lo) cand[n++] = i;
    return cand[rng.below(n)];
}

} // namespace tsim
