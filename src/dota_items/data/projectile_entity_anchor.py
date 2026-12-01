"""Retrospective exact-tick projectile entity-index comparisons with hero samples."""

import math
from collections import Counter, defaultdict

GROUPS = (
    "missing_entindex",
    "no_nonnegative_tick",
    "ambiguous_tick",
    "no_matching_hero",
    "ambiguous_hero",
    "missing_hero_coordinates",
    "missing_projectile_origin",
    "same_cell",
    "different_cell",
)


def _coordinate(hero, axis):
    world, cell, vec = (hero[key] for key in (axis, "cell_" + axis, "vec_" + axis))
    if world is None:
        return None
    if (
        type(cell) is not int
        or cell < 0
        or type(vec) not in (int, float)
        or not math.isfinite(vec)
        or type(world) not in (int, float)
        or not math.isfinite(world)
        or world != cell * 128 + vec - 16384
    ):
        raise ValueError("Inconsistent hero world coordinate")
    return world


def _classify(row, frames):
    index = row["entindex"]
    if index is None:
        return "missing_entindex", None
    if type(index) is not int:
        raise ValueError("Invalid projectile entity index")
    if not frames:
        return "no_nonnegative_tick", None
    if len(frames) != 1:
        return "ambiguous_tick", None
    eligible = [
        h
        for h in frames[0]["heroes"]
        if type(h["entity_index"]) is int
        and h["entity_index"] == index
        and h["active"] is True
        and type(h["life_state"]) is int
        and h["life_state"] == 0
        and h["canonical_for_slot"] is True
        and h["team"] in (2, 3)
    ]
    if not eligible:
        return "no_matching_hero", None
    if len(eligible) != 1:
        return "ambiguous_hero", None
    hero = eligible[0]
    if (
        type(hero["entity_serial"]) is not int
        or hero["entity_serial"] < 0
        or type(hero["player_id"]) is not int
        or not 0 <= hero["player_id"] < 10
        or not isinstance(hero["class_name"], str)
        or not hero["class_name"]
    ):
        raise ValueError("Incomplete canonical hero identity")
    same_tick_hero = {
        key: hero[key]
        for key in ("entity_index", "entity_serial", "player_id", "class_name", "team")
    }
    hx, hy = (_coordinate(hero, axis) for axis in ("x", "y"))
    same_tick_hero.update(x=hx, y=hy)
    if hx is None or hy is None:
        return "missing_hero_coordinates", same_tick_hero
    x, y = row["x"], row["y"]
    if x is None or y is None:
        return "missing_projectile_origin", same_tick_hero
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in (x, y)):
        raise ValueError("Invalid projectile origin")
    # The candidate origin -9472 is an exact multiple of 64 on both axes.
    same = math.floor(hx / 64) == math.floor(x / 64) and math.floor(hy / 64) == math.floor(y / 64)
    return ("same_cell" if same else "different_cell"), same_tick_hero


def compare_entity_anchors(projectiles, visibility):
    """Caller binds both channels to the same pinned demo before comparing."""
    if (
        visibility.get("schema") != "map-visibility-capture/1"
        or visibility.get("patch") != "7.42"
        or visibility.get("game_build") != 6993
        or visibility.get("coordinate_space") != "world"
        or visibility.get("coordinate_formula") != "cell*128+vec-16384"
        or visibility.get("omniscient") is not True
        or any(
            visibility.get(k) is not False for k in ("action_review_allowed", "training_allowed")
        )
        or any(
            k not in visibility or visibility[k] is not None
            for k in ("truncated_at_tick", "parse_error")
        )
    ):
        raise ValueError("Expected complete closed 7.42 world-space hero samples")
    frames = defaultdict(list)
    for frame in visibility["frames"]:
        time = frame["game_time"]
        if type(time) not in (int, float) or not math.isfinite(time):
            raise ValueError("Invalid hero sample clock")
        if time >= 0:
            frames[frame["tick"]].append(frame)

    rows, counts = [], Counter(dict.fromkeys(GROUPS, 0))
    previous = (0, 0)
    for projectile in projectiles:
        tick, packet, inner = (projectile[k] for k in ("tick", "packet_ordinal", "inner_ordinal"))
        if (
            type(tick) is not int
            or not 0 <= tick <= visibility["post_game_tick"]
            or type(packet) is not int
            or packet < 1
            or type(inner) is not int
            or inner < 1
            or (packet, inner) <= previous
        ):
            raise ValueError("Projectile order or horizon mismatch")
        previous = packet, inner
        group, hero = _classify(projectile, frames.get(tick))
        counts[group] += 1
        rows.append(
            dict(
                tick=tick,
                packet_ordinal=packet,
                inner_ordinal=inner,
                entindex=projectile["entindex"],
                classification=group,
                hero=hero,
                same_candidate_cell=group == "same_cell"
                if group in ("same_cell", "different_cell")
                else None,
            )
        )
    return {
        "schema": "projectile-entity-anchor/1",
        "match_id": visibility["match_id"],
        "patch": visibility["patch"],
        "game_build": visibility["game_build"],
        "counts": dict(counts),
        "rows": rows,
        "projectile_creates": len(rows),
        "skill_identity_verified": False,
        "viewer_source_verified": False,
        "omniscient": True,
        "training_allowed": False,
        "action_review_allowed": False,
    }
