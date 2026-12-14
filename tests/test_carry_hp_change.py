import json

import pytest

from dota_items.data import carry_hp_change as hp_change
from dota_items.data.carry_timing_models import FEATURE_GROUPS, FEATURES


def row(mid, hp, future, ranged=None, **features):
    return {
        "match_id": mid,
        "ranged": ranged,
        "features": {"hp_fraction": hp, **features},
        "labels": {"hp": future},
    }


def old(predictions):
    return [{"hp": {"v5": p}} for p in predictions]


def test_signed_leaf_medians_clipping_and_json_feature_only_predictions():
    games = {
        2: [row(2, None, 0.75), row(2, 0.5, None)],
        1: [
            row(1, 0.5, y, cooldown=v, enter_s="unreadable")
            for v, majority in ((None, 0.125), (0.0, 0.875))
            for y in [majority] * 48 + [0.5] * 16
        ],
    }
    frozen = hp_change.fit(games)
    assert frozen["trained"] == 128
    assert frozen["settings"] == {
        "criterion": "squared_error",
        "max_depth": 6,
        "min_samples_leaf": 64,
        "random_state": 0,
    }
    assert frozen["feature_names"] == list(FEATURES[: -len(FEATURE_GROUPS["v6"])])
    assert frozen["development_ids"] == [1, 2]
    assert hp_change.fit(dict(reversed(games.items()))) == frozen
    restored = json.loads(json.dumps(frozen, allow_nan=False))
    rows = [
        {"features": {"hp_fraction": x, "cooldown": v, "enter_s": "ignored"}}
        for x, v in [(0.5, None), (0.5, 0.0), (0.25, None), (0.75, 0.0), (None, None)]
    ]
    assert hp_change.predict(restored, rows) == [0.125, 0.875, 0, 1, None]
    assert hp_change.predict(restored, []) == []
    restored["tree"]["threshold"][0] += 1
    with pytest.raises(ValueError, match="changed"):
        hp_change.predict(restored, rows)


def test_no_support_and_input_errors():
    empty = hp_change.fit({1: [row(1, 0.25, None), row(1, None, 0.5)]})
    assert (empty["trained"], empty["tree"]) == (0, None)
    assert hp_change.predict(empty, [{"features": {"hp_fraction": 0.5}}]) == [None]
    with pytest.raises(ValueError, match="another game"):
        hp_change.fit({1: [row(2, 0.25, 0.5)]})
    with pytest.raises(ValueError, match="living"):
        hp_change.fit({1: [row(1, 0, 0.5)]})
    with pytest.raises(ValueError, match="finite number"):
        hp_change.fit({1: [row(1, 0.25, -0.125)]})


def test_common_coverage_diagnostic_low_hp_threshold_and_abs_error_wins():
    examples = [
        row(1, 0.25, 0, False),
        row(1, 0.5, 0.5, True),
        row(1, 0.125, None, True),
        row(1, 0.75, 0.5, None),
        row(1, None, 0.5, None),
        row(1, 0.2, 0.2, None),
    ]
    result = hp_change.summarize(
        examples, old([0.25, 0.5, 0.125, None, None, 0.2]), [0, 0.75, 0.125, 0.5, None, None]
    )
    overall = result["all"]
    assert (overall["rows"], overall["known"], overall["scorable"]) == (6, 5, 2)
    assert overall["coverage"] == pytest.approx(1 / 3)
    assert overall["wins"]["current"] == overall["wins"]["v5"] == {"win": 1, "tie": 0, "loss": 1}
    assert overall["models"]["hp_change"] == {"mae": 0.125, "bias": 0.125}
    assert result["melee"]["scorable"] == result["ranged"]["scorable"] == 1
    assert result["unknown"]["scorable"] == 0
    assert result["low_hp"]["rows"] == 3
    assert result["changed_hp"]["rows"] == 2
    assert result["changed_hp"]["scorable"] == 1
    assert result["unknown"]["models"]["hp_change"]["bias"] is None
    with pytest.raises(ValueError, match="single game"):
        hp_change.summarize(examples[:1] + [row(2, 0.5, 0.5)], old([0.5] * 2), [0.5] * 2)


def test_equal_game_macro_counts_and_signed_bias():
    first = hp_change.summarize([row(1, 0.5, 0)] * 8, old([0] * 8), [0] * 8)
    second = hp_change.summarize([row(2, 1, 1)], old([1]), [0])
    third = hp_change.summarize([row(3, 0.5, None)], old([None]), [None])
    overall = hp_change.macro({1: first, 2: second, 3: third})["all"]
    assert overall["models"]["hp_change"] == {"mae": 0.5, "bias": -0.5}
    assert overall["models"]["current"] == {"mae": 0.25, "bias": 0.25}
    assert overall["matches"] == 2
    assert overall["total_matches"] == 3
    assert overall["coverage"] == pytest.approx(0.9)
    assert overall["wins"]["current"] == {"win": 1, "tie": 0, "loss": 1}
    assert overall["wins"]["v5"] == {"win": 0, "tie": 1, "loss": 1}
    assert hp_change.macro({})["all"]["models"]["hp_change"]["mae"] is None


def test_full_depth_tree_inference_agrees_with_training_leaf_medians():
    # 64 uniformly spaced change values permit every level of a balanced depth-six tree.
    values = [i / 64 for i in range(64)]
    training = [row(1, 0.5, y, distance=i) for i, y in enumerate(values) for _ in range(64)]
    frozen = hp_change.fit({1: training})
    assert len(frozen["tree"]["feature"]) == 127
    candidates = [{"features": {"hp_fraction": 0.5, "distance": i}} for i in range(64)]
    assert hp_change.predict(frozen, candidates) == values
