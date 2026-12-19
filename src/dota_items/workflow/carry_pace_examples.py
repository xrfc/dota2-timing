"""An invented 15-minute progression. No parameters are fitted to a match."""

from itertools import pairwise

from dota_items.sources.carry_journey_replay import HISTORY, START, STOP

from . import carry_defense_examples as defense
from . import carry_relay_examples as road
from .carry_exit_examples import CAMP, _unit
from .carry_journey_examples import POSITIONS, _event, _identity
from .carry_response_examples import WAVE, _tower

HOME = road.HOME
FIRST = (4200, -3700)
FIELD = (-2900, -4300)
CORNER = (-4600, -4350)
CHIP = (-4350, -2250)
OUT = (-1750, -2500)
BEND = (-2100, -4450)
GROVE = (-4400, -600)
WAYPOINTS = {
    600: FIRST,
    607: FIRST,
    614: (2500, -3100),
    620: (2500, -3100),
    630: FIRST,
    639: FIRST,
    674: road.ENTRY,
    686: GROVE,
    704: GROVE,
    719: CHIP,
    725: CHIP,
    733: OUT,
    742: CHIP,
    753: CHIP,
    764: FIELD,
    767: FIELD,
    775: BEND,
    783: BEND,
    791: FIELD,
    811: FIELD,
    818: CORNER,
    822: CORNER,
    830: HOME,
    841: HOME,
    854: CORNER,
    864: CORNER,
    878: FIELD,
    920: FIELD,
    921: HOME,
    949: HOME,
    962: FIELD,
    979: FIELD,
    1000: OUT,
    1008: OUT,
    1030: GROVE,
    1040: GROVE,
    1070: CHIP,
    1085: CHIP,
    1086: FIRST,
    1100: FIRST,
}
# Two stretches with identical receipt gaps, but very different work inside.
CYCLE = 20
for i, t in enumerate(range(1120, STOP, CYCLE)):
    WAYPOINTS[t] = (2200, -3200) if i % 2 == 0 else (3600, -4700)
    WAYPOINTS[t + 4] = WAYPOINTS[t]
WAYPOINTS[1499] = WAYPOINTS[1480]


# The first handoff uses the same invented map as the previous lesson.
def _first(t):
    return 632 <= t <= 674


def _point(t):
    if _first(t):
        return defense._spot(0, defense.SAVE, t - defense.SAVE)
    for (a, p), (b, q) in pairwise(WAYPOINTS.items()):
        if a <= t <= b:
            return road._between(p, q, t - a, b - a)
    raise ValueError("No position for second")


def _hero(i, t, totals):
    if _first(t):
        return defense._hero(i, t, defense.SAVE, t - defense.SAVE, totals)
    row = road._hero(i, t, road.EMPTY, -20, totals)
    if i == 0:
        if 800 <= t <= 845:
            row.update(
                health=min(1000, 260 + 100 * max(0, t - 830)),
                mana=min(430, 110 + 40 * max(0, t - 830)),
            )
        if 919 <= t <= 945:
            row.update(health=0, life_state=2)
        if 984 <= t < 988:
            row["visibility"]["radiant"] = "unknown"
        return road._placed(row, _point(t))
    if i in (3, 6) and 798 <= t <= 810:
        row["visibility"]["radiant"] = "visible"
        return road._placed(row, FIELD)
    if i == 6 and 915 <= t <= 919:
        row["visibility"]["radiant"] = "visible"
        return road._placed(row, FIELD)
    return road._placed(row, defense.OFF_MAP)


