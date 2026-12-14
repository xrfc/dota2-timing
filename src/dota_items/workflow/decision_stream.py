"""Project a closed one-second observer stream and two separate reveal readers."""

from dataclasses import asdict
from functools import cache
from math import dist

from dota_items.contracts.decision_case import DecisionPoint, LastSeen, Readiness, VisibleUnit
from dota_items.contracts.decision_context import Situation
from dota_items.contracts.decision_trace import (
    AMOUNTS,
    HORIZONS,
    Activity,
    Moment,
    Results,
    Signal,
    Trace,
)
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.contracts.transition_player import START, STOP, PlayerKey, PlayerSample

from .decision_case import Selection
from .decision_world import CAMP, LANE, MATCHES, SECOND, SELF, TOWER, world


@cache
def schedule():
    return tuple(
        Selection(
            PlayerKey(
                match,
                0,
                6,
                "npc_dota_hero_drow_ranger",
                2,
                "7.42a",
                6999,
                protocol_digest(["continuous-example/1", match]),
            ),
            t,
        )
        for match in MATCHES
        for t in range(START, STOP)
    )


def topics():
    # Fixed clock grid, never the results of a ranking.
    return {
        str(match): {
            topic: selection(match, t).selection_id
            for topic, t in (("opening", 600), ("wave", 630), ("support", 660), ("objective", 780))
        }
        for match in MATCHES
    }


def selection(match, second):
    if type(second) is not int or not START <= second < STOP:
        raise ValueError("Outside the practice stream")
    return schedule()[MATCHES.index(match) * (STOP - START) + second - START]


def _clock(t, offset=0):
    return Moment(t, t * 30 + 1 + offset, t * 30 + 2985 + offset)


def _player(s, w):
    """State at tick start. No current or future payment enters the counters."""
    t = s.second
    at = _clock(t)
    args = (s.player, t, at.tick, at.net_tick)
    if t in w.blackout:
        return PlayerSample(*args, "visibility_unknown")
    entity = (SELF, 8 if t >= w.serial_from else 7)
    life = w.respawn if w.respawn and t >= w.respawn else START
    hp, hits = 1000, 52
    for e in w.ledger:
        if e.second >= t:
            break
        if e.kind == "payment" and e.source == SELF:
            hits += 1
        if e.second >= life and e.kind == "hurt":
            hp -= e.amount
    if hp == 0:
        return PlayerSample(*args, "dead", entity)
    return PlayerSample(*args, "located", entity, w.position(t), hp, 215, hits)


@cache
def _units(match, t):
    w = world(match)
    if t in w.blackout:
        return ()
    visible = []
    for u in w.contacts:
        if u.start <= t <= u.stop:
            hp = u.hp - sum(
                e.amount
                for e in w.ledger
                if e.second < t and e.kind == "impact" and e.target == u.target.entity[0]
            )
            visible.append(VisibleUnit(u.target, u.at(t), hp))
    return tuple(visible)


@cache
def observation(s):
    t, match = s.second, s.player.match_id
    if selection(match, t) != s:
        raise ValueError("Not a scheduled observer")
    w = world(match)
    actor = _player(s, w)
    visible = _units(match, t)
    wave = tuple(u.target for u in visible if u.target.kind == "lane")
    focused = min(
        (
            u
            for u in visible
            if u.target in wave and actor.position and dist(actor.position, u.position) <= 650
        ),
        key=lambda u: (u.health, u.target.entity),
        default=None,
    )
    current = {u.target.entity for u in visible}
    history = {}
    # Only contacts actually visible to this observer at a strictly earlier sample.
    for u in w.contacts:
        if (
            u.target.kind != "hero"
            or u.target.team == actor.player.observer_team
            or u.target.entity in current
        ):
            continue
        prior = next(
            (a for a in range(min(u.stop, t - 1), u.start - 1, -1) if a not in w.blackout), None
        )
        if prior is not None:
            seen = _clock(prior)
            history[u.target.entity] = LastSeen(
                u.target, u.at(prior), prior, seen.tick, seen.net_tick
            )
    ready = Readiness((0, 1), 1, True, 0, 90, True) if actor.health else None
    return DecisionPoint(
        actor,
        visible,
        focused.target if focused else None,
        wave,
        CAMP,
        ready,
        tuple(history.values()),
        t not in w.blackout,
    )


