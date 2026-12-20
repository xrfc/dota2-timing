"""Compare three commitments on the same frozen scene, with an explicit abstention."""

from itertools import product

from .carry_defense_teleport import timing
from .carry_relay_choice import _walk
from .carry_response_mobility import CHANNELS, DELAYS, DETOUR

COVER = ("moving", "present", "none")
DEFAULT = (max(CHANNELS), 0, False, COVER[0])


def backup(view, old, detour=False, cover="moving"):
    """A replacement needs its own independent approach. Never assume another TP."""
    for peer in view["allies"]:
        if peer["label"] == old or not peer["ready"] or cover == "none":
            continue
        if peer["state"] == "approaching" and (
            cover != "moving"
            or view["pressure"]["falling"]
            or _walk(peer, DETOUR if detour else 1) > view["wave"]["eta"]
        ):
            continue
        return peer
    return None


def _best(view, channel, delay, detour):
    candidates = []
    for a in view["anchors"]:
        if a["blocks"]:
            continue
        clock = timing(a, view["wave"]["eta"], channel, delay, detour)
        candidates.append((clock["time"], not a["goal"], a["label"], clock["spare"]))
    if not candidates:
        return None
    duration, indirect, label, spare = min(candidates)
    return dict(via=label, time=duration, spare=spare, goal=not indirect)


def _tp(view, channel, delay, detour):
    hero, p = view["actor"], view["pressure"]
    best = _best(view, channel, delay, detour)
    if view["kit"]["recent"] is not None:
        return best, "pending"
    if hero["warnings"] or hero["risks"]:
        return best, "start"
    if not view["kit"]["ready"]:
        return best, "scroll"
    if not best:
        return None, "unsafe"
    if best["spare"] >= 0:
        return best, "before"
    # There is no predicted tower-death timer. Only a *present* siege justifies
    # a separate relief question, with an immediate, faster direct response.
    if (
        not delay
        and best["goal"]
        and p["inside"]
        and p["falling"]
        and not p["guards"]
        and best["time"] < view["direct"]["walk"]
    ):
        return best, "relief"
    return best, "late"


def _local(view):
    if view["push"] and view["push"]["available"]:
        return "trade"
    if view["farm"]["available"]:
        return "farm"
    return None


def _decide(view, tp, ally, local):
    hero, p = view["actor"], view["pressure"]
    if tp == "pending":
        return "hold", "pending"
    if tp == "start":
        if hero["risks"] or set(hero["warnings"]) & {"low", "hit", "burst", "fire"}:
            return "leave", "danger"
        return "hold", "state"
    if p["other"]:
        return "help", "local" if p["local"] else "multiple"
    if p["front"]:
        return "help", "contested"
    if view["failure"] in ("missing", "unconfirmed"):
        return "hold", "missing"
    if ally:
        return "cover", "moving" if ally["state"] == "approaching" else "present"
    if p["hp"] is None or p["loss"] is None:
        return "hold", "history"
    urgent = p["falling"] or p["guards"]
    if urgent:
        if tp == "relief":
            return "tp", "relief"
        if tp == "before":
            if local == "trade":
                return "tp", "protect"
            return "tp", "falling" if p["falling"] else "threat"
        # Keep an established push only with its own evidence. Signal for help too.
        if local == "trade":
            return "trade", "exchange"
        return "help", tp
    if local == "trade":
        return "trade", "pressure"
    if local == "farm" and view["farm"]["active"]:
        return "farm", "engaged"
    if p["low"]:
        if tp == "before":
            return "tp", "low"
        return "help", tp
    if local == "farm":
        return "farm", "visible"
    if tp == "before":
        return "tp", "uncovered"
    return "hold", "recheck"


def decide(view, old, channel=DEFAULT[0], delay=0, detour=False, cover="moving"):
    if (
        channel not in CHANNELS
        or delay not in DELAYS
        or type(detour) is not bool
        or cover not in COVER
    ):
        raise ValueError("Unknown defense assumption")
    ally = backup(view, old, detour, cover)
    best, tp = _tp(view, channel, delay, detour)
    local = _local(view)
    call, reason = _decide(view, tp, ally, local)
    return dict(
        call=call, reason=reason, tp=tp, best=best, local=local, ally=ally and ally["label"]
    )


def key(channel, delay, detour, cover):
    return f"{channel}/{delay}/{int(detour)}/{cover}"


def compare(view, old):
    # Keep each distinct answer once. The page selects a precomputed result rather
    # than reimplementing any of the evidence or priority rules in JavaScript.
    answers = []
    trials = {}
    for args in product(CHANNELS, DELAYS, (False, True), COVER):
        result = decide(view, old, *args)
        if result not in answers:
            answers.append(result)
        trials[key(*args)] = answers.index(result)
    return dict(**answers[trials[key(*DEFAULT)]], choices=answers, trials=trials)
