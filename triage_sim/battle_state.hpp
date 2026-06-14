// Battle state: two sides, weather, and the per-active volatile state that
// resets on switch. Both sides are AI-controlled ("elo world": AI vs AI).
#pragma once
#include "pokemon.hpp"
#include "damage.hpp"

namespace tsim {

struct Side {
    Team team;
    int active = 0;
    int full_restores = 2;          // trainer items (both Red and Blue carry 2)

    // Per-side screens (5 turns).
    int reflect_turns = 0;
    int screen_turns = 0;           // light screen (unused by these teams, kept for generality)

    // Per-active volatile (reset on switch via on_switch()).
    bool leech_seeded = false;
    int trap_turns = 0;             // bound by Fire Spin/Whirlpool; can't switch
    int disabled_idx = -1;          // move slot disabled
    int disable_turns = 0;
    bool must_recharge = false;     // after Hyper Beam
    bool charging = false;          // SolarBeam turn 1 done, release next
    MoveId charging_move = MoveId::NONE;
    int last_move_idx = -1;         // for Mirror Move / Disable
    int turns_out = 0;              // analog of wEnemyTurnsTaken (Setup/Cautious)
    bool shown[4] = {false,false,false,false};  // moves this active mon has revealed (wPlayerUsedMoves)

    Pokemon& mon() { return team[active]; }
    const Pokemon& mon() const { return team[active]; }

    bool reflect() const { return reflect_turns > 0; }
    bool light_screen() const { return screen_turns > 0; }

    void on_switch(int idx) {
        active = idx;
        leech_seeded = false; trap_turns = 0; disabled_idx = -1; disable_turns = 0;
        must_recharge = false; charging = false; charging_move = MoveId::NONE;
        last_move_idx = -1; turns_out = 0;
        shown[0] = shown[1] = shown[2] = shown[3] = false;
        // Stat stages and volatile reset on the *incoming* mon (they persist on it
        // only while out). Reset the mon we switch to.
        Pokemon& p = team[active];
        p.st_atk = p.st_def = p.st_spd = p.st_spatk = p.st_spdef = p.st_acc = p.st_eva = 0;
    }

    int alive_count() const {
        int n = 0; for (const auto& p : team) if (!p.fainted()) ++n; return n;
    }
};

struct BattleState {
    Side red;   // player side in the harness; AI-controlled here
    Side blue;  // enemy side
    Weather weather = Weather::NONE;
    int weather_turns = 0;
    int turn = 0;
};

} // namespace tsim
