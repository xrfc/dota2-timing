"""Build one pre-update view and validate each requested reveal against that exact view."""

from dataclasses import asdict
from math import dist

from dota_items.contracts.decision_case import (
    END_OFFSET,
    ORDER_SECONDS,
    DecisionPoint,
    EndObservation,
    RecordedOrder,
    Target,
    VisibleUnit,
)
from dota_items.contracts.numeric import number
from dota_items.contracts.transition_player import PlayerSample

from .review_study_projection import LANE_CLASSES, world_position
from .transition_player import observe


def _visible_unit(row, side, *, hero):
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


def decision_at(actor: PlayerSample, frame: dict | None, *, resource_index: int) -> DecisionPoint:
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
        return DecisionPoint(actor, (), None)
    if (
        type(frame) is not dict
        or observe(actor.player, frame, resource_index=resource_index) != actor
    ):
        raise ValueError("Sample and observation frame do not agree")
    if actor.status == "missing_entity_manager":
        return DecisionPoint(actor, (), None)
    side = "radiant" if actor.player.observer_team == 2 else "dire"
    if type(frame.get("units")) is not list:
        raise ValueError("Missing observed unit channel")
    visible = []
    for hero, rows in ((True, frame["heroes"]), (False, frame["units"])):
        for row in rows:
            if hero and row.get("player_slot") == actor.player.player_slot:
                continue
            unit = _visible_unit(row, side, hero=hero)
            if unit is not None:
                visible.append(unit)
    visible.sort(key=lambda unit: unit.target.entity)
    # Ties use canonical entity order. This marker does not imply reach or a last-hit opportunity.
    focus = None
    if actor.position is not None:
        enemy = (
            u
            for u in visible
            if u.target.team != actor.player.observer_team and u.target.kind != "hero"
        )
        nearest = min(enemy, key=lambda u: dist(actor.position, u.position), default=None)
        if nearest is not None:
            focus = nearest.target
    return DecisionPoint(actor, tuple(visible), focus)


def before_view(point: DecisionPoint) -> dict:
    """One tick, closed at both ends, with no stage availability or future identity."""
    return {
        **asdict(point),
        "stage": "observation",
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
        stop_exclusive=actor.second + ORDER_SECONDS,
    )
    if order is None:
        return {**result, "status": "missing", "order": None}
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
        "status": "recorded",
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


def outcome_view(
    point: DecisionPoint, order: RecordedOrder | None, end: EndObservation | None
) -> dict:
    """A missing order never suppresses a separately observed endpoint."""
    order_view(point, order)
    actor = point.actor
    result = dict(
        schema=point.schema,
        stage="outcome",
        case_id=point.case_id,
        second=actor.second + END_OFFSET,
        unchosen_outcome="unknown",
        last_hit_delta=None,
        health=None,
        tick=None,
        net_tick=None,
    )
    if end is None:
        return {**result, "status": "missing"}
    if type(end) is not EndObservation or end.case_id != point.case_id:
        raise ValueError("Outcome belongs to a different case")
    sample = end.sample
    if sample.player != actor.player or sample.second != result["second"]:
        raise ValueError("Outcome player or time mismatch")
    if sample.tick is None:
        return {**result, "status": "missing_frame"}
    if actor.tick is None:
        return {**result, "status": "unanchored"}
    previous = order if order is not None else actor
    if sample.tick <= previous.tick or sample.net_tick < previous.net_tick:
        raise ValueError("Outcome clock precedes the decision or order")
    result.update(tick=sample.tick, net_tick=sample.net_tick)
    if actor.entity is None or sample.entity is None:
        return {**result, "status": sample.status if sample.entity is None else "unanchored"}
    if actor.entity != sample.entity:
        return {**result, "status": "entity_changed"}
    if sample.last_hits is not None and actor.last_hits is not None:
        if sample.last_hits < actor.last_hits:
            raise ValueError("Decreasing last hits")
        result["last_hit_delta"] = sample.last_hits - actor.last_hits
    return {**result, "status": sample.status, "health": sample.health}
