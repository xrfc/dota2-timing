"""Candidate fitting and nested validation exercised only with fake learners."""

from collections import Counter
from dataclasses import replace

import numpy as np
import pytest

from dota_items.contracts.review_study import ACTIONS, CaseKey, Example, fold_for, partition_for
from dota_items.contracts.review_study_versions import (
    calibration_inner_fold,
    candidate_spec,
    fit_counts,
    fit_seed,
)
from dota_items.modeling.awareness.review_study_candidates import (
    CalibrationFit,
    CandidateFitError,
    ComponentFit,
    cross_validate_candidate,
    fit_candidate,
)


def population(*, income=False):
    matches = {}
    for match in range(1, 10000):
        if partition_for(match) == "development":
            matches.setdefault((fold_for(match), calibration_inner_fold(match)), match)
        if len(matches) == 15:
            break
    return tuple(
        Example(
            CaseKey(match, "synthetic", index),
            fold_for(match),
            (float(match),) + (None,) * 6,
            ((0.0,) * 7,) * 3,
            float(20 + index if index >= 4 else 0) if income else float(index % 2),
            ACTIONS[index % 2],
        )
        for match in sorted(matches.values())
        for index in range(8)
    )


def sequence(intercept):
    parameters = [0.0] * 255
    parameters[-1] = intercept
    return {
        "kind": "sequence",
        "output": "probability",
        "condition_on_action": False,
        "static_scale": {"median": [0.0] * 7, "scale": [1.0] * 7},
        "sequence_scale": {"median": [0.0] * 7, "scale": [1.0] * 7},
        "parameters": parameters,
        "target_mean": 0.0,
        "target_scale": 1.0,
    }


class FakeLearner:
    def __init__(self, *, fail_role=None, bad_iterations=False, bad_sequence_success=False):
        self.calls = []
        self.fail_role = fail_role
        self.bad_iterations = bad_iterations
        self.bad_sequence_success = bad_sequence_success

    def fit_component(self, rows, task, component, *, seed):
        self.calls.append((component, tuple(rows), seed))
        if component.role == self.fail_role:
            raise ValueError("Synthetic component failure")
        if component.family == "sequence":
            return ComponentFit(
                sequence(seed / 1000),
                {
                    "eligible": True,
                    "success": not self.bad_sequence_success,
                    "iterations": 10,
                    "max_iter": component.max_iter,
                },
            )
        if component.family.startswith("tree_"):
            return ComponentFit(
                {
                    "kind": "tree",
                    "output": "probability" if component.family == "tree_classifier" else "income",
                    "condition_on_action": task.condition_on_action,
                    "backend_id": component.role,
                    "input_columns": [0],
                },
                {
                    "eligible": True,
                    "iterations": component.max_iter - self.bad_iterations,
                    "max_iter": component.max_iter,
                },
            )
        return ComponentFit(
            {
                "kind": "mean",
                "output": "probability",
                "condition_on_action": False,
                "means": {"all": 0.5},
            },
            {"eligible": True},
        )

    def fit_sigmoid(self, scores, targets, component, *, seed):
        self.calls.append((component, (scores.copy(), targets.copy()), seed))
        return CalibrationFit(
            2.0,
            -1.0,
            {
                "eligible": self.fail_role != "calibration",
                "success": True,
                "iterations": 10,
                "max_iter": component.max_iter,
            },
        )

    def predict_backend(self, backend_id, design, output):
        return np.full(len(design), 0.6 if output == "probability" else 100.0)


def test_nested_calibration_uses_inner_match_oof_and_fixed_outer_budget():
    rows = population()
    spec = candidate_spec("calibrated_sequence", "risk_death_30")
    learner = FakeLearner()
    result = cross_validate_candidate(spec, rows, learner=learner)
    assert result["eligible"]
    assert result["planned_fit_counts"] == fit_counts(spec) == {"sequence": 20, "sigmoid": 5}
    assert Counter(item[0].family for item in learner.calls) == fit_counts(spec)
    assert {record["key"] for record in result["records"]} == {row.key for row in rows}
    assert all(record["prediction"] is not None for record in result["records"])
    for operation in result["trace"]:
        outer, inner = operation["outer_fold"], operation["inner_fold"]
        assert all(fold_for(match) != outer for match in operation["train_matches"])
        assert operation["seed"] == fit_seed(outer_fold=outer, inner_fold=inner)
        if inner is not None:
            assert all(
                calibration_inner_fold(match) != inner for match in operation["train_matches"]
            )
        if operation["role"] == "calibration":
            expected = [
                fit_seed(outer_fold=outer, inner_fold=calibration_inner_fold(key[0])) / 1000
                for key in operation["oof_case_keys"]
            ]
            np.testing.assert_equal(operation["oof_scores"], expected)
    assert all(
        len(item[1]) == 64
        for item in learner.calls
        if item[0].family == "sequence" and item[2] >= 196
    )


