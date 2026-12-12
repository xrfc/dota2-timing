"""Synthetic 006 receipt diagnostics. Never load research data or fit a model."""

import json
import math
from copy import deepcopy

import pytest

from dota_items.data import carry_clock_metrics, carry_motion_scores


def _shot(lid, **changes):
    return {
        "launch_id": lid,
        "status": "scored",
        "group": "strict",
        "carry": True,
        "competition": "competition",
        "other_hero_launch": False,
        "damage_competition": False,
        "other_hero_damage": False,
        "direct": False,
        "predicted_s": 0.5,
        "launch_previous": 98,
        "launch_raw": 100,
        "launch_wire": 99,
        "damage_previous": 111,
        "damage_wire": 112,
        "damage_raw": 113,
        "rounding_error_ticks": 0.001,
        **changes,
    }


def _game(mid, shots, directions, *, bias=0):
    record = {"match_id": mid, "rows": shots, "bias_s": bias}
    rows = [
        {"launch_id": s["launch_id"], "direction": d, "reason": "lost" if d == "unknown" else None}
        for s, d in zip(shots, directions, strict=True)
    ]
    # This deliberately tests identity matching, not coincident row order.
    motion = {"match_id": mid, "rows": rows[::-1]}
    return record, motion


def _summary(*games):
    return carry_motion_scores.aggregate(
        {str(r["match_id"]): carry_motion_scores.score(r, m) for r, m in games}
    )


def test_original_receipt_log_residual_reproduces_006_and_ignores_damage_context():
    shots = [
        _shot(0, group="added"),
        _shot(1, group="isolated", predicted_s=0.03, competition="no_competition"),
        _shot(2, carry=None, competition="unknown_competition"),
    ]
    game = _game(7, shots, ["approaching", "receding", "unknown"], bias=-0.06)
    copy = deepcopy(game)
    result = _summary(game)
    reference = carry_clock_metrics.score(shots, -0.06)
    assert game == copy
    for role in ("all", "carry"):
        cell = result["groups"][role]["all"]["all"]
        assert cell["mae_s"] == reference[role]["log"]["receipt"]["mae_s"]
        assert cell["signed_s"] == reference[role]["log"]["receipt"]["signed_s"]
    all_groups = result["groups"]["all"]
    assert all_groups["approaching"]["competition"]["signed_s"] == pytest.approx(0.04)
    # After the old offset, clamp the negative duration to zero.
    assert all_groups["receding"]["no_competition"]["signed_s"] == pytest.approx(-0.4)
    assert all_groups["unknown"]["unknown_competition"]["scored"] == 1
    assert result["unknown_carry"] == 1
    assert result["unknown_direction_reasons"] == {"lost": 1}
    shots[0].update(damage_competition=True, other_hero_damage=True, damage_raw=112)
    assert _summary(game) == result


def test_disjoint_denominators_include_unpaired_and_invalid_pairs_without_zero_fill():
    shots = [
        _shot(1, predicted_s=0.4),
        _shot(2, group="unpaired", status="unpaired", carry=False),
        _shot(3, group="added", status="invalid_damage_clock"),
        _shot(4, status="invalid_packet_brackets", competition="unknown_competition"),
    ]
    for shot in shots[1:]:
        for k in ("damage_wire", "launch_raw", "predicted_s"):
            del shot[k]
    summary = _summary(_game(4, shots, ["unchanged", "unknown", "unchanged", "receding"]))
    json.dumps(summary, allow_nan=False)
    groups = summary["groups"]["all"]
    total = groups["all"]["all"]
    assert (total["count"], total["paired"], total["scored"]) == (4, 3, 1)
    assert (total["unpaired"], total["paired_unscored"], total["unscored"]) == (1, 2, 3)
    assert total["coverage"] == 0.25 and total["retention"] == 1 / 3
    assert total["mae_s"] == total["signed_s"] == 0
    assert groups["receding"]["all"]["coverage"] == 0
    assert groups["receding"]["all"]["mae_s"] is None
    assert groups["unknown"]["all"]["retention"] is None
    assert groups["approaching"]["all"]["coverage"] is None
    assert summary["groups"]["carry"]["all"]["all"]["count"] == 3
    for key in ("count", "paired", "scored", "unscored"):
        assert total[key] == sum(
            groups[d][flag][key]
            for d in carry_motion_scores.DIRECTIONS
            for flag in carry_clock_metrics.LAUNCH
        )


def test_equal_weight_for_measurable_games_and_paired_contrasts_only_on_shared_matches():
    result = _summary(
        _game(
            1,
            [_shot(1), _shot(2, predicted_s=0.2, competition="no_competition")],
            ["approaching", "receding"],
        ),
        _game(2, [_shot(i, predicted_s=0.7) for i in range(10)], ["approaching"] * 10),
        _game(3, [], []),
    )
    total = result["groups"]["all"]["all"]["all"]
    assert result["matches"] == 3
    assert total["measured_matches"] == 2 and total["supported_matches"] == 1
    assert total["mae_s"] == pytest.approx((0.15 + 0.3) / 2)
    assert total["signed_s"] == pytest.approx((-0.05 + 0.3) / 2)
    within = result["within_match"]["carry"]
    movement = within["receding_minus_approaching"]
    both = movement["all"]
    assert both["matches"] == both["left_scored"] == both["right_scored"] == 1
    assert both["mae_s"] == pytest.approx(0.1)
    assert both["signed_s"] == pytest.approx(-0.3)
    assert movement["competition"]["matches"] == 0
    assert movement["competition"]["signed_s"] is None
    assert within["competition_minus_no_competition"]["all"]["signed_s"] == pytest.approx(0.3)
    assert within["competition_minus_no_competition"]["all"]["mae_s"] == pytest.approx(-0.1)


@pytest.mark.parametrize(
    "changes",
    [
        {"competition": "alone"},
        {"status": "unpaired"},
        {"status": "typo"},
        {"group": "unpaired"},
        {"carry": 1},
        {"predicted_s": math.nan},
        {"predicted_s": -0.1},
        {"launch_raw": True},
        {"damage_wire": 100},
        {"damage_wire": 101.5},
    ],
)
def test_reject_changed_population_or_invalid_scored_clock(changes):
    with pytest.raises(ValueError):
        carry_motion_scores.score(*_game(2, [_shot(0, **changes)], ["unknown"]))


def test_match_launch_and_split_must_align_with_unique_ids_and_finite_offsets():
    record, motion = _game(1, [_shot(0)], ["approaching"])
    for side in (record, motion):
        for change in (
            {"match_id": True},
            {"match_id": 2},
            {"rows": []},
            {"rows": side["rows"] * 2},
            {"rows": [dict(side["rows"][0], launch_id=False)]},
            {"split": "validation"},
        ):
            with pytest.raises(ValueError):
                carry_motion_scores.score(
                    record | change if side is record else record,
                    motion | change if side is motion else motion,
                )
    with pytest.raises(ValueError):
        carry_motion_scores.score(record, motion | {"rows": [{"launch_id": 0, "direction": None}]})
    with pytest.raises(ValueError):
        carry_motion_scores.score(record | {"bias_s": math.inf}, motion)
    report = carry_motion_scores.score(record, motion)
    for bad in ({"2": report}, {"1": report, 1: report}):
        with pytest.raises(ValueError):
            carry_motion_scores.aggregate(bad)
