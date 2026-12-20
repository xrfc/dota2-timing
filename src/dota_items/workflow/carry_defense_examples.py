"""Constructed position-one drills. No replay-derived timings, routes or receipts."""

from dota_items.sources.carry_journey_replay import HISTORY, START, STOP

from . import carry_relay_examples as road
from .carry_exit_examples import CAMP, _unit
from .carry_journey_examples import POSITIONS, _event, _identity
from .carry_response_examples import OFF_MAP, WAVE, _gear, _tower

STOPS = tuple(range(660, 1441, 60))
(
    SAVE,
    COVER,
    TRADE,
    FARM,
    ALTERNATE,
    TRAP,
    SHORT,
    COOLING,
    PENDING,
    INCOMING,
    FOG,
    RELIEF,
    CONFLICT,
    RECOVER,
) = STOPS
SECOND = (-4100, 2050)
PUSH = (1800, -3080)
DEFENDER = (-2450, -220)
ENEMY_TOWER = "npc_dota_badguys_tower1_bot"
CASTS = (SAVE, PENDING, ALTERNATE, RELIEF)
PUSHES = (TRADE, CONFLICT)
BLEEDING = (SAVE, PENDING, ALTERNATE, TRAP, COVER, COOLING, FOG, RELIEF, CONFLICT)
RESPONSES = (SAVE, COVER, PENDING, TRADE, CONFLICT)
HARVEST = (COVER, FARM, INCOMING, RECOVER)


def _eta(stop):
    return {SHORT: 5, RELIEF: 0, RECOVER: 15}.get(stop, 10)


def _spot(i, stop, d):
    if stop in RESPONSES and d <= -10:
        if i == 0:
            return road._between((4200, -3700), (1800, -3700), d + 20, 6)
        if i in (3, 6):
            return 1800, -3700
    if i == 0:
        if d < 0:
            return road._actor(road.EMPTY, d + 1)
        if stop in CASTS and stop != PENDING and d >= 5:
            landing = SECOND if stop == ALTERNATE else road.OWN
            return road._towards(landing, road.ENTRY, d - 5)
        if stop in HARVEST and stop != FARM:
            return road._towards(road.FIRST, road.APPROACH, d)
        if stop in PUSHES:
            return road._towards(road.FIRST, (1800, -2500), d)
        return road.FIRST
    if i == 1:
        x, y = road.ENTRY
        gone = min(10, max(0, d + 1))
        if stop == RECOVER and d >= 2:
            gone = max(0, 5 - d)
        return x + 400 * gone, y
    if i == 2:
        x, y = road.ENTRY
        if stop == COVER:
            return x - 150, y
        if stop == INCOMING:
            return x - max(0, 2400 - 300 * max(0, d + 2)), y
        if stop in PUSHES:
            return (2100, -2210)
    if i == 5:
        return DEFENDER
    return OFF_MAP


def _hero(i, t, stop, d, totals):
    person = road._hero(i, t, road.EMPTY, d, totals)
    seen = i < 5 or i == 5 and (stop in (TRAP, ALTERNATE) and d >= 0 or stop == FOG and d == 0)
    seen |= stop in RESPONSES and i == 6 and -19 <= d <= -16
    person["visibility"]["radiant"] = "visible" if seen else "hidden"
    if i == 0:
        kit = _gear(0, d)
        kit["speed"] = 400
        if stop == COOLING:
            kit["moves"][0].update(cooldown=max(0, 17 - d))
        if stop in CASTS and d > 0:
            kit["moves"][0].update(cooldown=75 - d, charges=0)
            person["mana"] -= 75
        person["movement"] = kit
    return road._placed(person, _spot(i, stop, d))


def _board(stop, d):
    until = _eta(stop)
    hp = 620 if stop in (INCOMING, SHORT) else 1750
    if stop in BLEEDING:
        hp -= 40 * min(11, max(0, d + 4))
    goals = [road._placed(_tower(81, 0, hp), road.OWN)]
    units = []
    if stop == ALTERNATE:
        goals.append(road._placed(_tower(84, 0, 1950), SECOND))
    if stop in PUSHES:
        opposite = 1720 - 80 * min(13, max(0, d + 5))
        goals.append(road._placed(dict(_tower(82, 0, opposite), team=3), PUSH))
        units.append(road._placed(_unit(106, 0, 2), (1550, -2650)))
    if -11 <= d <= -8:
        units.append(road._placed(_unit(400, 0, 3), (1800, -3650)))
    if -8 <= d <= (4 if stop == FARM else -2):
        units.append(road._placed(_unit(401, 0, 4), road.FIRST))
    if -6 <= d <= 7:
        for i in range(2):
            if d <= 3 or i == 0:
                units.append(
                    road._placed(_unit(402 + i, 0, 4), (road.NEXT[0] + i * 60, road.NEXT[1]))
                )
    if -4 <= d <= until + 8:
        x, y = road.ENTRY
        for i in range(3):
            if d <= until + i + 6:
                p = x, y + max(-400, 200 * (until - d)) + i * 80
                units.append(road._placed(_unit(411 + i, 0, 3), p))
    return goals, units


def _events():
    events = []
    for t in STOPS:
        events.extend(
            [_event(t - 8, 0, WAVE), _event(t - 2, 0, CAMP), road._earn(t - 2, 0, 14, 21)]
        )
        if t in RESPONSES:
            events.extend([_event(t - 19, 6, 3), _event(t - 16, 0, 6)])
        if t in CASTS:
            events.append(dict(_event(t, 0, 0, "ITEM"), inflictor_name="item_tpscroll"))
        if t in HARVEST:
            events.extend([_event(t + 3, 0, CAMP), road._earn(t + 3, 0, 14, 28)])
            if t != FARM:
                events.extend([_event(t + 6, 0, CAMP), road._earn(t + 6, 0, 14, 35)])
        if t in PUSHES:
            events.extend([_event(t + 3, 0, ENEMY_TOWER), _event(t + 5, 0, ENEMY_TOWER)])
        if t in (SAVE, ALTERNATE, RELIEF, COVER, INCOMING, RECOVER):
            i = 2 if t in (COVER, INCOMING) else 1 if t == RECOVER else 0
            s = t + max(_eta(t), 6)
            events.extend([_event(s, i, WAVE), road._earn(s, i, 13, 43)])
        if t == SAVE:
            events.extend([road._earn(t + 2, 0, 9, 18), road._earn(t + 10, 0, 13, 32)])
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
        stop = min(STOPS, key=lambda x: abs(t - x))
        d = t - stop
        towers, units = _board(stop, d)
        frames[t] = dict(
            t=t,
            tick=30 * t,
            heroes={f"fake-{i}": _hero(i, t, stop, d, totals) for i in range(10)},
            objectives=towers,
            units=units,
            camps=[road._placed({}, q) for q in (road.FIRST, road.NEXT)],
            fountains=[road._placed(dict(team=2), road.HOME)],
        )
        for e in events:
            if e["t"] == t and e["log_type"] == "GOLD" and e["gold_reason"] in (13, 14):
                totals[int(e["target_name"].split("-")[1])][
                    "creep" if e["gold_reason"] == 13 else "neutral"
                ] += e["value"]
    return history, frames, events
