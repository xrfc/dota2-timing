"""Team-visible resources, bounded movement and decision-time observations for one player."""

from collections import Counter
from dataclasses import dataclass
from math import dist

from dota_items.contracts.numeric import number
from dota_items.sources.carry_journey_replay import START, STOP, TRAVEL

from .carry_macro import RADIUS, RESPONSE, _signals
from .carry_macro_evidence import SIDES
from .decision_case import visible_unit
from .review_study_projection import LANE_CLASSES, _explicit, world_position
from .teleports import MAX_WAIT, MIN_JUMP
from .whole_wave_review import ACCESS

JUMP = 700
AREA = 1000
HOME = 1000
SIGHT = 20


def grid(point):
    """Anonymous cells spanning 1000 game units per side. Never export continuous tracks."""
    if point is None:
        return None
    return [round(x / 1000) for x in point]


def vitality(raw, field):
    now, cap = raw.get(field), raw.get("max_" + field)
    if number(now) and number(cap) and cap > 0 and 0 <= now <= cap:
        return now, cap
    return None


def ratio(pair):
    if pair is None:
        return None
    pct = 100 * pair[0] / pair[1]
    return max(0.1, round(pct, 1)) if 0 < pct < 1 else round(pct)


@dataclass(frozen=True, slots=True)
class View:
    resources: dict
    landmarks: dict
    enemies: dict
    allies: tuple
    fountain: tuple | None
    hp: tuple | None
    mana: tuple | None


def _view(frame, team, name, here):
    side = SIDES[team]
    units = {"creep": [], "neutral": []}
    landmarks = {"creep": [], "neutral": []}
    enemies, allies = {}, []
    if here is None:
        return View(units, landmarks, enemies, (), None, None, None)
    for row in frame["units"]:
        if row["class_name"] in LANE_CLASSES and row["team"] == 5 - team:
            kind = "creep"
        elif row["class_name"] == "CDOTA_BaseNPC_Creep_Neutral" and row["team"] == 4:
            kind = "neutral"
        else:
            continue
        unit = visible_unit(row, side, hero=False)
        if unit:
            landmarks[kind].append(unit.position)
            if dist(here, unit.position) <= ACCESS:
                units[kind].append(unit.target.entity)
    for key, row in frame["heroes"].items():
        if key == name:
            continue
        unit = visible_unit(row, side, hero=True)
        if unit is None:
            continue
        if row["team"] == team:
            allies.append(unit.position)
        else:
            enemies[key] = unit.position
    fountains = [world_position(p) for p in frame["fountains"] if p["team"] == team]
    home = fountains[0] if len(fountains) == 1 else None
    raw = frame["heroes"][name]
    return View(
        units,
        landmarks,
        enemies,
        tuple(allies),
        home,
        vitality(raw, "health"),
        vitality(raw, "mana"),
    )


def _break(prev, cur):
    if prev.entity != cur.entity:
        return "identity"
    if prev.position is None or cur.position is None:
        if prev.status in ("dying", "dead") or cur.status in ("dying", "dead"):
            return "life"
        return "gap"
    if dist(prev.position, cur.position) > JUMP:
        return "jump"
    return None


def _cast_seconds(events, name, team):
    result = []
    for e in events:
        if (
            e["log_type"] == "ITEM"
            and e.get("inflictor_name") in TRAVEL
            and e.get("attacker_name") == name
            and e.get("attacker_team") in (None, 0, team)
            and e.get("visible_" + SIDES[team]) is True
            and _explicit(e, "attacker_is_hero", True)
            and _explicit(e, "attacker_is_illusion", False)
        ):
            result.append(e["t"])
    return result


