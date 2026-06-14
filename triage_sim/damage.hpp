// Gen-2 damage formula (engine/battle/effect_commands.asm BattleCommand_DamageCalc
// + Stab + type matchup + DamageVariation). Approximate where noted; refined and
// validated against BGB later. Uses the sim's own RNG for crit/variation.
#pragma once
#include <algorithm>
#include "pokemon.hpp"
#include "rng.hpp"

namespace tsim {

enum class Weather : uint8_t { NONE, SUN, RAIN, SANDSTORM };

// Stage multiplier applied as integer num/den. Gen-1/2 table.
inline int apply_stage(int stat, int stage) {
    static const int num[13] = {2,2,2,2,2,2, 2, 3,4,5,6,7,8};
    static const int den[13] = {8,7,6,5,4,3, 2, 2,2,2,2,2,2};
    int i = std::clamp(stage, -6, 6) + 6;
    return stat * num[i] / den[i];
}

// Combined type effectiveness x100 against both of the defender's types.
inline int type_eff_x100(Type atk, Type d1, Type d2) {
    int e = type_mult_x10(atk, d1);
    if (d2 != d1 && d2 != Type::NONE) e = e * type_mult_x10(atk, d2) / 10;
    return e * 10; // x10 * (x10/10) -> normalize to x100
}

inline bool rolls_crit(const Pokemon& atk, const Move& mv, Rng& rng) {
    // Gen-2 flat crit by "crit level" (data/battle/critical_hit_chances.asm).
    // Level 0 = 1/15 (~17/256); high-crit moves like Slash add +2 -> 1/4 (64/256).
    (void)atk;
    static const int chances[7] = {17, 32, 64, 85, 128, 128, 128};
    int level = mv.high_crit ? 2 : 0;
    return (int)rng.below(256) < chances[level];
}

// Core formula. roll is the 217..255 damage-variation numerator. Returns damage,
// writes effectiveness x100 to eff_out.
inline int damage_core(const Pokemon& atk, const Pokemon& def, const Move& mv,
                       Weather weather, bool def_reflect, bool def_screen,
                       bool crit, int roll, int* eff_out) {
    int eff = type_eff_x100(mv.type, def.t1, def.t2);
    if (eff_out) *eff_out = eff;
    if (mv.power == 0 || eff == 0) return 0;

    bool special = is_special_type(mv.type);
    int A = special ? atk.spatk : atk.atk;
    int D = special ? def.spdef : def.def;
    if (!crit) { // crit ignores stages and screens
        A = apply_stage(A, special ? atk.st_spatk : atk.st_atk);
        D = apply_stage(D, special ? def.st_spdef : def.st_def);
    }
    // Burn halves physical attack.
    if (!special && atk.status == Status::BURN) A /= 2;
    if (D < 1) D = 1;

    long dmg = (((2L * atk.level / 5 + 2) * mv.power * A) / D) / 50;

    if (!crit) {
        if (!special && def_reflect) dmg /= 2;
        if (special && def_screen) dmg /= 2;
    }
    dmg += 2;
    if (crit) dmg *= 2;

    if (weather == Weather::SUN)  { if (mv.type == Type::FIRE)  dmg = dmg * 3 / 2; if (mv.type == Type::WATER) dmg /= 2; }
    if (weather == Weather::RAIN) { if (mv.type == Type::WATER) dmg = dmg * 3 / 2; if (mv.type == Type::FIRE)  dmg /= 2; }

    if (mv.type == atk.t1 || mv.type == atk.t2) dmg = dmg * 3 / 2; // STAB
    dmg = dmg * eff / 100;
    if (dmg > 0) dmg = dmg * roll / 255;
    if (dmg < 1) dmg = 1;
    if (dmg > 999) dmg = 999;
    return (int)dmg;
}

struct DamageResult { int damage; int eff_x100; bool crit; };

inline DamageResult damage_calc(const Pokemon& atk, const Pokemon& def, const Move& mv,
                                Weather weather, bool def_reflect, bool def_screen, Rng& rng) {
    bool crit = rolls_crit(atk, mv, rng);
    int roll = (int)rng.range(217, 255);
    int eff;
    int d = damage_core(atk, def, mv, weather, def_reflect, def_screen, crit, roll, &eff);
    return {d, eff, crit};
}

// Deterministic estimate the AI uses to rank moves: no crit, average roll.
inline int estimate_damage(const Pokemon& atk, const Pokemon& def, const Move& mv,
                           Weather weather, bool def_reflect, bool def_screen) {
    int eff;
    return damage_core(atk, def, mv, weather, def_reflect, def_screen, false, 236, &eff);
}

} // namespace tsim
