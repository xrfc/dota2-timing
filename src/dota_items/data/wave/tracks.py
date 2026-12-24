"""Wave unit trajectories, reinforcement membership and axis projection."""

import math
from collections import Counter
from itertools import pairwise
from statistics import fmean, median

from dota_items.storage import digest

from .. import whole_wave_review as wave
from .forecast import MARCH

# --- from wave_tracks.py ---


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


# --- from wave_membership.py ---


def _index(views):
    frames = {}
    clocks = {}
    for side in (2, 3):
        points = frames[side] = {}
        clocks[side] = {}
        previous = None
        for frame in views[side]:
            t, tick = frame["t"], frame["tick"]
            if (
                type(t) is not int
                or type(tick) is not int
                or previous
                and (previous[0] >= t or previous[1] >= tick)
            ):
                raise ValueError("Unordered sample or repeated frame")
            previous = t, tick
            clocks[side][t] = tick
            units = points[t] = {}
            for c in frame["creeps"]:
                key = c["id"]
                if (
                    not isinstance(key, str)
                    or not key
                    or key in units
                    or type(c["team"]) is not int
                    or c["team"] not in (2, 3)
                    or any(
                        type(c[k]) not in (float, int) or not math.isfinite(c[k])
                        for k in ("x", "y")
                    )
                ):
                    raise ValueError("Invalid creep position or repeated identity")
                units[key] = {k: c[k] for k in ("team", "x", "y")}
    if clocks[2] != clocks[3]:
        raise ValueError("Unaligned native ticks")
    return frames, clocks[2]


def _visible(observer, owner, start, lane):
    """Repeat the original decision-time rule using one observer and eleven samples."""
    origin = wave.ORIGINS[owner, lane]
    direction = 1 if owner == 2 else -1
    result = {}
    for key, initial in observer.get(start, {}).items():
        if initial["team"] != owner or math.dist((initial["x"], initial["y"]), origin) > 520:
            continue
        if any(
            observer.get(t, {}).get(key, {}).get("team") != owner
            for t in range(start + 1, start + 11)
        ):
            continue
        last = observer[start + 10][key]
        progress = (last["x"] + last["y"] - sum(origin)) * direction
        if progress >= 850:
            result[key] = progress
    return result


