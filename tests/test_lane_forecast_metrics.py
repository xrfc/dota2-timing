"""Paired scoring and game-level uncertainty on synthetic lane forecasts."""

import json
import math

import pytest

from dota_items.modeling.awareness.lane_forecast_metrics import compare, per_match


def row(match=1, y=1, base=0.25, new=0.75):
    return {
        "match": match,
        "fold": (match - 1) % 5,
        "observed": y,
        "baseline": [1 - base, base],
        "candidate": [1 - new, new],
    }


def test_equal_net_difference_can_hide_many_reversals():
    records = [row(), row(y=0), row(new=0.2), row(base=0.8), row(2)]
    result = compare(records, classes=2, event=0)
    assert result["paired"] == {"fixed": 2, "broken": 1, "both_correct": 1, "both_wrong": 1}
    assert result["gain"]["micro_accuracy"] == pytest.approx(1 / 5)
    assert result["gain"]["accuracy"] == pytest.approx(0.5)
    assert result["candidate"]["confusion"] == [[0, 1], [1, 3]]
    assert result["candidate"]["event"] == {
        "index": 0,
        "tp": 0,
        "fp": 1,
        "fn": 1,
        "tn": 3,
        "recall": 0,
        "precision": 0,
        "false_positive_rate": 0.25,
        "false_alarms_per_match": 0.5,
    }
    games = per_match(records, classes=2)
    assert [g["match"] for g in games] == [1, 2]
    assert games[0]["paired"]["broken"] == games[0]["paired"]["fixed"] == 1
    assert games[1]["brier_gain"] == pytest.approx(0.5)


def test_one_large_game_does_not_dominate_mean_or_bootstrap():
    records = [row()] * 299 + [row(2, y=0)]
    result = compare(records, classes=2)
    assert result == compare(records[::-1], classes=2)
    assert result["candidate"]["macro"]["accuracy"] == 0.5
    assert result["candidate"]["micro"]["accuracy"] == pytest.approx(299 / 300)
    assert result["candidate"]["macro"]["brier"] == pytest.approx(0.3125)
    assert result["gain"]["accuracy"] == result["gain"]["brier"] == 0
    # Sampling two games with replacement can select either one twice.
    assert result["ci95"] == {"accuracy": [-1, 1], "brier": [-0.5, 0.5]}
    calibration = result["candidate"]["calibration"]
    assert calibration["target"] == 1 and len(calibration["bins"]) == 5
    assert calibration["bins"][3]["observed"] == pytest.approx(0.5)
    assert calibration["bins"][3]["predicted"] == pytest.approx(0.75)
    assert calibration["ece"] == pytest.approx(0.25)
    assert calibration["micro_ece"] == pytest.approx(299 / 300 - 0.75)
    assert not any(result["gates"].values())


def test_binary_calibration_uses_event_and_includes_one_in_last_bin():
    records = [
        dict(row(i + 1), candidate=[p, 1 - p]) for i, p in enumerate((0, 0.2, 0.4, 0.6, 0.8, 1))
    ]
    result = compare(records, classes=2, event=0)
    cal = result["candidate"]["calibration"]
    assert cal["target"] == 0
    assert [c["rows"] for c in cal["bins"]] == [1, 1, 1, 1, 2]
    assert cal["bins"][-1]["predicted"] == pytest.approx(0.9)
    assert cal["ece"] == pytest.approx(0.5)
    assert result["candidate"]["event"]["recall"] is None
    assert result["baseline"]["event"]["precision"] == 0
    assert result["candidate"]["event"]["false_alarms_per_match"] == 0.5


def test_three_classes_tie_breaks_and_sum_of_squared_errors():
    records = [
        dict(row(), observed=2, baseline=[0, 0, 1], candidate=[0.4, 0.2, 0.4]),
        dict(row(2), observed=0, baseline=[0, 0, 1], candidate=[0.4, 0.2, 0.4]),
    ]
    r = compare(records, classes=3)
    assert r["candidate"]["confusion"] == [[1, 0, 0], [0, 0, 0], [1, 0, 0]]
    assert r["candidate"]["macro"]["brier"] == pytest.approx(0.56)
    assert r["baseline"]["macro"]["brier"] == 1
    assert r["candidate"]["event"] is None
    cal = r["candidate"]["calibration"]
    assert cal["target"] == "top_label"
    assert cal["ece"] == pytest.approx(0.1)
    assert cal["bins"][0]["observed"] is None
    assert r["gain"]["relative_brier"] == pytest.approx(0.44)


