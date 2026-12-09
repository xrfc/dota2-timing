"""Synthetic engineering protocol and grouped-fit contract checks."""

from dataclasses import replace

import pytest

from dota_items.contracts.review_study import experiment_spec, fold_for
from dota_items.contracts.review_study_versions import (
    ENGINEERING_SCHEMA,
    LEGACY_SCHEMA,
    ComponentSpec,
    calibration_inner_fold,
    candidate_spec,
    fit_counts,
    fit_seed,
    protocol_digest,
    protocol_spec,
    resolve_protocol,
    training_plan,
    validate_candidate_spec,
)


def test_version_dispatch_preserves_exact_v1_and_marks_v2_engineering_only():
    legacy = protocol_spec(LEGACY_SCHEMA)
    assert legacy == experiment_spec()
    assert resolve_protocol(legacy, expected_sha256=protocol_digest(legacy)) == LEGACY_SCHEMA
    future = protocol_spec()
    assert future["schema"] == ENGINEERING_SCHEMA
    assert future["reference_protocol"] == legacy
    assert future["status"] == "engineering-only"
    assert future["real_training_allowed"] is False
    assert future["independent_evaluation_allowed"] is False
    assert future["new_candidate_budget"] == {"income_neutral_30": 1, "risk_death_30": 1}
    candidate_settings = future["candidate_execution"]
    assert candidate_settings["two_stage_tree"]["minimum_positive_cases"] == 40
    assert candidate_settings["two_stage_tree"]["constant_fallback_allowed"] is False
    assert candidate_settings["calibrated_sequence"]["initial_parameters"] == {"a": 1.0, "b": 0.0}
    assert candidate_settings["calibrated_sequence"]["reuse_global_oof_allowed"] is False
    assert future["candidate_failure"]["automatic_retries"] == 0
    assert resolve_protocol(future, expected_sha256=protocol_digest(future)) == ENGINEERING_SCHEMA
    future["reference_protocol"]["split"]["folds"] = 6
    assert protocol_spec()["reference_protocol"]["split"]["folds"] == 5


@pytest.mark.parametrize(
    "mutation", ["unknown", "authorization", "budget", "type", "additional", "parameters"]
)
def test_exact_protocol_rejects_self_consistent_but_unregistered_description(mutation):
    value = protocol_spec()
    if mutation == "unknown":
        value["schema"] = "review-study-engineering/3"
    elif mutation == "authorization":
        value["real_training_allowed"] = True
    elif mutation == "budget":
        value["new_candidate_budget"]["risk_death_30"] = 2
    elif mutation == "type":
        value["new_candidate_budget"]["risk_death_30"] = True
    elif mutation == "parameters":
        value["candidate_execution"]["calibrated_sequence"]["l2_regularization"] = 0.01
    else:
        value["run_id"] = "fresh-budget"
    with pytest.raises(ValueError):
        resolve_protocol(value, expected_sha256=protocol_digest(value))


def test_protocol_requires_exact_expected_digest():
    with pytest.raises(ValueError, match="exact registered"):
        resolve_protocol(protocol_spec(), expected_sha256="0" * 64)
    with pytest.raises(ValueError, match="digest"):
        resolve_protocol(protocol_spec(), expected_sha256="bad")
    with pytest.raises(ValueError, match="Unknown"):
        protocol_spec("latest")


def test_candidate_budgets_roles_and_raw_score_requirement():
    assert candidate_spec("mean", "risk_death_30").components == (ComponentSpec("base", "mean", 0),)
    assert candidate_spec("tree", "income_creep_30").components == (
        ComponentSpec("base", "tree_regressor", 100),
    )
    two_stage = candidate_spec("two_stage_tree", "income_neutral_30")
    assert two_stage.components == (
        ComponentSpec("nonzero", "tree_classifier", 100),
        ComponentSpec("positive", "tree_regressor", 100),
    )
    calibrated = candidate_spec("calibrated_sequence", "risk_death_30")
    assert calibrated.requires_raw_scores and calibrated.inner_folds == 3
    assert calibrated.components[-1] == ComponentSpec("calibration", "sigmoid", 1000)
    assert fit_counts(calibrated) == {"sequence": 20, "sigmoid": 5}
    assert fit_counts(calibrated, final=True) == {"sequence": 4, "sigmoid": 1}
    assert fit_counts(two_stage) == {"tree_classifier": 5, "tree_regressor": 5}
    assert fit_counts(two_stage, final=True) == {"tree_classifier": 1, "tree_regressor": 1}
    with pytest.raises(ValueError):
        validate_candidate_spec(replace(calibrated, requires_raw_scores=False))
    with pytest.raises(ValueError):
        validate_candidate_spec(replace(two_stage, components=(ComponentSpec("base", "mean", 0),)))


@pytest.mark.parametrize(
    ("candidate", "task"),
    [
        ("two_stage_tree", "income_creep_30"),
        ("two_stage_tree", "income_neutral_20"),
        ("calibrated_sequence", "risk_death_20"),
        ("calibrated_sequence", "behavior_route"),
        ("unregistered", "risk_death_30"),
        ("mean", "unregistered"),
    ],
)
def test_new_candidates_are_limited_to_their_explicit_engineering_tasks(candidate, task):
    with pytest.raises(ValueError):
        candidate_spec(candidate, task)


def test_nested_plan_excludes_outer_validation_and_holds_whole_matches_out():
    matches = list(range(1, 121))
    spec = candidate_spec("calibrated_sequence", "risk_death_30")
    plan = training_plan(spec, matches)
    assert plan == training_plan(spec, reversed(matches))
    scored = []
    seeds = set()
    for fold in plan["folds"]:
        outer = fold["outer_fold"]
        train = set(fold["train_matches"])
        validation = set(fold["validation_matches"])
        assert train.isdisjoint(validation)
        assert train | validation == set(matches)
        assert validation == {match for match in matches if fold_for(match) == outer}
        inner_scored = []
        seeds.add(fold["base_seed"])
        for inner in fold["inner_folds"]:
            inner_train, inner_score = set(inner["train_matches"]), set(inner["score_matches"])
            assert inner_train.isdisjoint(inner_score)
            assert inner_train | inner_score == train
            assert (inner_train | inner_score).isdisjoint(validation)
            assert all(calibration_inner_fold(match) == inner["fold"] for match in inner_score)
            inner_scored.extend(inner["score_matches"])
            seeds.add(inner["seed"])
        assert sorted(inner_scored) == sorted(train)
        scored.extend(validation)
    assert sorted(scored) == matches
    assert len(seeds) == 20
    final = training_plan(spec, matches, final=True)["folds"][0]
    assert final["outer_fold"] is None and final["validation_matches"] == []
    assert final["train_matches"] == matches
    assert final["base_seed"] == 191
    assert {row["seed"] for row in final["inner_folds"]} == {211, 212, 213}


@pytest.mark.parametrize("match", [True, 0, -1, "1", 1.0])
def test_match_and_seed_types_are_explicit(match):
    with pytest.raises(ValueError):
        calibration_inner_fold(match)
    with pytest.raises(ValueError):
        training_plan(candidate_spec("mean", "risk_death_30"), [match])


def test_invalid_fold_and_duplicate_match_are_rejected():
    for kwargs in ({"outer_fold": True}, {"outer_fold": 5}, {"inner_fold": 3}):
        with pytest.raises(ValueError):
            fit_seed(**kwargs)
    for matches in ([], [1, 1]):
        with pytest.raises(ValueError):
            training_plan(candidate_spec("mean", "risk_death_30"), matches)