class Track:
    """The name and exact positions are in-memory join keys and never report fields."""

    def __init__(self, obs, frames, events, name):
        self.obs, self.name = obs, name
        self.team = obs.roster[name].observer_team
        self.rows = obs.samples[name]
        self.views = {}
        self.part = {}
        self.breaks = {}
        self.alerts = [
            signal for signal in _signals(obs) if signal[1] == self.team and signal[2] != name
        ]
        self.casts = _cast_seconds(events, name, self.team)
        serial = 0
        for t, row in self.rows.items():
            self.views[t] = _view(frames[t], self.team, name, row.position)
            if {k for k, v in self.views[t].resources.items() if v} != row.near:
                raise ValueError("Visible resource contacts disagree")
            if t > START and (reason := _break(self.rows[t - 1], row)):
                self.breaks[t] = reason
                serial += 1
            self.part[t] = serial

    def point(self, t):
        return self.rows[t].position

    def at_home(self, t):
        fountain = self.views[t].fountain
        return fountain is not None and dist(self.point(t), fountain) <= HOME

    def continuous(self, a, b):
        return self.point(a) is not None and self.part[a] == self.part[b]

    def jumps(self):
        """An earlier visible cast is a clue. It cannot prove the landing mechanism."""
        jumps = []
        for t, reason in self.breaks.items():
            if reason != "jump":
                continue
            a, b = self.point(t - 1), self.point(t)
            eligible = [
                sec for sec in self.casts if 0 < t - sec <= MAX_WAIT and self.continuous(sec, t - 1)
            ]
            jumps.append(
                dict(
                    at=t,
                    origin=grid(a),
                    destination=grid(b),
                    distance=round(dist(a, b)),
                    cast=eligible[0] if len(eligible) == 1 and dist(a, b) >= MIN_JUMP else None,
                )
            )
        return jumps

    def _nearest(self, t, kind, *, far):
        pos, view = self.point(t), self.views[t]
        locations = (
            (dist(pos, p), p) for p in view.landmarks[kind] if not far or dist(pos, p) > AREA
        )
        length, point = min(locations, default=(None, None))
        if point is None:
            return None
        return dict(
            cell=grid(point),
            distance=round(length),
            threats=sum(dist(point, q) <= RADIUS for q in view.enemies.values()),
        )

    def context(self, t):
        """Snapshot at the start of t. No current-second events, future income or role label."""
        pos = self.point(t)
        if pos is None:
            raise ValueError("Cannot freeze an unobserved actor")
        view = self.views[t]
        before = range(max(START, t - SIGHT), t)
        recent = {}
        hits = 0
        for u in before:
            for who, xy in self.views[u].enemies.items():
                recent[who] = u, xy
            hits += sum(
                target == self.name for _, target in self.obs.damage.get((self.team, u), ())
            )
        disappeared = [
            (s, xy)
            for who, (s, xy) in recent.items()
            if who not in view.enemies and dist(xy, pos) <= RADIUS
        ]
        alert = next((r for r in reversed(self.alerts) if 0 <= t - r[0] < RESPONSE), None)
        return dict(
            at=t,
            cell=grid(pos),
            hp=ratio(view.hp),
            mana=ratio(view.mana),
            nearest={k: self._nearest(t, k, far=False) for k in view.landmarks},
            outside={k: self._nearest(t, k, far=True) for k in view.landmarks},
            near_line=len(view.resources["creep"]),
            near_wild=len(view.resources["neutral"]),
            foes=len(view.enemies),
            threats=sum(dist(pos, q) <= RADIUS for q in view.enemies.values()),
            last_seen_age=min((t - s for s, _ in disappeared), default=None),
            friends=sum(dist(pos, q) <= RADIUS for q in view.allies),
            history_seconds=len(before),
            recent_hits=hits,
            alert_age=t - alert[0] if alert else None,
            alert_cell=grid(alert[4]) if alert else None,
            alert_distance=round(dist(pos, alert[4])) if alert else None,
            at_fountain=None if view.fountain is None else self.at_home(t),
        )

    def coverage(self):
        statuses = Counter(r.status for r in self.rows.values())
        result = dict(statuses=statuses, changes=Counter(self.breaks.values()), jumps=self.jumps())
        if sum(statuses.values()) != STOP - START:
            raise ValueError("Lost player observation seconds")
        return result
