// Turn loop, move execution, effects, end-of-turn residuals, faint/switch.
// Approximate Gen-2 battle (triage quality). Both sides AI-controlled.
#pragma once
#include "ai.hpp"

namespace tsim {

enum class Winner : uint8_t { RED, BLUE, DRAW };

struct Battle {
    BattleState st;
    Rng rng;
    bool verbose;
    bool flinch[2] = {false, false};         // index 0 = red, 1 = blue (per turn)
    bool forced_switch[2] = {false, false};  // got Roar/Whirlwind'd out this turn
    int end_red_alive = 6, end_blue_alive = 6;  // survivors at battle end (margin metric)
    // Filter-rule violation flags (checked per turn, like the fair hunt does):
    bool v_diff2 = false;   // KO-diff >= 2 against Blue at any point
    bool v_A     = false;   // any Blue faint while Red's Pikachu still alive
    bool v_B     = false;   // Blue's 2nd faint while Red's Blastoise still alive
    bool v_open  = false;
    int max_deficit = 0;       // worst blueF-redF ever reached   // blueF > redF while redF < 2 (generalized opening rule)
    bool pidgeot_koed_pikachu = false;   // Pidgeot landed the finishing blow on Red's Pikachu
    long pidgeot_dmg_blastoise = 0;      // total HP Pidgeot dealt to Red's Blastoise
    bool pidgeot_koed_blastoise = false; // Pidgeot also KO'd Blastoise

    // --- behavior tallies (per battle; main.cpp aggregates conditionally) ---
    long mv_use[2][(int)MoveId::COUNT] = {};   // deliberate move choices, per side
    long item_use[2] = {0, 0};                 // Full Restore uses
    long sw_voluntary[2][(int)Species::COUNT] = {};  // AI chose to switch (mid-battle)
    long sw_replace[2][(int)Species::COUNT]   = {};  // sent in after a faint
    long sw_forced[2][(int)Species::COUNT]    = {};  // dragged in by Roar/Whirlwind (random)

    explicit Battle(uint64_t seed, bool v = false)
        : st{}, rng(seed), verbose(v) { st.red.team = make_red(); st.blue.team = make_blue(); }

    Side& side(int i) { return i == 0 ? st.red : st.blue; }

    // Accuracy stage multiplier x100 (combined acc - eva), clamped.
    static int acc_mult(int stage) {
        static const int t[13] = {33,36,43,50,60,75,100,133,166,200,250,266,300};
        return t[std::clamp(stage, -6, 6) + 6];
    }

    bool weather_immune_sand(const Pokemon& p) {
        return p.t1==Type::ROCK||p.t2==Type::ROCK||p.t1==Type::GROUND||p.t2==Type::GROUND||
               p.t1==Type::STEEL||p.t2==Type::STEEL;
    }

    int pick_switch(Side& s, Side& foe) {
        // Faithful port of FindMonInOTPartyToSwitchIntoBattle/ScoreMonTypeMatchups
        // (engine/battle/core.asm): the trainer's faint replacement is chosen by
        // type matchup, NOT by damage. Priority, by party order:
        //   tier 1: a bench mon that has a super-effective move vs foe's active
        //   tier 2: a bench mon foe's active is NOT super-effective against
        //   tier 3: random among alive bench mons
        const Pokemon& op = foe.mon();
        int tier1 = -1, tier2 = -1;
        for (int i = 0; i < 6; ++i) {
            if (i == s.active || s.team[i].fainted()) continue;
            const Pokemon& c = s.team[i];
            bool se_move = false;
            for (MoveId m : c.moves) {
                if (m == MoveId::NONE) continue;
                const Move& mv = move(m);
                if (mv.power > 0 && type_eff_x100(mv.type, op.t1, op.t2) > 100) { se_move = true; break; }
            }
            if (se_move && tier1 < 0) tier1 = i;
            bool op_se = type_eff_x100(op.t1, c.t1, c.t2) > 100 ||
                         (op.t2 != op.t1 && type_eff_x100(op.t2, c.t1, c.t2) > 100);
            if (!op_se && tier2 < 0) tier2 = i;
        }
        if (tier1 >= 0) return tier1;
        if (tier2 >= 0) return tier2;
        int opts[6], n = 0;
        for (int i = 0; i < 6; ++i) if (i != s.active && !s.team[i].fainted()) opts[n++] = i;
        return n ? opts[rng.below(n)] : -1;
    }

