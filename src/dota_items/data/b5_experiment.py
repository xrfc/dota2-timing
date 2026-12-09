"""Pure projections for separate B5 route, income and unconditional risk tasks.

Source byte identities and producer pins are checked by the caller. This layer
rechecks opportunity identity, folds, complete joins and target semantics; it
never reads files, guesses an unknown route, or fits a model.
"""

from collections import Counter
from collections.abc import Mapping

from dota_items.contracts.b5_experiment import (
    ACTIONS,
    TASK_NAMES,
    CaseKey,
    Example,
    fold_for,
    task_spec,
    validate_example,
)
from dota_items.data.awareness_split import is_holdout

HORIZONS = (30, 20)
_RISK_REASONS = {
    "truncated",
    "missing_life_state",
    "not_alive_at_decision",
    "event_state_conflict",
}
_INCOME_STATUSES = {"complete", "truncated", "missing_endpoint", "missing_counter"}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _case(row, name):
    _require(isinstance(row, Mapping), f"{name}: expected a keyed row")
    try:
        key = CaseKey(row["match"], row["hero"], row["t"])
        fold = row["fold"]
    except KeyError as error:
        raise ValueError(f"{name}: missing opportunity identity/fold") from error
    _require(not is_holdout(key.match), f"{name}: reserved holdout match {key.match}")
    _require(
        type(fold) is int and fold == fold_for(key.match),
        f"{name}: wrong development fold for {key.match}",
    )
    return key


def _index(rows, name):
    indexed = {}
    for row in rows:
        key = _case(row, name)
        _require(key not in indexed, f"{name}: duplicate opportunity {key}")
        indexed[key] = row
    return indexed


def _window_mapping(row, name):
    windows = row.get("windows")
    _require(
        isinstance(windows, Mapping) and set(windows) == {"20", "30"},
        f"{name}: expected both 20- and 30-second windows",
    )
    _require(
        all(isinstance(value, Mapping) for value in windows.values()),
        f"{name}: invalid window record",
    )
    return windows


def _integer_or_none(value):
    return value is None or (type(value) is int and value >= 0)


def _income_targets(row):
    """Keep the frozen counter and event conventions distinct, including differences."""
    result = {}
    for n, window in _window_mapping(row, "income").items():
        status = window.get("status")
        _require(
            type(status) is str and status in _INCOME_STATUSES, "income: invalid window status"
        )
        for kind in ("creep", "neutral"):
            amount = window.get(kind)
            _require(
                isinstance(amount, Mapping) and {"counter", "event", "difference"} <= set(amount),
                "income: missing classified amount",
            )
            counter, event, difference = (amount[k] for k in ("counter", "event", "difference"))
            _require(
                _integer_or_none(counter) and _integer_or_none(event),
                "income: amounts must be nonnegative integers or None",
            )
            expected = counter - event if counter is not None and event is not None else None
            _require(
                (difference is None and expected is None)
                or (type(difference) is int and expected is not None and difference == expected),
                "income: counter/event difference mismatch",
            )
            if counter is not None:
                _require(event is not None, "income: observed counter lacks event total")
            if status == "complete":
                _require(counter is not None, "income: complete window lacks counter")
            if status in ("truncated", "missing_endpoint"):
                _require(counter is None, "income: unobserved endpoint has a counter target")
            if status == "truncated":
                _require(event is None, "income: truncated window has an event total")
            reason = None if counter is not None else status
            result[f"income_{kind}_{n}"] = counter, reason
        if status == "missing_counter":
            _require(
                any(window[k]["counter"] is None for k in ("creep", "neutral")),
                "income: missing-counter status without a missing counter",
            )
    return result


def death_windows(key, duration, deaths, life_states):
    """Project event-based risk in (t, t+n], retaining uncertain/incomplete targets.

    ``deaths`` contains already identity-checked real-hero DEATH event seconds.
    ``life_states`` maps game seconds to 0/1/2 or explicit None for this hero.
    State captures precede the first tick's updates: an event at s can appear as
    non-alive at s or s+1. If that evidence is outside the window, the target is
    unknown; no extra second is read or silently added to the risk horizon.
    """
    _require(type(key) is CaseKey, "risk: expected CaseKey")
    _require(not is_holdout(key.match), "risk: reserved holdout match")
    _require(type(duration) is int and duration >= 0, "risk: invalid match duration")
    _require(key.t <= duration, "risk: decision occurs after match duration")
    _require(isinstance(life_states, Mapping), "risk: expected life-state mapping")
    _require(
        all(
            type(sec) is int and (value is None or (type(value) is int and value in (0, 1, 2)))
            for sec, value in life_states.items()
        ),
        "risk: invalid life-state time or value",
    )
    try:
        events = list(deaths)
    except TypeError as error:
        raise ValueError("risk: expected an observed death-event sequence") from error
    _require(all(type(sec) is int for sec in events), "risk: death seconds must be integers")
    events.sort()
    windows = {}
    for n in HORIZONS:
        stop = key.t + n
        selected = [sec for sec in events if key.t < sec <= stop]
        states = {sec: life_states.get(sec) for sec in range(key.t, stop + 1)}
        observed = sum(value is not None for value in states.values())
        reason = None
        if stop > duration:
            reason = "truncated"
        elif observed != n + 1:
            reason = "missing_life_state"
        elif states[key.t] != 0:
            reason = "not_alive_at_decision"
        else:
            dead = {sec for sec, value in states.items() if value in (1, 2)}
            transitions = {sec for sec in dead if states.get(sec - 1) == 0}
            if any(not ({sec, sec + 1} & dead) for sec in selected) or any(
                not ({sec - 1, sec} & set(selected)) for sec in transitions
            ):
                reason = "event_state_conflict"
        windows[str(n)] = {
            "target": int(bool(selected)) if reason is None else None,
            "reason": reason,
            "death_seconds": selected,
            "observed_seconds": observed,
        }
    return {
        "match": key.match,
        "hero": key.hero,
        "t": key.t,
        "fold": fold_for(key.match),
        "windows": windows,
    }