def test_empty_or_one_game_has_no_interval_and_cannot_pass():
    for records in ([], [row()] * 20):
        r = compare(records, classes=2, event=1)
        assert r["ci95"] == {"accuracy": None, "brier": None}
        assert len(r["folds"]) == 5
        assert not any(r["gates"].values())
        assert r["baseline"]["event"]["precision"] is None
        json.dumps(r, allow_nan=False)
    r = compare([], classes=3)
    assert r["candidate"]["calibration"]["ece"] is None
    assert r["baseline"]["macro"]["accuracy"] is None
    assert r["gain"]["relative_brier"] is None


@pytest.mark.parametrize("winning_folds,passes", [(3, False), (4, True), (5, True)])
def test_stable_improvements_across_folds_required(winning_folds, passes):
    records = [row(m, new=0.75 if (m - 1) % 5 < winning_folds else 0.25) for m in range(1, 51)]
    r = compare(records, classes=2, event=1)
    assert r["wins"] == {"accuracy": winning_folds, "brier": winning_folds}
    assert r["gates"] == {"accuracy": passes, "brier": passes}
    assert r["ci95"]["accuracy"][0] > 0


def test_zero_baseline_brier_and_missing_folds_do_not_pass():
    r = compare([row(m, base=1) for m in range(1, 11)], classes=2)
    assert r["gain"]["relative_brier"] is None
    assert not r["gates"]["brier"]
    r = compare([row(m) for m in range(1, 5)], classes=2)
    assert r["wins"] == {"accuracy": 4, "brier": 4}
    assert r["folds"][4]["accuracy_gain"] is None
    assert not any(r["gates"].values())


def test_probability_gate_independent_from_accuracy():
    records = [row(m, base=0.6, new=1 - math.sqrt(0.95) * 0.4) for m in range(1, 11)]
    result = compare(records, classes=2)
    assert result["gain"]["relative_brier"] == pytest.approx(0.05)
    assert result["gates"] == {"brier": True, "accuracy": False}


def test_clip_weighted_regression_blocks_classification_only():
    records = [row(m) for m in range(1, 51)] + [row(51, y=0)] * 100
    result = compare(records, classes=2)
    assert result["wins"]["accuracy"] == 5
    assert result["ci95"]["accuracy"][0] > 0.02
    assert result["gain"]["micro_accuracy"] < 0
    assert not result["gates"]["accuracy"]
    assert result["gates"]["brier"]


@pytest.mark.parametrize(
    "changes",
    [
        {"observed": None},
        {"observed": False},
        {"observed": -1},
        {"observed": 2},
        {"match": 0},
        {"match": True},
        {"fold": -1},
        {"fold": 5},
        {"fold": 0.0},
        {"candidate": None},
        {"candidate": [0, 0]},
        {"baseline": [0, 1, 0]},
        {"baseline": [-1, 2]},
        {"candidate": [0, float("nan")]},
        {"candidate": [False, 1]},
        {"candidate": [0, float("inf")]},
    ],
)
def test_unknown_observations_or_bad_predictions_never_change_the_denominator(changes):
    with pytest.raises(ValueError):
        compare([row(), {**row(2), **changes}], classes=2)


@pytest.mark.parametrize(
    "changes",
    [{"classes": 1}, {"classes": 2.0}, {"event": 2}, {"event": True}, {"draws": 0}, {"seed": -2}],
)
def test_invalid_parameters(changes):
    with pytest.raises(ValueError):
        compare([], **{"classes": 2, **changes})


def test_same_game_cannot_cross_folds():
    with pytest.raises(ValueError, match="multiple folds"):
        per_match([row(), dict(row(), fold=1)], classes=2)
