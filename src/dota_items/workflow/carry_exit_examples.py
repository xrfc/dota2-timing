"""A fictional road and paired situations. Never populated from a replay."""

from itertools import pairwise

from dota_items.sources.carry_journey_replay import HISTORY, ROLE_AT
from dota_items.sources.carry_response_replay import START, STOP

from .carry_journey_examples import HITS, POSITIONS, _event, _identity
from .carry_response_examples import OFF_MAP, WAVE, _tower

SCREEN, CHASE, PUSH, FARM, DIVE, SITE, GUARD, FAR = range(660, 1361, 100)
CUT = STOP - 4
STOPS = (SCREEN, CHASE, PUSH, FARM, DIVE, SITE, GUARD, FAR, CUT)
CAMP = "npc_dota_neutral_exercise"
TOWER = "npc_dota_badguys_tower1_bot"
HOME = -5800
LEFT = -2700
# stop, relative second, category, amount and resource location.
PAYDAYS = (
    (SCREEN, -14, CAMP, 28, LEFT),
    (SCREEN, 15, CAMP, 24, LEFT),
    (SCREEN, 19, CAMP, 26, LEFT),
    (CHASE, 28, WAVE, 31, LEFT),
    (CHASE, 33, WAVE, 37, LEFT),
    (PUSH, 6, WAVE, 41, 0),
    (PUSH, 25, CAMP, 20, LEFT),
    (PUSH, 29, CAMP, 22, LEFT),
    (FARM, -14, CAMP, 28, LEFT),
    (FARM, 13, CAMP, 24, LEFT),
    (FARM, 17, CAMP, 26, LEFT),
    (GUARD, 21, WAVE, 32, LEFT),
    (GUARD, 24, WAVE, 34, LEFT),
)
PATHS = {
    SCREEN: ((-14, LEFT), (-3, -200), (4, -200), (13, LEFT)),
    CHASE: ((0, -2100), (10, 900), (14, 900), (26, LEFT)),
    PUSH: ((-14, LEFT), (-3, -150), (12, -150), (23, LEFT)),
    FARM: ((-14, LEFT), (-3, -150), (3, -150), (12, LEFT)),
    DIVE: ((0, -2100), (10, 900)),
    SITE: ((0, -2100), (5, -600)),
    GUARD: ((0, -200), (7, -200), (17, LEFT)),
    FAR: ((0, -5000), (25, -3600)),
    CUT: ((0, -1200), (4, 0)),
}


def _position(waypoints, d):
    if d <= waypoints[0][0]:
        return waypoints[0][1]
    for (a, x), (b, y) in pairwise(waypoints):
        if d <= b:
            return round(x + (d - a) * (y - x) / (b - a))
    return waypoints[-1][1]


def _hero(i, t, stop, d, gold):
    place = OFF_MAP
    if i == 0:
        place = (_position(PATHS[stop], d), 0)
    elif i == 1:
        x = 0
        if stop == SCREEN:
            x = _position(((-2, -200), (0, -600), (4, -1400), (16, LEFT)), d)
        if stop == SITE:
            x = _position(((0, 0), (6, 1800)), d)
        place = (x, 0)
    elif i == 5:
        x = _position(((1, -650), (14, 2860)), d) if stop in (CHASE, DIVE) else 250
        place = (x, 0)
    elif i == 6 and stop == CHASE and 13 <= d <= 16:
        place = (1040, 0)
    row = _identity(i, place)
    through = {CHASE: 10, DIVE: 11, SCREEN: 4, GUARD: 5, CUT: 5}.get(stop, 2)
    seen = i < 5 or (i == 5 and -4 <= d <= through) or (i == 6 and place != OFF_MAP)
    row.update(
        entity_index=i + 1,
        entity_serial=1,
        class_name="CDOTA_Unit_Hero_Exercise",
        visibility=dict(radiant="visible" if seen else "hidden", dire="visible"),
        max_health=1000,
        max_mana=500,
        mana=350,
        counters=gold.copy() if i == 0 else dict(creep=0, neutral=0),
        movement=dict(moves=[], unknown_slots=[], speed=300, state=0),
    )
    if i == 1 and d >= 0:
        row["health"] = 330 if stop == SCREEN else 890
    if i == 5 and stop in (DIVE, CHASE):
        row["health"] = 310
    if stop == DIVE and i == 0:
        if 4 <= d < 11:
            row["health"] = 270
        if 11 <= d <= 28:
            row.update(health=0, life_state=2)
    if t == ROLE_AT:
        row["counters"]["last_hits"] = HITS[i]
    return row


