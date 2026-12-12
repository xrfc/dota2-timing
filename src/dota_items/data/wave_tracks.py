"""Post-hoc trajectory measurements only. Never an input to a wave prediction."""

import math
from itertools import pairwise
from statistics import fmean, median

from . import whole_wave_review as wave
from .wave_forecast import MARCH


def _point_distance(a, b):
    distance = math.hypot(a["x"] - b["x"], a["y"] - b["y"])
    if not math.isfinite(distance):
        raise ValueError("Non-finite trajectory")
    return distance


def track(frames, owner, lane, unit, start, end):
    """Require the same entity in the owner's samples at *every* second."""
    if end <= start:
        raise ValueError("Empty trajectory")
    points = []
    for second in range(start, end + 1):
        point = frames[owner].get(second, {}).get(unit)
        if point is None:
            return None
        if point["team"] != owner:
            raise ValueError("Cohort entity changed team")
        points.append(point)
    x, y = wave.ORIGINS[owner, lane]
    offset = _point_distance(points[0], {"x": x, "y": y})
    if offset > 520:
        raise ValueError("Cohort not in registered spawn area")
    length = math.fsum(_point_distance(a, b) for a, b in pairwise(points))
    advance = wave._progress(points[-1], owner) - wave._progress(points[0], owner)
    from_origin = wave._progress(points[-1], owner) - wave._progress({"x": x, "y": y}, owner)
    # The mechanism uses signed x+y units, while the direction label divides by sqrt(2).
    return {
        "start_offset": offset,
        "sampled_length": length,
        "projected": advance,
        "axis_minus_march": from_origin * math.sqrt(2) - MARCH * (end - start),
    }


def trajectories(views, outcomes):
    """Use the two replay perspectives only after predictions and labels are checked."""
    frames = {}
    for side in (2, 3):
        frames[side] = {}
        for frame in views[side]:
            units = {c["id"]: c for c in frame["creeps"]}
            if len(units) != len(frame["creeps"]) or frame["t"] in frames[side]:
                raise ValueError("Repeated unit or frame")
            frames[side][frame["t"]] = units
    for after in outcomes:
        side = after["team"]
        cohorts, meeting = after["cohorts"], after["meeting"]
        lane, launch = cohorts["lane"], cohorts["launch"]
        if lane != wave.LANES[side] or launch != after["start"] - 10:
            raise ValueError("Unexpected lane or launch second")
        for group, owner in (("own", side), ("enemy", 5 - side)):
            prefix = [
                track(frames, owner, lane, unit, launch, after["start"]) for unit in cohorts[group]
            ]
            complete = [t for t in prefix if t is not None]
            early = {k: median(t[k] for t in complete) for k in complete[0]} if complete else None
            path = None
            if meeting:
                unit = meeting[group + "_id"]
                if unit not in cohorts[group]:
                    raise ValueError("Meeting belongs to a different wave")
                path = track(frames, owner, lane, unit, launch, meeting["t"])
            yield {
                "lane": lane,
                "group": group,
                "members": len(prefix),
                "tracked": len(complete),
                "early": early,
                "observed": meeting is not None,
                "path": path,
            }


def _statistics(rows):
    early = [r["early"] for r in rows if r["early"] is not None]
    paths = [r["path"] for r in rows if r["path"] is not None]
    if any(p["sampled_length"] <= 0 for p in paths):
        raise ValueError("Invalid stationary meeting track")
    return {
        "selected": len(rows),
        "members": sum(r["members"] for r in rows),
        "tracked_members": sum(r["tracked"] for r in rows),
        "tracked_at_anchor": len(early),
        "median_start_offset": median(t["start_offset"] for t in early) if early else None,
        "mean_10s_axis_error": fmean(t["axis_minus_march"] for t in early) if early else None,
        "mae_10s_axis": fmean(abs(t["axis_minus_march"]) for t in early) if early else None,
        "meetings": sum(r["observed"] for r in rows),
        "tracked_to_meeting": len(paths),
        "median_sampled_length": median(t["sampled_length"] for t in paths) if paths else None,
        "median_projection_fraction": (
            median(t["projected"] / t["sampled_length"] for t in paths) if paths else None
        ),
    }


def summarize(tracks):
    """Bucket each track once, including when given a trajectories() iterator."""
    buckets = {lane: {"own": [], "enemy": []} for lane in wave.LANES.values()}
    for row in tracks:
        lane, group = row["lane"], row["group"]
        if lane not in buckets or group not in buckets[lane]:
            raise ValueError("Unknown lane or cohort group")
        buckets[lane][group].append(row)
    for groups in buckets.values():
        if len(groups["own"]) != len(groups["enemy"]):
            raise ValueError("Unequal cohort counts")
    return {
        lane: {group: _statistics(rows) for group, rows in groups.items()}
        for lane, groups in buckets.items()
    }
