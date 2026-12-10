"""Synthetic folds exercise label coverage, holdout separation and income weighting."""

import pytest

from dota_items.modeling.review_camp_distance_metrics import summarize


def point(fold, match, distance, target=20, amount=20, route="move_to_jungle", **extra):
    return (
        dict(
            match_id=match,
            outer=fold,
            distance=distance,
            target=target,
            amount=amount,
            old_product=amount,
            new_product=amount,
            route=route,
            reason="committed_departure" if route == "move_to_jungle" else "stayed_near_front",
        )
        | extra
    )


def regular_folds():
    return [
        point(fold, fold * 10 + side, distance, amount=amount)
        for fold in range(5)
        for side, distance, amount in ((0, 2, 10), (1, 8, 20))
    ]


def test_cutoff_uses_other_folds_positive_cases_and_preserves_unknown_denominators():
    rows = regular_folds()
    rows[0]["distance"], rows[1]["distance"] = 5, 1000
    rows.extend(
        [
            point(0, 0, 5, target=None, amount=None, route="stay_lane", missing="truncated"),
            point(
                0,
                0,
                1000,
                target=None,
                amount=None,
                route="unknown",
                reason="ambiguous_geometry",
                missing="unknown_action",
            ),
            point(
                0,
                0,
                None,
                target=None,
                amount=None,
                route="unknown",
                reason="interrupted_before_commitment",
                missing="truncated",
            ),
            point(1, 10, 1000, target=0),
            point(1, 10, None, target=20),
        ]
    )
    first = summarize(rows)["folds"][0]
    assert first["training_positive_median"] == 5
    assert first["training_support"] == {"cases": 8, "matches": 8}
    assert first["positive_amount"]["move_to_jungle"]["near"]["cases"] == 1
    coverage = first["coverage"]
    assert coverage["all"]["cases"] == 5
    assert coverage["all"]["recognized"] == {"cases": 3, "matches": 2}
    assert coverage["all"]["route_recognition_rate"] == 3 / 5
    assert coverage["near"]["route_recognition_rate"] == 1
    assert coverage["far"]["route_recognition_rate"] == 0.5
    assert coverage["unknown"]["route_recognition_rate"] == 0
    assert coverage["far"]["unknown_route_reasons"] == {
        "ambiguous_geometry": {"cases": 1, "matches": 1}
    }
    assert coverage["all"]["truncated"] == {"cases": 2, "matches": 1}
    assert coverage["all"]["income_missing"]["unknown_action"]["cases"] == 1


def test_residuals_average_games_within_group_and_mae_uses_original_game_weights():
    rows = regular_folds()
    rows.extend([point(0, 0, 2, amount=20)] * 3)
    rows.extend([point(0, 0, 8, target=0, amount=4, route="stay_lane", new_product=9)] * 2)
    rows.append(point(0, 0, 8, target=0, amount=5, new_product=0))
    result = summarize(rows)
    near = result["positive_amount"]["move_to_jungle"]["near"]
    assert near["cases"] == 8
    assert near["matches"] == 5
    assert near["mean_residual"] == (2.5 + 4 * 10) / 5
    contrib = result["mae_delta_contributions"]
    # Match 0 contributes one tenth of the total, split among seven known rows.
    assert contrib["stay_lane"]["zero"]["weight"] == pytest.approx(2 / 70)
    assert contrib["stay_lane"]["zero"]["contribution_to_total_mae_delta"] == pytest.approx(10 / 70)
    assert contrib["move_to_jungle"]["zero"]["paired_mae_delta"] == -5
    assert contrib["all"]["paired_mae_delta"] == pytest.approx(5 / 70)
    screen = result["move_to_jungle_positive"]
    assert screen["positive_folds"] == 5
    assert screen["passes_direction_screen"]


def test_leave_one_match_out_can_fail_even_with_four_positive_folds():
    rows = regular_folds()
    for fold, gap in enumerate([1, 1, 1, -15, 100]):
        rows[fold * 2].update(target=120, amount=120 - gap)
    result = summarize(rows)
    assert result["positive_amount"]["move_to_jungle"]["near_minus_far"] == 88 / 5
    screen = result["move_to_jungle_positive"]
    assert screen["positive_folds"] == 4
    assert screen["leave_one_match_out"]["min_gap"] == -3
    assert not screen["passes_direction_screen"]


def test_absent_distance_and_absent_training_leave_comparison_unavailable():
    rows = [point(0, 0, 4), point(1, 1, None)]
    result = summarize(rows)
    assert result["folds"][0]["training_positive_median"] is None
    assert result["coverage"]["unknown"]["cases"] == 2
    assert result["coverage"]["unknown"]["distance_missing"]["cases"] == 1
    assert result["coverage"]["unknown"]["missing_training_cutoff_only"]["cases"] == 1
    assert result["positive_amount"]["move_to_jungle"]["near_minus_far"] is None
    assert result["move_to_jungle_positive"]["leave_one_match_out"]["min_gap"] is None
    assert result["coverage"]["near"]["route_recognition_rate"] is None
    assert not result["move_to_jungle_positive"]["passes_direction_screen"]


def test_rejects_match_leakage_and_unexplained_missing_income():
    with pytest.raises(ValueError, match="fold mismatch"):
        summarize([point(0, 0, 4), point(1, 0, 4)])
    with pytest.raises(ValueError, match="original reason"):
        summarize([point(0, 0, 4, target=None, amount=None)])
