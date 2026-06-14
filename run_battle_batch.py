import argparse
import concurrent.futures
import multiprocessing
import os
import random
import time
from typing import Iterable

import constants.file_paths as files
from battle_x_as_crystal import run_battle_from_hashid
from protobuf.battle_pb2 import BattleBatch, BattleSummary
from utils.data import raw_trainer_data
from utils.files import save_battle_batch
from utils.hashids import encode_battle, prettify_hashid


def read_battle_ids(path: str) -> list[str]:
	with open(path, "r", encoding="utf-8") as f:
		return [line.strip() for line in f if line.strip() and not line.lstrip().startswith("#")]


def make_random_battle_ids(count: int, seed: str | None) -> list[str]:
	rng = random.Random(seed)
	battle_ids = []
	for _ in range(count):
		player_trainer = rng.choice(raw_trainer_data)
		enemy_trainer = rng.choice(raw_trainer_data)
		battle_id = encode_battle(
			player_trainer["class"],
			player_trainer["instance"],
			enemy_trainer["class"],
			enemy_trainer["instance"],
			rng.randint(0, 255),
		)
		battle_ids.append(prettify_hashid(battle_id))
	return battle_ids


def run_battle_worker(battle_id: str, save_movie: bool) -> tuple[str, bytes, int]:
	battle = run_battle_from_hashid(battle_id, save_movie=save_movie, verbose=False)
	return battle.seed, battle.SerializeToString(), len(battle.turns)


def parse_args() -> argparse.Namespace:
	default_workers = max(1, min(4, multiprocessing.cpu_count()))
	parser = argparse.ArgumentParser(description="Run many Crystal battles in parallel.")
	parser.add_argument("--input", help="Text file with one battle ID per line.")
	parser.add_argument("--random", type=int, default=0, help="Generate this many random battle IDs.")
	parser.add_argument("--seed", help="Seed for --random battle ID generation.")
	parser.add_argument("--workers", type=int, default=default_workers, help=f"Parallel workers. Default: {default_workers}.")
	parser.add_argument("--batch-id", default="batch", help="Name used for the output batch folder.")
	parser.add_argument("--output-dir", help="Exact folder to write the batch file into.")
	parser.add_argument("--uncompressed", action="store_true", help="Write an uncompressed protobuf batch.")
	parser.add_argument("--save-movie", action="store_true", help="Record movies. This is much slower.")
	parser.add_argument("--fail-fast", action="store_true", help="Stop after the first failed battle.")
	return parser.parse_args()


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


def load_requested_battle_ids(args: argparse.Namespace) -> list[str]:
	battle_ids = []
	if args.input:
		battle_ids.extend(read_battle_ids(args.input))
	if args.random:
		battle_ids.extend(make_random_battle_ids(args.random, args.seed))
	if not battle_ids:
		raise ValueError("Provide --input, --random, or both.")
	return battle_ids


def run_serial(battle_ids: Iterable[str], save_movie: bool, fail_fast: bool) -> tuple[list[bytes], list[tuple[str, str]]]:
	results = []
	failures = []
	for completed, battle_id in enumerate(battle_ids, start=1):
		try:
			seed, battle_bytes, turns = run_battle_worker(battle_id, save_movie)
			results.append(battle_bytes)
			print(f"[{completed}] {seed}: {turns} turns")
		except Exception as exc:
			failures.append((battle_id, repr(exc)))
			print(f"[{completed}] {battle_id}: failed: {exc}")
			if fail_fast:
				raise
	return results, failures


def run_parallel(battle_ids: list[str], workers: int, save_movie: bool, fail_fast: bool) -> tuple[list[bytes], list[tuple[str, str]]]:
	results: list[bytes | None] = [None] * len(battle_ids)
	failures = []
	with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as executor:
		futures = {
			executor.submit(run_battle_worker, battle_id, save_movie): (index, battle_id)
			for index, battle_id in enumerate(battle_ids)
		}
		for completed, future in enumerate(concurrent.futures.as_completed(futures), start=1):
			index, battle_id = futures[future]
			try:
				seed, battle_bytes, turns = future.result()
				results[index] = battle_bytes
				print(f"[{completed}/{len(battle_ids)}] {seed}: {turns} turns")
			except Exception as exc:
				failures.append((battle_id, repr(exc)))
				print(f"[{completed}/{len(battle_ids)}] {battle_id}: failed: {exc}")
				if fail_fast:
					for pending_future in futures:
						pending_future.cancel()
					raise
	return [result for result in results if result is not None], failures


def build_batch(battle_results: Iterable[bytes]) -> BattleBatch:
	batch = BattleBatch()
	for battle_bytes in battle_results:
		battle = BattleSummary()
		battle.ParseFromString(battle_bytes)
		batch.battles.append(battle)
	return batch


def main() -> None:
	args = parse_args()
	validate_environment()
	battle_ids = load_requested_battle_ids(args)
	workers = max(1, min(args.workers, len(battle_ids)))

	start = time.time()
	print(f"Running {len(battle_ids)} battles with {workers} worker(s).")
	if workers == 1:
		battle_results, failures = run_serial(battle_ids, args.save_movie, args.fail_fast)
	else:
		battle_results, failures = run_parallel(battle_ids, workers, args.save_movie, args.fail_fast)

	batch = build_batch(battle_results)
	batch_path = save_battle_batch(
		batch,
		batch_identifier=args.batch_id,
		compressed=not args.uncompressed,
		output_dir=args.output_dir,
	)

	elapsed = time.time() - start
	print(f"Saved {len(batch.battles)} battles to {batch_path}")
	if failures:
		print(f"{len(failures)} battle(s) failed.")
	print(f"Elapsed: {elapsed:.1f}s")


if __name__ == "__main__":
	main()
