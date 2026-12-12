"""Explain the existing 10-second axis error on the same observed creeps after reveal."""

import math
from statistics import fmean, median

from . import whole_wave_review as wave
from .wave_forecast import MARCH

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


def summarize(rows, trajectories, membership):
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
