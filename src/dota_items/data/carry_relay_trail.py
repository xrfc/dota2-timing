"""Join realized movements, injuries and receipts without feeding outcomes into route choice."""

from math import dist

from .carry_journey_map import AREA
from .carry_relay_camps import separation
from .carry_relay_evidence import return_window, trace
from .carry_routes_trail import _money


def first(rows, t, *, strict):
    """Only payments subsequent to this cursor. A tied reception tick stays intact."""
    group = []
    for r in rows:
        if r["paid"] < t:
            continue
        if strict and (r["proof"] != "new" or min(r["damage"], r["contact"]) < t):
            continue
        if group and (group[0]["paid"], group[0]["batch"]) != (r["paid"], r["batch"]):
            break
        group.append(r)
    return [r["id"] for r in group]


def _moves(world, start, end, origin, contacts, money):
    hits = world.hits[world.track.name]
    events = []
    departed = False
    last = None
    for t in range(start, end):
        steps = hits.get(t, {})
        shift = dist(world.track.point(t), world.track.point(start))
        if not departed and shift > AREA:
            events.append(dict(at=t, kind="moved"))
            departed = True
        for kind in ("tower_in", "tower", "travel_cast", "creep", "neutral"):
            if not steps.get(kind):
                continue
            code = kind
            if kind == "neutral":
                if t not in contacts:
                    code = "remote"
                elif separation(origin, contacts[t]):
                    code = "extra"
            receipts = [
                p
                for p in money["rows"]
                if p["damage"] == t and p["kind"] == kind and p["proof"] == "new"
            ]
            gold = sum(r["gold"] for r in receipts)
            if last and last["kind"] == code and last["last"] == t - 1 and last is events[-1]:
                last["last"] = t
                last["gold"] += gold
            else:
                last = dict(at=t, last=t, kind=code, gold=gold)
                events.append(last)
    if sum(e.get("gold", 0) for e in events) != sum(money["total"].values()):
        raise ValueError("Lost a reconciled receipt")
    return events


def reveal(world, start, end, reason, origin, contacts, labels, targets, payments, pauses):
    actions = {t: world.hits[world.track.name].get(t, {}) for t in range(start, end)}
    money = _money(payments, actions, start, end)
    later = []
    for i, (t, target) in enumerate(targets.items()):
        actual = trace(world, t, end, target, origin, contacts, labels)
        actual["return_window"] = return_window(pauses[i:], targets, actual, end)
        actual.update(
            first=first(money["rows"], t, strict=False), earned=first(money["rows"], t, strict=True)
        )
        later.append(actual)
    cut = None
    if reason not in ("complete", "truncated"):
        cut = dict(
            packets=sum(r["paid"] == end for r in payments),
            strikes=sum(world.hits[world.track.name].get(end, {}).values()),
        )
    return dict(
        end=end,
        reason=reason,
        cut=cut,
        money=money,
        later=later,
        actions=_moves(world, start, end, origin, contacts, money),
    )
