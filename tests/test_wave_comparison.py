"""A constant position rule is a diagnostic only. Never unseal or refit a game."""

from dataclasses import replace
from itertools import product
from math import nextafter

import pytest

from dota_items.data import wave_comparison as comparison
from dota_items.data.wave_comparison import BINARY, ToyAnchor, paired_rehearsal, scores
from dota_items.storage import json_bytes

EXAMPLE = ToyAnchor(1, "radiant", 40, -500, 3200, "hold", "push")


def test_all_small_confusion_matrices_have_the_correct_orientation():
    for tn, fp, fn, tp in product(range(4), repeat=4):
        stats = scores([[tn, fp], [fn, tp]], BINARY)
        c = stats["by_class"]["push"]
        n = tn + fp + fn + tp
        assert stats["scored"] == n and c["predicted"] == tp + fp and c["support"] == tp + fn
        assert c["precision"] == (tp / (tp + fp) if tp + fp else None)
        assert c["recall"] == (tp / (tp + fn) if tp + fn else None)
        assert c["f1"] == (2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None)
        assert stats["accuracy"] == ((tn + tp) / n if n else None)
        if tp + fn and tn + fp:
            assert stats["balanced_accuracy"] == pytest.approx(
                (tp / (tp + fn) + tn / (tn + fp)) / 2
            )
        else:
            assert stats["balanced_accuracy"] is None


@pytest.mark.parametrize(
    "bad",
    [
        [],
        [[1, 2]],
        [[], []],
        [[1, False], [2, 1]],
        [[1, -2], [2, 3]],
        [[0, 0], [1, 2.0]],
        [[1], [1, 2, 3]],
    ],
)
def test_no_partial_or_invalid_counts(bad):
    with pytest.raises(ValueError):
        scores(bad, BINARY)


def test_scoring_does_not_turn_missing_classes_into_zero_recall_or_false_precision():
    all_hold = scores([[0, 0, 0], [1, 0, 0], [2, 0, 0]])
    assert all_hold["by_class"]["hold"]["recall"] is None
    assert all_hold["by_class"]["push"]["precision"] is None
    assert all_hold["by_class"]["push"]["recall"] == 0
    blank = scores([[0, 0], [0, 0]], BINARY)
    assert blank["macro_f1"] is blank["accuracy"] is None


def test_position_and_progress_are_distinct_predecision_inputs():
    boundary = replace(EXAMPLE, offset=-425, own_progress=3250)
    assert boundary.guesses()["position"] is False
    assert boundary.guesses()["initial"] is False
    assert replace(boundary, offset=nextafter(-425, -500)).guesses()["position"] is True
    assert replace(boundary, own_progress=nextafter(3250, 4000)).guesses()["initial"] is True
    near = replace(boundary, offset=-400, own_progress=3356)
    assert not near.guesses()["position"] and near.guesses()["initial"]
    slow = replace(EXAMPLE, own_progress=900)
    assert slow.guesses()["position"] and not slow.guesses()["initial"]
    assert replace(EXAMPLE, own_progress=None).guesses()["initial"] is None
    assert replace(EXAMPLE, side="dire").guesses() == EXAMPLE.guesses()
    assert tuple(EXAMPLE.guesses()) == ("always_hold", "position", "initial", "legacy", "mechanism")
    before = json_bytes(EXAMPLE.guesses())
    for outcome in ({}, {EXAMPLE.key: None}, {EXAMPLE.key: "hold"}, {EXAMPLE.key: "push"}):
        paired_rehearsal((EXAMPLE,), outcome)
        assert before == json_bytes(EXAMPLE.guesses())


def test_match_equal_weighting_pairs_and_unknowns_use_separate_denominators():
    # One game has three correct alerts, another has one false alarm.
    anchors = tuple(replace(EXAMPLE, second=t) for t in (40, 70, 100))
    a = replace(EXAMPLE, match=2, mechanism="hold")
    b = replace(EXAMPLE, match=3)
    c = replace(EXAMPLE, match=4, own_progress=None)
    d = replace(EXAMPLE, match=5, legacy=None)
    whole = anchors + (a, b, c, d)
    outcomes = {r.key: "push" for r in anchors}
    outcomes.update({a.key: "retreat", c.key: "hold", d.key: "push"})
    data = paired_rehearsal(whole, outcomes)
    assert data == paired_rehearsal(whole[::-1], dict(reversed(list(outcomes.items()))))
    assert (data["selected"], data["scored"], data["matches"], data["labels_missing"]) == (
        7,
        4,
        2,
        1,
    )
    assert all(m["push_only"]["scored"] == 4 for m in data["methods"].values())
    assert data["methods"]["initial"]["missing_prediction"] == 1
    assert data["methods"]["legacy"]["missing_prediction"] == 1
    p = data["methods"]["position"]
    assert p["alerts_without_label"] == 1 and p["missing_prediction"] == 0
    assert p["push_only"]["accuracy"] == 0.75 and p["equal_match_accuracy"] == 0.5
    assert data["methods"]["always_hold"]["broken_vs_position"] == 3
    assert data["methods"]["mechanism"]["fixed_vs_position"] == 1
    assert data["methods"]["mechanism"]["equal_match_accuracy"] == 1


@pytest.mark.parametrize(
    "changes",
    [
        dict(match=True),
        dict(match=0),
        dict(side="both"),
        dict(second=40.0),
        dict(second=551),
        dict(offset=False),
        dict(offset=float("inf")),
        dict(own_progress=float("nan")),
        dict(own_progress=849),
        dict(legacy=""),
        dict(mechanism=1),
    ],
)
def test_validate_synthetic_inputs(changes):
    with pytest.raises(ValueError):
        replace(EXAMPLE, **changes)


def test_missing_truth_does_not_remove_the_anchor_or_expose_a_score():
    for anchors in ((), (EXAMPLE,)):
        r = paired_rehearsal(anchors, {})
        assert r["labels_missing"] == r["selected"] == len(anchors)
        assert all(m["equal_match_accuracy"] is None for m in r["methods"].values())
    for anchors, outcomes in (
        ((EXAMPLE, EXAMPLE), {}),
        ((EXAMPLE,), {(True, "radiant", 40): "push"}),
        ((EXAMPLE,), {(2, "radiant", 40): "hold"}),
        ((EXAMPLE,), {EXAMPLE.key: "unknown"}),
        ([EXAMPLE], {}),
        ((None,), {}),
    ):
        with pytest.raises(ValueError):
            paired_rehearsal(anchors, outcomes)


def test_ternary_and_binary_measures_are_not_interchangeable():
    # All defensive movements confused with holds. No error in the push/no-push task.
    tri = scores([[3, 0, 0], [0, 2, 0], [1, 0, 0]])
    assert tri["accuracy"] == 5 / 6
    assert tri["balanced_accuracy"] == pytest.approx(2 / 3)
    assert tri["by_class"]["retreat"]["recall"] == 0
    assert scores([[4, 0], [0, 2]], comparison.BINARY)["accuracy"] == 1
