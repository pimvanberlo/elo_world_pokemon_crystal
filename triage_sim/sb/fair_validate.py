"""Equivalence check: fair_hunt's lazy loop must agree with the canonical
bx.run_battle_from_hashid battle (same backend) on every played-out nonce."""
import sys, os
sys.path.insert(0, os.getcwd()); sys.path.insert(0, "triage_sim/sb")
import importlib
sys.argv = ["x", "0", "0", "redp"]
import fair_hunt as fh
import battle_x_as_crystal as bx
from utils.hashids import encode_battle
from protobuf.battle_pb2 import BattleSummary
from steered_search import Env, use_backend, SB_CALL

env = Env(os.path.abspath("scratch/fair_validate"))
from utils.data import get_player_by_class_id
env.red = get_player_by_class_id(63, 1); env.blue = get_player_by_class_id(64, 1)
info = fh.get_trainer_info(env)
ok = bad = 0
for nonce in range(12):
    r = fh.run_nonce(env, info, nonce)
    hashid = encode_battle(63, 1, 64, 1, nonce)
    log = bx.run_battle_from_hashid(hashid, save_movie=False, verbose=False)
    canon_blue = (log.winner == BattleSummary.Winner.ENEMY)
    consistent = (r == "WIN" and canon_blue) or (r == "LOSS" and not canon_blue) or \
                 (r == "DEAD" and not canon_blue)
    print("nonce %-3d fast=%-5s canonical_blue_won=%s turns=%-3d %s" %
          (nonce, r, canon_blue, len(log.turns), "OK" if consistent else "<<< MISMATCH"), flush=True)
    ok += consistent; bad += (not consistent)
print("consistent: %d/%d" % (ok, ok + bad), flush=True)
