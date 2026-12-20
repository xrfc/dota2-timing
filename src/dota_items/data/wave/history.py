"""Wave historical evaluation summaries and paired rule comparisons."""

import math
from collections import Counter
from dataclasses import dataclass
from math import sqrt
from statistics import fmean

from dota_items.contracts.numeric import number

from .. import whole_wave_review as wave
from ..whole_wave_review import ANCHORS, SHIFT
from . import forecast as wave_forecast
from .forecast import MARCH

# --- from wave_history.py ---

_SIDES = {2: "radiant", 3: "dire"}
_CLASSES = ("hold", "push", "retreat")
_CODE = {wave.MOVE[key]: i for i, key in enumerate(_CLASSES)}
# Same nominal midpoint as the pilot. A projected coordinate is not path length.
_CENTER = {
    team: (1 if team == 2 else -1)
    * sum(sum(wave.ORIGINS[owner, lane]) for owner in _SIDES)
    / (2 * math.sqrt(2))
    for team, lane in wave.LANES.items()
}


@dataclass(frozen=True, slots=True)
class _Row:
    match: int
    team: int
    t: int
    band: str
    legacy: int | None
    mechanism: int
    own_tracked: bool
    enemy_tracked: bool
    actual: int | None
    front_offset: float
    meeting_offset: float | None


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Expected a finite coordinate or displacement")
    return value


def _tracked(features, owner):
    count = features[f"mechanism_{owner}_tracked"]
    progress = features[f"mechanism_{owner}_progress"]
    if type(count) is not int or count < 0 or (progress is None) != (count == 0):
        raise ValueError("Inconsistent reinforcement coverage")
    if progress is not None and _number(progress) < 850:
        raise ValueError("Insufficient reinforcement displacement")
    return count > 0


def _row(before, after, prediction):
    mid, team, t = (before[k] for k in ("match", "team", "t"))
    if (
        any(type(v) is not int for v in (mid, team, t))
        or mid <= 0
        or team not in _SIDES
        or t not in wave.ANCHORS
        or before["lane"] != wave.LANES[team]
        or before["id"] != f"{mid}-{team}-{t}"
    ):
        raise ValueError("Invalid historical wave anchor")
    front = _number(wave._progress(before["front"], team))
    center = _CENTER[team]
    band = "near"
    if front < center - wave.SHIFT:
        band = "behind"
    elif front > center + wave.SHIFT:
        band = "ahead"
    state, mechanism = (prediction["features"][k] for k in ("state", "mechanism"))
    guess = prediction["guesses"]["meeting"]["mechanism"]
    shift = _number(mechanism["mechanism_shift"])
    if (
        (state["state_side"], state["state_time"]) != (team, t)
        or _number(state["state_front_progress"]) != front
        or type(guess) is not int
        or guess != _CLASSES.index(wave._direction(shift))
    ):
        raise ValueError("Control differs from the decision-time state")
    own, enemy = (_tracked(mechanism, side) for side in ("own", "enemy"))
    claim = before["claims"][0]
    legacy = _CODE[claim["expected"]] if claim["expected"] is not None else None

    # Only now inspect the follow-up. Geometry is diagnostic, never a predictor.
    check = after["checks"][0]
    if (
        any(before[k] != after[k] for k in ("id", "match", "team", "fingerprint"))
        or (after["start"], after["end"]) != (t, t + wave.HORIZON)
        or not claim["key"] == check["key"] == "meeting"
        or check["expected"] != claim["expected"]
    ):
        raise ValueError("Unpaired historical follow-up")
    meeting = after["meeting"]
    actual = offset = None
    if meeting is not None:
        # The next sample must confirm contact before this observation ends.
        if type(meeting["t"]) is not int or not t < meeting["t"] < after["end"]:
            raise ValueError("Invalid follow-up time")
        position = _number(wave._progress(meeting, team))
        offset = position - center
        # Project the published two-decimal midpoints before rounding the displayed shift.
        actual = _CLASSES.index(wave._direction(position - front))
    verdict = "unknown"
    if actual is not None and legacy is not None:
        verdict = "supported" if actual == legacy else "contradicted"
    observed = wave.MOVE[_CLASSES[actual]] if actual is not None else None
    if check["observed"] != observed or check["verdict"] != verdict:
        raise ValueError("Meeting disagrees with the published verdict")
    return _Row(mid, team, t, band, legacy, guess, own, enemy, actual, front - center, offset)


def _distance(rows):
    observed = [r for r in rows if r.meeting_offset is not None]
    changes = [abs(r.meeting_offset) - abs(r.front_offset) for r in observed]
    crossed = [
        change
        for r, change in zip(observed, changes, strict=True)
        if r.front_offset * r.meeting_offset < 0
    ]
    # Remove only floating point noise around a zero distance change.
    eps = 1e-9
    return {
        "observed": len(observed),
        "closer": sum(d < -eps for d in changes),
        "equal": sum(abs(d) <= eps for d in changes),
        "farther": sum(d > eps for d in changes),
        "crossed": len(crossed),
        "crossed_farther": sum(d > eps for d in crossed),
        "mean_front": fmean(abs(r.front_offset) for r in observed) if observed else None,
        "mean_meeting": fmean(abs(r.meeting_offset) for r in observed) if observed else None,
        "mean_change": fmean(changes) if observed else None,
    }