    void try_status(Pokemon& t, Status s, int chance) {
        if (t.status != Status::NONE) return;
        if (s == Status::BURN && (t.t1==Type::FIRE||t.t2==Type::FIRE)) return;
        if (s == Status::FREEZE && (t.t1==Type::ICE||t.t2==Type::ICE)) return;
        if (!rng.chance(chance)) return;
        t.status = s;
        if (s == Status::SLEEP) t.sleep_turns = (int)rng.range(1, 3);
    }

    // Apply a move from atk's active onto def's active. moved_first gates flinch.
    void apply_move(int ai, MoveId mid, int slot, bool moved_first, bool is_mirror) {
        Side& atk = side(ai); Side& def = side(1 - ai);
        Pokemon& a = atk.mon(); Pokemon& d = def.mon();
        const Move& mv = move(mid);

        if (verbose) std::printf("    %s %s uses %s\n", ai == 0 ? "RED" : "BLUE", base(a.species).name, mv.name);
        if (slot >= 0 && !is_mirror) { atk.last_move_idx = slot; atk.shown[slot] = true; }

        // Two-turn SolarBeam charge.
        if (mv.effect == Effect::SOLARBEAM && !atk.charging && st.weather != Weather::SUN) {
            atk.charging = true; atk.charging_move = mid; return;
        }
        atk.charging = false;

        // Accuracy (Swift / always-hit never misses; Thunder always hits in rain).
        bool always = (mv.effect == Effect::ALWAYS_HIT);
        bool thunder_rain = (mv.effect == Effect::THUNDER && st.weather == Weather::RAIN);
        if (mv.accuracy > 0 && !always && !thunder_rain) {
            int acc = mv.accuracy * acc_mult(a.st_acc - d.st_eva) / 100;
            if (mv.effect == Effect::THUNDER && st.weather == Weather::SUN) acc = acc * 50 / 100;
            if (!rng.chance(acc < 1 ? 1 : acc)) {
                if (mv.effect == Effect::HYPER_BEAM) atk.must_recharge = true;
                return; // missed
            }
        }

        // Damaging moves.
        if (mv.power > 0) {
            int hits = (mv.effect == Effect::MULTI_HIT) ? (int)rng.range(2, 5) : 1;
            int total = 0;
            for (int h = 0; h < hits && !d.fainted(); ++h) {
                auto r = damage_calc(a, d, mv, st.weather, def.reflect(), def.light_screen(), rng);
                d.hp -= r.damage; total += r.damage;
                if (d.hp < 0) d.hp = 0;
            }
            // record Pidgeot KOing Pikachu (Blue attacking; Mirror Move counts,
            // since the attacker is still Pidgeot)
            if (ai == 1 && a.species == Species::PIDGEOT && d.species == Species::PIKACHU && d.hp == 0)
                pidgeot_koed_pikachu = true;
            if (ai == 1 && a.species == Species::PIDGEOT && d.species == Species::BLASTOISE) {
                pidgeot_dmg_blastoise += total;
                if (d.hp == 0) pidgeot_koed_blastoise = true;
            }
            // Thaw if hit by a Fire move.
            if (mv.type == Type::FIRE && d.status == Status::FREEZE) d.status = Status::NONE;
            // Drain (Giga Drain).
            if (mv.effect == Effect::LEECH_HIT) { a.hp = std::min(a.max_hp, a.hp + total / 2); }
            // Secondary effects (only if target still alive).
            if (!d.fainted() && mv.chance > 0) {
                switch (mv.effect) {
                    case Effect::PARALYZE_HIT: case Effect::THUNDER: try_status(d, Status::PARALYZE, mv.chance); break;
                    case Effect::BURN_HIT:   try_status(d, Status::BURN, mv.chance); break;
                    case Effect::FREEZE_HIT: try_status(d, Status::FREEZE, mv.chance); break;
                    case Effect::SP_DEF_DOWN_HIT: if (rng.chance(mv.chance) && d.st_spdef > -6) d.st_spdef--; break;
                    case Effect::ACCURACY_DOWN_HIT: if (rng.chance(mv.chance) && d.st_acc > -6) d.st_acc--; break;
                    case Effect::FLINCH_HIT: case Effect::TWISTER:
                        if (moved_first && rng.chance(mv.chance)) flinch[1 - ai] = true;
                        break;
                    default: break;
                }
            }
            if (mv.effect == Effect::SNORE && moved_first && !d.fainted() && rng.chance(mv.chance)) flinch[1 - ai] = true;
            if (mv.effect == Effect::HYPER_BEAM) atk.must_recharge = true;
            // Trapping.
            if (mv.effect == Effect::TRAP_TARGET && def.trap_turns == 0) def.trap_turns = (int)rng.range(2, 5);
            return;
        }

        // Status / field moves.
        switch (mv.effect) {
            case Effect::ATTACK_DOWN_2: d.st_atk = std::max(-6, d.st_atk - 2); break;
            case Effect::SP_DEF_UP_2:   a.st_spdef = std::min(6, a.st_spdef + 2); break;
            case Effect::REFLECT:       if (!atk.reflect()) atk.reflect_turns = 5; break;
            case Effect::HEAL:
                if (mid == MoveId::REST) { a.hp = a.max_hp; a.status = Status::SLEEP; a.sleep_turns = 2; }
                else {
                    int heal = a.max_hp / 2;                          // Recover
                    if (mid == MoveId::SYNTHESIS) {
                        if (st.weather == Weather::SUN) heal = a.max_hp * 2 / 3;
                        else if (st.weather != Weather::NONE) heal = a.max_hp / 4;
                    }
                    a.hp = std::min(a.max_hp, a.hp + heal);
                }
                break;
            case Effect::SUNNY_DAY:  st.weather = Weather::SUN; st.weather_turns = 5; break;
            case Effect::RAIN_DANCE: st.weather = Weather::RAIN; st.weather_turns = 5; break;
            case Effect::SANDSTORM:  st.weather = Weather::SANDSTORM; st.weather_turns = 5; break;
            case Effect::LEECH_SEED: if (!is_grass(d) && !def.leech_seeded) def.leech_seeded = true; break;
            case Effect::FORCE_SWITCH: {
                if (def.alive_count() > 1) {
                    int opts[6], n = 0;
                    for (int i = 0; i < 6; ++i) if (i != def.active && !def.team[i].fainted()) opts[n++] = i;
                    int picked = opts[rng.below(n)];
                    sw_forced[1 - ai][(int)def.team[picked].species]++;
                    def.on_switch(picked);
                    forced_switch[1 - ai] = true;  // cancels the switched-out mon's queued action
                }
                break;
            }
            case Effect::MIRROR_MOVE:
                if (!is_mirror && def.last_move_idx >= 0) {
                    MoveId copied = d.moves[def.last_move_idx];
                    if (copied != MoveId::NONE) apply_move(ai, copied, -1, moved_first, true);
                }
                break;
            case Effect::DISABLE:
                if (atk.disabled_idx < 0 && def.last_move_idx >= 0) { def.disabled_idx = def.last_move_idx; def.disable_turns = 4; }
                break;
            default: break;
        }
    }

