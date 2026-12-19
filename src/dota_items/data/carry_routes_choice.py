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
            ready = max(eta, walk)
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


def _select(v, costs, priority, budget):
    if stop := _stop(v):
        return stop
    lane = v["options"]["creep"]
    if v["defend"]:
        if not costs["creep"]["block"] and lane["relief"]:
            return "creep", "defend_wave"
        return "defend", "check_defense"

    tower = v["options"]["tower"]
    push = costs["tower"]
    farm = _farm(v, costs)
    if push["block"] or push["wait"] > budget:
        if farm:
            return farm
        return "hold", "too_long" if not push["block"] else "none"

    if v["distant"] and not tower["wave"]:
        return ("hold", "other_tower") if not farm else (farm[0], "other_tower")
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


def compare(v):
    """Keep all three costs even when safety or defense takes precedence."""
    costs = {k: _cost(v, k) for k in ROUTES}
    variants = {}
    for n in DELAYS:
        variants[str(n)] = {}
        for priority in PRIORITIES:
            call, reason = _select(v, costs, priority, n)
            variants[str(n)][priority] = dict(call=call, reason=reason)
    return dict(**variants[str(LOOK)]["balanced"], costs=costs, variants=variants)
