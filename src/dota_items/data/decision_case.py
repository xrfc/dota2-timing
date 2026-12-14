"""Build one pre-update view and validate each requested reveal against that exact view."""

from dataclasses import asdict, fields
from math import dist

from dota_items.contracts.decision_case import (
    ORDER_SECONDS,
    Camp,
    DecisionPoint,
    EvidenceLink,
    LastSeen,
    Readiness,
    RecordedOrder,
    Target,
    VisibleUnit,
    require_consistent_clocks,
)
from dota_items.contracts.decision_trace import ACTION_SPAN, HORIZONS, DecisionCase, Trace
from dota_items.contracts.numeric import number
from dota_items.contracts.transition_player import PlayerSample

from .decision_conditions import candidates
from .decision_events import VERSION, activity_events, episodes, outcome_events
from .decision_income import neutral_income
from .decision_windows import motion_step, window_summary
from .review_study_projection import LANE_CLASSES, world_position
from .transition_player import observe


def visible_unit(row, side, *, hero):
    """Project an observed living unit without consulting the other team or a later tick."""
    if type(row) is not dict or type(row.get("visibility", {})) is not dict:
        raise ValueError("Invalid unit observation")
    visibility = row.get("visibility", {}).get(side, "unknown")
    if visibility in ("unknown", "hidden"):
        return None
    if visibility != "visible":
        raise ValueError("Invalid unit visibility")
    name = row.get("class_name")
    if hero:
        if type(name) is not str or not name.startswith("CDOTA_Unit_Hero_"):
            raise ValueError("Invalid observed hero")
        kind = "hero"
    elif name == "CDOTA_BaseNPC_Creep_Neutral":
        kind = "neutral"
    elif name in LANE_CLASSES:
        kind = "siege" if name.endswith("_Siege") else "lane"
    else:
        return None
    state, hp = row.get("life_state"), row.get("health")
    if state is not None and (type(state) is not int or state not in (0, 1, 2)):
        raise ValueError("Invalid observed life state")
    if state != 0 or hp is None or (number(hp) and hp <= 0):
        return None
    if any(row.get(k) is not None and not number(row[k]) for k in ("x", "y")):
        raise ValueError("Invalid visible coordinates")
    position = world_position(row)
    entity = row.get("entity_index"), row.get("entity_serial")
    if position is None or None in entity:
        return None
    return VisibleUnit(Target(entity, row.get("team"), kind), position, hp)


def _prior_sightings(actor, visible, history):
    """Only confirmed visible contacts on earlier ticks of this observer's timeline."""
    if type(history) is not tuple:
        raise ValueError("Expected a frozen history")
    known = {}
    previous = None
    for point in history:
        if type(point) is not DecisionPoint:
            raise ValueError("Expected a projected observation")
        sample = point.actor
        if (
            sample.player != actor.player
            or sample.second >= actor.second
            or sample.tick is None
            or actor.tick is None
            or sample.tick >= actor.tick
            or sample.net_tick > actor.net_tick
            or previous is not None
            and (
                sample.second <= previous.second
                or sample.tick <= previous.tick
                or sample.net_tick < previous.net_tick
            )
        ):
            raise ValueError("History belongs to a different observer or clock")
        previous = sample
        for unit in point.units:
            index = unit.target.entity[0]
            known.pop(index, None)
            if unit.target.kind == "hero" and unit.target.team != actor.player.observer_team:
                known[index] = LastSeen(
                    unit.target, unit.position, sample.second, sample.tick, sample.net_tick
                )
    for unit in visible:
        known.pop(unit.target.entity[0], None)
    if actor.entity is not None:
        known.pop(actor.entity[0], None)
    return tuple(known[i] for i in sorted(known))


