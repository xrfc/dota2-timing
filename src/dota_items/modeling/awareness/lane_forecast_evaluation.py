"""Paired comparisons on the immutable original label mask. No final model selection."""

from collections import Counter, defaultdict

from . import lane_forecast_metrics as metrics
from . import lane_forecast_models as models
from . import lane_forecast_warnings as warnings


def _records(rows, a, b):
    return [
        {
            "match": r["match"],
            "fold": r["fold"],
            "observed": r["observed"],
            "baseline": r["scores"][a],
            "candidate": r["scores"][b],
        }
        for r in rows
    ]


def _access(rows, labels):
    # The only use of actual contact geometry, always after OOF predictions.
    paired = {}
    availability = Counter()
    for r in rows:
        a = labels[r["id"]]["access"]
        availability[f"label_{r['observed']}_complete_{int(a['complete'])}"] += 1
        if r["observed"] and a["last_hits"] is not None:
            availability["arrived_known_hits"] += 1
            availability["arrived_without_hit"] += int(a["last_hits"] == 0)
    for origin in ("predicted", "observed"):
        for rule in ("static", "reach"):
            records = _records(rows, "fixed", rule)
            if origin == "observed":
                for r, pair in zip(rows, records, strict=True):
                    guess = labels[r["id"]]["access"]["oracle"][rule]
                    pair["candidate"] = [1 - guess, guess]
            comparison = metrics.compare(records, classes=2, event=0)
            paired[f"{origin}_{rule}"] = {**comparison["candidate"], "paired": comparison["paired"]}
    return {"windows": dict(availability), "posthoc_only": paired}


def _coverage(packets, labels, task):
    observations = [labels[p["id"]][task] for p in packets]
    common = [a for a in observations if a["observed"] is not None and a["expected"] is not None]
    reasons = Counter(a["reason"] for a in observations if a["reason"])
    if len(common) + reasons.total() != len(packets):
        raise ValueError("Missingness does not reconcile")
    return {
        "selected": len(packets),
        "scored": len(common),
        "unknown": len(packets) - len(common),
        "missing_forecast": sum(a["expected"] is None for a in observations),
        "missing_outcome": sum(a["observed"] is None for a in observations),
        "reasons": dict(reasons),
        "flags": dict(Counter(flag for a in observations for flag in a["flags"])),
        "counts": dict(Counter(str(a["observed"]) for a in common)),
    }


def _strata(packets, labels, task, rows, k):
    by_id = {r["id"]: r for r in rows}
    groups = defaultdict(list)
    for p in packets:
        groups[f"team_{p['team']}"].append(p)
        groups[f"phase_{p['t'] // 200}"].append(p)
        if "before" in p:
            count = sum(side["n"] for side in p["before"]["balance"].values())
            groups[
                "creeps_1_4" if count <= 4 else "creeps_5_8" if count <= 8 else "creeps_9_plus"
            ].append(p)
    output = {}
    for name, group in groups.items():
        subset = [by_id[p["id"]] for p in group if p["id"] in by_id]
        row = _coverage(group, labels, task)
        for label, a, b in (
            ("legacy", "fixed", "legacy"),
            ("primary", "simple_accuracy", models.PRIMARY),
        ):
            comparison = metrics.compare(_records(subset, a, b), classes=k)
            for key in ("gain", "paired", "matches", "ci95"):
                row.setdefault(label, {})[key] = comparison[key]
        output[name] = row
    return output


def evaluate_task(task, packets, labels, matches):
    """Whitelist model inputs. Neither oracle diagnostics nor missingness reasons enter X."""
    if len(packets) != len(labels) or {p["id"] for p in packets} != set(labels):
        raise ValueError("Decision and outcome IDs differ")
    k = 3 if task == "meeting" else 2
    event = None if k == 3 else int(task not in models.EVENTS)
    eligible = []
    for p in packets:
        a = labels[p["id"]][task]
        if a["expected"] is None or a["observed"] is None:
            continue
        eligible.append(
            {
                **{name: p[name] for name in ("id", "match", "team", "t", "features")},
                "guesses": p["guesses"][task],
                "expected": a["expected"],
                "observed": a["observed"],
            }
        )
    coverage = _coverage(packets, labels, task)
    choices, rows = models.predict_oof(task, eligible, matches)

    def compare(a, b):
        return metrics.compare(_records(rows, a, b), classes=k, event=event)

    # Accuracy and probability quality have independent inner-fold challengers.
    # Never confer a probability gate for defeating a weak hard-label classifier.
    methods = {}
    for name in rows[0]["scores"]:
        if name.startswith("simple_"):
            continue
        entry = {}
        for metric in ("accuracy", "brier"):
            comp = compare("simple_" + metric, name)
            entry["scores"] = comp["candidate"]
            entry[metric] = {
                "paired": comp["paired"],
                "gain": comp["gain"][metric],
                "interval": comp["ci95"][metric],
                "wins": comp["wins"][metric],
                "passed": comp["gates"][metric],
                "fold_gains": [f[metric + "_gain"] for f in comp["folds"]],
                "micro_gain" if metric == "accuracy" else "relative_gain": comp["gain"][
                    "micro_accuracy" if metric == "accuracy" else "relative_brier"
                ],
            }
        methods[name] = entry

    controls = [
        (f"lr_{a}", f"lr_{b}") for a, b in zip(models.BLOCKS[:-1], models.BLOCKS[1:], strict=True)
    ]
    for method in ("tree", "additive"):
        controls.append((method + "_hero", method + "_mechanism"))
        for block in ("hero", "mechanism"):
            controls.append(("lr_" + block, method + "_" + block))
    result = {
        "coverage": coverage,
        "historical": compare("fixed", "legacy"),
        "choices": choices,
        "methods": methods,
        "references": {
            name: compare("simple_" + name, models.PRIMARY)["baseline"]
            for name in ("accuracy", "brier")
        },
        "controls": {a + "_to_" + b: compare(a, b) for a, b in controls},
        "per_match": {
            a + "_to_" + b: metrics.per_match(_records(rows, a, b), classes=k)
            for a, b in (
                ("fixed", "legacy"),
                ("simple_accuracy", models.PRIMARY),
                ("simple_brier", models.PRIMARY),
            )
        },
        "strata": _strata(packets, labels, task, rows, k),
        "oof": rows,
    }
    if task == "access":
        result["access_diagnostics"] = _access(rows, labels)
    if task in models.EVENTS:
        result["warnings"] = {
            name: warnings.alerts(
                [
                    {
                        "match": r["match"],
                        "observed": r["observed"],
                        "threshold": r["thresholds"][name],
                        "probability": r["scores"][name][0],
                    }
                    for r in rows
                ]
            )
            for name in models.WARN
        }
    return result
