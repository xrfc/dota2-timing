"""Event-level engineering comparisons. Never a model metric or training input."""

from collections import Counter
from dataclasses import dataclass
from functools import cache
from itertools import combinations

from dota_items.contracts.transition_player import START, STOP


@dataclass(frozen=True, slots=True)
class Reference:
    name: str
    first: int
    aim: int
    last: int
    theme: str
    role: str
    primary: tuple[str, ...]

    def __post_init__(self):
        if not (
            self.name
            and self.theme
            and self.role in ("risk", "positive", "question")
            and START <= self.first <= self.aim <= self.last < STOP
            and type(self.primary) is tuple
            and self.primary
        ):
            raise ValueError("Invalid engineering event")

    def accepts(self, clip):
        return self.first <= clip.second <= self.last and clip.kind in self.primary


def ratio(n, d):
    return dict(n=n, d=d, rate=round(n / d, 6) if d else None)


def assignment(picks, events):
    """Maximum one-to-one matching with minimum total timing error on ties."""
    if (
        len(picks) > 5
        or len({c.second for c in picks}) != len(picks)
        or len({r.name for r in events}) != len(events)
    ):
        raise ValueError("Duplicate identities or oversized display")

    # Stable ties refer to the decision and the reference, not input order.
    order = sorted(range(len(picks)), key=lambda i: picks[i].second)
    refs = sorted(range(len(events)), key=lambda j: events[j].name)

    @cache
    def visit(i, used):
        if i == len(picks):
            return (0, 0, ())
        choices = [visit(i + 1, used)]
        c = picks[order[i]]
        for j, index in enumerate(refs):
            r = events[index]
            if used & (1 << j) or not r.accepts(c):
                continue
            neg, cost, pairs = visit(i + 1, used | (1 << j))
            choices.append((neg - 1, cost + abs(c.second - r.aim), ((i, j), *pairs)))
        return min(choices)

    return {order[i]: refs[j] for i, j in visit(0, 0)[2]}


def _occupancy(picks, events, choices):
    """Resolve each display to at most one reference plus its direct evidence.

    A redundant, unmatched display can share one assigned event. Merely being
    eligible for two events must never create a link between their winners.
    """
    groups = []
    for i, c in enumerate(picks):
        ref = choices.get(i)
        if ref is None:
            ref = min(
                (j for j in choices.values() if events[j].accepts(c)),
                key=lambda j: (abs(events[j].aim - c.second), events[j].name),
                default=None,
            )
        keys = set()
        if ref is not None:
            keys.add(("reference", events[ref].name))
        if c.episode:
            keys.add(("direct", c.player, c.actor, c.episode))
        if not keys:
            continue
        # At most five cards. Merge all linked groups, including bridges
        # established by a direct event shared by two different questions.
        size = 1
        rest = []
        for anchor, n in groups:
            if keys & anchor:
                keys.update(anchor)
                size += n
            else:
                rest.append((anchor, n))
        groups = [*rest, (keys, size)]
    sizes = [n for _, n in groups]
    return dict(
        duplicate_slots=ratio(sum(n - 1 for n in sizes), len(picks)),
        multi_slot_events=ratio(sum(n > 1 for n in sizes), len(sizes)),
        identifiable_slots=sum(sizes),
    )


def _iou(a, b):
    left, right = sorted([a.second, b.second])
    end = min(STOP - 1, left + 30)
    overlap = max(0, end - right)
    return overlap / (min(STOP - 1, right + 30) - left)


def safety(probes, seconds):
    """A probe is (decision second, failed), not an independent match."""
    selected = [t for t, failed in probes if t in seconds and failed]
    return dict(errors=ratio(len(selected), sum(t in seconds for t, _ in probes)), seconds=selected)


def _coverage(rows, chosen):
    return ratio(sum(i in chosen for i in rows), len(rows))


