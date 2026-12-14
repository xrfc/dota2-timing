import pytest

from dota_items.data.carry_reliability import HORIZONS, macro, summarize


def row(mid, form, y):
    return {
        "match_id": mid,
        "ranged": form,
        "labels": dict.fromkeys(HORIZONS, y),
        "reasons": dict.fromkeys(HORIZONS, "credit_gap" if y is None else "confirmed"),
    }


def test_paired_bins_movement_upper_bounds_missingness_and_fixed_high_group():
    data = summarize(
        [row(1, True, y) for y in (1, None, 0, 0, 1)],
        [(0.8,) * 3, (1,) * 3, (0.8,) * 3, (0.4,) * 3, (None,) * 3],
        [(0.6,) * 3, (0.75,) * 3, (None,) * 3, (0.8,) * 3, (0.2,) * 3],
    )
    h = data["all"]["horizons"]["lh15"]
    assert (h["rows"], h["common"], h["scored"], h["missing_before"], h["missing_after"]) == (
        5,
        3,
        2,
        1,
        1,
    )
    assert h["scores"]["before"]["brier"] == pytest.approx((0.2**2 + 0.4**2) / 2)
    assert h["scores"]["before"]["ece"] == pytest.approx(0.3)
    assert h["scores"]["after"]["ece"] == pytest.approx(0.6)
    b = h["bins"]["before"][4]
    a = h["bins"]["after"][3]
    assert b["rows"] == a["rows"] == 2
    assert b["mean_probability"] == 0.9 and a["mean_probability"] == pytest.approx(0.675)
    assert b["mean_probability_known"] == 0.8 and b["observed_frequency"] == 1
    assert a["frequency_bounds"] == b["frequency_bounds"] == [0.5, 1]
    assert a["unknown_reasons"] == {"credit_gap": 1}
    high = h["high"]
    assert (high["rows"], high["common"], high["scored"], high["known"], high["positive"]) == (
        3,
        2,
        1,
        2,
        1,
    )
    assert high["unscored_reasons"] == {"missing_after": 1, "label:credit_gap": 1}
    assert high["scores"]["before"]["absolute_bias"] == pytest.approx(0.2)
    assert high["scores"]["after"]["absolute_bias"] == pytest.approx(0.4)
    assert h["bins"]["before"][3]["frequency_bounds"] is None


def test_macro_uses_matches_for_loss_rows_for_bins_and_keeps_empty_high():
    first = summarize([row(9, True, 0)], [(0.8, 0.7, 0.9)], [(0.5, 0.6, 0.7)])
    second = summarize([row(12, False, 1)] * 10, [(0.8,) * 3] * 10, [(0.7,) * 3] * 10)
    third = summarize([row(25, None, None)], [(0.2,) * 3], [(None, None, 0.5)])
    all_matches = macro({9: first, 12: second, 25: third})
    s = all_matches["all"]
    assert (s["rows"], s["inversions_before"], s["inversions_after"], s["complete_after"]) == (
        12,
        1,
        0,
        11,
    )
    high = s["horizons"]["lh9"]["high"]
    assert high["matches_scored"] == 2 and high["rows"] == 11
    bias = high["scores"]["absolute_bias"]
    assert bias["before"] == pytest.approx(0.5) and bias["after"] == pytest.approx(0.4)
    assert bias["wins"] == bias["losses"] == 1
    pooled = s["horizons"]["lh9"]["bins"]["after"][3]
    assert pooled["observed_frequency"] == 1 and pooled["known"] == 10
    assert pooled["mean_probability"] == pytest.approx(0.7)
    empty = all_matches["unknown"]["horizons"]["lh9"]["high"]
    assert empty["rows"] == 0 and empty["scores"]["absolute_bias"]["gain"] is None


def test_absolute_bias_uses_mean_residual_and_partial_triples_score_by_horizon():
    s = summarize(
        [row(3, None, 0), row(3, None, 1)],
        [(None, 0.8, 0.9), (0.9, 0.8, None)],
        [(0.95, 0.8, 1), (0.9, 0.8, 1)],
    )
    h = s["unknown"]["horizons"]["lh15"]["high"]
    assert h["scores"]["before"]["absolute_bias"] == pytest.approx(0.3)
    assert h["scores"]["before"]["brier"] == pytest.approx(0.34)
    assert s["unknown"]["horizons"]["lh9"]["scored"] == 1
    assert s["unknown"]["complete_before"] == 0 and s["unknown"]["complete_after"] == 2


def test_reject_misalignment_invalid_predictions_and_mixed_matches():
    a = row(1, False, 0)
    with pytest.raises(ValueError):
        summarize([a], [], [])
    with pytest.raises(ValueError):
        summarize([a], [(0.1, float("nan"), 1)], [(1,) * 3])
    with pytest.raises(ValueError):
        summarize([a, row(2, True, 1)], [(0.1,) * 3] * 2, [(1,) * 3] * 2)
