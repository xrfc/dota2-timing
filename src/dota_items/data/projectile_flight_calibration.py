"""Development-only bias fitting and match-level assessment of projectile termination times."""

from collections import Counter
from math import ceil, isclose, isfinite
from statistics import mean, median

PROTOCOL_SHA = "20aa0688b8335194aaa4a4c7ff4349dd222f5451099b12f146b94237e0cd7aab"
MODELS = ("raw", "constant", "calibrated")


def finite(value):
    return type(value) in (float, int) and isfinite(value)


def observed_match(data, match_id):
    if (
        data.get("schema") != "projectile-flight-observations/1"
        or type(data.get("match_id")) is not int
        or data["match_id"] != match_id
        or type(data.get("build")) is not int
        or data["build"] < 1
        or not isinstance(data.get("shots"), list)
    ):
        raise ValueError(f"Invalid observation identity for {match_id}")
    archive = data.get("archive_sha256")
    if not isinstance(archive, str) or len(archive) != 64 or set(archive) - set("0123456789abcdef"):
        raise ValueError("Invalid source archive SHA-256")
    seen, pairs, statuses = set(), [], Counter()
    for shot in data["shots"]:
        shot_id = shot["shot_id"]
        if type(shot_id) is not int or shot_id < 0 or shot_id in seen:
            raise ValueError(f"Repeated or invalid shot_id in {match_id}")
        seen.add(shot_id)
        status = shot["status"]
        if not isinstance(status, str) or not status:
            raise ValueError("Missing endpoint pairing status")
        statuses[status] += 1
        if status != "paired_destroy":
            continue
        distance, speed = shot.get("distance"), shot.get("speed")
        elapsed, reported = shot.get("destroy_elapsed_s"), shot.get("predicted_elapsed_s")
        if (
            type(shot.get("handle")) is not int
            or type(shot.get("launch_tick")) is not int
            or type(shot.get("destroy_tick")) is not int
            or shot["destroy_tick"] <= shot["launch_tick"]
        ):
            raise ValueError("Invalid handle or receive-tick order for a paired destruction")
        if not finite(elapsed) or elapsed <= 0:
            raise ValueError("Paired destruction must have a positive measured duration")
        if not finite(distance) or distance < 0 or not finite(speed) or speed <= 0:
            continue
        raw = distance / speed
        if reported is None:
            continue
        if not finite(reported) or not isclose(reported, raw, abs_tol=1e-6, rel_tol=1e-6):
            raise ValueError("Launch estimate disagrees with source distance and speed")
        pairs.append((raw, elapsed))
    size = len(seen)
    return {
        "match_id": match_id,
        "build": data["build"],
        "archive_sha256": archive,
        "launches": size,
        "paired_and_usable": len(pairs),
        "status_counts": dict(statuses),
        "usable_fraction": len(pairs) / size if size else 0.0,
    }, pairs


def fit_development(matches):
    per_match = [pairs for _, pairs in matches if pairs]
    if not per_match:
        return {"bias_s": None, "constant_s": None}
    return {
        "bias_s": median(median(elapsed - raw for raw, elapsed in pairs) for pairs in per_match),
        "constant_s": median(median(elapsed for _, elapsed in pairs) for pairs in per_match),
    }


def errors_for_match(pairs, model):
    if not pairs or model["bias_s"] is None:
        return None
    errors = {key: [] for key in MODELS}
    for raw, elapsed in pairs:
        predictions = (raw, model["constant_s"], max(0, raw + model["bias_s"]))
        for name, predicted in zip(MODELS, predictions, strict=True):
            errors[name].append(abs(predicted - elapsed))
    return {
        name: {"mae_s": mean(vals), "p90_s": sorted(vals)[ceil(len(vals) * 0.9) - 1]}
        for name, vals in errors.items()
    }


