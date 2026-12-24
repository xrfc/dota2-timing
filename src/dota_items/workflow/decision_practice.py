"""Two invented matches with a fixed, outcome-blind decision schedule.

No replay imports, archive discovery, role inference or training labels. A single
player and source identity persists across independent windows in each match.
"""

from dataclasses import dataclass, replace

from dota_items.contracts.decision_case import (
    Camp,
    DecisionPoint,
    LastSeen,
    Readiness,
    RecordedOrder,
    Target,
    VisibleUnit,
)
from dota_items.contracts.decision_context import PRACTICE_SOURCE, Situation
from dota_items.contracts.decision_trace import (
    ACTION_SPAN,
    AMOUNTS,
    HORIZONS,
    Activity,
    Moment,
    Results,
    Signal,
    Trace,
)
from dota_items.contracts.transition_player import STOP, PlayerKey, PlayerSample
from dota_items.storage import digest

from . import decision_demo
from .decision_case import Selection


@dataclass(frozen=True, slots=True)
class _Snapshot:
    hp: int
    mana: int
    hits: int
    creep_hp: int | None
    seen_ago: tuple[int, ...] = ()
    enemy: bool = False
    ally: bool = False
    departed: int | None = None
    inventory: int | None = None  # seconds since the camp was sighted, zero means visible
    tower_distance: int | None = 1160
    wave_eta: int | None = 16
    cooldown: int | None = 0
    objective_eta: int | None = None
    ready: bool = True


# Predecision records only. No criterion here refers to an outcome or log coverage.
_SCHEDULE = {
    610: _Snapshot(760, 205, 58, 84, (10, 10), True, False, 6, 9, 840, 14, 7),
    645: _Snapshot(560, 124, 60, 75, (3,), False, True, inventory=None, ready=False),
    680: _Snapshot(655, 164, 63, 280, (4, 2), inventory=3, wave_eta=9),
    715: _Snapshot(825, 230, 66, 305, (4,), ally=True, inventory=0, wave_eta=12),
    750: _Snapshot(803, 185, 70, 227, (3,), True, False, inventory=0, wave_eta=18),
    785: _Snapshot(760, 148, 73, 242, (4,), ally=True, inventory=0, wave_eta=6),
    820: _Snapshot(728, 188, 75, 230, (4, 2), inventory=0, wave_eta=10, objective_eta=18),
    855: _Snapshot(415, 65, 77, 154, (17, 24, 12), True, False, 3, None, 840, 15, 5),
    890: _Snapshot(580, 162, 77, None, (3,), False, False, None, None, None, None, None),
    615: _Snapshot(435, 110, 61, 172, (14, 12), True, False, None, None, 790, 12, 4),
    687: _Snapshot(710, 205, 65, 232, (8,), True, True, inventory=7),
    759: _Snapshot(650, 188, 72, None, (), False, False, None, None, None, None, None),
    831: _Snapshot(748, 220, 78, 235, (), False, True, inventory=None, objective_eta=21),
}


def _player(match):
    first = match == 201
    return PlayerKey(
        match,
        0 if first else 128,
        6 if first else 8,
        "npc_dota_hero_drow_ranger" if first else "npc_dota_hero_juggernaut",
        2 if first else 3,
        "7.42a",
        6999,
        digest(dict(protocol=PRACTICE_SOURCE, match=match, source="practice-observer/1")),
    )


def schedule():
    return tuple(
        Selection(_player(match), second)
        for match, seconds in ((201, range(610, 891, 35)), (202, range(615, 832, 72)))
        for second in seconds
    )


def topics():
    """Entry exercises chosen solely by the setup, independent of subsequent logs."""
    starts = {
        201: dict(opening=610, wave=645, support=715, objective=820),
        202: dict(opening=615, wave=615, support=687, objective=831),
    }
    # Only existing schedule identifiers. This does not run an outcome selector.
    ids = {(s.player.match_id, s.second): s.selection_id for s in schedule()}
    return {
        str(match): {topic: ids[match, t] for topic, t in times.items()}
        for match, times in starts.items()
    }


def _moment(second):
    return Moment(second, 30 * second + 1, 30 * second + 2985)


def _unit(index, team, kind, xy, hp, serial=5):
    return VisibleUnit(Target((index, serial), team, kind), xy, hp)


