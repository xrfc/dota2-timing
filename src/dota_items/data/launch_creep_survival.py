"""Registered match-grouped calibration of same-creep death by a 0.5 s horizon."""

import hashlib
import json
import os
import tempfile
from bisect import bisect_left
from collections import Counter
from pathlib import Path
from statistics import mean

from dota_items.storage import file_hash

REPO = Path(__file__).resolve().parents[3]
SPEC = REPO / "configs/replay/launch-creep-survival-v1.json"
PROTOCOL = "e9dc251a2f989d098eddaa901c814e733c0b0fb6a26b1b15202917fb39970644"
PLAN = "1b5927866e86a9fef8d56374377c18ab7d15acf04c6e86ea96b5d787c346ca81"
EXTRACTOR = REPO / "src/dota_items/sources/creep_survival.py"
SCHEMA = "lane-creep-survival-at-reception-plus-15-ticks/1"
ANCHORS = REPO / "configs/replay/creep-survival-development-anchors.json"
ANCHORS_SHA = "f584779bc464ce76466fef11447c0b6bbf0233bc9adc7005711c625edf93aee3"
MODEL = Path("survival-calibration/frozen-model.json")


def protocol():
    raw = SPEC.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PROTOCOL:
        raise ValueError("Survival protocol differs from the registered SHA")
    return json.loads(raw)


def summarize(rows, spec):
    counts, reasons, usable, ids = Counter(), Counter(), [], set()
    for row in rows:
        sid, label = row["shot_id"], row["label"]
        if (
            type(sid) is not int
            or sid < 0
            or sid in ids
            or label not in ("alive", "dead", "unknown")
        ):
            raise ValueError("Invalid, duplicated launch or unregistered survival label")
        ids.add(sid)
        counts[label] += 1
        if label == "unknown":
            reasons[row["reason"]] += 1
            continue
        if (
            row["anchor_life_state"] != 0
            or type(row["anchor_hp"]) is not int
            or row["anchor_hp"] <= 0
        ):
            raise ValueError("Expected a living target at launch")
        dt = row["evidence_clock_tick"] - row["anchor_clock_tick"]
        hp, life = row["evidence_hp"], row["evidence_life_state"]
        if label == "dead":
            ok = 0 < dt <= 15 and life in (1, 2) and hp <= 0 and row["reason"] == "confirmed_death"
        else:
            ok = (
                15 <= dt <= 16
                and life == 0
                and hp > 0
                and row["reason"] == "alive_at_or_just_after_horizon"
            )
        ok = (
            ok
            and 0 <= row["evidence_clock_tick"] - row["previous_clock_tick"] <= 2
            and 0 <= row["evidence_tick"] - row["previous_packet_tick"] <= 2
            and row["anchor_clock_tick"]
            <= row["previous_clock_tick"]
            < row["anchor_clock_tick"] + 15
            and row["launch_tick"] <= row["previous_packet_tick"] <= row["evidence_tick"]
            and row["previous_hp"] > 0
            and row["previous_life_state"] == 0
        )
        if not ok:
            raise ValueError("Survival label lacks appropriate same-target clock/life evidence")
        maximum = row.get("anchor_max_hp")
        if type(maximum) is not int or maximum < row["anchor_hp"]:
            reasons["invalid_or_missing_launch_hp_fraction"] += 1
            continue
        hp_bin = bisect_left(spec["hp_bin_upper_inclusive"], row["anchor_hp"] / maximum)
        usable.append((hp_bin, int(label == "dead")))
    n = len(usable)
    pos = sum(y for _, y in usable)
    fraction = n / len(rows) if rows else 0
    return {
        "eligible_launches": len(rows),
        "usable": n,
        "usable_fraction": fraction,
        "labels": dict(counts),
        "unknown_labels": counts["unknown"],
        "excluded_reasons": dict(reasons),
        "positive": pos,
        "negative": n - pos,
        "supported": (
            n >= spec["min_usable_per_match"]
            and fraction >= spec["min_usable_fraction_per_match"]
            and pos >= spec["min_positive_per_match"]
            and n - pos >= spec["min_negative_per_match"]
        ),
    }, usable


