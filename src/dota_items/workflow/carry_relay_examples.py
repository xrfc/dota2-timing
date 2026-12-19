"""Invented two-lane exercises. Timestamps, amounts and geometry are classroom choices."""

from math import dist

from dota_items.sources.carry_journey_replay import HISTORY, ROLE_AT, START, STOP

from .carry_exit_examples import CAMP, _unit
from .carry_journey_examples import HITS, POSITIONS, _event, _identity
from .carry_response_examples import OFF_MAP, WAVE, _tower

STOPS = tuple(range(660, 1441, 60))
(
    MORE,
    BACK,
    SPLIT,
    TURN,
    CLOSING,
    PASS,
    WEAK,
    CONTEST,
    PRESSURE,
    PUSH,
    FOG,
    REPLACE,
    BATTLE,
    EMPTY,
) = STOPS

HOME = (-6100, -6150)
FIRST = (1800, -1500)
NEXT = (3000, -1500)
APPROACH = (2550, -1500)
ENTRY = (-2450, 2050)
OWN = (-2450, 850)
FAR = (4700, -4600)
HELD = (SPLIT, TURN, WEAK, PUSH, FOG, EMPTY)
DETOUR = (MORE, PASS)
RETURN = (BACK, TURN, WEAK, PRESSURE, REPLACE)
STAY = (SPLIT, CLOSING, PUSH, FOG, EMPTY)
RECEIVER = (SPLIT, CLOSING, PUSH, FOG, EMPTY)


def _eta(stop):
    return 16 if stop in (*HELD, BACK, REPLACE) else 22


def _between(a, b, d, seconds):
    u = max(0, min(1, d / seconds))
    return tuple(round(x + (y - x) * u) for x, y in zip(a, b, strict=True))


def _towards(a, b, d):
    return _between(a, b, d, max(1, dist(a, b) / 400))


def _actor(stop, d):
    if d < 0:
        return _between((1800, -3700), FIRST, d + 8, 6)
    if stop in DETOUR:
        leave = 6 if stop == MORE else 13
        if d < leave:
            return _between(FIRST, APPROACH, d, 2)
        return _towards(APPROACH, ENTRY, d - leave)
    if stop in RETURN:
        if stop == TURN:
            return _towards((2120, -1500), ENTRY, d - 1) if d else FIRST
        return _towards(FIRST, ENTRY, d)
    if stop in (*STAY, BATTLE) and stop != EMPTY:
        return _between(FIRST, APPROACH, d, 2)
    return FIRST


def _teammate(stop, d):
    x, y = ENTRY
    if stop == TURN and d >= 1:
        return x + min(4000, d * 400), y
    if stop in HELD:
        return ENTRY
    if stop in (CLOSING, PASS):
        delta = 0 if stop == PASS else min(2400, max(-1200, d * 300))
        return x + 2400 - delta, y
    return FAR


def _spot(i, stop, d):
    if i == 0:
        return _actor(stop, d)
    if i == 1:
        return _teammate(stop, d)
    if i == 2 and stop == PUSH:
        return (1800, -2450)
    if i == 5:
        if stop == CONTEST:
            return ENTRY
        if stop == FOG:
            return (4100, -1500)
        if stop == BATTLE:
            return (2600, -1550)
    return OFF_MAP


def _hero(i, t, stop, d, totals):
    row = _identity(i, _spot(i, stop, d))
    seen = i < 5 or (
        i == 5
        and (stop == CONTEST or (stop == FOG and -4 <= d < 0) or (stop == BATTLE and 8 <= d < 11))
    )
    row.update(
        entity_index=i + 1,
        entity_serial=1,
        class_name="CDOTA_Unit_Hero_Classroom",
        visibility=dict(radiant="visible" if seen else "hidden", dire="visible"),
        max_health=1000,
        max_mana=600,
        mana=430,
        counters=totals[i].copy(),
        movement=dict(moves=[], unknown_slots=[], speed=400, state=0),
    )
    if stop == WEAK and i == 1:
        row["health"] = 280
    if t == ROLE_AT:
        row["counters"]["last_hits"] = HITS[i]
    return row


