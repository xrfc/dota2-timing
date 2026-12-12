"""Evaluate 006 launch clocks on unchanged 005 damage pairs and a sealed new cohort."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

from dota_items.data import carry_attribution, carry_clock
from dota_items.data import carry_clock_metrics as metrics
from dota_items.storage import digest, file_hash, read_json
from dota_items.workflow import carry_calibration as old
from dota_items.workflow import carry_clock as study
from dota_items.workflow.replay_collection import collection_lock, write_new

SCHEMA = "carry-clock-evaluation/1"


def offsets(split):
    """Allow only the exact training IDs outside each 004 fold or full 003 development."""
    development = sorted(study.matches("development"))
    if split == "development":
        source = read_json(old.ROOT / "experiment/development.json")
    else:
        _, prior = study.original()
    result = {}
    for mid in study.matches(split):
        if split == "development":
            fold = source["matches"][str(mid)]["fold"]
            if fold != development.index(mid) % 5:
                raise ValueError("Changed 004 fold")
            offset = source["outer_fits"][str(fold)]["arrival"]
            expected = [v for i, v in enumerate(development) if i % 5 != fold]
        else:
            offset = prior["arrival"]
            expected = development
        if (
            offset["schema"] != "carry-arrival-calibration/1"
            or offset["train_ids"] != expected
            or mid in expected
        ):
            raise ValueError("Invalid or non-held-out 003 offset")
        result[mid] = offset["bias_s"]
    return result


def measure(mid, *, root, stamp, biases):
    lane, native = study.read_game(root, mid, stamp)
    if stamp is None:
        observation = study.development_endpoints(mid)
    else:
        observation = carry_attribution.observe(lane, native, validation_protocol=study.PROTOCOL)
    rows = carry_clock.rows(lane, native, observation)
    return {
        "match_id": mid,
        "build": lane["identity"]["game_build"],
        "bias_s": biases[mid],
        "endpoints_sha256": digest(observation),
        "rows": rows,
    }


def _games(root, split, stamp, workers, *, verify):
    if (split == "development") != (stamp is None):
        raise ValueError("Wrong clock release for split")
    spec = study.protocol()
    if spec["log_rounding_tolerance_ticks"] != carry_clock.LOG_TOLERANCE:
        raise ValueError("Log tolerance differs from the registered clock protocol")
    biases = offsets(split)
    load = partial(measure, root=root, stamp=stamp, biases=biases)
    games = {}
    ids = sorted(biases)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for mid, record in zip(ids, pool.map(load, ids), strict=True):
            if mid != record["match_id"]:
                raise ValueError("Unexpected game in clock export")
            path = root / "experiment/rows" / split / f"{mid}.json"
            if verify:
                if file_hash(path) != digest(record):
                    raise ValueError("Clock records do not reproduce from captured evidence")
            else:
                write_new(path, record)
            result = metrics.score(record["rows"], biases[mid])
            games[str(mid)] = {
                "match_id": mid,
                "rows_sha256": digest(record),
                "build": record["build"],
                "metrics": result,
            }
            print(split, mid, result["all"]["scored"], "scored", flush=True)
    return games


def _evaluate(root, split, binding, stamp, workers, *, verify=False):
    receipts = study.inventory(root, split)
    games = _games(root, split, stamp, workers, verify=verify)
    if set(receipts) != set(games) or study.inventory(root, split) != receipts:
        raise ValueError("Incomplete or changed clock evidence")
    return {
        "schema": SCHEMA,
        "split": split,
        "binding": binding,
        "frozen_sha256": stamp,
        "receipts": receipts,
        "matches": games,
        "summary": metrics.aggregate(study.protocol(), split, games),
    }


def evaluate(root, split, workers):
    if split == "development":
        report = _evaluate(root, split, study.binding(root), None, workers)
        print("Frozen", digest(study.save(root, report)))
    elif split == "validation":
        release = study.load(root)
        report = _evaluate(root, split, release["binding"], digest(release), workers)
        if study.load(root) != release:
            raise ValueError("Clock release changed while scoring")
        write_new(root / "experiment/validation.json", report)
    else:
        raise ValueError("Unexpected evaluation split")
    print(split, report["summary"]["gates"], digest(report))


def summary(root, workers):
    """Rebuild from verified lane and native captures, including validation assignments."""
    release = study.load(root)
    result = {
        "schema": "carry-clock-acceptance/1",
        "frozen_sha256": digest(release),
        **{k: v for k, v in release["binding"].items() if k.endswith("_sha256")},
        "bytes": read_json(root / "download-summary.json")["bytes_by_split"]["validation"],
    }
    splits = ("development", "validation")
    for split in splits:
        stamp = None if split == "development" else digest(release)
        report = _evaluate(root, split, release["binding"], stamp, workers, verify=True)
        if digest(report) != file_hash(root / f"experiment/{split}.json"):
            raise ValueError("Stored clock measurements do not reproduce")
        result[split] = {
            "report_sha256": digest(report),
            "builds": dict(Counter(str(g["build"]) for g in report["matches"].values())),
            **report["summary"],
        }
    result["passed"] = {
        group: all(result[s]["gates"][group]["status"] == "passed" for s in splits)
        for group in ("all", "carry")
    }
    if release != study.load(root):
        raise ValueError("Changed release during verification")
    write_new(root / "experiment/acceptance.json", result)
    print(result["passed"], "Aggregate", digest(result))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("develop", "validate", "summary"))
    parser.add_argument("--root", type=Path, default=study.ROOT)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("Expected a positive worker count")
    with collection_lock(args.root):
        if args.command == "summary":
            summary(args.root, args.workers)
        else:
            split = "development" if args.command == "develop" else "validation"
            evaluate(args.root, split, args.workers)


if __name__ == "__main__":
    main()
