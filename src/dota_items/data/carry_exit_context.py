"""The view at the start of an arrival second, independent of its later outcome."""

from math import dist

from dota_items.sources.carry_response_replay import START

from .carry_exit_evidence import MOVE, between, pursuit, retreating
from .carry_exit_window import friend_position, local_hits
from .carry_journey_map import grid, ratio, vitality
from .carry_macro import RADIUS
from .carry_response_context import GOAL_TYPES, LOOK, _assault, _hp_loss, _visible_goals
from .carry_response_mobility import BLOCKING, _moves
from .review_study_projection import world_position

TOWER_REVIEW = 1800
TOWER_DANGER = 900


def _vitals(track, frames, name, at):
    row = frames[at]["heroes"][name]
    samples = track.obs.samples[name]
    recent = []
    for s in range(at, max(START, at - LOOK) - 1, -1):
        if samples[s].entity != samples[at].entity or samples[s].position is None:
            break
        recent.append(frames[s]["heroes"][name])
    return dict(
        hp=ratio(vitality(row, "health")),
        loss=_hp_loss(recent[::-1]) if len(recent) == LOOK + 1 else None,
    )


def _towers(track, frames, at):
    here = track.point(at)
    history = [_visible_goals(frames[s], track.team) for s in range(max(START, at - LOOK), at + 1)]
    result = []
    for key, g in history[-1].items():
        if GOAL_TYPES[g["class_name"]] != "tower":
            continue
        point = world_position(g)
        if dist(point, here) > TOWER_REVIEW:
            continue
        opposing = g["team"] != track.team
        records = [
            v[key]
            for v in history
            if key in v
            and v[key]["team"] == g["team"]
            and v[key]["class_name"] == g["class_name"]
            and world_position(v[key]) == point
        ]
        loss = _hp_loss(records) if len(records) == LOOK + 1 else None
        heroes, creeps = _assault(frames[at], track.team, g)
        result.append(
            dict(
                opposing=opposing,
                gap=round(dist(here, point)),
                hp=ratio(vitality(g, "health")),
                loss=loss,
                heroes=heroes,
                creeps=creeps,
                defenders=sum(dist(point, p) <= RADIUS for p in track.views[at].enemies.values())
                if opposing
                else None,
                cell=grid(point),
            )
        )
    return sorted(result, key=lambda r: (r["gap"], r["cell"], r["opposing"]))


def _ally(track, frames, signal, t, point):
    if point is None:
        return None
    key = signal[2]
    row = _vitals(track, frames, key, t)
    home_gain = retreating(track, key, t)
    attackers = [
        source
        for s in range(max(START, t - LOOK, signal[0] - 1), t)
        for source, victim in track.obs.damage.get((track.team, s), ())
        if victim == key
    ]
    return dict(
        **row,
        gap=round(dist(track.point(t), point)),
        cell=grid(point),
        close=dist(track.point(t), point) <= RADIUS,
        home_gain=home_gain,
        back=home_gain is not None and home_gain >= MOVE,
        hits=len(attackers),
        attackers=len(set(attackers)),
    )


def _opponents(track, frames, signal, t, ally, nearby):
    """Only the actor's current team-visible opponents. No observer on the opposing team."""
    original = signal[3]
    me = track.point(t)
    positions = track.views[t].enemies
    result = []
    for enemy, point in positions.items():
        if dist(point, me) > TOWER_REVIEW and enemy != original:
            continue
        hp = ratio(vitality(frames[t]["heroes"][enemy], "health"))
        away, advance = pursuit(track, frames, enemy, t)
        targeting = ally is not None and any(
            (enemy, signal[2]) in track.obs.damage.get((track.team, s), ())
            for s in range(max(START, t - LOOK, signal[0] - 1), t)
        )
        result.append(
            dict(
                hp=hp,
                original=enemy == original,
                gap=round(dist(point, me)),
                cell=grid(point),
                away=away,
                advance=advance,
                fleeing=away is not None and away >= MOVE,
                follows=advance is not None and advance >= MOVE,
                screen=between(me, ally, point),
                threat=targeting,
                engaged=any(enemy in pair for pair in nearby),
                struck=(track.name, enemy) in nearby,
                under_fire=(enemy, track.name) in nearby,
            )
        )
    return sorted(result, key=lambda k: (k["gap"], not k["original"], k["cell"]))


def freeze(track, frames, hits, signal, t):
    """Only frames through t and packets strictly before t. Never use the end of a bout."""
    if track.point(t) is None or t < signal[0]:
        raise ValueError("Cannot evaluate an unobserved pause")
    before = range(max(START, t - LOOK), t)
    recent = [(s, hit) for s in before for hit in local_hits(track, s)]
    ally = friend_position(track, signal, t)
    view = track.views[t]
    nearby = [hit for _, hit in recent]
    enemies = _opponents(track, frames, signal, t, ally, nearby)
    towers = _towers(track, frames, t)
    pos = track.point(t)
    closest = track.context(t)
    movement = _moves(track, frames, t)
    flags = movement["state"]
    control = None if flags is None else sorted(set(flags) & BLOCKING)
    return dict(
        at=t,
        actor=dict(
            **_vitals(track, frames, track.name, t),
            mana=ratio(view.mana),
            control=control,
            disarmed=None if flags is None else "disarmed" in flags,
            movement={
                k: movement[k]
                for k in ("items_incomplete", "scroll_unknown", "recent_scroll", "options")
            },
            cell=grid(pos),
            foes=closest["threats"],
            friends=closest["friends"],
            near_line=closest["near_line"],
            near_wild=closest["near_wild"],
            nearest=closest["nearest"],
            last_seen_age=closest["last_seen_age"],
            home=closest["at_fountain"],
        ),
        ally=_ally(track, frames, signal, t, ally),
        enemies=enemies,
        towers=towers,
        recent=dict(
            last_local=None if not recent else recent[-1][0],
            incoming=sum(b == track.name for a, b in nearby),
            outgoing=sum(a == track.name for a, b in nearby),
            tower_in=sum(hits.get(s, {}).get("tower_in", 0) for s in before),
            tower_out=sum(hits.get(s, {}).get("tower", 0) for s in before),
        ),
        origin=round(dist(pos, signal[4])),
    )
