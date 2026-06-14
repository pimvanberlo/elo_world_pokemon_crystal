"""Empirical check: is a Red-vs-Blue battle fully determined by the 2 DIV bytes
(and the textbox frame), independent of which nonce produced them?

Strategy: scan nonces, compute each one's (div_bytes, textbox) WITHOUT running a
battle (pure RNG replay of set_up_battle_save's call order), then:
  Test A -- run two different nonces that share (div, textbox). If the battle
            logs are identical, nonce contributes nothing beyond (div, textbox).
  Test B -- run two nonces with the same div but a different textbox frame. Tells
            us whether textbox is part of the real search space or collapses out.
"""
import argparse
import random

from battle_x_as_crystal import run_battle_from_hashid
from utils.data import get_player_by_class_id
from utils.hashids import encode_battle

BLUE_CLASS, BLUE_INSTANCE = 64, 1
RED_CLASS, RED_INSTANCE = 63, 1


def entropy_for_nonce(player_class, player_instance, enemy_class, enemy_instance,
                      nonce, player_gender):
    """Replay the exact RNG call order from run_one_battle/set_up_battle_save."""
    hashid = encode_battle(player_class, player_instance, enemy_class, enemy_instance, nonce)
    rng = random.Random(hashid)            # run_one_battle: Random(run_identifier)
    rng.randint(0, 999999999)              # directory_nonce
    if player_gender == "ENBY":            # gender check only consumes RNG for ENBY
        rng.random()
    div = (rng.randint(0, 255), rng.randint(0, 255))   # randomize_rdiv (2 bytes)
    textbox = rng.randint(0, 8)            # wTextboxFrame
    return hashid, div, textbox


def log_signature(battle):
    """Comparable battle outcome, ignoring the seed string itself."""
    turns = []
    for t in battle.turns:
        turns.append((
            t.selected_action, t.selected_move, t.selected_pokemon, t.selected_item,
            t.player_mon.species, t.player_mon.hp, t.player_mon.max_hp, t.player_mon.party_index,
            t.enemy_mon.species, t.enemy_mon.hp, t.enemy_mon.max_hp, t.enemy_mon.party_index,
        ))
    return battle.winner, tuple(turns)


def run(hashid):
    battle = run_battle_from_hashid(hashid, save_movie=False, verbose=False)
    return log_signature(battle)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--side", choices=("player", "enemy"), default="enemy",
                        help="player=Blue is player; enemy=Red is player, Blue is enemy.")
    parser.add_argument("--scan", type=int, default=6000, help="How many nonces to scan for collisions.")
    args = parser.parse_args()

    if args.side == "player":
        pc, pi, ec, ei = BLUE_CLASS, BLUE_INSTANCE, RED_CLASS, RED_INSTANCE
    else:
        pc, pi, ec, ei = RED_CLASS, RED_INSTANCE, BLUE_CLASS, BLUE_INSTANCE

    player = get_player_by_class_id(pc, pi)
    print(f"Player trainer: {player['title']} {player['name']} gender={player['gender']}")

    by_div_textbox = {}   # (div, textbox) -> [nonce...]
    by_div = {}           # div -> {textbox: nonce}
    pair_A = None         # same div AND textbox, different nonce
    pair_B = None         # same div, different textbox

    for nonce in range(args.scan):
        hashid, div, textbox = entropy_for_nonce(pc, pi, ec, ei, nonce, player["gender"])
        key = (div, textbox)
        if pair_A is None and key in by_div_textbox:
            pair_A = (by_div_textbox[key][0], (hashid, div, textbox))
        by_div_textbox.setdefault(key, []).append((hashid, div, textbox))

        if pair_B is None and div in by_div:
            for tb, prev in by_div[div].items():
                if tb != textbox:
                    pair_B = (prev, (hashid, div, textbox))
                    break
        by_div.setdefault(div, {}).setdefault(textbox, (hashid, div, textbox))

        if pair_A and pair_B:
            break

    print("\n=== TEST A: same DIV + same textbox, different nonce ===")
    if not pair_A:
        print("No collision found; increase --scan.")
    else:
        (h1, d1, t1), (h2, d2, t2) = pair_A
        print(f"  nonce/hashid 1: {h1}  DIV={d1} textbox={t1}")
        print(f"  nonce/hashid 2: {h2}  DIV={d2} textbox={t2}")
        sig1, sig2 = run(h1), run(h2)
        same = sig1 == sig2
        print(f"  winner 1={sig1[0]} turns={len(sig1[1])} | winner 2={sig2[0]} turns={len(sig2[1])}")
        print(f"  IDENTICAL BATTLE: {same}")
        if not same:
            print("  -> Hidden entropy beyond (DIV, textbox) exists!")

    print("\n=== TEST B: same DIV, different textbox ===")
    if not pair_B:
        print("No such pair found; increase --scan.")
    else:
        (h1, d1, t1), (h2, d2, t2) = pair_B
        print(f"  hashid 1: {h1}  DIV={d1} textbox={t1}")
        print(f"  hashid 2: {h2}  DIV={d2} textbox={t2}")
        sig1, sig2 = run(h1), run(h2)
        same = sig1 == sig2
        print(f"  winner 1={sig1[0]} turns={len(sig1[1])} | winner 2={sig2[0]} turns={len(sig2[1])}")
        print(f"  TEXTBOX IRRELEVANT (identical despite diff textbox): {same}")
        if same:
            print("  -> Search space is just the 65,536 DIV values.")
        else:
            print("  -> Textbox affects the battle; space is DIV x 9.")


if __name__ == "__main__":
    main()