def evaluate(protocol, model, development, validation):
    results = []
    reasons = []
    population = development + [row for row, _ in validation]
    if len({row["match_id"] for row in population}) != len(population):
        raise ValueError("Matches overlap within or between the splits")
    if len({row["archive_sha256"] for row in population}) != len(population):
        raise ValueError("Input archive reused across matches")
    if len({row["build"] for row in population}) != 1:
        reasons.append("mixed_or_missing_build")
    for split, actual, minimum in (
        ("development", len(development), protocol["min_development_matches"]),
        ("validation", len(validation), protocol["min_validation_matches"]),
    ):
        if actual < minimum:
            reasons.append(f"insufficient_{split}_matches")
    for row in population:
        if (
            row["paired_and_usable"] < protocol["min_valid_per_match"]
            or row["usable_fraction"] < protocol["min_valid_fraction_per_match"]
        ):
            reasons.append(f"insufficient_coverage:{row['match_id']}")
    for row, pairs in validation:
        scores = errors_for_match(pairs, model)
        results.append({**row, "errors": scores})
        if not scores:
            reasons.append(f"unscoreable:{row['match_id']}")
            continue
        calibrated = scores["calibrated"]
        if (
            calibrated["mae_s"] > protocol["max_validation_match_mae_s"]
            or calibrated["p90_s"] > protocol["max_validation_match_p90_s"]
        ):
            reasons.append(f"large_absolute_errors:{row['match_id']}")
        for baseline in ("raw", "constant"):
            if calibrated["mae_s"] >= scores[baseline]["mae_s"]:
                reasons.append(f"no_mae_win_vs_{baseline}:{row['match_id']}")
    scoreable = [r["errors"] for r in results if r["errors"]]
    averages = None
    if scoreable:
        averages = {
            name: {
                metric: mean(r[name][metric] for r in scoreable) for metric in ("mae_s", "p90_s")
            }
            for name in MODELS
        }
        for baseline in ("raw", "constant"):
            gain = averages[baseline]["mae_s"] - averages["calibrated"]["mae_s"]
            if gain < protocol["min_mean_mae_gain_s"]:
                reasons.append(f"insufficient_mean_gain_vs_{baseline}")
            tail = averages["calibrated"]["p90_s"] - averages[baseline]["p90_s"]
            if tail > protocol["max_mean_p90_regression_s"]:
                reasons.append(f"mean_tail_regression_vs_{baseline}")
    return {
        "engineering_comparison": "meets_registered_gates" if not reasons else "did_not_qualify",
        "reasons": reasons,
        "validation": results,
        "scoreable_validation_matches": len(scoreable),
        "match_equal_validation_errors": averages,
        "scope": protocol["scope"],
    }


def proxy_pairs(shots, proxy):
    """Join on full launch identity. Proxy-only observations never count as explicit destroys."""
    records = proxy["shots"]
    if len(shots) != len(records) or len(shots) != proxy["coverage"]["eligible_launches"]:
        raise ValueError("Different eligible launch inventories")
    paired = []
    matched = 0
    for launch, record in zip(shots, records, strict=True):
        if any(
            launch[key] != record[key]
            for key in ("shot_id", "source_id", "target_id", "launch_tick", "predicted_elapsed_s")
        ):
            raise ValueError("Proxy refers to a different launch")
        delay = record["damage_proxy_elapsed_s"]
        if delay is None:
            continue
        if not finite(delay) or delay <= 0 or record["damage_proxy_tick"] <= launch["launch_tick"]:
            raise ValueError("Invalid damage proxy clock")
        matched += 1
        raw = launch["predicted_elapsed_s"]
        distance, speed = launch["distance"], launch["speed"]
        if finite(raw) and finite(speed) and speed > 0 and finite(distance) and distance >= 0:
            if not isclose(raw, distance / speed, abs_tol=1e-6, rel_tol=1e-6):
                raise ValueError(
                    "Damage proxy launch estimate inconsistent with distance and speed"
                )
            paired.append((raw, delay))
    if matched != proxy["coverage"].get("single_supported_proxy", 0):
        raise ValueError("Damage proxy coverage disagrees with per-launch evidence")
    return matched, paired