def fit(matches, spec):
    bins = [[0, 0] for _ in spec["hp_bin_upper_inclusive"]]
    for _, samples in matches:
        for group, label in samples:
            bins[group][0] += label
            bins[group][1] += 1
    pos = sum(p for p, n in bins)
    total = sum(n for p, n in bins)
    return {
        "positive_and_total_by_bin": bins,
        "probabilities": [(p + 1) / (n + 2) for p, n in bins],
        "constant_probability": (pos + 1) / (total + 2),
    }


def scores(pairs):
    groups = [[0, 0.0] for _ in range(5)]
    for p, y in pairs:
        cell = groups[min(4, int(p * 5))]
        cell[0] += 1
        cell[1] += p - y
    return {
        "brier": mean((p - y) ** 2 for p, y in pairs),
        "ece": sum(abs(residual) for _, residual in groups) / len(pairs),
    }


def evaluate(matches, spec, frozen=None):
    supported = bool(matches) and all(s["supported"] for s, _ in matches)
    rows = []
    for i, (summary, samples) in enumerate(matches):
        row = dict(summary)
        if supported:
            model = frozen if frozen is not None else fit(matches[:i] + matches[i + 1 :], spec)
            row["hp"] = scores([(model["probabilities"][g], y) for g, y in samples])
            row["constant"] = scores([(model["constant_probability"], y) for g, y in samples])
        rows.append(row)

    def macro(group):
        return {
            m: {k: mean(r[m][k] for r in group) for k in ("brier", "ece")}
            for m in ("hp", "constant")
        }

    measured = [r for r in rows if "hp" in r]
    averages = macro(measured) if measured else None
    wins = sum(r["hp"]["brier"] < r["constant"]["brier"] for r in measured)
    signal = (
        bool(averages)
        and len(measured) == len(rows)
        and averages["constant"]["brier"] - averages["hp"]["brier"]
        >= spec["min_macro_brier_gain_absolute"]
        and averages["hp"]["ece"] - averages["constant"]["ece"]
        <= spec["max_macro_calibration_error_increase"]
        and wins / len(rows) >= spec["min_fraction_of_matches_brier_strictly_better"]
    )
    return {
        "matches": rows,
        "macro_over_measurable_matches": averages,
        "by_build": {
            b: macro([r for r in measured if r["build"] == b])
            for b in sorted({r["build"] for r in measured})
        },
        "totals": {
            k: sum(r[k] for r in rows)
            for k in ("eligible_launches", "usable", "unknown_labels", "positive", "negative")
        },
        "brier_wins": wins if supported else None,
        "all_support_pass": supported,
        "performance_pass": signal if supported else None,
        "passed": supported and signal,
    }