def _paired(rows):
    return {
        "both_correct": sum(r.legacy == r.actual == r.mechanism for r in rows),
        "both_wrong": sum(r.legacy != r.actual != r.mechanism for r in rows),
        "fixed": sum(r.legacy != r.actual == r.mechanism for r in rows),
        "broken": sum(r.legacy == r.actual != r.mechanism for r in rows),
    }


def _stats(rows):
    # Common mask includes only the original scorable outcomes and forecasts.
    known = [r for r in rows if r.actual is not None and r.legacy is not None]
    counts = Counter(r.match for r in known)
    actual = Counter(r.actual for r in known)
    models, hits = {}, {}
    for key in ("legacy", "mechanism"):
        matrix = [[0] * 3 for _ in _CLASSES]
        correct = Counter()
        for row in known:
            guess = getattr(row, key)
            matrix[row.actual][guess] += 1
            correct[row.match] += int(guess == row.actual)
        hits[key] = correct
        models[key] = {
            "confusion": matrix,
            "correct": correct.total(),
            "micro_accuracy": correct.total() / len(known) if known else None,
            "macro_accuracy": fmean(correct[k] / n for k, n in counts.items()) if counts else None,
            "retreat_as_hold": matrix[2][0],
        }
    gains = [(hits["mechanism"][k] - hits["legacy"][k]) / n for k, n in counts.items()]
    retreats = [r for r in known if r.actual == 2]
    return {
        "selected": len(rows),
        "selected_matches": len({r.match for r in rows}),
        "scored": len(known),
        "scored_matches": len(counts),
        "unknown": len(rows) - len(known),
        "missing_meeting": sum(r.actual is None for r in rows),
        "missing_legacy": sum(r.legacy is None for r in rows),
        "actual": [actual[k] for k in range(3)],
        "models": models,
        "paired": {
            **_paired(known),
            "macro_accuracy_gain": fmean(gains) if gains else None,
            "improved": sum(d > 0 for d in gains),
            "tied": sum(d == 0 for d in gains),
            "worse": sum(d < 0 for d in gains),
        },
        "retreat_paired": {
            **_paired(retreats),
            "correct_to_hold": sum(r.legacy == 2 and r.mechanism == 0 for r in retreats),
            "hold_to_correct": sum(r.legacy == 0 and r.mechanism == 2 for r in retreats),
            "both_hold": sum(r.legacy == r.mechanism == 0 for r in retreats),
        },
        "distance": _distance(rows),
        "retreat_distance": _distance(retreats),
        "reinforcement": {
            "own_observed": sum(r.own_tracked for r in rows),
            "enemy_observed": sum(r.enemy_tracked for r in rows),
        },
    }


