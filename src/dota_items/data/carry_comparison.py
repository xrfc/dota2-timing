"""Paired follow-up estimators with whole-match folds and explicit support checks."""

from math import isclose

from . import carry_arrival as arrival
from . import carry_cumulative as cumulative
from . import carry_hp_change as hp
from . import carry_timing_models as models


def fit(games, launches):
    if not games or set(games) != set(launches):
        raise ValueError("Expected identical training games for both estimators")
    return {"hp_change": hp.fit(games), "arrival": arrival.fit(launches)}


def predict(rows, baseline, frozen):
    """Return decisions containing both raw and updated estimates, without future labels."""
    decisions = [{k: v for k, v in r.items() if k != "labels"} for r in rows]
    old = models.predict(baseline, decisions)
    health = hp.predict(frozen["hp_change"], decisions)
    for row, pred, value in zip(decisions, old, health, strict=True):
        row["predictions"] = pred
        row["hp_change"] = value
        row["cumulative"] = list(cumulative.project([pred[h]["v6"] for h in cumulative.HORIZONS]))
    return decisions


def score(rows, shots, baseline, frozen):
    mid = shots["match_id"]
    ids = baseline["development_ids"]
    if (
        mid in ids
        or any(r["match_id"] != mid for r in rows)
        or ids != frozen["hp_change"]["development_ids"]
        or ids != frozen["arrival"]["train_ids"]
    ):
        raise ValueError("Predictors must share the same disjoint training partition")
    decisions = predict(rows, baseline, frozen)
    raw = [row["predictions"] for row in decisions]
    return {
        "hp_change": hp.summarize(rows, raw, [row["hp_change"] for row in decisions]),
        "cumulative": cumulative.summarize(rows, raw),
        "arrival": arrival.summarize(shots, frozen["arrival"]),
    }, decisions


def _equal(value, expected):
    if value is None or expected is None:
        return value is expected
    return isclose(value, expected, abs_tol=1e-12, rel_tol=0)


def check_reference(result, reference):
    """The old forecasts on these anchors must reproduce the published 002 OOF scores."""
    for group in models.SLICES:
        a, b = result["hp_change"][group], reference["hp"][group]
        if a["scorable"] != b["scorable"] or any(
            not _equal(a["models"][name]["mae"], b["models"].get(old, {}).get("mae"))
            for name, old in (("current", "v1"), ("v5", "v5"))
        ):
            raise ValueError("OOF HP scores differ from 002")
        for task, scored in result["cumulative"][group]["horizons"].items():
            r = reference[task][group]
            if (
                scored["scored"] != r["scorable"]
                or scored["positive_scored"] != r["scorable_positive"]
                or any(
                    not _equal(v, r["models"].get("v6", {}).get(k))
                    for k, v in scored["raw"].items()
                )
            ):
                raise ValueError("OOF V6 scores differ from 002")


def develop(games, launches, baseline, reference):
    ids = sorted(games)
    folds = {str(mid): i % 5 for i, mid in enumerate(ids)}
    if (
        ids != baseline["development_ids"]
        or folds != reference["folds"]
        or set(ids) != set(launches)
        or len(ids) < 5
    ):
        raise ValueError("Expected the complete original five-fold split")
    reports = {}
    batches = models._prepare(games)
    for fold in range(5):
        train = [mid for mid in ids if folds[str(mid)] != fold]
        # Reuse the exact pinned 002 fitting path, without changing that implementation.
        old = {k: v for k, v in baseline.items() if k != "model_sha256"}
        old.update(development_ids=train, tasks=models._fit_games(batches, train))
        old["model_sha256"] = models._digest(old)
        params = fit({m: games[m] for m in train}, {m: launches[m] for m in train})
        for mid in ids:
            if folds[str(mid)] == fold:
                report, _ = score(games[mid], launches[mid], old, params)
                check_reference(report, reference["matches"][str(mid)])
                reports[str(mid)] = {**report, "fold": fold}
    return reports, fit(games, launches)


def _gate(count, required, improved):
    supported = count >= required
    return {
        "supported_matches": count,
        "required": required,
        "status": "insufficient_support"
        if not supported
        else "passed"
        if improved
        else "not_passed",
    }


def gates(spec, split, scores, summary):
    policy = spec["evaluation"]
    required = policy["minimum_supported_matches"][split]
    floor = policy["minimum_scored_per_match_hp_or_joint"]
    wins = policy["minimum_win_fraction_arrival_and_hp"]
    health = summary["hp_change"]["all"]
    gain = spec["hp_change"]["minimum_mae_gain_vs_each"]
    hp_pass = health["matches"] > 0 and all(
        health["models"][base]["mae"] - health["models"]["hp_change"]["mae"] >= gain
        and health["wins"][base]["win"] >= wins * health["matches"]
        for base in spec["hp_change"]["baselines"]
    )
    hp_count = sum(v["hp_change"]["all"]["scorable"] >= floor for v in scores.values())

    settings = spec["cumulative"]
    risk = summary["cumulative"]["all"]
    n = sum(
        v["cumulative"]["all"]["joint"]["scored"] >= floor
        and v["cumulative"]["all"]["horizons"]["lh15"]["positive_scored"]
        >= settings["minimum_lh15_positives_per_match"]
        for v in scores.values()
    )
    consistent = (
        risk["complete"] > 0
        and risk["projected_inversions"] == 0
        and risk["changed"] == risk["inversions"]
    )
    safe = (
        risk["joint"]["scored"] > 0
        and risk["joint"]["brier"]["gain"] >= -1e-12
        and all(
            h[metric]["gain"] >= -settings[f"maximum_macro_{metric}_increase_per_horizon"]
            for h in risk["horizons"].values()
            for metric in ("brier", "ece")
        )
    )

    flight = spec["arrival"]
    group = summary["arrival"]["groups"]["all"]
    covered = group["launches"] > 0 and group["n"] >= flight["minimum_coverage"] * group["launches"]
    count = sum(
        "corrected" in g["metrics"] and g["n"] >= flight["minimum_scored_per_match"]
        for g in (v["arrival"]["groups"]["all"] for v in scores.values())
    )
    errors = group["metrics"]
    improved = (
        group["scored_matches"] > 0
        and errors["raw"]["mae_s"] - errors["corrected"]["mae_s"]
        >= flight["minimum_mae_gain_seconds_vs_raw"]
        and group["corrected_mae_wins_over_raw"] >= group["scored_matches"] * wins
    )
    timing = _gate(count, required, improved)
    if not covered:
        timing["status"] = "insufficient_support"
    return {
        "hp_change": _gate(hp_count, required, hp_pass),
        "cumulative": {
            **_gate(n, required, consistent and safe),
            "consistent": consistent,
            "loss_limits_met": safe,
        },
        "arrival": {**timing, "coverage_met": covered},
    }


def aggregate(spec, split, scores):
    summary = {
        key: module.macro({int(mid): s[key] for mid, s in scores.items()})
        for key, module in (("arrival", arrival), ("hp_change", hp), ("cumulative", cumulative))
    }
    return {"summary": summary, "gates": gates(spec, split, scores, summary)}
