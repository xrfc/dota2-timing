"""Synthetic decision-match worlds, exit scenarios and legacy bridge."""

from dataclasses import replace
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
from dota_items.contracts.decision_match import (
    ACTION_SECONDS,
    CHAPTERS,
    CUTS,
    MATCHES,
    OFFSETS,
    SITES,
    SPANS,
    Event,
    Start,
    _flip,
    clock,
    cohort,
    player,
    site,
)
from dota_items.contracts.decision_match import (
    site as _site,
)
from dota_items.contracts.decision_trace import (
    AMOUNTS,
    HORIZONS,
    Activity,
    DecisionCase,
    Moment,
    Results,
    Signal,
    Trace,
)
from dota_items.contracts.transition_player import PlayerSample
from dota_items.data.decision_case import order_view
from dota_items.data.decision_conditions import skill_state

from ..decision_case import Selection

# --- from decision_match_world.py ---


# One observer at two adjacent starts for each of eight questions. No post hoc
# removal when the perspective vanishes or the planned observer is dead.
@cache
def schedule():
    return tuple(
        Start(player(m), index, at + shift)
        for m in MATCHES
        for index, (_, at) in enumerate(CHAPTERS)
        for shift in OFFSETS
    )


# Current knowledge and future events have separate entry points. Only inputs
# differ between fixtures. The evaluator does not see a fixture name or match.
_SETUP = {
    402: "solo short stale fallen cooldown broke",
    403: "unobserved",
    406: "swap landing",
    407: "depart narrow blocked",
    408: "after_death",
    409: "fog",
    410: "absent_wave",
}
_COMMAND = {
    403: "missing",
    406: "walk",
    407: "withdraw",
    408: "dead",
    409: "walk",
    410: "defend",
}
_LATER = {
    403: "missing",
    405: "expensive cancelled enemy_returns killed",
    406: "no_meet no_spot other_creep other_lane dispersed",
    407: "early_leave orphan no_reach objective_first sealed",
    408: "ambiguous duplicate exchanged interrupted dead",
    409: "partial merged withdrew unknown",
    410: "switched counter battle_over defense",
}


