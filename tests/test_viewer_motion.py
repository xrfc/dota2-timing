import pytest

from dota_items.data.viewer_motion import compare_motion


def _inputs(cells, times=None):
    cells = [(148, 148), *cells]
    samples = [
        {
            "packet_ordinal": 10 + i,
            "tick": 20 + 2 * i,
            "game_time": times[i] if times else i * 0.2,
            "raw": {"m_nGridX": x, "m_nGridY": y, "m_nRadius": 150},
        }
        for i, (x, y) in enumerate(cells)
    ]
    segment = {"segment_id": 13, "viewer_type_raw": 2, "sample_ids": list(range(len(samples)))}
    lifecycle = dict(
        schema="viewer-protocol-lifecycle/1",
        match_id=14,
        patch="7.42",
        game_build=6993,
        omniscient=True,
        training_allowed=False,
        action_review_allowed=False,
        coordinate_units_verified=False,
        source_identity_verified=False,
        effective_vision_certified=False,
        capture_horizon={"packet_ordinal": 20, "tick": 40},
        segments=[segment],
        samples=samples,
    )
    row = dict(
        handle=0,
        packet_ordinal=10,
        tick=20,
        inner_ordinal=1,
        x=0,
        y=0,
        vx=16,
        vy=0,
        ax=None,
        ay=None,
        distance=1024,
        fow_radius=200,
        unkeyed_destroy_while_open=False,
        close={"reason": "capture_end", "packet_ordinal": 20, "tick": 40, "inner_ordinal": None},
    )
    return lifecycle, row


@pytest.mark.parametrize(
    ("axis", "expected"),
    [((1, 0), "forward"), ((-1, 0), "reverse"), ((0, 1), "left"), ((0, -1), "right")],
)
def test_axis_controls_use_same_seed_and_thresholds(axis, expected):
    dx, dy = axis
    d, row = _inputs([(148 + dx, 148 + dy), (148 + 2 * dx, 148 + 2 * dy)])
    out = compare_motion(d, [row])
    assert out["seed_counts"] == dict(no_candidate=0, single_candidate=1, multiple_candidates=0)
    assert out["candidate_followup_counts"]["multiple_cell_changes"] == 1
    assert out["candidate_direction_counts"] == {
        k: int(k == expected) for k in ("forward", "reverse", "left", "right")
    }
    candidate = out["rows"][0]["candidates"][0]
    assert candidate["radius_raw_at_seed"] != row["fow_radius"] and candidate["segment_start"]
    assert all(
        out[k] is False
        for k in (
            "action_review_allowed",
            "training_allowed",
            "coordinate_units_verified",
            "source_identity_verified",
            "effective_vision_certified",
            "radius_units_verified",
        )
    )


@pytest.mark.parametrize(
    "cells,group",
    [
        ([], "no_later_sample"),
        ([(148, 148)], "same_cell_only"),
        ([(151, 148)], "one_cell_change"),
        ([(149, 148), (148, 148), (151, 148)], "multiple_cell_changes"),
        ([(149, 150), (151, 148)], "multiple_cell_changes"),
    ],
)
def test_missing_still_single_changing_and_reversal_or_cross_track(cells, group):
    d, row = _inputs(cells)
    result = compare_motion(d, [row])
    assert result["candidate_followup_counts"][group] == 1
    assert not any(result["candidate_direction_counts"].values())


def test_continuation_seed_and_duplicate_candidates_are_explicit():
    d, row = _inputs([(149, 148), (150, 148), (151, 148)])
    d["segments"].append({"segment_id": 99, "viewer_type_raw": 2, "sample_ids": [1, 2, 3]})
    row.update(x=64, packet_ordinal=11, tick=22)
    out = compare_motion(d, [row])
    assert out["seed_counts"]["multiple_candidates"] == 1
    candidates = out["rows"][0]["candidates"]
    assert [c["segment_start"] for c in candidates] == [False, True]
    assert all(c["direction_matches"]["forward"] for c in candidates)


def test_prior_cell_and_new_segment_are_never_carried_forward():
    d, row = _inputs([(149, 148), (150, 148)])
    row.update(packet_ordinal=11, tick=22)
    assert compare_motion(d, [row])["seed_counts"]["no_candidate"] == 1
    row.update(packet_ordinal=10, tick=20)
    d["segments"][0]["sample_ids"] = [0]
    d["segments"].append({"segment_id": 14, "viewer_type_raw": 42, "sample_ids": [1, 2]})
    assert compare_motion(d, [row])["candidate_followup_counts"]["no_later_sample"] == 1


@pytest.mark.parametrize("reason", ["destroy", "handle_reuse"])
def test_close_packet_excluded_including_creation_packet(reason):
    d, row = _inputs([(149, 148), (150, 148)])
    row.update(close=dict(reason=reason, packet_ordinal=12, tick=24, inner_ordinal=1))
    assert compare_motion(d, [row])["candidate_followup_counts"]["one_cell_change"] == 1
    row.update(close=dict(reason=reason, packet_ordinal=10, tick=20, inner_ordinal=2))
    assert compare_motion(d, [row])["eligibility_counts"] == {"closed_in_creation_packet": 1}


def test_capture_end_inclusive_but_clip_time_distance_and_pause():
    d, row = _inputs([(149, 148), (150, 148)], [0, 0.1, 1])
    d["capture_horizon"] = {"tick": 24, "packet_ordinal": 12}
    row["close"].update(tick=24, packet_ordinal=12)
    assert compare_motion(d, [row])["candidate_direction_counts"]["forward"] == 1
    d["samples"][1]["game_time"] = 0
    assert compare_motion(d, [row])["candidate_followup_counts"]["one_cell_change"] == 1
    d["samples"][2]["game_time"] = 1.01
    assert compare_motion(d, [row])["candidate_followup_counts"]["no_later_sample"] == 1
    d["samples"][1]["game_time"] = 0.1
    row["distance"] = 63.99
    assert compare_motion(d, [row])["candidate_followup_counts"]["no_later_sample"] == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"handle": None},
        {"unkeyed_destroy_while_open": True},
        {"x": None},
        {"vx": 0},
        {"ax": 2},
        {"distance": None},
        {"distance": 0},
        {"fow_radius": 0},
    ],
)
def test_ineligible_evidence_never_enters_comparison(overrides):
    d, row = _inputs([])
    row.update(overrides)
    out = compare_motion(d, [row])
    assert out["rows"][0]["eligibility"] != "eligible"
    assert not out["rows"][0]["candidates"]
    assert sum(out["seed_counts"].values()) == 0


def test_bad_closure_order_number_and_open_evidence_fail():
    d, row = _inputs([])
    with pytest.raises(ValueError, match="order"):
        compare_motion(d, [row, row])
    row["close"]["tick"] -= 1
    with pytest.raises(ValueError, match="Right censor"):
        compare_motion(d, [row])
    row["close"]["tick"] += 1
    row["x"] = float("nan")
    with pytest.raises(ValueError, match="numeric"):
        compare_motion(d, [row])
    d["training_allowed"] = True
    with pytest.raises(ValueError, match="closed"):
        compare_motion(d, [])