def _wave(frames, packet, after, *, axis_rows=None):
    before = packet["before"]
    side = before["team"]
    t, start, lane = before["t"], before["launch"], before["lane"]
    cohorts = after["cohorts"]
    if (
        t not in wave.ANCHORS
        or lane != wave.LANES[side]
        or start != t - 10
        or any(packet[k] != before[k] for k in ("match", "team", "id", "t"))
        or any(after[k] != before[k] for k in ("match", "team", "id", "fingerprint"))
        or after["before_sha256"] != before["fingerprint"]
        or (cohorts["launch"], cohorts["lane"], after["start"], after["end"])
        != (start, lane, t, t + wave.HORIZON)
    ):
        raise ValueError("Not the same registered anchor")
    for group, owner in (("own", side), ("enemy", 5 - side)):
        forecast = _visible(frames[side], owner, start, lane)
        m = packet["features"]["mechanism"]
        n = m[f"mechanism_{group}_tracked"]
        progress = m[f"mechanism_{group}_progress"]
        if (
            type(n) is not int
            or n != len(forecast)
            or progress != (median(forecast.values()) if forecast else None)
        ):
            raise ValueError("Different candidate count or recorded progress")
        members = cohorts[group]
        if len(set(members)) != len(members) or len(members) == 1:
            raise ValueError("Invalid owner cohort")
        stats = Counter(selected=1, decision_count=n, cohort_count=len(members))
        tracks = {}
        measurements = []
        for key in members:
            seen = []
            for s in range(start, t + 1):
                point = frames[side].get(s, {}).get(key)
                actual = frames[owner].get(s, {}).get(key)
                if point is not None and (
                    point["team"] != owner or actual is not None and actual != point
                ):
                    raise ValueError("Inconsistent shared native point")
                seen.append(point is not None)
            stats["seen_at_start"] += seen[0]
            stats["seen_at_end"] += seen[-1]
            stats["seen_somewhere"] += any(seen)
            stats["seen_all"] += all(seen)
            unit_track = track(frames, owner, lane, key, start, t)
            if unit_track is None:
                stats["owner_incomplete"] += 1
                continue
            tracks[key] = unit_track["axis_minus_march"] + MARCH * (t - start)
            if axis_rows is not None:
                first = frames[owner][start][key]
                measurements.append((key in forecast, measure(owner, lane, first, unit_track)))
            if key in forecast:
                if not math.isclose(tracks[key], forecast[key], abs_tol=1e-8, rel_tol=0):
                    raise ValueError("Inconsistent progress for the same entity")
                stats["common"] += 1
            elif not seen[0]:
                stats["missing_at_launch"] += 1
            elif not seen[-1]:
                stats["missing_at_anchor"] += 1
            elif not all(seen):
                stats["missing_between"] += 1
            else:
                stats["continuous_below_axis_gate"] += 1
        stats["complete_count"] = len(tracks)
        stats["decision_only"] = len(forecast.keys() - tracks.keys())
        stats["no_owner_cohort"] = int(not members)
        stats["same_nonempty"] = int(bool(tracks) and tracks.keys() == forecast.keys())
        stats["equal_counts"] = int(len(tracks) == len(forecast))
        stats["nonempty_both"] = int(bool(tracks and forecast))
        stats["equal_progress"] = int(
            bool(tracks and forecast)
            and math.isclose(median(tracks.values()), progress, rel_tol=0, abs_tol=1e-8)
        )
        stats["waves_seen_somewhere"] = int(stats["seen_somewhere"] > 0)
        stats["waves_seen_at_end"] = int(stats["seen_at_end"] > 0)
        if axis_rows is not None:
            axis_rows.append((lane, group, measurements))
        yield lane, group, stats


def views_digest(views):
    # Decision snapshots crop distant units. Include all native lane creeps
    # and sample ticks in this transient comparison, never the public output.
    frames, ticks = _index(views)
    return digest([ticks, frames])


def compare(views, packets, pairs, expected, *, axis_rows=None):
    """Call only after both registered replay passes and full label verification."""
    frames, ticks = _index(views)
    if digest([ticks, frames]) != expected:
        raise ValueError("Creep projections differ between replay passes")
    for packet in packets:
        yield from _wave(frames, packet, pairs[packet["id"]][1], axis_rows=axis_rows)


def summarize_membership(rows, original):
    """Separate member counts from counts of waves. Verify the trajectory denominators."""
    buckets = {(lane, side): Counter() for lane in wave.LANES.values() for side in ("own", "enemy")}
    for lane, side, stats in rows:
        buckets[lane, side].update(stats)
    result = {}
    for (lane, side), counts in buckets.items():
        base = original[lane][side]
        if (
            counts["selected"] != base["selected"]
            or counts["cohort_count"] != base["members"]
            or counts["complete_count"] != base["tracked_members"]
            or counts["cohort_count"] != sum(counts[k] for k in _SOURCES)
            or counts["common"] + counts["decision_only"] != counts["decision_count"]
            or counts["common"] > counts["seen_all"]
            or counts["same_nonempty"] > counts["equal_progress"]
        ):
            raise ValueError("Member counts differ from the original trajectories")
        result.setdefault(lane, {})[side] = {
            "waves": {k: counts[k] for k in _WAVES},
            "units": {k: counts[k] for k in _UNITS},
        }
    return result


_SOURCES = (
    "common",
    "owner_incomplete",
    "missing_at_launch",
    "missing_at_anchor",
    "missing_between",
    "continuous_below_axis_gate",
)
_WAVES = (
    "selected",
    "no_owner_cohort",
    "equal_counts",
    "same_nonempty",
    "nonempty_both",
    "equal_progress",
    "waves_seen_somewhere",
    "waves_seen_at_end",
)
_UNITS = (
    "decision_count",
    "cohort_count",
    "complete_count",
    "decision_only",
    "seen_at_start",
    "seen_at_end",
    "seen_somewhere",
    "seen_all",
    *_SOURCES,
)