def state(s):
    p, topic, t, i = s.player, s.topic, s.second, s.index
    shift = t - s.anchor
    setup = set(_SETUP.get(p.match_id, "").split())
    late = topic == "siege"
    help_now = topic == "support"
    group = cohort(i)
    status = (
        "missing"
        if "unobserved" in setup
        else ("dead" if late and "after_death" in setup else "alive")
    )
    living = status == "alive"
    known = status != "missing"
    allied = p.observer_team
    enemy = 5 - allied
    life = 2 if "after_death" in setup and i > 4 else 1
    vacant = "absent_wave" in setup and (late or i == 6)
    fog = "fog" in setup
    # The next observation contains the *surviving* member of this pair.
    # Build it from the current roster, without asking for a future receipt.
    survivor = 341 if "swap" in setup else 342
    target = (
        (290, group)
        if late
        else (250, group)
        if help_now
        else (survivor if i == 2 else 342 if topic == "wave" else 341, group)
    )
    locations = {k: list(_site(p, k)) for k in SITES}
    if late:
        locations.update(
            {
                "retreat": list(_flip(p, (3340, 3060))),
                "flank": list(_flip(p, (5300, 3480))),
                "lane": list(_flip(p, (4410, 4040))),
                "front": list(_flip(p, (4930, 4300))),
                "tower": list(_flip(p, (5020, 4490))),
            }
        )
    if late and vacant:
        # A defender starts near home. A distant high-ground objective can be
        # visible to the team without any claim of a cross-map teleport.
        locations.update(
            {
                "lane": list(_flip(p, (-3870, -3900))),
                "front": list(_flip(p, (-3500, -3680))),
                "retreat": list(_flip(p, (-4660, -4550))),
                "flank": list(_flip(p, (-3500, -3000))),
                "tower": list(_flip(p, (-4550, -3990))),
            }
        )
    xy = locations["lane"]
    units = []

    def unit(entity, kind, team, pos, hp, cohort=None):
        units.append(dict(entity=list(entity), kind=kind, team=team, xy=pos, hp=hp, batch=cohort))

    if known and not vacant:
        for n in range(3):
            if i == 2 and n < 2 and 341 + n != survivor:
                continue  # the earlier shot removed this member
            away = 620 if i == 0 else 0
            offset = 330 + 100 * n + away
            pos = [xy[0] + _flip(p, (offset, 0))[0], xy[1] + _flip(p, (0, 40 * n))[1]]
            unit(
                (341 + n, group),
                "lane",
                enemy,
                pos,
                54 if i in (1, 2) and not n else 302 - 18 * n,
                group,
            )
        for n in range(2):
            offset = -190 - 80 * n - (300 if i == 0 else 0)
            unit(
                (345 + n, group),
                "lane",
                allied,
                [xy[0] + _flip(p, (offset, 0))[0], xy[1]],
                346,
                group,
            )
    if known and not (
        topic == "opening" and "solo" in setup or topic in ("hit", "wave") and "depart" in setup
    ):
        unit(
            (200, 3),
            "hero",
            allied,
            locations[
                "support" if help_now else "other" if "swap" in setup and i == 0 else "retreat"
            ],
            595,
        )
    if known and help_now:
        unit(target, "hero", enemy, locations["objective"], 611)
    if known and late and not fog:
        unit(target, "building", enemy, locations["high"], 1320)
    old_stock = topic == "hit" or topic == "wave" and "stale" in setup
    old_camp = CHAPTERS[0][1] + 1 if i < 3 else s.anchor - 12
    if known and not old_stock and not late and not fog:
        unit((411, group), "neutral", 4, locations["camp"], 310)
    # A history marker is never a claim of present visibility. Losing sight
    # now does not erase the last known sighting during this same first wave.
    seen = []
    if known and i and ("swap" not in setup if i < 3 else not fog):
        when = CHAPTERS[0][1] + 12 if i < 3 else s.anchor - 4
        seen.append(dict(entity=[210, 5], at=list(clock(when)), xy=locations["flank"]))
    # Two independently recorded instants, with no claim about the path in
    # between. A teammate on a different lane alone cannot establish a swap.
    starting_pair = None
    if known and topic == "opening":
        starting_pair = dict(
            clock=list(clock(0)),
            actor=[100, 7],
            life=life,
            ally=[200, 3],
            actor_xy=locations["other" if "swap" in setup else "lane"].copy(),
            ally_xy=locations["lane" if "swap" in setup else "retreat"].copy(),
        )
    recorded = dict(
        starting_pair=starting_pair,
        source=p.source_identity,
        clock=list(clock(t)),
        actor=[100, 7] if known else None,
        life=life,
        status=status,
        xy=xy if living else None,
        sites=locations,
        batch=group if known else None,
        target=list(target) if known and (not vacant or late) else None,
        units=units,
        seen=seen,
        health=(640 if i < 3 else 1200) if living else None,
        mana=(110 if i == 2 else 165 if i < 3 else 485) if living else None,
        hits=(0 if i <= 1 else 1 if i == 2 else i * 18) if living else None,
        gold=(320 + i * 222) if living else None,
        speed=320 if living else None,
        attack_range=(240 if topic == "hit" and "short" in setup else 600) if living else None,
        ready=True if living else None,
        skill=True if living and not fog else None,
        camp_seen=(old_camp if old_stock else t) if known and not late and not fog else None,
        tower="fallen" not in setup if known and topic == "exit" else None,
        route="blocked" not in setup if known and not fog else None,
        wave_eta=18 - shift if known and not vacant else None,
        ally_eta=11 - shift if known and help_now else None,
        objective_eta=(2 if "narrow" in setup else 15) - shift
        if known and help_now and not fog
        else None,
        tp="cooldown" not in setup if living and help_now else None,
        landing="landing" not in setup if known and help_now and not fog else None,
        tp_min=4 if known and help_now else None,
        trigger="death" if late and known else None,
        buyback="broke" not in setup if known and late and not fog else None,
        respawn=22 - shift if known and late else None,
        allies=4 if late and known else None,
        enemies=3 if late and known else None,
    )
    if topic == "exit":
        return departure_state(s, recorded)
    return recorded


