"""Compare pressure and time to the next resource, without a monetary counterfactual."""

from .carry_exit_actions import FARM_REACH
from .carry_response_context import LOOK
from .carry_response_mobility import DELAYS

PRIORITIES = ("balanced", "map", "farm")
ROUTES = ("tower", "creep", "neutral")


def _fresh(age):
    return age is not None and age <= LOOK


def _stop(v):
    if v["danger"] == "missing":
        return "hold", "missing"
    if v["danger"]:
        return "retreat", v["danger"]
    if v["controlled"]:
        return "hold", "control"
    if v["exposed"]:
        return "retreat", "uncovered"
    if v["foes"]:
        return "hold", "nearby"
    if _fresh(v["fog"]):
        return "hold", "fog"
    return None


def _obstacles(v, kind, r):
    if not r:
        return ["unseen"]
    why = []
    if kind == "tower":
        if r["eta"] is None:
            why.append("no_wave")
        elif r["eta"] and r["walk"] is None:
            why.append("no_speed")
        if not (r["teammates"] or v["friends"]):
            why.append("alone")
    elif r["distance"] > FARM_REACH:
        why.append("far")
    if r["threats"]:
        why.append("guarded")
    if _fresh(r["fog"]):
        why.append("lost")
    if r["crossing"]:
        why.append("crossing")
    if r["return_foes"] or r["return_tower"] or _fresh(r["return_fog"]):
        why.append("return")
    return why


def _cost(v, key):
    r = v["options"][key]
    why = _obstacles(v, key, r)
    # Reaching a place, waiting for a wave and actually clearing it are distinct clocks.
    walk = r["walk"] if r else None
    ready, wait = walk, None
    if key == "tower":
        eta = r["eta"] if r else None
        if eta is None or walk is None:
            ready = None
            wait = 0 if eta == 0 else None
        else:
            # Hold outside the danger zone. Enter only after the wave would be
            # present, then account for the rest of the walk to the common radius.
            ready = walk if not eta else max(walk, round(eta + r["inside"], 1))
            wait = round(ready - walk, 1)
    extra = None
    wild = v["options"]["neutral"]
    if key != "neutral" and wild and wild["walk"] is not None and ready is not None:
        if r["via"] is not None:
            extra = max(0, round(ready + r["via"] - wild["walk"], 1))
    return dict(block=why, ready=ready, wait=wait, extra=extra)


def _farm(v, costs):
    choices = [k for k in ("creep", "neutral") if not costs[k]["block"]]
    if not choices:
        return None
    if len(choices) == 1:
        return choices[0], "only"
    # Time to the same radius. An equal time favours the expiring lane opportunity.
    a, b = (costs[k]["ready"] for k in choices)
    if None in (a, b):
        a, b = (v["options"][k]["distance"] for k in choices)
        return ("creep" if a <= b else "neutral"), "closer" if a != b else "tie"
    return ("creep" if a <= b else "neutral"), "sooner" if a != b else "tie"


def _available(v, costs, budget):
    if stop := _stop(v):
        return [], stop
    options = [k for k in ROUTES if not costs[k]["block"]]
    if v["defend"]:
        if "creep" in options and v["options"]["creep"]["relief"]:
            return ["creep"], ("creep", "defend_wave")
        return [], ("defend", "check_defense")

    if "tower" in options:
        if costs["tower"]["wait"] > budget:
            options.remove("tower")
            if not options:
                return [], ("hold", "too_long")
        elif v["distant"] and not v["options"]["tower"]["wave"]:
            options.remove("tower")
            farm = _farm(v, costs)
            return options, (farm[0] if farm else "hold", "other_tower")
    return options, None


def _select(v, costs, priority, options):
    farm = _farm(v, costs)
    if "tower" not in options:
        if not farm and costs["tower"]["block"] == ["return"]:
            return "hold", "check_return"
        return farm or ("hold", "none")
    tower = v["options"]["tower"]
    push = costs["tower"]
    if priority == "farm" and farm:
        return farm
    if tower["wave"]:
        if v["pushing"]:
            return "tower", "continue"
        if tower["loss"] is not None and tower["loss"] > 0:
            return "tower", "pressure"
    if priority == "balanced" and farm:
        soon = costs[farm[0]]["ready"]
        if push["ready"] is not None and soon is not None:
            if soon < push["ready"]:
                return farm[0], "before_push"
        elif tower["distance"] > v["options"][farm[0]]["distance"]:
            return farm[0], "closer"
    if tower["wave"]:
        return "tower", "present"
    return "tower", "wait" if push["wait"] else "converge"


def _one_second(v, costs, key, priority, budget):
    """Change one clock by one sample. This is not a confidence interval."""
    if key not in ROUTES or not costs[key]["ready"]:
        return None
    candidate = v["options"][key]
    if key == "tower" and candidate["eta"]:
        subject = "wave"
        delayed = dict(candidate, eta=round(candidate["eta"] + 1, 1))
        v = dict(v, options=dict(v["options"], tower=delayed))
    else:
        subject = "walk"
        delayed = dict(candidate, walk=round(candidate["walk"] + 1, 1))
        v = dict(v, options={**v["options"], key: delayed})
    trial = {**costs, key: _cost(v, key)}
    options, fixed = _available(v, trial, budget)
    call, _ = fixed or _select(v, trial, priority, options)
    return dict(subject=subject, call=call)


def compare(v):
    """Keep all three costs even when safety or defense takes precedence."""
    costs = {k: _cost(v, k) for k in ROUTES}
    variants = {}
    allowed = {}
    for n in DELAYS:
        allowed[str(n)], fixed = _available(v, costs, n)
        variants[str(n)] = {}
        for priority in PRIORITIES:
            call, reason = fixed or _select(v, costs, priority, allowed[str(n)])
            variants[str(n)][priority] = dict(
                call=call, reason=reason, late=_one_second(v, costs, call, priority, n)
            )
    return dict(
        **variants[str(LOOK)]["balanced"],
        costs=costs,
        variants=variants,
        allowed=allowed,
        available=allowed[str(LOOK)],
    )
