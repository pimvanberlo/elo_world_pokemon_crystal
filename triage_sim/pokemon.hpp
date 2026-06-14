// Pokemon instance: Gen-2 stat calc from base stats + trainer DVs (StatExp = 0
// for trainer mons), plus the live battle state (HP, status, stat stages).
// Team builders hardcode Red and Blue from data_files/trainers.json.
#pragma once
#include <array>
#include "data.hpp"

namespace tsim {

enum class Status : uint8_t { NONE, SLEEP, POISON, BURN, FREEZE, PARALYZE };

// Gen-2 trainer DV order is Atk, Def, Spd, Spc (one Spc DV for both Sp.Atk/Sp.Def).
struct Dvs {
    uint8_t atk, def, spd, spc;
    uint8_t hp() const { // HP DV = LSBs of the other four
        return ((atk & 1) << 3) | ((def & 1) << 2) | ((spd & 1) << 1) | (spc & 1);
    }
};

// Gen-2 stat formulas with StatExp = 0.
constexpr int calc_hp(int b, int dv, int lvl) { return (((b + dv) * 2) * lvl) / 100 + lvl + 10; }
constexpr int calc_st(int b, int dv, int lvl) { return (((b + dv) * 2) * lvl) / 100 + 5; }

struct Pokemon {
    Species species;
    uint8_t level;
    Type t1, t2;
    std::array<MoveId, 4> moves;
    std::array<uint8_t, 4> pp;

    int max_hp, hp;
    int atk, def, spd, spatk, spdef;

    // Battle-volatile state (stages in [-6,+6]).
    Status status = Status::NONE;
    uint8_t sleep_turns = 0;
    int8_t st_atk = 0, st_def = 0, st_spd = 0, st_spatk = 0, st_spdef = 0, st_acc = 0, st_eva = 0;

    bool fainted() const { return hp <= 0; }

    static Pokemon make(Species s, uint8_t lvl, const Dvs& d, std::array<MoveId, 4> mv) {
        const BaseStats& b = base(s);
        Pokemon p;
        p.species = s; p.level = lvl; p.t1 = b.t1; p.t2 = b.t2; p.moves = mv;
        for (int i = 0; i < 4; ++i)
            p.pp[i] = (mv[i] == MoveId::NONE) ? 0 : move(mv[i]).pp;
        p.max_hp = calc_hp(b.hp, d.hp(), lvl);
        p.hp     = p.max_hp;
        p.atk    = calc_st(b.atk,   d.atk, lvl);
        p.def    = calc_st(b.def,   d.def, lvl);
        p.spd    = calc_st(b.spd,   d.spd, lvl);
        p.spatk  = calc_st(b.spatk, d.spc, lvl);
        p.spdef  = calc_st(b.spdef, d.spc, lvl);
        return p;
    }
};

using Team = std::array<Pokemon, 6>;

inline Team make_red() {
    Dvs d{15, 13, 13, 14}; // trainers.json: Red dvs [15,13,13,14]
    using M = MoveId;
    return {{
        Pokemon::make(Species::PIKACHU,   81, d, {M::CHARM, M::QUICK_ATTACK, M::THUNDERBOLT, M::THUNDER}),
        Pokemon::make(Species::ESPEON,    73, d, {M::MUD_SLAP, M::REFLECT, M::SWIFT, M::PSYCHIC_M}),
        Pokemon::make(Species::SNORLAX,   75, d, {M::AMNESIA, M::SNORE, M::REST, M::BODY_SLAM}),
        Pokemon::make(Species::VENUSAUR,  77, d, {M::SUNNY_DAY, M::GIGA_DRAIN, M::SYNTHESIS, M::SOLARBEAM}),
        Pokemon::make(Species::CHARIZARD, 77, d, {M::FLAMETHROWER, M::WING_ATTACK, M::SLASH, M::FIRE_SPIN}),
        Pokemon::make(Species::BLASTOISE, 77, d, {M::RAIN_DANCE, M::SURF, M::BLIZZARD, M::WHIRLPOOL}),
    }};
}

inline Team make_blue() {
    Dvs d{9, 13, 13, 13}; // trainers.json: Blue dvs [9,13,13,13]
    using M = MoveId;
    return {{
        Pokemon::make(Species::PIDGEOT,   56, d, {M::QUICK_ATTACK, M::WHIRLWIND, M::WING_ATTACK, M::MIRROR_MOVE}),
        Pokemon::make(Species::ALAKAZAM,  54, d, {M::DISABLE, M::RECOVER, M::PSYCHIC_M, M::REFLECT}),
        Pokemon::make(Species::RHYDON,    56, d, {M::FURY_ATTACK, M::SANDSTORM, M::ROCK_SLIDE, M::EARTHQUAKE}),
        Pokemon::make(Species::GYARADOS,  58, d, {M::TWISTER, M::HYDRO_PUMP, M::RAIN_DANCE, M::HYPER_BEAM}),
        Pokemon::make(Species::EXEGGUTOR, 58, d, {M::SUNNY_DAY, M::LEECH_SEED, M::EGG_BOMB, M::SOLARBEAM}),
        Pokemon::make(Species::ARCANINE,  58, d, {M::ROAR, M::SWIFT, M::FLAMETHROWER, M::EXTREMESPEED}),
    }};
}

} // namespace tsim
