"""Public departure exercise on the original transition clock.

The source is one invented, absolute-time record per observer. Adjacent prompts
are slices of it, never continuations of unrelated exercises. All distances,
resources, combat observations and timers below are exercise inputs only.
"""

from functools import cache
from math import dist

from dota_items.contracts.decision_case import (
    Camp,
    DecisionPoint,
    LastSeen,
    Readiness,
    RecordedOrder,
    Target,
    VisibleUnit,
)
from dota_items.contracts.decision_context import Situation
from dota_items.contracts.decision_match import MATCHES, clock, player, site
from dota_items.contracts.decision_trace import (
    AMOUNTS,
    HORIZONS,
    Activity,
    Moment,
    Results,
    Signal,
    Trace,
)
from dota_items.contracts.transition_player import PlayerSample

from .decision_case import Selection

_HERO = (100, 7)
_NEUTRAL = Target((411, 100), 4, "neutral")


@cache
def schedule():
    return tuple(Selection(player(m), t) for t in (715, 716) for m in MATCHES)


def topics():
    return {str(s.player.match_id): {"exit": s.selection_id} for s in schedule() if s.second == 715}


def _check(s):
    if type(s) is not Selection or s not in schedule():
        raise ValueError("Unscheduled departure observation")


def _walk(start, end, elapsed, duration):
    steps = min(max(0, elapsed), duration)
    return tuple(a + (b - a) * steps // duration for a, b in zip(start, end, strict=True))


def _position(p, t):
    lane = site(p, "lane")
    if p.match_id == 406:
        return lane
    if p.match_id == 407:
        return _walk(lane, site(p, "other"), t - 717, 16)
    if p.match_id == 409:
        return _walk(lane, site(p, "base"), t - 717, 23)
    if p.match_id == 408 and t >= 740:
        return site(p, "base")
    camp = site(p, "camp")
    return _walk(lane, camp, t - 717, 3) if t <= 722 else _walk(camp, lane, t - 722, 3)


def _actor(p, t):
    m = p.match_id
    if m == 410 and t == 723:
        return PlayerSample(p, t, None, None, "missing_frame")
    at = p, *clock(t)
    if m == 403:
        return PlayerSample(*at, "missing_entity_manager")
    if m == 408 and 722 <= t < 740:
        return PlayerSample(*at, "dead", _HERO)
    hp, mana, hits = 1200, 485, 72
    if m == 409:
        recovery = max(0, t - 740)
        hp, mana = 386 + 100 * recovery, 85 + 50 * recovery
    if m in (401, 402, 404, 405, 410):
        hits += (t >= 722) + (t >= 735)
    return PlayerSample(*at, "located", _HERO, _position(p, t), hp, mana, hits)


def _lane(p, t):
    """The lane anchor and the two registered groups are independent observations."""
    own = p.observer_team
    sign = 1 if own == 2 else -1
    if t <= 725:
        x, y = site(p, "lane")
        drift = max(0, t - 717) * 95 if p.match_id == 406 else 0
        for n in range(3):
            target = Target((341 + n, 100), 5 - own, "lane")
            xy = x + sign * (330 + 100 * n + drift), y + sign * 40 * n
            yield VisibleUnit(target, xy, 302 - n * 18)
        for n in range(2):
            target = Target((345 + n, 100), own, "lane")
            yield VisibleUnit(target, (x - sign * (190 + 80 * n), y), 346)
    elif 733 <= t <= 737:
        other = p.match_id == 407
        x, y = site(p, "other" if other else "lane")
        group = 102 if other else 101
        if t <= 734 or p.match_id in (406, 407, 408, 409):
            yield VisibleUnit(Target((361, group), 5 - own, "lane"), (x + sign * 325, y), 72)
        yield VisibleUnit(Target((362, group), 5 - own, "lane"), (x + sign * 440, y), 248)


def _frame(p, t):
    who = _actor(p, t)
    camp = Camp(9, site(p, "camp"), 180)
    if who.tick is None or who.entity is None:
        return DecisionPoint(who, (), None, camp=camp, unit_feed=False)
    own = p.observer_team
    units = [VisibleUnit(Target((200, 3), own, "hero"), site(p, "retreat"), 595)]
    rival = Target((210, 5), 5 - own, "hero")
    history = ()
    if p.match_id == 408 and 720 <= t <= 721:
        units.append(VisibleUnit(rival, site(p, "camp"), 770))
    elif p.match_id != 409:
        seen = p.match_id == 408 and t > 721
        xy = site(p, "camp" if seen else "flank")
        history = (LastSeen(rival, xy, *clock(721 if seen else 711)),)
    group = tuple(_lane(p, t))
    units.extend(group)
    wave = tuple(u.target for u in group if u.target.team != own)
    if p.match_id != 409 and (t <= 721 or p.match_id in (406, 407, 408)):
        units.append(VisibleUnit(_NEUTRAL, camp.center, 310))
    ready = Readiness((0, 1), 1, True, 0, 65, True) if who.health is not None else None
    return DecisionPoint(
        who,
        tuple(units),
        wave[0] if wave and who.position else None,
        wave,
        camp,
        ready,
        history,
    )


def observation(s):
    _check(s)
    return _frame(s.player, s.second)


def situation(point):
    a = point.actor
    p, t = a.player, a.second
    if point != observation(Selection(p, t)):
        raise ValueError("Wrong starting observation for the departure setting")
    visible = a.entity is not None
    stock = any(
        u.target.kind == "neutral" and dist(u.position, point.camp.center) <= point.camp.radius
        for u in point.units
    )
    return Situation(
        point.case_id,
        t,
        "assigned_carry",
        tower=site(p, "tower") if visible and p.match_id != 402 else None,
        retreat=site(p, "retreat") if visible else None,
        flank=site(p, "flank") if visible else None,
        speed=320 if visible else None,
        next_wave_eta=733 - t if visible else None,
        refresh_eta=720 - t if visible else None,
        camp_seen=t if stock else None,
        support_departed=None,
        objective_eta=None,
        escape_slot=1 if visible else None,
        items=((0, "boots"), (1, "wand")) if visible else None,
    )


def _samples(s, span):
    return tuple(_frame(s.player, t) for t in range(s.second, s.second + span + 1))


def lane_center(p):
    # The stationary control explicitly tracks a moving group. Other prompts
    # keep the fixed lane station even if some of its original members vanish.
    return None if p.match_id == 406 else site(p, "lane")


def _signal(p, ordinal, kind, when, *, target=None, amount=None, received=None, known=None):
    t, step = when
    return Signal(
        p,
        _HERO,
        Moment(*clock(t, step)),
        Moment(*clock(*(known or (t, step + 3)))),
        ordinal,
        kind,
        target,
        amount,
        camp_site=9 if kind == "camp_clear" else None,
        received=Moment(*clock(*(received or (t, step + 1)))),
    )


def activity(s):
    _check(s)
    p = s.player
    if p.match_id == 403:
        return None
    # The old contract has a 12 s maximum. Supply only 10 s to this exercise.
    frames = _samples(s, 10)
    origin = frames[0]
    binding = origin.case_id, p, _HERO, *clock(717, 4)
    signals = ()
    if p.match_id == 406:
        order = RecordedOrder(*binding, "attack", target=origin.focus)
    else:
        place = {407: "other", 409: "base"}.get(p.match_id, "camp")
        order = RecordedOrder(*binding, "move", destination=site(p, place))
        if place == "camp":
            signals = (_signal(p, 2, "attack", (720, 7), target=_NEUTRAL),)
    return Activity(Trace(frames, signals, lane_center=lane_center(p)), order)


def _outcomes(p):
    if p.match_id == 408:
        rival = Target((210, 5), 5 - p.observer_team, "hero")
        yield _signal(p, 101, "damage_received", (721, 4), target=rival, amount=1200)
        yield _signal(p, 102, "death", (721, 9), known=(722, 0))
    elif p.match_id not in (406, 407, 409):
        yield _signal(p, 101, "neutral_damage", (721, 3), target=_NEUTRAL, amount=310)
        yield _signal(p, 102, "neutral_gold", (721, 10), target=_NEUTRAL, amount=32)
        yield _signal(p, 103, "camp_clear", (722, 2))
        yield _signal(
            p,
            104,
            "lane_gold",
            (734, 12),
            target=Target((361, 101), 5 - p.observer_team, "lane"),
            amount=29 if p.match_id == 405 else 41,
            received=(735, 3),
            known=(735, 9),
        )


def results(s):
    _check(s)
    p = s.player
    if p.match_id == 403:
        return None
    frames = _samples(s, 30)
    signals = tuple(_outcomes(p))
    complete = frozenset(
        (span, kind)
        for span in HORIZONS
        if all(f.actor.tick is not None for f in frames[: span + 1])
        for kind in AMOUNTS | {"death"}
        if not any(
            e.kind == kind and e.occurred.tick <= frames[span].actor.tick < e.known.tick
            for e in signals
        )
    )
    return Results(Trace(frames, signals, complete, lane_center=lane_center(p)))