def _prior_contact(side, n):
    """The same earlier sighting can also appear in a preceding results window."""
    sign = 1 if side == 2 else -1
    return _unit(210 + n, 5 - side, "hero", (sign * (620 - 280 * n), sign * (-3780 + 50 * n)), 580)


def observation(selection):
    if selection not in schedule():
        raise ValueError("Not a scheduled practice decision")
    player, second = selection.player, selection.second
    row = _SCHEDULE[second]
    side = player.observer_team
    opponent = 5 - side
    sign = 1 if side == 2 else -1
    # Move the player along the lane, never the fixed tower or camp.
    advance = 1160 - (row.tower_distance or 1160)

    def pos(x, y):
        return sign * (advance + x), sign * (y - 4300)

    clock = _moment(second)
    actor = PlayerSample(
        player,
        second,
        clock.tick,
        clock.net_tick,
        "located",
        (100, 8 if second == 831 else 7),
        pos(0, 0),
        row.hp,
        row.mana,
        row.hits,
    )
    camp = (
        Camp(10, pos(-685 - advance, -380), 200)
        if second in (750, 820)
        else Camp(9, pos(-840 - advance, 330), 200)
    )
    units = []
    if row.enemy:
        opponent_at = pos(-480, 145) if second == 750 else pos(640, 310)
        units.append(_unit(200, opponent, "hero", opponent_at, 670))
    if row.ally:
        units.append(_unit(201, side, "hero", pos(-380, -240), 590))
    if row.creep_hp is not None:
        units.extend(
            _unit(i, opponent, "lane", pos(x, y), hp, second)
            for i, x, y, hp in (
                (341, 225, 25, row.creep_hp),
                (342, 345, -112, 365),
                (343, 460, 68, 294),
            )
        )
        units.extend(
            (
                _unit(345, side, "lane", pos(-180, -117), 254, second),
                _unit(346, side, "lane", pos(-235, 122), 390, second),
            )
        )
    wave = tuple(u.target for u in units if u.target.kind == "lane" and u.target.team == opponent)
    if row.inventory == 0:
        serial = 5 if second == 750 else second
        inside = pos(-530, -322) if camp.site == 10 else pos(-762, 322)
        units.append(_unit(411, 4, "neutral", inside, 80, serial))
        if second == 750:
            units.append(_unit(412, 4, "neutral", pos(-765, -355), 41, serial))
    history = []
    for n, age in enumerate(row.seen_ago):
        then = _moment(second - age)
        unit = _prior_contact(side, n)
        history.append(
            LastSeen(
                unit.target,
                unit.position,
                then.second,
                then.tick,
                then.net_tick,
            )
        )
    ready = (
        None
        if row.cooldown is None
        else Readiness((0, 2, 3), 1, True, row.cooldown, 110, row.ready)
    )
    return DecisionPoint(
        actor, tuple(units), wave[0] if wave else None, wave, camp, ready, tuple(history)
    )


def situation(point):
    if type(point) is not DecisionPoint or point.actor.position is None:
        raise ValueError("Expected a located practice observation")
    a = point.actor
    if Selection(a.player, a.second) not in schedule():
        raise ValueError("No practice context for this observer")
    row = _SCHEDULE[a.second]
    sign = 1 if a.player.observer_team == 2 else -1
    x, y = a.position
    assigned = a.player.match_id == 201
    context = Situation(
        point.case_id,
        a.second,
        "assigned_carry" if assigned else "no_assignment",
        None if row.tower_distance is None else (x + sign * row.tower_distance, y - sign * 145),
        (x - 950 * sign, y + (315 if point.camp and point.camp.site == 10 else -315) * sign)
        if point.wave
        else None,
        (x + 40 * sign, y + 570 * sign) if point.wave else None,
        300 if point.wave else None,
        row.wave_eta,
        60 - a.second % 60 if row.inventory is not None else None,
        None if row.inventory is None else a.second - row.inventory,
        None if row.departed is None else a.second - row.departed,
        row.objective_eta,
        1 if point.readiness else None,
        ((0, "boots"), (2, "wand"), (3, "band")) if point.readiness else None,
    )
    context.bind(point)
    return context


