"""The observed route and receipts live on the reveal side of the boundary."""

from collections import Counter
from math import dist

from .carry_defense_evidence import observe, window
from .carry_journey_map import AREA
from .carry_relay_camps import tapped
from .carry_relay_evidence import _linked
from .carry_relay_trail import first
from .carry_routes_trail import _money


def _ledger(world, ledger, start, end, landed):
    actions = {s: world.hits[world.track.name].get(s, {}) for s in range(start, end)}
    cuts = [start, end] if landed is None else [start, landed, end]
    rows, total = [], Counter()
    for a, b in zip(cuts, cuts[1:], strict=False):
        result = _money(ledger, actions, a, b)
        rows.extend(result["rows"])
        total.update(result["total"])
    return dict(
        rows=rows,
        total=dict(total),
        first=first(rows, start, strict=False),
        earned=first(rows, start, strict=True),
        after_landing=None if landed is None else first(rows, landed, strict=True),
    )


def _trail(world, start, end):
    tr = world.track
    route = []
    left = False
    for s in range(start, end):
        kinds = []
        if not left and dist(tr.point(start), tr.point(s)) > AREA:
            kinds.append("moved")
            left = True
        for k in ("travel_cast", "tower_in", "tower", "creep", "neutral"):
            if world.hits[tr.name].get(s, {}).get(k):
                kinds.append(k)
        if kinds:
            route.append(dict(at=s, kinds=kinds))
    return route


def _pack_hit(world, keep, start, end):
    if keep is None:
        return None
    tr = world.track
    for s in range(start, end):
        if not tr.continuous(start, s):
            break
        if not world.hits[tr.name].get(s, {}).get("neutral"):
            continue
        pack = tapped(world.boards[s], s, tr.point(s))
        if pack and not pack.ambiguous and _linked(world, keep, start, s, pack):
            return s
    return None


def reveal(world, source, episode, targets, buildings, people, towers, ledger, until):
    tr = world.track
    start = episode.rows[0]["at"]
    end, reason, jump = window(world, source, start, until, towers)
    landed = jump["at"] if jump and jump["linked"] and jump["at"] < end else None
    money = _ledger(world, ledger, start, end, landed)
    packets = money["rows"]
    later = []
    for row in episode.rows:
        t = row["at"]
        if t > end or (t == end and reason != "battle"):
            raise ValueError("Pause outside attribution boundary")
        evidence = observe(world, row, end, targets[t].wave, buildings[t], people)
        evidence.update(
            at=t,
            first=first(packets, t, strict=False),
            earned=first(packets, t, strict=True),
            farm=_pack_hit(world, targets[t].keep, t, end),
        )
        later.append(evidence)
    casts = [s for s in tr.casts if start <= s < end]
    return dict(
        end=end,
        reason=reason,
        jump=jump,
        casts=casts,
        landed=landed,
        later=later,
        money=money,
        actions=_trail(world, start, end),
    )
