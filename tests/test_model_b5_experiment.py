"""Synthetic fits verify B5 task isolation, fold-local learning and failure status."""

import json
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.optimize import check_grad

from dota_items.contracts.b5_experiment import (
    TASK_NAMES,
    CaseKey,
    Example,
    fold_for,
    task_spec,
)
from dota_items.modeling.awareness import b5_experiment as experiment


def examples(name="risk_death_30"):
    task = task_spec(name)
    games = {fold: [] for fold in range(5)}
    candidate = 100
    while any(len(group) < 3 for group in games.values()):
        fold = fold_for(candidate)
        if len(games[fold]) < 3:
            games[fold].append(candidate)
        candidate += 1
    rows = []
    for index, match in enumerate(sorted(match for group in games.values() for match in group)):
        for second in range(3):
            value = index + second
            static = (900 + second, value, None if index % 3 else value, 0.7, 40, 1, 0)
            sequence = tuple(
                (1, None if index % 2 else 30, value + frame, 2, value, frame, 10)
                for frame in range(3)
            )
            action = "stay_lane" if value % 2 == 0 else "move_to_jungle"
            target = float(value % 2) if task.kind != "income" else float(value * 3)
            rows.append(
                Example(
                    CaseKey(match, "hero", 900 + second),
                    fold_for(match),
                    static,
                    sequence,
                    target,
                    action,
                )
            )
    return rows


def run(rows, name="risk_death_30", max_iter=3):
    return experiment.cross_validate(rows, task_spec(name), seed=191, max_iter=max_iter)


class ActionMustNotBeRead(Example):
    def __getattribute__(self, name):
        if name == "action":
            raise AssertionError("observed action read by an unconditional task")
        return super().__getattribute__(name)


@pytest.mark.parametrize("name", ("risk_death_30", "behavior_route"))
def test_unconditional_training_never_reads_actual_action(name):
    rows = examples(name)
    protected = [
        ActionMustNotBeRead(row.key, row.fold, row.static, row.sequence, row.target) for row in rows
    ]
    assert run(rows, name) == run(protected, name)


def test_identical_folds_and_families_cover_only_known_targets_and_keep_all_counts():
    rows = examples()
    rows[0] = replace(rows[0], target=None)
    result = run(rows)
    assert result["counts"] == {"all": 45, "eligible": 44, "missing_target": 1, "evaluated": 44}
    assert result["engineering_run_complete"]
    assert result["research_only"] and result["model_admitted"] is False
    keys = {
        (row["key"]["match"], row["key"]["hero"], row["key"]["t"]) for row in result["predictions"]
    }
    assert len(keys) == 44
    assert (rows[0].key.match, rows[0].key.hero, rows[0].key.t) not in keys
    for fold in result["folds"]:
        assert not {key["match"] for key in fold["train_keys"]} & {
            key["match"] for key in fold["test_keys"]
        }
        assert all(fold_for(key["match"]) == fold["fold"] for key in fold["test_keys"])
        assert set(fold["models"]) == set(experiment.FAMILIES)
    assert all(set(row["predictions"]) == set(experiment.FAMILIES) for row in result["predictions"])
    json.dumps(result, allow_nan=False)


def test_validation_values_and_targets_never_change_training_scales_or_parameters():
    rows = examples()
    before = run(rows)
    changed = [
        replace(row, static=(999999.0,) * 7, sequence=((999999.0,) * 7,) * 3, target=1 - row.target)
        if row.fold == 0
        else row
        for row in rows
    ]
    after = run(changed)
    assert before["folds"][0]["scaling"] == after["folds"][0]["scaling"]
    assert before["folds"][0]["models"] == after["folds"][0]["models"]
    labels_only = [replace(row, target=1 - row.target) if row.fold == 0 else row for row in rows]
    relabeled = run(labels_only)
    for old, new in zip(before["predictions"], relabeled["predictions"], strict=True):
        if old["fold"] == 0:
            assert old["predictions"] == new["predictions"]


@pytest.mark.parametrize("name", TASK_NAMES)
def test_registered_tasks_have_explicit_metrics_and_repeatable_synthetic_fits(name):
    rows = examples(name)
    first = run(rows, name)
    assert first == run(list(reversed(rows)), name)
    metric = "mae" if task_spec(name).kind == "income" else "brier"
    for model in first["models"].values():
        assert metric in model["pooled"]
        assert len(model["by_match"]) == 15
        if metric == "brier":
            assert len(model["pooled"]["calibration"]) == 5
            assert model["pooled"]["log_loss"] >= 0
    assert len(first["paired_comparisons"]) == 3
    assert all(
        item["diagnostic_only"] and item["bootstrap_replicates"] == 200
        for item in first["paired_comparisons"]
    )


def test_conditional_income_mean_uses_observed_route_and_retains_zero_income():
    rows = [
        replace(row, target=0.0 if row.action == "stay_lane" else 100.0)
        for row in examples("income_creep_30")
    ]
    result = run(rows, "income_creep_30")
    assert result["counts"]["eligible"] == len(rows)
    assert all(row["predictions"]["mean"] == row["target"] for row in result["predictions"])
    assert result["models"]["mean"]["pooled"]["mae"] == 0


