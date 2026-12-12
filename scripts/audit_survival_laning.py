"""Retrospective opening-ten-minutes slice of the completed same-creep survival trial."""

import argparse
import hashlib
import json
from bisect import bisect_left
from collections import Counter
from fractions import Fraction
from math import ceil, isclose
from pathlib import Path
from statistics import mean

from dota_items.data import launch_creep_survival as survival
from dota_items.storage import file_hash

RECEIPT = survival.REPO / "docs/acceptance/new-replay-calibration-stage.json"
RECEIPT_SHA = "1f4f98a7ce46671bfe9ae9b695a81f1328fcfbfdf4a616733e8f62b7dbfd08c7"
PHASES = ("before_game_start", "opening_0_to_600s", "after_600s")


def document(path, digest=None):
    raw = path.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if digest is not None and actual != digest:
        raise ValueError(f"Source checksum mismatch: {path.name}")
    return json.loads(raw), actual


def bind_clock(obs, clock, digest):
    same = ("match_id", "build", "archive_sha256")
    if (
        clock["schema"] != "survival-lane-clock/1"
        or clock["survival_sha256"] != digest
        or any(clock[k] != obs[k] for k in same)
        or clock["duration_s"] != 600
    ):
        raise ValueError("Native clock does not bind the selected survival observations")
    tick = clock["tick_interval_s"]
    if type(tick) not in (float, int) or not isclose(tick, 1 / 30, abs_tol=1e-6):
        raise ValueError("Unsupported clock tick interval")
    start = Fraction(clock["game_start_time_s"])
    interval = Fraction(tick)
    low, high = ceil(start / interval), ceil((start + 600) / interval)
    if (low, high) != (clock["start_clock_tick"], clock["end_clock_tick_exclusive"]):
        raise ValueError("Clock slice bounds differ from the registered duration")
    anchors = {s["shot_id"]: s for s in clock["shots"]}
    if (
        len(anchors) != len(clock["shots"])
        or len(anchors) != len(obs["shots"])
        or len({s["shot_id"] for s in obs["shots"]}) != len(anchors)
    ):
        raise ValueError("Clock must cover every distinct launch exactly once")
    phases = []
    for shot in obs["shots"]:
        t = shot["launch_tick"]
        anchor = anchors.get(shot["shot_id"])
        if (
            anchor is None
            or anchor["launch_tick"] != t
            or not clock["game_start_demo_tick"] <= t < clock["post_game_demo_tick"]
        ):
            raise ValueError("Clock launch identity or game interval differs")
        at = anchor["anchor_clock_tick"]
        if type(at) is not int or shot.get("anchor_clock_tick") not in (None, at):
            raise ValueError("Clock launch time differs from original endpoint")
        phases.append(PHASES[0] if at < low else PHASES[1] if at < high else PHASES[2])
    if phases.count(PHASES[1]) != clock["launches_in_window"]:
        raise ValueError("Window count differs from the native clock receipt")
    return phases


def prediction(shot, upper, model):
    hp, maximum = shot.get("anchor_hp"), shot.get("anchor_max_hp")
    if type(hp) is not int or type(maximum) is not int or not 0 < hp <= maximum:
        return None, None
    index = bisect_left(upper, hp / maximum)
    return index, model["probabilities"][index]


def rates(rows):
    """Pooled launch counts. Bounds allow every unresolved outcome to be alive or dead."""
    total = len(rows)
    labels = Counter(r["label"] for r in rows)
    missing = Counter(r["reason"] for r in rows if r["label"] == "unknown")
    dead, alive, unknown = (labels[k] for k in ("dead", "alive", "unknown"))
    if dead + alive + unknown != total:
        raise ValueError("Unrecognized survival outcome")
    known = dead + alive
    predictions = [r["p"] for r in rows if r["p"] is not None]
    scoreable = [r["p"] for r in rows if r["p"] is not None and r["label"] != "unknown"]
    return {
        "launches": total,
        "known_outcomes": known,
        "dead": dead,
        "alive": alive,
        "unknown": unknown,
        "unknown_reasons": dict(missing),
        "scored": len(scoreable),
        "death_rate_given_known": dead / known if known else None,
        "death_rate_bounds_all": [dead / total, (dead + unknown) / total] if total else None,
        "mean_predicted_all_with_hp": mean(predictions) if predictions else None,
        "mean_predicted_scored": mean(scoreable) if scoreable else None,
    }


def grouped_rates(rows, upper):
    return {
        **rates(rows),
        "hp_bins": [
            {"upper_inclusive": threshold, **rates([r for r in rows if r["hp_bin"] == i])}
            for i, threshold in enumerate(upper)
        ],
        "unavailable_hp": rates([r for r in rows if r["hp_bin"] is None]),
    }


def score(rows):
    scored = [r for r in rows if r["p"] is not None and r["label"] != "unknown"]
    if not scored:
        return None
    return {
        model: survival.scores([(r[field], int(r["label"] == "dead")) for r in scored])
        for model, field in (("hp", "p"), ("constant", "constant"))
    }


