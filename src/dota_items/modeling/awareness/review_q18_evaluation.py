"""Paired outer-fold probability and income diagnostics. No fitting or file I/O."""

from collections import Counter

import numpy as np

from dota_items.contracts.review_study import ACTIONS, task_spec
from dota_items.modeling.awareness.review_study_evaluation import compare, metrics


def summarize(records, folds):
    income = task_spec("income_neutral_30")
    # Only the binary scoring rule is reused; targets here are positive neutral income.
    binary = [
        {
            **r,
            "target": int(r["target"] > 0),
            "predictions": {"old": r["old_probability"], "new": r["new_probability"]},
        }
        for r in records
    ]
    old, new = [metrics(binary, task_spec("risk_death_30"), key) for key in ("old", "new")]
    gate = compare(records, income, "tree")
    q17 = metrics(records, income, "q17")
    counts = Counter(r["key"]["match"] for r in records)

    def group(rows):
        games = [r["key"]["match"] for r in rows]
        weights = [1 / (len(counts) * counts[g]) for g in games]
        values = {"cases": len(rows), "matches": len(set(games)), "weight": sum(weights)}
        if rows:

            def avg(data):
                return float(np.average(data, weights=weights))

            for col in ("old_probability", "new_probability", "amount", "target"):
                values[col] = avg([r[col] for r in rows])
            values["observed_rate"] = avg([r["target"] > 0 for r in rows])
            for family in ("q17", "tree"):
                values[family + "_mae"] = avg(
                    [abs(r["predictions"][family] - r["target"]) for r in rows]
                )
            values["paired_mae_delta"] = avg([r["absolute_error_delta"] for r in rows])
        return values

    def bins(column):
        return [
            {
                "lower": i / 5,
                "upper": (i + 1) / 5,
                **group([r for r in records if min(int(r[column] * 5), 4) == i]),
            }
            for i in range(5)
        ]

    original_bins = bins("old_probability")
    endpoints = all(
        b["cases"]
        and abs(b["new_probability"] - b["observed_rate"])
        < abs(b["old_probability"] - b["observed_rate"])
        for b in (original_bins[0], original_bins[-1])
    )
    groups = {}
    for name, pool in [("all", records)] + [
        (act, [r for r in records if r["action"] == act]) for act in ACTIONS
    ]:
        groups[name] = {
            "all": group(pool),
            "zero": group([r for r in pool if r["target"] == 0]),
            "positive": group([r for r in pool if r["target"] > 0]),
        }
    old_tail = [
        r
        for r in records
        if r["action"] == "move_to_jungle"
        and r["target"] > 0
        and abs(r["predictions"]["q17"] - r["target"]) >= q17["p90_absolute_error"]
    ]
    # Average per-case changes inside each game before averaging the games.
    paired_delta = float(
        np.mean(
            [
                np.mean([r["absolute_error_delta"] for r in records if r["key"]["match"] == m])
                for m in sorted(counts)
            ]
        )
    )
    fold_summary = []
    for k, fit in enumerate(folds):
        part = [r for r in records if r["fold"] == k]
        fold_summary.append(
            {
                "outer": k,
                "slope": fit["slope"],
                "converged": fit["converged"],
                "iterations": fit["iterations"],
                "cases": len(part),
                "matches": len({r["key"]["match"] for r in part}),
                "brier": {
                    family: metrics(
                        [r for r in binary if r["fold"] == k], task_spec("risk_death_30"), family
                    )["brier"]
                    for family in ("old", "new")
                },
                "income": {
                    family: {
                        key: value
                        for key, value in metrics(part, income, family).items()
                        if key in ("mae", "p90_absolute_error")
                    }
                    for family in ("mean", "q17", "tree")
                },
            }
        )
    return {
        "folds": fold_summary,
        "probability": {
            "old_brier": old["brier"],
            "new_brier": new["brier"],
            "old_ece": old["ece"],
            "new_ece": new["ece"],
            "old_probability_bins": original_bins,
            "new_probability_bins": bins("new_probability"),
            "both_endpoint_gaps_narrowed": endpoints,
            "supports_less_extreme_probabilities": bool(endpoints and new["brier"] < old["brier"]),
        },
        "income": {
            "metrics": {
                name: {k: score[k] for k in ("mae", "p90_absolute_error")}
                for name, score in (
                    ("baseline", gate["baseline_metrics"]),
                    ("q17", q17),
                    ("q18", gate["candidate_metrics"]),
                )
            },
            "probability_only_mae_delta": paired_delta,
            "probability_only_p90_delta": gate["candidate_metrics"]["p90_absolute_error"]
            - q17["p90_absolute_error"],
            "groups": groups,
            "q17_tail_jungle_positive": group(old_tail),
            "paired_vs_baseline": gate["paired"],
            "support": gate["support"],
            "passed": gate["eligible"],
            "reasons": gate["reasons"],
        },
    }
