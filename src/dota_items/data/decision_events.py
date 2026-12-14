"""Causal, observer-relative events in synthetic episodes. No fitted labels or intent."""

from dataclasses import asdict, dataclass
from itertools import pairwise
from math import dist
from statistics import fmean

from dota_items.contracts.decision_trace import ACTION_SIGNALS, Signal, Trace
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.contracts.transition_player import PlayerSample

from .decision_windows import life, motion_step

VERSION = "synthetic-contact/1"
# Local synthetic radius. This is not an attack range or a registered route label.
WAVE_RADIUS = 500


def _clock(value):
    return {"second": value.second, "tick": value.tick, "net_tick": value.net_tick}


class _Journal:
    def __init__(self, trace):
        self.origin = trace.frames[0]
        self.lane = trace.lane_center
        self.case_id = self.origin.case_id
        self.events = []

    def add(
        self,
        kind,
        source,
        actor,
        *,
        start=None,
        at=None,
        known=None,
        target=None,
        amount=None,
        reason=None,
        change=None,
        ordinal=None,
        attack=None,
        received=None,
        contributor=None,
        site=None,
    ):
        """Store evidence endpoints, never a start-time prediction of the completed event."""
        at = at or actor
        known = known or at
        stamp = _clock(known)
        self.events.append(
            dict(
                kind=kind,
                source=source,
                entity=actor.entity,
                target=asdict(target) if target else None,
                start=_clock(start or at),
                end=_clock(at),
                known=stamp,
                status="unknown" if reason else "observed",
                missing_reason=reason,
                amount=amount,
                change=change,
                ordinal=ordinal,
                **({"attack": asdict(attack)} if attack is not None else {}),
                **({"received": _clock(received)} if received is not None else {}),
                **({"contributor": asdict(contributor)} if contributor is not None else {}),
                **({"site": site} if site is not None else {}),
            )
        )

    def finish(self):
        self.events.sort(
            key=lambda e: (
                e["known"]["second"],
                e["known"]["tick"] or 0,
                e["end"]["tick"] or 0,
                e["ordinal"] if e["ordinal"] is not None else -1,
                e["kind"],
                e["target"]["entity"] if e["target"] else (),
            )
        )
        for event in self.events:
            event["event_id"] = protocol_digest([VERSION, self.case_id, event])
        return self.events


def _wave_center(point, origin):
    # Keep the original membership fixed. A smaller surviving subset would move the centroid.
    if not origin.wave:
        return None
    positions = [u.position for u in point.units if u.target in origin.wave]
    if len(positions) != len(origin.wave):
        return None
    return tuple(fmean(coords) for coords in zip(*positions, strict=True))


@dataclass
class _Movement:
    previous_direction: str | None = None
    first: PlayerSample | None = None
    away: bool = False
    first_change: dict | None = None

    def trend(self, journal, direction, a, b, source, change, site=None):
        if direction != self.previous_direction:
            self.first = a
            self.previous_direction = direction
            self.first_change = change
        elif direction and self.first and b.second - self.first.second == 2:
            if change is not None:
                # Event start spans both adjacent steps. Attribute the full distance change.
                change = {k: self.first_change[k] + value for k, value in change.items()}
            journal.add(direction, source, b, start=self.first, change=change, site=site)
            self.first = None


