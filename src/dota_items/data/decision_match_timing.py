"""A second, deliberately optimistic hypothesis for the six public exercises.

Inputs end at the observation. Durations and margins are integer tenths, rounded
up per leg for display and comparison. No pathfinding, fitted values or rewards.
"""

from math import isqrt

from dota_items.contracts.decision_match import PRIMARY, Start

from .decision_match_state import validate


def _squared(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


def _travel(a, b, speed, reach=0):
    if a is None or b is None or reach is None:
        return None
    squared = 100 * _squared(a, b)
    # ceil(10 * euclidean distance), without rounding across a deadline.
    length = isqrt(squared)
    remaining = length + int(length * length < squared) - 10 * reach
    if remaining <= 0:
        return 0
    return (remaining + speed - 1) // speed if speed else None


def _path(via, legs, budget, wait, **checks):
    total = None if None in legs else sum(legs)
    flags = checks.values()
    margin = None if budget is None or total is None else budget - total - 10 * wait
    # A definite exclusion is decisive. Keep any other missing evidence
    # unknown in the trace, even when the known trip is already too long.
    if False in flags or (margin is not None and margin < 0):
        status = "no"
    elif None in flags or margin is None:
        status = "unknown"
    else:
        status = "yes"
    return dict(via=via, legs=legs, checks=checks, duration=total, margin=margin, status=status)


def timing(start: Start, state: dict, *, wait: int = 0) -> dict:
    """Compare current estimates with the registered question, including a what-if delay."""
    validate(start, state)
    topic = start.topic
    goal, span = PRIMARY[topic]
    if type(wait) is not int or not 0 <= wait <= span:
        raise ValueError("Unsupported simulated delay")
    if state["status"] != "alive":
        return dict(goal=goal, span=span, wait=wait, budget=None, paths=[], prediction="unknown")

    xy, sites, speed = state["xy"], state["sites"], state["speed"]
    ends = [span]
    if topic in ("wave", "exit"):
        ends.append(state["wave_eta"])
    elif topic == "support":
        ends.extend((state["ally_eta"], state["objective_eta"]))
    budget = None if None in ends else min(ends) * 10
    paths = []

    def add(via, *legs, **checks):
        paths.append(_path(via, list(legs), budget, wait, **checks))

    lanes = [
        u
        for u in state["units"]
        if u["kind"] == "lane"
        and u["team"] == 5 - start.player.observer_team
        and u["batch"] is not None
        and u["batch"] == state["batch"]
    ]
    if topic in ("opening", "wave"):
        checks = {"visible_wave": True if lanes else None}
        if topic == "wave":
            checks["in_window"] = None if ends[-1] is None else ends[-1] <= span
        add("front", _travel(xy, sites["front"], speed), **checks)
    elif topic == "hit":
        target = next((u for u in lanes if u["entity"] == state["target"]), None)
        add(
            "approach",
            _travel(xy, target["xy"] if target else None, speed, state["attack_range"]),
            low=target["hp"] <= 90 if target else None,
            ready=state["ready"],
        )
    elif topic == "exit":
        seen = any(
            u["kind"] == "neutral" and _squared(u["xy"], sites["camp"]) <= 180**2
            for u in state["units"]
        )
        add(
            "camp",
            _travel(xy, sites["camp"], speed),
            _travel(sites["camp"], sites["lane"], speed),
            visible_camp=True if seen else None,
            in_window=None if ends[-1] is None else ends[-1] <= span,
        )
    elif topic == "support":
        add("walk", _travel(xy, sites["support"], speed))
        add(
            "teleport",
            None if state["tp_min"] is None else state["tp_min"] * 10,
            available=state["tp"],
            landing=state["landing"],
        )
    else:
        add("retreat", _travel(xy, sites["retreat"], speed), route=state["route"])

    statuses = {p["status"] for p in paths}
    prediction = "yes" if "yes" in statuses else "unknown" if "unknown" in statuses else "no"
    return dict(goal=goal, span=span, wait=wait, budget=budget, paths=paths, prediction=prediction)
