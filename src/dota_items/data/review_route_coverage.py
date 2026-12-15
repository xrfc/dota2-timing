"""Cross-tabulate observed route evidence and endpoint availability, without amounts."""

from collections import Counter
from itertools import pairwise

from dota_items.contracts.review_conclusion import ACTION_SCHEMA, OUTCOME_SCHEMA, ReviewDecision
from dota_items.contracts.review_study import ACTIONS, TASK_NAMES, CaseKey, partition_for
from dota_items.data.review_study_conclusions import clip_id

UNKNOWN = ("ambiguous_geometry", "jump_before_commitment", "interrupted_before_commitment")
TASKS = set(TASK_NAMES) - {"behavior_route"}
AVAILABLE = "available"
TRUNCATED = "truncated"
CONFLICT = "event_state_conflict"
MAX_SAFE_INTEGER = (1 << 53) - 1  # The same exact integer range as the browser.


def observation_windows(rows, *, horizons=(20, 30)):
    """Check joint cuts, category counters and cumulative death evidence before counting.

    All horizons start at the same decision. Return one original 0, 1, conflict or
    truncation per horizon, in increasing duration order. Never backfill a prefix.
    """
    if (
        not isinstance(horizons, (tuple, list))
        or not horizons
        or any(type(h) is not int or h < 1 for h in horizons)
        or any(a >= b for a, b in pairwise(horizons))
    ):
        raise ValueError("Expected strictly increasing positive horizons")
    expected = {
        f"{domain}_{h}"
        for h in horizons
        for domain in ("income_creep", "income_neutral", "risk_death")
    }
    if not isinstance(rows, list) or len(rows) != len(expected):
        raise ValueError("Incomplete observation inventory")
    states = {}
    for row in rows:
        if not isinstance(row, dict) or row.keys() != {"task", "value", "missing_reason"}:
            raise ValueError("Invalid observation fields")
        name, value, reason = (row[k] for k in ("task", "value", "missing_reason"))
        if not isinstance(name, str) or name not in expected or name in states:
            raise ValueError("Unexpected or duplicate observation")
        is_risk = name.startswith("risk_")
        if value is None:
            if reason != TRUNCATED and not (is_risk and reason == CONFLICT):
                raise ValueError("Unknown reason for missing observation")
            states[name] = reason
        else:
            # JSON number tokens such as 1.0 and 1 have the same decoded JS
            # value. Check integer *value* for income, without rounding a fraction.
            integral = type(value) is int or (
                not is_risk and type(value) is float and value.is_integer()
            )
            if (
                reason is not None
                or not integral
                or not 0 <= value <= (1 if is_risk else MAX_SAFE_INTEGER)
            ):
                raise ValueError("Invalid observation or contradictory missing reason")
            states[name] = value

    windows = []
    previous = None
    for seconds in horizons:
        creep, neutral, risk = (
            states[f"{k}_{seconds}"] for k in ("income_creep", "income_neutral", "risk_death")
        )
        if len({value == TRUNCATED for value in (creep, neutral, risk)}) > 1:
            raise ValueError("Observation gaps cannot be represented by one window status")
        if risk != TRUNCATED:
            # These are increments from a common starting counter. A gain in
            # one category cannot compensate for a decrease in another.
            if previous and (creep < previous[0] or neutral < previous[1]):
                raise ValueError("Cumulative income decreased across windows")
            previous = (creep, neutral)
        windows.append(risk)
    for short, long in pairwise(windows):
        if short == TRUNCATED and long != TRUNCATED:
            raise ValueError("A truncated observation cannot resume in a longer window")
        # A zero in a longer window requires the whole prefix to contain neither
        # a death event nor a conflicting life transition. Respawn cannot erase one.
        if long == 0 and short != 0:
            raise ValueError("Cumulative death evidence differs across windows")
    return tuple(windows)


def _window(bounds, end):
    return bounds == [0, end] and all(type(s) is int for s in bounds)


def _observations(rows):
    return tuple(AVAILABLE if type(x) is int else x for x in observation_windows(rows))


def validate_outcome(outcome):
    """Admit only the published two-horizon contract, including the unknown alternative."""
    if (
        not isinstance(outcome, dict)
        or outcome.get("schema") != OUTCOME_SCHEMA
        or not _window(outcome.get("window_seconds"), 30)
        or outcome.get("unchosen_outcomes") != "unknown"
    ):
        raise ValueError("Wrong decision context or observation window")
    return _observations(outcome.get("observations"))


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
        or not _window(action["window_seconds"], 6)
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
    windows = validate_outcome(outcome)
    return key, (_route(action), *windows)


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
