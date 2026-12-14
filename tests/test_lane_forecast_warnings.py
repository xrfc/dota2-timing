"""Synthetic checks for adverse-event threshold fitting and warning scores."""

import json

import pytest

from dota_items.modeling.awareness.lane_forecast_warnings import alerts, threshold


def row(match=1, y=0, p=0.8):
    return {"match": match, "observed": y, "probability": p}


def test_training_uses_all_scored_games_and_largest_whole_prefix():
    rows = [row(m, 1, 0.1) for m in range(1, 11)]
    rows.extend([row(1, 0, 1), row(1, 1, 0.9), row(1, 0, 0.8)])
    assert threshold(rows) == 0.8
    assert threshold(reversed(rows)) == 0.8
    # Repeating rows in one game cannot buy additional false alarms.
    assert threshold(rows[1:] + [row(2, 1, 0.1)] * 100) == 0.8
    assert threshold(rows[2:]) == 1
    assert threshold([row(1, 0, 0)]) == 0


def test_no_tie_breaking_or_skipping_bad_groups():
    rows = [row(m, 1, 0.1) for m in range(1, 11)]
    rows.extend([row(1, 0, 1), row(1, 1, 1), row(2, 1, 1), row(2, 0, 0.5)])
    assert threshold(rows) is None
    assert threshold([*rows, row(2, 0, 1)] * 3) is None
    assert threshold([]) is None


def test_held_out_budget_may_fail_and_is_never_refitted():
    rows = [
        dict(row(1, 0, 0.7), threshold=0.7),
        dict(row(1, 1, 1), threshold=0.7),
        dict(row(1, 1, 1), threshold=0.7),
        dict(row(2, 0, 1), threshold=None),
        dict(row(2, 1, 1), threshold=None),
    ]
    r = alerts(rows)
    assert r == alerts(reversed(rows))
    assert r["events"] == 2 and r["alerts"] == 3
    assert (r["tp"], r["fp"], r["fn"], r["tn"]) == (1, 2, 1, 1)
    assert r["recall"] == 0.5 and r["precision"] == pytest.approx(1 / 3)
    assert r["false_alarms_per_match"] == 1
    assert r["budget_met"] is False
    assert r["ci95"]["recall"] == [0, 1]
    assert r["ci95"]["precision"] == pytest.approx([1 / 3, 1 / 3])
    assert r["ci95"]["false_alarms_per_match"] == [0, 2]
    assert r["valid_draws"]["recall"] == 2000
    assert 0 < r["valid_draws"]["precision"] < 2000
    json.dumps(r, allow_nan=False)


def test_budget_boundary_and_missing_events():
    rows = [dict(row(m, 1, int(m == 1)), threshold=1) for m in range(1, 11)]
    r = alerts(rows, draws=200)
    assert r["false_alarms_per_match"] == 0.1 and r["budget_met"]
    assert r["recall"] is None and r["precision"] == 0
    assert r["ci95"]["recall"] is None and r["valid_draws"]["recall"] == 0
    assert r["valid_draws"]["false_alarms_per_match"] == 200


def test_abstention_keeps_misses_and_games_in_denominator():
    r = alerts([dict(row(m), threshold=None) for m in (1, 2)])
    assert r["matches"] == r["rows"] == r["fn"] == 2
    assert r["alerts"] == 0 and r["budget_met"]
    assert r["precision"] is None and r["recall"] == 0
    assert r["ci95"]["precision"] is None and r["ci95"]["recall"] == [0, 0]
    r = alerts([])
    assert r["false_alarms_per_match"] is r["budget_met"] is None
    r = alerts([dict(row(), threshold=0)])
    assert r["precision"] == r["recall"] == 1
    assert all(ci is None for ci in r["ci95"].values())


@pytest.mark.parametrize(
    "change",
    [
        {"match": False},
        {"match": -1},
        {"observed": None},
        {"observed": 2},
        {"observed": True},
        {"probability": None},
        {"probability": False},
        {"probability": float("nan")},
        {"probability": -0.1},
    ],
)
def test_invalid_rows_never_silently_dropped(change):
    with pytest.raises(ValueError):
        threshold([row(), {**row(), **change}])
    with pytest.raises(ValueError):
        alerts([{**row(), **change, "threshold": None}])


def test_missing_cutoff_is_not_implicit_abstention():
    with pytest.raises(KeyError):
        alerts([row()])
    with pytest.raises(ValueError):
        alerts([dict(row(), threshold=1.1)])
    with pytest.raises(ValueError):
        alerts([], draws=0)
