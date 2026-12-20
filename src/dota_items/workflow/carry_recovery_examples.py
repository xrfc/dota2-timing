"""Controlled classroom contrasts. Shared geometry is intentional. No replay input."""

from dota_items.sources.carry_journey_replay import HISTORY, START, STOP

from . import carry_relay_examples as road
from .carry_defense_examples import ENEMY_TOWER
from .carry_exit_examples import CAMP, _unit
from .carry_journey_examples import POSITIONS, _event, _identity
from .carry_response_examples import OFF_MAP, WAVE, _tower

CONTACTS = tuple(range(630, 1471, 60))
(
    PAID,
    UNPAID,
    ESCORT,
    WALK,
    SIEGE,
    AGAIN,
    HURT,
    SHARED,
    CHANGE,
    DEFEND,
    CROWD,
    LATER,
    BYSTANDER,
    FAST,
    MISSING,
) = CONTACTS
END = STOP - 2
CAMP_SITE = (0, -1550)


def _moment(t):
    s = min((*CONTACTS, END), key=lambda u: abs(t - u))
    return s, t - s


def _person(i, t, s, d, totals):
    row = road._hero(i, t, road.EMPTY, -20, totals)
    point = OFF_MAP
    if i == 0:
        point = (0, 0)
        if s == WALK:
            point = (0, -300 * max(0, min(4, d - 6, 18 - d)))
        if s == SIEGE:
            point = (300 * max(0, min(4, d - 7, 19 - d)), 0)
        if s == HURT and 1 <= d <= 11:
            row["health"] = 260
        if s == MISSING and d == 8:
            row["visibility"]["radiant"] = "unknown"
    elif i == 1 and -2 <= d <= 16:
        point = (0, 500)
        if s == ESCORT:
            point = (-min(1600, 500 + max(0, d) * 250), 0)
            row["health"] = 650 - 100 * sum(d > u for u in (0, 5, 8))
        if s == SHARED:
            point = (500, 0)
    elif i == 5 and (-1 <= d <= 0 or (s == AGAIN and d == 6)):
        point = (-350, 0)
        row["visibility"]["radiant"] = "visible"
    elif i == 6 and s == ESCORT and 5 <= d <= 8:
        point = (-2000, 0)
        row["visibility"]["radiant"] = "visible"
    return road._placed(row, point)


def _board(s, d):
    towers, units = [], []
    if -5 <= d <= -3:
        units.append(_unit(s + 3000, 250, 4))
    if not 0 <= d <= 16:
        return towers, units
    if s != WALK:
        lane = _unit(s, 500, 3)
        if s == CHANGE and d >= 9:
            lane["entity_serial"] += 1
        if s == CROWD:
            units.append(_unit(s + 1, 600, 3))
        if s == SIEGE:
            towers = [
                road._placed(dict(_tower(81, 0, 1800 - 30 * d), team=3), (0, 1100)),
                _tower(80, 2650, 1950),
            ]
            units.append(road._placed(_unit(s + 1, 0, 2), (0, 1000)))
            lane = road._placed(lane, (650 + 200 * min(d - 6, 4), 0))
        if s == DEFEND:
            towers = [_tower(80, 1520, 1800 - 50 * d)]
        units.append(lane)
    if s in (WALK, SHARED, SIEGE):
        pos = (0, -500) if s == SHARED else CAMP_SITE
        units.append(road._placed(_unit(s + 2, 0, 4), pos))
    return towers, units


def _events():
    events = [_event(END, 5, 0)]
    for s in CONTACTS:
        if s != PAID:
            events.extend([_event(s - 4, 0, CAMP), road._earn(s - 4, 0, 14, 21)])
        events.append(_event(s, 0, 5) if s != BYSTANDER else _event(s, 5, 1))
        if s == ESCORT:
            events.extend([_event(s, 5, 1), _event(s + 5, 6, 1), _event(s + 8, 6, 1)])
        if s == AGAIN:
            events.append(_event(s + 6, 5, 0))
        if s == SIEGE:
            events.extend(_event(s + d, 0, ENEMY_TOWER) for d in (4, 6))
        if s == SHARED:
            events.extend(_event(s + d, 1, WAVE) for d in (5, 7, 9))
        if s == HURT:
            events.append(_event(s, 5, 0))
        when = s + {FAST: 2, WALK: 10, SHARED: 9}.get(s, 11)
        jungle = s in (WALK, SHARED)
        events.append(_event(when, 0, CAMP if jungle else WAVE))
        if s == UNPAID:
            continue
        if s == LATER:
            events.extend([road._earn(when, 0, 9, 70), _event(when + 3, 0, WAVE)])
            when += 3
        events.append(road._earn(when + 1, 0, 14 if jungle else 13, 24 if jungle else 41))
    return sorted(events, key=lambda e: e["tick"])


def example():
    history = {
        t: {f"fake-{i}": _identity(i, p) for i, p in enumerate(POSITIONS)}
        for t in range(HISTORY, START)
    }
    frames = {}
    events = _events()
    totals = [dict(creep=0, neutral=0) for _ in range(10)]
    for t in range(START, STOP):
        s, d = _moment(t)
        towers, units = _board(s, d)
        frames[t] = dict(
            t=t,
            tick=30 * t,
            heroes={f"fake-{i}": _person(i, t, s, d, totals) for i in range(10)},
            objectives=towers,
            units=units,
            camps=[road._placed({}, CAMP_SITE)],
            fountains=[road._placed(dict(team=2), road.HOME)],
        )
        for e in events:
            if e["t"] == t and e["log_type"] == "GOLD" and e["gold_reason"] in (13, 14):
                totals[0]["creep" if e["gold_reason"] == 13 else "neutral"] += e["value"]
    return history, frames, events
