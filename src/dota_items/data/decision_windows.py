"""Independent closed samples and event cutoffs for a specified player. No role gate."""

from dataclasses import asdict
from itertools import pairwise
from math import fsum, hypot

from dota_items.contracts.decision_trace import AMOUNTS, HORIZONS, Moment, Trace
from dota_items.contracts.transition_player import START, STOP, PlayerKey, PlayerSample

from .transition_player import compare


def player_window(read, player: PlayerKey, start: int, span: int) -> tuple[PlayerSample, ...]:
    """Read at most h+1 samples. None means EOF. In-stream gaps have their own status."""
    if (
        type(player) is not PlayerKey
        or type(start) is not int
        or not START <= start < STOP
        or type(span) is not int
        or span not in HORIZONS
    ):
        raise ValueError("Invalid selected player, start or duration")
    samples = []
    clock = None
    for second in range(start, min(start + span + 1, STOP)):
        sample = read(second)
        if sample is None:
            break
        if type(sample) is not PlayerSample or sample.player != player or sample.second != second:
            raise ValueError("Mismatched player or sampling grid")
        if sample.tick is not None:
            if clock and (sample.tick <= clock.tick or sample.net_tick < clock.net_tick):
                raise ValueError("Unordered clock across samples")
            clock = sample
        if samples:
            compare(samples[-1], sample)
        samples.append(sample)
    return tuple(samples)


def motion_step(left: PlayerSample, right: PlayerSample):
    """Apply the existing endpoint contract; large deltas never describe a path."""
    step = compare(left, right)
    changed = left.entity is not None and right.entity is not None and left.entity != right.entity
    if changed:
        return "entity_changed", None
    if step.displacement is not None and hypot(*step.displacement) > 700:
        return "jump", step.displacement
    return step.status, step.displacement


def life(sample):
    if sample is None:
        return "unknown"
    if sample.status in ("dying", "dead"):
        return sample.status
    return "alive" if sample.health is not None else "unknown"


def _last_hits(samples, end):
    first = samples[0]
    # Positive changes require two observations of the same entity. Missing endpoints
    # never turn the lower bound into a total. A changed serial prevents attribution.
    lower = sum(
        right.last_hits - left.last_hits
        for left, right in pairwise(samples)
        if left.entity == right.entity and None not in (left.last_hits, right.last_hits)
    )
    total = None
    if (
        end is not None
        and None not in (first.last_hits, end.last_hits)
        and all(s.entity == first.entity for s in samples)
    ):
        total = end.last_hits - first.last_hits
    return total, lower or None


def _death(samples, signals, complete):
    events = [s for s in signals if s.kind == "death"]
    seen = {s.second: s for s in samples}
    # A dying interval may span more than one sample. Match the same-entity episode,
    # not just the last dying -> dead pair. If it began before the origin or in a gap
    # we cannot require its event to appear in this window.
    prior_alive = None
    conflict = False
    for sample in samples:
        state = life(sample)
        if state == "alive":
            prior_alive = sample
            continue
        if state == "unknown" or (prior_alive and prior_alive.entity != sample.entity):
            prior_alive = None
        if state == "dead":
            if (
                complete
                and prior_alive
                and not any(
                    e.entity == sample.entity and prior_alive.tick <= e.occurred.tick <= sample.tick
                    for e in events
                )
            ):
                conflict = True
            prior_alive = None
    verified = []
    for e in events:
        t = e.occurred.second
        current = seen[t]
        adjacent = [current, seen.get(t + 1)]
        prior = seen.get(t - 1)
        if life(current) == "dead" and (
            current.tick < e.occurred.tick
            or prior
            and prior.entity == e.entity
            and life(prior) == "dead"
        ):
            # This also covers a late entry in the very first, already-dead second.
            continue
        if any(s and s.entity == e.entity and life(s) in ("dying", "dead") for s in adjacent):
            verified.append(e)
        elif all(s and s.entity == e.entity and life(s) == "alive" for s in adjacent):
            conflict = True
    first = min(verified, key=lambda e: e.occurred.tick, default=None)
    confirmed_at = None
    if first:
        state = next(
            s
            for s in samples
            if first.occurred.second <= s.second <= first.occurred.second + 1
            and s.entity == first.entity
            and life(s) in ("dying", "dead")
        )
        confirmed_at = max(first.known, Moment.at(state), key=lambda m: m.tick)
    observed = True if events else False if complete and not conflict else None
    return dict(
        death_event_observed=observed,
        first_confirmed_death=asdict(first.occurred) if first else None,
        first_confirmed_at=asdict(confirmed_at) if confirmed_at else None,
        death_evidence="conflict"
        if conflict
        else "uncorroborated"
        if len(verified) != len(events)
        else "confirmed"
        if events
        else "none_recorded"
        if complete
        else "incomplete_log",
    )


def observed_signals(trace, end):
    """Facts enter a window only once known, at or before its final tick start."""
    return tuple(
        e
        for e in trace.signals
        if e.known.second < end.second or (end.tick is not None and e.known.tick <= end.tick)
    )


def window_summary(trace: Trace, span: int) -> dict:
    """All horizons share the decision only. A longer window never repairs a shorter one."""
    if type(trace) is not Trace or type(span) is not int or span not in HORIZONS:
        raise ValueError("Expected a registered synthetic horizon")
    first = trace.frames[0].actor

    def read(second):
        i = second - first.second
        return trace.frames[i].actor if i < len(trace.frames) else None

    samples = player_window(read, first.player, first.second, span)
    last = samples[-1]
    stop = first.second + span
    end = last if last.second == stop else None
    channels = {kind for h, kind in trace.complete_channels if h == span}
    signals = observed_signals(trace, last)
    missing = []
    if end is None:
        missing.append("outside_transition" if stop >= STOP else "truncated")
    if any(s.tick is None for s in samples):
        missing.append("missing_frame")
    complete = not missing
    if any(life(s) == "unknown" for s in samples):
        missing.append("unknown_life")
    steps = [motion_step(a, b)[0] for a, b in pairwise(samples)]
    if any(s.position is None for s in samples):
        missing.append("missing_position")
    if len({s.entity for s in samples if s.entity is not None}) > 1:
        missing.append("entity_changed")
    if "jump" in steps:
        missing.append("jump")
    hits, lower = _last_hits(samples, end)
    if hits is None:
        missing.append("missing_hits")
    amounts = {}
    for kind in sorted(AMOUNTS):
        values = [e.amount for e in signals if e.kind == kind]
        amounts[kind] = dict(
            value=fsum(values) if values or kind in channels else None,
            complete=kind in channels,
        )
    death = _death(samples, signals, "death" in channels)
    if death["death_evidence"] in {"uncorroborated", "conflict", "incomplete_log"}:
        missing.append(death["death_evidence"])
    if any(kind not in channels for kind in AMOUNTS):
        missing.append("partial_amounts")
    return dict(
        span=span,
        start=first.second,
        end=stop,
        last_sample=last.second,
        sample_count=len(samples),
        observed_frames=sum(s.tick is not None for s in samples),
        observation_complete=complete,
        death_log_complete="death" in channels,
        located=sum(s.position is not None for s in samples),
        continuous_positions=complete and all(step == "continuous" for step in steps),
        life_start=life(first),
        life_end=life(end),
        minimum_observed_hp=min((s.health for s in samples if s.health is not None), default=None),
        last_hit_delta=hits,
        last_hit_lower_bound=lower,
        amounts=amounts,
        **death,
        missing=missing,
    )