def timeline(point):
    return dict(span=30, camps=[asdict(SECOND)], lane=LANE)


def situation(point):
    t = point.actor.second
    match = point.actor.player.match_id
    if point != observation(selection(match, t)):
        raise ValueError("Not an observed practice position")
    now = was = False
    support = seen = None
    for second in range(START, t + 1):
        if second in world(match).blackout:
            was = False
            continue
        us = _units(match, second)
        now = any(u.target.kind == "hero" and u.target.team == 2 for u in us)
        if was and not now:
            support = second
        if now:
            support = None
        was = now
        if any(
            u.target.kind == "neutral" and dist(u.position, CAMP.center) <= CAMP.radius for u in us
        ):
            seen = second
    return Situation(
        point.case_id,
        t,
        "assigned_carry",
        TOWER,
        (-850, -4500),
        (-250, -3400),
        300,
        30 - t % 30,
        60 - t % 60,
        seen,
        support,
        120 - t % 120,
        1 if point.readiness else None,
        ((0, "boots"), (1, "wand")) if point.readiness else None,
    )


def _kind(row, action, target):
    if action:
        return {"release": "attack", "cancel": "attack_cancelled"}.get(row.kind)
    if row.kind == "impact" and target.kind == "neutral":
        return "neutral_damage" if row.source == SELF else "competing_damage"
    if row.kind == "payment" and row.source == SELF:
        return "neutral_gold" if target.kind == "neutral" else "lane_gold"
    return {
        "hurt": "damage_received",
        "death": "death",
        "empty": "camp_empty",
        "clear": "camp_clear",
    }.get(row.kind)


def _project(s, *, action):
    match, t = s.player.match_id, s.second
    w = world(match)
    frames = tuple(observation(selection(match, u)) for u in range(t, min(t + 31, STOP)))
    last = frames[-1].actor
    signals = []
    complete = {
        (h, k)
        for h in HORIZONS
        if h < len(frames)
        for k in AMOUNTS | {"death"}
        if not any(t <= u < t + h and k == kind for u, kind in w.incomplete)
        and not any(t <= u <= t + h for u in w.blackout)
    }
    for entry in w.ledger:
        if not t <= entry.second < last.second:
            continue
        frame = frames[entry.second - t]
        units = {u.target.entity[0]: u.target for u in frame.units}
        target = units[entry.target] if entry.target is not None else None
        kind = _kind(entry, action, target)
        if kind is None:
            continue
        at = _clock(entry.second, entry.tick)
        arrival = _clock(entry.second + entry.receipt, entry.tick)
        known = _clock(arrival.second + entry.confirmation, entry.tick)
        for h in HORIZONS:
            if t + h <= last.second and at.tick <= frames[h].actor.tick < known.tick:
                complete.discard((h, kind))
        if known.tick > last.tick:
            continue
        signals.append(
            Signal(
                s.player,
                frame.actor.entity,
                at,
                known,
                entry.tick,
                kind,
                target,
                entry.amount,
                entry.site,
                received=arrival,
                contributor=units[entry.source] if kind == "competing_damage" else None,
            )
        )
    return Trace(
        frames,
        tuple(sorted(signals, key=lambda e: (e.known.tick, e.occurred.tick, e.ordinal))),
        frozenset() if action else frozenset(complete),
        (SECOND,),
        LANE,
    )


def activity(s):
    return Activity(_project(s, action=True), span=30)


def results(s):
    return Results(_project(s, action=False))
