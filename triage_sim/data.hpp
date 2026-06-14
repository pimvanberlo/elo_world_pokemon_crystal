// Static Gen-2 data: types, type chart, species base stats, moves.
// Transcribed from the pokecrystal disassembly (data/types/type_matchups.asm,
// data/pokemon/base_stats/*, data/moves/moves.asm). Scoped to the Red-vs-Blue
// matchup only. See ../sim_ai_scoring_checklist.md for the wider plan.
#pragma once
#include <cstdint>
#include <cstddef>

namespace tsim {

// ---- Types ------------------------------------------------------------------
enum class Type : uint8_t {
    NORMAL, FIGHTING, FLYING, POISON, GROUND, ROCK, BUG, GHOST, STEEL,
    FIRE, WATER, GRASS, ELECTRIC, PSYCHIC, ICE, DRAGON, DARK,
    NONE
};

// Gen-2 physical/special split is by TYPE: the special set is
// {Fire, Water, Grass, Electric, Psychic, Ice, Dragon, Dark}. Everything else
// (Normal..Steel) is physical.
constexpr bool is_special_type(Type t) {
    return t >= Type::FIRE && t <= Type::DARK;
}

// Effectiveness as a multiplier x10 (so 5 = x0.5, 20 = x2). Dual types multiply.
struct Matchup { Type atk; Type def; uint8_t mult_x10; };

// From data/types/type_matchups.asm (pre-Foresight section only; Foresight
// removes Ghost immunities, irrelevant here). 0 = no effect, 5 = NVE, 20 = SE.
constexpr Matchup TYPE_CHART[] = {
    {Type::NORMAL, Type::ROCK, 5}, {Type::NORMAL, Type::STEEL, 5},
    {Type::FIRE, Type::FIRE, 5}, {Type::FIRE, Type::WATER, 5}, {Type::FIRE, Type::GRASS, 20},
    {Type::FIRE, Type::ICE, 20}, {Type::FIRE, Type::BUG, 20}, {Type::FIRE, Type::ROCK, 5},
    {Type::FIRE, Type::DRAGON, 5}, {Type::FIRE, Type::STEEL, 20},
    {Type::WATER, Type::FIRE, 20}, {Type::WATER, Type::WATER, 5}, {Type::WATER, Type::GRASS, 5},
    {Type::WATER, Type::GROUND, 20}, {Type::WATER, Type::ROCK, 20}, {Type::WATER, Type::DRAGON, 5},
    {Type::ELECTRIC, Type::WATER, 20}, {Type::ELECTRIC, Type::ELECTRIC, 5}, {Type::ELECTRIC, Type::GRASS, 5},
    {Type::ELECTRIC, Type::GROUND, 0}, {Type::ELECTRIC, Type::FLYING, 20}, {Type::ELECTRIC, Type::DRAGON, 5},
    {Type::GRASS, Type::FIRE, 5}, {Type::GRASS, Type::WATER, 20}, {Type::GRASS, Type::GRASS, 5},
    {Type::GRASS, Type::POISON, 5}, {Type::GRASS, Type::GROUND, 20}, {Type::GRASS, Type::FLYING, 5},
    {Type::GRASS, Type::BUG, 5}, {Type::GRASS, Type::ROCK, 20}, {Type::GRASS, Type::DRAGON, 5},
    {Type::GRASS, Type::STEEL, 5},
    {Type::ICE, Type::WATER, 5}, {Type::ICE, Type::GRASS, 20}, {Type::ICE, Type::ICE, 5},
    {Type::ICE, Type::GROUND, 20}, {Type::ICE, Type::FLYING, 20}, {Type::ICE, Type::DRAGON, 20},
    {Type::ICE, Type::STEEL, 5}, {Type::ICE, Type::FIRE, 5},
    {Type::FIGHTING, Type::NORMAL, 20}, {Type::FIGHTING, Type::ICE, 20}, {Type::FIGHTING, Type::POISON, 5},
    {Type::FIGHTING, Type::FLYING, 5}, {Type::FIGHTING, Type::PSYCHIC, 5}, {Type::FIGHTING, Type::BUG, 5},
    {Type::FIGHTING, Type::ROCK, 20}, {Type::FIGHTING, Type::DARK, 20}, {Type::FIGHTING, Type::STEEL, 20},
    {Type::POISON, Type::GRASS, 20}, {Type::POISON, Type::POISON, 5}, {Type::POISON, Type::GROUND, 5},
    {Type::POISON, Type::ROCK, 5}, {Type::POISON, Type::GHOST, 5}, {Type::POISON, Type::STEEL, 0},
    {Type::GROUND, Type::FIRE, 20}, {Type::GROUND, Type::ELECTRIC, 20}, {Type::GROUND, Type::GRASS, 5},
    {Type::GROUND, Type::POISON, 20}, {Type::GROUND, Type::FLYING, 0}, {Type::GROUND, Type::BUG, 5},
    {Type::GROUND, Type::ROCK, 20}, {Type::GROUND, Type::STEEL, 20},
    {Type::FLYING, Type::ELECTRIC, 5}, {Type::FLYING, Type::GRASS, 20}, {Type::FLYING, Type::FIGHTING, 20},
    {Type::FLYING, Type::BUG, 20}, {Type::FLYING, Type::ROCK, 5}, {Type::FLYING, Type::STEEL, 5},
    {Type::PSYCHIC, Type::FIGHTING, 20}, {Type::PSYCHIC, Type::POISON, 20}, {Type::PSYCHIC, Type::PSYCHIC, 5},
    {Type::PSYCHIC, Type::DARK, 0}, {Type::PSYCHIC, Type::STEEL, 5},
    {Type::BUG, Type::FIRE, 5}, {Type::BUG, Type::GRASS, 20}, {Type::BUG, Type::FIGHTING, 5},
    {Type::BUG, Type::POISON, 5}, {Type::BUG, Type::FLYING, 5}, {Type::BUG, Type::PSYCHIC, 20},
    {Type::BUG, Type::GHOST, 5}, {Type::BUG, Type::DARK, 20}, {Type::BUG, Type::STEEL, 5},
    {Type::ROCK, Type::FIRE, 20}, {Type::ROCK, Type::ICE, 20}, {Type::ROCK, Type::FIGHTING, 5},
    {Type::ROCK, Type::GROUND, 5}, {Type::ROCK, Type::FLYING, 20}, {Type::ROCK, Type::BUG, 20},
    {Type::ROCK, Type::STEEL, 5},
    {Type::GHOST, Type::NORMAL, 0}, {Type::GHOST, Type::PSYCHIC, 20}, {Type::GHOST, Type::DARK, 5},
    {Type::GHOST, Type::STEEL, 5}, {Type::GHOST, Type::GHOST, 20},
    {Type::DRAGON, Type::DRAGON, 20}, {Type::DRAGON, Type::STEEL, 5},
    {Type::DARK, Type::FIGHTING, 5}, {Type::DARK, Type::PSYCHIC, 20}, {Type::DARK, Type::GHOST, 20},
    {Type::DARK, Type::DARK, 5}, {Type::DARK, Type::STEEL, 5},
    {Type::STEEL, Type::FIRE, 5}, {Type::STEEL, Type::WATER, 5}, {Type::STEEL, Type::ELECTRIC, 5},
    {Type::STEEL, Type::ICE, 20}, {Type::STEEL, Type::ROCK, 20}, {Type::STEEL, Type::STEEL, 5},
};

// Returns effectiveness x10 for an attacking type against one defending type.
constexpr uint8_t type_mult_x10(Type atk, Type def) {
    for (const auto& m : TYPE_CHART)
        if (m.atk == atk && m.def == def) return m.mult_x10;
    return 10; // neutral if not listed
}

// ---- Species & base stats ---------------------------------------------------
enum class Species : uint8_t {
    PIKACHU, ESPEON, SNORLAX, VENUSAUR, CHARIZARD, BLASTOISE,   // Red
    PIDGEOT, ALAKAZAM, RHYDON, GYARADOS, EXEGGUTOR, ARCANINE,   // Blue
    COUNT
};

struct BaseStats {
    const char* name;
    uint8_t hp, atk, def, spd, spatk, spdef;
    Type t1, t2;
};

// data/pokemon/base_stats/*.asm  (hp, atk, def, spd, spatk, spdef)
constexpr BaseStats BASE_STATS[] = {
    {"Pikachu",   35,  55,  30,  90,  50,  40, Type::ELECTRIC, Type::ELECTRIC},
    {"Espeon",    65,  65,  60, 110, 130,  95, Type::PSYCHIC,  Type::PSYCHIC},
    {"Snorlax",  160, 110,  65,  30,  65, 110, Type::NORMAL,   Type::NORMAL},
    {"Venusaur",  80,  82,  83,  80, 100, 100, Type::GRASS,    Type::POISON},
    {"Charizard", 78,  84,  78, 100, 109,  85, Type::FIRE,     Type::FLYING},
    {"Blastoise", 79,  83, 100,  78,  85, 105, Type::WATER,    Type::WATER},
    {"Pidgeot",   83,  80,  75,  91,  70,  70, Type::NORMAL,   Type::FLYING},
    {"Alakazam",  55,  50,  45, 120, 135,  85, Type::PSYCHIC,  Type::PSYCHIC},
    {"Rhydon",   105, 130, 120,  40,  45,  45, Type::GROUND,   Type::ROCK},
    {"Gyarados",  95, 125,  79,  81,  60, 100, Type::WATER,    Type::FLYING},
    {"Exeggutor", 95,  95,  85,  55, 125,  65, Type::GRASS,    Type::PSYCHIC},
    {"Arcanine",  90, 110,  80,  95, 100,  80, Type::FIRE,     Type::FIRE},
};
static_assert(sizeof(BASE_STATS) / sizeof(BASE_STATS[0]) == (size_t)Species::COUNT,
              "BASE_STATS must have one entry per Species");

constexpr const BaseStats& base(Species s) { return BASE_STATS[(size_t)s]; }

// ---- Moves ------------------------------------------------------------------
// Effect categories needed for this matchup. Names mirror pokecrystal EFFECT_*.
enum class Effect : uint8_t {
    NORMAL_HIT, PRIORITY_HIT, MULTI_HIT, FLINCH_HIT,
    PARALYZE_HIT, BURN_HIT, FREEZE_HIT, SP_DEF_DOWN_HIT, ACCURACY_DOWN_HIT,
    THUNDER, SNORE, ALWAYS_HIT, LEECH_HIT, SOLARBEAM, HYPER_BEAM, TWISTER,
    ATTACK_DOWN_2, SP_DEF_UP_2, REFLECT, HEAL,
    SUNNY_DAY, RAIN_DANCE, SANDSTORM, LEECH_SEED, TRAP_TARGET,
    FORCE_SWITCH, MIRROR_MOVE, DISABLE,
};

enum class MoveId : uint8_t {
    CHARM, QUICK_ATTACK, THUNDERBOLT, THUNDER, MUD_SLAP, REFLECT, SWIFT, PSYCHIC_M,
    AMNESIA, SNORE, REST, BODY_SLAM, SUNNY_DAY, GIGA_DRAIN, SYNTHESIS, SOLARBEAM,
    FLAMETHROWER, WING_ATTACK, SLASH, FIRE_SPIN, RAIN_DANCE, SURF, BLIZZARD, WHIRLPOOL,
    WHIRLWIND, MIRROR_MOVE, DISABLE, RECOVER, FURY_ATTACK, SANDSTORM, ROCK_SLIDE,
    EARTHQUAKE, TWISTER, HYDRO_PUMP, HYPER_BEAM, LEECH_SEED, EGG_BOMB, ROAR, EXTREMESPEED,
    NONE, COUNT
};

struct Move {
    const char* name;
    Effect effect;
    uint8_t power;
    Type type;
    uint8_t accuracy;   // out of 100
    uint8_t pp;
    uint8_t chance;     // secondary-effect % (0 if none)
    bool high_crit;     // Slash etc.
};

// data/moves/moves.asm (effect, power, type, accuracy, pp, secondary chance).
// NOTE: Earthquake/Twister keep their damaging behavior here; their AI_Smart
// handlers (vs Dig/Fly) are no-ops in this matchup so we don't special-case them.
constexpr Move MOVES[] = {
    {"Charm",       Effect::ATTACK_DOWN_2,    0,  Type::NORMAL,   100, 20,  0, false},
    {"QuickAttack", Effect::PRIORITY_HIT,    40,  Type::NORMAL,   100, 30,  0, false},
    {"Thunderbolt", Effect::PARALYZE_HIT,    95,  Type::ELECTRIC, 100, 15, 10, false},
    {"Thunder",     Effect::THUNDER,        120,  Type::ELECTRIC,  70, 10, 30, false},
    {"MudSlap",     Effect::ACCURACY_DOWN_HIT,20, Type::GROUND,   100, 10,100, false},
    {"Reflect",     Effect::REFLECT,          0,  Type::PSYCHIC,  100, 20,  0, false},
    {"Swift",       Effect::ALWAYS_HIT,      60,  Type::NORMAL,   100, 20,  0, false},
    {"Psychic",     Effect::SP_DEF_DOWN_HIT, 90,  Type::PSYCHIC,  100, 10, 10, false},
    {"Amnesia",     Effect::SP_DEF_UP_2,      0,  Type::PSYCHIC,  100, 20,  0, false},
    {"Snore",       Effect::SNORE,           40,  Type::NORMAL,   100, 15, 30, false},
    {"Rest",        Effect::HEAL,             0,  Type::PSYCHIC,  100, 10,  0, false},
    {"BodySlam",    Effect::PARALYZE_HIT,    85,  Type::NORMAL,   100, 15, 30, false},
    {"SunnyDay",    Effect::SUNNY_DAY,        0,  Type::FIRE,      90,  5,  0, false},
    {"GigaDrain",   Effect::LEECH_HIT,       60,  Type::GRASS,    100,  5,  0, false},
    {"Synthesis",   Effect::HEAL,             0,  Type::GRASS,    100,  5,  0, false},
    {"SolarBeam",   Effect::SOLARBEAM,      120,  Type::GRASS,    100, 10,  0, false},
    {"Flamethrower",Effect::BURN_HIT,        95,  Type::FIRE,     100, 15, 10, false},
    {"WingAttack",  Effect::NORMAL_HIT,      60,  Type::FLYING,   100, 35,  0, false},
    {"Slash",       Effect::NORMAL_HIT,      70,  Type::NORMAL,   100, 20,  0, true},
    {"FireSpin",    Effect::TRAP_TARGET,     15,  Type::FIRE,      70, 15,  0, false},
    {"RainDance",   Effect::RAIN_DANCE,       0,  Type::WATER,     90,  5,  0, false},
    {"Surf",        Effect::NORMAL_HIT,      95,  Type::WATER,    100, 15,  0, false},
    {"Blizzard",    Effect::FREEZE_HIT,     120,  Type::ICE,       70,  5, 10, false},
    {"Whirlpool",   Effect::TRAP_TARGET,     15,  Type::WATER,     70, 15,  0, false},
    {"Whirlwind",   Effect::FORCE_SWITCH,     0,  Type::NORMAL,   100, 20,  0, false},
    {"MirrorMove",  Effect::MIRROR_MOVE,      0,  Type::FLYING,   100, 20,  0, false},
    {"Disable",     Effect::DISABLE,          0,  Type::NORMAL,    55, 20,  0, false},
    {"Recover",     Effect::HEAL,             0,  Type::NORMAL,   100, 20,  0, false},
    {"FuryAttack",  Effect::MULTI_HIT,       15,  Type::NORMAL,    85, 20,  0, false},
    {"Sandstorm",   Effect::SANDSTORM,        0,  Type::ROCK,     100, 10,  0, false},
    {"RockSlide",   Effect::FLINCH_HIT,      75,  Type::ROCK,      90, 10, 30, false},
    {"Earthquake",  Effect::NORMAL_HIT,     100,  Type::GROUND,   100, 10,  0, false},
    {"Twister",     Effect::TWISTER,         40,  Type::DRAGON,   100, 20, 20, false},
    {"HydroPump",   Effect::NORMAL_HIT,     120,  Type::WATER,     80,  5,  0, false},
    {"HyperBeam",   Effect::HYPER_BEAM,     150,  Type::NORMAL,    90,  5,  0, false},
    {"LeechSeed",   Effect::LEECH_SEED,       0,  Type::GRASS,     90, 10,  0, false},
    {"EggBomb",     Effect::NORMAL_HIT,     100,  Type::NORMAL,    75, 10,  0, false},
    {"Roar",        Effect::FORCE_SWITCH,     0,  Type::NORMAL,   100, 20,  0, false},
    {"ExtremeSpeed",Effect::PRIORITY_HIT,    80,  Type::NORMAL,   100,  5,  0, false},
};
static_assert(sizeof(MOVES) / sizeof(MOVES[0]) == (size_t)MoveId::COUNT - 1,
              "MOVES must have one entry per real MoveId (excluding NONE/COUNT)");

constexpr const Move& move(MoveId m) { return MOVES[(size_t)m]; }

} // namespace tsim
