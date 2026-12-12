"""Retrospective overlap of the frozen forecast and original owner-view cohorts.

Never feed a cohort from a later replay pass to the forecaster. The two
selection rules differ in their time span, distance metric and minimum size.
"""

import math
from collections import Counter
from statistics import median

from dota_items.storage import digest

from . import wave_axis, wave_tracks
from . import whole_wave_review as wave
from .wave_forecast import MARCH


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
            track = wave_tracks.track(frames, owner, lane, key, start, t)
            if track is None:
                stats["owner_incomplete"] += 1
                continue
            tracks[key] = track["axis_minus_march"] + MARCH * (t - start)
            if axis_rows is not None:
                first = frames[owner][start][key]
                measurements.append((key in forecast, wave_axis.measure(owner, lane, first, track)))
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


def summarize(rows, original):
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