def _placed(row, point):
    return dict(row, x=16384 + point[0], y=16384 + point[1])


def _road(stop, d):
    until = _eta(stop)
    towers = [_placed(_tower(81, 0, 1750), OWN)]
    if stop == PASS:
        towers[0]["health"] -= 60 * min(3, max(0, d - until))
    if stop == PRESSURE:
        towers[0]["health"] -= 50 * min(7, max(0, d + 4))
    units = []
    if stop == PUSH:
        hp = 1500 - 70 * min(10, max(0, d + 5))
        towers.append(_placed(dict(_tower(82, 0, hp), team=3), (1800, -3070)))
        units.append(_placed(_unit(106, 0, 2), (1550, -2650)))
    if -10 <= d <= -7:
        units.append(_placed(_unit(400, 0, 3), (1800, -3650)))
    if -7 <= d <= -1:
        units.append(_placed(_unit(401, 0, 4), FIRST))
    if stop != EMPTY and -4 <= d <= (10 if stop == PASS else 6):
        for i in range(2):
            if d <= 2 and i == 1 or i == 0:
                units.append(_placed(_unit(402 + i, 0, 4), (NEXT[0] + i * 60, NEXT[1])))
    if -3 <= d <= until + 3:
        x, y = ENTRY
        for i in range(3):
            unit = _unit(411 + i, 0, 3)
            if stop == REPLACE and d >= 2:
                unit["entity_serial"] += 1
            if d <= until + i + 1:
                units.append(_placed(unit, (x, y + max(-400, 200 * (until - d)) + i * 80)))
    return towers, units


def _earn(t, i, reason, value, *, offset=4):
    return dict(_event(t, i, i, "GOLD"), tick=30 * t + offset, value=value, gold_reason=reason)


def _events():
    out = []
    for t in STOPS:
        out.extend([_event(t - 7, 0, WAVE), _event(t - 1, 0, CAMP), _earn(t - 1, 0, 14, 21)])
        if t in (*DETOUR, *STAY, BATTLE) and t != EMPTY:
            out.extend(
                [
                    _event(t + 2, 0, CAMP),
                    _earn(t + 2, 0, 14, 26),
                    _event(t + 5, 0, CAMP),
                    _earn(t + 5, 0, 14, 31),
                ]
            )
        if t in (*RETURN, MORE, *RECEIVER):
            i = 1 if t in RECEIVER else 0
            s = t + _eta(t)
            out.extend(
                [
                    _event(s, i, WAVE),
                    _earn(s, i, 13, 43),
                    _event(s + 1, i, WAVE),
                    _earn(s + 1, i, 13, 34),
                ]
            )
        if t == MORE:
            out.extend([_earn(t + 1, 0, 9, 17), _earn(t + 2, 0, 14, 15)])
        if t == BATTLE:
            out.extend([_event(t + 8, 5, 0), _earn(t + 8, 0, 9, 67)])
    return sorted(out, key=lambda e: e["tick"])


def example():
    history = {
        t: {f"fake-{i}": _identity(i, p) for i, p in enumerate(POSITIONS)}
        for t in range(HISTORY, START)
    }
    frames = {}
    events = _events()
    totals = [dict(creep=0, neutral=0) for _ in range(10)]
    for t in range(START, STOP):
        stop = min(STOPS, key=lambda x: abs(t - x))
        d = t - stop
        towers, units = _road(stop, d)
        frames[t] = dict(
            t=t,
            tick=30 * t,
            heroes={f"fake-{i}": _hero(i, t, stop, d, totals) for i in range(10)},
            objectives=towers,
            units=units,
            camps=[_placed({}, q) for q in (FIRST, NEXT)],
            fountains=[_placed(dict(team=2), HOME)],
        )
        for e in events:
            if e["t"] == t and e["log_type"] == "GOLD" and e["gold_reason"] in (13, 14):
                totals[int(e["target_name"].split("-")[1])][
                    "creep" if e["gold_reason"] == 13 else "neutral"
                ] += e["value"]
    return history, frames, events
