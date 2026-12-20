"""Follow the same life to the next received payment. A packet is not a farming route."""

from collections import Counter, defaultdict, deque
from math import dist

from dota_items.sources.carry_response_replay import START, STOP

from .carry_exit_window import HORIZON, QUIET, local_hits
from .carry_journey_map import AREA, grid
from .carry_journey_proof import CONTACT_AGE, reconcile
from .transition_receipts import GOLD


def _recipient(event, track):
    team = event["target_team"]
    return (
        event["target_name"] == track.name
        and (team is None or type(team) is int and team in (0, track.team))
        and not (
            event.get("target_is_illusion_present") is True
            and event.get("target_is_illusion") is True
        )
        and not (
            event.get("target_is_hero_present") is True and event.get("target_is_hero") is False
        )
        and type(event["value"]) is int
        and event["value"] > 0
    )


def accounts(track, events):
    """Attach monotonically numbered positive receipts to the original two-channel proof.

    Preserve all packets tied on the first reception tick, including other reasons.
    No absolute ticks, names or inventory details. A tied group has no within-tick order.
    """
    ledger = reconcile(track, events)
    pending = defaultdict(deque)
    for row in ledger["receipts"]:
        pending[row["paid"], row["kind"], row["gold"]].append(row)
    batch = 0
    last = second = None
    payments = []
    for e in events:
        if e["log_type"] != "GOLD" or not _recipient(e, track):
            continue
        t = e["t"]
        if second != t:
            second = t
            batch = 1
        elif last != e["tick"]:
            batch += 1
        last = e["tick"]
        reason = e.get("gold_reason")
        kind = GOLD.get(reason) if type(reason) is int else None
        if kind:
            row = pending[t, kind, e["value"]].popleft()
        else:
            row = dict(
                paid=t,
                kind="other",
                gold=e["value"],
                status="packet",
                contact=None,
                damage=None,
                front=None,
            )
        payments.append(dict(**row, id=len(payments), batch=batch))
    if any(pending.values()):
        raise ValueError("Payment trail disagrees with the original journey")
    return dict(windows=ledger["windows"], payments=payments)


def _first(rows):
    if not rows:
        return []
    r = rows[0]
    return [p["id"] for p in rows if p["paid"] == r["paid"] and p["batch"] == r["batch"]]


def after(payments, start):
    """A hit or a contact before the boundary does not establish a new route."""
    if start is None:
        return None
    rows = [p for p in payments if p["paid"] >= start]
    farm = [p for p in rows if p["kind"] != "other"]
    linked = [p for p in farm if p["status"] == "linked" and p["contact"] >= start]
    strict = [p for p in linked if p["damage"] is not None and p["damage"] >= start]
    return dict(
        start=start,
        first=_first(rows),
        resource=_first(farm),
        contact=_first(linked),
        struck=_first(strict),
    )


def _near(track, a, b):
    if not track.continuous(a, b):
        return False
    here = track.point(a)
    return all(dist(here, track.point(t)) <= AREA for t in range(a + 1, b + 1))


def _paid_groups(track, rows):
    groups = []
    for p in rows:
        if p["status"] != "linked":
            continue
        t = p["paid"]
        if (
            not groups
            or groups[-1][0]["kind"] != p["kind"]
            or t - groups[-1][-1]["paid"] > CONTACT_AGE
            or not _near(track, groups[-1][0]["paid"], t)
        ):
            groups.append([])
        groups[-1].append(p)
    return groups


def _assessment(track, group, floor, end, stop, conflicts):
    """Positive farm with a matching hit on two seconds, and quiet on both sides."""
    first, last = group[0]["paid"], group[-1]["paid"]
    start = min(p["contact"] for p in group)
    opening = min([start, *[p["damage"] for p in group if p["damage"] is not None]])
    blockers = sorted(
        {k for t, items in conflicts.items() if opening - QUIET <= t <= last + QUIET for k in items}
    )
    exact = [
        p
        for p in group
        if p["damage"] is not None and p["damage"] >= floor and p["contact"] >= floor
    ]
    repeated = len({p["damage"] for p in exact}) >= 2 and len({p["paid"] for p in exact}) >= 2
    until = last + QUIET + 1
    if start < floor or any(p["damage"] is not None and p["damage"] < floor for p in group):
        state = "carryover"
    elif blockers:
        state = "mixed"
    elif (
        opening - QUIET < START
        or until > end
        or (until == end and stop not in ("complete", "truncated"))
    ):
        state = "short"
    elif not _near(track, opening, last):
        state = "split"
    elif repeated:
        state = "repeated"
    else:
        state = "isolated"
    return dict(
        kind=group[0]["kind"],
        contact=start,
        first=first,
        last=last,
        cell=grid(track.point(start)),
        state=state,
        conflicts=blockers,
        gold=sum(p["gold"] for p in group),
        hits=len(exact),
        ids=[p["id"] for p in group],
        confirmed=until if state == "repeated" else None,
    )


def _conflicts(track, hits, left, end):
    result = defaultdict(set)
    for t in range(left, end):
        if local_hits(track, t):
            result[t].add("hero")
        for name in ("tower", "tower_in"):
            if hits.get(t, {}).get(name):
                result[t].add(name)
        if track.breaks.get(t) == "jump":
            result[t].add("jump")
    return result


