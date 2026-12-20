"""Retrospective comparison. Keep a possible earlier return separate from a secured hit."""

from collections import Counter
from math import dist

from dota_items.sources.carry_response_replay import START

from .carry_exit_evidence import STEP
from .carry_exit_window import QUIET
from .carry_pace_activity import SCALES, WALK
from .carry_recovery_options import locations, tracked
from .transition_receipts import RESOURCES


def _agrees(row, kind):
    for p in row["pauses"]:
        if p["stage"] == "route" and p["call"] == kind:
            continue
        if p["stage"] == "exit" and p["call"] == "farm" and kind in p["resources"]:
            continue
        return False
    return True


def _step(world, now, kind, key, threshold):
    """A motion label refers to the step *after* the decision. The target can also move."""
    u = now["at"]
    tr = world.track
    a, b = tr.point(u), tr.point(u + 1)
    if not tr.continuous(u, u + 1):
        return "unknown"
    if dist(a, b) >= threshold:
        p = locations(world.boards[u], kind)[key]
        q = locations(world.boards[u + 1], kind)[key]
        if dist(b, p) < dist(a, p) and dist(b, q) < dist(a, p):
            return "toward"
        return "moving"
    if now["step"] is None or dist(tr.point(u - 1), a) >= threshold:
        return "arriving"
    return "steady"


def _anchor(result):
    out = result["actual"]
    if out["stop"] != "hit":
        return None
    work = out["trace"][-1]["work"]
    if len(work) != 1:
        return None
    return work[0]


def _before(world, timeline, result, targets, kind, i, continuous, threshold):
    pause = result["pauses"][i]
    actual = result["actual"]
    row = actual["trace"][i]
    u = row["at"]
    if row["actions"] or row["local"] or row["death"]:
        return "occupied"
    if pause["choice"]["call"] not in RESOURCES:
        return "hold"
    if not kind:
        return "unresolved"
    if pause["choice"]["call"] != kind:
        return "alternative"
    key = targets[i][kind]
    if not continuous or key != targets[-1][kind]:
        return "changed"
    travel = _step(world, row, kind, key, threshold)
    if travel != "steady":
        return travel
    opt = pause["view"]["options"][kind]
    if not opt["close"]:
        return "outside"
    if opt["near"] != 1 or not opt["continuous"]:
        return "ambiguous"
    if not _agrees(timeline["rows"][u - START], kind):
        return "competing"
    return "possible"


def _confirmed(timeline, case, kind):
    """The series must still be supported when the real hit occurs."""
    if kind is None:
        return False
    p = case["pauses"][-1]
    r = case["actual"]["trace"][-1]
    o = p["view"]["options"][kind]
    return bool(
        p["choice"]["call"] == kind
        and o
        and o["near"] == 1
        and o["close"]
        and r["actions"] == [kind]
        and _agrees(timeline["rows"][r["at"] - START], kind)
    )


def _follow(world, timeline, case, targets, kind, scale):
    out = case["actual"]
    hit = out["hit"]
    accepted = _confirmed(timeline, case, kind)
    tail = 0
    records = []
    # Follow the candidate backwards from the actual contact. A gap or a new
    # generation makes all earlier appearances of the same class insufficient.
    continuous = bool(kind)
    distance = 0.0
    for i in reversed(range(len(targets) - int(hit is not None))):
        u = out["trace"][i]["at"]
        if continuous:
            continuous = tracked(world, kind, targets[-1][kind], u, u + 1)
        reason = _before(world, timeline, case, targets, kind, i, continuous, scale)
        if accepted and reason == "possible":
            distance += dist(world.track.point(u), world.track.point(u + 1))
            if distance > scale * STEP:
                reason = "drift"
        records.append(reason)
        if accepted and reason == "possible":
            tail += 1
        else:
            accepted = False
    records.reverse()
    return records, tail


def _arrival(case, targets, kind):
    """Check actual entry to the SAME resource's vicinity, without inventing an attack."""
    if not kind or case["pauses"][-1]["view"]["options"][kind]["near"] != 1:
        return None
    hit = case["actual"]["hit"]
    expected = targets[-1][kind]
    for i, p in enumerate(case["pauses"]):
        t = p["view"]["at"]
        if p["choice"]["call"] != kind or targets[i][kind] != expected:
            continue
        link = case["actual"]["trace"][i]["reach"][kind]
        if link["through"] != hit:
            continue
        opt = p["view"]["options"][kind]
        if opt["tied"]:
            continue
        if link["touch"] is None:
            raise ValueError("Lost first contact with the target")
        return dict(
            at=t,
            contact=link["touch"],
            direct=opt["direct"],
            detour=opt["detour"],
        )
    return None


def _previous(timeline, case):
    """Revisit the old screen only on the same interruption and same first hit."""
    clock = timeline["clocks"]["farm"]
    for item in clock["summary"]["reentry"]:
        block = clock["spans"][item["index"]]["audit"]["blocks"][item["block"]]
        if (
            block["resume"] == case["actual"]["hit"]
            and block["start"] <= case["at"] < block["resume"]
        ):
            return dict(at=item["at"], seconds=item["seconds"])
    return None


def assess(world, timeline, case, targets):
    out = case["actual"]
    first = next((p for p in case["pauses"] if p["choice"]["call"] in RESOURCES), None)
    kind = _anchor(case)
    values = {str(n): _follow(world, timeline, case, targets, kind, n) for n in SCALES}
    stages, tail = values[str(WALK)]
    if len(stages) != sum(out["budget"].values()):
        raise ValueError("Missing a recovery second")
    hit = out["hit"]
    personal = case["involvement"] == "acted"
    if out["stop"] != "hit":
        status = out["stop"]
    elif kind is None:
        status = "mixed"
    elif hit - case["at"] <= QUIET:
        status = "early"
    elif not personal:
        status = case["involvement"]
    elif tail:
        status = "review"
    elif first is None:
        status = "caution"
    elif first["view"]["at"] == hit:
        status = "immediate"
    elif "toward" in stages or "arriving" in stages:
        status = "walking"
    else:
        status = "uncertain"
    return dict(
        status=status,
        kind=kind,
        first=first and first["view"]["at"],
        selected=first and first["choice"]["call"],
        previous=_previous(timeline, case),
        arrival=_arrival(case, targets, kind),
        reasons=stages,
        counts=dict(Counter(stages)),
        scales={k: v[1] for k, v in values.items()},
        tail=tail,
        review_from=hit - tail if status == "review" else None,
    )
