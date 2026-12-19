"""Visible pressure on each side and the opportunity the carry would leave behind."""

from math import dist

from dota_items.sources.carry_response_replay import START

from .carry_defense_teleport import anchors, scroll
from .carry_exit_actions import FARM_REACH
from .carry_exit_context import TOWER_DANGER
from .carry_journey_map import AREA
from .carry_macro import RADIUS
from .carry_relay_camps import tapped
from .carry_relay_choice import _unsafe
from .carry_relay_context import opposite
from .carry_relay_evidence import _linked
from .carry_relay_heroes import risk
from .carry_relay_wave import same_tower
from .carry_response_context import LOOK
from .carry_routes_context import _prior, _toward
from .whole_wave_review import ACCESS

# Classroom alert level, deliberately separate from the hero's low-health gate.
TOWER_LOW = 35


def tower_hit(world, t, tower):
    """A compatible hit in the vicinity of a unique observed tower, without a victim ID."""
    tr = world.track
    here = tr.point(t)
    if not here or not world.hits[tr.name].get(t, {}).get("tower"):
        return False
    choices = [g for g in world.boards[t].enemy if dist(g.pos, here) <= FARM_REACH]
    return len(choices) == 1 and same_tower(tower, choices[0])


def _pressure(board, wave, cohort, view, danger, scene):
    g = wave.tower
    return dict(
        hp=g.hp,
        loss=g.loss,
        low=g.hp is not None and g.hp <= TOWER_LOW,
        falling=g.falling,
        inside=sum(dist(board.creeps[k], g.pos) <= RADIUS for k in cohort),
        guards=sum(dist(p, g.pos) <= RADIUS for p in danger[0]),
        allies=sum(dist(p, g.pos) <= RADIUS for p in view.allies),
        front=risk(wave.point, wave.point, wave.point, *danger),
        other=scene["pressure"]["other"],
        local=scene["pressure"]["local"],
    )


def _farm(world, t, view, keep):
    stay, tr = view["stay"], world.track
    if not stay:
        return dict(
            available=False,
            blocks=["side" if not view["across"] else "no_resource"],
            active=[],
            option=None,
        )
    blocks = _unsafe(stay)
    recent = []
    if keep and dist(tr.point(t), keep.point) <= ACCESS:
        for s in range(max(START, t - LOOK), t):
            if not tr.continuous(s, t) or not world.hits[tr.name].get(s, {}).get("neutral"):
                continue
            struck = tapped(world.boards[s], s, tr.point(s))
            if struck and not struck.ambiguous and _linked(world, struck, s, t, keep):
                recent.append(s)
    return dict(available=not blocks, blocks=blocks, active=recent, option=stay)


def _push(world, t, tower, danger):
    tr, board = world.track, world.boards[t]
    view, here = tr.views[t], tr.point(t)
    start = max(START, t - LOOK)
    strikes = []
    for s in range(t - 1, start - 1, -1):
        if not tr.continuous(s, t) or not any(same_tower(g, tower) for g in world.boards[s].enemy):
            break
        if tower_hit(world, s, tower):
            strikes.append(s)
    creeps = sum(dist(p, tower.pos) <= RADIUS for p in board.allied)
    allies = sum(dist(p, tower.pos) <= RADIUS for p in view.allies)
    # Audit the approach to the outer edge and an exit. No claim that the carry can
    # hit from the edge or that any unit will keep the tower's attention.
    edge = _toward(here, tower.pos, TOWER_DANGER + 1)
    approach = risk(here, edge, tower.pos, *danger)
    back = None
    if view.fountain is not None:
        # Retrace the approach first. A diagonal toward the fountain from the
        # edge could cut through the very tower the route was meant to avoid.
        retreat = _toward(here, view.fountain, max(0, dist(here, view.fountain) - AREA))
        back = sorted(set(risk(edge, here, here, *danger) + risk(here, retreat, retreat, *danger)))
    blocks = []
    if not tower.falling:
        blocks.append("no_decline")
    if not creeps:
        blocks.append("no_creeps")
    if not allies and not strikes:
        blocks.append("no_support")
    if approach:
        blocks.append("path")
    if back is None or back:
        blocks.append("exit_unknown" if back is None else "exit")
    return dict(
        available=not blocks,
        blocks=blocks,
        hp=tower.hp,
        loss=tower.loss,
        distance=round(dist(here, tower.pos)),
        creeps=creeps,
        allies=allies,
        active=strikes[::-1],
        risks=approach,
        back=back,
    )


def freeze(world, row, target, labels):
    t, scene = row["at"], row["view"]
    tr, board = world.track, world.boards[t]
    here, view = tr.point(t), tr.views[t]
    wave = target.wave
    danger = tuple(view.enemies.values()), _prior(tr, t), board.enemy
    kit = scroll(world, t)
    routes = anchors(board, wave, danger, kit["speed"], labels)
    pressure = _pressure(board, wave, row["cohort"], view, danger, scene)
    farm = _farm(world, t, scene, target.keep)
    pushes = [
        (_push(world, t, g, danger), g)
        for g in board.enemy
        if scene["across"] and opposite(g.pos, wave.point) and dist(here, g.pos) <= FARM_REACH
    ]
    push, building = min(
        pushes,
        key=lambda r: (
            not r[0]["available"],
            not r[1].falling,
            r[0]["distance"],
            r[1].pos,
        ),
        default=(None, None),
    )
    return dict(
        at=t,
        failure=row["reason"],
        gap=row["gap"],
        wave=scene["wave"],
        tracked=len(row["cohort"]),
        direct=scene["direct"],
        actor=scene["actor"],
        allies=scene["allies"],
        pressure=pressure,
        kit=kit,
        anchors=routes,
        across=scene["across"],
        farm=farm,
        push=push,
    ), building
