"""Compare a detour, an immediate return and a covered far-side farm on one clock."""

from math import ceil

from .carry_response_context import LOOK
from .carry_response_mobility import DETOUR

ROUTES = ("camp", "back", "split")
STAYS = tuple(range(0, 13, 2))
DEFAULT = LOOK
SCALES = (1, DETOUR)


def _walk(leg, factor):
    value = leg and leg["walk"]
    return None if value is None else ceil(round(10 * value * factor, 6)) / 10


def _minus(eta, *costs):
    return None if eta is None or None in costs else round(eta - sum(costs), 1)


def clocks(view, factor=1):
    wave = view["wave"]
    eta = wave and wave["eta"]
    direct = _walk(view["direct"], factor)
    start = _walk(view["camp"], factor)
    finish = _walk(view["onward"], factor)
    return dict(
        direct=direct,
        out=start,
        via=finish,
        leave=_minus(eta, direct),
        room=_minus(eta, start, finish),
    )


def _unsafe(r):
    if not r:
        return ["no_resource"]
    why = ([] if r["near"] else ["far"]) + r["risks"]
    if r["back"] is None:
        why.append("exit_unknown")
    elif r["back"]:
        why.append("exit")
    if r["walk"] is None:
        why.append("speed")
    return why


def _receiver(view, factor, strict):
    for r in view["allies"]:
        if not r["ready"]:
            continue
        if r["state"] == "approaching":
            if strict or _walk(r, factor) > view["wave"]["eta"]:
                continue
        return r
    return None


def _blocked(view, costs, stay, ally):
    wave, trip = view["wave"], view["direct"]
    back = trip["risks"].copy() if trip else ["no_wave"]
    if trip and trip["walk"] is None:
        back.append("speed")
    camp = _unsafe(view["camp"])
    if view["started"] is not None and not view["camp"]:
        camp = ["taken"]
    if not wave:
        camp.append("no_wave")
    elif wave["eta"] is None:
        camp.append("no_clock")
    elif wave["eta"] == 0 or trip["already"]:
        camp.append("arrived")
    elif costs["room"] is None:
        if view["camp"] and "speed" not in camp:
            camp.append("speed")
    elif costs["room"] <= stay:
        camp.append("no_slack")
    if view["onward"] and view["onward"]["risks"]:
        camp.append("via")
    split = []
    if not wave:
        split.append("no_wave")
    elif not view["across"]:
        split.append("side")
    else:
        split.extend(_unsafe(view["stay"]))
    if not ally:
        split.append("no_ally")
    return dict(camp=camp, back=back, split=split)


def _decide(view, costs, blocked, ally, factor):
    me, p = view["actor"], view["pressure"]
    if me["warnings"] or me["risks"]:
        danger = (me["warnings"] or me["risks"])[0]
        return ("hold" if danger in ("life_unknown", "control", "fog") else "leave"), danger, []
    if p["local"]:
        return "defend", "local", []
    wave = view["wave"]
    if not wave:
        if p["other"]:
            return "defend", "other", []
        if not _unsafe(view["camp"]):
            return "watch", "visible_camp", []
        return "watch", "no_wave", []
    if p["guards"]:
        return "help", "guards", []
    tower = wave["tower"]
    falling = bool(tower and (tower["loss"] or 0) > 0)
    if p["other"] and not falling:
        return "defend", "other", []
    if p["other"] and falling:
        return "help", "multiple", []
    if falling:
        blocked["camp"].append("falling")
        if ally and ally["state"] == "approaching":
            blocked["split"].append("not_yet")
    available = [k for k in ROUTES if not blocked[k]]
    if "split" in available:
        if p["push"]:
            return "split", "push", available
        return "split", "handoff" if ally["state"] == "approaching" else "covered", available
    if ally and ally["state"] != "approaching" and not falling and not view["direct"]["already"]:
        return "watch", "avoid_double", []
    if "camp" in available:
        return "camp", "finish" if view["started"] is not None else "spare", available
    if "back" not in available:
        return "help", "blocked", []
    if view["direct"]["already"]:
        return "back", "contact", available
    if falling:
        return "back", "falling", available
    if ally and ally["state"] == "approaching" and costs["leave"] > _walk(ally, factor):
        return "watch", "check_arrival", []
    if wave["eta"] == 0:
        return "back", "now", available
    if wave["eta"] is None:
        return "watch", "no_clock", []
    if costs["leave"] < 0:
        return "back", "late", available
    if view["started"] is not None:
        return "back", "after_camp", available
    if "no_slack" in blocked["camp"]:
        return "back", "tight", available
    if "via" in blocked["camp"]:
        return "back", "cut_off", available
    return "back", "available", available


def decide(view, stay=DEFAULT, *, factor=1, strict=False):
    """Only additional dwell from this instant. Fixed alternative, no inferred farming rate."""
    if stay not in STAYS or factor not in SCALES or type(strict) is not bool:
        raise ValueError("Unknown travel assumption")
    costs = clocks(view, factor)
    ally = _receiver(view, factor, strict)
    blocked = _blocked(view, costs, stay, ally)
    choice, reason, available = _decide(view, costs, blocked, ally, factor)
    fallback = None
    if ally and choice in ("split", "watch"):
        # Keep the tower, support and threat evidence. Withdraw only the coverage assumption.
        alone = _blocked(view, costs, stay, None)
        plan, why, _ = _decide(view, costs, alone, None, factor)
        fallback = dict(call=plan, reason=why)
    return dict(
        call=choice,
        reason=reason,
        available=available,
        ally=ally and ally["label"],
        blocks=blocked,
        fallback=fallback,
    )


def compare(view):
    default = decide(view)
    trials = {}
    for factor in SCALES:
        for strict in (False, True):
            for n in STAYS:
                key = f"{n}/{factor}/{int(strict)}"
                trials[key] = decide(view, n, factor=factor, strict=strict)
    return dict(**default, clocks={str(f): clocks(view, f) for f in SCALES}, trials=trials)