def _unit(index, x, team):
    kind = "Neutral" if team == 4 else "Lane"
    return dict(
        entity_index=index,
        entity_serial=1,
        team=team,
        class_name="CDOTA_BaseNPC_Creep_" + kind,
        x=16384 + x,
        y=16484,
        visibility=dict(radiant="visible", dire="hidden"),
        life_state=0,
        health=240,
    )


def _road(stop, d):
    towers = []
    units = [
        _unit(200 + i, x, 4 if name == CAMP else 3)
        for i, (case, second, name, _, x) in enumerate(PAYDAYS)
        if stop == case and second - 9 <= d <= second
    ]
    if stop in (PUSH, FARM) and -3 <= d <= 12:
        towers.append(dict(_tower(90, 350, 1800 - 75 * max(0, d - 8)), team=3))
        if stop == PUSH and d >= 8:
            units.extend([_unit(140, 220, 2), _unit(141, 260, 2)])
    if stop == GUARD:
        towers.append(_tower(87, -250, 1900 - 80 * min(6, max(0, d + 2))))
    if stop in (CHASE, DIVE) and d >= 7:
        towers.append(dict(_tower(88, 1050, 1800), team=3))
    return towers, units


def _pay(t, value, reason):
    return dict(_event(t, 0, 0, "GOLD"), tick=30 * t + 4, value=value, gold_reason=reason)


def _actions():
    events = [_event(at - 1, 5, 1) for at in STOPS]
    for stop in (CHASE, DIVE):
        events.extend(_event(stop + d, 0, 5) for d in (3, 5, 6, 8))
    events.extend(
        (
            _event(SCREEN, 0, 5),
            _event(SCREEN + 1, 5, 0),
            _event(SCREEN + 2, 0, 5),
            _event(SCREEN + 3, 5, 0),
            _event(CHASE + 14, 6, 0),
            _event(PUSH + 1, 0, 5),
            _event(FARM + 1, 0, 5),
            _pay(PUSH + 3, 65, 9),
            _event(DIVE + 3, 5, 0),
            _event(DIVE + 10, 0, 5),
            _event(DIVE + 10, 5, 0),
            _event(DIVE + 10, 5, 0, "DEATH"),
            _event(GUARD + 1, 5, 1),
            _event(GUARD + 3, 5, 1),
            _event(CUT + 1, 0, 5),
            _event(CUT + 2, 5, 0),
        )
    )
    events.extend(_event(PUSH + d, 0, TOWER) for d in (8, 9, 10, 12))
    events.extend(_event(DIVE + d, TOWER, 0) for d in (8, 9, 10))
    for at, d, name, value, _ in PAYDAYS:
        events.extend((_event(at + d, 0, name), _pay(at + d, value, 14 if name == CAMP else 13)))
    return sorted(events, key=lambda r: r["tick"])


def example():
    history = {
        t: {f"fake-{i}": _identity(i, pos) for i, pos in enumerate(POSITIONS)}
        for t in range(HISTORY, START)
    }
    frames = {}
    gold = dict(creep=0, neutral=0)
    for t in range(START, STOP):
        stop = min(STOPS, key=lambda x: abs(x - t))
        d = t - stop
        towers, units = _road(stop, d)
        frames[t] = dict(
            t=t,
            tick=t * 30,
            heroes={f"fake-{i}": _hero(i, t, stop, d, gold) for i in range(10)},
            units=units,
            objectives=towers,
            camps=[],
            fountains=[dict(team=2, x=16384 + HOME, y=16384)],
        )
        for case, offset, name, value, _ in PAYDAYS:
            if t == case + offset:
                gold["neutral" if name == CAMP else "creep"] += value
    return history, frames, _actions()