def test_missing_training_or_unseen_action_is_unavailable_for_every_family():
    rows = [row for row in examples() if row.fold == 0]
    missing = run(rows)
    assert missing["status"] == "unavailable" and not missing["engineering_run_complete"]
    assert missing["folds"][0]["reason"] == "no_training_samples"
    assert missing["predictions"] == []
    rows = [
        replace(row, action="move_to_jungle" if row.fold == 0 else "stay_lane")
        for row in examples("income_creep_30")
    ]
    unseen = run(rows, "income_creep_30")
    assert unseen["folds"][0]["reason"] == "unseen_conditioning_action"
    assert not unseen["engineering_run_complete"]
    assert not any(row["fold"] == 0 for row in unseen["predictions"])


def test_all_missing_targets_cannot_report_success():
    result = run([replace(row, target=None) for row in examples()])
    assert result["counts"]["missing_target"] == 45
    assert result["counts"]["evaluated"] == 0
    assert not result["engineering_run_complete"]


@pytest.mark.parametrize("value", (0.0, 1.0))
def test_single_class_is_a_recorded_constant_without_optimizer_calls(monkeypatch, value):
    def forbidden(*args, **kwargs):
        raise AssertionError("constant task unexpectedly used an optimizer")

    monkeypatch.setattr(experiment, "minimize", forbidden)
    result = run([replace(row, target=value) for row in examples()])
    assert result["status"] == "completed"
    assert result["budget_stops"] == 0
    for fold in result["folds"]:
        assert all(model["status"] == "constant" for model in fold["models"].values())
    assert all(set(row["predictions"].values()) == {value} for row in result["predictions"])


def fake_minimize(*, success=False, status=1, nonfinite=False, exception=False):
    def minimize(objective, initial, args, **kwargs):
        if exception:
            raise RuntimeError("synthetic optimizer exception")
        loss, gradient = objective(initial, *args)
        return SimpleNamespace(
            x=initial,
            fun=np.nan if nonfinite else loss,
            jac=gradient,
            success=success,
            status=status,
            message="synthetic stop",
            nit=1,
            nfev=2,
        )

    return minimize


@pytest.mark.parametrize(
    "success,status,expected", ((True, 0, "converged"), (False, 1, "budget_exhausted"))
)
def test_convergence_and_budget_stops_are_distinct(monkeypatch, success, status, expected):
    monkeypatch.setattr(experiment, "minimize", fake_minimize(success=success, status=status))
    result = run(examples())
    assert result["engineering_run_complete"]
    for fold in result["folds"]:
        diagnostics = fold["models"]["sequence"]
        assert diagnostics["status"] == expected
        assert diagnostics["converged"] == success
        assert diagnostics["optimizer_status"] == status
        assert diagnostics["iterations"] == 1 and diagnostics["evaluations"] == 2
        assert diagnostics["gradient_norm"] >= 0 and np.isfinite(diagnostics["final_loss"])
    assert result["budget_stops"] == (0 if success else 5)


@pytest.mark.parametrize(
    "options,expected",
    (({"status": 2}, "error"), ({"nonfinite": True}, "non_finite"), ({"exception": True}, "error")),
)
def test_abnormal_training_raises_with_diagnostics_instead_of_a_publishable_result(
    monkeypatch, options, expected
):
    monkeypatch.setattr(experiment, "minimize", fake_minimize(**options))
    with pytest.raises(experiment.TrainingError) as caught:
        run(examples())
    assert caught.value.diagnostics["status"] == expected
    assert caught.value.diagnostics["fold"] == 0
    assert caught.value.diagnostics["task"] == "risk_death_30"


@pytest.mark.parametrize("binary", (True, False))
def test_sequence_gradient_matches_independent_finite_difference(binary):
    rng = np.random.default_rng(12)
    static, windows = rng.normal(size=(4, 2)), rng.normal(size=(4, 3, 4))
    parameters = rng.normal(0, 0.1, 4 * experiment.FILTERS + 2 * experiment.FILTERS + 3)
    target = np.array([0.0, 1.0, 1.0, 0.0]) if binary else rng.normal(size=4)
    args = (static, windows, target, binary)
    error = check_grad(
        lambda p: experiment._objective(p, *args)[0],
        lambda p: experiment._objective(p, *args)[1],
        parameters,
    )
    assert error < 1e-5


def test_duplicate_keys_wrong_folds_and_forged_tasks_are_rejected():
    rows = examples()
    with pytest.raises(ValueError, match="duplicate"):
        run([*rows, rows[0]])
    with pytest.raises(ValueError, match="fold"):
        run([replace(rows[0], fold=(rows[0].fold + 1) % 5)])
    with pytest.raises(ValueError, match="task"):
        experiment.cross_validate(
            rows, replace(task_spec("risk_death_30"), condition_on_action=True)
        )