def measure(picks, eligible, events, coverage, insufficient, breaks):
    """Use the visible primary question. Extra notes do not rescue a wrong heading."""
    choices = assignment(picks, events)
    matched = set(choices.values())
    shown = {p.second for p in picks}
    if eligible < len(picks) or not shown <= coverage.keys():
        raise ValueError("Missing coverage or invalid candidate count")
    seconds = [abs(picks[i].second - events[j].aim) for i, j in choices.items()]
    overlaps = [_iou(a, b) for a, b in combinations(picks, 2)]
    themes = {r.theme for r in events}

    def group(key):
        return {
            k: _coverage([i for i, r in enumerate(events) if getattr(r, key) == k], matched)
            for k in sorted({getattr(r, key) for r in events})
        }

    roles = group("role")
    return dict(
        eligible=eligible,
        shown=len(picks),
        selected=[
            dict(
                second=p.second,
                kind=p.kind,
                reference=events[choices[i]].name if i in choices else None,
            )
            for i, p in enumerate(picks)
        ],
        precision_at_3=ratio(len(assignment(picks[:3], events)), len(picks[:3])),
        precision_at_5=ratio(len(matched), len(picks)),
        recall=ratio(len(matched), len(events)),
        risk_recall=roles.get("risk", ratio(0, 0)),
        positive_recall=roles.get("positive", ratio(0, 0)),
        by_theme=group("theme"),
        theme_coverage=ratio(len({events[j].theme for j in matched}), len(themes)),
        false_positives=[c.second for i, c in enumerate(picks) if i not in choices],
        misses=[r.name for i, r in enumerate(events) if i not in matched],
        sufficient=ratio(sum(coverage[t] for t in shown), len(picks)),
        mean_abs_seconds=ratio(sum(seconds), len(seconds)),
        window_iou=ratio(round(sum(overlaps), 9), len(overlaps)),
        unsupported=safety(insufficient, shown),
        interrupted=safety(breaks, shown),
        **_occupancy(picks, events, choices),
    )


def totals(rows):
    """Micro totals. Never include empty matches in a precision denominator."""

    def pooled(values):
        return ratio(sum(f["n"] for f in values), sum(f["d"] for f in values))

    result = {
        k: pooled([r[k] for r in rows])
        for k in (
            "precision_at_3",
            "precision_at_5",
            "recall",
            "risk_recall",
            "positive_recall",
            "theme_coverage",
            "sufficient",
            "mean_abs_seconds",
            "window_iou",
            "duplicate_slots",
            "multi_slot_events",
        )
    }
    for k in ("unsupported", "interrupted"):
        result[k] = pooled([r[k]["errors"] for r in rows])
    themes = sorted({k for r in rows for k in r["by_theme"]})
    result["by_theme"] = {
        k: pooled([r["by_theme"][k] for r in rows if k in r["by_theme"]]) for k in themes
    }
    for k in ("eligible", "shown"):
        result[k] = sum(r[k] for r in rows)
    for k in ("misses", "false_positives"):
        result[k] = sum(len(r[k]) for r in rows)
    return result


def crossings(t, last, ranges, trips, log):
    """Independent boundary check on every disclosed trip, including partial ones."""
    for start, stop in ranges:
        if not t < start <= stop < last:
            continue
        bad = False
        for trip in trips:
            ids = [trip["depart"], *trip["contact"], *trip["catch"], *trip["overlap"]]
            if trip["stop"] and log[trip["stop"]]["kind"] == "return_to_wave":
                ids.append(trip["stop"])
            for visit in trip["visits"]:
                ids.extend([visit["enter"], visit["exit"], *visit["approach"], *visit["events"]])
            times = [log[event]["end"]["second"] for event in ids if event]
            if times and min(times) < start and max(times) >= stop:
                bad = True
        yield t, bad


def comparison(methods, events, coverage, unknown, negatives, breaks, candidates):
    if set(coverage) != set(range(START, STOP)) or set(unknown) != set(coverage):
        raise ValueError("Do not drop difficult or truncated examples")
    return dict(
        scheduled=len(coverage),
        raw=len(candidates),
        trigger_seconds=len({c.second for c in candidates}),
        triggers=dict(sorted(Counter(c.kind for c in candidates).items())),
        independent_references=len(events),
        coverage_all=ratio(sum(coverage.values()), len(coverage)),
        unknown=dict(sorted(Counter(k for row in unknown.values() for k in row).items())),
        unsupported=safety(negatives, coverage),
        interrupted=safety(breaks, coverage),
        methods={
            k: measure(*value, events, coverage, negatives, breaks) for k, value in methods.items()
        },
    )