class _Ledger:
    """Create source identities before slicing, separately for orders and effects."""

    def __init__(self, p, index, commands):
        self.player = p
        self.i = index
        self.at = CHAPTERS[index][1]
        self.batch = cohort(index)
        self.life = 2 if "after_death" in _SETUP.get(p.match_id, "") and index > 4 else 1
        self.rows = []
        self.first = 1 if commands else 100

    def add(
        self,
        offset,
        kind,
        target=None,
        site=None,
        value=None,
        *,
        pos=None,
        step=0,
        delay=0,
        confirm=0,
        batch=None,
        ordinal=None,
    ):
        time = self.at + offset
        self.rows.append(
            Event(
                self.player,
                self.i,
                self.first + len(self.rows) if ordinal is None else ordinal,
                self.life,
                kind,
                clock(time, step),
                clock(time + delay, step),
                clock(time + delay + confirm, step),
                target=target,
                site=site,
                batch=self.batch if batch is None else batch,
                value=value,
                xy=_flip(self.player, pos) if pos else _site(self.player, site) if site else None,
            )
        )


def _orders(log, flags):
    add, group = log.add, log.batch
    if "missing" in flags or log.i == 7 and "dead" in flags:
        return
    match CHAPTERS[log.i][0]:
        case "opening":
            add(2, "move", site="tower" if "walk" in flags else "front")
        case "hit":
            add(2, "cast", (200, 3), "lane", 55)
            add(3, "attack", (341, group), "front")
        case "wave":
            add(2, "hold" if "withdraw" not in flags else "withdraw", site="lane")
            add(5, "move", site="retreat" if "withdraw" in flags else "camp")
        case "support":
            kind = "walk" if "walk" in flags else "teleport"
            if kind == "teleport":
                add(1, kind, (250, group), "support", step=29)
            else:
                add(2, kind, (250, group), "support")
        case "siege":
            if "defend" in flags:
                add(2, "guard", site="home")
            else:
                add(2, "push", (290, group), "high")
                add(7, "withdraw", site="retreat", pos=(3340, 3060))


def _opening(log, flags):
    add = log.add
    if "no_spot" not in flags:
        add(3, "spot", (210, 5), "flank", delay=1)
    if "early_leave" in flags:
        add(4, "ally_left", (200, 3), "other")
    add(7, "join", (345, 1), "lane")
    if "no_meet" not in flags:
        add(7, "opposing", (341, 1), "lane", pos=(95, -4290))
    if "ambiguous" in flags:
        add(7, "opposing", (341, 2), "lane", pos=(120, -4290))
    add(7, "station", site="lane", pos=(-95, -4320))
    if "no_spot" not in flags:
        add(10, "damage", (210, 5), "lane", 73)
        add(12, "spot", (210, 5), "flank")


def _hit(log, flags):
    add = log.add
    creep = (341, 1)
    other = (342, 1)
    add(3, "launch", creep, "front", 11, step=3)
    if "orphan" not in flags:
        victim = other if "other_creep" in flags else creep
        add(4, "impact", victim, "front", 11, step=2)
        add(4, "lethal", victim, "front", 11, step=3)
        if "other_creep" in flags:
            add(4, "impact", creep, "front", 15, step=4)
    if "counter" not in flags:
        add(
            4,
            "payment",
            other if "other_creep" in flags else creep,
            "front",
            75 if "expensive" in flags else 41,
            step=6,
            delay=1,
            confirm=1,
        )
    if "duplicate" in flags:
        add(4, "payment", creep, "front", 12, step=7, delay=2)
    add(5, "hits", value=1)
    if "partial" not in flags:
        add(8, "hits", value=1)
        add(9, "hits", value=1)
    add(4, "escape", (200, 3), "retreat")
    add(4, "damage", (210, 5), "front", 65, step=5)


