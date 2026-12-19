"""Invented forks on two perpendicular roads. No timings or amounts from a replay."""

from dota_items.sources.carry_journey_replay import HISTORY, ROLE_AT, START, STOP

from .carry_exit_examples import CAMP, TOWER, _pay, _position, _unit
from .carry_journey_examples import HITS, POSITIONS, _event, _identity
from .carry_response_examples import OFF_MAP, WAVE, _tower

STOPS = tuple(range(675, 1486, 90))
SOON, SLOW, GROVE, DEFEND, ALONE, RETURN, LOST, READY, LATER, CLOSE = STOPS
TOWER_X = 1200
LINE_X = -1580
SIEGE = (3, 4, 6)


def _fight(stop):
    return stop in (SOON, READY)


def _depth(stop):
    return 1100 if stop in (GROVE, DEFEND, CLOSE) else 1650


def _path(stop, d):
    depth = _depth(stop)
    if _fight(stop):
        pts = ((0, 0, 0), (1, 280, 0), (2, 280, 0), (3, 560, 0), (6, 560, 0), (12, 0, depth))
    elif stop in (GROVE, CLOSE):
        pts = ((0, 0, 0), (4, 0, depth))
    elif stop == RETURN:
        pts = ((0, 0, 0), (1, 280, 0), (6, -1100, 0), (8, -1100, 0), (15, 0, depth))
    else:
        pts = ((0, 0, 0), (4, -1100, 0), (6, -1100, 0), (13, 0, depth))
    pts += ((19, 0, depth), (25, 0, 0))
    return tuple(_position([(p[0], p[i]) for p in pts], d) for i in (1, 2))


def _person(i, t, stop, d, gold):
    place = OFF_MAP
    visible = i < 5
    if i == 0:
        place = _path(stop, d)
    elif i == 1:
        place = (_position(((-6, 0), (0, -1500)), d) if stop == ALONE else 0, 0)
    elif i == 5:
        visible = -9 <= d <= -6
        place = (200, 0)
    elif i == 6:
        visible = (stop == RETURN and 1 <= d <= 5) or (stop == LOST and -4 <= d <= -2)
        place = (1900, 0)
    hero = _identity(i, place)
    hero.update(
        entity_index=i + 1,
        entity_serial=1,
        class_name="CDOTA_Unit_Hero_Practice",
        visibility=dict(radiant="visible" if visible else "hidden", dire="visible"),
        max_health=1000,
        max_mana=500,
        mana=350,
        counters=gold.copy() if i == 0 else dict(creep=0, neutral=0),
        movement=dict(moves=[], unknown_slots=[], speed=300, state=0),
    )
    if t == ROLE_AT:
        hero["counters"]["last_hits"] = HITS[i]
    return hero


def _farm(stop):
    if stop in (GROVE, CLOSE):
        return ((4, 14, 27), (6, 14, 36))
    if _fight(stop):
        return ((12, 14, 27), (14, 14, 36))
    extra = 2 if stop == RETURN else 0
    return ((4 + extra, 13, 32), (6 + extra, 13, 39), (13 + extra, 14, 27), (15 + extra, 14, 36))


def _road(stop, d):
    eta = 7 if stop in (SLOW, GROVE, DEFEND) else 0 if stop == READY else 4 if stop == LATER else 2
    towers = []
    units = []
    if -12 <= d <= 15:
        damage = sum(1 for x in SIEGE if d > x) if _fight(stop) else 0
        towers.append(dict(_tower(78, TOWER_X, 1550 - 90 * damage), team=3))
        if stop == DEFEND:
            towers.append(_tower(79, -1550, 1700 - 75 * max(0, min(10, d + 4))))
    if -3 <= d <= eta + 5:
        for i in range(3):
            x = min(750, TOWER_X - 1200 + 300 * (d - eta)) - i * 100
            units.append(dict(_unit(410 + i, x, 2), y=16384))
    for reason in (13, 14):
        until = [s for s, k, _ in _farm(stop) if k == reason] or [9, 10]
        for n, last in enumerate(until):
            if -4 <= d <= last:
                unit = _unit(
                    reason * 20 + n,
                    LINE_X - n * 80 if reason == 13 else 0,
                    3 if reason == 13 else 4,
                )
                units.append(dict(unit, y=16384 + (0 if reason == 13 else _depth(stop) + n * 80)))
    return towers, units


def example():
    history = {
        t: {f"fake-{i}": _identity(i, p) for i, p in enumerate(POSITIONS)}
        for t in range(HISTORY, START)
    }
    events = []
    for stop in STOPS:
        events.extend((_event(stop - 7, 5, 1), _event(stop - 6, 0, 5)))
        if _fight(stop):
            events.extend(_event(stop + d, 0, TOWER) for d in SIEGE)
            events.append(_pay(stop + 7, 38, 9))
        for d, k, v in _farm(stop):
            events.extend((_event(stop + d, 0, WAVE if k == 13 else CAMP), _pay(stop + d, v, k)))
    frames = {}
    gold = dict(creep=0, neutral=0)
    for t in range(START, STOP):
        stop = min(STOPS, key=lambda s: abs(s - t))
        d = t - stop
        towers, units = _road(stop, d)
        frames[t] = dict(
            t=t,
            tick=t * 30,
            heroes={f"fake-{i}": _person(i, t, stop, d, gold) for i in range(10)},
            objectives=towers,
            units=units,
            camps=[],
            fountains=[dict(team=2, x=16384 - 5800, y=16384)],
        )
        for s, k, v in _farm(stop):
            if s == d:
                gold["creep" if k == 13 else "neutral"] += v
    return history, frames, sorted(events, key=lambda e: e["tick"])