# Paths only describe observed samples. Large changes and gaps are intentional.
_TO_CAMP = ((0, 0), (-210, 90), (-435, 190), (-665, 265), (-815, 310))
_PATHS = {
    610: ((0, 0), (130, 30), (245, 45), (280, 75), (320, 105), (150, 30), (0, 0), (-195, -95)),
    615: ((0, 0), (-180, -35), (-410, -80), (-615, -120), (-825, -245), (-935, -308)),
    680: _TO_CAMP + ((-840, 320), (-930, 504), (-1120, 640), (-1280, 810), (-1360, 1020)),
    715: _TO_CAMP
    + ((-820, 310), (-820, 310), (-700, 280), (-525, 200), (-310, 110), (-90, 40), (35, 0)),
    750: ((0, 0), (-125, -40), (-225, -55), (-350, -100), (-461, -130), (-614, -275)),
    785: _TO_CAMP
    + ((-815, 310),) * 10
    + ((-720, 310), (-490, 230), (-265, 90), (-80, 20), (50, 0)),
    820: ((0, 0), (-190, -75), (-380, -180), (-540, -290), (-665, -330)),
    855: ((0, 0), (145, 50), (255, 105), (375, 140), (390, 150)),
    890: (
        (0, 0),
        (-100, 0),
        (-180, 45),
        (-220, 70),
        (-340, 60),
        (-500, 70),
        (-600, 120),
        (-1750, 820),
    ),
    687: ((0, 0), (150, 20), (260, 100), (310, 190)),
    831: ((0, 0), (-90, 170), (-210, 385), (-290, 655), (-380, 850), (-560, 980), (-725, 1120)),
}


def _frame(first, offset):
    a = first.actor
    t = a.second
    when = _moment(t + offset)
    path = _PATHS.get(t, ((0, 0),))
    dx, dy = path[min(offset, len(path) - 1)]
    side = a.player.observer_team
    sign = 1 if side == 2 else -1
    x, y = a.position
    changes = {}
    if t == 890 and offset in (3, 4):
        sample = PlayerSample(a.player, t + offset, None, None, "missing_frame")
        return DecisionPoint(sample, (), None, camp=first.camp, unit_feed=False)
    if t == 890 and offset >= 8:
        changes["entity"] = (100, 8)
    if t == 855 and 5 <= offset <= 25:
        sample = PlayerSample(
            a.player,
            t + offset,
            when.tick,
            when.net_tick,
            "dying" if offset == 5 else "dead",
            a.entity,
        )
        return DecisionPoint(sample, (), None, camp=first.camp)
    if t == 855 and offset >= 26:
        sample = replace(
            a,
            second=when.second,
            tick=when.tick,
            net_tick=when.net_tick,
            position=(-6750, -6450),
            health=965,
            mana=320,
        )
        return DecisionPoint(sample, (), None, camp=first.camp)
    hits = {610: (2,), 715: (6, 13), 750: (4,), 785: (8,)}.get(t, ())
    lost = {610: ((3, 182), (4, 156)), 855: ((2, 205), (4, 145)), 687: ((4, 77),)}.get(t, ())
    sample = replace(
        a,
        second=when.second,
        tick=when.tick,
        net_tick=when.net_tick,
        position=(x + sign * dx, y + sign * dy),
        health=a.health - sum(d for i, d in lost if offset >= i),
        last_hits=a.last_hits + sum(offset >= i for i in hits),
        **changes,
    )
    units = []
    for u in first.units:
        key = u.target.entity[0]
        if u.target.kind == "neutral":
            gone = {715: 7, 750: 2 if key == 411 else 4, 785: 9, 820: 8}[t]
            if offset >= gone:
                continue
            if t == 750 and key == 411 and offset == 1:
                u = replace(u, health=32)
        if u.target.kind == "lane":
            if (t == 610 and key == 341 and offset >= 3) or offset > 12:
                continue
            if t == 645:
                if offset > 5:
                    continue
                u = replace(u, position=(u.position[0] + 175 * offset, u.position[1]))
        if key == 201 and t == 687:
            u = replace(u, position=(u.position[0] + sign * 240 * min(offset, 3), u.position[1]))
        if key == 200 and t == 615 and offset >= 4:
            continue
        units.append(u)
    if t in (680, 820) and 4 <= offset <= 6:
        units.append(_unit(210, 5 - side, "hero", (x - 550, y + (440 if t == 680 else -440)), 580))
    if when.second in (831, 838, 843) and a.player.match_id == 201:
        units.append(_prior_contact(side, {831: 1, 838: 0, 843: 2}[when.second]))
    if (t == 715 and 12 <= offset <= 13) or (t == 785 and 6 <= offset <= 11):
        # A separate observed cohort. The predecision estimate is not a receipt.
        units.append(_unit(361, 5 - side, "lane", (x + 235, y + 40), 88, t))
    if t == 831 and 4 <= offset <= 8:
        units.append(_unit(371, 5 - side, "lane", (x + 660, y - 1120), 208, t))
    units.sort(key=lambda u: u.target.entity)
    wave = tuple(u.target for u in units if u.target.kind == "lane" and u.target.team != side)
    incoming = tuple(t for t in wave if t.entity[0] in (361, 371))
    wave = incoming or wave
    return DecisionPoint(sample, tuple(units), wave[0] if wave else None, wave, first.camp)


