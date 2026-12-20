"""Retrospective triage of *observed* task switches before the next paid action."""

from math import dist

from .carry_exit_actions import LOW_HP
from .carry_exit_window import QUIET
from .carry_journey_map import AREA
from .carry_pace_activity import SCALES, WALK, budget
from .carry_pace_clock import proven
from .whole_wave_review import ACCESS


def exclusions(tr, span, ledger, rows, states):
    """Keep every interval. Never turn an unclosed or unmatched account into zero income."""
    left, right = span["left"], span["right"]
    if left is None or right is None:
        return ["edge"]
    if not span["elapsed"]:
        return ["same_second"]
    reasons = []
    before = ledger["batches"][left]
    if tr.obs.deaths.get((tr.name, before["at"])):
        reasons.append("life")
    if not before["secure"]:
        reasons.append("left" if before["farm"] else "other")
    if span["closing"] != "new":
        reasons.append(span["closing"])
    if any(states[t] != "balanced" for t in range(before["at"], span["end"])):
        reasons.append("balance")
    for r in rows:
        if r["death"] or r["status"] in ("dead", "dying") or r["cut"] == "life":
            reasons.append("life")
        if (r["view"] is None and r["status"] not in ("dead", "dying")) or r["cut"] in (
            "identity",
            "gap",
        ):
            reasons.append("gap")
        if r["cut"] == "jump" and "landed" not in r["marks"]:
            reasons.append("jump")
    return list(dict.fromkeys(reasons))


def _jobs(chunk):
    """Evidence in a single spell without a local resource hit. No double-counted seconds."""
    jobs = {}
    defended = any("landed" in r["marks"] for r in chunk)
    joined = next((r["at"] for r in chunk if "joined" in r["marks"]), None)
    fight = joined is not None and any(
        joined <= r["at"] <= joined + QUIET and (r["outgoing"] or r["incoming"]) for r in chunk
    )
    for r in chunk:
        act = r["primary"]
        code = None
        if act == "battle":
            code = "fight" if r["outgoing"] else "attacked"
        elif act == "support" and fight and r["at"] <= joined:
            code = "support"
        elif act == "tower" and "near_tower" in r["marks"]:
            code = "tower"
        elif act in ("tp", "return") and defended:
            code = "tp"
        elif act == "refill":
            code = "refill"
        if code:
            jobs.setdefault(code, []).append(r["at"])
    return jobs


def _pivot(chunk, jobs, start):
    """Pick a place to rewind, not the latest suggestion anywhere in the interval."""
    focus = next(k for k, times in jobs.items() if start in times)
    steps = [r for r in chunk if r["at"] <= start]
    if focus == "tp":
        key = "defense"
    elif focus == "support":
        key = "support"
    elif focus in ("fight", "attacked"):
        key = "exit"
    elif focus == "tower":
        key = "route"
    else:
        key = None
    # Never borrow a prompt from before this interval, an already completed
    # spell, or a different stage in the same second.
    for r in reversed(steps):
        for p in r["pauses"]:
            if p["stage"] != key:
                continue
            if key == "defense" and "cast" not in r["marks"]:
                continue
            if key == "exit" and r["at"] != start:
                continue
            return dict(at=r["at"], stage=key, kind=focus)
    return dict(at=start, stage=None, kind=focus)


def _readiness(r, kind, threshold):
    """Post-hoc only. A conflicting instruction, pressure or movement overrides proximity."""
    view = r["view"]
    if not view or r["step"] is None or view["hp"] is None:
        return "unknown"
    if view["hp"] <= LOW_HP or view["foes"] or view["fog"] or r["local"]:
        return "pressure"
    if r["actions"] or r["base"] or "transfer" in r["marks"]:
        return "busy"
    if r["step"] >= threshold:
        return "moving"
    if not r["pauses"]:
        return "unknown"
    for p in r["pauses"]:
        if p["stage"] == "route" and p["call"] == kind:
            continue
        if p["stage"] == "exit" and p["call"] == "farm" and kind in p["resources"]:
            continue
        return "different"
    return "recheck"


def _return_leg(tr, chunk, last, resumed):
    """Ask where re-entry deserves another look, without pricing a missed last hit.

    Follow the same nearby resource backwards through the end of the recovery.
    Never label the first glimpse an available attack or extrapolate over a gap.
    """
    at = resumed["at"]
    if len(resumed["work"]) != 1 or last + 1 >= at:
        return None
    (kind,) = resumed["work"]
    common = set(tr.views[at].resources[kind])
    tail = []
    for r in reversed(chunk):
        t = r["at"]
        if t <= last or not tr.continuous(t, at):
            break
        common.intersection_update(tr.views[t].resources[kind])
        if not common:
            break
        tail.append(r)
    if not tail:
        return None
    tail.reverse()
    states = [_readiness(r, kind, WALK) for r in tail]

    # Only the *immediately preceding*, unbroken suffix can be compared to the hit.
    def consecutive(scale):
        start = at
        for r in reversed(tail):
            if _readiness(r, kind, scale) != "recheck":
                break
            start = r["at"]
        return at - start

    return dict(
        kind=kind,
        since=tail[0]["at"],
        states=states,
        recheck=consecutive(WALK),
        scales={str(k): consecutive(k) for k in SCALES},
    )