def test_final_refit_preserves_inner_oof_calibration_then_full_base_structure():
    spec = candidate_spec("calibrated_sequence", "risk_death_30")
    rows = population()
    learner = FakeLearner()
    fitted = fit_candidate(spec, rows, learner=learner)
    assert [call[0].role for call in learner.calls] == ["base"] * 3 + ["calibration", "base"]
    assert [call[2] for call in learner.calls] == [211, 212, 213, 191, 191]
    assert fitted.planned_fit_counts == fit_counts(spec, final=True)
    assert len(learner.calls[-1][1]) == len(rows)
    assert fitted.state["model"]["base"]["parameters"][-1] == 0.191
    expected = [fit_seed(inner_fold=calibration_inner_fold(row.key.match)) / 1000 for row in rows]
    np.testing.assert_equal(learner.calls[3][1][0], expected)


@pytest.mark.parametrize("role", ["base", "calibration"])
def test_any_submodel_failure_invalidates_entire_candidate_and_keeps_denominator(role):
    rows = population()
    spec = candidate_spec("calibrated_sequence", "risk_death_30")
    result = cross_validate_candidate(spec, rows, learner=FakeLearner(fail_role=role))
    assert result["eligible"] is False
    assert len(result["records"]) == len(rows)
    assert all(record["prediction"] is None for record in result["records"])
    assert all(fold["eligible"] is False and fold["error"] for fold in result["folds"])
    assert len(result["trace"]) == (5 if role == "base" else 20)


def test_two_stage_targets_and_full_known_outer_prediction_population():
    rows = population(income=True)
    spec = candidate_spec("two_stage_tree", "income_neutral_30")
    learner = FakeLearner()
    result = cross_validate_candidate(spec, rows, learner=learner)
    assert result["eligible"]
    assert len(result["records"]) == len(rows)
    assert {record["prediction"] for record in result["records"]} == {60.0}
    assert Counter(call[0].family for call in learner.calls) == fit_counts(spec)
    for component, training, _seed in learner.calls:
        if component.role == "nonzero":
            assert {row.target for row in training} == {0.0, 1.0}
        else:
            assert len(training) == 48
            assert all(row.target > 0 for row in training)
        assert {row.action for row in training} == set(ACTIONS)
        assert component.max_iter == 100


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda rows: [replace(row, target=0.0) for row in rows], "both classes"),
        (
            lambda rows: [
                replace(row, target=20.0 if i < 20 else 0.0) for i, row in enumerate(rows)
            ],
            "at least 40",
        ),
        (lambda rows: [replace(row, action="stay_lane") for row in rows], "Both routes"),
    ],
)
def test_two_stage_support_failures_do_not_trigger_fitting(mutate, message):
    learner = FakeLearner()
    with pytest.raises(CandidateFitError, match=message):
        fit_candidate(
            candidate_spec("two_stage_tree", "income_neutral_30"),
            mutate(population(income=True)),
            learner=learner,
        )
    assert learner.calls == []


@pytest.mark.parametrize(
    "candidate, task, learner",
    [
        ("two_stage_tree", "income_neutral_30", FakeLearner(bad_iterations=True)),
        ("calibrated_sequence", "risk_death_30", FakeLearner(bad_sequence_success=True)),
    ],
)
def test_fixed_tree_budget_and_sequence_success_are_required(candidate, task, learner):
    with pytest.raises(CandidateFitError):
        fit_candidate(
            candidate_spec(candidate, task),
            population(income=task.startswith("income")),
            learner=learner,
        )
    assert len(learner.calls) == 1


def test_unknown_labels_are_not_imputed_and_invalid_scope_is_rejected():
    rows = population()
    spec = candidate_spec("calibrated_sequence", "risk_death_30")
    unknown = replace(rows[0], key=replace(rows[0].key, t=100), target=None)
    learner = FakeLearner()
    fitted = fit_candidate(spec, [*rows, unknown], learner=learner)
    assert fitted.unknown_targets == 1
    assert all(
        row.target is not None
        for component, training, seed in learner.calls
        if component.family == "sequence"
        for row in training
    )
    with pytest.raises(ValueError, match="Outer validation"):
        fit_candidate(spec, rows, learner=learner, outer_fold=0)
    with pytest.raises(ValueError, match="Duplicate"):
        fit_candidate(spec, [*rows, rows[0]], learner=learner)
    evaluation = next(match for match in range(1, 100) if partition_for(match) == "evaluation")
    invalid = replace(
        rows[0], key=replace(rows[0].key, match=evaluation), fold=fold_for(evaluation)
    )
    with pytest.raises(ValueError, match="development matches"):
        fit_candidate(spec, [*rows, invalid], learner=learner)