def _wave(journal, state, left, right, *, continuous):
    a, b = left.actor, right.actor
    # The continuous exercise registers a lane area *before* any actions.
    # Losing a creep cannot move it. Do not silently switch reference frames.
    if journal.lane is not None:
        source = "lane"
        previous = current = journal.lane
    else:
        source = "wave"
        previous, current = _wave_center(left, journal.origin), _wave_center(right, journal.origin)
    if current is None or previous is None or not continuous:
        if previous is not None and current is None:
            journal.add(
                "wave_no_longer_observable", "wave", b, start=a, reason="members_unobserved"
            )
        return _Movement()
    earlier = dist(a.position, previous)
    alone = dist(b.position, previous)
    later = dist(b.position, current)
    change = dict(player=alone - earlier, reference=later - alone)
    approached = alone < earlier and later < earlier
    withdrew = alone > earlier and later > earlier
    direction = "approach_wave" if approached else "move_away_from_wave" if withdrew else None
    state.trend(journal, direction, a, b, source, change)
    if earlier <= WAVE_RADIUS < later:
        # Only attribute a crossing to the player if the old reference suffices.
        if alone > WAVE_RADIUS:
            journal.add("leave_wave_area", source, b, start=a, change=change)
            state.away = True
        else:
            journal.add("wave_moved_out", "wave", b, start=a, change=change)
    if later <= WAVE_RADIUS < earlier:
        if alone <= WAVE_RADIUS:
            kind = "return_to_wave" if state.away else "enter_wave_area"
            journal.add(kind, source, b, start=a, change=change)
        else:
            journal.add("wave_moved_in", "wave", b, start=a, change=change)
        state.away = False
    return state


def _camp(journal, state, a, b, camp):
    previous = dist(a.position, camp.center)
    current = dist(b.position, camp.center)
    state.trend(
        journal, "approach_camp" if current < previous else None, a, b, "camp", None, camp.site
    )
    if previous > camp.radius >= current:
        journal.add("enter_camp_area", "camp", b, start=a, site=camp.site)
    if previous <= camp.radius < current:
        journal.add("leave_camp_area", "camp", b, start=a, site=camp.site)


def _contacts(journal, left, right):
    a, b = left.actor, right.actor
    team = b.player.observer_team
    old = {u.target: u for u in left.units}
    new = {u.target: u for u in right.units}
    for target in old.keys() - new.keys():
        if target.kind == "hero" and target.team != team:
            journal.add(
                "enemy_visibility_lost",
                "units",
                b,
                start=a,
                target=target,
                reason="no_current_contact",
            )
    for target, unit in new.items():
        if target not in old:
            if target.kind == "neutral":
                journal.add("neutral_observed", "units", b, target=target)
            elif target.kind == "hero" and target.team != team:
                journal.add("enemy_visible", "units", b, target=target)
        elif target.kind == "hero" and motion_step(a, b)[0] == "continuous":
            before = old[target].position
            if (
                0 < dist(before, unit.position) <= 700
                and dist(unit.position, a.position) < dist(before, a.position)
                and dist(unit.position, b.position) < dist(before, a.position)
            ):
                kind = "ally_approaching" if target.team == team else "enemy_approaching"
                journal.add(kind, "units", b, start=a, target=target)


def _signal(journal, trace, signal: Signal):
    kind = signal.kind
    if kind == "attack":
        kind = {
            "lane": "attack_lane_creep",
            "siege": "attack_lane_creep",
            "neutral": "attack_neutral",
            "hero": "attack_hero",
        }[signal.target.kind]
    frame = trace.frames[signal.occurred.second - journal.origin.actor.second]
    site = signal.camp_site
    if signal.target is not None and signal.target.kind == "neutral":
        unit = next(u for u in frame.units if u.target == signal.target)
        site = next(
            (c.site for c in trace.camps if dist(unit.position, c.center) <= c.radius), None
        )
    journal.add(
        kind,
        "event_log",
        frame.actor,
        at=signal.occurred,
        known=signal.known,
        target=signal.target,
        amount=signal.amount,
        ordinal=signal.ordinal,
        attack=signal.attack,
        received=signal.received,
        contributor=signal.contributor,
        site=site,
    )


