"""Original control dimensions, visibility assumptions, and stored shift precision."""

import json
import math
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import pytest
from test_wave_stops import scene
from test_whole_wave_review import first, original

from dota_items.data import whole_wave_review as wave
from dota_items.data.wave import forecast as wave_forecast
from dota_items.data.wave import history as wave_history
from dota_items.workflow import wave_geometry as flow


@pytest.mark.parametrize(("magnitude", "outside"), [(601.04, False), (601.05, True)])
@pytest.mark.parametrize(("sign", "direction"), [(1, "push"), (-1, "retreat")])
def test_both_directions_can_display_the_same_shift_at_the_cutoff(
    sign, direction, magnitude, outside
):
    frames = original()
    frames[40]["creeps"].append(dict(frames[30]["creeps"][2], x=-398))
    for t in (60, 61):
        for u in frames[t]["creeps"][2:]:
            u["x"] += sign * magnitude - 5
    before = first(frames)
    prediction = wave_forecast.predict(before, frames[:41])
    after = wave.grade_wave(before, frames, frames)
    assert after["meeting"]["shift"] == sign * 425.0
    assert after["action"]["key"] == (direction if outside else "hold")
    item = before, after, prediction
    stored = deepcopy(item)
    report = wave_history.summarize_thresholds(iter([item]))
    assert item == stored
    assert report["display"] == {
        "observed": 1,
        "rounds_to_integer_edge": 1,
        "different_if_integer": int(outside),
        "different_if_tenths": int(outside),
    }
    assert report["by_front"]["ahead"]["max_paired_margin"] is None
    after["meeting"]["shift"] += 0.1
    with pytest.raises(ValueError, match="Published shift"):
        wave_history.summarize_thresholds([item])


@pytest.mark.parametrize(("offset", "band"), [(-100, "behind"), (555, "near"), (1255, "ahead")])
def test_pair_the_visible_progress_with_its_own_front(offset, band):
    item = scene(offset, 99)
    group = wave_history.summarize_thresholds([item])["by_front"][band]
    # Both staging areas average to 80 in x+y. The front starts at -475 + offset.
    required = 3250 + 2 * (425 * math.sqrt(2) + offset - 555)
    assert group["min_required"] == pytest.approx(required)
    assert group["max_progress"] == 3250
    assert group["max_paired_margin"] == pytest.approx(3250 - required)
    assert group["observed_push"] == 1
    assert group["observed_push_above_required"] == int(required < 3250)
    # The behind example passes the necessary condition, then falls short after waits.
    assert group["correct_push"] == 0


def test_unobserved_meeting_does_not_become_hold():
    before, after, prediction = scene(555, 99)
    after["meeting"] = None
    after["checks"][0] = wave._check(before["claims"][0], None, "")
    report = wave_history.summarize_thresholds([(before, after, prediction)])
    assert report["display"]["observed"] == 0
    assert report["by_front"]["near"]["unknown"] == 1
    assert report["by_front"]["near"]["selected"] == 1


@pytest.mark.parametrize("side", ["own", "enemy"])
def test_fixed_enemy_advance_is_specific_to_this_observation_pattern(side):
    item = scene(555, 99)
    m = item[2]["features"]["mechanism"]
    m["mechanism_" + side + "_tracked"] = int(side == "enemy")
    m["mechanism_" + side + "_progress"] = 3250 if side == "enemy" else None
    with pytest.raises(ValueError, match="only the allied"):
        wave_history.summarize_thresholds([item])


def test_modified_stop_report_cannot_support_a_new_summary(monkeypatch):
    monkeypatch.setattr(flow, "_replay", lambda workers: ({}, [scene(555, 99)]))
    monkeypatch.setattr(flow, "_verified_history", lambda report: {})
    monkeypatch.setattr(flow, "verify", lambda *a: {"sha256": "0" * 64})
    monkeypatch.setattr(wave_history, "summarize_thresholds", lambda _: pytest.fail("unverified"))
    with pytest.raises(ValueError, match="Original stop"):
        flow.thresholds()


def test_unmixed_public_summary_retains_unscored_anchors():
    reports = Path(__file__).resolve().parents[1] / "docs/acceptance"
    result = json.loads((reports / "wave-thresholds-003.json").read_bytes())
    old = (reports / "wave-stops-003.json").read_bytes()
    assert result["stops_sha256"] == sha256(old).hexdigest()
    assert result["real_fits"] == 0 and result["matches"] == 140
    bands = list(result["by_front"].values())

    def total(name):
        return sum(group[name] for group in bands)

    assert total("selected") == 2727
    assert total("selected") - total("unknown") == result["display"]["observed"] == 2268
    assert total("observed_push") == 645
    assert total("observed_push_above_required") == 106
    assert total("correct_push") == 85
    for key in ["near", "ahead"]:
        assert result["by_front"][key]["max_paired_margin"] <= 0
