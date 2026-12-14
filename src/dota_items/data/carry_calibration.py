"""Nested out-of-match calibration and endpoint-specific support, using frozen prior estimators."""

from collections import Counter
from itertools import combinations

from . import carry_arrival as arrival
from . import carry_calibrator as calibration
from . import carry_contact as contact
from . import carry_reliability as reliability
from . import carry_timing_models as models
from .carry_cumulative import HORIZONS, SLICES, project
from .carry_outcomes import outcomes
from .carry_timing import grid


def samples(evidence):
    """Preserve per-row missingness reasons for the same 002 population and labels."""
    deaths = evidence["credit"]["deaths"]
    credits = {(d["target_id"], d["death_tick"]): d for d in deaths}
    if len(credits) != len(deaths):
        raise ValueError("Repeated credit key")
    rows = []
    for index, row in grid(evidence):
        row["labels"], row["reasons"] = outcomes(
            evidence["packets"],
            index,
            row["target_id"],
            row["actor_id"],
            credits,
            actor_team_slot=(row["team"], row["slot"]),
        )
        rows.append(row)
    return rows


def _predict_excluded(batches, folds, excluded):
    """Fit just the unchanged V6 trees needed for this split, in original ID order."""
    np = models._numpy()
    train = [mid for mid in sorted(batches) if folds[mid] not in excluded]
    test = [mid for mid in sorted(batches) if folds[mid] in excluded]
    if not train or not test:
        raise ValueError("Expected disjoint nonempty fit and prediction folds")
    x = np.concatenate([batches[m].matrix for m in train])
    eligible = np.isfinite(np.concatenate([batches[m].hp for m in train]))
    by_match = {m: [] for m in test}
    for h in HORIZONS:
        y = np.concatenate([batches[m].labels[h] for m in train])
        mask = np.isfinite(y) & eligible
        if not mask.any():
            raise ValueError(f"No training outcomes for {h}")
        tree = models._tree(x[mask], y[mask], models._width("v6"), False)
        for m in test:
            by_match[m].append(models._infer(tree, batches[m].matrix).tolist())
    return {
        m: [
            project(triple) if np.isfinite(health) else (None, None, None)
            for health, *triple in zip(batches[m].hp, *columns, strict=True)
        ]
        for m, columns in by_match.items()
    }


def crossfit(games, folds):
    """Each pair of excluded folds can share one V6 fit. Neither fold trains those trees."""
    if set(folds) != set(games) or set(folds.values()) != set(range(5)):
        raise ValueError("Five complete match folds required")
    batches = models._prepare(games)
    outer, inner = {}, {i: {} for i in range(5)}
    for i in range(5):
        outer.update(_predict_excluded(batches, folds, {i}))
    for i, j in combinations(range(5), 2):
        predictions = _predict_excluded(batches, folds, {i, j})
        for mid, values in predictions.items():
            held_out = i if folds[mid] == j else j
            inner[held_out][mid] = values
    return outer, inner


def _training(games, predictions, ids):
    if set(ids) != set(predictions):
        raise ValueError("Calibration references a game outside the training partition")
    return {m: (games[m], predictions[m]) for m in sorted(ids)}


def _flight_input(observation):
    return {
        "match_id": observation["match_id"],
        "shots": [
            {"predicted_s": shot["predicted_s"], **shot["endpoints"]["credited_death"]}
            for shot in observation["shots"]
        ],
    }


def score(rows, triples, shots, fitted, flight):
    mid = shots["match_id"]
    if (
        mid in fitted["development_ids"]
        or flight["train_ids"] != fitted["development_ids"]
        or any(row["match_id"] != mid for row in rows)
    ):
        raise ValueError("Mismatched calibration and contact training split")
    corrected = calibration.predict(fitted, triples)
    return {
        "probability": reliability.summarize(rows, triples, corrected),
        "contact": contact.summarize(shots, flight),
        "native_counts": shots["native_event_counts"],
        "excluded": shots["excluded"],
    }, corrected


def _same(x, y):
    return x == y or (x is not None and y is not None and abs(x - y) <= 1e-12)


def check_prior(report, reference):
    for name in SLICES:
        current = report["probability"][name]["horizons"]
        previous = reference["cumulative"][name]["horizons"]
        for h in HORIZONS:
            if (
                current[h]["scored"] != previous[h]["scored"]
                or current[h]["positive_scored"] != previous[h]["positive_scored"]
                or any(
                    not _same(current[h]["scores"]["before"][k], previous[h]["projected"][k])
                    for k in ("brier", "ece")
                )
            ):
                raise ValueError("Baseline probability does not reproduce 003")
    for name in ("all", "carry"):
        previous = reference["arrival"]["groups"][name]
        current = report["contact"]["groups"][name]["endpoints"]["credited_death"]
        if (
            current["launches"] != previous["launches"]
            or current["scored"] != previous["n"]
            or current["statuses"] != previous["statuses"]
            or any(
                not _same(current["metrics"][model][metric], value)
                for model in ("raw", "corrected")
                for metric, value in previous["metrics"].get(model, {}).items()
            )
        ):
            raise ValueError("Credited death proxy differs from 003")


