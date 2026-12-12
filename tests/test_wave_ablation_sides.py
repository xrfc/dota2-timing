"""Synthetic #94 packets for side-specific forecast comparisons."""

import json
import math

import pytest

from dota_items.modeling.awareness.wave_ablation_sides import NOMINAL, diagnose


def hot(value):
    return [int(i == value) for i in range(3)]


def sample(mid, team, y, *, t=40, distance=0, candidate=0, baseline=0, probability=None):
    return {
        "id": f"synthetic-{mid}-{team}-{t}",
        "match": mid,
        "team": team,
        "t": t,
        "fold": mid % 5,
        "state": {"state_side": team, "state_front_progress": NOMINAL[team] + distance},
        "observed": y,
        "reason": "no_joint_observation" if y is None else None,
        "scores": None
        if y is None
        else {
            "legacy": hot(1),
            "fixed": hot(0),
            "mechanism": hot(2),
            "lr_state": hot(candidate),
            "simple_accuracy": hot(baseline),
            "simple_brier": hot(baseline) if probability is None else probability,
        },
    }


@pytest.mark.parametrize("team,name,expected", [(2, "radiant", 80), (3, "dire", 856)])
def test_nominal_reference_orientation_and_closed_near_band(team, name, expected):
    anchors = [
        sample(123456789, team, y, t=40 + 30 * i, distance=offset)
        for i, (offset, y) in enumerate(
            [
                (-426, 1),
                (-425, 1),
                (425, 2),
                (426, 2),
                (427, 0),
                (428, 1),
                (500, None),
                (-450, None),
            ]
        )
    ]
    result = diagnose(anchors)
    side = result["sides"][name]
    assert side["nominal_progress"] == pytest.approx(expected / math.sqrt(2))
    assert (side["selected"], side["scored"], side["unknown"]) == (8, 6, 2)
    assert side["reasons"] == {"no_joint_observation": 2}
    assert side["actual"] == [1, 3, 2]
    bands = side["bands"]
    assert bands["near"]["direction"] is None and bands["near"]["actual"] == [0, 1, 1]
    assert bands["behind"]["unknown"] == bands["ahead"]["unknown"] == 1
    assert bands["behind"]["direction"] == {"toward": 1, "hold": 0, "away": 0}
    assert bands["ahead"]["direction"] == {"toward": 1, "hold": 1, "away": 1}
    assert sum(g["selected"] for g in bands.values()) == 8
    encoded = json.dumps(result, allow_nan=False)
    assert "synthetic" not in encoded and "123456789" not in encoded


def test_matrix_rows_are_truth_and_missing_class_recall_is_undefined():
    rows = [sample(1, 2, 1, candidate=2), sample(2, 2, 2, candidate=2), sample(3, 2, 1)]
    rows[2]["scores"]["lr_state"] = [0.5, 0.5, 0]
    result = diagnose(rows)["sides"]["radiant"]["models"]
    assert result["lr_state"]["confusion"] == [[0, 0, 0], [1, 0, 1], [0, 0, 1]]
    assert result["lr_state"]["recall"] == [None, 0, 1]
    assert result["lr_state"]["macro"]["accuracy"] == pytest.approx(1 / 3)
    assert result["simple_accuracy"]["recall"] == [None, 0, 0]
    assert result["legacy"]["recall"] == [None, 1, 0]


def test_side_contrast_has_its_own_denominator_and_two_distinct_comparators():
    rows = [
        sample(1, 2, 1, candidate=0, baseline=1, probability=hot(0)),
        sample(1, 3, 1, candidate=1, baseline=0, probability=hot(1)),
        sample(2, 2, 1, candidate=1, baseline=0),
        sample(2, 3, 1, candidate=0, baseline=1),
        sample(3, 2, 1, candidate=1, baseline=0),
        sample(3, 3, None),
    ]
    result = diagnose(rows)
    assert result["sides"]["radiant"]["scored_matches"] == 3
    assert result["sides"]["dire"]["scored_matches"] == 2
    paired = result["paired"]
    assert paired["matches"] == 2
    assert paired["accuracy"] == {
        "radiant_gain": 0,
        "dire_gain": 0,
        "dire_minus_radiant": 0,
        "ci95": [-2, 2],
    }
    assert paired["brier"] == {
        "radiant_gain": 1,
        "dire_gain": -1,
        "dire_minus_radiant": -2,
        "ci95": [-4, 0],
    }


def test_equal_game_weight_and_synchronized_resampling_preserve_common_effects():
    rows = []
    for team in (2, 3):
        rows.extend(sample(1, team, 0, t=t, candidate=0, baseline=2) for t in range(40, 551, 30))
        rows.append(sample(2, team, 2, candidate=0, baseline=2))
    result = diagnose(rows, draws=30, seed=123)
    assert result == diagnose(rows[::-1], draws=30, seed=123)
    for metric in ("accuracy", "brier"):
        interaction = result["paired"][metric]
        assert interaction["radiant_gain"] == interaction["dire_gain"] == 0
        assert interaction["ci95"] == [0, 0]


def test_insufficient_paired_support_is_explicit():
    rows = [sample(1, 2, 0), sample(1, 3, None), sample(2, 3, 1)]
    empty = diagnose(rows)["paired"]
    assert empty["matches"] == 0 and all(v is None for v in empty["accuracy"].values())
    one = diagnose(rows + [sample(2, 2, 0)])["paired"]
    assert one["matches"] == 1 and one["accuracy"]["ci95"] is None
    assert one["accuracy"]["dire_minus_radiant"] == 0
    assert diagnose([])["sides"]["dire"]["models"]["legacy"]["recall"] == [None] * 3


@pytest.mark.parametrize(
    "bad",
    [
        {"state": {"state_side": 2, "state_front_progress": math.inf}},
        {"state": {"state_side": 3, "state_front_progress": 0}},
        {"team": 4},
        {"match": True},
        {"scores": None},
        {"observed": None},
        {"reason": "no_joint_observation"},
        {"observed": None, "reason": "arbitrary text", "scores": None},
    ],
)
def test_reject_mismatched_views_or_invalid_projections(bad):
    with pytest.raises(ValueError):
        diagnose([{**sample(1, 2, 1), **bad}])


def test_reject_fold_drift_duplicate_anchor_and_malformed_probability():
    a, b = sample(1, 2, 0), sample(1, 3, 0)
    with pytest.raises(ValueError):
        diagnose([a, {**b, "fold": 0}])
    with pytest.raises(ValueError):
        diagnose([a, {**a, "id": "new"}])
    b["scores"]["legacy"] = [0.9, 0.5, 0]
    with pytest.raises(ValueError, match="probability"):
        diagnose([a, b])
    with pytest.raises(ValueError, match="bootstrap"):
        diagnose([a], draws=0)
