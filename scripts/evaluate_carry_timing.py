"""Audit lane evidence, fit registered versions, or evaluate frozen predictions."""

import argparse
import json
from collections import Counter
from pathlib import Path

from dota_items.data import carry_timing_models as models
from dota_items.data.carry_timing import samples
from dota_items.storage import digest, file_hash
from dota_items.workflow import carry_cohort as cohort
from dota_items.workflow.replay_collection import write_new


def diagnostics(evidence, rows, reasons):
    start, interval = evidence["start_s"], evidence["interval_s"]
    deaths = [
        d for d in evidence["credit"]["deaths"] if 0 <= d["death_raw_tick"] * interval - start < 600
    ]
    credits = Counter(
        (d["kind"] or d["credit_type"]) if d["status"] == "confirmed" else d["status"]
        for d in deaths
    )
    role_frames = Counter()
    for frame in evidence["heroes"]:
        if 0 <= frame["raw"] * interval - start < 600:
            role_frames["team_snapshots"] += 2
            role_frames["resolved"] += sum(h["carry"] is True for h in frame["heroes"])
    feasible = [row for row in rows if "command_from_s" in row["window"]]
    return {
        "build": evidence["identity"]["game_build"],
        "deaths": len(deaths),
        "credits": dict(credits),
        "credit_reasons": dict(Counter(d["reason"] for d in deaths)),
        "role_frames": dict(role_frames),
        "rows": len(rows),
        "distinct_targets": len({r["target_id"] for r in rows}),
        "decision_windows": len(feasible),
        "window_lh30": dict(
            Counter(
                "unknown"
                if r["labels"]["lh30"] is None
                else "own"
                if r["labels"]["lh30"]
                else "other_or_alive"
                for r in feasible
            )
        ),
        "features_available": {
            k: sum(row["features"][k] is not None for row in rows) for k in models.FEATURES
        },
        "label_reasons": reasons,
    }


def load_game(root, split, mid, expected, freeze):
    import zstandard

    _, receipt = cohort.sources(split, mid, root)
    path = cohort.evidence_path(root, split, mid)
    if file_hash(path) != expected:
        raise ValueError("Capture changed during evaluation")
    data = json.loads(zstandard.ZstdDecompressor().decompress(path.read_bytes()))
    required = {
        "match_id": mid,
        "split": split,
        "capture_version": cohort.capture_version(),
        "archive_sha256": receipt["sha256"],
        "protocol_sha256": cohort.PROTOCOL,
        "frozen_model_sha256": freeze,
    }
    if (
        data["schema"] != "carry-lane-evidence/1"
        or data["binding"] != required
        or data["identity"]["match_id"] != mid
    ):
        raise ValueError("Evidence belongs to another capture, cohort or frozen model")
    rows, reasons = samples(data)
    return rows, diagnostics(data, rows, reasons)


def export_predictions(root, mid, frozen, rows):
    """Keep decisions and probabilities separate from the future credit evidence."""
    import zstandard

    decisions = [{k: v for k, v in row.items() if k != "labels"} for row in rows]
    predictions = models.predict(frozen, decisions)
    for decision, values in zip(decisions, predictions, strict=True):
        decision["predictions"] = values
    content = {"frozen_sha256": frozen["model_sha256"], "decisions": decisions}
    raw = json.dumps(content, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    path = root / "experiment/predictions" / f"{mid}.json.zst"
    write_new(path, zstandard.ZstdCompressor().compress(raw), raw=True)
    return file_hash(path)


def run(root, split):
    spec = cohort.protocol()
    if {k.lower(): tuple(v) for k, v in spec["versions_added"].items()} != models.FEATURE_GROUPS:
        raise ValueError("Feature order differs from the preregistration")
    frozen = cohort.frozen_model(root)["model"] if split == "validation" else None
    freeze = None if frozen is None else frozen["model_sha256"]
    hashes = cohort.evidence_hashes(root, split)
    version = cohort.model_version()
    checks, games = {}, {}
    for mid in cohort.matches(split):
        rows, stats = load_game(root, split, mid, hashes[str(mid)], freeze)
        if frozen is not None:
            stats["predictions_sha256"] = export_predictions(root, mid, frozen, rows)
        checks[str(mid)] = stats
        if split != "engineering":
            games[mid] = rows
        print(mid, stats["build"], stats["rows"], "candidate rows", flush=True)
    if split == "development":
        report, fitted = models.develop(games)
    elif split == "validation":
        report = models.validate(frozen, games)
    else:
        report = {"split": split}
    if games:
        report["comparisons"] = models.compare(report, spec["engineering_gate"])
    if version != cohort.model_version() or hashes != cohort.evidence_hashes(root, split):
        raise ValueError("Evidence or model implementation drifted during evaluation")
    binding = {
        "protocol_sha256": cohort.PROTOCOL,
        "plan_sha256": cohort.PLAN,
        "model_version": version,
        "capture_version": cohort.capture_version(),
    }
    report.update(**binding, diagnostics=checks, evidence=hashes)
    out = root / "experiment"
    path = out / f"{split}.json"
    write_new(path, report)
    if split == "development":
        bound = {
            **binding,
            "model": fitted,
            "development_evidence": hashes,
            "report_sha256": file_hash(path),
        }
        write_new(out / "frozen.json", bound)
        write_new(out / "freeze-receipt.json", {"sha256": digest(bound)})
        cohort.frozen_model(root)
        print("Frozen", fitted["model_sha256"])
    print(path, file_hash(path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("engineering", "development", "validation"))
    parser.add_argument("--root", type=Path, default=cohort.ROOT)
    args = parser.parse_args()
    run(args.root, args.split)


if __name__ == "__main__":
    main()