def _block(tr, chunk, anchor, paid):
    resumed = anchor["at"]
    jobs = _jobs(chunk)
    if not jobs:
        return None
    stamps = sorted(t for stamps in jobs.values() for t in stamps)
    first, last = stamps[0], stamps[-1]
    # Quiet requires five completed seconds of evidence. It is not dead time
    # that may be mechanically deducted from the return leg.
    return dict(
        start=first,
        pressure_only=set(jobs) == {"attacked"},
        last=last,
        seconds=len(stamps),
        jobs=jobs,
        pivot=_pivot(chunk, jobs, first),
        resume=resumed,
        resource=_return_leg(tr, chunk, last, anchor),
        after=paid - resumed,
        until=resumed - first,
        recovery=budget([r for r in chunk if r["at"] > last]),
        during=budget([r for r in chunk if r["at"] >= first]),
    )


def _split(rows, blocks, closing):
    """Reconcile the useful sub-clocks against exactly the same (left, right] seconds.

    A paid hit can be simultaneous with a battle or a tower hit. A new local hit
    always ends the interruption. The tail is payment latency, not time lost.
    """
    # The first anchor in a tied batch is enough to end the search for a switch.
    # Later hits may still occur: the remaining clock is deliberately descriptive.
    groups = {}
    for b in blocks:
        for t in range(b["start"], b["resume"]):
            if t in groups:
                raise ValueError("Double-charged recovery")
            groups[t] = "returning" if t > b["last"] else "between"
        for times in b["jobs"].values():
            for t in times:
                if groups[t] != "between":
                    raise ValueError("Double-charged task")
                groups[t] = "pressure" if b["pressure_only"] else "task"
    parts = {}
    for r in rows:
        t = r["at"]
        if t > closing:
            key = "tail"
        elif r["work"]:
            if t in groups:
                raise ValueError("Charged a job during a resource hit")
            key = "work"
        else:
            key = groups.get(t, "before")
        parts.setdefault(key, []).append(r)
    return {name: budget(chunk) for name, chunk in parts.items()}


def _loop(tr, before, finish, rows):
    """Movement out of an area and back. Never imply that a direct path was available."""
    if (
        not tr.continuous(before, finish)
        or dist(tr.point(before), tr.point(finish)) > ACCESS
        or any(r["actions"] or r["local"] or r["base"] for r in rows)
    ):
        return None
    far, when = max(
        ((dist(tr.point(before), tr.point(r["at"])), r["at"]) for r in rows), default=(0, None)
    )
    return dict(turn=when, distance=round(far)) if far > AREA else None


def examine(tr, span, ledger, rows, states):
    """Only use work preceding a qualified hit for the *right* payment.

    Multiple projects between two payments can be separated by an unpaid hit.
    A mixed second is still a work second and ends the preceding spell.
    """
    reasons = exclusions(tr, span, ledger, rows, states)
    if reasons:
        status = (
            "edge"
            if "edge" in reasons
            else "same"
            if "same_second" in reasons
            else "broken"
            if set(reasons) & {"life", "gap", "jump"}
            else "other"
            if "other" in reasons
            else "unproven"
        )
        return dict(
            status=status, reasons=reasons, blocks=[], loop=None, hit=None, first=None, split=None
        )
    batch = ledger["batches"][span["right"]]
    hits = [ledger["payments"][i]["damage"] for i in batch["ids"] if proven(ledger["payments"][i])]
    closing = min(hits)
    anchors = [r["at"] for r in rows if r["at"] <= closing and r["work"]]
    if not anchors or anchors[-1] != closing:
        raise ValueError("Missing local work for the next payment")
    blocks = []
    cursor = span["start"]
    for t in anchors:
        chunk = rows[cursor - span["start"] : t - span["start"]]
        if block := _block(tr, chunk, rows[t - span["start"]], batch["at"]):
            blocks.append(block)
        cursor = t + 1
    before = span["start"] - 1
    pre = rows[: anchors[0] - span["start"]]
    loop = _loop(tr, before, anchors[0], pre)
    if blocks:
        status = "pressure" if all(b["pressure_only"] for b in blocks) else "task"
    elif loop:
        status = "loop"
    elif any(r["primary"] == "wait" for r in pre):
        status = "wave"
    elif any(r["primary"] == "walk" for r in pre):
        status = "move"
    elif anchors[0] == span["start"]:
        status = "working"
    else:
        status = "unclear"
    return dict(
        status=status,
        reasons=[],
        blocks=blocks,
        loop=loop,
        hit=closing,
        first=anchors[0],
        split=_split(rows, blocks, closing),
    )


def shortlist(spans):
    """Rank by directly witnessed task time, not elapsed time until the next payment."""
    jobs = []
    for i, s in enumerate(spans):
        if s["audit"]["status"] != "task":
            continue
        for j, b in enumerate(s["audit"]["blocks"]):
            if b["pressure_only"]:
                continue
            jobs.append((b["seconds"], b["until"], i, j, b))
    ranked = sorted(jobs, key=lambda item: (-item[0], -item[1], item[2], item[3]))
    picks = []
    for seconds, _, i, j, b in ranked:
        if len(picks) == 3:
            break
        if all(p["index"] != i for p in picks):
            picks.append(dict(index=i, block=j, at=b["pivot"]["at"], seconds=seconds))
    longest = max(
        (i for i, s in enumerate(spans) if s["left"] is not None and s["right"] is not None),
        key=lambda i: spans[i]["elapsed"],
        default=None,
    )
    return dict(review=picks, longest=longest)
