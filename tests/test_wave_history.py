"""Synthetic coverage for retrospective summaries of fixed wave controls."""

import json
import math
from copy import deepcopy

import pytest
from test_whole_wave_review import first, original

from dota_items.data import whole_wave_review as wave
from dota_items.data.wave import forecast as wave_forecast
from dota_items.data.wave import history as wave_history


def _case(mid, team, t, start, end, old, guess, enemy=False):
    # Displacements in oriented x+y, relative to each lane's nominal midpoint.
    def point(d):
        return {"x": 80 + d if team == 2 else -856 - d, "y": 0}

    front = point(start)
    claim = {"key": "meeting", "expected": wave.MOVE.get(old)}
    before = {
        "id": f"{mid}-{team}-{t}",
        "match": mid,
        "team": team,
        "t": t,
        "fingerprint": "synthetic",
        "lane": wave.LANES[team],
        "front": front,
        "claims": [claim],
    }
    observed = None if end is None else wave.MOVE[wave._direction((end - start) / math.sqrt(2))]
    after = {
        **{k: before[k] for k in ("id", "match", "team", "fingerprint")},
        "start": t,
        "end": t + 49,
        "checks": [wave._check(claim, observed, "")],
        "meeting": None if end is None else {**point(end), "t": t + 18},
    }
    prediction = {
        "features": {
            "state": {
                "state_side": team,
                "state_time": t,
                "state_front_progress": wave._progress(front, team),
            },
            "mechanism": {
                "mechanism_shift": (0, 650, -650)[guess],
                "mechanism_own_tracked": 2,
                "mechanism_own_progress": 2000,
                "mechanism_enemy_tracked": int(enemy),
                "mechanism_enemy_progress": 1800 if enemy else None,
            },
        },
        "guesses": {"meeting": {"mechanism": guess}},
    }
    return before, after, prediction


def test_verified_shape_with_the_existing_synthetic_wave():
    frames = original()
    before = first(frames)
    prediction = wave_forecast.predict(before, frames[:41])
    after = wave.grade_wave(before, frames, frames)
    stats = wave_history.summarize([(before, after, prediction)])["overall"]
    assert stats["actual"] == [1, 0, 0]
    assert stats["models"]["legacy"]["correct"] == stats["distance"]["observed"] == 1
    unavailable = wave.grade_wave(before, frames, [])
    unknown = wave_history.summarize([(before, unavailable, prediction)])["overall"]
    assert unknown["unknown"] == 1
    assert unknown["models"]["mechanism"]["macro_accuracy"] is None
    assert unknown["distance"]["mean_change"] is None
    assert unknown["reinforcement"] == stats["reinforcement"]


def test_side_bands_phases_paired_games_and_overshoots():
    records = [
        _case(987654321, 2, 40, 1000, -1500, "hold", 2, enemy=True),
        _case(987654321, 2, 220, 1000, 0, "hold", 2),
        _case(987654321, 2, 400, -1200, 400, "hold", 1),
        _case(123456789, 3, 40, 1000, -1000, "retreat", 0),
        _case(123456789, 3, 70, 0, None, "hold", 0),
    ]
    saved = deepcopy(records)
    report = wave_history.summarize(iter(records))
    assert saved == records
    encoded = json.dumps(report, allow_nan=False)
    assert "987654321" not in encoded and "123456789" not in encoded
    assert wave_history.summarize(reversed(records)) == report
    group = report["overall"]
    assert (group["selected"], group["scored"], group["unknown"]) == (5, 4, 1)
    assert group["actual"] == [0, 1, 3]
    assert group["reinforcement"] == {"own_observed": 5, "enemy_observed": 1}
    assert group["models"]["mechanism"]["micro_accuracy"] == 0.75
    assert group["models"]["mechanism"]["macro_accuracy"] == 0.5
    assert group["models"]["legacy"]["retreat_as_hold"] == 2
    assert group["paired"]["macro_accuracy_gain"] == 0
    assert group["paired"]["fixed"] == 3 and group["paired"]["broken"] == 1
    assert group["retreat_paired"]["hold_to_correct"] == 2
    assert group["retreat_paired"]["correct_to_hold"] == 1
    assert report["sides"]["dire"]["bands"]["ahead"]["models"]["mechanism"]["retreat_as_hold"] == 1
    assert report["phases"]["2"]["actual"] == [0, 1, 0]
    assert report["sides"]["radiant"]["phases"]["1"]["scored_matches"] == 1
    assert report["bands"]["near"]["scored"] == 0
    dist = group["distance"]
    assert (dist["closer"], dist["equal"], dist["farther"]) == (2, 1, 1)
    assert (dist["crossed"], dist["crossed_farther"]) == (3, 1)
    assert dist["mean_change"] == pytest.approx(-1300 / (4 * math.sqrt(2)))


def test_missing_legacy_keeps_meeting_for_distance_only():
    result = wave_history.summarize([_case(1, 2, 40, 0, 900, None, 1)])["overall"]
    assert result["scored"] == 0 and result["missing_legacy"] == 1
    assert result["missing_meeting"] == 0 and result["distance"]["observed"] == 1
    assert result["paired"]["macro_accuracy_gain"] is None


def test_last_valid_meeting_requires_confirmation_by_window_end():
    from test_whole_wave_review import unit

    def outcome(first_near):
        frames = original()
        for f in frames[52:]:
            gap = 480 if f["t"] >= first_near else 600
            f["creeps"][2:] = [
                unit("a0", 2, 4850, -5500),
                unit("b0", 3, 4850 + gap, -5500),
            ]
        before = first(frames)
        return (
            before,
            wave.grade_wave(before, frames, frames),
            wave_forecast.predict(before, frames[:41]),
        )

    last = outcome(88)
    assert last[1]["end"] == 89 and last[1]["meeting"]["t"] == 88
    assert wave_history.summarize([last])["overall"]["scored"] == 1
    unconfirmed = outcome(89)
    assert unconfirmed[1]["meeting"] is None
    assert wave_history.summarize([unconfirmed])["overall"]["unknown"] == 1
    last[1]["meeting"]["t"] = 89
    with pytest.raises(ValueError, match="follow-up time"):
        wave_history.summarize([last])


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ((1, "start"), 41),
        ((1, "meeting", "x"), 1000),
        ((1, "checks", 0, "verdict"), "unknown"),
        ((2, "features", "mechanism", "mechanism_enemy_progress"), 890),
        ((2, "features", "state", "state_front_progress"), float("nan")),
        ((2, "guesses", "meeting", "mechanism"), 0),
    ],
)
def test_invalid_history_rejected(path, value):
    row = _case(1, 2, 40, 1000, 0, "hold", 2)
    with pytest.raises(ValueError, match="duplicated"):
        wave_history.summarize([row, row])
    dest = row
    for key in path[:-1]:
        dest = dest[key]
    dest[path[-1]] = value
    with pytest.raises(ValueError):
        wave_history.summarize([row])
