"""Exercise the retrospective time split and coverage calculations without real matches."""

from fractions import Fraction
from math import ceil

import pytest

from scripts import audit_survival_laning as audit


def clock_fixture():
    interval = 1 / 30
    game_start = 3.0
    low = ceil(Fraction(game_start) / Fraction(interval))
    high = ceil((Fraction(game_start) + 600) / Fraction(interval))
    starts = [low - 1, low, high - 1, high]
    shots = [
        {"shot_id": i, "launch_tick": 50 + i, "anchor_clock_tick": t} for i, t in enumerate(starts)
    ]
    obs = {"match_id": 1, "build": 2, "archive_sha256": "archive", "shots": shots}
    clock = {
        **obs,
        "shots": [dict(s) for s in shots],
        "schema": "survival-lane-clock/1",
        "tick_interval_s": interval,
        "game_start_time_s": game_start,
        "duration_s": 600,
        "start_clock_tick": low,
        "end_clock_tick_exclusive": high,
        "survival_sha256": "obs",
        "game_start_demo_tick": 50,
        "post_game_demo_tick": 60,
        "launches_in_window": 2,
    }
    return obs, clock


def test_half_open_clock_boundary_and_identity():
    obs, clock = clock_fixture()
    assert audit.bind_clock(obs, clock, "obs") == [audit.PHASES[i] for i in (0, 1, 1, 2)]
    with pytest.raises(ValueError):
        audit.bind_clock(obs, clock, "other")
    clock["shots"][1]["anchor_clock_tick"] += 1
    with pytest.raises(ValueError, match="time differs"):
        audit.bind_clock(obs, clock, "obs")
    clock["shots"].pop()
    with pytest.raises(ValueError, match="every distinct"):
        audit.bind_clock(obs, clock, "obs")


def row(label, p=0.7, hp_bin=0):
    return {
        "p": p,
        "constant": 0.4,
        "label": label,
        "hp_bin": hp_bin,
        "reason": "ambiguous" if label == "unknown" else "known",
    }


def test_pooled_probability_bounds_and_per_match_scoring():
    first = [row("dead"), row("unknown"), row("unknown")]
    second = [row("alive")] * 5
    phase = audit.summarize_phase([first, second, []], [0.125, 0.25, 0.5, 1])
    assert phase["matches"] == 3 and phase["matches_scored"] == 2
    assert phase["dead"] == 1 and phase["unknown"] == 2 and phase["scored"] == 6
    assert phase["death_rate_bounds_all"] == [1 / 8, 3 / 8]
    assert phase["death_rate_given_known"] == 1 / 6
    assert phase["unknown_reasons"] == {"ambiguous": 2}
    assert phase["match_equal"]["hp"]["brier"] == pytest.approx((0.3**2 + 0.7**2) / 2)
    assert phase["match_equal"]["hp"]["ece"] == pytest.approx(0.5)
    assert phase["hp_bins"][1]["launches"] == 0
    assert phase["hp_bins"][1]["death_rate_bounds_all"] is None
    assert audit.summarize_phase([[], []], [1])["match_equal"] is None


def test_exact_hp_bin_boundary_and_unscorable_known_label():
    model = {"probabilities": [0.9, 0.7, 0.3, 0.1]}
    upper = [0.125, 0.25, 0.5, 1]
    assert audit.prediction({"anchor_hp": 12, "anchor_max_hp": 96}, upper, model) == (0, 0.9)
    assert audit.prediction({"anchor_hp": 13, "anchor_max_hp": 96}, upper, model) == (1, 0.7)
    assert audit.prediction({"anchor_hp": 13, "anchor_max_hp": None}, upper, model) == (None, None)
    summary = audit.grouped_rates([row("dead", None, None)], upper)
    assert summary["unavailable_hp"]["known_outcomes"] == 1 and summary["scored"] == 0
