import sys, os; sys.path.insert(0, os.getcwd()); sys.path.insert(0, "triage_sim/sb")
import time, battle_x_as_crystal as bx, sb_backend
bx.call_bgb = sb_backend.call_sameboy
t0 = time.time()
log = bx.run_battle_from_hashid("7!3y3dow", verbose=False)
dt = time.time() - t0
print("SameBoy battle: winner=%d turns=%d  (%.1fs)" % (int(log.winner), len(log.turns), dt))
print("BGB reference:  winner=1 turns=6")
for i, t in enumerate(log.turns):
    print("  turn %d: action=%d move=%d poke=%d  player_hp=%d enemy_hp=%d" % (
        i, t.selected_action, t.selected_move, t.selected_pokemon, t.player_mon.hp, t.enemy_mon.hp))
