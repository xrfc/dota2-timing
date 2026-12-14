"""Compare 005 damage evidence with 004 and audit the unchanged 003 high-probability group."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

from dota_items.data import carry_attribution as attribution
from dota_items.data import carry_attribution_metrics as metrics
from dota_items.data import carry_credit_gaps as credit
from dota_items.storage import digest, file_hash, read_json
from dota_items.workflow import carry_attribution as study
from dota_items.workflow import carry_calibration as old
from dota_items.workflow.carry_followup import pack
from dota_items.workflow.replay_collection import collection_lock, write_new

SCHEMA = "carry-attribution-evaluation/1"


def load_game(mid, *, root, freeze):
    lane, native = study.read_game(root, mid, freeze)
    shots = attribution.observe(lane, native, validation_protocol=study.PROTOCOL)
    rows, context = credit.prepare(lane)
    print(mid, len(rows), "rows", len(shots["shots"]), "launches", flush=True)
    return rows, context, shots, lane["identity"]["game_build"]


def _check_credit(summary, baseline):
    high = baseline["probability"]["all"]["horizons"]["lh15"]["high"]
    if (
        any(summary["all_high"][k] != high[k] for k in ("rows", "known", "positive"))
        or {k: v["rows"] for k, v in summary["by_reason"].items()} != high["unknown_reasons"]
    ):
        raise ValueError("High group does not reproduce 004")


def _export(out, split, mid, shots, rows, probabilities):
    forecast = [
        {
            **{
                k: row[k]
                for k in ("match_id", "tick", "actor_id", "target_id", "ranged", "features")
            },
            "p_lh15": prob,
        }
        for row, prob in zip(rows, probabilities, strict=True)
    ]
    return {
        "endpoints_sha256": pack(out / "endpoints" / split / f"{mid}.json.zst", shots),
        "predictions_sha256": pack(out / "predictions" / split / f"{mid}.json.zst", forecast),
    }


def evaluate(root, split, workers):
    spec = study.protocol()
    if (spec["credit"]["threshold"], spec["credit"]["nearby_ticks"]) != (
        credit.HIGH_THRESHOLD,
        credit.NEARBY_TICKS,
    ):
        raise ValueError("Diagnostic options differ from 005 registration")
    development = split == "development"
    if development:
        binding = study.binding(root)
        stamp = None
    else:
        frozen = study.load(root)
        binding = frozen["binding"]
        stamp = digest(frozen)
    receipts = study.inventory(root, split)
    ids = sorted(study.matches(split))
    base, prior = study.original()
    inputs = {}
    job = partial(load_game, root=root, freeze=stamp)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for mid, game in zip(ids, pool.map(job, ids), strict=True):
            inputs[mid] = game
    if development:
        reference = read_json(old.ROOT / "experiment/development.json")
        forecasts = credit.development_probabilities({mid: g[0] for mid, g in inputs.items()})
    out = root / "experiment"
    games = {}
    for mid, (rows, context, shots, build) in inputs.items():
        if development:
            game = reference["matches"][str(mid)]
            offset = reference["outer_fits"][str(game["fold"])]["arrival"]
            predictions = forecasts[mid]
        else:
            offset = prior["arrival"]
            predictions = credit.validation_probabilities(base["model"], rows)
        contact = metrics.score(shots, offset, game["contact"] if development else None)
        gaps = credit.summarize(rows, context, predictions)
        if development:
            _check_credit(gaps, game)
        games[str(mid)] = {
            "build": build,
            "contact": contact,
            "credit": gaps,
            **_export(out, split, mid, shots, rows, predictions),
        }
    result = metrics.aggregate(spec, split, games)
    report = {
        "schema": SCHEMA,
        "split": split,
        "binding": binding,
        "frozen_sha256": stamp,
        "receipts": receipts,
        "matches": games,
        "summary": result,
    }
    if study.inventory(root, split) != receipts or set(receipts) != set(games):
        raise ValueError("Changed or incomplete capture set")
    if development:
        print("Frozen", digest(study.save(root, report)))
    else:
        if digest(study.load(root)) != stamp:
            raise ValueError("Release changed while scoring")
        write_new(out / "validation.json", report)
    print(split, result["gate"], digest(report))


def _checked(root, split, release):
    out = root / "experiment"
    report = read_json(out / f"{split}.json")
    expected = digest(release) if split == "validation" else None
    receipts = study.inventory(root, split)
    if (
        report["schema"] != SCHEMA
        or report["binding"] != release["binding"]
        or report["split"] != split
        or report["frozen_sha256"] != expected
        or report["receipts"] != receipts
        or set(report["matches"]) != set(receipts)
    ):
        raise ValueError("Report is not bound to this cohort and release")
    for mid, game in report["matches"].items():
        for key in ("predictions", "endpoints"):
            if file_hash(out / key / split / f"{mid}.json.zst") != game[key + "_sha256"]:
                raise ValueError("Stored evidence or probabilities changed")
    result = metrics.aggregate(study.protocol(), split, report["matches"])
    if report["summary"] != result or file_hash(out / f"{split}.json") != digest(report):
        raise ValueError("Reported results differ from game-level measurements")
    return {
        "report_sha256": digest(report),
        "builds": dict(Counter(str(g["build"]) for g in report["matches"].values())),
        **result,
    }


def summary(root):
    release = study.load(root)
    report = {
        "schema": "carry-attribution-acceptance/1",
        "frozen_sha256": digest(release),
        **{k: v for k, v in release["binding"].items() if k.endswith("_sha256")},
        "bytes": read_json(root / "download-summary.json")["bytes_by_split"]["validation"],
    }
    splits = ("development", "validation")
    for split in splits:
        report[split] = _checked(root, split, release)
    report["coverage_passed"] = all(report[s]["gate"]["status"] == "passed" for s in splits)
    write_new(root / "experiment/acceptance.json", report)
    print("Coverage", report["coverage_passed"], "Aggregate", digest(report))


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
            summary(args.root)
        else:
            evaluate(
                args.root,
                "development" if args.command == "develop" else "validation",
                args.workers,
            )


if __name__ == "__main__":
    main()
