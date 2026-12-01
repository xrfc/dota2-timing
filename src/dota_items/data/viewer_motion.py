"""Retrospective projectile direction checks against changed viewer samples."""

import math
from collections import Counter, defaultdict

DIRECTIONS = ("forward", "reverse", "left", "right")
WINDOW_SECONDS = 1.0
EPSILON = 1e-9


def _cell(sample):
    raw = sample["raw"]
    return raw["m_nGridX"], raw["m_nGridY"]


def _eligible(row):
    if row["handle"] is None:
        return "missing_handle"
    if (
        row["close"]["packet_ordinal"] == row["packet_ordinal"]
        and row["close"]["reason"] != "capture_end"
    ):
        return "closed_in_creation_packet"
    if row["unkeyed_destroy_while_open"]:
        return "ambiguous_destroy"
    if any(row[name] is None for name in ("x", "y", "vx", "vy")):
        return "missing_origin_or_velocity"
    if not row["vx"] and not row["vy"]:
        return "stationary_velocity"
    if row["fow_radius"] is None or row["fow_radius"] <= 0:
        return "missing_or_nonpositive_radius"
    if row["distance"] is None or row["distance"] <= 0:
        return "missing_or_nonpositive_distance"
    # Absent acceleration is retained on the row. Only initial direction is
    # being tested; exclude explicit nonzero acceleration, even if collinear.
    if row["ax"] or row["ay"]:
        return "explicit_acceleration"
    return "eligible"


def _minimum_distance(x, y, gx, gy):
    """Infimum of world-space distances from origin to the candidate cell."""
    left, bottom = (gx - 148) * 64, (gy - 148) * 64
    return math.hypot(max(left - x, x - left - 64, 0), max(bottom - y, y - bottom - 64, 0))


def _direction_matches(changes, ux, uy):
    if len(changes) < 2:
        return False
    last = 0.0
    for dx, dy in changes:
        along = dx * ux + dy * uy
        across = dx * uy - dy * ux
        if along + EPSILON < last or abs(across) > 1 + EPSILON:
            return False
        last = along
    return last + EPSILON >= 2


def _follow(lifecycle, segment, index, row):
    sample_ids = segment["sample_ids"]
    seed_id = sample_ids[index]
    seed = lifecycle["samples"][seed_id]
    sx, sy = _cell(seed)
    previous = (sx, sy)
    changes = []
    followup = 0
    close = row["close"]
    for sid in sample_ids[index + 1 :]:
        sample = lifecycle["samples"][sid]
        packet = sample["packet_ordinal"]
        if packet > close["packet_ordinal"] or (
            packet == close["packet_ordinal"] and close["reason"] != "capture_end"
        ):
            break
        elapsed = sample["game_time"] - seed["game_time"]
        if elapsed > WINDOW_SECONDS:
            break
        if elapsed <= 0:
            continue
        gx, gy = _cell(sample)
        if _minimum_distance(row["x"], row["y"], gx, gy) > row["distance"]:
            break
        followup += 1
        if (gx, gy) != previous:
            changes.append((gx - sx, gy - sy))
            previous = gx, gy

    speed = math.hypot(row["vx"], row["vy"])
    ux, uy = row["vx"] / speed, row["vy"] / speed
    axes = ((ux, uy), (-ux, -uy), (-uy, ux), (uy, -ux))
    return {
        "segment_id": segment["segment_id"],
        "seed_sample_id": seed_id,
        "segment_start": index == 0,
        "viewer_type_raw": segment["viewer_type_raw"],
        "radius_raw_at_seed": seed["raw"]["m_nRadius"],
        "followup_samples": followup,
        "cell_changes": len(changes),
        "direction_matches": {
            name: _direction_matches(changes, *axis)
            for name, axis in zip(DIRECTIONS, axes, strict=True)
        },
    }


