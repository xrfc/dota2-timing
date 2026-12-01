"""Compare raw viewer cells with independently recorded world-space observations."""

from collections import Counter, defaultdict
from math import floor, isfinite


# Fixed after exploring three engineering matches. All projections are diagnostic.
def candidate_cell(x, y, stride=64):
    return floor(x / stride) + 148, floor(y / stride) + 148


def _hero_cells(heroes):
    points = set()
    for hero in heroes:
        if (
            hero["canonical_for_slot"] is not True
            or hero["active"] is not True
            or hero["life_state"] != 0
            or hero["team"] not in (2, 3)
        ):
            continue
        xy = hero["x"], hero["y"]
        if None in xy:
            continue
        for name, value in zip(("x", "y"), xy, strict=True):
            cell, vec = hero["cell_" + name], hero["vec_" + name]
            if (
                type(cell) is not int
                or type(vec) not in (int, float)
                or type(value) not in (int, float)
                or not isfinite(value)
                or cell * 128 + vec - 16384 != value
            ):
                raise ValueError("Hero world coordinate disagrees with its cell/vector fields")
        points.add(xy)
    cells = {candidate_cell(*p) for p in points}
    return {
        "candidate": cells,
        "swap_axes": {(gy, gx) for gx, gy in cells},
        "shift_x_one_cell": {(gx + 1, gy) for gx, gy in cells},
        "stride_32": {candidate_cell(*p, 32) for p in points},
        "stride_128": {candidate_cell(*p, 128) for p in points},
    }


def compare_grid(membership, visibility, projectiles):
    if (
        membership["schema"] != "viewer-membership-evidence/1"
        or visibility["schema"] != "map-visibility-capture/1"
        or visibility["coordinate_space"] != "world"
        or visibility["omniscient"] is not True
        or any(
            d.get(k) is not False
            for d in (membership, visibility)
            for k in ("training_allowed", "action_review_allowed")
        )
    ):
        raise ValueError("Expected closed diagnostic inputs")
    if any(
        membership[key] != visibility[key]
        for key in ("match_id", "patch", "game_build", "post_game_tick")
    ):
        raise ValueError("Cross-channel replay identity mismatch")
    heroes = {}
    for frame in visibility["frames"]:
        if frame["game_time"] >= 0:
            if frame["tick"] in heroes:
                raise ValueError("Ambiguous hero sample tick")
            heroes[frame["tick"]] = frame

    # Include all active slots of containers with a changed snapshot only. Do
    # not carry stale positions forward or count duplicate cells twice per type.
    locations = defaultdict(set)
    projectile_packets = {row["packet_ordinal"] for row in projectiles}
    packet_slots = defaultdict(list)
    for frame in membership["frames"]:
        tick, packet = frame["tick"], frame["packet_ordinal"]
        hero_frame = heroes.get(tick)
        if hero_frame is None and packet not in projectile_packets:
            continue
        if hero_frame is not None and hero_frame["game_time"] != frame["game_time"]:
            raise ValueError("Same-tick clocks disagree")
        for index in frame["member_state_ids"]:
            member = membership["member_states"][index]
            if not member["protocol_active_candidate"]:
                continue
            raw = member["raw"]
            cell = raw["m_nGridX"], raw["m_nGridY"]
            kind, radius = raw["m_nViewerType"], raw["m_nRadius"]
            if hero_frame is not None:
                locations[tick].add((kind, cell))
            if packet in projectile_packets:
                packet_slots[packet, tick, cell].append(
                    {
                        "entity_index": frame["entity_index"],
                        "entity_serial": frame["entity_serial"],
                        "slot": member["storage_index"],
                        "type_raw": kind,
                        "radius_raw": radius,
                    }
                )

    per_type = defaultdict(Counter)
    hero_totals = Counter()
    for tick, observations in locations.items():
        controls = _hero_cells(heroes[tick]["heroes"])
        if not controls["candidate"]:
            continue
        for kind, cell in observations:
            counts = {"tested": 1, **{k: int(cell in v) for k, v in controls.items()}}
            per_type[kind].update(counts)
            hero_totals.update(counts)

    categories = Counter()
    observations = []
    for projectile in projectiles:
        x, y, radius = (projectile[k] for k in ("x", "y", "fow_radius"))
        slots = []
        if x is None or y is None or radius is None or radius <= 0:
            group = "missing_origin_or_nonpositive_radius"
        else:
            slots = packet_slots.get(
                (projectile["packet_ordinal"], projectile["tick"], candidate_cell(x, y)), []
            )
            if not slots:
                group = "no_same_cell_candidate"
            elif len(slots) > 1:
                group = "multiple_same_cell_candidates"
            elif slots[0]["radius_raw"] == radius:
                group = "single_equal_raw_radius"
            else:
                group = "single_different_raw_radius"
        categories[group] += 1
        observations.append({**projectile, "group": group, "same_cell_slots": slots})
    return {
        "schema": "viewer-grid-diagnostic/1",
        "match_id": visibility["match_id"],
        "patch": visibility["patch"],
        "game_build": visibility["game_build"],
        "hero_counts": dict(hero_totals),
        "hero_by_type": dict(sorted(per_type.items())),
        "projectile_counts": dict(categories),
        "projectiles": observations,
        "candidate_stride": 64,
        "candidate_lower_origin_xy": [-9472, -9472],
        "coordinate_units_verified": False,
        "radius_units_verified": False,
        "source_identity_verified": False,
        "effective_vision_certified": False,
        "omniscient": True,
        "training_allowed": False,
        "action_review_allowed": False,
    }
