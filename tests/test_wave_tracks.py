"""Trajectory diagnostics are restricted to the future-facing audit pass."""

import math

import pytest

from dota_items.data import wave_tracks as tracks
from dota_items.data import whole_wave_review as wave


def _views():
    views = {}
    for owner in (2, 3):
        x, y = wave.ORIGINS[owner, "bot"]
        sign = 1 if owner == 2 else -1
        views[owner] = [
            {
                "t": t,
                "creeps": [
                    {
                        "team": owner,
                        "id": str(owner),
                        "x": x + sign * (10 + 325 * min(t, 10)),
                        "y": y + sign * 325 * max(t - 10, 0),
                    }
                ],
            }
            for t in range(13)
        ]
    return views


def _case():
    return {
        "start": 10,
        "team": 2,
        "cohorts": {"launch": 0, "lane": "bot", "own": {"2": 4}, "enemy": {"3": 4}},
        "meeting": {"t": 12, "own_id": "2", "enemy_id": "3"},
    }


def test_bend_in_lane_keeps_axis_and_physical_units_separate():
    pair = list(tracks.trajectories(_views(), [_case()]))
    for side in pair:
        assert side["early"]["axis_minus_march"] == pytest.approx(10)
        assert side["path"]["sampled_length"] == pytest.approx(3900)
        assert side["path"]["projected"] == pytest.approx(3900 / math.sqrt(2))
    groups = tracks.summarize(pair)
    assert groups["bot"]["own"]["tracked_members"] == 1
    assert groups["bot"]["enemy"]["median_projection_fraction"] == pytest.approx(1 / math.sqrt(2))
    assert groups["top"]["own"]["mae_10s_axis"] is None


@pytest.mark.parametrize("missing", [0, 4, 10, 11, 12])
def test_no_interpolation_and_no_borrowing_an_opposing_view(missing):
    views = _views()
    elsewhere = views[2][missing]["creeps"].pop()
    views[3][missing]["creeps"].append(elsewhere)
    pair = list(tracks.trajectories(views, [_case()]))
    assert pair[0]["path"] is None
    assert (pair[0]["early"] is None) == (missing <= 10)
    assert pair[1]["path"] is not None
    stats = tracks.summarize(pair)["bot"]["own"]
    assert stats["meetings"] == 1 and stats["tracked_to_meeting"] == 0
    assert stats["median_sampled_length"] is None


def test_reject_wrong_cohort_duplicates_and_nonfinite_positions():
    case = _case()
    case["meeting"]["own_id"] = "another"
    with pytest.raises(ValueError, match="different wave"):
        list(tracks.trajectories(_views(), [case]))
    views = _views()
    views[2][0]["creeps"] *= 2
    with pytest.raises(ValueError, match="Repeated"):
        list(tracks.trajectories(views, [_case()]))
    views = _views()
    views[2][3]["creeps"][0]["x"] = math.nan
    with pytest.raises(ValueError, match="finite"):
        list(tracks.trajectories(views, [_case()]))


def test_missing_meeting_does_not_drop_the_launch():
    case = _case()
    case["meeting"] = None
    pair = list(tracks.trajectories(_views(), [case]))
    assert tracks.summarize(pair)["bot"]["own"]["tracked_at_anchor"] == 1
    assert not any(t["observed"] for t in pair)
    with pytest.raises(ValueError, match="Unequal"):
        tracks.summarize(pair[:1])


def test_direct_trajectory_stream_and_interleaved_lanes_are_counted_once():
    pair = list(tracks.trajectories(_views(), [_case()]))
    result = tracks.summarize(tracks.trajectories(_views(), [_case()]))
    assert result == tracks.summarize(pair)
    assert result["bot"]["own"]["selected"] == result["bot"]["enemy"]["tracked_to_meeting"] == 1
    both = [*pair, *pair, *(dict(r, lane="top") for r in pair)]
    merged = tracks.summarize(reversed(both))
    assert merged == tracks.summarize(both)
    assert merged["bot"]["own"]["selected"] == 2
    assert merged["top"] == result["bot"]
    assert tracks.summarize(iter([]))["top"]["own"]["selected"] == 0
    with pytest.raises(ValueError, match="Unequal"):
        tracks.summarize(iter(both[:-1]))


@pytest.mark.parametrize("fault", [{"lane": "mid"}, {"group": "both"}])
def test_unrecognized_track_dimensions_cannot_disappear(fault):
    with pytest.raises(ValueError, match="Unknown lane or cohort group"):
        tracks.summarize(dict(r, **fault) for r in tracks.trajectories(_views(), [_case()]))
