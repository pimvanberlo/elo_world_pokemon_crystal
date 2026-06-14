import argparse
import concurrent.futures
import multiprocessing
import os
from collections.abc import Iterator

import constants.file_paths as files
from battle_x_as_crystal import run_battle_from_hashid
from protobuf.battle_pb2 import BattleSummary
from utils.data import get_player_by_class_id
from utils.hashids import encode_battle, prettify_hashid


BLUE_CLASS = 64
BLUE_INSTANCE = 1
RED_CLASS = 63
RED_INSTANCE = 1


def validate_environment() -> None:
	required_files = [
		files.BGB_PATH,
		files.ROM_IMAGE,
		files.MEMORY_MAP,
		files.BASE_SAVE,
		files.BASE_AI_SAVE,
		files.BASE_SWITCH_SAVE,
		files.AI_DEMO,
	]
	missing_files = [path for path in required_files if not os.path.exists(path)]
	if missing_files:
		missing = "\n".join(f"  - {path}" for path in missing_files)
		raise FileNotFoundError(f"Missing required battle runtime files:\n{missing}")


def blue_won(battle: BattleSummary) -> bool:
	if battle.player.trainer_class == BLUE_CLASS and battle.player.instance == BLUE_INSTANCE:
		return battle.winner == BattleSummary.Winner.PLAYER
	if battle.enemy.trainer_class == BLUE_CLASS and battle.enemy.instance == BLUE_INSTANCE:
		return battle.winner == BattleSummary.Winner.ENEMY
	return False


def make_battle_id(blue_side: str, nonce: int) -> str:
	if blue_side == "player":
		return prettify_hashid(encode_battle(BLUE_CLASS, BLUE_INSTANCE, RED_CLASS, RED_INSTANCE, nonce))
	if blue_side == "enemy":
		return prettify_hashid(encode_battle(RED_CLASS, RED_INSTANCE, BLUE_CLASS, BLUE_INSTANCE, nonce))
	raise ValueError(f"Unknown blue side: {blue_side}")


def candidate_battle_ids(side: str, start_nonce: int, count: int | None) -> Iterator[tuple[str, str, int]]:
	nonce = start_nonce
	checked = 0
	while count is None or checked < count:
		if side in ("player", "both"):
			yield "player", make_battle_id("player", nonce), nonce
			checked += 1
			if count is not None and checked >= count:
				break
		if side in ("enemy", "both"):
			yield "enemy", make_battle_id("enemy", nonce), nonce
			checked += 1
		nonce += 1


def run_candidate(candidate: tuple[str, str, int]) -> tuple[str, str, int, bool, int, str]:
	side, battle_id, nonce = candidate
	battle = run_battle_from_hashid(battle_id, save_movie=False, verbose=False)
	winner = "Blue" if blue_won(battle) else "Red"
	return side, battle.seed, nonce, blue_won(battle), len(battle.turns), winner


def parse_args() -> argparse.Namespace:
	default_workers = max(1, min(6, multiprocessing.cpu_count()))
	parser = argparse.ArgumentParser(description="Find a Red vs Blue battle seed where Blue wins.")
	parser.add_argument("--blue-side", choices=("both", "player", "enemy"), default="both")
	parser.add_argument("--start-nonce", type=int, default=0)
	parser.add_argument("--count", type=int, help="Maximum candidates to try. Omit to search until found.")
	parser.add_argument("--workers", type=int, default=default_workers, help=f"Parallel workers. Default: {default_workers}.")
	parser.add_argument("--progress-every", type=int, default=25)
	return parser.parse_args()


def main() -> None:
	args = parse_args()
	validate_environment()

	red = get_player_by_class_id(RED_CLASS, RED_INSTANCE)
	blue = get_player_by_class_id(BLUE_CLASS, BLUE_INSTANCE)
	print(f"Searching for {blue['title']} {blue['name']} #{blue['rematch']} over {red['title']} {red['name']} #{red['rematch']}.")

	candidates = candidate_battle_ids(args.blue_side, args.start_nonce, args.count)
	workers = max(1, args.workers)
	submit_window = workers * 2
	checked = 0

	with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as executor:
		pending: dict[concurrent.futures.Future, tuple[str, str, int]] = {}

		def submit_more() -> None:
			while len(pending) < submit_window:
				try:
					candidate = next(candidates)
				except StopIteration:
					return
				pending[executor.submit(run_candidate, candidate)] = candidate

		submit_more()
		while pending:
			done, _ = concurrent.futures.wait(pending, return_when=concurrent.futures.FIRST_COMPLETED)
			for future in done:
				candidate = pending.pop(future)
				checked += 1
				try:
					side, battle_seed, nonce, found, turns, winner = future.result()
				except Exception as exc:
					print(f"{candidate[1]} failed: {exc}")
					continue

				if found:
					for pending_future in pending:
						pending_future.cancel()
					print(f"Found Blue win after {checked} completed candidate(s).")
					print(f"Seed: {prettify_hashid(battle_seed)}")
					print(f"Blue side: {side}")
					print(f"Nonce: {nonce}")
					print(f"Turns: {turns}")
					return

				if args.progress_every and checked % args.progress_every == 0:
					print(f"Checked {checked}; latest {battle_seed}: {winner} won in {turns} turns.")
			submit_more()

	print(f"No Blue win found after {checked} completed candidate(s).")


if __name__ == "__main__":
	main()