# --- from wave_axis.py ---

NOMINAL = 10 * MARCH
TERMS = (
    "start_axis",
    "axis_displacement",
    "sampled_length",
    "axis_minus_length",
    "length_minus_march",
    "endpoint_minus_march",
)


def _check(value, expected):
    if not math.isfinite(value) or not math.isclose(value, expected, abs_tol=1e-8, rel_tol=0):
        raise ValueError("Inconsistent 10-second axis measurements")


def measure(owner, lane, first, track):
    """Recover the same signed x+y scale the decision mechanism used."""
    x, y = wave.ORIGINS[owner, lane]
    if first["team"] != owner:
        raise ValueError("Expected owner-view origin")
    dx, dy = first["x"] - x, first["y"] - y
    _check(math.hypot(dx, dy), track["start_offset"])
    start = (dx + dy) * (1 if owner == 2 else -1)
    # The old trajectory code stores displacement projected onto a UNIT diagonal.
    displacement = math.sqrt(2) * track["projected"]
    length = track["sampled_length"]
    if not math.isfinite(length) or length < 0 or abs(track["projected"]) > length + 1e-8:
        raise ValueError("Inconsistent 10-second length")
    error = track["axis_minus_march"]
    _check(start + displacement - NOMINAL, error)
    return {
        "start_axis": start,
        "axis_displacement": displacement,
        "sampled_length": length,
        "axis_minus_length": displacement - length,
        "length_minus_march": length - NOMINAL,
        "endpoint_minus_march": error,
    }


def _pool(groups):
    # Only arithmetic means on the same member pool are additive. Retain
    # the original mean of per-wave medians as a separate reconciliation.
    members = [row for group in groups for row in group]
    medians = [median(row["endpoint_minus_march"] for row in group) for group in groups if group]
    means = {k: fmean(r[k] for r in members) if members else None for k in TERMS}
    if members:
        _check(means["axis_displacement"] - means["sampled_length"], means["axis_minus_length"])
        _check(means["sampled_length"] - NOMINAL, means["length_minus_march"])
        _check(
            means["start_axis"] + means["axis_minus_length"] + means["length_minus_march"],
            means["endpoint_minus_march"],
        )
    return {
        "members": len(members),
        "waves": len(medians),
        "member_means": means,
        "mean_wave_median_error": fmean(medians) if medians else None,
        "mae_wave_median": fmean(map(abs, medians)) if medians else None,
    }


def summarize_axis(rows, trajectories, membership):
    """Reconcile every wave count, member count and published median-based error."""
    buckets = {(lane, group): [] for lane in wave.LANES.values() for group in ("own", "enemy")}
    for lane, group, observations in rows:
        buckets[lane, group].append(observations)
    result = {}
    for (lane, group), waves in buckets.items():
        original = trajectories[lane][group]
        counts = membership[lane][group]
        complete = _pool([[item for _, item in w] for w in waves])
        common = _pool([[item for shared, item in w if shared] for w in waves])
        if (
            len(waves) != original["selected"]
            or len(waves) != counts["waves"]["selected"]
            or complete["waves"] != original["tracked_at_anchor"]
            or complete["members"] != original["tracked_members"]
            or complete["members"] != counts["units"]["complete_count"]
            or common["members"] != counts["units"]["common"]
        ):
            raise ValueError("Axis observations differ from cohort counts")
        for key, field in (
            ("mean_wave_median_error", "mean_10s_axis_error"),
            ("mae_wave_median", "mae_10s_axis"),
        ):
            if complete["waves"]:
                _check(complete[key], original[field])
            elif original[field] is not None:
                raise ValueError("Unexpected error without tracked members")
        result.setdefault(lane, {})[group] = {"complete": complete, "common": common}
    return result