def _readiness(actor, heroes):
    if actor.health is None:
        return None
    selected = next(row for row in heroes if row.get("player_slot") == actor.player.player_slot)
    raw = selected.get("readiness")
    if raw is None:
        return None
    if type(raw) is not dict or raw.keys() - {f.name for f in fields(Readiness)}:
        raise ValueError("Unexpected readiness source")
    copied = dict(raw)
    if (slots := copied.get("equipped_slots")) is not None:
        if type(slots) is not list:
            raise ValueError("Invalid equipment observation")
        copied["equipped_slots"] = tuple(slots)
    return Readiness(**copied)


def decision_at(
    actor: PlayerSample,
    frame: dict | None,
    *,
    resource_index: int,
    camp: Camp | None = None,
    history: tuple[DecisionPoint, ...] = (),
) -> DecisionPoint:
    """Join a bound #156 sample to its own frame, supplied by the same trusted producer."""
    if (
        type(actor) is not PlayerSample
        or type(resource_index) is not int
        or not 0 <= resource_index < 30
    ):
        raise ValueError("Expected a bound player sample and resource index")
    if actor.status == "missing_frame":
        if frame is not None:
            raise ValueError("A gap cannot borrow another frame")
        return DecisionPoint(actor, (), None, camp=camp, unit_feed=False)
    if (
        type(frame) is not dict
        or observe(actor.player, frame, resource_index=resource_index) != actor
    ):
        raise ValueError("Sample and observation frame do not agree")
    if actor.status == "missing_entity_manager":
        return DecisionPoint(actor, (), None, camp=camp, unit_feed=False)
    side = "radiant" if actor.player.observer_team == 2 else "dire"
    if frame.get("units") is not None and type(frame["units"]) is not list:
        raise ValueError("Invalid observed unit channel")
    visible = []
    wave = []
    for hero, rows in ((True, frame["heroes"]), (False, frame.get("units") or [])):
        for row in rows:
            if hero and row.get("player_slot") == actor.player.player_slot:
                continue
            unit = visible_unit(row, side, hero=hero)
            if unit is not None:
                visible.append(unit)
                # Cohort membership is observed at tick start, never from later hits.
                if not hero and row.get("observed_wave_member") is True:
                    wave.append(unit.target)
    visible.sort(key=lambda unit: unit.target.entity)
    # Ties use canonical entity order. This marker does not imply reach or a last-hit opportunity.
    focus = None
    if actor.position is not None:
        enemy = (
            u
            for u in visible
            if u.target.team != actor.player.observer_team and u.target.kind in ("lane", "siege")
        )
        nearest = min(enemy, key=lambda u: dist(actor.position, u.position), default=None)
        if nearest is not None:
            focus = nearest.target
    return DecisionPoint(
        actor,
        tuple(visible),
        focus,
        tuple(sorted(wave, key=lambda t: t.entity)),
        camp,
        _readiness(actor, frame["heroes"]),
        _prior_sightings(actor, visible, history),
        frame.get("units") is not None,
    )


def before_view(point: DecisionPoint) -> dict:
    """One tick, closed at both ends, with no stage availability or future identity."""
    if type(point) is not DecisionPoint:
        raise ValueError("Only the decision-time observation can enter the blind view")
    return {
        **asdict(point),
        "stage": "observation",
        "role": "unknown",
        "candidate_actions": candidates(point),
        "case_id": point.case_id,
        "observation_window": [point.actor.second, point.actor.second],
    }


def order_view(point: DecisionPoint, order: RecordedOrder | None) -> dict:
    actor = point.actor
    result = dict(
        schema=point.schema,
        stage="action",
        case_id=point.case_id,
        start_second=actor.second,
        order_stop_exclusive=actor.second + ORDER_SECONDS,
    )
    if order is None:
        return {**result, "order_status": "missing", "order": None}
    if not (
        type(order) is RecordedOrder
        and order.case_id == point.case_id
        and order.player == actor.player
        and order.entity == actor.entity
        and actor.second <= order.second < actor.second + ORDER_SECONDS
        and order.tick > actor.tick
        and order.net_tick >= actor.net_tick
        and (order.target is None or any(u.target == order.target for u in point.units))
    ):
        raise ValueError("Order belongs to a different observation, target or clock")
    return {
        **result,
        "order_status": "recorded",
        "order": {
            "entity": order.entity,
            "second": order.second,
            "tick": order.tick,
            "net_tick": order.net_tick,
            "kind": order.kind,
            "target": asdict(order.target) if order.target is not None else None,
            "destination": order.destination,
        },
    }