def _strata(rows):
    return {
        "bands": {k: _stats([r for r in rows if r.band == k]) for k in ("behind", "near", "ahead")},
        "phases": {str(i): _stats([r for r in rows if r.t // 200 == i]) for i in range(3)},
    }


def summarize(records):
    """Summarize verified (before, after, prediction) triples without emitting IDs.

    Comparisons are mechanism vs legacy. Rows of each matrix are observed classes.
    Reinforcement coverage counts eligible prefixes with a tracked trajectory.
    Distance uses all observed meetings, including any with missing legacy forecasts.
    """
    rows = _checked_rows(records)
    sides = {}
    for team, name in _SIDES.items():
        subset = [r for r in rows if r.team == team]
        sides[name] = {**_stats(subset), **_strata(subset)}
    return {
        "schema": "wave-history/1",
        "classes": list(_CLASSES),
        "nominal_progress": {name: _CENTER[team] for team, name in _SIDES.items()},
        "overall": _stats(rows),
        "sides": sides,
        **_strata(rows),
    }


def _checked_rows(records):
    rows = []
    for triple in records:
        try:
            rows.append(_row(*triple))
        except (KeyError, IndexError, TypeError, OverflowError) as exc:
            raise ValueError("Malformed historical wave record") from exc
    if not rows or len({(r.match, r.team, r.t) for r in rows}) != len(rows):
        raise ValueError("Missing or duplicated historical anchors")
    return rows


@dataclass(frozen=True, slots=True)
class _Stop:
    row: _Row
    reason: str
    initial: float
    shift: float
    separated: bool


def _endpoint(left, right, front, blocks, eta, expired):
    """Verify the first contact directly from lost travel, without stepping."""
    step = wave_forecast.STEP
    distance = step * wave_forecast.MARCH
    if not step <= eta <= wave.HORIZON or eta % step:
        raise ValueError("Expected a propagation time on the original grid")

    def position(k):
        def lost(room, wait):
            # The wait is a deadline measured from the anchor. Units can
            # still use the remaining space before the opposite blocker.
            waiting_steps = min(k, math.floor((wait or 0) / step))
            return max(0, waiting_steps * distance - max(0, room - wave.CONTACT))

        own, enemy = blocks
        a = left + k * distance - lost(front - left, enemy)
        b = right - k * distance + lost(right - front, own)
        return b - a, (a + b) / 2

    k = int(eta / step)
    gap, midpoint = position(k)
    if (
        (k > 1 and position(k - 1)[0] <= wave.CONTACT)
        or (gap > wave.CONTACT) != bool(expired)
        or (expired and eta != wave.HORIZON)
    ):
        raise ValueError("Inconsistent first contact or timeout")
    return midpoint


def _stop(row, before, prediction):
    """Recheck the decision-time stopping flag. The endpoint alone is ambiguous."""
    m = prediction["features"]["mechanism"]
    eta = _number(m["mechanism_blocked_eta"])
    limit = m["mechanism_censored"]
    if type(limit) is not int or limit not in (0, 1):
        raise ValueError("Invalid propagation stop flag")
    blocks = [m[f"mechanism_{k}_block_s"] for k in ("own", "enemy")]
    if any(b is not None and not 0 <= _number(b) <= wave.HORIZON for b in blocks):
        raise ValueError("Invalid propagation wait")
    front = wave_forecast._axis(before["front"], row.team)
    left = front - _number(m["mechanism_own_distance"])
    right = front + _number(m["mechanism_enemy_distance"])
    # Independently reconstruct both starting points from the original
    # staging coordinates and progress. The anchor is ten seconds after spawn.
    for team, label, point, sign in (
        (row.team, "own", left, 1),
        (5 - row.team, "enemy", right, -1),
    ):
        origin = sum(wave.ORIGINS[team, before["lane"]]) * (1 if row.team == 2 else -1)
        distance = m[f"mechanism_{label}_progress"]
        expected = origin + sign * (wave_forecast.MARCH * 10 if distance is None else distance)
        if not math.isclose(point, expected, rel_tol=0, abs_tol=1e-9):
            raise ValueError("Initial projection differs from the visible progress")
    midpoint = _endpoint(left, right, front, blocks, eta, limit)
    initial = _number(((left + right) / 2 - front) / math.sqrt(2))
    shift = _number(m["mechanism_shift"])
    if not math.isclose(shift, (midpoint - front) / math.sqrt(2), rel_tol=1e-12, abs_tol=1e-9):
        raise ValueError("Propagation endpoint differs from the visible control")
    reason = (
        "deadline_without_contact"
        if limit
        else ("contact_at_deadline" if eta == wave.HORIZON else "earlier_contact")
    )
    separated = right - left > wave.CONTACT
    # Until contact the gap shrinks by at most one step per side.
    # A delayed right endpoint stays at or below center + CONTACT.
    # Otherwise the initial midpoint can only stay still or move back.
    if separated and initial <= wave.SHIFT and shift > wave.SHIFT:
        raise ValueError("Unexpected push from an initially insufficient projection")
    return _Stop(row, reason, initial, shift, separated)


def _stop_counts(stops):
    scored = [s for s in stops if s.row.actual is not None and s.row.legacy is not None]
    pushes = [s for s in scored if s.row.actual == 1]
    missed = [s for s in pushes if s.row.mechanism != 1]
    support = Counter(s.row.match for s in pushes)

    def recall(model):
        hits = Counter(s.row.match for s in pushes if getattr(s.row, model) == 1)
        return {
            "correct_matches": len(hits),
            "macro_push_recall": fmean(hits[k] / n for k, n in support.items())
            if support
            else None,
        }

    def projection(items):
        return {
            "already_close": sum(not s.separated for s in items),
            "initial_at_most_threshold": sum(
                s.separated and s.initial <= wave.SHIFT for s in items
            ),
            "initial_above_threshold": sum(s.separated and s.initial > wave.SHIFT for s in items),
        }

    return {
        "selected": len(stops),
        "projection_at_selection": projection(stops),
        "projection_when_push": projection(pushes),
        "scored": len(scored),
        "unknown": len(stops) - len(scored),
        "predicted_push_at_selection": sum(s.row.mechanism == 1 for s in stops),
        "actual_push": len(pushes),
        "actual_push_matches": len(support),
        "by_match": {name: recall(name) for name in ("legacy", "mechanism")},
        "legacy_correct_push": sum(s.row.legacy == 1 for s in pushes),
        "predicted_when_push": [sum(s.row.mechanism == i for s in pushes) for i in range(3)],
        "missed_push_matches": len({s.row.match for s in missed}),
        "largest_shift_when_push": max((s.shift for s in pushes), default=None),
        "mean_initial_when_push": fmean(s.initial for s in pushes) if pushes else None,
        "mean_wait_effect_when_push": fmean(s.shift - s.initial for s in pushes)
        if pushes
        else None,
        "mean_shift_when_push": fmean(s.shift for s in pushes) if pushes else None,
    }


def _checked_stops(records):
    rows = _checked_rows(records)
    try:
        return [
            _stop(row, before, prediction)
            for row, (before, _, prediction) in zip(rows, records, strict=True)
        ]
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError("Malformed propagation fields") from exc


def summarize_stops(records):
    """Describe why the original propagation stopped, preserving all unknown outcomes."""
    records = list(records)
    stops = _checked_stops(records)
    bands = {}
    for label, names in (
        ("all", ("behind", "near", "ahead")),
        ("behind", ("behind",)),
        ("near", ("near",)),
        ("ahead", ("ahead",)),
        ("near_ahead", ("near", "ahead")),
    ):
        group = [s for s in stops if s.row.band in names]
        bands[label] = {
            "all": _stop_counts(group),
            **{
                k: _stop_counts([s for s in group if s.reason == k])
                for k in ("earlier_contact", "contact_at_deadline", "deadline_without_contact")
            },
        }
    return {"classes": list(_CLASSES), "deadline_s": wave.HORIZON, "bands": bands}


def summarize_thresholds(records):
    """Express the original push constraint in the observed reinforcement's units."""
    samples = list(records)
    stops = _checked_stops(samples)
    groups = {name: [] for name in ("behind", "near", "ahead")}
    display = []
    for stop, (_, after, prediction) in zip(stops, samples, strict=True):
        row = stop.row
        fields = prediction["features"]["mechanism"]
        if not (stop.separated and row.own_tracked and not row.enemy_tracked):
            raise ValueError("Need separated waves with only the allied progress observed")
        # The forecast advances in signed x+y. Front and shift use signed (x+y)/sqrt(2).
        advance = fields["mechanism_own_progress"]
        required = 10 * wave_forecast.MARCH + 2 * math.sqrt(2) * (wave.SHIFT + row.front_offset)
        margin = advance - required
        if not math.isclose(
            margin / (2 * math.sqrt(2)), stop.initial - wave.SHIFT, rel_tol=0, abs_tol=1e-9
        ) or (margin > 0) != (stop.initial > wave.SHIFT):
            raise ValueError("Reconstructed push threshold does not match initial separation")
        groups[row.band].append((row, advance, required, margin))
        meeting = after["meeting"]
        if meeting is not None:
            delta = (
                wave._progress(meeting, row.team)
                - prediction["features"]["state"]["state_front_progress"]
            )
            if _number(meeting.get("shift")) != round(delta, 1):
                raise ValueError("Published shift differs from projected coordinates")
            display.append(delta)

    def band(items):
        return {
            "selected": len(items),
            "unknown": sum(row.actual is None for row, *_ in items),
            "above_required": sum(margin > 0 for *_, margin in items),
            "observed_push": sum(row.actual == 1 for row, *_ in items),
            "observed_push_above_required": sum(
                row.actual == 1 and margin > 0 for row, _, _, margin in items
            ),
            "correct_push": sum(row.actual == row.mechanism == 1 for row, *_ in items),
            "max_progress": max((p for _, p, _, _ in items), default=None),
            "min_required": min((r for _, _, r, _ in items), default=None),
            "max_paired_margin": max((m for *_, m in items), default=None),
        }

    return {
        "by_front": {key: band(items) for key, items in groups.items()},
        "display": {
            "observed": len(display),
            "rounds_to_integer_edge": sum(abs(round(d)) == wave.SHIFT for d in display),
            "different_if_integer": sum(
                wave._direction(round(d)) != wave._direction(d) for d in display
            ),
            "different_if_tenths": sum(
                wave._direction(round(d, 1)) != wave._direction(d) for d in display
            ),
        },
    }


def _deadline_contact(own_distance, enemy_distance, own_block, enemy_block, seconds):
    """Whether contact occurred by the indicated final step, including equality.

    When one side alone could close the initial gap, a still-open gap requires
    BOTH sides to have been held back. Measure limits from the initial front.
    """
    step = wave_forecast.STEP
    if _number(seconds) not in (wave.HORIZON - step, wave.HORIZON):
        raise ValueError("Expected the last two propagation steps")
    a, b = _number(own_distance), _number(enemy_distance)
    if not wave.CONTACT < a + b <= wave.CONTACT + seconds * wave_forecast.MARCH:
        raise ValueError("Single-side travel must suffice to close the separated gap")
    k = int(seconds / step)
    released = 0
    for block in (own_block, enemy_block):
        wait = 0 if block is None else _number(block)
        if not 0 <= wait <= wave.HORIZON:
            raise ValueError("Invalid propagation wait")
        released += max(0, k - math.floor(wait / step))
    gap = min(a, wave.CONTACT) + min(b, wave.CONTACT) - released * step * wave_forecast.MARCH
    return gap <= wave.CONTACT


@dataclass(frozen=True, slots=True)
class _Clock:
    match: int
    free: float
    grid: float
    stop: float
    observed: int | None
    expired: bool
    capped: int


def _clock(control, after, prediction):
    m = prediction["features"]["mechanism"]
    a, b = (m[f"mechanism_{owner}_distance"] for owner in ("own", "enemy"))
    waits = [m[f"mechanism_{owner}_block_s"] for owner in ("own", "enemy")]
    eta = m["mechanism_blocked_eta"]
    expired = control.reason == "deadline_without_contact"
    last = wave.HORIZON
    step = wave_forecast.STEP
    if _deadline_contact(a, b, *waits, last - step) != (eta < last) or _deadline_contact(
        a, b, *waits, last
    ) != (not expired):
        raise ValueError("Different propagation deadline")
    # The single-side travel check above excludes initial contact and truncation
    # of the continuous, free-movement time in this historical population.
    free = _number(m["mechanism_free_eta"])
    calculated = (a + b - wave.CONTACT) / (2 * wave_forecast.MARCH)
    grid = math.ceil(free / step) * step
    if not math.isclose(free, calculated, rel_tol=0, abs_tol=1e-9) or not 0 < free <= grid <= eta:
        raise ValueError("Invalid free contact time")
    seen = None if after["meeting"] is None else after["meeting"]["t"] - control.row.t
    return _Clock(control.row.match, free, grid, eta, seen, expired, waits.count(last))


def _timing_pair(rows):
    """Only pair contacts observed in both clocks. Keep raw signed differences."""
    matches = sorted({r.match for r in rows})
    counts = {"cases": len(rows), "matches": len(matches)}
    if not rows:
        return counts
    groups = {mid: [] for mid in matches}
    signs = Counter()
    for r in rows:
        groups[r.match].append(r)
        signs[
            "later" if r.stop > r.observed else "earlier" if r.stop < r.observed else "equal"
        ] += 1

    def error(r):
        return abs(r.stop - r.observed) - abs(r.grid - r.observed)

    paired = [error(r) for r in rows]
    by_match = [fmean(map(error, group)) for group in groups.values()]

    def changes(values):
        return {
            "smaller": sum(v < 0 for v in values),
            "unchanged": values.count(0),
            "larger": sum(v > 0 for v in values),
            "mean_change": fmean(values),
        }

    clocks = {}
    for key in ("free", "grid", "stop"):
        errors = [getattr(r, key) - r.observed for r in rows]
        clocks[key] = {
            "signed_mean": fmean(errors),
            "absolute_mean": fmean(map(abs, errors)),
            "match_mean_absolute": fmean(
                fmean(abs(getattr(r, key) - r.observed) for r in group) for group in groups.values()
            ),
        }
    return {
        **counts,
        "observed_mean": fmean(r.observed for r in rows),
        "step_added_mean": fmean(r.grid - r.free for r in rows),
        "wait_added_mean": fmean(r.stop - r.grid for r in rows),
        "errors_seconds": clocks,
        "predicted_contact": {side: signs[side] for side in ("earlier", "equal", "later")},
        "absolute_change_from_grid": {"by_case": changes(paired), "by_match": changes(by_match)},
    }


def summarize_clocks(records):
    """Separate free motion, half-second rounding and stalls on the original axis."""
    records = list(records)
    checked = _checked_stops(records)
    try:
        clocks = [
            _clock(control, after, prediction)
            for control, (_, after, prediction) in zip(checked, records, strict=True)
        ]
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError("Malformed timing inputs") from exc
    paired = [c for c in clocks if not c.expired and c.observed is not None]
    ends = {}
    for name in ("earlier_contact", "contact_at_deadline", "deadline_without_contact"):
        group = [c for c, s in zip(clocks, checked, strict=True) if s.reason == name]
        ends[name] = {
            "observed": sum(c.observed is not None for c in group),
            "unconfirmed": sum(c.observed is None for c in group),
            "waits_at_horizon": {
                k: sum(c.capped == n for c in group)
                for n, k in enumerate(("neither", "one", "both"))
            },
        }
    return {
        "counts": ends,
        "latest_grid_contact": max(r.grid for r in clocks),
        "comparable": _timing_pair(paired),
        "later_than_grid": _timing_pair([c for c in paired if c.stop > c.grid]),
        "same_as_grid": _timing_pair([c for c in paired if c.stop == c.grid]),
    }


def summarize_directions(records):
    """Compare three rules on the original common mask. Arrays follow classes.

    Each conditional table has legacy rows and mechanism columns. Unscored
    predictions include cases lacking either a meeting or the legacy guess.
    """
    rows = _checked_rows(records)
    scored, unscored = [], []
    for row in rows:
        if row.actual is None or row.legacy is None:
            unscored.append(row)
        else:
            scored.append(row)
    sizes = Counter(r.match for r in scored)
    hold_hits = Counter(r.match for r in scored if r.actual == 0)
    actual = Counter(r.actual for r in scored)

    def vector(counts):
        return [counts[i] for i in range(len(_CLASSES))]

    def model(key):
        def guess(row):
            return 0 if key == "always_hold" else getattr(row, key)

        skipped = Counter(guess(r) for r in unscored)
        predicted = Counter(guess(r) for r in scored)
        hits = [r for r in scored if guess(r) == r.actual]
        correct = Counter(r.match for r in hits)
        tp = Counter(r.actual for r in hits)
        result = {
            "correct": len(hits),
            "micro_accuracy": len(hits) / len(scored) if scored else None,
            "macro_accuracy": fmean(correct[m] / n for m, n in sizes.items()) if sizes else None,
            "tp": vector(tp),
            "fp": vector(predicted - tp),
            "fn": vector(actual - tp),
            "unscored_predictions": vector(skipped),
            "unscored_abstentions": skipped[None],
        }
        if key != "always_hold":
            gains = [(correct[m] - hold_hits[m]) / n for m, n in sizes.items()]
            result["vs_always_hold"] = {
                "fixed": len(hits) - tp[0],
                "broken": actual[0] - tp[0],
                "micro_accuracy_gain": (len(hits) - actual[0]) / len(scored) if scored else None,
                "macro_accuracy_gain": fmean(gains) if gains else None,
                "improved": sum(g > 0 for g in gains),
                "tied": gains.count(0),
                "worse": sum(g < 0 for g in gains),
            }
        return result

    by_actual = {}
    for i, name in enumerate(_CLASSES):
        group = [r for r in scored if r.actual == i]
        matrix = [[0] * len(_CLASSES) for _ in _CLASSES]
        for row in group:
            matrix[row.legacy][row.mechanism] += 1
        by_actual[name] = {"legacy_by_mechanism": matrix, **_paired(group)}
    return {
        "classes": list(_CLASSES),
        "selected": len(rows),
        "selected_matches": len({r.match for r in rows}),
        "scored": len(scored),
        "scored_matches": len(sizes),
        "unknown": len(unscored),
        "missing_meeting": sum(r.actual is None for r in rows),
        "missing_legacy": sum(r.legacy is None for r in rows),
        "actual": vector(actual),
        "models": {k: model(k) for k in ("always_hold", "legacy", "mechanism")},
        "by_actual": by_actual,
    }


# --- from wave_comparison.py ---

DIRECTIONS = ("hold", "push", "retreat")
BINARY = ("not_push", "push")
BANDS = ("behind", "near", "ahead")
SIDES = ("radiant", "dire")


def _rate(n, d):
    return n / d if d else None


def scores(matrix, labels=DIRECTIONS):
    """Rows are truth, columns are prediction. Leave undefined rates empty."""
    size = len(labels)
    if (
        size < 2
        or len(set(labels)) != size
        or len(matrix) != size
        or any(len(row) != size or any(type(x) is not int or x < 0 for x in row) for row in matrix)
    ):
        raise ValueError("Invalid confusion matrix")
    by_class = {}
    for i, label in enumerate(labels):
        tp = matrix[i][i]
        support = sum(matrix[i])
        predicted = sum(row[i] for row in matrix)
        by_class[label] = dict(
            support=support,
            predicted=predicted,
            tp=tp,
            fp=predicted - tp,
            fn=support - tp,
            precision=_rate(tp, predicted),
            recall=_rate(tp, support),
            f1=_rate(2 * tp, predicted + support),
        )
    n = sum(map(sum, matrix))
    recalls = [c["recall"] for c in by_class.values()]
    f1s = [c["f1"] for c in by_class.values()]
    return dict(
        classes=list(labels),
        confusion=matrix,
        by_class=by_class,
        scored=n,
        accuracy=_rate(sum(c["tp"] for c in by_class.values()), n),
        balanced_accuracy=fmean(recalls) if None not in recalls else None,
        macro_f1=fmean(f1s) if None not in f1s else None,
    )


def _binary(matrix):
    return [
        [matrix[0][0] + matrix[0][2] + matrix[2][0] + matrix[2][2], matrix[0][1] + matrix[2][1]],
        [matrix[1][0] + matrix[1][2], matrix[1][1]],
    ]


def _stratum(group):
    actual = group["actual"]
    models = group["models"]
    matrices = {
        "always_hold": [[n, 0, 0] for n in actual],
        **{k: models[k]["confusion"] for k in ("legacy", "mechanism")},
    }
    result = {}
    for name, matrix in matrices.items():
        tri = scores(matrix)
        if (
            list(map(sum, matrix)) != actual
            or tri["scored"] != group["scored"]
            or group["scored"] + group["unknown"] != group["selected"]
        ):
            raise ValueError("Directions do not share the same denominator")
        result[name] = dict(
            directions=tri,
            push_only=scores(_binary(matrix), BINARY),
            published_equal_match_direction_accuracy=models.get(name, {}).get("macro_accuracy"),
        )
    return dict(
        selected=group["selected"],
        unscored=group["unknown"],
        unscored_rate=_rate(group["unknown"], group["selected"]),
        scored_matches=group["scored_matches"],
        rules=result,
    )


def _paired_directions(history, directions):
    """Do not accept two consistent marginal totals as evidence of overlap."""
    for i, actual in enumerate(DIRECTIONS):
        values = directions["by_actual"][actual]
        table = values["legacy_by_mechanism"]
        scores(table)
        legacy = history["models"]["legacy"]["confusion"][i]
        mechanism = history["models"]["mechanism"]["confusion"][i]
        if (
            list(map(sum, table)) != legacy
            or list(map(sum, zip(*table, strict=True))) != mechanism
            or values["both_correct"] != table[i][i]
            or values["broken"] != legacy[i] - table[i][i]
            or values["fixed"] != mechanism[i] - table[i][i]
            or values["both_wrong"] != sum(legacy) - legacy[i] - mechanism[i] + table[i][i]
        ):
            raise ValueError("Mismatch in paired directions")


def published(history, directions, stops, thresholds):
    """Compare the binary position-only reference and the fixed propagation output.

    Changes can be identified exactly only after verifying the subset relation
    in every band. No joint tables by player, game or side are imputed.
    """
    if (
        history["classes"] != list(DIRECTIONS)
        or directions["classes"] != list(DIRECTIONS)
        or any(
            r["sources"] != history["sources"]
            or r["build"] != 6999
            or r["matches"] != 140
            or r["development_only"] is not True
            or r["real_fits"] != 0
            for r in (history, directions, stops, thresholds)
        )
    ):
        raise ValueError("Different public wave groups")
    total = history["overall"]
    overall = _stratum(total)
    _paired_directions(total, directions)
    sides = {name: _stratum(history["sides"][name]) for name in SIDES}
    bands = {name: _stratum(history["bands"][name]) for name in BANDS}
    for name, rule in overall["rules"].items():
        metrics = rule["directions"]
        r = directions["models"][name]
        matrix = metrics["confusion"]
        for partition in (sides, bands):
            rows = [g["rules"][name]["directions"]["confusion"] for g in partition.values()]
            if any(matrix[i][j] != sum(m[i][j] for m in rows) for i in range(3) for j in range(3)):
                raise ValueError("Wave strata do not reconcile")
        if (
            any(
                [metrics["by_class"][c][key] for c in DIRECTIONS] != r[key]
                for key in ("tp", "fp", "fn")
            )
            or metrics["accuracy"] != r["micro_accuracy"]
            or sum(r["unscored_predictions"]) + r["unscored_abstentions"] != total["unknown"]
        ):
            raise ValueError("Inconsistent original direction counts")
        rule["published_equal_match_direction_accuracy"] = r["macro_accuracy"]
        rule["unscored_predictions"] = r["unscored_predictions"]
    failed_initial = 0
    for band, g in bands.items():
        group = history["bands"][band]
        projection = thresholds["by_front"][band]
        stop = stops["bands"][band]["all"]
        matrix = g["rules"]["mechanism"]["directions"]["confusion"]
        hits = matrix[1][1]
        actual = sum(matrix[1])
        # Only separated reinforcements with the historical enemy fallback have this bound.
        if (
            stop["projection_at_selection"]["already_close"]
            or stop["selected"] != g["selected"]
            or stop["unknown"] != g["unscored"]
            or projection["selected"] != g["selected"]
            or projection["unknown"] != g["unscored"]
            or projection["above_required"]
            != stop["projection_at_selection"]["initial_above_threshold"]
            or sum(stop["projection_at_selection"].values()) != g["selected"]
            or sum(stop["projection_when_push"].values()) != actual
            or stop["projection_when_push"]["already_close"]
            or group["reinforcement"] != {"own_observed": g["selected"], "enemy_observed": 0}
            or not (
                hits
                == projection["correct_push"]
                <= projection["observed_push_above_required"]
                == stop["projection_when_push"]["initial_above_threshold"]
                <= actual
            )
            or actual != projection["observed_push"]
            or matrix[1] != stop["predicted_when_push"]
            or (
                band != "behind"
                and (any(row[1] for row in matrix) or stop["predicted_push_at_selection"])
            )
        ):
            raise ValueError("Cannot certify position subset or projection bound")
        blocked = actual - projection["observed_push_above_required"]
        g["initially_blocked_pushes"] = blocked
        g["other_missed_pushes"] = actual - hits - blocked
        g["published_push_recall"] = stop["by_match"]
        g["matches_with_push"] = stop["actual_push_matches"]
        g["matches_with_missed_push"] = stop["missed_push_matches"]
        failed_initial += blocked

    n = total["scored"]
    positives = total["actual"][1]
    home = history["bands"]["behind"]
    home_positive = home["actual"][1]
    home_negative = home["scored"] - home_positive
    reference = scores(
        [
            [n - positives - home_negative, home_negative],
            [positives - home_positive, home_positive],
        ],
        BINARY,
    )
    new = overall["rules"]["mechanism"]["push_only"]
    push = new["by_class"]["push"]
    unscored = directions["models"]["mechanism"]["unscored_predictions"][1]
    equal = stops["bands"]["all"]["all"]
    retained = push["predicted"] + unscored
    if (
        directions["scored"] != n
        or directions["selected"] != total["selected"]
        or directions["actual"] != total["actual"]
        or directions["unknown"] != total["unknown"]
        or equal["projection_when_push"]["initial_at_most_threshold"] != failed_initial
        or unscored > home["unknown"]
        or retained != equal["predicted_push_at_selection"]
        or retained != stops["bands"]["behind"]["all"]["predicted_push_at_selection"]
    ):
        raise ValueError("Unscored prompts do not reconcile")
    dropped = {
        k: [row[0], row[2]]
        for k, row in zip(DIRECTIONS, home["models"]["mechanism"]["confusion"], strict=True)
    }
    fixed = home_negative - push["fp"]
    broken = home_positive - push["tp"]
    pre = reference["by_class"]["push"]
    behind = bands["behind"]
    correct_matches = behind["published_push_recall"]["mechanism"]["correct_matches"]
    missed_matches = behind["matches_with_missed_push"]
    any_push = behind["matches_with_push"]
    return dict(
        overall=overall,
        bands=bands,
        sides=sides,
        published_equal_match_push_recall=equal["by_match"],
        matches_with_push=equal["actual_push_matches"],
        position_only=dict(
            posthoc=True,
            push_only=reference,
            unscored_alerts=home["unknown"],
            published_equal_match_binary_accuracy=None,
            by_side=None,
        ),
        change=dict(
            both_correct=n - positives - home_negative + push["tp"],
            both_wrong=positives - home_positive + push["fp"],
            fixed=fixed,
            broken=broken,
            dropped_by_actual_hold_or_retreat=dropped,
            unscored_removed=home["unknown"] - unscored,
            unscored_retained=unscored,
            behind_actual_push_matches=dict(
                hit_only=any_push - missed_matches,
                miss_only=any_push - correct_matches,
                hit_and_miss=correct_matches + missed_matches - any_push,
            ),
            precision_gain=push["precision"] - pre["precision"],
            recall_gain=push["recall"] - pre["recall"],
            accuracy_gain=new["accuracy"] - reference["accuracy"],
            balanced_accuracy_gain=new["balanced_accuracy"] - reference["balanced_accuracy"],
        ),
        missed=dict(
            initially_blocked=failed_initial, all=push["fn"], other=push["fn"] - failed_initial
        ),
        legacy_to_mechanism_by_actual=directions["by_actual"],
    )


@dataclass(frozen=True, slots=True)
class ToyAnchor:
    """Invented decisions. Guesses are supplied separately from later labels.

    offset uses signed (x+y)/sqrt(2) relative to the lane midpoint.
    own_progress uses signed x+y from spawn, if known at the anchor.
    """

    match: int
    side: str
    second: int
    offset: float
    own_progress: float | None
    legacy: str | None
    mechanism: str | None

    def __post_init__(self):
        if not (
            type(self.match) is int
            and self.match > 0
            and self.side in SIDES
            and type(self.second) is int
            and self.second in ANCHORS
            and number(self.offset)
            and (
                self.own_progress is None or number(self.own_progress) and self.own_progress >= 850
            )
            and all(v is None or v in DIRECTIONS for v in (self.legacy, self.mechanism))
        ):
            raise ValueError("Bad synthetic anchor")

    @property
    def key(self):
        return self.match, self.side, self.second

    def guesses(self):
        """Binary only. No inferred retreat label and no hidden enemy trajectory."""
        initial = None
        if self.own_progress is not None:
            initial = self.own_progress > 10 * MARCH + 2 * sqrt(2) * (SHIFT + self.offset)
        return dict(
            always_hold=False,
            position=self.offset < -SHIFT,
            initial=initial,
            legacy=None if self.legacy is None else self.legacy == "push",
            mechanism=None if self.mechanism is None else self.mechanism == "push",
        )


def paired_rehearsal(anchors, actual):
    """Exercise a prospective common-mask comparison with invented observations only.

    Missing predictions and missing labels have separate counts. Match means
    are taken after pairing, never over rows of a different denominator.
    """
    if type(anchors) is not tuple or any(type(a) is not ToyAnchor for a in anchors):
        raise ValueError("Expected a tuple of synthetic anchors")
    guesses = {a.key: a.guesses() for a in anchors}
    if len(guesses) != len(anchors):
        raise ValueError("Repeated decision")
    if type(actual) is not dict or any(
        type(k) is not tuple
        or len(k) != 3
        or type(k[0]) is not int
        or type(k[2]) is not int
        or k not in guesses
        or v is not None
        and v not in DIRECTIONS
        for k, v in actual.items()
    ):
        raise ValueError("Unknown synthetic outcome")
    names = ("always_hold", "position", "initial", "legacy", "mechanism")
    missing = {name: sum(row[name] is None for row in guesses.values()) for name in names}
    unscored = Counter()
    selected = []
    for key, g in sorted(guesses.items()):
        if actual.get(key) is None:
            unscored.update(name for name in names if g[name] is True)
        elif None not in g.values():
            selected.append((key, actual[key] == "push", g))
    sizes = Counter(k[0] for k, _, _ in selected)
    methods = {}
    for name in names:
        matrix = [[0, 0], [0, 0]]
        hits = Counter()
        fixes = breaks = 0
        for key, y, g in selected:
            matrix[int(y)][int(g[name])] += 1
            right = g[name] == y
            hits[key[0]] += int(right)
            fixes += right and g["position"] != y
            breaks += not right and g["position"] == y
        methods[name] = dict(
            push_only=scores(matrix, BINARY),
            missing_prediction=missing[name],
            alerts_without_label=unscored[name],
            fixed_vs_position=fixes,
            broken_vs_position=breaks,
            equal_match_accuracy=fmean(hits[m] / n for m, n in sizes.items()) if sizes else None,
        )
    return dict(
        synthetic_only=True,
        selected=len(anchors),
        scored=len(selected),
        matches=len(sizes),
        labels_missing=sum(actual.get(k) is None for k in guesses),
        methods=methods,
    )