def summarize_phase(groups, upper):
    per_match = [score(g) for g in groups]
    measured = [m for m in per_match if m is not None]
    return {
        **grouped_rates([r for g in groups for r in g], upper),
        "matches": len(groups),
        "matches_with_launches": sum(bool(g) for g in groups),
        "matches_scored": len(measured),
        "match_equal": {
            model: {metric: mean(m[model][metric] for m in measured) for metric in ("brier", "ece")}
            for model in ("hp", "constant")
        }
        if measured
        else None,
    }


def audit(root, clock_dir):
    spec = survival.protocol()
    receipts = document(RECEIPT, RECEIPT_SHA)[0]["local_receipts"]
    frozen_sha = receipts[str(survival.MODEL)]
    frozen = document(root / survival.MODEL, frozen_sha)[0]
    if frozen != survival.verify_freeze(root):
        raise ValueError("Frozen source model differs")
    upper = spec["hp_bin_upper_inclusive"]
    details = {"schema": "survival-lane-slices-private/1", "splits": {}}
    aggregate = {
        "schema": "survival-lane-slices/1",
        "scope": "Retrospective, fixed cut at 600 game seconds",
        "endpoint": "same-creep death by 0.5 s after a ranged launch",
        "development_predictions": "original leave-one-match-out",
        "validation_predictions": "frozen three-match development model",
        "original_protocol_sha256": survival.PROTOCOL,
        "frozen_model_sha256": frozen_sha,
        "original_receipt_sha256": RECEIPT_SHA,
        "audit_sha256": file_hash(Path(__file__)),
        "splits": {},
    }
    for split in ("development", "validation"):
        name = f"survival-calibration/{split}.json"
        original = document(root / name, receipts[name])[0]
        raw_group = survival.read_group(
            root, spec, split, frozen_sha if split == "validation" else None
        )
        summaries = {r["match_id"]: r for r in original["matches"]}
        split_ids = spec[split + "_ids"]
        if set(summaries) != set(split_ids) or len(original["matches"]) != len(split_ids):
            raise ValueError("Original cohort differs from its registered matches")
        all_matches = []
        match_details = []
        for i, mid in enumerate(split_ids):
            original_match = summaries[mid]
            source, digest = document(
                root / "survival-15" / f"{mid}.json", original_match["observations_sha256"]
            )
            if digest != raw_group[i][0]["observations_sha256"]:
                raise ValueError("Survival input changed while computing the slice")
            clock, clock_sha = document(clock_dir / f"{mid}.json")
            if (
                clock["frozen_model_sha256"] != frozen_sha
                or clock["protocol_sha256"] != survival.PROTOCOL
                or clock["report_sha256"] != receipts[name]
                or clock["binder_sha256"]
                != file_hash(Path(__file__).with_name("bind_survival_lane_clock.py"))
            ):
                raise ValueError("Clock source or original report identity differs")
            phases = bind_clock(source, clock, digest)
            model = (
                survival.fit(raw_group[:i] + raw_group[i + 1 :], spec)
                if split == "development"
                else frozen["model"]
            )
            rows = []
            for shot, phase in zip(source["shots"], phases, strict=True):
                hp_bin, p = prediction(shot, upper, model)
                rows.append(
                    {
                        "phase": phase,
                        "hp_bin": hp_bin,
                        "p": p,
                        "label": shot["label"],
                        "reason": shot["reason"],
                        "constant": model["constant_probability"],
                    }
                )
            full = score(rows)
            if (
                len(rows) != original_match["eligible_launches"]
                or full is None
                or any(
                    not isclose(full[m][k], original_match[m][k], rel_tol=1e-12, abs_tol=1e-14)
                    for m in ("hp", "constant")
                    for k in ("brier", "ece")
                )
            ):
                raise ValueError("All-game predictions do not reproduce original match scores")
            slices = {phase: [r for r in rows if r["phase"] == phase] for phase in PHASES}
            match_details.append(
                {
                    "match_id": mid,
                    "build": source["build"],
                    "survival_sha256": digest,
                    "clock_sha256": clock_sha,
                    "slices": {
                        k: {**grouped_rates(v, upper), "scores": score(v)}
                        for k, v in slices.items()
                    },
                }
            )
            all_matches.append(slices)
        details["splits"][split] = match_details
        aggregate["splits"][split] = {
            phase: summarize_phase([m[phase] for m in all_matches], upper) for phase in PHASES
        }
    return details, aggregate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", type=Path, default=survival.REPO / "data/projectile-calibration-001"
    )
    parser.add_argument("--clock-dir", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    out = args.output or args.root / "survival-lane-audit"
    try:
        details, aggregate = audit(args.root, args.clock_dir or args.root / "survival-lane-clock")
        survival.save(out / "per-match.json", details)
        aggregate["per_match_sha256"] = file_hash(out / "per-match.json")
        survival.save(out / "aggregate.json", aggregate)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"{exc}\n")
    print(out / "aggregate.json")


if __name__ == "__main__":
    main()
