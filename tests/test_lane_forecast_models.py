"""Synthetic checks for the nested lane forecast ladder."""

import json

import numpy as np
import pytest

from dota_items.modeling.awareness import lane_forecast_models as models


def row(mid, i=0):
    team = 2 + i % 2
    return {
        "id": f"{100 - mid:03d}-{i:02d}",
        "match": mid,
        "t": 40 + 210 * (i // 2),
        "team": team,
        "observed": team - 2,
        "expected": (mid + i) % 2,
        "guesses": {"reach": 1, "motion": team - 2},
        "features": {
            "state": {"position": team * 100 + mid},
            "composition": {"ranged": i % 2},
            "history": {"delta": None if i == 0 else i},
            "hero": {"range": None},
            "mechanism": {"eta": 8 - i},
        },
    }


def test_partition_uses_sorted_roster_not_scored_rows():
    roster = [19, 3, 1, 5, 36, 21, 20]
    expected = {1: 0, 3: 1, 5: 2, 19: 3, 20: 4, 21: 0, 36: 1}
    assert models.partition(roster) == models.partition(roster[::-1]) == expected
    choices, predictions = models.predict_oof("farm", [row(m) for m in (36, 20, 5)], roster)
    assert [c["fold"] for c in choices] == [1, 2, 4]
    assert [(r["match"], r["fold"]) for r in predictions] == [(36, 1), (5, 2), (20, 4)]
    assert all(not c["thresholds"] for c in choices)


@pytest.mark.parametrize(
    "roster",
    [[1, 2, 3, 4], [1, 1, 2, 3, 4, 5], [1, 2, 3, 4, 0], [1, 2, 3, 4, True], [1, 2, 3, 4, 5.0]],
)
def test_invalid_roster(roster):
    with pytest.raises(ValueError):
        models.partition(roster)


def test_outer_labels_cannot_affect_same_fold_scores_inner_choices_or_warning_cutoffs():
    roster = list(range(1, 16))
    rows = [row(m, i) for m in roster for i in range(4)]
    held_out = {1, 6, 11}
    shifted = [{**r, "observed": 0} if r["match"] in held_out else r for r in rows]
    choices, forecasts = models.predict_oof("access", rows[::-1], roster)
    other_choices, other = models.predict_oof("access", shifted, roster[::-1])
    assert choices[0] == other_choices[0]
    # The shifted labels enter the training population of other folds only.
    assert choices[1]["train_counts"] != other_choices[1]["train_counts"]
    assert choices[0]["train_counts"] == [24, 24]
    assert choices[0]["train_matches"] == 12
    # The shrunk prior ties motion on accuracy but loses on probability quality.
    assert choices[0]["accuracy"] == "shrunk"
    assert choices[0]["brier"] == "motion"
    assert set(choices[0]["thresholds"]) == {"shrunk", "lr_mechanism"}
    assert all(p is not None for p in choices[0]["thresholds"].values())
    assert len(forecasts) == len(rows)
    assert [(p["fold"], p["id"]) for p in forecasts] == sorted(
        ((m - 1) % 5, row(m, i)["id"]) for m in roster for i in range(4)
    )
    for p, q in zip(forecasts, other, strict=True):
        assert p["id"] == q["id"]
        if p["match"] in held_out:
            assert p["fold"] == 0
            assert q["observed"] == 0
            assert p["thresholds"] == q["thresholds"] == choices[0]["thresholds"]
            assert p["scores"] == q["scores"]
            assert p["scores"]["simple_accuracy"] == p["scores"]["shrunk"]
            assert p["scores"]["simple_brier"] == p["scores"]["motion"]
    json.dumps((choices, forecasts), allow_nan=False)


def test_inner_scoring_breaks_ties_by_class_order_and_uses_task_brier_definition():
    assert models._score([0.5, 0.5], 0) == (1, 0.25)
    assert models._score([0.5, 0.5], 1) == (0, 0.25)
    assert models._score([0.5, 0, 0.5], 2) == (0, 0.5)


def test_simple_shrinks_only_same_team_and_200_second_band_to_training_frequency():
    train = [
        dict(row(1), observed=0, t=199),
        dict(row(2), observed=2, t=200),
        dict(row(3), observed=2, team=3, t=199),
        dict(row(4), observed=1, t=0),
    ]
    test = [dict(row(5), t=t, expected=2) for t in (199, 200, 400)]
    early, middle, late = models._simple("meeting", train, test, 3)
    assert early["fixed"] == [1, 0, 0] and early["legacy"] == [0, 0, 1]
    assert early["frequency"] == [0.25, 0.25, 0.5]
    assert early["shrunk"] == pytest.approx([6 / 22, 6 / 22, 10 / 22])
    assert middle["shrunk"] == pytest.approx([5 / 21, 5 / 21, 11 / 21])
    assert late["shrunk"] == late["frequency"]


def test_inner_selection_weights_matches_equally_despite_clip_imbalance():
    rows = [
        dict(row(mid), fold=mid - 1, observed=int(mid > 1), expected=0, guesses={})
        for mid in (1, 2, 3)
        for _ in range(20 if mid == 1 else 1)
    ]
    choice = models._choose("farm", rows, 2)
    assert choice["accuracy"] == "fixed"
    assert choice["inner_macro"]["fixed"]["accuracy"] == pytest.approx(2 / 3)
    assert choice["inner_macro"]["legacy"]["accuracy"] == pytest.approx(1 / 3)


def test_missing_columns_training_only_medians_and_cumulative_feature_blocks():
    train = [row(i) for i in (1, 2, 3)]
    test = [row(4), row(5)]
    for r, value in zip(train + test, [1, 9, None, 500, None], strict=True):
        r["features"]["state"] = {"unused": None, "value": value}
    test[1]["features"]["state"]["unused"] = 10
    x, z = models._matrix(train, test, 1)
    np.testing.assert_array_equal(x, [[1, 0], [9, 0], [5, 1]])
    np.testing.assert_array_equal(z, [[500, 0], [5, 1]])
    x2, z2 = models._matrix(train, test, 2)
    np.testing.assert_array_equal(x2[:, [0, 2]], x)
    np.testing.assert_array_equal(z2[:, [0, 2]], z)
    test[1]["features"]["state"]["unused"] = np.inf
    with pytest.raises(ValueError):
        models._matrix(train, test, 1)


def test_hinges_only_use_training_knots_and_never_duplicate_binary_columns():
    x = np.array([[0, 1], [0, 2], [1, 3], [1, 4]])
    z = np.array([[1, 25]])
    expanded, held_out = models._hinges(x, z)
    assert expanded.shape == (4, 5)
    np.testing.assert_allclose(held_out, [[1, 25, 23.25, 22.5, 21.75]])


def test_single_class_and_no_observed_features_keep_declared_class_order():
    train = [dict(row(m), observed=2) for m in (1, 2)]
    test = [row(3)]
    for _, predictions in models._learn(train, test, 3):
        assert predictions == [[0, 0, 1]]
    train[0]["observed"] = 0
    for r in train:
        for group in r["features"].values():
            for key in group:
                group[key] = None
    for _, predictions in models._learn(train, test, 3):
        assert predictions == [[0.5, 0, 0.5]]


def test_missing_middle_class_has_zero_mass_for_every_learned_method():
    rows = [dict(row(m, i), observed=2 * (i % 2)) for m in range(1, 6) for i in range(4)]
    _, forecasts = models.predict_oof("meeting", rows, list(range(1, 6)))
    methods = {f"lr_{block}" for block in models.BLOCKS}
    methods.update({"additive_hero", "tree_hero", "additive_mechanism", "tree_mechanism"})
    for p in forecasts:
        assert not p["thresholds"]
        for name in methods:
            values = p["scores"][name]
            assert len(values) == 3 and values[1] == 0 and sum(values) == pytest.approx(1)


def test_duplicate_decisions_and_too_few_scored_folds_rejected():
    roster = list(range(1, 11))
    with pytest.raises(ValueError):
        models.predict_oof("farm", [row(m) for m in (1, 2, 3, 1)], roster)
    with pytest.raises(ValueError):
        models.predict_oof("farm", [row(m) for m in (1, 2, 6, 7)], roster)


@pytest.mark.parametrize(
    "change",
    [
        {"match": 30},
        {"match": True},
        {"match": 1.0},
        {"team": 4},
        {"t": -1},
        {"t": 600},
        {"observed": None},
        {"expected": 2},
        {"guesses": {}},
        {"features": {**row(3)["features"], "history": {"extra": 2}}},
    ],
)
def test_bad_or_inconsistent_rows_rejected(change):
    rows = [row(1), row(2), {**row(3), **change}]
    with pytest.raises(ValueError):
        models.predict_oof("farm", rows, list(range(1, 6)))


@pytest.mark.parametrize(
    "reserved",
    [
        "fixed",
        "frequency",
        "legacy",
        "shrunk",
        "simple_brier",
        "simple_accuracy",
        "lr_state",
        "additive_hero",
        "tree_mechanism",
    ],
)
def test_guesses_cannot_shadow_registered_methods(reserved):
    rows = [dict(row(m), guesses={reserved: 0}) for m in range(1, 4)]
    with pytest.raises(ValueError):
        models.predict_oof("farm", rows, list(range(1, 6)))