def test_empty_inner_and_outer_folds_are_ineligible_without_dropping_other_cases():
    rows = population()
    spec = candidate_spec("calibrated_sequence", "risk_death_30")
    no_inner = [row for row in rows if calibration_inner_fold(row.key.match) != 0]
    with pytest.raises(CandidateFitError, match="inner scoring fold"):
        fit_candidate(spec, no_inner, learner=FakeLearner())
    no_outer = [row for row in rows if row.fold != 0]
    result = cross_validate_candidate(spec, no_outer, learner=FakeLearner())
    assert result["eligible"] is False
    assert len(result["records"]) == len(no_outer)
    assert result["folds"][0]["eligible"] is False


def test_component_exception_trace_keeps_attempt_and_diagnostics():
    with pytest.raises(CandidateFitError) as failure:
        fit_candidate(
            candidate_spec("calibrated_sequence", "risk_death_30"),
            population(),
            learner=FakeLearner(bad_sequence_success=True),
        )
    assert failure.value.trace[0]["diagnostics"]["success"] is False
    assert failure.value.trace[0]["train_case_keys"]


def test_spec_cannot_change_iterations_or_enable_an_unregistered_candidate():
    spec = candidate_spec("calibrated_sequence", "risk_death_30")
    changed = replace(
        spec, components=(replace(spec.components[0], max_iter=1), spec.components[1])
    )
    with pytest.raises(ValueError, match="fixed engineering specification"):
        fit_candidate(changed, population(), learner=FakeLearner())


@pytest.mark.parametrize("role", ["base", "calibration"])
@pytest.mark.parametrize(
    "change", [{"iterations": 1001}, {"iterations": True}, {"max_iter": 1001}, {"iterations": -1}]
)
def test_optimizer_budget_is_verified_even_if_learner_claims_success(role, change):
    class BadBudget(FakeLearner):
        def fit_component(self, rows, task, component, *, seed):
            fitted = super().fit_component(rows, task, component, seed=seed)
            if role == "base":
                fitted.diagnostics.update(change)
            return fitted

        def fit_sigmoid(self, scores, targets, component, *, seed):
            fitted = super().fit_sigmoid(scores, targets, component, seed=seed)
            if role == "calibration":
                fitted.diagnostics.update(change)
            return fitted

    learner = BadBudget()
    with pytest.raises(CandidateFitError, match="iteration budget"):
        fit_candidate(
            candidate_spec("calibrated_sequence", "risk_death_30"), population(), learner=learner
        )
    assert len(learner.calls) == (1 if role == "base" else 4)


def test_single_failed_fold_keeps_successful_diagnostics_but_invalidates_whole_candidate():
    class FailFirstCalibration(FakeLearner):
        def fit_sigmoid(self, scores, targets, component, *, seed):
            fitted = super().fit_sigmoid(scores, targets, component, seed=seed)
            return replace(
                fitted,
                diagnostics={**fitted.diagnostics, "eligible": seed != fit_seed(outer_fold=0)},
            )

    rows = population()
    result = cross_validate_candidate(
        candidate_spec("calibrated_sequence", "risk_death_30"), rows, learner=FailFirstCalibration()
    )
    assert result["eligible"] is False
    assert [fold["eligible"] for fold in result["folds"]] == [False, True, True, True, True]
    assert len(result["records"]) == len(rows)
    assert sum(record["prediction"] is None for record in result["records"]) == 24
    assert len(result["trace"]) == 24


def test_sequence_training_pool_needs_observed_features():
    rows = [replace(row, static=(None,) * 7, sequence=((None,) * 7,) * 3) for row in population()]
    learner = FakeLearner()
    with pytest.raises(CandidateFitError, match="observed input"):
        fit_candidate(candidate_spec("calibrated_sequence", "risk_death_30"), rows, learner=learner)
    assert not learner.calls


def test_invalid_calibration_parameters_stop_before_full_base_refit():
    class InvalidCalibration(FakeLearner):
        def fit_sigmoid(self, scores, targets, component, *, seed):
            fitted = super().fit_sigmoid(scores, targets, component, seed=seed)
            return replace(fitted, a=float("nan"))

    learner = InvalidCalibration()
    with pytest.raises(CandidateFitError):
        fit_candidate(
            candidate_spec("calibrated_sequence", "risk_death_30"), population(), learner=learner
        )
    assert len(learner.calls) == 4


def test_raised_optimizer_diagnostics_are_retained_in_failure_trace():
    class FailedOptimizer(FakeLearner):
        def fit_component(self, *args, **kwargs):
            failure = ValueError("Synthetic optimizer failure")
            failure.diagnostics = {
                "eligible": False,
                "status": "budget_exhausted",
                "iterations": 1000,
            }
            raise failure

    with pytest.raises(CandidateFitError) as failure:
        fit_candidate(
            candidate_spec("calibrated_sequence", "risk_death_30"),
            population(),
            learner=FailedOptimizer(),
        )
    assert failure.value.trace[0]["diagnostics"]["status"] == "budget_exhausted"