def _harvest():
    # A row identifies a local hit and a later (possibly simultaneous) positive payment.
    jobs = [
        (603, 603, 13, 33),
        (606, 606, 13, 40),
        (617, 617, 14, 25),
        (619, 619, 14, 31),
        (638, 638, 13, 39),
        (695, 695, 14, 21),
        (701, 703, 14, 29),
        (720, 720, 13, 42),
        (742, 742, 13, 34),
        (753, 753, 13, 36),
        (767, 767, 14, 29),
        (791, 791, 14, 33),
        (811, 811, 13, 35),
        (822, 822, 14, 24),
        (855, 856, 14, 26),
        (864, 864, 14, 24),
        (880, 880, 13, 43),
        (900, 900, 13, 44),
        (917, 917, 13, 36),
        (963, 964, 13, 30),
        (978, 978, 13, 41),
        (1000, 1000, 14, 26),
        (1029, 1030, 14, 23),
        (1040, 1040, 14, 24),
        (1070, 1070, 13, 38),
        (1100, 1100, 13, 34),
    ]
    jobs.extend(
        (t, t, 14 if i % 2 == 0 else 13, 25 + i % 4 * 4)
        for i, t in enumerate(range(1120, STOP, CYCLE))
    )
    jobs.append((1499, 1499, 13, 39))
    return jobs


def _events(jobs):
    events = [e for e in defense._events() if _first(e["t"])]
    events.extend(
        [
            road._earn(652, 0, 13, 42),
            # One batch with two jungle packets and other income, then a distinct later batch.
            road._earn(695, 0, 14, 22),
            road._earn(695, 0, 9, 7),
            road._earn(695, 0, 14, 15, offset=15),
            road._earn(704, 0, 14, 12),
            road._earn(728, 0, 9, 55),
            _event(776, 0, defense.ENEMY_TOWER),
            _event(779, 0, defense.ENEMY_TOWER),
            _event(781, 0, defense.ENEMY_TOWER),
            _event(799, 6, 3),
            _event(800, 6, 0),
            _event(801, 0, 6),
            _event(803, 0, 6),
            _event(804, 6, 0),
            _event(806, 0, 6),
            _event(918, 6, 0),
            _event(918, 6, 0, "DEATH"),
            road._earn(1015, 0, 14, 18),  # No class-compatible hero action.
        ]
    )
    for t, paid, k, value in jobs:
        events.extend([_event(t, 0, WAVE if k == 13 else CAMP), road._earn(paid, 0, k, value)])
    events.extend(_event(t, 0, WAVE) for t in range(881, 900))
    return sorted(events, key=lambda e: e["tick"])


def _visible(t, jobs):
    if _first(t):
        towers, units = defense._board(defense.SAVE, t - defense.SAVE)
    else:
        towers, units = [], []
    for i, (u, end, reason, _) in enumerate(jobs):
        if u in (753, 900) or not u - 4 <= t <= end:
            continue
        units.append(road._placed(_unit(600 + i, 0, 3 if reason == 13 else 4), _point(u)))
    if 745 <= t <= 753:
        units.append(road._placed(_unit(701, 0, 3), (CHIP[0], CHIP[1] + (753 - t) * 250)))
    if 881 <= t <= 900:
        units.append(road._placed(_unit(702, 0, 3), FIELD))
    if 769 <= t <= 784:
        towers.append(
            road._placed(dict(_tower(86, 0, 1700 - max(0, t - 775) * 50), team=3), (-1500, -4200))
        )
        units.append(road._placed(_unit(703, 0, 2), (-1540, -4130)))
    return towers, units


def example():
    history = {
        t: {f"fake-{i}": _identity(i, p) for i, p in enumerate(POSITIONS)}
        for t in range(HISTORY, START)
    }
    frames = {}
    jobs = _harvest()
    events = _events(jobs)
    totals = [dict(creep=0, neutral=0) for _ in range(10)]
    for t in range(START, STOP):
        towers, units = _visible(t, jobs)
        frames[t] = dict(
            t=t,
            tick=30 * t,
            heroes={f"fake-{i}": _hero(i, t, totals) for i in range(10)},
            objectives=towers,
            units=units,
            camps=[road._placed({}, p) for p in (road.FIRST, road.NEXT, GROVE, CORNER)],
            fountains=[road._placed(dict(team=2), HOME)],
        )
        for e in events:
            if e["t"] == t and e["log_type"] == "GOLD" and e["gold_reason"] in (13, 14):
                totals[int(e["target_name"].split("-")[1])][
                    "creep" if e["gold_reason"] == 13 else "neutral"
                ] += e["value"]
    return history, frames, events
