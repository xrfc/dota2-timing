"""Deterministic classroom exercise on an invented map, independent of any replay."""

from itertools import pairwise

from dota_items.sources.carry_journey_replay import HISTORY, ROLE_AT, START, STOP

LANE = (3400, -4100)
SMALL = (3100, -3400)
LARGE = (600, -3200)
RIVER = (-1400, -800)
ALLY = (-4400, -800)
BASE = (-6500, -6500)
WEST = (-5200, -600)
GROVE = (-3700, 900)
NORTH = (-3000, 4100)
OTHER = (4800, 4400)
POSITIONS = (LANE, (2700, -3000), (0, 0), WEST, NORTH, NORTH, WEST, OTHER, OTHER, LANE)
HITS = (70, 45, 98, 42, 12, 44, 20, 105, 68, 2)

# Scheduled encounters and farm stops. Hold for a few seconds at each stop.
WAYPOINTS = {
    600: LANE,
    606: LANE,
    612: SMALL,
    615: SMALL,
    628: LARGE,
    636: LARGE,
    648: RIVER,
    660: RIVER,
    669: ALLY,
    682: ALLY,
    683: BASE,
    694: BASE,
    716: WEST,
    736: GROVE,
    750: NORTH,
    753: NORTH,
    765: GROVE,
    800: WEST,
    818: WEST,
    846: GROVE,
    865: RIVER,
    889: RIVER,
    890: BASE,
    900: BASE,
    928: LARGE,
    950: SMALL,
    980: LANE,
    1010: SMALL,
    1040: LARGE,
    1070: RIVER,
    1110: GROVE,
    1140: WEST,
    1190: NORTH,
    1230: GROVE,
    1270: ALLY,
    1300: RIVER,
    1330: LARGE,
    1370: LANE,
    1410: SMALL,
    1450: RIVER,
    1499: WEST,
}
FARMS = {
    604: LANE,
    606: LANE,
    613: SMALL,
    629: LARGE,
    649: RIVER,
    716: WEST,
    736: GROVE,
    750: NORTH,
    765: GROVE,
    800: WEST,
    808: WEST,
    816: WEST,
    846: GROVE,
    928: LARGE,
    950: SMALL,
    980: LANE,
    1010: SMALL,
    1040: LARGE,
    1070: RIVER,
    1110: GROVE,
    1140: WEST,
    1190: NORTH,
    1230: GROVE,
    1300: RIVER,
    1330: LARGE,
    1370: LANE,
    1410: SMALL,
    1450: RIVER,
    1497: WEST,
}


def _position(t):
    for (start, p), (end, q) in pairwise(WAYPOINTS.items()):
        if start <= t <= end:
            f = (t - start) / (end - start)
            return tuple(round(x + f * (y - x)) for x, y in zip(p, q, strict=True))
    raise ValueError("Outside the exercise")


def _identity(i, pos):
    return dict(
        team=2 if i < 5 else 3,
        player_slot=i if i < 5 else i + 123,
        resource_index=i,
        x=16384 + pos[0],
        y=16384 + pos[1],
        health=1000,
        life_state=0,
    )


def _hero(i, t, gold):
    pos = POSITIONS[i]
    if i == 0:
        pos = _position(t)
    elif i in (1, 5):
        pos = RIVER if 790 <= t < 820 else ALLY
    row = _identity(i, pos)
    visible = i < 5 or (i == 5 and (658 <= t < 680 or 790 <= t < 820 or 1250 <= t < 1280))
    row.update(
        entity_index=i + 1,
        entity_serial=1,
        class_name="CDOTA_Unit_Hero_Example",
        visibility=dict(radiant="visible" if visible else "hidden", dire="visible"),
        max_health=1000,
        max_mana=500,
        mana=400,
        counters=gold.copy() if i == 0 else dict(creep=0, neutral=0),
    )
    if t == ROLE_AT:
        row["counters"]["last_hits"] = HITS[i]
    if i == 0:
        if 670 <= t < 699:
            step = max(0, t - 683)
            row.update(health=min(1000, 230 + 78 * step), mana=min(500, 40 + 40 * step))
        if 865 <= t < 890:
            row.update(health=0, life_state=2)
        if 953 <= t < 956:
            row["visibility"]["radiant"] = "unknown"
    return row


def _kind(pos):
    return "neutral" if pos in (SMALL, LARGE, GROVE) else "creep"


def _resources(t):
    positions = {pos for s, pos in FARMS.items() if s - 15 <= t <= s}
    if 1260 <= t <= 1272:
        positions.add(ALLY)
    result = []
    for index, pos in enumerate(sorted(set(FARMS.values()) | {ALLY})):
        if pos not in positions:
            continue
        wild = _kind(pos) == "neutral"
        for team in (4,) if wild else (2, 3):
            result.append(
                dict(
                    team=team,
                    entity_index=100 + 5 * index + team,
                    entity_serial=1,
                    class_name="CDOTA_BaseNPC_Creep_" + ("Neutral" if wild else "Lane"),
                    visibility=dict(radiant="visible", dire="hidden"),
                    life_state=0,
                    health=200,
                    x=16384 + pos[0],
                    y=16384 + pos[1],
                )
            )
    return result


def _event(t, attacker, target, kind="DAMAGE"):
    record = dict(
        log_type=kind,
        t=t,
        tick=30 * t + 1,
        visible_radiant=True,
        visible_dire=False,
        value=100,
        will_reincarnate=False,
    )
    for key, i in (("attacker", attacker), ("target", target)):
        hero = type(i) is int
        record[key + "_name"] = f"fake-{i}" if hero else i
        record[key + "_team"] = (2 if i < 5 else 3) if hero else (4 if "neutral" in i else 3)
        for flag, value in (("_is_hero", hero), ("_is_illusion", False)):
            record[key + flag] = value
            record[key + flag + "_present"] = True
    return record


def example():
    history = {
        t: {f"fake-{i}": _identity(i, pos) for i, pos in enumerate(POSITIONS)}
        for t in range(HISTORY, START)
    }
    frames, gold = {}, dict(creep=0, neutral=0)
    events = [
        _event(659, 5, 1),
        _event(668, 0, 5),
        _event(669, 5, 0),
        dict(_event(679, 0, 0, "ITEM"), inflictor_name="item_tpscroll"),
        _event(799, 5, 1),
        _event(864, 5, 0, "DEATH"),
        _event(1254, 5, 1),
    ]
    for t in range(START, STOP):
        heroes = {f"fake-{i}": _hero(i, t, gold) for i in range(10)}
        frames[t] = dict(
            t=t,
            tick=30 * t,
            heroes=heroes,
            units=_resources(t),
            camps=[],
            fountains=[dict(team=2, x=16384 + BASE[0], y=16384 + BASE[1])],
        )
        if t not in FARMS:
            continue
        kind = _kind(FARMS[t])
        wild = kind == "neutral"
        target = "npc_dota_neutral_example" if wild else "npc_dota_creep_badguys_melee"
        amount = 28 if wild else 36
        events.extend(
            [
                _event(t, 0, target),
                dict(
                    _event(t, 0, 0, "GOLD"),
                    tick=30 * t + 2,
                    value=amount,
                    gold_reason=14 if wild else 13,
                ),
            ]
        )
        gold[kind] += amount
    return history, frames, sorted(events, key=lambda e: e["tick"])
