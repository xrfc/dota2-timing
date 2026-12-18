"""Connect observed activities without treating missing portions of a route as travel."""

from math import dist

from dota_items.sources.carry_journey_replay import START

from .carry_journey_map import AREA, grid
from .carry_journey_proof import outcome
from .carry_macro import RADIUS, RESPONSE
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


def explain(track, stages, signals):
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
