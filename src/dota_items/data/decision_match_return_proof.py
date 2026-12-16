"""Rebuild one farm-and-return witness from the disclosed, ordered window.

The observer and confirmation cutoff are already bound. No producer verdict
or cited milestone is an input. A nonempty tuple proves a chain, an empty
tuple needs a window seal, and None means missing or contradictory evidence.
"""

from collections import defaultdict
from itertools import pairwise
from math import dist

from dota_items.contracts.decision_match import clock

_BREAKS = {"death", "spawn", "gap"}


def _near(event, point, radius):
    return event["xy"] is not None and dist(event["xy"], point) <= radius


def _positions(rows, start, end):
    """One point per observed second, on one uninterrupted life."""
    if start > end or any(e["kind"] in _BREAKS and start <= e["occurred"] <= end for e in rows):
        return ()
    points = defaultdict(list)
    for e in rows:
        if e["kind"] == "position" and start[0] <= e["occurred"][0] <= end[0]:
            points[e["occurred"][0]].append(e)
    if len(points) != end[0] - start[0] + 1 or any(len(p) != 1 for p in points.values()):
        return ()
    return tuple(p[0] for p in points.values())


def _visit(rows, camp, lane):
    left = entry = back = cleared = None
    for e in rows:
        if e["kind"] == "position":
            if not left and not _near(e, lane, 500):
                left = e
            if left and not entry and _near(e, camp, 180):
                entry = e
            if entry and not back and e["occurred"] > entry["occurred"] and _near(e, lane, 500):
                back = e
        elif e["kind"] == "clear" and e["site"] == "camp" and e["batch"] == 9 and not cleared:
            if entry:
                path = _positions(rows, entry["occurred"], e["occurred"])
                if path and all(_near(p, camp, 180) for p in path):
                    cleared = e
    if back and not _positions(rows, entry["occurred"], back["occurred"]):
        back = None
    return left, entry, cleared, back


def _camp(state, rows, start, end, back):
    """Dispute a victim locally, allowing a different undisputed receipt."""
    events = [e for e in rows if e["site"] == "camp" and e["batch"] == 9]
    late = disputed = False
    for hit in events:
        target = hit["target"]
        if hit["kind"] != "attack" or not target or not start <= hit["occurred"] <= end:
            continue
        paid = [e for e in rows if e["kind"] == "payment" and e["target"] == target]
        if len(paid) != 1 or paid[0] not in events:
            disputed |= len(paid) > 1
            continue
        receipt = paid[0]
        at = receipt["occurred"]
        if not hit["occurred"] < at <= end or max(hit["known"], receipt["known"]) > back:
            late = True
            continue
        # Earlier generations before the first sighting are harmless.
        seen = any(u["entity"] == target for u in state["units"])
        samples = set()
        for e in events:
            if e["kind"] != "neutral" or e["occurred"] > at or not e["target"]:
                continue
            if e["target"] == target:
                seen = True
                samples.add(e["occurred"][0])
            elif seen and e["target"][0] == target[0]:
                disputed = True
                samples.clear()
                break
        if {hit["occurred"][0], at[0]} <= samples:
            damage = [
                e
                for e in events
                if e["kind"] == "damage"
                and e["value"]
                and e["target"] == target
                and hit["occurred"] <= e["occurred"] <= at
            ]
            return hit, *damage[:1], receipt
    return () if late and not disputed else None


def _income(state, rows, lane, wave, back, group):
    station = state["sites"]["lane"]
    disputed = False
    for paid in lane:
        target, at = paid["target"], paid["occurred"]
        if paid["kind"] != "payment" or not target or not paid["value"] or at < wave:
            continue
        sightings = [e for e in group if wave <= e["occurred"] <= at]
        same = [e for e in sightings if e["target"] and e["target"][0] == target[0]]
        if any(e["target"] != target for e in same) or any(
            e["kind"] == "payment" and e["target"] == target and e != paid for e in rows
        ):
            disputed = True
            continue

        # Check the complete path, even for seconds not listed by the answer.
        first = list(clock(state["clock"][0] + 1))
        path = _positions(rows, first, at)
        if not path or any(e["kind"] in _BREAKS and e["occurred"] <= at for e in rows):
            return None
        coords = [state["xy"], *(e["xy"] for e in path)]
        if not all(coords) or any(dist(a, b) > 700 for a, b in pairwise(coords)):
            return None
        if any(not _near(p, station, 500) for p in path if p["occurred"][0] >= back[0]):
            continue
        visible = {e["occurred"][0] for e in sightings if _near(e, station, 500)}
        if len(visible) != at[0] - wave[0] + 1:
            continue
        member = next(
            (e for e in same if e["occurred"][0] == at[0] and _near(e, station, 500)), None
        )
        if member and _near(member, coords[-1], 500):
            return member, paid
    return None if disputed else ()


def trip_evidence(state, rows):
    camp, station = state["sites"]["camp"], state["sites"]["lane"]
    left, entry, clear, back = _visit(rows, camp, station)
    lane = [r for r in rows if r["site"] == "lane" and r["batch"] == state["batch"] + 1]
    group = [e for e in lane if e["kind"] == "next"]
    wave = next((e for e in group if _near(e, station, 500)), None)
    milestones = {
        "leave": (left,) if left else (),
        "enter": (entry,) if entry else (),
        "clear": (entry, clear) if clear else (),
        "return": (entry, back) if back else (),
        "next_wave": (wave,) if wave else (),
    }
    if not all(milestones.values()) or not clear["known"] < back["occurred"] <= wave["occurred"]:
        return milestones, ()
    outside = False
    for e in rows:
        if e["kind"] == "position" and clear["occurred"] < e["occurred"] < back["occurred"]:
            if not _near(e, camp, 180):
                outside = True
            elif outside:
                return milestones, ()  # A second visit cannot finish the first.
    neutral = _camp(state, rows, entry["occurred"], clear["occurred"], back["occurred"])
    if not neutral:
        return milestones, neutral
    receipt = _income(state, rows, lane, wave["occurred"], back["occurred"], group)
    if not receipt:
        return milestones, receipt
    return milestones, (entry, *neutral, clear, back, wave, *receipt)
