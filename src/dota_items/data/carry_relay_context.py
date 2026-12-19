"""Build a paused comparison. Coordinates and names stay in this in-memory projection."""

from dataclasses import dataclass
from math import dist

from .carry_exit_actions import FARM_REACH
from .carry_journey_map import AREA
from .carry_macro import RADIUS
from .carry_relay_camps import Pack, options
from .carry_relay_heroes import condition, coverage, leg, on_wave, risk
from .carry_relay_wave import Wave, board, group, same_tower
from .carry_routes_context import _prior, _toward
from .review_study_projection import _lane
from .whole_wave_review import ACCESS


class Boards:
    """Lazy cache per observer. Visibility is projected independently on every sample."""

    def __init__(self, frames, team):
        self.frames, self.team = frames, team
        self.cache = {}

    def __getitem__(self, t):
        if t not in self.cache:
            self.cache[t] = board(self.frames, self.team, t)
        return self.cache[t]


@dataclass(frozen=True, slots=True)
class World:
    frames: dict
    track: object
    people: dict
    hits: dict
    boards: Boards


@dataclass(frozen=True, slots=True)
class Targets:
    wave: Wave | None
    pack: Pack | None
    keep: Pack | None


def opposite(a, b):
    return {_lane(a), _lane(b)} == {"top", "bot"}


def _map(tr, t, b, wave):
    here, view = tr.point(t), tr.views[t]
    other = [g for g in b.own if g.falling and not (wave and same_tower(wave.tower, g))]
    pushing = [
        g
        for g in b.enemy
        if g.falling
        and dist(here, g.pos) <= FARM_REACH
        and any(dist(g.pos, p) <= RADIUS for p in b.allied)
        and any(dist(g.pos, p) <= RADIUS for p in view.allies)
    ]
    targets = [wave.point, wave.lead] if wave else []
    if wave and wave.tower:
        targets.append(wave.tower.pos)
    return dict(
        other=len(other),
        local=sum(dist(here, g.pos) <= FARM_REACH for g in other),
        push=len(pushing),
        guards=sum(any(dist(p, q) <= RADIUS for q in targets) for p in view.enemies.values()),
        support=sum(dist(p, here) <= RADIUS for p in view.allies),
        visible_towers=len(b.own),
    )


def _resource(start, pack, speed, danger, home):
    if not pack:
        return None, None
    trip, stance = leg(start, pack.point, speed, danger)
    back = None
    if home is not None:
        exit_point = _toward(stance, home, max(0, dist(stance, home) - AREA))
        back = risk(stance, exit_point, exit_point, *danger)
    return dict(
        **trip,
        count=len(pack.members),
        lane=_lane(pack.point),
        back=back,
        near=dist(start, pack.point) <= FARM_REACH,
    ), stance


def _direct(here, wave, b, speed, danger):
    if wave is None:
        return None
    trip, _ = leg(here, wave.point, speed, danger)
    if on_wave(b, wave, here) <= ACCESS:
        return dict(distance=0, walk=0, risks=risk(here, here, here, *danger), already=True)
    return dict(**trip, already=False)


def freeze(world, t, origin, second, labels):
    """Read positions up to t and hits strictly before t. No later ledger or assignment."""
    tr = world.track
    b, here, view = world.boards[t], tr.point(t), tr.views[t]
    wave = group(world.boards, t, here)
    actor = condition(tr, world.frames, world.hits[tr.name], t)
    speed = actor["speed"]
    danger = (tuple(view.enemies.values()), _prior(tr, t), b.enemy)
    actor.update(lane=_lane(here), risks=risk(here, here, here, *danger))
    direct = _direct(here, wave, b, speed, danger)
    (pack, basis), current = options(b, t, here, second or origin)
    if second:
        # Already started the extra group. Do not budget a third on the same return plan.
        pack, basis = (
            (current, "started")
            if current and dist(here, current.point) <= ACCESS
            else (None, None)
        )
    camp, stance = _resource(here, pack, speed, danger, view.fountain)
    onward = leg(stance, wave.point, speed, danger)[0] if camp and wave else None
    # A known resource on the current side is necessary for a split. Merely having
    # a teammate elsewhere is not a reason to stay on an empty side.
    keep = None
    stay = None
    if wave and opposite(here, wave.point):
        local = [p for p in (current, pack) if p and opposite(p.point, wave.point)]
        for option in sorted(local, key=lambda x: dist(here, x.point)):
            travel, _ = _resource(here, option, speed, danger, view.fountain)
            if not keep or (travel["near"] and not travel["risks"] and travel["back"] == []):
                keep, stay = option, dict(**travel, current=option == current)
                if travel["near"] and not travel["risks"] and travel["back"] == []:
                    break
    scene = dict(
        at=t,
        actor=actor,
        pressure=_map(tr, t, b, wave),
        wave=wave.view(here) if wave else None,
        allies=coverage(world, t, wave, danger, labels),
        direct=direct,
        camp=camp,
        basis=basis,
        onward=onward,
        stay=stay,
        started=second.at if second else None,
        current=len(current.members) if current else 0,
        across=None if not wave else opposite(here, wave.point),
        spawners=bool(b.sites),
    )
    return scene, Targets(wave, pack, keep)