def develop(games, contacts, reference, prior_flight):
    ids = sorted(games)
    folds = {mid: i % 5 for i, mid in enumerate(ids)}
    if (
        set(games) != set(contacts)
        or ids != prior_flight["train_ids"]
        or any(folds[m] != reference[str(m)]["fold"] for m in ids)
    ):
        raise ValueError("Expected the original 003 development folds")
    flight_inputs = {mid: _flight_input(contacts[mid]) for mid in ids}
    if arrival.fit(flight_inputs) != prior_flight:
        raise ValueError("Incompatible 003 arrival fit")
    outer, inner = crossfit(games, folds)
    scores, audit = {}, {}
    for index in range(5):
        train = [m for m in ids if folds[m] != index]
        fitted = calibration.fit(_training(games, inner[index], train))
        offset = arrival.fit({mid: flight_inputs[mid] for mid in train})
        audit[str(index)] = {"calibrator": fitted, "arrival": offset}
        for mid in ids:
            if folds[mid] == index:
                result, _ = score(games[mid], outer[mid], contacts[mid], fitted, offset)
                check_prior(result, reference[str(mid)])
                scores[str(mid)] = {**result, "fold": index}
    return scores, audit, calibration.fit(_training(games, outer, ids))


def predict(base, fitted, rows):
    """Deployment path. Only the 002 input fields and ordered triples reach prediction."""
    if base["development_ids"] != fitted["development_ids"]:
        raise ValueError("Mismatched frozen estimators")
    inputs = [
        {
            key: row[key]
            for key in ("match_id", "actor_id", "target_id", "tick", "ranged", "features")
        }
        for row in rows
    ]
    raw = models.predict(base, inputs)
    before = [project([pred[h]["v6"] for h in HORIZONS]) for pred in raw]
    return before, calibration.predict(fitted, before)


def _decision(n, required, performance=None, coverage=True):
    enough = n >= required and coverage
    status = "insufficient_support"
    if enough:
        status = "supported" if performance is None else "passed" if performance else "not_passed"
    return {"supported_matches": n, "required_matches": required, "status": status}


def gates(spec, split, scores, summary):
    required = spec["minimum_supported_matches"][split]
    overall, high, point = (
        spec[k] for k in ("probability_claim", "high_probability_claim", "contact")
    )
    cases = [m["probability"]["all"]["horizons"] for m in scores.values()]
    count = sum(
        all(
            group[h]["scored"] >= overall["min_rows_per_horizon_per_game"]
            and group[h]["positive_scored"] >= overall["min_positives_per_horizon_per_game"]
            for h in HORIZONS
        )
        for group in cases
    )
    p = summary["probability"]["all"]
    horizons = p["horizons"]
    primary = horizons["lh30"]["scores"]["ece"]
    passed = (
        p["inversions_after"] == 0
        and p["complete_before"] == p["complete_after"]
        and primary["matches"] > 0
        and primary["gain"] >= overall["min_ece_gain_lh30"]
        and primary["wins"] >= primary["matches"] * overall["min_win_fraction_lh30"]
        and all(
            cell["scores"][metric]["matches"] > 0
            and cell["scores"][metric]["gain"] >= -overall[f"max_{metric}_increase_each"]
            for cell in horizons.values()
            for metric in ("brier", "ece")
        )
    )
    subset = horizons["lh15"]["high"]
    covered = bool(subset["rows"]) and subset["paired_coverage"] >= high["min_label_coverage"]
    n_high = sum(g["lh15"]["high"]["scored"] >= high["min_known_rows_per_game"] for g in cases)
    high_pass = (
        subset["scored"] > 0
        and subset["scores"]["absolute_bias"]["gain"] >= high["min_absolute_bias_gain"]
        and subset["scores"]["brier"]["gain"] >= -high["max_brier_increase"]
    )
    endpoints = {}
    for name, values in summary["contact"]["groups"]["all"]["endpoints"].items():
        n = sum(
            r["contact"]["groups"]["all"]["endpoints"][name]["paired"]
            >= point["min_pairs_per_game"]
            for r in scores.values()
        )
        adequate = values["launches"] > 0 and values["coverage"] >= point["min_pooled_coverage"]
        endpoints[name] = _decision(n, required, coverage=adequate)
    return {
        "probability": _decision(count, required, passed),
        "high": _decision(n_high, required, high_pass, covered),
        "contact": endpoints,
    }


def aggregate(spec, split, scores):
    summary = {
        "probability": reliability.macro({int(m): v["probability"] for m, v in scores.items()}),
        "contact": contact.macro({int(m): v["contact"] for m, v in scores.items()}),
    }
    for key in ("native_counts", "excluded"):
        summary[key] = dict(sum((Counter(v[key]) for v in scores.values()), Counter()))
    return {"summary": summary, "gates": gates(spec, split, scores, summary)}
