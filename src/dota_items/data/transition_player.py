"""Own-hero observations. No lane, economic role, proximity or future-event filter."""

from collections import Counter
from dataclasses import dataclass
from itertools import groupby, pairwise

from dota_items.contracts.numeric import number
from dota_items.contracts.transition_player import (
    START,
    STOP,
    UNLOCATED,
    UNOBSERVED,
    PlayerKey,
    PlayerSample,
)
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


def observe(
    player: PlayerKey, frame: dict, *, resource_index: int, coverage_only: bool = False
) -> PlayerSample:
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
    if not coverage_only and type(row.get("counters", {})) is not dict:
        raise ValueError("Invalid selected hero counters")
    position = world_position(row)
    return PlayerSample(
        *key,
        "located" if position is not None else "position_unknown",
        entity,
        position,
        hp,
        None if coverage_only else row.get("mana"),
        None if coverage_only else row.get("counters", {}).get("last_hits"),
    )


@dataclass(frozen=True, slots=True)
class PlayerStep:
    """Endpoint changes over one game second. No claim about the path or the source of gold."""

    status: str
    displacement: tuple[float, float] | None = None
    last_hit_delta: int | None = None


def _connection(previous, current):
    if previous.player != current.player or previous.second + 1 != current.second:
        raise ValueError("Expected adjacent samples of the same bound player")
    if previous.tick is not None and current.tick is not None:
        if previous.tick >= current.tick or previous.net_tick > current.net_tick:
            raise ValueError("Invalid native tick order")
    if previous.position is None or current.position is None:
        return "gap"
    if previous.entity != current.entity:
        return "entity_changed"
    if previous.last_hits is not None and current.last_hits is not None:
        if current.last_hits < previous.last_hits:
            raise ValueError("Decreasing cumulative last hits")
    return "continuous"


def compare(previous: PlayerSample, current: PlayerSample) -> PlayerStep:
    status = _connection(previous, current)
    if status != "continuous":
        return PlayerStep(status)
    delta = None
    if previous.last_hits is not None and current.last_hits is not None:
        delta = current.last_hits - previous.last_hits
    x, y = current.position
    return PlayerStep("continuous", (x - previous.position[0], y - previous.position[1]), delta)


def slot_counts(samples: tuple[PlayerSample, ...]) -> dict:
    """Count runs on the complete grid. No movement, income or role is computed."""
    if len(samples) != STOP - START or samples[0].second != START:
        raise ValueError("Expected the complete transition grid")
    links, entities = Counter(), Counter()
    for previous, current in pairwise(samples):
        links[_connection(previous, current)] += 1
        # Entity identity can remain observable while a hero is dead. Never bridge a gap.
        a, b = previous.entity, current.entity
        if a is None or b is None:
            entities["unknown"] += 1
        elif a[0] != b[0]:
            entities["index_changed"] += 1
        elif a[1] != b[1]:
            entities["serial_only_changed"] += 1
        else:
            entities["same"] += 1
    runs, gaps = Counter(), Counter()
    for entity, group in groupby(
        samples, key=lambda s: s.entity if s.position is not None else None
    ):
        histogram = runs if entity is not None else gaps
        histogram[sum(1 for _ in group)] += 1
    return {
        "statuses": Counter(s.status for s in samples),
        "adjacent_pairs": links,
        "entity_pairs": entities,
        "located_run_samples": runs,
        "gap_run_samples": gaps,
        "longest_located_run_samples": Counter([max(runs, default=0)]),
        **{
            f"minute_{t // 60}": Counter(s.status for s in samples[t - START : t - START + 60])
            for t in range(START, STOP, 60)
        },
    }


def coverage(samples: tuple[PlayerSample, ...]) -> dict:
    """Summarize one slot without returning the match, player, location or any event label."""
    counts = slot_counts(samples)
    return {
        "seconds": len(samples),
        "statuses": dict(counts["statuses"]),
        "adjacent_pairs": dict(counts["adjacent_pairs"]),
        "longest_located_run_samples": max(counts["longest_located_run_samples"]),
    }


def merge_counts(parts):
    """Pool counters, never joining the last frame of one slot to the first of another."""
    result = {}
    for part in parts:
        for key, values in part.items():
            result.setdefault(key, Counter()).update(values)
    return result


def summarize_counts(counts, *, expected_slots):
    """Reconcile distinct denominators before emitting anonymous JSON."""
    seconds = expected_slots * (STOP - START)
    pairs = seconds - expected_slots
    runs, gaps = counts["located_run_samples"], counts["gap_run_samples"]
    states, links, entities = counts["statuses"], counts["adjacent_pairs"], counts["entity_pairs"]
    longest = counts["longest_located_run_samples"]
    minutes = {str(t // 60): counts[f"minute_{t // 60}"] for t in range(START, STOP, 60)}
    if not (
        type(expected_slots) is int
        and expected_slots > 0
        and set(states) <= UNLOCATED | UNOBSERVED | {"located"}
        and set(links) <= {"continuous", "gap", "entity_changed"}
        and set(entities) <= {"same", "unknown", "index_changed", "serial_only_changed"}
        and all(type(n) is int and 1 <= n <= STOP - START for n in runs.keys() | gaps.keys())
        and all(type(n) is int and 0 <= n <= STOP - START for n in longest)
        and all(type(v) is int and v > 0 for part in counts.values() for v in part.values())
        and states.total() == seconds
        and links.total() == entities.total() == pairs
        and links["continuous"] <= entities["same"]
        and links["entity_changed"] <= entities["index_changed"] + entities["serial_only_changed"]
        and longest.total() == expected_slots
        and all(n == 0 or c <= runs[n] for n, c in longest.items())
        and all(m.total() == 60 * expected_slots for m in minutes.values())
        and sum(minutes.values(), Counter()) == states
        and sum(n * c for n, c in runs.items()) == states["located"]
        and states["located"] - runs.total() == links["continuous"]
        and sum(n * c for n, c in gaps.items()) == seconds - states["located"]
    ):
        raise ValueError("Inconsistent player coverage, interval or duration counts")
    return {
        "match_slots": expected_slots,
        "player_seconds": seconds,
        "adjacent_player_seconds": pairs,
        "statuses_by_minute": {k: dict(v) for k, v in minutes.items()},
        "statuses": dict(states),
        "adjacent_pairs": dict(links),
        "entity_pairs": dict(entities),
        "located_run_samples": {str(n): c for n, c in runs.items()},
        "gap_run_samples": {str(n): c for n, c in gaps.items()},
        "longest_located_run_samples": {str(n): c for n, c in longest.items()},
    }
