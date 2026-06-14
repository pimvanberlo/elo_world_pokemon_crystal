"""Red-vs-Blue seed search on SameBoy under the detRNG protocol.
Every battle is emulator-independent: a Blue win found here replays EXACTLY in
BGB (movie pipeline included) with the same hashid + patched ROM.

  py -3.10 triage_sim/sb/sb_search.py [start_nonce] [count]
"""
import sys, os, time
sys.path.insert(0, os.getcwd())
sys.path.insert(0, "triage_sim/sb")

import detrng_protocol
rom = detrng_protocol.install()
os.environ["SB_ROM"] = rom

import battle_x_as_crystal as bx
import sb_backend
from protobuf.battle_pb2 import BattleSummary
from utils.hashids import encode_battle

detrng_protocol.install_anims_off(bx)
bx.call_bgb = detrng_protocol.wrap_normalized(sb_backend.call_sameboy)

RED_CLASS, RED_INSTANCE = 63, 1     # player side (corpus orientation)
BLUE_CLASS, BLUE_INSTANCE = 64, 1   # enemy side; Blue win == Winner.ENEMY

start = int(sys.argv[1]) if len(sys.argv) > 1 else 0
count = int(sys.argv[2]) if len(sys.argv) > 2 else 10

t0 = time.time()
done = 0
for nonce in range(start, start + count):
    hashid = encode_battle(RED_CLASS, RED_INSTANCE, BLUE_CLASS, BLUE_INSTANCE, nonce)
    bt0 = time.time()
    try:
        log = bx.run_battle_from_hashid(hashid, save_movie=False, verbose=False)
    except Exception as exc:
        print("nonce %d (%s): FAILED %r" % (nonce, hashid, exc), flush=True)
        continue
    done += 1
    dt = time.time() - bt0
    blue_won = (log.winner == BattleSummary.Winner.ENEMY)
    print("nonce %-6d %s: winner=%-6s turns=%-3d (%.2fs)" % (
        nonce, hashid, BattleSummary.Winner.Name(log.winner), len(log.turns), dt), flush=True)
    if blue_won:
        print("\n" + "=" * 60, flush=True)
        print("*** BLUE WIN FOUND: nonce=%d hashid=%s ***" % (nonce, hashid), flush=True)
        print("Replay in BGB with the detRNG protocol to record it.", flush=True)
        print("=" * 60, flush=True)
        break

el = time.time() - t0
if done:
    print("\n%d battles in %.1fs = %.2f battles/sec (%.1f/min, ~%d/day/process)" % (
        done, el, done / el, 60.0 * done / el, int(86400.0 * done / el)), flush=True)
