"""Aggregate-only, fit-free export from a completed lane run."""

from collections import defaultdict
from statistics import fmean

from dota_items.modeling.awareness.lane_forecast_metrics import compare, per_match
from dota_items.storage import digest, file_hash, read_json
from dota_items.workflow import lane_forecast_study as study


def _rates(model):
    return {k: model[k] for k in ("macro", "micro", "confusion", "event")} | {
        "ece": model["calibration"]["ece"]
    }


def _stratum(row):
    # Subgroups contrast classifications only. In particular, the hard
    # accuracy winner is not the reference for the probability quality gate.
    result = {k: v for k, v in row.items() if k not in ("primary", "legacy")}
    for key, reference in (("primary", "simple_accuracy"), ("legacy", "fixed")):
        comparison = row[key]
        result[key] = {
            "reference": reference,
            "accuracy_gain": comparison["gain"]["accuracy"],
            "micro_accuracy_gain": comparison["gain"]["micro_accuracy"],
            "ci95": comparison["ci95"]["accuracy"],
            "matches": comparison["matches"],
            "paired": comparison["paired"],
        }
    return result


def _task(report):
    return {
        "coverage": report["coverage"],
        "historical": report["historical"],
        "choices": [
            {k: f[k] for k in ("fold", "accuracy", "brier", "train_counts", "thresholds")}
            for f in report["choices"]
        ],
        "methods": {
            name: {**_rates(m["scores"]), "accuracy": m["accuracy"], "brier": m["brier"]}
            for name, m in report["methods"].items()
        },
        "primary_calibration": report["methods"]["lr_mechanism"]["scores"]["calibration"],
        "references": report["references"],
        "controls": {
            name: {k: m[k] for k in ("gain", "paired", "ci95", "wins")}
            for name, m in report["controls"].items()
        },
        "strata": {key: _stratum(s) for key, s in report["strata"].items()},
        "warnings": report.get("warnings"),
        "diagnostics": report.get("access_diagnostics"),
    }


def _posthoc(report, frozen):
    """Descriptive sensitivity of the small state model. Never re-fit or re-select."""
    groups = defaultdict(list)
    for row in report["tasks"]["meeting"]["oof"]:
        mid = row["match"]
        build = frozen["sources"][str(mid)]["build"]
        for group in ("all", f"build_{build}", f"team_{row['team']}", f"phase_{row['t'] // 200}"):
            groups[group].append(
                {
                    "match": mid,
                    "fold": row["fold"],
                    "observed": row["observed"],
                    "baseline": row["scores"]["simple_accuracy"],
                    "candidate": row["scores"]["lr_state"],
                }
            )
    result = {}
    for key, rows in groups.items():
        games = per_match(rows, classes=3)
        gains = [r["accuracy_gain"] for r in games]
        result[key] = {
            "matches": len(games),
            "baseline_correct": sum(
                g["paired"]["both_correct"] + g["paired"]["broken"] for g in games
            ),
            "candidate_correct": sum(
                g["paired"]["both_correct"] + g["paired"]["fixed"] for g in games
            ),
            "ci95": compare(rows, classes=3)["ci95"]["accuracy"],
            "rows": len(rows),
            "accuracy_gain": fmean(gains),
            "improved": sum(x > 0 for x in gains),
            "worse": sum(x < 0 for x in gains),
            "tied": sum(x == 0 for x in gains),
            "leave_one_match_out_range": [
                (sum(gains) - x) / (len(gains) - 1) for x in (max(gains), min(gains))
            ]
            if len(gains) > 1
            else None,
        }
    packets = frozen["packets"]
    return {
        "meeting_lr_state_vs_simple_accuracy": result,
        "selected_reachable": sum(p["guesses"]["access"]["reach"] for p in packets),
        "reinforcement_observed": {
            side: sum(
                p["features"]["mechanism"][f"mechanism_{side}_progress"] is not None
                for p in packets
            )
            for side in ("own", "enemy")
        },
    }


def summary(scope, run, sha256):
    path = study._path(scope, run, "results")
    if file_hash(path) != sha256:
        raise ValueError("Results SHA-256 mismatch")
    report = read_json(path)
    blind = study._path(scope, run, "frozen")
    if (
        digest(report) != sha256
        or report["schema"] != "lane-forecast-results/1"
        or scope != report["scope"]
        or file_hash(blind) != report["frozen_sha256"]
    ):
        raise ValueError("Unbound lane results")
    frozen = read_json(blind)
    header = frozen["header"]
    if header["scope"] != scope or header["protocol"] != study.PLAN:
        raise ValueError("Unexpected lane experiment")
    return {
        "schema": "lane-forecast-summary/1",
        "results_sha256": sha256,
        **{
            k: report[k]
            for k in ("scope", "development_only", "frozen_sha256", "screening", "builds")
        },
        **{k: header[k] for k in ("protocol", "pilot_protocol", "versions", "code")},
        "matches": len(header["matches"]),
        "pilot_posthoc": _posthoc(report, frozen) if scope == "pilot" else None,
        "tasks": {key: _task(row) for key, row in report["tasks"].items()},
    }
