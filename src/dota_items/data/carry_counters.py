"""Reconcile last-hit counter samples across the revealed eight-second and wave windows."""

from collections import Counter
from dataclasses import dataclass
from itertools import pairwise


@dataclass(frozen=True)
class Evidence:
    samples: tuple[tuple[int, int], ...]
    increases: tuple[tuple[int, int, int], ...]


def evidence(initial, observations, *, require_intervals):
    """Recover only counter values implied by recorded endpoints and positive intervals."""
    start, end = observations["start"], observations["end"]
    ticks = {start: observations["start_tick"], end: observations["end_tick"]}
    values = {start: initial}
    gain = observations["last_hits"]
    if (
        type(initial) is not int
        or initial < 0
        or type(start) is not int
        or type(end) is not int
        or end - start != 8
        or any(type(tick) is not int for tick in ticks.values())
        or (gain is not None and (type(gain) is not int or gain < 0))
    ):
        raise ValueError("Invalid eight-second counter evidence")
    explicit = "last_hit_increases" in observations
    steps = observations.get("last_hit_increases", [])
    if not isinstance(steps, list) or (require_intervals and not explicit):
        raise ValueError("Expected the original last-hit intervals")
    last, current = start, initial
    intervals = []
    for step in steps:
        if not isinstance(step, dict):
            raise ValueError("Invalid last-hit interval record")
        left, right, increase = (step[k] for k in ("from_t", "to_t", "increase"))
        if (
            any(type(v) is not int for v in (left, right, increase))
            or increase <= 0
            or not last <= left < right <= end
        ):
            raise ValueError("Invalid or overlapping last-hit interval")
        for t, tick in ((left, step["from_tick"]), (right, step["to_tick"])):
            if type(tick) is not int or ticks.setdefault(t, tick) != tick:
                raise ValueError("Different native tick for a counter sample")
        values[left] = current
        current += increase
        values[right] = current
        intervals.append((left, right, increase))
        last = right
    if any(ticks[a] >= ticks[b] for a, b in pairwise(sorted(ticks))):
        raise ValueError("Non-increasing last-hit clock")
    if gain is not None:
        if explicit and current != initial + gain:
            raise ValueError("Last-hit intervals disagree with the observed total")
        values[end] = initial + gain
    elif end in values:
        raise ValueError("Missing endpoint has a recorded last-hit count")
    return Evidence(tuple(values.items()), tuple(intervals))


def _check(samples, t, value):
    if value is None:
        return "missing_window_sample"
    if type(value) is not int or value < 0:
        raise ValueError("Invalid last-hit counter in wave window")
    previous = samples[0][1]
    # Every window was selected for zero gain. Each observed count must
    # equal its shared decision anchor, even with no later eight-second bound.
    if value != previous:
        return "conflict"
    for second, count in samples:
        if second == t:
            return "explicit_agreement" if value == count else "conflict"
        if second > t:
            if not previous <= value <= count:
                return "conflict"
            if previous == count:
                return "bounded_agreement"
            return "within_change_interval"
        previous = count
    return "missing_later_bound" if value >= previous else "conflict"


def _position(left, right, end):
    # A difference observed at the last sample is already inside the window.
    if right <= end:
        return "ends_in_window"
    if left < end:
        return "crosses_end"
    if left == end:
        return "starts_at_end"
    return "starts_after_end"


def inspect(evidence, counters, end, totals):
    """Inspect shared counts even when the eight-second outcome extends past the window."""
    start = evidence.samples[0][0]
    if len(counters) != min(end - start + 1, 9) or not counters:
        raise ValueError("Expected every shared counter sample, including missing values")
    checks = Counter(_check(evidence.samples, start + i, value) for i, value in enumerate(counters))
    if totals is not None:
        totals["pairs"] += 1
        totals["lengths"][str(len(counters))] += 1
        totals["points"].update(checks)
        for left, right, delta in evidence.increases:
            totals["intervals"][_position(left, right, end)] += 1
            totals["total_increase"] += delta
    return bool(checks["conflict"])


def empty_totals():
    return {
        "pairs": 0,
        "lengths": Counter({str(width): 0 for width in range(1, 10)}),
        "points": Counter(
            dict.fromkeys(
                (
                    "explicit_agreement",
                    "bounded_agreement",
                    "within_change_interval",
                    "missing_later_bound",
                    "missing_window_sample",
                    "conflict",
                ),
                0,
            )
        ),
        "intervals": Counter(
            dict.fromkeys(("ends_in_window", "crosses_end", "starts_at_end", "starts_after_end"), 0)
        ),
        "total_increase": 0,
    }
