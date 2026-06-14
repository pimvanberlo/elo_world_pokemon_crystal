// Stage-1 triage driver.
//   ./triage.exe [N]            run N AI-vs-AI battles, report Blue win rate + margin
//   ./triage.exe sample [seed]  print a turn-by-turn trace of one battle (correctness check)
// Feasibility estimate only, NOT seed-exact (see ../memory/gen2-rng-not-seedable.md).
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <chrono>
#include <thread>
#include <vector>
#include <string>
#include <mutex>
#include "battle.hpp"

using namespace tsim;

static uint64_t seed_for(long long i) { return (uint64_t)i * 0x9E3779B97F4A7C15ull + 0xD1B54A32D192ED03ull; }

int main(int argc, char** argv) {
    if (argc > 1 && std::strcmp(argv[1], "sample") == 0) {
        long long idx = (argc > 2) ? atoll(argv[2]) : 0;
        Battle b(seed_for(idx), /*verbose=*/true);
        b.run();
        return 0;
    }

    // 64-bit accumulators: MinGW `long` is 32-bit (LLP64), and a single shard of
    // a multi-billion run racks up billions of move-actions -> must use long long.
    long long N = (argc > 1) ? atoll(argv[1]) : 200000;
    long long S = (argc > 2) ? atoll(argv[2]) : 0;   // start offset (multi-process sharding)
    long long red = 0, blue = 0, draw = 0, blue_first = -1, draw_first = -1;
    long long w_diff2 = 0, w_A = 0, w_B = 0, w_open = 0, w_clean = 0, w_any = 0;
    long long red_surv_hist[7] = {0};   // Red survivors at battle end (lower = Blue did better)
    int best_blue = 6;             // fewest Red survivors Blue ever forced

    // Behavior tallies, aggregated ONLY over battles with end_red_alive>=3
    // (Blue KO'd <=3 of Red's mons) so the sim sample matches the emulator regime.
    long long g_mv[2][(int)MoveId::COUNT] = {};
    long long g_item[2] = {0, 0};
    long long g_sw_vol[2][(int)Species::COUNT] = {};
    long long g_sw_rep[2][(int)Species::COUNT] = {};
    long long g_sw_for[2][(int)Species::COUNT] = {};
    long long g_battles = 0, g_turns_actions[2] = {0, 0};
    // Among battles where Red lost or kept <=1 mon (Blue KO'd >=5), how often
    // Pidgeot was the one that defeated Pikachu.
    long long deep_total = 0, deep_pidgeot_pika = 0;
    // Among battles where Pidgeot defeated Pikachu: damage it then dealt to
    // Blastoise (the SE answer that comes in next), and whether it KO'd it.
    long long pp = 0, pp_dmg = 0, pp_koed_blast = 0, pp_faced_blast = 0;
    // How far Blue got (Red survivors 0..6), split by whether Pidgeot beat Pikachu.
    long long rf_by_pkp[2][7] = {};

    auto t0 = std::chrono::steady_clock::now();
    for (long long i = S; i < S + N; ++i) {
        Battle b(seed_for(i));
        Winner w = b.run();
        red_surv_hist[b.end_red_alive]++;
        if (b.end_red_alive < best_blue) best_blue = b.end_red_alive;
        rf_by_pkp[b.pidgeot_koed_pikachu ? 1 : 0][b.end_red_alive]++;
        if (b.pidgeot_koed_pikachu) {
            pp++; pp_dmg += b.pidgeot_dmg_blastoise;
            if (b.pidgeot_koed_blastoise) pp_koed_blast++;
            if (b.pidgeot_dmg_blastoise > 0) pp_faced_blast++;
        }
        if (b.end_red_alive <= 2) {   // Blue KO'd >=4 of Red's mons (2/1/0 left)
            deep_total++; if (b.pidgeot_koed_pikachu) deep_pidgeot_pika++;
            // print the index so the battle can be replayed with `sample <idx>`
            std::printf("DEEP @%lld red_left=%d pidgeot_koed_pikachu=%d\n",
                        i, b.end_red_alive, (int)b.pidgeot_koed_pikachu);
            std::fflush(stdout);
        }
        if (b.end_red_alive >= 3) {   // rf<=3 regime, matches emulator
            g_battles++;
            for (int sd = 0; sd < 2; ++sd) {
                g_item[sd] += b.item_use[sd];
                for (int m = 0; m < (int)MoveId::COUNT; ++m) { g_mv[sd][m] += b.mv_use[sd][m]; g_turns_actions[sd] += b.mv_use[sd][m]; }
                for (int s = 0; s < (int)Species::COUNT; ++s) {
                    g_sw_vol[sd][s] += b.sw_voluntary[sd][s];
                    g_sw_rep[sd][s] += b.sw_replace[sd][s];
                    g_sw_for[sd][s] += b.sw_forced[sd][s];
                }
            }
        }
        if (w == Winner::RED) ++red;
        else if (w == Winner::BLUE) {
            ++blue; if (blue_first < 0) blue_first = i;
            if (b.v_diff2) ++w_diff2;
            if (b.v_A) ++w_A;
            if (b.v_B) ++w_B;
            if (b.v_open) ++w_open;
            bool any = b.v_diff2 || b.v_open;   // the LIVE fair-hunt rules
            if (any) ++w_any; else ++w_clean;
            std::printf("WIN @%lld: maxdef=%d A=%d B=%d open=%d (end alive r%d b%d)\n",
                        i, b.max_deficit, (int)b.v_A, (int)b.v_B, (int)b.v_open,
                        b.end_red_alive, b.end_blue_alive);
            std::fflush(stdout);
        }
        else { ++draw; if (draw_first < 0) draw_first = i; }
    }
    auto t1 = std::chrono::steady_clock::now();
    double secs = std::chrono::duration<double>(t1 - t0).count();

    std::printf("Battles: %lld in %.2fs (%.0f/s)\n", N, secs, N / secs);
    std::printf("RED  wins: %12lld  (%.4f%%)\n", red,  100.0 * red  / N);
    std::printf("BLUE wins: %12lld  (%.4f%%)\n", blue, 100.0 * blue / N);
    std::printf("DRAWS:     %12lld  (%.4f%%)\n", draw, 100.0 * draw / N);
    std::printf("\nRed survivors at end (how close Blue got; 0 = Blue won):\n");
    for (int k = 0; k <= 6; ++k)
        std::printf("  %d Red left: %12lld  (%.5f%%)\n", k, red_surv_hist[k], 100.0 * red_surv_hist[k] / N);
    std::printf("Best Blue result: forced Red down to %d survivor(s).\n", best_blue);
    if (blue >= 1) {
        std::printf("\nFILTER FALSE-NEGATIVE ANALYSIS (%lld Blue wins):\n", blue);
        std::printf("  violated diff>=2 (rule C):        %lld\n", w_diff2);
        std::printf("  violated old rule A (Pikachu):    %lld\n", w_A);
        std::printf("  violated old rule B (Blastoise):  %lld\n", w_B);
        std::printf("  violated opening rule (general):  %lld\n", w_open);
        std::printf("  KILLED by live rules (open|C):    %lld\n", w_any);
        std::printf("  SURVIVE live rules (clean wins):  %lld\n", w_clean);
    }
    if (blue_first >= 0) std::printf("First Blue win at sim-index %lld\n", blue_first);
    if (draw_first >= 0) std::printf("First draw at sim-index %lld\n", draw_first);

    std::printf("#DEEPPIKA red_le1=%lld pidgeot_koed_pikachu=%lld\n", deep_total, deep_pidgeot_pika);
    std::printf("#PIKABLAST pp=%lld dmg=%lld koed=%lld faced=%lld\n", pp, pp_dmg, pp_koed_blast, pp_faced_blast);

    std::printf("\n========================================================\n");
    std::printf("Pidgeot defeated Pikachu in %lld / %lld battles (%.4f%%)\n", pp, N, 100.0 * pp / N);
    std::printf("\nHow far Blue got (how many of Red's 6 it KO'd), split:\n");
    for (int g = 1; g >= 0; --g) {
        long long tot = 0; for (int k = 0; k < 7; ++k) tot += rf_by_pkp[g][k];
        std::printf("  -- Pidgeot %s Pikachu: %lld battles (%.2f%%) --\n",
                    g ? "BEAT" : "did NOT beat", tot, 100.0 * tot / N);
        for (int k = 6; k >= 0; --k)
            if (rf_by_pkp[g][k])
                std::printf("       Blue KO'd %d of Red: %12lld  (%.4f%% of this group)\n",
                            6 - k, rf_by_pkp[g][k], 100.0 * rf_by_pkp[g][k] / (tot ? tot : 1));
    }

    // --- Behavior tables (rf<=3 regime), machine-parseable for the comparison ---
    const char* sidename[2] = {"RED", "BLUE"};
    std::printf("\n#BEHAVIOR rf<=3 battles=%lld\n", g_battles);
    for (int sd = 0; sd < 2; ++sd) {
        long long tot = g_turns_actions[sd]; if (tot < 1) tot = 1;
        for (int m = 0; m < (int)MoveId::COUNT; ++m)
            if (g_mv[sd][m] > 0)
                std::printf("#MOVE %s %-12s %lld %.4f\n", sidename[sd], move((MoveId)m).name,
                            g_mv[sd][m], 100.0 * g_mv[sd][m] / tot);
        std::printf("#ITEM %s FullRestore %lld\n", sidename[sd], g_item[sd]);
        for (int s = 0; s < (int)Species::COUNT; ++s) {
            if (g_sw_vol[sd][s]) std::printf("#SWITCH %s voluntary %-10s %lld\n", sidename[sd], base((Species)s).name, g_sw_vol[sd][s]);
            if (g_sw_rep[sd][s]) std::printf("#SWITCH %s replace   %-10s %lld\n", sidename[sd], base((Species)s).name, g_sw_rep[sd][s]);
            if (g_sw_for[sd][s]) std::printf("#SWITCH %s forced    %-10s %lld\n", sidename[sd], base((Species)s).name, g_sw_for[sd][s]);
        }
    }
    return 0;
}
