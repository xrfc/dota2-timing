"""Public, invented, sparse matches. Fixtures select inputs, never verdicts.

Only the explicit review reader consults the later ledger. In particular the
schedule, current observations and commands do not branch on a future payment,
combat result, hidden enemy or later ability use.
"""

from functools import cache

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
)
from dota_items.contracts.decision_match import (
    site as _site,
)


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
        from .decision_match_bridge import departure_state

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
        from .decision_match_bridge import departure_events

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