def _frames(selection, span):
    first = observation(selection)
    steps = min(span, STOP - 1 - selection.second)
    return (first,) + tuple(_frame(first, i) for i in range(1, steps + 1))


def _event(frames, offset, kind, target=None, amount=None, *, site=None, known=None):
    sample = frames[offset].actor
    unit = next((u.target for u in frames[offset].units if u.target.entity[0] == target), None)
    return Signal(
        sample.player,
        sample.entity,
        Moment.at(sample),
        Moment.at(frames[known if known is not None else offset].actor),
        0,
        kind,
        unit,
        amount,
        site,
    )


def activity(selection):
    t = selection.second
    if t == 759:
        return None
    frames = _frames(selection, 6 if t == 820 else ACTION_SPAN)
    first = frames[0]
    a = first.actor
    events = {
        610: ((1, "attack", 341), (4, "cast")),
        715: ((4, "attack", 411), (6, "attack", 411), (12, "attack", 361)),
        785: ((5, "attack", 411), (7, "attack", 411)),
        820: ((5, "attack", 411),),
        855: ((2, "attack", 341),),
        687: ((2, "cast"), (3, "attack", 200)),
    }.get(t, ())
    signals = (
        tuple(decision_demo.example_releases(frames))
        if t == 750
        else tuple(_event(frames, *event) for event in events)
    )
    order = None
    if t in (610, 750):
        target = (
            first.focus
            if t == 610
            else next(u.target for u in first.units if u.target.kind == "neutral")
        )
        order = RecordedOrder(
            first.case_id,
            a.player,
            a.entity,
            t,
            a.tick + 3,
            a.net_tick + 3,
            "attack",
            target=target,
        )
    elif t in _PATHS:
        order = RecordedOrder(
            first.case_id,
            a.player,
            a.entity,
            t,
            a.tick + 4,
            a.net_tick + 4,
            "move",
            destination=frames[2].actor.position,
        )
    return Activity(Trace(frames, signals), order)


def _contest(frames):
    base = decision_demo.example_settlement(frames)
    rival = next(u.target for u in frames[0].units if u.target.entity[0] == 200)
    # A was hit by the player first. The enemy spell, credit and B's income
    # all have independent records. Neither hero's local numbering is global.
    records = tuple(
        replace(r, hero=rival, parent=None, cause="spell")
        if r.id == 12
        else replace(r, hero=rival, slot=128)
        if r.id == 14
        else r
        for r in base.neutral_records
        if r.id != 15
    )
    return replace(base, neutral_records=records, neutral_intervals=base.neutral_intervals[1:])


def results(selection):
    t = selection.second
    if t == 759:
        return None
    frames = _frames(selection, 8 if t == 687 else max(HORIZONS))
    if t == 750:
        return _contest(frames)
    events = {
        610: (
            (2, "lane_gold", 341, 42),
            (3, "damage_received", 200, 182),
            (4, "damage_received", 200, 156),
        ),
        715: ((6, "neutral_gold", 411, 32), (13, "lane_gold", 361, 41)),
        785: ((8, "neutral_gold", 411, 29),),
        855: ((2, "damage_received", 200, 205), (4, "damage_received", 200, 145), (5, "death")),
        687: ((3, "damage_dealt", 200, 97), (4, "damage_received", 200, 77)),
    }.get(t, ())
    observed = [_event(frames, *event) for event in events]
    if t in (715, 785):
        at = 6 if t == 715 else 8
        observed.append(_event(frames, at + 1, "camp_clear", site=frames[0].camp.site))
    observed.sort(key=lambda s: s.known.tick)
    complete = frozenset(
        (h, k) for h in HORIZONS if h < len(frames) and t != 890 for k in AMOUNTS | {"death"}
    )
    return Results(Trace(frames, tuple(observed), complete))
