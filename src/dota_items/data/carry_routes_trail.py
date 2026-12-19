"""Reveal the evidence after a pause without attributing the next engagement's income."""

from collections import Counter
from math import hypot

from .carry_exit_farm import after
from .carry_journey_map import AREA
from .carry_routes_choice import ROUTES
from .whole_wave_review import ACCESS


def cutoff(study, at, signals):
    """An alert and a jump are known on sampling. Local damage arrives *after* sampling."""
    for row in study["actions"]:
        t = row["at"]
        if t < at:
            continue
        if t in signals:
            return t, "alert"
        if row["jump"]:
            return t, "jump"
        if row["hits"].get("local"):
            return t, "resumed"
    return study["end"], study["stop"]


def _hit_rows(actions):
    return [
        dict(at=t, kinds=[k for k in ROUTES if marks.get(k)])
        for t, marks in actions.items()
        if any(marks.get(k) for k in ROUTES)
    ]


def _money(payments, actions, at, end):
    rows = []
    total = Counter()
    for p in payments:
        if not at <= p["paid"] < end:
            continue
        kind = p["kind"]
        if kind == "other":
            proof = "other"
        elif p["status"] != "linked":
            proof = "unlocated" if p["status"] == "unlocated" else "unchecked"
        elif p["contact"] < at or p["damage"] is not None and p["damage"] < at:
            proof = "earlier"
        elif p["damage"] is None:
            proof = "near"
        else:
            if not (
                at <= p["damage"] <= p["contact"] <= p["paid"] and actions[p["damage"]].get(kind)
            ):
                raise ValueError("Payment does not agree with the action clock")
            proof = "new"
            total[kind] += p["gold"]
        rows.append(dict(**p, proof=proof))
    return dict(rows=rows, first=after(rows, at), total=dict(total))


def _moved(pauses, geometry, a, b):
    if geometry:
        return geometry.left(a, b)
    # Conservative lower bound from two rounded cells. Adjacent cells can touch.
    x, y = pauses[a]["actor"]["cell"]
    u, v = pauses[b]["actor"]["cell"]
    return 1000 * hypot(max(0, abs(u - x) - 1), max(0, abs(v - y) - 1)) > AREA


def _wave(geometry, at, end):
    """Reveal the first observed wave at the original tower. Never bridge loss of sight."""
    if not geometry or at >= end or not (tower := geometry.tower_key(at)):
        return None
    for t in range(at, end):
        wave = geometry.wave_at(tower, t)
        if wave is None:
            break
        if wave:
            return t
    return None


def _zone(pauses, geometry, at, end, actions):
    touched = {k: [t for t, h in actions.items() if h.get(k)] for k in ROUTES}
    nearby = {k: None for k in ROUTES}
    for t in range(at, end):
        p = pauses[t]
        values = dict(
            creep=p["actor"]["near_line"],
            neutral=p["actor"]["near_wild"],
            tower=any(r["opposing"] and r["gap"] <= ACCESS for r in p["towers"]),
        )
        for key, here in values.items():
            if here and nearby[key] is None:
                nearby[key] = t
    shifted = next((t for t in range(at + 1, end) if _moved(pauses, geometry, at, t)), None)
    left = None
    if touched["creep"]:
        last = touched["creep"][-1]
        left = next((t for t in range(last + 1, end) if _moved(pauses, geometry, last, t)), None)
    wild = touched["neutral"]
    siege = touched["tower"]
    arrive = nearby["tower"]
    held = bool(
        geometry
        and siege
        and arrive is not None
        and arrive < siege[0]
        and (target := geometry.tower_key(at))
        and all(
            geometry.tower_key(t) == target
            and sum(g["opposing"] for g in pauses[t]["towers"]) == 1
            and any(g["opposing"] and g["gap"] <= ACCESS for g in pauses[t]["towers"])
            for t in range(arrive, siege[0] + 1)
        )
    )
    return dict(
        held=held,
        nearby=nearby,
        hits=touched,
        left=left,
        shifted=shifted,
        moved_to_wild=bool(wild) and _moved(pauses, geometry, at, wild[0]),
        wave=_wave(geometry, at, end),
    )


def _opening(steps, prior, zone, money, judgments):
    """Do not conflate a first hit, collection, leaving the area or a completed objective."""
    if not steps:
        return "unobserved"
    t, kinds = steps[0]["at"], steps[0]["kinds"]
    if len(kinds) != 1:
        return "mixed"
    kind = kinds[0]
    view = judgments[0]["view"]
    if kind == "tower":
        goal = view["options"]["tower"]
        if any("tower" in r["kinds"] for r in prior):
            return "continued"
        if goal and goal["wave"]:
            return "with_wave"
        if (
            not prior
            and zone["wave"] is not None
            and view["at"] < zone["wave"] <= t
            and zone["held"]
            and zone["nearby"]["tower"] < zone["wave"]
        ):
            return "wait_possible"
        return "hit_tower"
    if kind == "creep":
        if zone["left"] is None:
            return "line"
        if any(
            p["kind"] == "creep" and p["proof"] == "new" and p["paid"] < zone["left"]
            for p in money["rows"]
        ):
            return "collected_left"
        return "line_left"
    if prior:
        return "later_wild"
    return "wild_shift" if zone["moved_to_wild"] else "wild"


def reveal(study, at, end, stop, payments, judgments, geometry):
    pauses = {r["at"]: r for r in study["pauses"]}
    marks = {r["at"]: r["hits"] for r in study["actions"]}
    actions = {t: marks[t] for t in range(at, end)}
    first = judgments[0]["decision"]["call"]
    start = next(b["last"] for b in study["bouts"] if b["quiet"] == at) + 1
    prior = _hit_rows({t: marks[t] for t in range(start, at)})
    money = _money(payments, actions, at, end)
    steps = _hit_rows(actions)
    zone = _zone(pauses, geometry, at, end, actions)
    check = None
    if steps:
        t = steps[0]["at"]
        call = judgments[t - at]["decision"]["call"]
        only = steps[0]["kinds"][0] if len(steps[0]["kinds"]) == 1 else None
        check = dict(at=t, kind=only, then=call, initial=first)
    boundary = None
    if stop in ("jump", "alert", "resumed"):
        boundary = dict(
            hits={k: marks[end][k] for k in (*ROUTES, "local", "tower_in") if k in marks[end]},
            packets=sum(p["paid"] == end for p in payments),
        )
    return dict(
        end=end,
        stop=stop,
        cut=boundary,
        prior=prior,
        steps=steps,
        zone=zone,
        opening=_opening(steps, prior, zone, money, judgments),
        check=check,
        fire=[t for t, h in actions.items() if h.get("tower_in")],
        travel=[t for t, h in actions.items() if h.get("travel_cast")],
        money=money,
    )