def _wave(log, flags):
    add, b = log.add, log.batch
    first, second = (345, b), (346, b)
    for n, member in enumerate((first, second)):
        add(3, "pulling", member, "lane", pos=(-200 + n * 80, -4260))
        changed = (347 + n, b) if "exchanged" in flags else member
        add(6, "pulling", changed, "camp")
    add(7, "neutral", (411, b), "camp")
    add(7, "engaged", first, "camp", 22)
    add(18, "join", (351, b + 1), "lane", pos=(-610, -4270), batch=b + 1)
    add(
        18,
        "opposing",
        (352, b + 1),
        "other" if "other_lane" in flags else "lane",
        pos=(-530, -4200),
        batch=b + 1,
    )
    if "merged" in flags:
        add(18, "opposing", (353, b + 2), "lane", pos=(-515, -4180), batch=b + 2)
    if "merged" not in flags:
        add(
            18,
            "position",
            site="lane",
            batch=b + 1,
            pos=(900, -4210) if "no_reach" in flags else (-370, -4260),
        )
    if not flags.intersection(("merged", "no_reach", "other_lane")):
        add(19, "payment", (352, b + 1), "lane", 38, delay=1, confirm=1, batch=b + 1)


def _support(log, flags):
    add = log.add
    enemy, ally = (250, log.batch), (200, 3)
    walking = "dispersed" in flags or "withdrew" in flags
    if "interrupted" in flags:
        add(4, "gap", value=0)
        return
    if not walking:
        add(2, "channel", enemy, "support")
    if "cancelled" in flags:
        add(5, "cancel", enemy, "support")
    else:
        add(19 if walking else 6, "arrive", enemy, "support")
    if "withdrew" in flags:
        add(4, "ally_left", ally, "retreat")
    if "dispersed" in flags:
        add(10, "fight_end", enemy, "support")
    if not flags.intersection(("withdrew", "dispersed", "cancelled")):
        add(8, "damage", enemy, "support", 108, step=4, delay=1, confirm=1)
        if "objective_first" not in flags:
            add(9, "payment", enemy, "support", 136, delay=1)
    add(3 if "objective_first" in flags else 20, "objective_end", enemy, "objective")


def _siege(log, flags):
    add = log.add
    enemy, building = (210, 5), (290, log.batch)
    if "dead" in flags:
        return
    if "defense" in flags:
        add(8, "defend", (291, log.batch), "home", 66)
        add(9, "spend", site="home", value=85)
        return
    add(5, "contact", building, "high", 89)
    add(6, "spend", enemy, "high", 85)
    if "enemy_returns" in flags:
        add(7, "buyback", enemy, "high", delay=1, confirm=1)
    if "killed" in flags:
        add(10, "damage", enemy, "high", 1200)
        add(10, "death", enemy, "high", step=1, delay=1)
    elif "sealed" not in flags and "unknown" not in flags:
        add(14, "escape", site="retreat", pos=(3340, 3060), delay=2)
    if "unknown" in flags:
        add(11, "gap", value=2)


def _effects(log, flags):
    if "missing" in flags:
        log.add(5, "gap", value=1)
        return
    topic, _ = CHAPTERS[log.i]
    dict(opening=_opening, hit=_hit, wave=_wave, support=_support, siege=_siege)[topic](log, flags)
    # These are explicit synthetic stream seals at registered frame cutoffs.
    # A gap invalidates completeness even when another channel has a seal.
    for offset in sorted(CUTS):
        if any(
            e.occurred[0] <= log.at + offset
            and (e.kind == "gap" or e.known[1] > clock(log.at + offset)[1] >= e.occurred[1])
            for e in log.rows
        ):
            continue
        log.add(offset, "close", ordinal=9000 + offset)


@cache
def _chapter(p, index, commands):
    if CHAPTERS[index][0] == "exit":
        return departure_events(p, commands)
    log = _Ledger(p, index, commands)
    if commands:
        _orders(log, set(_COMMAND.get(p.match_id, "").split()))
    else:
        _effects(log, set(_LATER.get(p.match_id, "").split()))
    return tuple(log.rows)