def _risk_targets(row):
    result = {}
    for n, window in _window_mapping(row, "risk").items():
        _require(
            {"target", "reason", "death_seconds", "observed_seconds"} <= set(window),
            "risk: incomplete window diagnostics",
        )
        target, reason = window["target"], window["reason"]
        events, observed = window["death_seconds"], window["observed_seconds"]
        _require(
            isinstance(events, (list, tuple))
            and all(type(s) is int and row["t"] < s <= row["t"] + int(n) for s in events)
            and list(events) == sorted(events),
            "risk: invalid window death seconds",
        )
        _require(type(observed) is int and 0 <= observed <= int(n) + 1, "risk: invalid coverage")
        if target is None:
            _require(
                type(reason) is str and reason in _RISK_REASONS,
                "risk: unknown target requires an explicit reason",
            )
        else:
            _require(
                type(target) is int
                and target in (0, 1)
                and target == int(bool(events))
                and reason is None
                and observed == int(n) + 1,
                "risk: target contradicts events, reason or coverage",
            )
        result[f"risk_death_{n}"] = target, reason
    return result


def build_examples(source_rows, route_rows, income_rows, risk_rows):
    """Return ``(examples_by_task, coverage)`` with all source cases in every task.

    Unknown route masks only behavior and conditional-income targets. Outcome
    fields on the old source rows never determine eligibility or features.
    """
    indexed = {
        name: _index(rows, name)
        for name, rows in (
            ("source", source_rows),
            ("route", route_rows),
            ("income", income_rows),
            ("risk", risk_rows),
        )
    }
    source = indexed["source"]
    _require(bool(source), "source: empty opportunity population")
    for name, rows in indexed.items():
        missing, extra = set(source) - set(rows), set(rows) - set(source)
        _require(
            not missing and not extra,
            f"{name}: population mismatch; missing={len(missing)}, extra={len(extra)}",
        )
    examples = {name: [] for name in TASK_NAMES}
    reasons = {name: Counter() for name in TASK_NAMES}
    actions = Counter()
    for key in sorted(source, key=lambda k: (k.match, k.hero, k.t)):
        row = source[key]
        action = indexed["route"][key].get("action")
        _require(action in (*ACTIONS, "unknown"), "route: invalid action")
        _require(
            indexed["income"][key].get("action") == action, "income: action differs from route"
        )
        actions[action] += 1
        _require(
            isinstance(row.get("static"), (list, tuple))
            and isinstance(row.get("sequence"), (list, tuple))
            and all(isinstance(frame, (list, tuple)) for frame in row["sequence"]),
            "source: invalid historical feature arrays",
        )
        try:
            static = tuple(row["static"])
            sequence = tuple(tuple(frame) for frame in row["sequence"])
        except (KeyError, TypeError) as error:
            raise ValueError("source: invalid historical feature arrays") from error
        _require(
            len(static) == 7 and static[0] == key.t, "source: feature time differs from identity"
        )
        values = {
            "behavior_route": (int(action == ACTIONS[1]), None)
            if action in ACTIONS
            else (None, "unknown_action"),
            **_income_targets(indexed["income"][key]),
            **_risk_targets(indexed["risk"][key]),
        }
        for name in TASK_NAMES:
            task = task_spec(name)
            target, reason = values[name]
            if task.condition_on_action and action not in ACTIONS:
                target, reason = None, "unknown_action"
            example = Example(
                key=key,
                fold=row["fold"],
                static=static,
                sequence=sequence,
                target=target,
                action=action if task.condition_on_action else None,
            )
            validate_example(example, task)
            examples[name].append(example)
            if target is None:
                reasons[name][reason] += 1
    coverage = {
        "opportunities": len(source),
        "matches": len({key.match for key in source}),
        "actions": dict(sorted(actions.items())),
        "income_window_statuses": {
            str(n): dict(
                sorted(
                    Counter(
                        row["windows"][str(n)]["status"] for row in indexed["income"].values()
                    ).items()
                )
            )
            for n in HORIZONS
        },
        "tasks": {},
    }
    for name, rows in examples.items():
        eligible = [row for row in rows if row.target is not None]
        coverage["tasks"][name] = {
            "rows": len(rows),
            "eligible": len(eligible),
            "missing": len(rows) - len(eligible),
            "eligible_matches": len({row.key.match for row in eligible}),
            "missing_reasons": dict(sorted(reasons[name].items())),
            "folds": {
                str(fold): {
                    "rows": sum(row.fold == fold for row in rows),
                    "eligible": sum(row.fold == fold for row in eligible),
                }
                for fold in range(5)
            },
        }
    return examples, coverage
