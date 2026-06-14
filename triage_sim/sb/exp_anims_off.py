"""Decisive check with animations OFF: BGB vs SameBoy must stay turn-exact;
also reports SameBoy battle time + frames (the speed payoff)."""
import sys, os, time
sys.path.insert(0, os.getcwd()); sys.path.insert(0, "triage_sim/sb")
import detrng_protocol
rom = detrng_protocol.install()
os.environ["SB_ROM"] = rom
import battle_x_as_crystal as bx
import utils.bgb as ub
detrng_protocol.install_anims_off(bx)
HASHID = "7!3y3dow"
def sig(log):
    return (int(log.winner), [(t.selected_action, t.selected_move, t.selected_pokemon,
                               t.player_mon.hp, t.enemy_mon.hp) for t in log.turns])
bx.call_bgb = detrng_protocol.wrap_normalized(ub.call_bgb)
w1, t1 = sig(bx.run_battle_from_hashid(HASHID, verbose=False))
print("BGB(anims off):     winner=%d turns=%d" % (w1, len(t1)))
import sb_backend
bx.call_bgb = detrng_protocol.wrap_normalized(sb_backend.call_sameboy)
f0 = sb_backend._lib.sb_frames(); t0 = time.time()
w2, t2 = sig(bx.run_battle_from_hashid(HASHID, verbose=False))
dt = time.time() - t0; df = sb_backend._lib.sb_frames() - f0
print("SameBoy(anims off): winner=%d turns=%d  (%.1fs, %d frames)" % (w2, len(t2), dt, df))
print("MATCH:", (w1, t1) == (w2, t2))
