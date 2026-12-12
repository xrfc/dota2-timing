"""Cross-tabulate observed route evidence and endpoint availability, without amounts."""

import math
from collections import Counter

from dota_items.contracts.review_conclusion import ACTION_SCHEMA, OUTCOME_SCHEMA, ReviewDecision
from dota_items.contracts.review_study import ACTIONS, TASK_NAMES, CaseKey, partition_for
from dota_items.data.review_study_conclusions import clip_id

UNKNOWN = ("ambiguous_geometry", "jump_before_commitment", "interrupted_before_commitment")
TASKS = set(TASK_NAMES) - {"behavior_route"}
AVAILABLE = "available"
TRUNCATED = "truncated"
CONFLICT = "event_state_conflict"


def _observations(rows):
    states = {}
    for row in rows:
        name, value, reason = (row[k] for k in ("task", "value", "missing_reason"))
        if name not in TASKS or name in states:
            raise ValueError("Unexpected or duplicate observation")
        if value is None:
            if reason not in (TRUNCATED, CONFLICT):
                raise ValueError("Unknown reason for missing observation")
            states[name] = reason
        else:
            if (
                reason is not None
                or type(value) not in (int, float)
                or not math.isfinite(value)
                or value < 0
                or (name.startswith("risk_") and (type(value) is not int or value not in (0, 1)))
            ):
                raise ValueError("Invalid observation or contradictory missing reason")
            states[name] = AVAILABLE
    if states.keys() != TASKS:
        raise ValueError("Incomplete observation inventory")
    windows = []
    for seconds in (20, 30):
        creep, neutral, risk = (
            states[f"{k}_{seconds}"] for k in ("income_creep", "income_neutral", "risk_death")
        )
        # This joint status is specific to the frozen publication. Do not fill
        # one endpoint from another in a future release with different gaps.
        if creep != neutral or creep == CONFLICT or (risk == TRUNCATED) != (creep == TRUNCATED):
            raise ValueError("Observation gaps cannot be represented by one window status")
        windows.append(risk)
    if windows[0] == TRUNCATED and windows[1] != TRUNCATED:
        raise ValueError("A truncated observation cannot resume at 30 seconds")
    return tuple(windows)


def _route(action):
    name, reason = action["action"], action["missing_reason"]
    if name in ACTIONS and reason is None:
        return name
    if name is None and reason in UNKNOWN:
        return reason
    raise ValueError("Unknown route or contradictory reason")


def _record(match, entry, case, action, outcome):
    key = CaseKey(match, **case["decision_key"])
    if (
        partition_for(match) != "development"
        or key.t < 900
        or case["match"] != match
        or entry["t"] != key.t
        or entry["hero_label"] != case["hero_label"]
        or action["schema"] != ACTION_SCHEMA
        or outcome["schema"] != OUTCOME_SCHEMA
        or action["window_seconds"] != [0, 6]
        or outcome["window_seconds"] != [0, 30]
        or outcome["unchosen_outcomes"] != "unknown"
    ):
        raise ValueError("Wrong decision context or observation window")
    for stage in (action, outcome):
        decision = ReviewDecision(
            CaseKey(**stage["decision_key"]),
            stage["patch"],
            stage["build"],
            stage["protocol_sha256"],
            stage["input_sha256"],
        )
        if (
            decision.key != key
            or decision.build != 6999
            or not clip_id(decision) == entry["clip_id"] == case["clip_id"] == stage["clip_id"]
        ):
            raise ValueError("Observation identity differs from the indexed decision")
    return key, (_route(action), *_observations(outcome["observations"]))


def _support(keys):
    return {"cases": len(keys), "matches": len({k.match for k in keys})}


def _section(rows):
    group = {"total": _support(rows)}
    for slot, seconds in enumerate(("20", "30")):
        group[seconds] = {
            state: _support([k for k, v in rows.items() if v[slot] == state])
            for state in (AVAILABLE, CONFLICT, TRUNCATED)
        }
        group[seconds]["income_available"] = _support(
            [k for k, v in rows.items() if v[slot] != TRUNCATED]
        )
    group["both_complete"] = _support([k for k, v in rows.items() if v == (AVAILABLE, AVAILABLE)])
    return group


def _check_totals(groups, coverage):
    total = groups["all"]
    if (
        total["total"] != {"cases": coverage["clips"], "matches": coverage["matches"]}
        or coverage["routes"]
        != {
            **{k: groups[k]["total"]["cases"] for k in ACTIONS},
            "unknown": groups["unknown_route"]["total"]["cases"],
        }
        or coverage["unknown_routes"] != {k: groups[k]["total"]["cases"] for k in UNKNOWN}
    ):
        raise ValueError("Route counts differ from the published inventory")
    known = {}
    missing = {}
    for task in TASKS:
        bucket = total[task[-2:]]
        risk = task.startswith("risk_")
        known[task] = bucket[AVAILABLE if risk else "income_available"]["cases"]
        reasons = (TRUNCATED, CONFLICT) if risk else (TRUNCATED,)
        counts = {k: bucket[k]["cases"] for k in reasons if bucket[k]["cases"]}
        if counts:
            missing[task] = counts
    if known != coverage["known_observations"] or missing != coverage["missing_observations"]:
        raise ValueError("Observation counts differ from the published inventory")


def summarize(records, coverage):
    """Retain only the validated decision key, route status and two missingness states."""
    cases = {}
    for record in records:
        key, states = _record(*record)
        if key in cases:
            raise ValueError("Duplicate match, hero and decision second")
        cases[key] = states
    eligible = {
        "all": ACTIONS + UNKNOWN,
        "known_route": ACTIONS,
        "unknown_route": UNKNOWN,
        **{v: (v,) for v in ACTIONS + UNKNOWN},
    }
    groups = {
        label: _section({k: v[1:] for k, v in cases.items() if v[0] in actions})
        for label, actions in eligible.items()
    }
    _check_totals(groups, coverage)
    seconds = Counter((k.match, k.t) for k in cases)
    return {
        "match_seconds": len(seconds),
        "cases_per_match_second": {str(n): count for n, count in Counter(seconds.values()).items()},
        "groups": groups,
        "availability_20_to_30": {
            f"{a}_to_{b}": _support([k for k, v in cases.items() if v[1:] == (a, b)])
            for a, b in sorted({v[1:] for v in cases.values()})
        },
    }
