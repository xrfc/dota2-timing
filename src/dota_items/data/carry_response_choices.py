"""Make a provisional choice from the visible pause. Audit the observed route separately."""

from .carry_macro import RESPONSE
from .carry_response_route import EARLY

CLOCKS = (6, 12, RESPONSE)


def _objectives(goals):
    """Separate a threatened destination, a competing task and unrelated distant pressure."""
    kinds = set()
    for g in goals:
        loss = g["pressure"] == "losing_hp"
        if not loss and g["pressure"] != "nearby":
            continue
        if g["near_fight"]:
            if loss:
                kinds.add({"own": "defend", "opposing": "push", "boss": "boss"}[g["side"]])
            elif g["heroes"] or g["creeps"]:
                kinds.add("contact_" + g["side"])
        elif loss:
            kinds.add(("local_" if g["near_actor"] else "other_") + g["side"])
    return sorted(kinds)


def _waits(trip, age):
    """Largest tested pause fitting each common clock, not survival time or a safe delay."""
    result = []
    for deadline in CLOCKS:

        def fits(field, end=deadline):
            return max(
                (
                    d["wait"]
                    for d in trip["delays"]
                    if d[field] is not None and age + d[field] <= end
                ),
                default=None,
            )

        result.append(dict(clock=deadline, normal=fits("arrival"), stress=fits("stress")))
    return result


def _direction(view, goals, limit, slack):
    actor = view["actor"]
    if actor is None:
        return "unlocated"
    travel = view["travel"]
    trip = travel["trip"]
    if trip["via"] == "here":
        return "on_site"
    if travel["recent_scroll"] is not None:
        return "in_transit"
    if trip["eta"] is None:
        return "unknown"
    if actor["hp"] is None or actor["hp"] <= 35 or actor["threats"] >= 2:
        return "self_risk"
    if trip["eta"] > limit:
        return "far"
    if any(goal.startswith("local_") for goal in goals):
        return "competing"
    pressure = view["ally"]["severity"]
    if pressure == "high" or "defend" in goals or "boss" in goals:
        return "support"
    if not slack or pressure == "raised" or "contact_own" in goals or "push" in goals:
        return "tight"
    if pressure == "partial" or actor["threats"] or actor["last_seen_age"] is not None:
        return "recheck"
    return "brief" if actor["near_line"] else "approach"


def choose(view, signal_time):
    """Only inputs available at the start of this second, including the clock origin."""
    age = view["at"] - signal_time
    if not 0 <= age < RESPONSE:
        raise ValueError("Response decision outside the initial window")
    limit = RESPONSE - age
    goals = _objectives(view["objectives"])
    travel = view["travel"]
    waits = _waits(travel["trip"], age) if travel else []
    slack = waits[-1]["stress"] if waits else None
    return dict(
        remaining=limit, goals=goals, waits=waits, direction=_direction(view, goals, limit, slack)
    )


def assess(alert, contact, actual, changes):
    """A reason for reviewing a decision, never an outcome-derived optimal action."""
    basis = contact or alert
    direction = basis["choice"]["direction"]
    observed = actual["motion"]
    paid = actual["line"]["evidence"] == "struck"
    arrived = observed["fixed"] is not None or observed["moving"] is not None
    progress = observed["progress"]
    early = progress is not None and progress <= alert["at"] + EARLY
    during = actual["during"]
    processing = actual["until_hit"] or during
    cost = processing["difference"] if processing and processing["continuous"] else None
    if direction in ("unlocated", "on_site"):
        return "excluded"
    if direction in ("unknown", "in_transit", "self_risk"):
        return "uncertain"
    if not arrived and (observed["state"] != "complete" or actual["line"]["lost"] is not None):
        return "incomplete"
    if direction == "far":
        initial = alert["choice"]["direction"]
        if initial in ("support", "tight"):
            return "window_closed"
        if initial == "competing":
            return "trade"
        return "far"
    if direction == "competing":
        return "trade"
    if actual["pattern"] in ("ally_met", "met_during_farm"):
        return "met"
    if direction == "recheck":
        return "uncertain"
    if paid:
        if cost is None:
            return "uncertain"
        if changes:
            if changes[0]["direction"] == "interrupted":
                return "uncertain"
            if not changes[0]["later_hits"]:
                return "recheck_release"
            if cost >= 2:
                return "review_farm"
            return "mixed"
        if cost >= 2 and direction in ("support", "tight"):
            return "review_farm"
        if direction == "brief":
            slack = basis["choice"]["waits"][-1]["stress"]
            if cost > slack:
                return "review_budget"
            return "fits_brief" if arrived else "brief_only"
        return "mixed"
    if actual["pattern"] == "jump_entry" and any(
        c["at"] <= alert["at"] + EARLY and 0 < progress - c["at"] <= 10
        for c in actual["line"]["casts"]
    ):
        return "early_cast"
    if arrived and early:
        return "fits_early"
    if direction in ("support", "tight"):
        return "review_path"
    return "unresolved"