def _read(s, commands):
    stop = s.second + (ACTION_SECONDS if commands else SPANS[-1])
    events = (
        row
        for i, (_, at) in enumerate(CHAPTERS)
        if s.second <= at + 31 and at <= stop
        for row in _chapter(s.player, i, commands)
        if clock(s.second) < row.occurred and row.known <= clock(stop)
    )
    return tuple(sorted(events, key=lambda e: (e.known, e.occurred, e.id)))


def activity(s):
    return _read(s, True)


def results(s):
    return _read(s, False)


# --- from decision_match_exit.py ---

_HERO = (100, 7)
_NEUTRAL = Target((411, 100), 4, "neutral")


@cache
def exit_schedule():
    return tuple(Selection(player(m), t) for t in (715, 716) for m in MATCHES)


def topics():
    return {
        str(s.player.match_id): {"exit": s.selection_id} for s in exit_schedule() if s.second == 715
    }


def _check(s):
    if type(s) is not Selection or s not in exit_schedule():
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


def exit_activity(s):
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


def exit_results(s):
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


# --- from decision_match_bridge.py ---

_INDEX = 4
_ANCHOR = CHAPTERS[_INDEX][1]
# Explicit exercise rosters. A serial number alone never identifies a wave.
_COHORTS = {
    **{(i, 100): ("lane", 100) for i in (341, 342, 343, 345, 346)},
    **{(i, 101): ("lane", 101) for i in (361, 362)},
    **{(i, 102): ("other", 102) for i in (361, 362)},
}


def _cohort(target):
    if target.entity not in _COHORTS:
        raise ValueError("Unregistered departure group member")
    return _COHORTS[target.entity]


def _stamp(row):
    return row.second, row.tick, row.net_tick


def departure_state(s, recorded):
    """Only observations available at the prompt, including earlier enemy sightings."""
    if type(s) is not Start or s.index != _INDEX:
        raise ValueError("Not a departure prompt")
    point = observation(Selection(s.player, s.second))
    setup = situation(point)
    setup.bind(point)
    who = point.actor
    # A missing landmark has no negative meaning by itself. Explicit tower
    # presence/absence is supplied independently by the starting map state.
    tower = site(s.player, "tower") if recorded["tower"] is True else None
    if (
        who.player != s.player
        or _stamp(who) != clock(s.second)
        or type(recorded["life"]) is not int
        or recorded["life"] != 1
        or recorded["clock"] != list(_stamp(who))
        or recorded["source"] != s.player.source_identity
        or recorded["sites"] != {k: list(site(s.player, k)) for k in SITES}
        or setup.tower != tower
        or point.camp != Camp(9, site(s.player, "camp"), 180)
    ):
        raise ValueError("Mismatched departure profile, clock or geometry")
    units = [
        dict(
            entity=list(u.target.entity),
            kind=u.target.kind,
            team=u.target.team,
            xy=list(u.position),
            hp=u.health,
            batch=_cohort(u.target)[1] if u.target.kind == "lane" else None,
        )
        for u in point.units
    ]
    prior = [
        dict(entity=list(u.target.entity), at=list(_stamp(u)), xy=list(u.position))
        for u in point.last_seen
    ]
    return dict(
        recorded,
        status="alive" if who.position else "missing",
        actor=list(who.entity) if who.entity else None,
        xy=list(who.position) if who.position else None,
        units=units,
        seen=prior,
        batch=_cohort(point.focus)[1] if point.focus else None,
        target=list(point.focus.entity) if point.focus else None,
        health=who.health,
        mana=who.mana,
        hits=who.last_hits,
        ready=point.readiness.attack_ready if point.readiness else None,
        skill={"unknown": None, "met": True, "unmet": False}[skill_state(point)],
        wave_eta=setup.next_wave_eta,
        speed=setup.speed,
        camp_seen=setup.camp_seen,
    )


def _layers(p, commands):
    """Bind each local source before comparing the shared seconds."""
    for t in (_ANCHOR, _ANCHOR + 1):
        s = Selection(p, t)
        point = observation(s)
        if point.actor.player != p or _stamp(point.actor) != clock(t):
            raise ValueError("Mismatched departure selection")
        action = exit_activity(s)
        results = None if commands else exit_results(s)
        DecisionCase(point, action, results)
        # The compact map has only camp 9. Silently dropping another site
        # would allow its last visit to borrow an earlier site's payment.
        for layer in (action, results):
            if layer and (
                layer.trace.camps != (Camp(9, site(p, "camp"), 180),)
                or layer.trace.lane_center != lane_center(p)
            ):
                raise ValueError("Unsupported departure geometry")
        if action:
            order_view(point, action.order)
        yield action if commands else results