def activity_events(trace: Trace):
    """Project only movement, visible contact and actual attack/cast records."""
    journal = _Journal(trace)
    wave, position = _Movement(), _Movement()
    camps = {c: _Movement() for c in trace.camps}
    start = journal.origin.actor
    if start.position is not None:
        journal.add("position_available", "actor", start)
    last_bound = start if start.entity is not None else None
    if start.tick is not None:
        for u in journal.origin.units:
            if u.target.kind == "neutral":
                journal.add("neutral_observed", "units", start, target=u.target)
            if u.target.kind == "hero" and u.target.team != start.player.observer_team:
                journal.add("enemy_visible", "units", start, target=u.target)
    for left, right in pairwise(trace.frames):
        a, b = left.actor, right.actor
        _contacts(journal, left, right)
        status, delta = motion_step(a, b)
        wave = _wave(journal, wave, left, right, continuous=status == "continuous")
        if b.entity is not None:
            if last_bound and b.entity != last_bound.entity:
                journal.add("entity_changed", "actor", b, start=last_bound)
            last_bound = b
        if status != "continuous":
            camps, position = {c: _Movement() for c in camps}, _Movement()
            if status == "jump":
                journal.add("displacement_jump", "actor", b, start=a, reason="cause_unknown")
            if a.position is not None and b.position is None:
                journal.add("position_lost", "actor", b, start=a, reason="unlocated")
            elif a.position is None and b.position is not None:
                journal.add("position_available", "actor", b)
            continue
        position.trend(journal, "stationary" if delta == (0, 0) else None, a, b, "actor", None)
        for camp, state in camps.items():
            _camp(journal, state, a, b, camp)
    for s in trace.signals:
        if s.kind in ACTION_SIGNALS:
            _signal(journal, trace, s)
    return journal.finish()


def outcome_events(trace: Trace):
    """A state change is independent of whether a death or attributed gain was recorded."""
    journal = _Journal(trace)
    for left, right in pairwise(trace.frames):
        a, b = left.actor, right.actor
        if life(b) in ("dying", "dead") and (life(b) != life(a) or b.entity != a.entity):
            journal.add(life(b) + "_observed", "life", b)
        if a.entity is None or a.entity != b.entity:
            continue
        if a.health is not None and b.health is not None and a.health > b.health:
            journal.add("health_decreased", "life", b, start=a, amount=a.health - b.health)
        if life(a) == "dead" and life(b) == "alive":
            journal.add("respawn_observed", "life", b, start=a)
    for s in trace.signals:
        if s.kind not in ACTION_SIGNALS:
            _signal(journal, trace, s)
    return journal.finish()


_PHASE = {
    "attack_lane_creep": "lane_attack",
    "leave_wave_area": "left_wave",
    "approach_camp": "toward_camp",
    "enter_camp_area": "inside_camp",
    "attack_neutral": "neutral_attack",
    "stationary": "stationary",
    "attack_hero": "combat_contact",
    "damage_dealt": "combat_contact",
    "damage_received": "combat_contact",
    "neutral_gold": "neutral_credit",
    "lane_gold": "lane_credit",
    "return_to_wave": "back_to_wave",
    "entity_changed": "interrupted",
    "position_lost": "interrupted",
    "displacement_jump": "interrupted",
}


def episodes(events):
    """Provide a traceable sequence, not one forced intent per decision."""
    result = []
    # An independently confirmed death may arrive after the movement samples.
    # On the outcome side even a late log prevents stitching across lives.
    breaks = [
        e["end"]["tick"]
        for e in events
        if e["kind"] in {"death", "dying_observed", "dead_observed", "respawn_observed"}
    ]
    departure = clear = None
    for event in events:
        code = event["kind"]
        if code == "leave_wave_area":
            departure, clear = event, None
        elif (
            code == "camp_clear"
            and departure
            and event["entity"] == departure["entity"]
            and departure["end"]["tick"] < event["end"]["tick"]
        ):
            # A receipt from an older excursion may arrive during this one.
            clear = event
        elif code in (
            "entity_changed",
            "position_lost",
            "displacement_jump",
            "wave_no_longer_observable",
            "wave_moved_in",
            "enter_wave_area",
        ):
            departure = clear = None
        phase = _PHASE.get(code)
        if phase is None:
            continue
        refs = [event["event_id"]]
        if code == "return_to_wave":
            if (
                clear
                and clear["entity"] == event["entity"]
                and clear["known"]["tick"] < event["end"]["tick"]
                and not any(
                    departure["end"]["tick"] <= tick <= event["end"]["tick"] for tick in breaks
                )
            ):
                phase = "return_after_clear"
                refs.insert(0, clear["event_id"])
            departure = clear = None
        result.append(dict(phase=phase, evidence=refs, known=event["known"]))
    return result or [dict(phase="unknown", evidence=[], known=None)]
