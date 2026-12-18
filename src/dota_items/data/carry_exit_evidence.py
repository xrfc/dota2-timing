"""Positive, team-visible hits and continuous movement. No player keys leave this module."""

import re
from collections import Counter, defaultdict
from math import dist

from dota_items.contracts.numeric import number
from dota_items.sources.carry_response_replay import CLASSES, START

from .carry_journey_map import JUMP
from .carry_macro import RADIUS
from .carry_macro_evidence import SIDES, _real
from .review_study_projection import _explicit
from .transition_receipts import _qualification, _target

STEP = 2
MOVE = 200


def _tower(name, team):
    side = "badguys" if team == 2 else "goodguys"
    return (
        isinstance(name, str)
        and re.fullmatch(rf"npc_dota_{side}_tower[1-4]_(?:top|mid|bot)", name) is not None
    )


def strikes(track, events):
    """Distinguish direct tower hits from incoming fire, a siege nearby, and lane income."""
    hits = defaultdict(Counter)
    team = track.team
    for e in events:
        if e.get("visible_" + SIDES[team]) is not True:
            continue
        t = e["t"]
        if e["log_type"] in ("ITEM", "ABILITY"):
            if (
                e["attacker_name"] == track.name
                and e["attacker_team"] in (None, 0, team)
                and _real(e, "attacker")
                and e.get("inflictor_name") in CLASSES
            ):
                hits[t]["travel_cast"] += 1
            continue
        if e["log_type"] != "DAMAGE" or not number(e["value"]) or e["value"] <= 0:
            continue
        if e["attacker_name"] == track.name:
            target = e["target_name"]
            kind = "tower" if _tower(target, team) else _target(target, team)
            if kind and _qualification(e, team, kind) == "qualified":
                hits[t][kind] += 1
        elif (
            e["target_name"] == track.name
            and _tower(e["attacker_name"], team)
            and e["attacker_team"] == 5 - team
            and e["target_team"] == team
            and all(
                _explicit(e, role + "_is_hero", value)
                and _explicit(e, role + "_is_illusion", False)
                for role, value in (("attacker", False), ("target", True))
            )
        ):
            hits[t]["tower_in"] += 1
    return hits


def visible_losses(track, events, signal):
    """Announced losses only. A missing hero, a gold increase and a kill are distinct."""
    lost = defaultdict(Counter)
    for e in events:
        if (
            e["log_type"] != "DEATH"
            or e.get("visible_" + SIDES[track.team]) is not True
            or not _real(e, "target")
            or e.get("will_reincarnate") is not False
        ):
            continue
        for name, team, role in (
            (signal[2], track.team, "ally_down"),
            (signal[3], 5 - track.team, "opponent_down"),
        ):
            if e["target_name"] == name and e["target_team"] in (None, 0, team):
                lost[e["t"]][role] += 1
    return lost


def motion(points):
    """Movement toward a new endpoint is invalid across a missing second or a jump."""
    if None in points or any(dist(a, b) > JUMP for a, b in zip(points, points[1:], strict=False)):
        return None
    return points[0], points[-1]


def retreating(track, ally, at):
    if at - STEP < START:
        return None
    home = track.views[at].fountain
    if not home or home != track.views[at - STEP].fountain:
        return None
    rows = track.obs.samples[ally]
    if any(rows[s].entity != rows[at].entity for s in range(at - STEP, at + 1)):
        return None
    pair = motion([rows[s].position for s in range(at - STEP, at + 1)])
    return None if pair is None else round(dist(pair[0], home) - dist(pair[1], home))


def pursuit(track, frames, enemy, at):
    """Did the visible opponent move away from our old point while we followed?"""
    start = at - STEP
    if start < START or not track.continuous(start, at):
        return None, None
    positions = [track.views[s].enemies.get(enemy) for s in range(start, at + 1)]
    pair = motion(positions)
    if pair is None:
        return None, None
    ids = [frames[s]["heroes"][enemy] for s in range(start, at + 1)]
    if len({(r["entity_index"], r["entity_serial"]) for r in ids}) != 1:
        return None, None
    a = track.point(start)
    toward = dist(a, pair[1])
    return round(toward - dist(a, pair[0])), round(toward - dist(track.point(at), pair[1]))


def between(here, ally, opponent):
    if not ally or dist(here, ally) > RADIUS:
        return False
    line = dist(ally, opponent)
    return (
        dist(here, opponent) < line
        and dist(here, ally) < line
        and dist(here, opponent) + dist(here, ally) <= line + 400
    )