def _check_inputs(lifecycle, projectiles):
    if (
        lifecycle.get("schema") != "viewer-protocol-lifecycle/1"
        or lifecycle.get("patch") != "7.42"
        or lifecycle.get("game_build") != 6993
        or lifecycle.get("omniscient") is not True
        or any(
            lifecycle.get(k) is not False
            for k in (
                "training_allowed",
                "action_review_allowed",
                "source_identity_verified",
                "coordinate_units_verified",
                "effective_vision_certified",
            )
        )
    ):
        raise ValueError("Expected closed 7.42/6993 lifecycle evidence")
    horizon = lifecycle["capture_horizon"]
    previous = (0, 0)
    for row in projectiles:
        start = row["packet_ordinal"], row["inner_ordinal"]
        end = row["close"]
        if (
            start <= previous
            or end["reason"] not in ("destroy", "handle_reuse", "capture_end")
            or not (start[0] <= end["packet_ordinal"] <= horizon["packet_ordinal"])
            or not (row["tick"] <= end["tick"] <= horizon["tick"])
        ):
            raise ValueError("Projectile order or horizon mismatch")
        if end["reason"] == "capture_end":
            if (end["packet_ordinal"], end["tick"]) != (horizon["packet_ordinal"], horizon["tick"]):
                raise ValueError("Right censor differs from lifecycle horizon")
        elif (end["packet_ordinal"], end["inner_ordinal"]) <= start:
            raise ValueError("Projectile closure precedes creation")
        if any(
            row[k] is not None and (type(row[k]) not in (int, float) or not math.isfinite(row[k]))
            for k in ("x", "y", "vx", "vy", "ax", "ay", "distance", "fow_radius")
        ):
            raise ValueError("Invalid numeric projectile evidence")
        previous = start


def compare_motion(lifecycle, projectiles):
    """Compare independent source observations after caller verifies replay identity."""
    _check_inputs(lifecycle, projectiles)
    packets = {row["packet_ordinal"] for row in projectiles}
    seeds = defaultdict(list)
    for segment in lifecycle["segments"]:
        for i, sid in enumerate(segment["sample_ids"]):
            sample = lifecycle["samples"][sid]
            if sample["packet_ordinal"] in packets:
                seeds[sample["packet_ordinal"], sample["tick"], _cell(sample)].append((segment, i))

    rows = []
    eligibility = Counter()
    seed_counts = dict(no_candidate=0, single_candidate=0, multiple_candidates=0)
    follow_counts = dict(
        no_later_sample=0, same_cell_only=0, one_cell_change=0, multiple_cell_changes=0
    )
    direction_counts = dict.fromkeys(DIRECTIONS, 0)
    for row in projectiles:
        status = _eligible(row)
        eligibility[status] += 1
        candidates = []
        if status == "eligible":
            cell = math.floor(row["x"] / 64) + 148, math.floor(row["y"] / 64) + 148
            for segment, index in seeds.get((row["packet_ordinal"], row["tick"], cell), []):
                candidates.append(_follow(lifecycle, segment, index, row))
            multiplicity = ("no_candidate", "single_candidate", "multiple_candidates")
            seed_counts[multiplicity[min(len(candidates), 2)]] += 1
        for candidate in candidates:
            changes = candidate["cell_changes"]
            if not candidate["followup_samples"]:
                group = "no_later_sample"
            elif changes == 0:
                group = "same_cell_only"
            elif changes == 1:
                group = "one_cell_change"
            else:
                group = "multiple_cell_changes"
            follow_counts[group] += 1
            for name, matched in candidate["direction_matches"].items():
                direction_counts[name] += int(matched)
        rows.append({"projectile": row, "eligibility": status, "candidates": candidates})
    return {
        "schema": "viewer-motion-diagnostic/1",
        "match_id": lifecycle["match_id"],
        "patch": lifecycle["patch"],
        "game_build": lifecycle["game_build"],
        "rows": rows,
        "eligibility_counts": dict(eligibility),
        "seed_counts": seed_counts,
        "candidate_followup_counts": follow_counts,
        "candidate_direction_counts": direction_counts,
        "max_followup_game_seconds": WINDOW_SECONDS,
        "coordinate_units_verified": False,
        "radius_units_verified": False,
        "source_identity_verified": False,
        "effective_vision_certified": False,
        "omniscient": True,
        "training_allowed": False,
        "action_review_allowed": False,
    }
