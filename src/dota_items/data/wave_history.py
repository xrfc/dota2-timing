"""Paired, descriptive audit of #90 openings and already computed #94 controls."""

import math
from collections import Counter
from dataclasses import dataclass
from statistics import fmean

from . import wave_forecast
from . import whole_wave_review as wave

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