def producer_digest(data):
    engine = dict(data["producer"])
    parser = dict(engine["parser"])
    for key in ("compat_path", "module_path", "parser_path"):
        parser.pop(key, None)
    if (
        not parser.get("manifest_sha256")
        or not engine.get("dependencies")
        or not engine.get("python")
        or not engine.get("sources_sha256")
    ):
        raise ValueError("Survival observations lack parser provenance")
    engine["parser"] = parser
    return hashlib.sha256(
        json.dumps(engine, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def read_group(root, spec, split, freeze_hash=None):
    if file_hash(root / "plan.json") != PLAN:
        raise ValueError("Original source plan mismatch")
    matches = []
    extractor = file_hash(EXTRACTOR)
    for mid in spec[split + "_ids"]:
        path = root / "survival-15" / f"{mid}.json"
        raw = path.read_bytes()
        data = json.loads(raw)
        if (
            data.get("schema") != SCHEMA
            or data["match_id"] != mid
            or data["build"] <= 0
            or data["horizon_game_seconds"] != 0.5
            or data["plan_sha256"] != PLAN
            or data["extractor_sha256"] != extractor
            or data["archive_sha256"] != file_hash(root / "demos" / f"{mid}.dem.bz2")
        ):
            raise ValueError(f"Survival observation identity mismatch for {mid}")
        if split == "validation" and (
            not freeze_hash or data.get("frozen_model_sha256") != freeze_hash
        ):
            raise ValueError("Validation labels must bind the frozen development model")
        summary, samples = summarize(data["shots"], spec)
        if Counter(r["label"] for r in data["shots"]) != Counter(data["labels"]):
            raise ValueError("Label counts differ from extraction receipt")
        if split == "development":
            raw_registry = ANCHORS.read_bytes()
            if hashlib.sha256(raw_registry).hexdigest() != ANCHORS_SHA:
                raise ValueError("Development launch inventory registration changed")
            registry = json.loads(raw_registry)
            source = registry["matches"][str(mid)]
            keys = [[r[k] for k in registry["fields"]] for r in data["shots"]]
            digest = hashlib.sha256(json.dumps(keys, separators=(",", ":")).encode()).hexdigest()
            if (
                data["observations_sha256"] != source["original_observations_sha256"]
                or data["archive_sha256"] != source["archive_sha256"]
                or len(keys) != source["launches"]
                or digest != source["anchor_inventory_sha256"]
            ):
                raise ValueError("Survival observations differ from original launch inventory")
        summary.update(
            producer_sha256=producer_digest(data),
            match_id=mid,
            build=data["build"],
            archive_sha256=data["archive_sha256"],
            observations_sha256=hashlib.sha256(raw).hexdigest(),
        )
        matches.append((summary, samples))
    if len({row["producer_sha256"] for row, _ in matches}) != 1:
        raise ValueError("Survival cohort mixes observation producers")
    return matches


def registered_development(root):
    spec = protocol()
    matches = read_group(root, spec, "development")
    report = evaluate(matches, spec)
    report.update(
        schema="development-launch-creep-survival/1",
        protocol_sha256=PROTOCOL,
        implementation_sha256=file_hash(Path(__file__)),
    )
    if not report["passed"]:
        return report, None
    return report, {
        "schema": "frozen-launch-creep-survival/1",
        "producer_sha256": matches[0][0]["producer_sha256"],
        "protocol_sha256": PROTOCOL,
        "implementation_sha256": report["implementation_sha256"],
        "development_observation_sha256": [s["observations_sha256"] for s, _ in matches],
        "development_ids": spec["development_ids"],
        "validation_ids": spec["validation_ids"],
        "hp_bin_upper_inclusive": spec["hp_bin_upper_inclusive"],
        "model": fit(matches, spec),
    }


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(data, sort_keys=True, allow_nan=False, indent=2) + "\n").encode()
    with tempfile.NamedTemporaryFile(dir=path.parent) as tmp:
        tmp.write(raw)
        tmp.flush()
        try:
            os.link(tmp.name, path)
        except FileExistsError:
            if path.read_bytes() != raw:
                raise ValueError(f"Immutable result differs at {path}") from None


def develop(root):
    report, model = registered_development(root)
    save(root / MODEL.parent / "development.json", report)
    if model is not None:
        save(root / MODEL, model)
    return report


def verify_freeze(root):
    path = root / MODEL
    if not path.is_file():
        raise ValueError("The frozen survival model is missing; validation stays closed")
    _, expected = registered_development(root)
    if expected is None or json.loads(path.read_bytes()) != expected:
        raise ValueError("Frozen survival model differs from the qualified development result")
    return expected


def validate(root):
    expected = verify_freeze(root)
    spec = protocol()
    freeze_hash = file_hash(root / MODEL)
    matches = read_group(root, spec, "validation", freeze_hash)
    if matches[0][0]["producer_sha256"] != expected["producer_sha256"]:
        raise ValueError(
            "Validation observation producer differs from the frozen development producer"
        )
    report = evaluate(matches, spec, expected["model"])
    report.update(
        schema="validation-launch-creep-survival/1",
        protocol_sha256=PROTOCOL,
        frozen_model_sha256=freeze_hash,
    )
    save(root / MODEL.parent / "validation.json", report)
    return report
