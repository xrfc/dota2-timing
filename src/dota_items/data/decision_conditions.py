"""Separate what is visible, geometrically close, or actually feasible in a synthetic case."""

from math import dist

from dota_items.contracts.decision_case import DecisionPoint
from dota_items.contracts.review_conclusion import REQUIRED_CONDITIONS


def skill_state(point: DecisionPoint) -> str:
    """Joint observed resource checks only. Passing them cannot certify a cast or damage."""
    skill, mana = point.readiness, point.actor.mana
    if skill is None:
        return "unknown"
    if (
        skill.learned is False
        or skill.cooldown_s is not None
        and skill.cooldown_s > 0
        or skill.mana_cost is not None
        and mana is not None
        and mana < skill.mana_cost
    ):
        return "unmet"
    if skill.learned and skill.cooldown_s == 0 and mana is not None and skill.mana_cost is not None:
        return "met"
    return "unknown"


def candidates(point: DecisionPoint) -> list[dict]:
    """Preserve the historical four names per route. Never mutate its frozen evidence."""
    actor, camp = point.actor, point.camp
    ready = point.readiness
    facts = []
    # The selected cohort is explicit. An unlocated or hidden neutral cannot establish stock.
    creeps = [u for u in point.units if u.target in point.wave]
    neutrals = [
        u
        for u in point.units
        if u.target.kind == "neutral" and camp and dist(u.position, camp.center) <= camp.radius
    ]
    for action, names in REQUIRED_CONDITIONS.items():
        lane = action == "stay_lane"
        resources = creeps if lane else neutrals
        distances = [dist(u.position, actor.position) for u in resources] if actor.position else []
        # A present position inside the camp attests to entry, never pathfinding or a clear.
        inside = bool(
            not lane
            and actor.position
            and camp
            and dist(actor.position, camp.center) <= camp.radius
        )
        unavailable = actor.status in ("dying", "dead")
        conditions = []

        def add(name, status, reason, source, *, rows=conditions):
            rows.append(
                dict(
                    name=name,
                    status=status,
                    reason=reason,
                    source=source,
                    second=actor.second,
                    tick=actor.tick,
                )
            )

        add(
            names[0],
            "met" if resources else "unknown",
            "visible_resource" if resources else "no_visible_stock",
            "units",
        )
        if unavailable:
            add(names[1], "unmet", "not_alive_now", "actor")
        elif inside:
            add(names[1], "met", "already_in_area", "geometry")
        else:
            add(names[1], "unknown", "no_route" if actor.position else "no_location", "geometry")
        add(
            names[2],
            "unmet" if unavailable else "unknown",
            "not_alive_now" if unavailable else "no_clear_time",
            "actor",
        )
        add(names[3], "unknown", "no_exit_route", "geometry")
        add("skill_resources", skill_state(point), "slot_only", "readiness")
        attack = ready.attack_ready if ready else None
        add(
            "attack_ready",
            "unknown" if attack is None else "met" if attack else "unmet",
            "attack_state_only",
            "readiness",
        )
        allies = [
            u
            for u in point.units
            if u.target.kind == "hero" and u.target.team == actor.player.observer_team
        ]
        enemies = [
            u
            for u in point.units
            if u.target.kind == "hero" and u.target.team != actor.player.observer_team
        ]
        add("uncontested", "unknown", "ally_visible" if allies else "competition_unknown", "units")
        add("safe", "unknown", "enemy_visible" if enemies else "threat_unknown", "units")
        add("continuation", "unknown", "future_stock_unknown", "geometry")
        # An observed cooldown of one skill never rules out basic attacks or a different spell.
        required = [
            c["status"] for c in conditions if c["name"] not in {"skill_resources", "attack_ready"}
        ]
        status = (
            "unmet"
            if "unmet" in required
            else "met"
            if all(s == "met" for s in required)
            else "unknown"
        )
        facts.append(
            dict(
                action_type=action,
                feasibility_status=status,
                conditions=conditions,
                resource_entities=[u.target.entity for u in resources],
                nearest_resource_distance=min(distances, default=None),
            )
        )
    return facts
