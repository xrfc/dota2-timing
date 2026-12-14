"""Development-only continuity diagnostic. The later proxy is never role truth."""

from collections import Counter
from dataclasses import dataclass

LIMITS = (5, 10, 20)
_UNRESOLVED = ("no_candidate", "insufficient_lead", "incomplete_history", "missing_frame")
_OUTCOMES = (
    "same_immediate",
    "other_immediate",
    "same_later",
    "other_later",
    "unknown_end",
    "unknown_gap",
)


@dataclass(frozen=True)
class Signal:
    """Only current observations from one team, with no future columns."""

    t: int
    status: str
    person: str | None
    inside: bool | None

    def __post_init__(self):
        if type(self.t) is not int or not 600 <= self.t < 900:
            raise ValueError("Signal outside the approved transition window")
        if self.status in ("proxy", "one_candidate"):
            if not isinstance(self.person, str) or not self.person or type(self.inside) is not bool:
                raise ValueError("Expected observed identity and lane membership")
        elif self.status not in _UNRESOLVED or self.person is not None or self.inside is not None:
            raise ValueError("Unexpected status or identity on an unresolved observation")


def freeze(trace):
    """Yield elapsed seconds within the longest limit, without reading a later sample."""
    previous = anchor = person = None
    for signal in trace:
        if previous is not None and signal.t != previous + 1:
            raise ValueError("Missing seconds must be explicit")
        previous = signal.t
        age = 0
        if signal.status == "proxy" and signal.inside:
            anchor, person = signal.t, signal.person
        elif signal.status == "one_candidate" and signal.inside and signal.person == person:
            if signal.t - anchor <= LIMITS[-1]:
                age = signal.t - anchor
        else:
            anchor = person = None
        yield age


def _followup(trace, start):
    """Check the next original proxy, even when it is outside the lane.

    The uninterrupted run can outlast every cap. Expiration never turns a
    directly adjacent comparison into a delayed one. Never cross a missing frame.
    """
    person = trace[start].person
    stop = start
    while stop < len(trace):
        point = trace[stop]
        if point.status != "one_candidate" or not point.inside or point.person != person:
            break
        stop += 1
    for i in range(stop, len(trace)):
        point = trace[i]
        if point.status in ("missing_frame", "incomplete_history"):
            return stop - start, "unknown_gap"
        if point.status == "proxy":
            match = "same" if point.person == person else "other"
            return stop - start, match + ("_immediate" if i == stop else "_later")
    return stop - start, "unknown_end"


def compare(trace):
    """Freeze first, then return one anonymous follow-up per continuous segment."""
    trace = tuple(trace)
    ages = tuple(freeze(trace))
    runs = []
    for i, age in enumerate(ages):
        if age == 1:
            length, outcome = _followup(trace, i)
            runs.append({"length": length, "outcome": outcome})
    if sum(min(row["length"], LIMITS[-1]) for row in runs) != sum(age > 0 for age in ages):
        raise ValueError("Follow-up changed the frozen population")
    return runs


def _comparison(games, lower, upper):
    # Each match can contribute multiple seconds and multiple correlated runs.
    seconds = Counter()
    segments = Counter()
    affected = conflicts = 0
    for game in games:
        included = disputed = False
        for run in game:
            length, outcome = run["length"], run["outcome"]
            if length <= lower:
                continue
            included = True
            disputed |= outcome.startswith("other_")
            seconds[outcome] += min(upper, length) - lower
            segments[outcome] += 1
        affected += included
        conflicts += disputed

    def totals(counts):
        same = counts["same_immediate"] + counts["same_later"]
        other = counts["other_immediate"] + counts["other_later"]
        return {
            "total": counts.total(),
            "same": same,
            "other": other,
            "unknown": counts["unknown_end"] + counts["unknown_gap"],
            "conflict_fraction_if_checked": other / (same + other) if same + other else None,
            "outcomes": {k: counts[k] for k in _OUTCOMES},
        }

    return {
        "matches": affected,
        "matches_with_conflict": conflicts,
        "seconds": totals(seconds),
        "segments": totals(segments),
    }


def _supported(rows, runs):
    """Find an ordered set of possible anchors without inferring player identity."""
    # Each anchor can supply at most one run. Its following single-candidate
    # rows cannot contain another anchor, so taking the first fit is sufficient.
    anchors = (
        i
        for i, row in enumerate(rows)
        if row["proxy_status"] == "proxy" and row["proxy_in_lane"] is True
    )
    for run in runs:
        for i in anchors:
            end = i + 1 + run["length"]
            if end > len(rows) or any(
                r["proxy_status"] != "one_candidate" or r["single_in_lane"] is not True
                for r in rows[i + 1 : end]
            ):
                continue
            # A change of person can end a run even if the next row is
            # another lone candidate. Only the timing of follow-up is visible.
            timing = "unknown_end"
            for j in range(end, len(rows)):
                status = rows[j]["proxy_status"]
                if status in ("incomplete_history", "missing_frame"):
                    timing = "unknown_gap"
                    break
                if status == "proxy":
                    timing = "_immediate" if j == end else "_later"
                    break
            if run["outcome"].endswith(timing):
                break
        else:
            return False
    return True


def _checked_runs(report):
    """Bound full runs before capping. Anonymous rows cannot prove identity."""
    sides = {team: tuple(report["retention"][team]) for team in (2, 3)}
    for team, runs in sides.items():
        for run in runs:
            length = run["length"]
            if type(length) is not int or not 0 < length < 300 or run["outcome"] not in _OUTCOMES:
                raise ValueError("Invalid follow-up of a retained segment")
        if "rows" in report:
            rows = [r for r in report["rows"] if r["team"] == team]
            if not _supported(rows, runs):
                raise ValueError("Retained runs exceed their match and side observations")
    return sides


def summarize(reports, coverage, candidates):
    """Combine both sides per match before counting matches. Never treat them as independent."""

    runs = [_checked_runs(g) for g in reports.values()]

    def section(label, sides):
        games = [[run for team in sides for run in g[team]] for g in runs]
        baseline = coverage[label]
        available = candidates[label]["seconds"]
        if (
            not games
            or len(games) != coverage["matches"]
            or available != baseline["proxy_statuses"].get("one_candidate", 0)
        ):
            raise ValueError("Different reference population for retention")
        if sum(r["length"] for game in games for r in game) > available:
            raise ValueError("Retained seconds exceed the single-candidate population")
        limits = {}
        bands = {}
        previous = 0
        for cap in LIMITS:
            data = _comparison(games, 0, cap)
            extra = data["seconds"]["total"]
            limits[str(cap)] = {
                **data,
                "covered_with_proxy": baseline["proxy"] + extra,
                "remaining_unknown": baseline["proxy_unknown"] - extra,
            }
            bands[f"{previous + 1}-{cap}"] = _comparison(games, previous, cap)
            previous = cap
        return {
            "team_seconds": baseline["seconds"],
            "proxy": baseline["proxy"],
            "single_candidate": available,
            "limits": limits,
            "age_bands": bands,
        }

    return {
        "all": section("all", (2, 3)),
        "radiant": section("radiant", (2,)),
        "dire": section("dire", (3,)),
    }