def _path(track, hits, payments, left, end, conflicts):
    """Every second goes into one leg. Simultaneous signals stay in its evidence."""
    by_second = defaultdict(list)
    for p in payments:
        by_second[p["paid"]].append(p)
    path = []
    for t in range(left, end):
        here = track.point(t)
        marks = hits.get(t, {})
        items = by_second[t]
        active = set(conflicts.get(t, ()))
        for k in ("creep", "neutral"):
            if marks.get(k) or any(p["status"] == "linked" and p["kind"] == k for p in items):
                active.add(k)
        if track.at_home(t):
            active.add("home")
        if "hero" in active:
            kind = "combat"
        elif "tower" in active:
            kind = "tower"
        elif "home" in active:
            kind = "home"
        elif {"creep", "neutral"} <= active:
            kind = "mixed"
        elif active.intersection(("creep", "neutral")):
            kind = "creep" if "creep" in active else "neutral"
        elif "tower_in" in active:
            kind = "tower_in"
        else:
            kind = "travel"
        if not path or path[-1]["kind"] != kind or "jump" in active or "jump" in path[-1]["marks"]:
            path.append(
                dict(start=t, kind=kind, origin=grid(here), marks=Counter(), near=set(), ids=[])
            )
        leg = path[-1]
        leg["last"] = t
        leg["cell"] = grid(here)
        leg["marks"].update(marks)
        for k in active.intersection(("hero", "jump")):
            leg["marks"][k] += 1
        leg["near"].update(track.rows[t].near)
        leg["ids"].extend(p["id"] for p in items)
    for leg in path:
        leg["near"] = sorted(leg["near"])
        leg["distance"] = round(dist(track.point(leg["start"]), track.point(leg["last"])))
    return path


def _later(track, book, end, stop):
    """A separate, strictly bounded lookup if no local receipt could be found.

    Stop before a fresh alert or local exchange. Never continue an unseen life.
    No decisions or sustained-farming estimates are made outside the sixty seconds.
    """
    if stop != "complete":
        return dict(reason=stop, at=end, first=[])
    alerts = {sig[0] for sig in track.alerts}
    for t in range(end, STOP):
        if track.breaks.get(t):
            return dict(reason=track.breaks[t], at=t, first=[])
        if t in alerts or local_hits(track, t):
            return dict(reason="combat", at=t, first=[])
        rows = [p for p in book["payments"] if p["paid"] == t and p["kind"] != "other"]
        if rows:
            return dict(reason="payment", at=t, first=_first(rows))
    return dict(reason="truncated", at=STOP, first=[])


def _before(track, book, signal, at):
    """Retrospective anchor. Compare with the last verified pre-alert area, when unique."""
    rows = [
        p
        for p in book["payments"]
        if signal - HORIZON <= p["paid"] < signal
        and p["status"] == "linked"
        and p["damage"] is not None
        and track.rows[p["paid"]].entity == track.rows[at].entity
        and all(track.point(s) is not None for s in range(p["paid"], at + 1))
    ]
    if not rows:
        return None
    newest = rows[-1]
    ties = [p for p in rows if (p["paid"], p["batch"]) == (newest["paid"], newest["batch"])]
    if len({(p["kind"], p["contact"]) for p in ties}) > 1:
        return None
    return dict(
        paid=newest["paid"],
        contact=newest["contact"],
        kind=newest["kind"],
        cell=grid(track.point(newest["contact"])),
    )


def route(track, book, hits, arrival, end, stop, groups):
    """Three independent money clocks, plus actual legs after the first local bout."""
    at = arrival["at"]
    source = _before(track, book, arrival["signal"], at)
    payments = [p for p in book["payments"] if at <= p["paid"] < end]
    for g in groups:
        g["same"] = [p["id"] for p in payments if p["paid"] == g["last"]]
        g["post"] = after(payments, g["last"] + 1)
        g["released"] = after(payments, g["quiet"])
    boundary = groups[0]["last"] + 1 if groups else at
    conflicts = _conflicts(track, hits, max(START, at - QUIET), end)
    found = [p for p in payments if p["paid"] >= boundary]
    parts = [
        _assessment(track, g, boundary, end, stop, conflicts) for g in _paid_groups(track, found)
    ]
    for part in parts:
        contact = track.point(part["contact"])
        part["from_fight"] = round(dist(track.point(boundary - 1 if groups else at), contact))
        part["from_source"] = (
            None if not source else round(dist(track.point(source["contact"]), contact))
        )
        part["same_area"] = (
            None if not source else dist(track.point(source["contact"]), contact) <= AREA
        )
        part["jump"] = any(
            "jump" in v for t, v in conflicts.items() if boundary <= t <= part["first"]
        )
        part["resumed"] = any(
            "hero" in v for t, v in conflicts.items() if boundary <= t <= part["first"]
        )
    same_life = track.obs.life(track.name, at, end)
    status, amounts = track.obs.income(track.name, at, end)
    return dict(
        source=source,
        arrival=after(payments, at),
        ids=[p["id"] for p in payments],
        boundary=boundary,
        life=same_life,
        status=status,
        amounts=amounts,
        legs=_path(track, hits, payments, boundary, end, conflicts),
        groups=parts,
        later=None if any(p["kind"] != "other" for p in found) else _later(track, book, end, stop),
    )