def link_evidence(
    point: DecisionPoint, links: tuple[EvidenceLink, ...], *, horizon=8
) -> list[dict]:
    """Report independent matches. A partial overlap is never upgraded to a native join."""
    if type(links) is not tuple or type(horizon) is not int or horizon <= 0:
        raise ValueError("Invalid observation interval")
    actor = point.actor
    if not links:
        return []
    start, end = actor.second, actor.second + horizon
    rows = {}
    for link in links:
        if (
            type(link) is not EvidenceLink
            or link.player != actor.player
            or link.actor_entity != actor.entity
            or actor.tick is None
            or link.reference in rows
        ):
            raise ValueError("Invalid or repeated cross-case link")
        presence = point.focus is not None
        rows[link.reference] = {
            **asdict(link),
            "same_second": link.second == start,
            "exact_tick": link.tick == actor.tick,
            "same_target": link.target == point.focus
            if presence and link.target is not None
            else None,
            "in_wave": point.focus in link.members if presence and link.members else None,
            "same_window": (link.start, link.end) == (start, end),
            "overlap_samples": max(0, min(end, link.end) - max(start, link.start) + 1),
            "covers": link.start <= start and end <= link.end,
        }
    require_consistent_clocks((actor, *point.last_seen, *links))
    return sorted(rows.values(), key=lambda row: (row["tick"], row["module"], row["reference"]))


def _positions(trace, *, include_results):
    records = []
    previous = None
    for point in trace.frames:
        a = point.actor
        status, delta = motion_step(previous, a) if previous else ("initial", None)
        row = dict(
            second=a.second,
            tick=a.tick,
            net_tick=a.net_tick,
            entity=a.entity,
            position=a.position,
            connection=status,
            displacement=delta if status == "continuous" else None,
        )
        if include_results:
            row.update(status=a.status, health=a.health, mana=a.mana, last_hits=a.last_hits)
        records.append(row)
        previous = a
    return records


def action_view(case: DecisionCase) -> dict:
    if type(case) is not DecisionCase or case.results is not None:
        raise ValueError("The action projection cannot accept an outcome")
    layer = case.action
    view = order_view(case.point, layer.order if layer else None)
    trace = layer.trace if layer else Trace((case.point,))
    events = activity_events(trace)
    return {
        **view,
        "span": layer.span if layer else ACTION_SPAN,
        "source_present": layer is not None,
        "detector": VERSION,
        "positions": _positions(trace, include_results=False),
        "events": events,
        "episodes": episodes(events),
    }


def outcome_view(case: DecisionCase) -> dict:
    """Only here may action and consequence be put side by side. No alternative is observed."""
    if type(case) is not DecisionCase:
        raise ValueError("Expected a unified decision")
    point, layer = case.point, case.results
    trace = layer.trace if layer else Trace((point,))
    after = outcome_events(trace)
    actions = activity_events(case.action.trace) if case.action else []
    combined = sorted(
        actions + after, key=lambda e: (e["known"]["second"], e["known"]["tick"] or 0)
    )
    payload = dict(
        schema=point.schema,
        stage="outcome",
        case_id=point.case_id,
        unchosen_outcome="unknown",
        source_present=layer is not None,
        detector=VERSION,
        windows=[window_summary(trace, h) for h in HORIZONS],
        samples=_positions(trace, include_results=True),
        events=after,
        episodes=episodes(combined),
        links=link_evidence(point, layer.links if layer else ()),
    )
    if layer and layer.neutral_intervals:
        payload["neutral_evidence"] = {
            "schema": "synthetic-neutral/1",
            "intervals": [asdict(row) for row in layer.neutral_intervals],
        }
    if layer and layer.neutral_records:
        payload["attack_income"] = neutral_income(case)
    return payload
