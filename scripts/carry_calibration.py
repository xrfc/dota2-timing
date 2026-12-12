"""Cross-fit the 004 logit mapping, evaluate sealed matches and reproduce an aggregate report."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

from dota_items.data import carry_calibration as experiment
from dota_items.data import carry_calibrator as model
from dota_items.data import carry_contact as contact
from dota_items.data import carry_reliability as reliability
from dota_items.storage import digest, file_hash, read_json
from dota_items.workflow import carry_calibration as study
from dota_items.workflow import carry_followup as prior
from dota_items.workflow.replay_collection import collection_lock, write_new


def load_game(mid, *, root, freeze):
    lane, native = study.read_game(root, mid, freeze)
    rows = experiment.samples(lane)
    events = contact.observe(lane, native, validation_protocol=study.PROTOCOL)
    print(mid, len(rows), "candidate rows", len(events["shots"]), "launches", flush=True)
    return (
        rows,
        events,
        {
            "build": lane["identity"]["game_build"],
            "distinct_targets": len({r["target_id"] for r in rows}),
            "rows": len(rows),
            "native_events": len(native["events"]),
            "untimed_events": sum(e.get("raw") is None for e in native["events"]),
        },
    )


def validate(root, games, launches, base, flight, frozen):
    scores = {}
    for mid, rows in games.items():
        before, after = experiment.predict(base, frozen["calibrator"], rows)
        result, scored = experiment.score(rows, before, launches[mid], frozen["calibrator"], flight)
        if after != scored:
            raise ValueError("Deployment and scoring predictions differ")
        # Never export future credit, native damage or selected shot endpoints to inference.
        decisions = [
            {
                **{
                    k: row[k]
                    for k in ("match_id", "tick", "actor_id", "target_id", "ranged", "features")
                },
                "before": p,
                "after": q,
            }
            for row, p, q in zip(rows, before, after, strict=True)
        ]
        directory = root / "experiment"
        result["predictions_sha256"] = prior.pack(
            directory / "predictions" / f"{mid}.json.zst",
            {"frozen_sha256": digest(frozen), "decisions": decisions},
        )
        result["endpoints_sha256"] = prior.pack(
            directory / "endpoints" / f"{mid}.json.zst",
            launches[mid],
        )
        scores[str(mid)] = result
    return scores


def run(root, split, workers):
    spec = study.protocol()
    if (
        any(v != spec["calibrator"][k] for k, v in model.SETTINGS.items())
        or spec["high_probability_claim"]["threshold"] != reliability.HIGH_THRESHOLD
    ):
        raise ValueError("Model or evaluation differs from registration")
    frozen = study.load(root) if split == "validation" else None
    stamp = digest(frozen) if frozen else None
    binding = study.binding(root)
    base, follow = study.original()
    ids = study.matches(split)
    if not ids:
        raise ValueError("No independent validation data")
    hashes = study.inventory(root, split)
    games, launches, info = {}, {}, {}
    job = partial(load_game, root=root, freeze=stamp)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for mid, result in zip(ids, pool.map(job, ids), strict=True):
            games[mid], launches[mid], info[str(mid)] = result

    output = root / "experiment"
    if frozen is None:
        reference = read_json(prior.ROOT / "experiment/development.json")["matches"]
        scores, folds, fitted = experiment.develop(games, launches, reference, follow["arrival"])
    else:
        scores = validate(root, games, launches, base["model"], follow["arrival"], frozen)
        folds = None
    report = {
        "schema": "carry-calibration-evaluation/1",
        "split": split,
        "frozen_sha256": stamp,
        "binding": binding,
        "receipts": hashes,
        "diagnostics": info,
        "matches": scores,
        "outer_fits": folds,
        **experiment.aggregate(spec, split, scores),
    }
    if hashes != study.inventory(root, split) or binding != study.binding(root):
        raise ValueError("Changed implementation, cohort or evidence during evaluation")
    if frozen is None:
        print("Frozen", digest(study.save(root, report, fitted)))
    else:
        if stamp != digest(study.load(root)):
            raise ValueError("Frozen model changed while scoring")
        write_new(output / "validation.json", report)
    print(report["gates"], file_hash(output / f"{split}.json"))


def aggregate(root):
    frozen = study.load(root)
    out = root / "experiment"
    summary = {
        "schema": "carry-calibration-acceptance/1",
        "plan_sha256": study.PLAN,
        "protocol_sha256": study.PROTOCOL,
        "code_sha256": study.version(),
        "frozen_sha256": digest(frozen),
        "capabilities_sha256": study.CAPABILITIES,
        "capabilities": read_json(root / "protobuf-capabilities.json")["summary"],
        "contact_sha256": study.source_version(),
        "model_sha256": frozen["calibrator"]["model_sha256"],
        "calibration_parameters": {
            h: {k: v for k, v in params.items() if k != "by_match"}
            for h, params in frozen["calibrator"]["horizons"].items()
        },
        "bytes": read_json(root / "download-summary.json")["bytes_by_split"]["validation"],
    }
    for split in ("development", "validation"):
        path = out / f"{split}.json"
        report = read_json(path)
        stamp = digest(frozen) if split == "validation" else None
        if (
            report["split"] != split
            or report["frozen_sha256"] != stamp
            or report["receipts"] != study.inventory(root, split)
            or set(report["matches"]) != set(report["receipts"])
            or set(report["diagnostics"]) != set(report["matches"])
            or report["binding"] != frozen["binding"]
        ):
            raise ValueError("Report does not cover this study")
        if stamp:
            for mid, record in report["matches"].items():
                for folder in ("predictions", "endpoints"):
                    if file_hash(out / folder / f"{mid}.json.zst") != record[folder + "_sha256"]:
                        raise ValueError("Stored forecasts or proxy evidence changed")
        metrics = experiment.aggregate(study.protocol(), split, report["matches"])
        if any(report[key] != value for key, value in metrics.items()):
            raise ValueError("Reported aggregates disagree with per-game scores")
        diagnostics = report["diagnostics"].values()
        summary[split] = {
            "report_sha256": file_hash(path),
            "matches": len(diagnostics),
            "builds": dict(Counter(str(d["build"]) for d in diagnostics)),
            **{
                k: sum(d[k] for d in diagnostics)
                for k in ("rows", "distinct_targets", "native_events", "untimed_events")
            },
            **metrics,
        }
    write_new(out / "acceptance.json", summary)
    print("Aggregate", file_hash(out / "acceptance.json"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("develop", "validate", "summary"))
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--root", type=Path, default=study.ROOT)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("Expected a positive worker count")
    with collection_lock(args.root):
        if args.command == "summary":
            aggregate(args.root)
        else:
            run(
                args.root,
                "development" if args.command == "develop" else "validation",
                args.workers,
            )


if __name__ == "__main__":
    main()