    // Freeze/paralysis/flinch gate (sleep handled in run() for the Snore exception).
    bool can_act(int ai) {
        Side& s = side(ai); Pokemon& m = s.mon();
        if (flinch[ai]) return false;
        if (m.status == Status::FREEZE) { if (rng.chance(10)) m.status = Status::NONE; else return false; }
        if (m.status == Status::PARALYZE && rng.chance(25)) return false;
        return true;
    }

    void end_of_turn() {
        for (int i = 0; i < 2; ++i) {
            Side& s = side(i);
            Pokemon& m = s.mon();
            if (m.fainted()) continue;
            if (st.weather == Weather::SANDSTORM && !weather_immune_sand(m)) { m.hp -= std::max(1, m.max_hp / 8); }
            if (m.status == Status::BURN || m.status == Status::POISON) m.hp -= std::max(1, m.max_hp / 8);
            if (m.hp < 0) m.hp = 0;
        }
        // Leech seed: drain from seeded active to opposing active.
        for (int i = 0; i < 2; ++i) {
            Side& s = side(i); Side& o = side(1 - i);
            if (s.leech_seeded && !s.mon().fainted()) {
                int amt = std::max(1, s.mon().max_hp / 8);
                s.mon().hp = std::max(0, s.mon().hp - amt);
                if (!o.mon().fainted()) o.mon().hp = std::min(o.mon().max_hp, o.mon().hp + amt);
            }
        }
        // Trap chip + counter.
        for (int i = 0; i < 2; ++i) {
            Side& s = side(i);
            if (s.trap_turns > 0 && !s.mon().fainted()) { s.mon().hp = std::max(0, s.mon().hp - std::max(1, s.mon().max_hp / 16)); s.trap_turns--; }
        }
        // Counters.
        for (int i = 0; i < 2; ++i) {
            Side& s = side(i);
            if (s.reflect_turns > 0) s.reflect_turns--;
            if (s.screen_turns > 0) s.screen_turns--;
            if (s.disable_turns > 0 && --s.disable_turns == 0) s.disabled_idx = -1;
        }
        if (st.weather_turns > 0 && --st.weather_turns == 0) st.weather = Weather::NONE;
    }