def _overlap(left, right, commands):
    a, b = left.trace, right.trace
    size = 11 if commands else 31
    if (
        len(a.frames) != size
        or len(b.frames) != size
        or a.frames[1:] != b.frames[:-1]
        or a.camps != b.camps
        or a.lane_center != b.lane_center
    ):
        raise ValueError("Contradictory departure samples")
    if commands:
        if not left.order or replace(left.order, case_id=b.frames[0].case_id) != right.order:
            raise ValueError("Contradictory departure order")
    # The shared interval is open on the left and closed on the right. Only
    # packets already knowable by the first endpoint must occur in both slices.
    # Compare against the scheduled boundary even if its frame is missing.
    # No sample, contact, or completeness claim is created by this bound.
    first, last = b.frames[0].actor.tick, clock(a.frames[-1].actor.second)[1]
    if tuple(e for e in a.signals if e.occurred.tick > first) != tuple(
        e for e in b.signals if e.known.tick <= last
    ):
        raise ValueError("Contradictory departure packets")
    return a.frames + b.frames[-1:], a.signals + tuple(e for e in b.signals if e.known.tick > last)


def _landmark(p, xy):
    return next((k for k in ("lane", "camp", "base", "other") if xy == site(p, k)), None)


def _order(record):
    p = record.player
    if record.target:
        name, batch = _cohort(record.target)
    else:
        name = _landmark(p, record.destination)
        batch = 9 if name == "camp" else 100
    if not name:
        raise ValueError("Unregistered departure destination")
    # The exercise records the local input synchronously. Combat packets
    # below have separate, explicitly recorded receipt and confirmation times.
    at = _stamp(record)
    return Event(
        p,
        _INDEX,
        1,
        1,
        record.kind,
        at,
        at,
        at,
        actor=record.entity,
        target=record.target.entity if record.target else None,
        site=name,
        batch=batch,
        xy=record.destination,
    )


def _packet(signal, frame, life, following):
    kind = {
        "attack": "attack",
        "neutral_damage": "damage",
        "damage_received": "taken",
        "neutral_gold": "payment",
        "lane_gold": "payment",
        "camp_clear": "clear",
        "death": "death",
    }[signal.kind]
    target = signal.target
    where, batch = _cohort(target) if target and target.kind == "lane" else ("camp", 9)
    xy = frame.actor.position
    if target:
        xy = next(u.position for u in frame.units if u.target == target)
    # The compact ledger only has room for a corroborated death. Do not
    # convert a lone log entry into a death, or make it known ahead of its proof.
    if kind == "death" and not (
        following
        and following.actor.status in ("dying", "dead")
        and following.actor.entity == signal.entity
        and following.actor.tick <= signal.known.tick
    ):
        raise ValueError("Unsupported departure death or premature confirmation")
    if (
        not signal.received
        or signal.camp_site not in (None, batch)
        or where == "camp"
        and (not xy or dist(xy, frame.camp.center) > frame.camp.radius)
    ):
        raise ValueError("Unbound departure packet or camp")
    return Event(
        signal.player,
        _INDEX,
        signal.ordinal,
        life,
        kind,
        _stamp(signal.occurred),
        _stamp(signal.received),
        _stamp(signal.known),
        actor=signal.entity,
        target=target.entity if target else None,
        site=where,
        batch=batch,
        value=signal.amount,
        xy=xy,
    )


