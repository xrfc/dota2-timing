import copy

import pytest

from dota_items.data.carry_cumulative import HORIZONS, macro, project, summarize


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ([0.125, 0.25, 1.0], (0.125, 0.25, 1.0)),
        ([0.75, 0.25, 1.0], (0.5, 0.5, 1.0)),
        ([0, 0.75, 0.25], (0, 0.5, 0.5)),
        ([1, 0, 0], (1 / 3, 1 / 3, 1 / 3)),
        ([0.25, 1, 0], (0.25, 0.5, 0.5)),
        ([0.875, 0.75, 0.125], (7 / 12, 7 / 12, 7 / 12)),
        ([0.9, None, 0.1], (0.9, None, 0.1)),
    ],
)
def test_exact_pava_and_input_preservation(raw, expected):
    before = list(raw)
    assert project(raw) == expected
    assert raw == before
    assert project(project(raw)) == expected


def make_game(mid, rows):
    inputs, estimates = [], []
    for form, labels, probs in rows:
        inputs.append(
            {"match_id": mid, "ranged": form, "labels": dict(zip(HORIZONS, labels, strict=True))}
        )
        estimates.append({h: {"v6": p} for h, p in zip(HORIZONS, probs, strict=True)})
    return inputs, estimates


def test_projection_is_label_free_and_partial_rows_do_not_change_denominator():
    rows, pred = make_game(
        1,
        [
            (True, (0, 0, 1), (0.75, 0.25, 1)),
            (False, (1, None, 1), (0.2, None, 0.8)),
            (None, (None, 0, 1), (0.2, 0.2, 0.6)),
        ],
    )
    before = copy.deepcopy(pred)
    s = summarize(rows, pred)
    all_rows = s["all"]
    assert all_rows["rows"] == 3 and all_rows["complete"] == 2 and all_rows["missing"] == 1
    assert (
        all_rows["inversions"] == all_rows["changed"] == 1 and all_rows["projected_inversions"] == 0
    )
    assert all_rows["adjacent_inversions"] == [1, 0]
    assert s["ranged"]["changed"] == 1 and s["melee"]["missing"] == 1 and s["unknown"]["rows"] == 1
    h9 = all_rows["horizons"]["lh9"]
    assert (h9["known_labels"], h9["raw_scorable"], h9["scored"]) == (2, 2, 1)
    assert h9["raw"]["brier"] == 0.75**2 and h9["projected"]["brier"] == 0.5**2
    h15 = all_rows["horizons"]["lh15"]
    assert h15["raw"]["ece"] == pytest.approx((0.25 + 0.2) / 2)
    assert h15["projected"]["ece"] == pytest.approx((0.5 + 0.2) / 2)
    joint = all_rows["joint"]
    assert joint["scored"] == 1 and joint["raw"]["brier"] == pytest.approx((0.75**2 + 0.25**2) / 3)
    assert joint["projected"]["brier"] == pytest.approx(0.5 / 3)
    assert pred == before


def test_match_equal_scores_match_wins_and_unknown_coverage():
    first = summarize(*make_game(10, [(True, (0, 0, 1), (0.8, 0.2, 1))]))
    second = summarize(*make_game(20, [(False, (1, 1, 1), (0.25, 0.5, 0.75))] * 10))
    third = summarize(*make_game(30, [(None, (None, None, None), (None, None, None))]))
    m = macro({10: first, 20: second, 30: third})
    score = m["all"]["joint"]["brier"]
    assert score["matches"] == 2 and score["wins"] == 1 and score["ties"] == 1
    assert score["raw"] == pytest.approx(
        (first["all"]["joint"]["raw"]["brier"] + second["all"]["joint"]["raw"]["brier"]) / 2
    )
    assert m["all"]["rows"] == 12 and m["all"]["joint"]["scored"] == 11
    assert m["all"]["horizons"]["lh9"]["brier"]["wins"] == 1
    assert m["unknown"]["horizons"]["lh15"]["ece"]["raw"] is None


def test_invalid_probability_alignment_labels_and_match_mixing():
    for bad in ((0, 1), (0, float("nan"), None), (None, None, 1.1)):
        with pytest.raises(ValueError):
            project(bad)
    rows, pred = make_game(4, [(True, (0, 0, 1), (0.1, 0.2, 0.25))])
    with pytest.raises(ValueError):
        summarize(rows, [])
    with pytest.raises(ValueError):
        summarize(rows + [dict(rows[0], match_id=5)], pred * 2)
    with pytest.raises(ValueError):
        summarize([dict(rows[0], labels=dict.fromkeys(HORIZONS, 2))], pred)