    Winner finish(Winner w) {
        end_red_alive = st.red.alive_count();
        end_blue_alive = st.blue.alive_count();
        if (verbose) {
            const char* ws = w == Winner::RED ? "RED" : w == Winner::BLUE ? "BLUE" : "DRAW";
            std::printf("== %s wins on turn %d (Red survivors %d, Blue survivors %d) ==\n",
                        ws, st.turn, end_red_alive, end_blue_alive);
        }
        return w;
    }

    // Returns the winning side, or DRAW on turn cap.
    Winner run() {
        const int CAP = 1000;
        while (st.turn < CAP) {
            flinch[0] = flinch[1] = false;
            forced_switch[0] = forced_switch[1] = false;

            // --- Action selection ---
            int act_slot[2]; MoveId act_move[2]; int act_kind[2]; int act_switch[2]; // kind: 0 move,1 item,2 recharge,3 switch
            for (int i = 0; i < 2; ++i) {
                Side& s = side(i); Side& f = side(1 - i); Pokemon& m = s.mon();
                if (s.must_recharge) { s.must_recharge = false; act_kind[i] = 2; continue; }
                if (s.charging) { act_kind[i] = 0; act_move[i] = s.charging_move; act_slot[i] = -1; continue; }
                // Voluntary mid-battle switching: DISABLED. The emulator (source of
                // truth) shows the trainer AI performs ZERO voluntary switches in
                // this Red-vs-Blue matchup over 20k battles (CheckAbleToSwitch's
                // conditions are never met here) -- it only ever sends a new mon as
                // a faint replacement. Modeling it (as the old switch_score/20%-roll
                // did) was a pure artifact that fielded the wrong mons.
                // Item: Full Restore. Only when the active mon is the trainer's
                // highest-level mon (items.asm .IsHighestLevel) -> Red heals ONLY
                // Pikachu. Use threshold: <25% always, 25-50% at 50% chance.
                if (s.full_restores > 0 && is_highest_level(s) &&
                    ((m.hp * 4 < m.max_hp) || (m.hp * 2 < m.max_hp && rng.chance(50)))) {
                    act_kind[i] = 1; item_use[i]++; continue;
                }
                int slot = ai_choose_move(st, s, f, rng);
                act_kind[i] = 0; act_slot[i] = slot; act_move[i] = m.moves[slot];
                mv_use[i][(int)m.moves[slot]]++;   // deliberate move choice
                if (m.pp[slot] > 0) m.pp[slot]--;
            }

            // --- Order: items first, then priority bracket, then speed ---
            auto prio = [&](int i) {
                if (act_kind[i] == 3) return 4;            // switch
                if (act_kind[i] == 1) return 3;            // item
                if (act_kind[i] == 2) return 2;            // recharge resolves as a non-action early
                if (act_move[i] != MoveId::NONE && move(act_move[i]).effect == Effect::PRIORITY_HIT) return 1;
                return 0;
            };
            int order[2] = {0, 1};
            bool first0;
            if (prio(0) != prio(1)) first0 = prio(0) > prio(1);
            else if (eff_speed(st.red) != eff_speed(st.blue)) first0 = eff_speed(st.red) > eff_speed(st.blue);
            else first0 = rng.below(2) == 0;
            if (!first0) { order[0] = 1; order[1] = 0; }

            // --- Resolve ---
            for (int k = 0; k < 2; ++k) {
                int i = order[k];
                Side& s = side(i);
                if (s.mon().fainted() || forced_switch[i]) continue;
                if (act_kind[i] == 3) { if (verbose) std::printf("    %s switches to %s\n", i==0?"RED":"BLUE", base(s.team[act_switch[i]].species).name); s.on_switch(act_switch[i]); continue; }
                if (act_kind[i] == 1) { if (verbose) std::printf("    %s uses Full Restore\n", i==0?"RED":"BLUE"); s.full_restores--; s.mon().hp = s.mon().max_hp; s.mon().status = Status::NONE; s.mon().sleep_turns = 0; continue; }
                if (act_kind[i] == 2) { if (verbose) std::printf("    %s recharges\n", i==0?"RED":"BLUE"); continue; }
                Pokemon& m = s.mon();
                // Sleep: decrement; only Snore acts while asleep; waking loses the turn.
                if (m.status == Status::SLEEP) {
                    if (m.sleep_turns > 0) m.sleep_turns--;
                    if (m.sleep_turns == 0) { m.status = Status::NONE; continue; }
                    if (move(act_move[i]).effect != Effect::SNORE || flinch[i]) continue;
                    apply_move(i, act_move[i], act_slot[i], k == 0, false);
                    continue;
                }
                if (!can_act(i)) continue;
                apply_move(i, act_move[i], act_slot[i], k == 0, false);
            }

            end_of_turn();

            // --- Faints -> forced replacement ---
            for (int i = 0; i < 2; ++i) {
                Side& s = side(i);
                if (s.mon().fainted() && s.alive_count() > 0) {
                    int r = pick_switch(s, side(1 - i));
                    if (r >= 0) { sw_replace[i][(int)s.team[r].species]++; s.on_switch(r); }
                }
            }

            {
                int redF = 6 - st.red.alive_count();
                int blueF = 6 - st.blue.alive_count();
                bool pika_alive = st.red.team[0].hp > 0;
                bool blast_alive = st.red.team[5].hp > 0;
                if (blueF - redF > max_deficit) max_deficit = blueF - redF;
                if (blueF - redF >= 2) v_diff2 = true;
                if (blueF >= 1 && pika_alive) v_A = true;
                if (blueF >= 2 && blast_alive) v_B = true;
                if (redF < 2 && blueF > redF) v_open = true;
            }
            if (st.red.alive_count() == 0 && st.blue.alive_count() == 0) return finish(Winner::DRAW);
            if (st.blue.alive_count() == 0) return finish(Winner::RED);
            if (st.red.alive_count() == 0) return finish(Winner::BLUE);

            if (verbose) {
                std::printf("T%-3d  RED %-10s %3d/%-3d   BLUE %-10s %3d/%-3d   weather=%d\n",
                            st.turn, base(st.red.mon().species).name, st.red.mon().hp, st.red.mon().max_hp,
                            base(st.blue.mon().species).name, st.blue.mon().hp, st.blue.mon().max_hp, (int)st.weather);
            }
            st.red.turns_out++; st.blue.turns_out++;
            st.turn++;
        }
        return finish(Winner::DRAW);
    }
};

} // namespace tsim
