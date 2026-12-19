"""Separate a provable predicate from complete observations of its inputs.

Only for validated synthetic projections. An absence of a cue is never a
negative label. The two predicates here are ingredients of several cues.
"""

from itertools import pairwise

STATES = ("yes", "no", "unknown", "conflict")


def _threshold(window, limit):
    # The Trace contract rejects negative amounts and duplicate source entries.
    # A missing tail can add to a known sum, never deduct from it.
    hurt = window["amounts"]["damage_received"]
    amount = hurt["value"]
    continuous = window["continuous_positions"]
    complete = continuous and hurt["complete"]
    status = "unknown"
    if continuous and amount is not None:
        if amount >= limit:
            status = "yes"
        elif complete:
            status = "no"
    return dict(value=amount, complete=complete, status=status)


def _unchanged(window, rows):
    counts = [s["last_hits"] for s in rows if s["last_hits"] is not None]
    full = len(counts) == window["span"] + 1 and window["continuous_positions"]
    delta = window["last_hit_delta"]
    status = "unknown"
    if any(b < a for a, b in pairwise(counts)):
        status = "conflict"
    elif window["continuous_positions"]:
        # With a monotone counter on one life, two equal endpoints preclude
        # an intermediate increase. A missing endpoint cannot prove zero.
        if delta is not None:
            status = "yes" if delta == 0 else "no"
        elif counts and counts[-1] > counts[0]:
            status = "no"
    return dict(value=delta, complete=full, status=status)


def assess_thresholds(outcome):
    """Keep the observer and horizon of each question fixed. Never pool windows."""
    short, eight, *_ = outcome["windows"]
    if (short["span"], eight["span"]) != (6, 8):
        raise ValueError("Unexpected evidence windows")
    return dict(
        received_300=_threshold(short, 300),
        received_200=_threshold(short, 200),
        zero_hits=_unchanged(eight, outcome["samples"][:9]),
    )
