"""Own-hero observations. No lane, economic role, proximity or future-event filter."""

from collections import Counter
from dataclasses import dataclass
from itertools import pairwise

from dota_items.contracts.numeric import number
from dota_items.contracts.transition_player import START, STOP, PlayerKey, PlayerSample
from dota_items.sources.gem_camp_evidence import HANDLE_INDEX_BITS, NULL_HANDLE

from .review_study_projection import world_position


def _selected_entity(row):
    evidence = row.get("observer_evidence")
    if evidence is None:
        return None
    if type(evidence) is not dict:
        raise ValueError("Invalid selected hero evidence")
    handle = evidence.get("selected_handle")
    if handle is not None and (
        type(handle) is not int or not 0 <= handle <= 0xFFFFFFFF or handle == NULL_HANDLE
    ):
        raise ValueError("Invalid selected hero handle")
    incomplete = handle is None
    for name, shift, bits in (
        ("entity_index", 0, HANDLE_INDEX_BITS),
        ("entity_serial", HANDLE_INDEX_BITS, 32 - HANDLE_INDEX_BITS),
    ):
        values = row.get(name), evidence.get(name)
        incomplete |= None in values
        limit = 1 << bits
        if any(v is not None and (type(v) is not int or not 0 <= v < limit) for v in values):
            raise ValueError("Invalid native hero entity")
        known = {v for v in values if v is not None}
        if handle is not None:
            known.add((handle >> shift) & (limit - 1))
        if len(known) > 1:
            raise ValueError("Selected handle disagrees with native hero entity")
    return None if incomplete else (row["entity_index"], row["entity_serial"])


def observe(player: PlayerKey, frame: dict, *, resource_index: int) -> PlayerSample:
    """Project a verified tick-start frame without retaining references to its buffer."""
    key = player, frame["t"], frame["tick"], frame["net_tick"]
    if frame.get("status") == "missing_entity_manager":
        return PlayerSample(*key, "missing_entity_manager")
    if (
        frame.get("status") != "observed"
        or type(frame.get("heroes")) is not list
        or any(type(h) is not dict for h in frame["heroes"])
    ):
        raise ValueError("Invalid transition frame status or heroes")
    rows = [
        h
        for h in frame["heroes"]
        if h.get("player_slot") == player.player_slot or h.get("hero") == player.npc_name
    ]
    if not rows:
        return PlayerSample(*key, "missing_player")
    row = rows[0]
    if not (
        len(rows) == 1
        and type(row.get("player_slot")) is int
        and row["player_slot"] == player.player_slot
        and type(row.get("team")) is int
        and row["team"] == player.observer_team
        and type(row.get("slot")) is int
        and row["slot"] == player.player_slot % 128
        and type(row.get("resource_index")) is int
        and row["resource_index"] == resource_index
        and row.get("hero") == player.npc_name
    ):
        raise ValueError("Duplicate or conflicting selected player")
    side = "radiant" if player.observer_team == 2 else "dire"
    if type(row.get("visibility", {})) is not dict:
        raise ValueError("Invalid selected hero visibility evidence")
    visibility = row.get("visibility", {}).get(side, "unknown")
    if visibility in ("unknown", "hidden"):
        return PlayerSample(*key, "hidden" if visibility == "hidden" else "visibility_unknown")
    if visibility != "visible":
        raise ValueError("Invalid selected hero visibility")
    if (
        row.get("entity_name") not in (None, player.npc_name)
        or type(row.get("class_name")) is not str
        or not row["class_name"].startswith("CDOTA_Unit_Hero_")
    ):
        raise ValueError("Invalid selected hero name or class")
    entity = _selected_entity(row)
    if entity is None:
        return PlayerSample(*key, "entity_unknown")
    if any(h is not row and h.get("entity_index") == entity[0] for h in frame["heroes"]):
        raise ValueError("Duplicate selected hero entity index")
    life = row.get("life_state")
    if life is None:
        return PlayerSample(*key, "life_unknown", entity)
    if type(life) is not int or life not in (0, 1, 2):
        raise ValueError("Invalid hero life state")
    if life:
        return PlayerSample(*key, "dying" if life == 1 else "dead", entity)
    hp = row.get("health")
    if hp is None or (number(hp) and hp <= 0):
        return PlayerSample(*key, "health_unconfirmed", entity)
    if any(row.get(k) is not None and not number(row[k]) for k in ("x", "y")):
        raise ValueError("Invalid selected hero coordinates")
    if type(row.get("counters", {})) is not dict:
        raise ValueError("Invalid selected hero counters")
    position = world_position(row)
    return PlayerSample(
        *key,
        "located" if position is not None else "position_unknown",
        entity,
        position,
        hp,
        row.get("mana"),
        row.get("counters", {}).get("last_hits"),
    )


@dataclass(frozen=True, slots=True)
class PlayerStep:
    """Endpoint changes over one game second. No claim about the path or the source of gold."""

    status: str
    displacement: tuple[float, float] | None = None
    last_hit_delta: int | None = None


def compare(previous: PlayerSample, current: PlayerSample) -> PlayerStep:
    if previous.player != current.player or previous.second + 1 != current.second:
        raise ValueError("Expected adjacent samples of the same bound player")
    if previous.tick is not None and current.tick is not None:
        if previous.tick >= current.tick or previous.net_tick > current.net_tick:
            raise ValueError("Invalid native tick order")
    if previous.position is None or current.position is None:
        return PlayerStep("gap")
    if previous.entity != current.entity:
        return PlayerStep("entity_changed")
    delta = None
    if previous.last_hits is not None and current.last_hits is not None:
        delta = current.last_hits - previous.last_hits
        if delta < 0:
            raise ValueError("Decreasing cumulative last hits")
    x, y = current.position
    return PlayerStep("continuous", (x - previous.position[0], y - previous.position[1]), delta)


def coverage(samples: tuple[PlayerSample, ...]) -> dict:
    """Summarize one slot without returning the match, player, location or any event label."""
    if len(samples) != STOP - START or samples[0].second != START:
        raise ValueError("Expected the complete transition grid")
    states = Counter(s.status for s in samples)
    links = Counter()
    run = longest = int(samples[0].position is not None)
    for previous, current in pairwise(samples):
        step = compare(previous, current)
        links[step.status] += 1
        run = run + 1 if step.status == "continuous" else int(current.position is not None)
        longest = max(longest, run)
    return {
        "seconds": len(samples),
        "statuses": dict(states),
        "adjacent_pairs": dict(links),
        "longest_located_run_samples": longest,
    }
