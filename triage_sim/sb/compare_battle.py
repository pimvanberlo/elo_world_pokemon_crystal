import sys, os; sys.path.insert(0, os.getcwd()); sys.path.insert(0, "triage_sim/sb")
import battle_x_as_crystal as bx
HASHID = "7!3y3dow"
def sig(log):
    return (int(log.winner), [(t.selected_action, t.selected_move, t.selected_pokemon, t.player_mon.hp, t.enemy_mon.hp) for t in log.turns])
w1, t1 = sig(bx.run_battle_from_hashid(HASHID, verbose=False))
print("BGB done: winner=%d turns=%d" % (w1, len(t1)))
import sb_backend
bx.call_bgb = sb_backend.call_sameboy
w2, t2 = sig(bx.run_battle_from_hashid(HASHID, verbose=False))
print("SameBoy done: winner=%d turns=%d" % (w2, len(t2)))
print("WINNER match:", w1 == w2, " TURNS match:", t1 == t2)
for i in range(min(len(t1), len(t2))):
    if t1[i] != t2[i]:
        print("first divergence @turn %d:\n  BGB=%s\n  SB =%s" % (i, t1[i], t2[i])); break
