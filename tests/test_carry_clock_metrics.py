"""Paired clocks, common denominators and admission thresholds, all synthetic."""

from copy import deepcopy

import pytest

from dota_items.data import carry_clock_metrics as metrics
from dota_items.workflow.carry_clock import protocol


def shot(lid=1, **kwargs):
    return {
        "launch_id": lid,
        "status": "scored",
        "group": "isolated",
        "carry": True,
        "direct": False,
        "competition": "no_competition",
        "damage_competition": False,
        "other_hero_launch": False,
        "other_hero_damage": False,
        "predicted_s": 0.4,
        "launch_raw": 100,
        "launch_previous": 98,
        "launch_wire": 99,
        "damage_previous": 110,
        "damage_wire": 111,
        "damage_raw": 112,
        "rounding_error_ticks": 0.001,
        **kwargs,
    }


def summarize(*games):
    reports = {str(i): {"match_id": i, "metrics": metrics.score(g, 0)} for i, g in enumerate(games)}
    return metrics.aggregate(protocol(), "validation", reports)


def test_both_endpoints_use_the_same_rows_and_shift_only_the_launch_anchor():
    case = [shot()]
    before = deepcopy(case)
    g = metrics.score(case, 0)["all"]
    assert case == before
    assert g["log"]["receipt"]["mae_s"] == pytest.approx(1 / 30)
    assert g["log"]["centered"]["mae_s"] == pytest.approx(1 / 60)
    assert g["log"]["wire"]["mae_s"] == pytest.approx(0)
    assert g["packet"]["receipt"]["mae_s"] == 0
    assert g["packet"]["wire"]["signed_s"] == pytest.approx(-1 / 30)
    assert g["clocks"] == {"-1,-1": 1}
    assert g["brackets"] == {k: {"inside": 1} for k in metrics.MODELS}
    assert metrics.score(case, -1)["all"]["log"]["wire"]["signed_s"] == pytest.approx(-0.4)


def test_partial_rows_and_retrospective_context_never_change_the_predictors():
    case = [
        shot(group="strict", competition="competition", other_hero_launch=True),
        shot(2, group="added", damage_competition=True, other_hero_damage=True),
        shot(3, status="invalid_launch_clock", carry=None),
        shot(4, group="unpaired", status="unpaired", competition="unknown_competition"),
    ]
    groups = summarize(case)["groups"]
    assert groups["strict"]["log"] == groups["added"]["log"]
    assert groups["all"]["coverage"] == 0.5
    assert groups["all"]["retention"] == 2 / 3
    assert groups["carry"]["retention"] == 1
    assert groups["added"]["paired"] == 2
    assert groups["isolated"]["scored"] == 0
    assert groups["isolated"]["log"] is None
    assert groups["unknown_competition"]["count"] == 1
    assert groups["unknown_competition"]["retention"] is None
    assert all(groups[k]["scored"] == 1 for k in (*metrics.HERO, *metrics.DAMAGE))
    assert "coverage" not in groups["strict"]


def test_equal_game_weight_and_contrasts_require_both_contexts_in_same_game():
    result = summarize(
        [shot(1, competition="competition", predicted_s=0.5), shot(2)],
        [shot(i, predicted_s=0.6) for i in range(100)],
        [],
    )
    row = result["groups"]["all"]
    assert result["matches"] == 3 and row["measured_matches"] == 2
    assert row["supported_matches"] == 1
    assert row["log"]["wire"]["mae_s"] == pytest.approx(0.125)
    assert row["log"]["wire"]["p90_s"] == pytest.approx(0.15)
    assert row["log"]["vs_receipt"]["wins"] == 2
    assert row["log"]["vs_receipt"]["leave_one_out_gain_s"] == pytest.approx([1 / 30] * 2)
    diffs = result["within_match_competition_minus_alone"]
    assert diffs["launch"]["matches"] == 1
    assert diffs["launch"]["wire_signed_s_difference"] == pytest.approx(0.1)
    assert diffs["damage"]["matches"] == 0
    assert diffs["damage"]["wire_signed_s_difference"] is None


@pytest.mark.parametrize("games", [[], [[]], [[shot(1, status="invalid_launch_clock")]]])
def test_missing_rows_remain_unknown(games):
    result = summarize(*games)
    assert result["groups"]["all"]["log"] is None
    assert result["gates"]["all"]["status"] == "insufficient_support"


def test_both_splits_have_separate_support_and_no_credit_for_ties():
    group = [shot(i, carry=False) for i in range(10)]
    result = summarize(*([group] * 12))
    assert result["gates"]["all"]["status"] == "passed"
    assert result["gates"]["carry"]["status"] == "insufficient_support"
    dev = metrics.gate(protocol()["support"], "development", result["groups"]["all"])
    assert dev["status"] == "insufficient_support"
    tie = [shot(i, launch_wire=100) for i in range(10)]
    result = summarize(*([tie] * 12))
    assert result["gates"]["all"]["status"] == "not_passed"
    assert result["groups"]["all"]["log"]["vs_receipt"]["ties"] == 12


@pytest.mark.parametrize(
    "check", ["mae_gain", "beats_centered", "wins", "p90", "retention", "coverage"]
)
def test_no_single_gate_failure_can_be_overridden(check):
    good = metrics.score([shot()], 0)
    g = metrics._group([good["all"]] * 12, 1)
    g["coverage"] = 1
    if check == "mae_gain":
        g["log"]["vs_receipt"]["mae_gain_s"] = 0.003
    elif check == "beats_centered":
        g["log"]["vs_centered"]["mae_gain_s"] = 0.0
    elif check == "wins":
        g["log"]["vs_receipt"]["wins"] = 7
    elif check == "p90":
        g["log"]["wire"]["p90_s"] = g["log"]["receipt"]["p90_s"] + 0.006
    else:
        g[check] = 0.03
    assert metrics.gate(protocol()["support"], "validation", g)["status"] != "passed"


@pytest.mark.parametrize("bias", [True, None, float("nan"), float("inf")])
def test_malformed_offsets_or_records_raise(bias):
    with pytest.raises(ValueError):
        metrics.score([shot()], bias)


def test_no_repeated_launch_or_unknown_identity():
    for cases in [[shot(), shot()], [shot(group="other")], [shot(status="unpaired")]]:
        with pytest.raises(ValueError):
            metrics.score(cases, 0)
    with pytest.raises(ValueError):
        metrics.aggregate(protocol(), "validation", {"5": {"match_id": 7}})


def test_floating_point_noise_does_not_turn_a_tie_into_a_win():
    records = [
        {"centered": {"mae_s": 0.1 + v}, "wire": {"mae_s": 0.1}} for v in (-1e-16, 1e-16, 0, 2e-12)
    ]
    contrast = metrics._contrast(records, "centered")
    assert contrast["ties"] == 3 and contrast["wins"] == 1
