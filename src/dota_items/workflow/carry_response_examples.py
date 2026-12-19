"""Five invented tactical problems on one straight road. No replay-derived fixtures."""

from dota_items.sources.carry_journey_replay import HISTORY, ROLE_AT
from dota_items.sources.carry_response_replay import BUILDINGS, START, STOP

from .carry_journey_examples import HITS, POSITIONS, _event, _identity

# Times, targets and item states here are classroom choices.
PATIENT, URGENT, LINGER, DIVIDED, SHIFT = 690, 780, 870, 960, 1080
STOPS = (PATIENT, URGENT, LINGER, DIVIDED, SHIFT)
ORIGIN, DESTINATION = -2100, 2100
OFF_MAP = (-5900, 6100)
WAVE = "npc_dota_creep_badguys_melee"


def _gear(stop, delta):
    cooldown = 0 if stop != LINGER else max(0, 24 - delta)
    scroll = dict(
        family="scroll",
        slot=15,
        item=True,
        entity=(230, 2),
        handle=4126,
        level=1,
        cooldown=cooldown,
        cost=75,
        charges=1,
        ability_charges=None,
        activated=True,
        hidden=False,
        phase=False,
        range=None,
    )
    if stop == URGENT and delta > 0:
        scroll.update(cooldown=max(0, 70 - delta), charges=0)
    return dict(moves=[scroll], unknown_slots=[], speed=300, state=0)


def _actor_x(stop, d):
    if d < 0:
        return ORIGIN
    if stop == URGENT:
        x = ORIGIN if d < 4 else DESTINATION
    elif stop == DIVIDED:
        x = ORIGIN + min(4, d) * 300 - min(8, max(0, d - 4)) * 300
    else:
        x = min(DESTINATION, ORIGIN + max(0, d - 4) * 300)
    if d > 25:
        x += max(-300, min(300, ORIGIN - x)) * min(d - 25, abs(ORIGIN - x) // 300)
    return x


def _person(i, t, stop, d, gold):
    battle = i in (1, 5, 6)
    x = _actor_x(stop, d) if i == 0 else DESTINATION
    row = _identity(i, (x, 0) if i == 0 or battle else OFF_MAP)
    second = stop in (URGENT, LINGER) or (stop == SHIFT and d >= 2)
    seen = i < 5 or i == 5 or (i == 6 and second)
    row.update(
        entity_index=i + 1,
        entity_serial=1,
        class_name="CDOTA_Unit_Hero_Exercise",
        visibility=dict(radiant="visible" if seen else "hidden", dire="visible"),
        max_health=1000,
        max_mana=600,
        mana=450,
        counters=dict(creep=gold if i == 0 else 0, neutral=0),
        movement=_gear(stop, d) if i == 0 else dict(moves=[], unknown_slots=[], speed=300, state=0),
    )
    if i == 1 and d >= 0:
        row["health"] = 430 if second else 950
    if t == ROLE_AT:
        row["counters"]["last_hits"] = HITS[i]
    return row


def _tower(index, x, hp):
    return dict(
        entity_index=index,
        entity_serial=1,
        team=2,
        class_name=BUILDINGS[0],
        x=16384 + x,
        y=16384,
        health=hp,
        max_health=2000,
        life_state=0,
        visibility=dict(radiant="visible", dire="hidden"),
    )


def _road(stop, d):
    defending = stop in (URGENT, LINGER)
    towers = [_tower(70, -5700, 2000)]
    if defending:
        towers.append(_tower(71, DESTINATION, 1500 if d >= 0 else 2000))
    if stop == DIVIDED:
        towers.append(_tower(72, -2400, 1920 - min(12, max(d + 3, 0)) * 85))
    units = []
    if (-3 if stop != DIVIDED else 4) <= d <= 6:
        for ix in range(3):
            dead = stop in (PATIENT, LINGER, SHIFT) and d > 2 * ix
            units.append(
                dict(
                    entity_index=180 + ix,
                    entity_serial=1,
                    team=3,
                    class_name="CDOTA_BaseNPC_Creep_Lane",
                    x=16384 + (ORIGIN if stop != DIVIDED else -750) + ix * 50,
                    y=16384 + 100,
                    visibility=dict(radiant="visible", dire="hidden"),
                    life_state=2 if dead else 0,
                    health=0 if dead else 200,
                )
            )
    return towers, units


def example():
    history = {
        t: {f"fake-{i}": _identity(i, pos) for i, pos in enumerate(POSITIONS)}
        for t in range(HISTORY, START)
    }
    frames, events, gold = {}, [], 0
    for stop in STOPS:
        events.append(_event(stop - 1, 5, 1))
        if stop in (URGENT, LINGER):
            events.append(_event(stop - 1, 6, 1))
        if stop == SHIFT:
            events.extend((_event(stop + 1, 5, 1), _event(stop + 1, 6, 1)))
        if stop == URGENT:
            events.append(dict(_event(stop, 0, 0, "ITEM"), inflictor_name="item_tpscroll"))
        if stop != DIVIDED:
            events.append(_event(stop + (5 if stop == URGENT else 15), 0, 5))
    for t in range(START, STOP):
        stop = min(STOPS, key=lambda x: abs(x - t))
        d = t - stop
        heroes = {f"fake-{i}": _person(i, t, stop, d, gold) for i in range(10)}
        goals, units = _road(stop, d)
        frames[t] = dict(
            t=t,
            tick=t * 30,
            heroes=heroes,
            units=units,
            camps=[],
            objectives=goals,
            fountains=[dict(team=2, x=10000, y=10000)],
        )
        if stop in (PATIENT, LINGER, SHIFT) and d in (0, 2, 4):
            amount = 32 + d
            events.extend(
                (
                    _event(t, 0, WAVE),
                    dict(_event(t, 0, WAVE, "DEATH"), tick=30 * t + 2),
                    dict(_event(t, 0, 0, "GOLD"), tick=30 * t + 3, value=amount, gold_reason=13),
                )
            )
            gold += amount
    return history, frames, sorted(events, key=lambda e: e["tick"])
