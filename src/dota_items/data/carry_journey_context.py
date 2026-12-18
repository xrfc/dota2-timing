"""Connect observed activities without treating missing portions of a route as travel."""

from math import dist

from dota_items.sources.carry_journey_replay import START, STOP

from .carry_journey_map import AREA, grid
from .carry_journey_proof import outcome
from .carry_macro import RADIUS, RESPONSE
from .transition_receipts import RESOURCES
from .whole_wave_review import ACCESS


def leg(track, start, end):
    """Measure only connected steps. A disjoint jump has two endpoints and no known path."""
    edge = dict(start=start, end=end, distance=None, excursion=None, jumps=0)
    breaks = [track.breaks.get(t) for t in range(start + 1, end + 1)]
    edge["jumps"] = breaks.count("jump")
    if track.point(start) is None or any(k in breaks for k in ("gap", "identity", "life")):
        if "identity" in breaks:
            status = "identity"
        elif "life" in breaks:
            status = "life"
        else:
            status = "gap"
        return dict(edge, status=status)
    pos = track.point(start)
    edge["distance"] = round(dist(pos, track.point(end)))
    if edge["jumps"]:
        return dict(edge, status="jump")
    far = max(dist(pos, track.point(t)) for t in range(start, end + 1))
    return dict(edge, status="continuous", excursion=round(far))


def _entities(track, t, kinds):
    return {e for k in kinds for e in track.views[t].resources[k]}


def compare_farms(track, previous, stage):
    """Only paid contacts qualify. Keep endpoint contrast separate from continuous movement."""
    if previous is None or not stage["farm"]:
        return None
    a, b = previous["last"], stage["start"]
    before, after = previous["farm"], stage["farm"]
    edge = leg(track, a, b)
    relation = edge["status"]
    if relation == "continuous":
        origin = track.point(a)
        displacement = dist(origin, track.point(b))
        if displacement > AREA:
            distinct = _entities(track, a, before).isdisjoint(_entities(track, b, after))
            relation = "zone" if distinct else "overlap"
        elif displacement <= ACCESS and any(
            dist(origin, track.point(t)) > AREA for t in range(a, b + 1)
        ):
            relation = "return"
        else:
            relation = "near"
    return dict(edge, relation=relation, previous=before, number=previous["number"])


def _pause(track, previous, stage, signals, casts):
    """Select a reproducible rewind point, never an inferred order or time of intent."""
    end = stage["start"]
    if stage["response"] is not None:
        return signals[stage["response"]]["signal"], "signal"
    if end in casts:
        return casts[end], "cast"
    anchor = START if previous is None else previous["last"]
    start = max(anchor, end - RESPONSE)
    # Never present the last known state before a death or a missing segment as still current.
    for t in range(end, start, -1):
        if track.breaks.get(t) in ("gap", "life", "identity"):
            return t, "resumed"
    if previous is None:
        return start, "opening"
    if start == anchor:
        return min(anchor + 1, end - 1), "previous"
    return start, "lookback"


def _site(track, pause, end):
    """Retrospective query, never part of the blind snapshot. No hidden destination lookup."""
    point = track.point(end)
    view = track.views[pause]
    return dict(
        creep=sum(dist(p, point) <= ACCESS for p in view.landmarks["creep"]),
        neutral=sum(dist(p, point) <= ACCESS for p in view.landmarks["neutral"]),
        foes=sum(dist(p, point) <= RADIUS for p in view.enemies.values()),
        friends=sum(dist(p, point) <= RADIUS for p in view.allies),
        distance=round(dist(track.point(pause), point)),
    )


def _neighbors(track, stages, receipts, visits, signals):
    """Flank an activity with verified farm, preserving income received after a contact."""
    by_receipt = {i: s["number"] for s in stages for i in s["receipts"]}
    for stage in stages:
        end = stage["last"]
        if stage["visit"] is not None:
            end = max(end, visits[stage["visit"]]["last"])
        if stage["response"] is not None:
            hit = signals[stage["response"]]["shared"]["first_hit"]
            if hit is not None:
                end = max(end, hit)
        prior = [i for i in by_receipt if receipts[i]["paid"] < stage["start"]]
        future = [i for i in by_receipt if receipts[i]["contact"] > end]
        links = dict(until=end, prior=None, following=None)
        for indices, label, field, select in (
            (prior, "prior", "paid", max),
            (future, "following", "contact", min),
        ):
            if not indices:
                continue
            at = select(receipts[i][field] for i in indices)
            found = sorted(i for i in indices if receipts[i][field] == at)
            a, b = (at, stage["start"]) if label == "prior" else (end, at)
            links[label] = dict(
                at=at,
                receipts=found,
                numbers=sorted({by_receipt[i] for i in found}),
                edge=leg(track, a, b),
            )
        stage["neighbors"] = links


def phases(stages, receipts, signals):
    """Three fixed chapters. Count money by receipt time, not by overlapping outcome windows."""
    sections = []
    for a in range(START, STOP, 300):
        b = a + 300
        group = [s for s in stages if a <= s["start"] < b]
        packets = [r for r in receipts if a <= r["paid"] < b]
        linked = [r for r in packets if r["status"] == "linked"]
        income = {k: sum(r["gold"] for r in linked if r["kind"] == k) for k in RESOURCES}
        sections.append(
            dict(
                start=a,
                end=b,
                linked=income,
                payments=len(packets),
                attached=len(linked),
                changes=sum(
                    s["resource_change"] is not None and s["resource_change"]["relation"] == "zone"
                    for s in group
                ),
                alerts=sum(a <= r["signal"] < b for r in signals),
                activities=[s["number"] for s in group],
            )
        )
    return sections


def explain(track, stages, signals, receipts, visits):
    casts = {j["at"]: j["cast"] for j in track.jumps() if j["cast"] is not None}
    previous = last_farm = None
    for i, stage in enumerate(stages, 1):
        start = stage["start"]
        pause, reason = _pause(track, previous, stage, signals, casts)
        stage.update(
            number=i,
            cell=grid(track.point(start)),
            leg=leg(track, START if previous is None else previous["last"], start),
            resource_change=compare_farms(track, last_farm, stage),
            pause_reason=reason,
            snapshot=track.context(pause),
            site=_site(track, pause, start),
            after=outcome(track, start, start + RESPONSE),
        )
        previous = stage
        if stage["farm"]:
            last_farm = stage
    _neighbors(track, stages, receipts, visits, signals)


def bookmarks(stages):
    """First occurrence per question, independent of later gold or survival."""
    picked = {}
    for stage in stages:
        kind, change = stage["kind"], stage["resource_change"]
        if change and len(stage["farm"]) == len(change["previous"]) == 1:
            if change["previous"] != stage["farm"] and change["status"] == "continuous":
                picked.setdefault("switch", stage["number"])
        if change and change["relation"] in ("zone", "return"):
            picked.setdefault(change["relation"], stage["number"])
        if kind in ("support", "approach", "refill", "respawn"):
            picked.setdefault(kind, stage["number"])
    return picked