def _sample(frame, life, born, following):
    a = frame.actor
    p, t = a.player, a.second
    offset = t - _ANCHOR
    ordinal = 1000 + 20 * offset
    if a.tick is None:
        # Only the scheduled gap has a nominal timestamp. No unit or player
        # location is synthesized. The next received sample reveals the hole.
        if following is None:
            return  # No later packet can confirm a terminal hole. The seal stays absent.
        known = _stamp(following.actor)
        yield Event(p, _INDEX, ordinal + 4, life, "gap", clock(t), known, known, value=1)
        return
    if _stamp(a) != clock(t) or a.entity != (100, 7):
        raise ValueError("Unbound departure sample")
    at = _stamp(a)

    def fact(slot, kind, where, xy, amount, target=None, batch=100):
        return Event(
            p,
            _INDEX,
            ordinal + slot,
            life,
            kind,
            at,
            at,
            at,
            actor=a.entity,
            site=where,
            xy=xy,
            value=amount,
            target=target,
            batch=batch,
        )

    if a.position:
        place = _landmark(p, a.position)
        yield fact(0, "position", place, a.position, a.health)
        if offset in CUTS and a.last_hits is not None:
            yield fact(1, "hits", place, a.position, a.last_hits)
        if born:
            yield fact(2, "spawn", place, a.position, None)
        if place == "base" and a.mana is not None:
            # Even a flat resource trace is retained. The consumer must check
            # life continuity and changes in both resources to claim recovery.
            yield fact(3, "resupply", place, a.position, a.mana)
    elif a.status not in ("dead", "dying"):
        yield fact(4, "gap", None, None, 1)
    # One slot for the first neutral. Additional observations have separate
    # source slots so a disputed victim cannot hide another legal payment.
    neutral_slots = iter((5, *range(11, 20)))
    for u in frame.units:
        target = u.target
        if target in frame.wave:
            name, group = _cohort(target)
            slot = 6 + frame.wave.index(target)
            yield fact(slot, "next", name, u.position, u.health, target.entity, group)
        elif target.kind == "neutral":
            if dist(u.position, frame.camp.center) > frame.camp.radius:
                raise ValueError("Unbound departure camp sighting")
            slot = next(neutral_slots, None)
            if slot is None:
                raise ValueError("Unsupported departure camp roster size")
            yield fact(
                slot, "neutral", "camp", u.position, u.health, target.entity, frame.camp.site
            )
        elif target.kind == "hero" and target.team != p.observer_team:
            yield fact(10, "spot", _landmark(p, u.position), u.position, u.health, target.entity)


def _seals(p, sources, rows):
    for i, layer in enumerate(sources):
        for span in SPANS:
            offset = span + i
            end = clock(_ANCHOR + offset)
            if not all((span, k) in layer.trace.complete_channels for k in AMOUNTS | {"death"}):
                continue
            if any(r.occurred <= end and (r.kind == "gap" or r.known > end) for r in rows):
                continue
            # This seals the starting life only, even if the next life has
            # already begun. It does not assign new-life receipts to this one.
            yield Event(p, _INDEX, 9000 + offset, 1, "close", end, end, end, batch=100)


def departure_events(p, commands):
    """One immutable ledger per layer, with stable ordinals across both windows."""
    if type(commands) is not bool:
        raise ValueError("Unknown departure layer")
    first, second = _layers(p, commands)
    if first is second is None:
        return ()
    if first is None or second is None:
        raise ValueError("Inconsistent availability across adjacent departure slices")
    frames, signals = _overlap(first, second, commands)
    rows = [_order(first.order)] if commands else []
    lives = [1]
    for i, frame in enumerate(frames[1:], 1):
        born = frames[i - 1].actor.status == "dead" and frame.actor.status == "located"
        lives.append(lives[-1] + int(born))
        if not commands:
            following = None
            if frame.actor.tick is None:
                following = next((f for f in frames[i + 1 :] if f.actor.tick is not None), None)
            rows.extend(_sample(frame, lives[i], born, following))
    for signal in signals:
        i = signal.occurred.second - _ANCHOR
        following = frames[i + 1] if i + 1 < len(frames) else None
        rows.append(_packet(signal, frames[i], lives[i], following))
    if not commands:
        rows.extend(_seals(p, (first, second), tuple(rows)))
    if len({r.id for r in rows}) != len(rows):
        raise ValueError("Reused departure event identity")
    return tuple(sorted(rows, key=lambda r: (r.known, r.occurred, r.id)))
