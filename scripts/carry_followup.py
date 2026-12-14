"""Freeze carry follow-up estimators, collect unseen evidence, and score without refitting."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

from dota_items.data import carry_arrival, carry_comparison, carry_hp_change
from dota_items.data.carry_timing import samples
from dota_items.sources.carry_lane import capture
from dota_items.storage import digest, file_hash, read_json
from dota_items.workflow import carry_cohort as base
from dota_items.workflow import carry_followup as study
from dota_items.workflow.replay_collection import collection_lock, write_new


def extract(mid, *, root, freeze):
    demo, path, required = study.archive(root, mid, freeze)
    path.parent.mkdir(exist_ok=True, parents=True)
    receipt = path.with_suffix(".sha256.json")
    if path.exists():
        sha = read_json(receipt)["sha256"] if receipt.exists() else file_hash(path)
        study.read_capture(path, sha, required)
    else:
        evidence = capture(demo, mid, path.parent)
        if required["capture_version"] != base.capture_version() or (
            file_hash(demo) != required["archive_sha256"]
        ):
            raise ValueError("Capture implementation or archive changed")
        evidence["binding"] = required
        sha = study.pack(path, evidence)
    write_new(receipt, {"sha256": sha, "binding": required})
    print(mid, "verified", sha, flush=True)
    return sha


def collect(root, workers):
    before = digest(study.load(root))
    ids = study.matches("validation")
    with ProcessPoolExecutor(max_workers=workers) as pool:
        hashes = pool.map(partial(extract, root=root, freeze=before), ids)
        entries = dict(zip(map(str, ids), hashes, strict=True))
    if before != digest(study.load(root)):
        raise ValueError("Frozen model changed during capture")
    write_new(root / "evidence/index.json", {"frozen_sha256": before, "evidence": entries})


def load_game(mid, *, root, freeze, hashes):
    _, path, required = study.archive(root, mid, freeze)
    evidence = study.read_capture(path, hashes[str(mid)], required)
    shots = carry_arrival.observe(evidence)
    rows, reasons = samples(evidence)
    details = {
        "build": evidence["identity"]["game_build"],
        "distinct_targets": len({r["target_id"] for r in rows}),
        "rows": len(rows),
        "arrival_interval_ticks": dict(
            Counter(
                str(round((r["observed_s"] - r["lower_s"]) * 30))
                for r in shots["shots"]
                if r["status"] == "paired"
            )
        ),
        "excluded_launches": shots["excluded"],
        "label_reasons": reasons,
    }
    print(mid, details["build"], len(rows), "candidates", flush=True)
    return rows, shots, details


def inventory(root, freeze, binding):
    if freeze is None:
        return binding["development_evidence"]
    index = read_json(root / "evidence/index.json")
    if index["frozen_sha256"] != freeze or set(index["evidence"]) != {
        str(mid) for mid in binding["validation_ids"]
    }:
        raise ValueError("Incomplete validation capture or changed freeze")
    for mid, sha in index["evidence"].items():
        path = root / "evidence" / f"{mid}.json.zst"
        receipt = read_json(path.with_suffix(".sha256.json"))
        if (
            file_hash(path) != sha
            or receipt["sha256"] != sha
            or receipt["binding"]["frozen_model_sha256"] != freeze
        ):
            raise ValueError("Changed verification receipt or validation capture")
    return index["evidence"]


def evaluate(root, workers, split):
    spec = study.protocol()
    if spec["hp_change"]["tree"] != carry_hp_change.SETTINGS:
        raise ValueError("Unexpected HP tree specification")
    frozen = study.load(root) if split == "validation" else None
    freeze = digest(frozen) if frozen else None
    binding = study.binding()
    original = study.baseline()["model"]
    hashes = inventory(root, freeze, binding)
    ids = study.matches(split)
    job = partial(load_game, root=root, freeze=freeze, hashes=hashes)
    games, launches, diagnostics = {}, {}, {}
    out = root / "experiment"
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for mid, result in zip(ids, pool.map(job, ids), strict=True):
            games[mid], launches[mid], diagnostics[str(mid)] = result
    if frozen is None:
        reference = read_json(base.ROOT / "experiment/development.json")
        scores, parameters = carry_comparison.develop(games, launches, original, reference)
    else:
        scores = {}
        for mid in ids:
            result, decisions = carry_comparison.score(games[mid], launches[mid], original, frozen)
            result["predictions_sha256"] = study.pack(
                out / "predictions" / f"{mid}.json.zst",
                {"frozen_sha256": freeze, "decisions": decisions},
            )
            scores[str(mid)] = result
    report = {
        "schema": "carry-followup-evaluation/1",
        "split": split,
        "binding": binding,
        "evidence": hashes,
        "frozen_sha256": freeze,
        "diagnostics": diagnostics,
        "matches": scores,
        **carry_comparison.aggregate(spec, split, scores),
    }
    if binding != study.binding() or hashes != inventory(root, freeze, binding):
        raise ValueError("Code or inputs changed during scoring")
    if frozen is None:
        print("Frozen", digest(study.save(root, report, parameters)))
    else:
        if freeze != digest(study.load(root)):
            raise ValueError("Model changed during scoring")
        write_new(out / "validation.json", report)
    print(report["gates"], file_hash(out / f"{split}.json"))


def public_report(root):
    """Publish aggregate counts, scores and digests only, keeping per-match reports local."""
    frozen = study.load(root)
    result = {
        "schema": "carry-followup-acceptance/1",
        "protocol_sha256": study.PROTOCOL,
        "plan_sha256": study.PLAN,
        "frozen_sha256": digest(frozen),
        "base_frozen_sha256": frozen["binding"]["base_frozen_sha256"],
        "model_version": study.version(),
        "capture_version": base.capture_version(),
        "arrival_bias_s": frozen["arrival"]["bias_s"],
        "download_bytes": read_json(root / "download-summary.json")["bytes_by_split"]["validation"],
    }
    for split in ("development", "validation"):
        path = root / "experiment" / f"{split}.json"
        report = read_json(path)
        freeze = digest(frozen) if split == "validation" else None
        if (
            report["split"] != split
            or report["binding"] != frozen["binding"]
            or report["frozen_sha256"] != freeze
            or report["evidence"] != inventory(root, freeze, frozen["binding"])
            or set(report["matches"]) != set(report["evidence"])
        ):
            raise ValueError("Wrong experiment report")
        if freeze:
            for mid, match in report["matches"].items():
                pred = root / "experiment/predictions" / f"{mid}.json.zst"
                if file_hash(pred) != match["predictions_sha256"]:
                    raise ValueError("Validation predictions changed")
        metrics = carry_comparison.aggregate(study.protocol(), split, report["matches"])
        if any(report[k] != v for k, v in metrics.items()):
            raise ValueError("Report does not match recomputed aggregates")
        details = report["diagnostics"].values()
        result[split] = {
            "report_sha256": file_hash(path),
            "matches": len(details),
            "builds": dict(Counter(str(d["build"]) for d in details)),
            "targets": sum(d["distinct_targets"] for d in details),
            "arrival_interval_ticks": dict(
                sum((Counter(d["arrival_interval_ticks"]) for d in details), Counter())
            ),
            "label_reasons": {
                k: dict(sum((Counter(d["label_reasons"][k]) for d in details), Counter()))
                for k in ("hp", "lh9", "lh15", "lh30")
                if all(k in d["label_reasons"] for d in details)
            },
            **metrics,
        }
    write_new(root / "experiment/acceptance.json", result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("develop", "capture", "validate", "summary"))
    parser.add_argument("--root", type=Path, default=study.ROOT)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("Expected a positive worker count")
    with collection_lock(args.root):
        if args.stage == "capture":
            collect(args.root, args.workers)
        elif args.stage == "summary":
            public_report(args.root)
        else:
            split = "development" if args.stage == "develop" else "validation"
            evaluate(args.root, args.workers, split)


if __name__ == "__main__":
    main()
