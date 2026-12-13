"""Synthetic evidence for isolation, optimization and fixed study admission gates."""

from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.optimize import check_grad

from dota_items.contracts.review_study import (
    ACTIONS,
    TASK_NAMES,
    CaseKey,
    Example,
    fold_for,
    partition_for,
    task_spec,
)
from dota_items.modeling.awareness import review_study as study
from dota_items.modeling.awareness import review_study_evaluation as evaluation
from dota_items.modeling.awareness import review_study_models as models


def examples(name="income_creep_30", *, partition="development", per_fold=5, cases=4):
    groups = {fold: [] for fold in range(5)}
    match = 100
    while any(len(values) < per_fold for values in groups.values()):
        fold = fold_for(match)
        if partition_for(match) == partition and len(groups[fold]) < per_fold:
            groups[fold].append(match)
        match += 1
    task, rows = task_spec(name), []
    for index, match in enumerate(sorted(value for values in groups.values() for value in values)):
        for second in range(cases):
            target = (
                float(index % 7 + second * 10 + 1) if task.kind == "income" else float(second % 2)
            )
            static = (900 + second, target, None, 0.7, 40, None, 0)
            sequence = tuple((1, None, index + frame, 2, index, frame, 10) for frame in range(3))
            rows.append(
                Example(
                    CaseKey(match, "hero", 900 + second),
                    fold_for(match),
                    static,
                    sequence,
                    target,
                    ACTIONS[second % 2],
                )
            )
    return rows


def records(name="income_creep_30", *, matches=20, cases=4):
    task = task_spec(name)
    rows = []
    for match in range(1, matches + 1):
        for second in range(cases):
            target = 10.0 if task.kind == "income" else float(second % 2)
            rows.append(
                {
                    "key": {"match": match, "hero": "hero", "t": second},
                    "action": ACTIONS[second % 2],
                    "target": target,
                    "predictions": {
                        "mean": 9.0 if task.kind == "income" else 0.5,
                        "tree": target,
                        "sequence": target,
                    },
                }
            )
    return rows


def fake_minimize(*, success=True, status=0, nonfinite=False, error=False):
    def run(objective, initial, args, **kwargs):
        if error:
            raise RuntimeError("synthetic optimizer exception")
        loss, gradient = objective(initial, *args)
        return SimpleNamespace(
            x=initial,
            jac=gradient,
            fun=np.nan if nonfinite else loss,
            success=success,
            status=status,
            message="synthetic optimizer stop",
            nit=1,
            nfev=2,
        )

    return run


def synthetic_cv(rows, name="income_creep_30"):
    return study.cross_validate(
        rows,
        task_spec(name),
        tree_max_iter=2,
        sequence_max_iter=3,
        bootstrap_replicates=30,
        synthetic=True,
    )


@pytest.mark.parametrize("binary", (False, True))
def test_sequence_gradient_matches_independent_finite_differences(binary):
    rng = np.random.default_rng(13)
    static, windows = rng.normal(size=(5, 3)), rng.normal(size=(5, 3, 4))
    parameters = rng.normal(0, 0.1, 4 * models.FILTERS + 2 * models.FILTERS + 4)
    target = np.array([0.0, 1.0, 0.0, 1.0, 0.0]) if binary else rng.normal(size=5)
    args = (static, windows, target, binary)
    error = check_grad(
        lambda values: models._objective(values, *args)[0],
        lambda values: models._objective(values, *args)[1],
        parameters,
    )
    assert error < 1e-5


def test_match_equal_weighting_changes_p90_and_ece_from_case_pooled_results():
    rows = records(matches=2, cases=1)
    rows[0]["predictions"]["tree"] = 0.0
    rows[1]["predictions"]["tree"] = 10.0
    rows += [deepcopy(rows[1]) for _ in range(98)]
    for second, row in enumerate(rows[1:]):
        row["key"]["t"] = second
    result = evaluation.metrics(rows, task_spec("income_creep_30"), "tree")
    assert result["mae"] == 5
    assert result["p90_absolute_error"] == 10
    for index, row in enumerate(rows):
        row["target"] = float(index == 0)
        row["predictions"]["tree"] = 0.0
    result = evaluation.metrics(rows, task_spec("risk_death_30"), "tree")
    assert result["brier"] == 0.5
    assert result["ece"] == pytest.approx(0.5)
    assert result["calibration"][0]["observed"] == pytest.approx(0.5)
    assert len(result["calibration"]) == 5
    assert result["calibration"][-1]["samples"] == 0


def test_perfect_primary_candidate_passes_fixed_paired_gates():
    result = evaluation.compare(records(), task_spec("income_creep_30"), "tree")
    assert result["eligible"]
    assert result["paired"]["relative_improvement"] == 1
    assert result["paired"]["upper_one_sided_bound"] == -1
    assert result["paired"]["bootstrap_replicates"] == 5000
    assert result["paired"]["alpha"] == 0.05 / 3
    assert not result["causal_effect_verified"]
    assert not result["action_recommendation_verified"]


def test_bootstrap_is_paired_by_match_and_uses_bonferroni_upper_quantile():
    rows = records()
    for row in rows:
        row["predictions"]["mean"] = 0.0
        row["predictions"]["tree"] = 32.0 if row["key"]["match"] == 20 else 2.0
    result = evaluation.compare(rows, task_spec("income_creep_30"), "tree")
    differences = np.array([-2.0] * 19 + [12.0])
    rng = np.random.default_rng(191)
    expected = np.quantile(
        differences[rng.integers(20, size=(5000, 20))].mean(axis=1),
        1 - 0.05 / 3,
    )
    assert result["paired"]["upper_one_sided_bound"] == expected
    assert result["paired"]["relative_improvement"] >= 0.05
    assert "bonferroni_upper_bound_not_below_zero" in result["reasons"]


def test_primary_improvement_cannot_hide_income_tail_regression():
    rows = records()
    for row in rows:
        row["predictions"]["tree"] = 13.0 if row["key"]["t"] == 0 else 10.0
    result = evaluation.compare(rows, task_spec("income_creep_30"), "tree")
    assert result["paired"]["relative_improvement"] == 0.25
    assert "secondary_regression:p90_absolute_error" in result["reasons"]
    assert not result["eligible"]


def test_brier_improvement_cannot_hide_log_loss_regression():
    rows = records("risk_death_30", cases=10)
    for row in rows:
        row["predictions"]["tree"] = 1.0 if row["key"]["t"] == 0 else row["target"]
    result = evaluation.compare(rows, task_spec("risk_death_30"), "tree")
    assert result["paired"]["relative_improvement"] > 0.05
    assert "secondary_regression:log_loss" in result["reasons"]
    assert not result["eligible"]


def test_support_failures_keep_cases_and_zero_baseline_never_promotes():
    rows = records("risk_death_30", matches=10, cases=2)
    result = evaluation.compare(rows, task_spec("risk_death_30"), "tree")
    assert result["candidate_metrics"]["samples"] == 20
    assert "fewer_than_20_matches" in result["reasons"]
    assert "fewer_than_30_positive_cases" in result["reasons"]
    rows = records()
    for row in rows:
        row["predictions"]["mean"] = row["target"]
    result = evaluation.compare(rows, task_spec("income_creep_30"), "tree")
    assert "zero_baseline_error" in result["reasons"]
    assert result["paired"]["relative_improvement"] is None
    assert not result["eligible"]


@pytest.mark.parametrize("name", ("behavior_route", "income_creep_20", "risk_death_20"))
def test_diagnostic_tasks_never_promote_even_with_perfect_predictions(name):
    result = evaluation.compare(records(name), task_spec(name), "tree")
    assert "diagnostic_task_only" in result["reasons"]
    assert not result["eligible"]


@pytest.mark.parametrize("name", TASK_NAMES)
def test_all_seven_tasks_preserve_folds_counts_and_budget_separation(monkeypatch, name):
    monkeypatch.setattr(models, "minimize", fake_minimize())
    rows = examples(name, per_fold=1)
    rows[0] = replace(rows[0], target=None)
    result = synthetic_cv(rows, name)
    assert result["counts"] == {"all": 20, "eligible": 19, "missing_target": 1}
    assert result["complete_five_folds"]
    assert result == synthetic_cv(list(reversed(rows)), name)
    for fold in result["folds"]:
        assert not {key["match"] for key in fold["train_keys"]} & {
            key["match"] for key in fold["validation_keys"]
        }
        assert fold["models"]["tree"]["max_iter"] == 2
        assert fold["models"]["sequence"]["max_iter"] == 3
        scale = fold["models"]["sequence"]["scaling"]["static_scale"]
        assert scale["median"][5] == 0 and scale["scale"][5] == 1
    assert study.select_candidate(result)["selected_family"] is None


def test_fold_scaling_and_parameters_ignore_held_out_inputs_and_labels(monkeypatch):
    monkeypatch.setattr(models, "minimize", fake_minimize())
    rows = examples(per_fold=1)
    before = synthetic_cv(rows)
    changed = [
        replace(
            row, static=(999999.0,) * 7, sequence=((999999.0,) * 7,) * 3, target=row.target + 1000
        )
        if row.fold == 0
        else row
        for row in rows
    ]
    after = synthetic_cv(changed)
    assert before["folds"][0]["models"] == after["folds"][0]["models"]
    labels = [replace(row, target=row.target + 1000) if row.fold == 0 else row for row in rows]
    relabeled = synthetic_cv(labels)
    for old, new in zip(before["predictions"], relabeled["predictions"], strict=True):
        if old["fold"] == 0:
            assert old["predictions"] == new["predictions"]


def test_nonconvergence_remains_diagnostic_and_cannot_promote(monkeypatch):
    monkeypatch.setattr(models, "minimize", fake_minimize(success=False, status=1))
    result = synthetic_cv(examples(per_fold=1))
    assert result["engineering_run_complete"]
    assert not result["family_fit_eligible"]["sequence"]
    assert all(row["models"]["sequence"]["status"] == "budget_exhausted" for row in result["folds"])
    assert "candidate_fit_not_eligible" in result["comparisons"]["sequence"]["reasons"]


@pytest.mark.parametrize("options", ({"nonfinite": True}, {"error": True}))
def test_failed_sequence_preserves_other_candidates_and_full_case_population(monkeypatch, options):
    monkeypatch.setattr(models, "minimize", fake_minimize(**options))
    result = synthetic_cv(examples(per_fold=1))
    assert not result["engineering_run_complete"]
    assert len(result["predictions"]) == result["counts"]["eligible"]
    assert all(row["predictions"]["sequence"] is None for row in result["predictions"])
    assert all(row["predictions"]["tree"] is not None for row in result["predictions"])
    assert (
        "incomplete_five_fold_or_evaluation_predictions"
        in result["comparisons"]["sequence"]["reasons"]
    )


def test_constant_targets_never_call_optimizer_or_create_a_new_winner(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Optimizer called for constant target")

    monkeypatch.setattr(models, "minimize", forbidden)
    rows = [replace(row, target=0.0) for row in examples("risk_death_30", per_fold=1)]
    result = synthetic_cv(rows, "risk_death_30")
    assert all(row["models"]["sequence"]["status"] == "constant" for row in result["folds"])
    assert study.select_candidate(result)["selected_family"] is None


def test_registered_mode_rejects_budget_changes_and_holdout_training():
    rows = examples(per_fold=1)
    with pytest.raises(ValueError, match="fixed registered budgets"):
        study.cross_validate(rows, task_spec("income_creep_30"), sequence_max_iter=3)
    with pytest.raises(ValueError, match="development partition"):
        study.cross_validate(
            examples(partition="evaluation", per_fold=1), task_spec("income_creep_30")
        )
    with pytest.raises(ValueError, match="Duplicate"):
        synthetic_cv([*rows, rows[0]])
    with pytest.raises(ValueError, match="fold"):
        synthetic_cv([replace(rows[0], fold=(rows[0].fold + 1) % 5)])


def test_real_optimizer_executes_only_on_small_synthetic_fixtures():
    result = synthetic_cv(examples(per_fold=1))
    assert result["engineering_run_complete"]
    assert all(row["models"]["sequence"]["evaluations"] > 0 for row in result["folds"])
    assert all(
        np.isfinite(value) for row in result["predictions"] for value in row["predictions"].values()
    )
    assert study.select_candidate(result)["selected_family"] is None


def test_tree_all_missing_columns_are_selected_using_training_fold_only(monkeypatch):
    monkeypatch.setattr(models, "minimize", fake_minimize())
    rows = examples(per_fold=1)
    before = synthetic_cv(rows)
    changed = [
        replace(row, static=(*row.static[:5], 42, row.static[6])) if row.fold == 0 else row
        for row in rows
    ]
    after = synthetic_cv(changed)
    tree = before["folds"][0]["models"]["tree"]
    assert tree["all_missing_columns_removed"] > 0
    assert 5 not in tree["input_columns"]
    assert tree == after["folds"][0]["models"]["tree"]


@pytest.mark.parametrize("name", ("risk_death_30", "behavior_route"))
def test_unconditional_cv_does_not_access_observed_action(monkeypatch, name):
    monkeypatch.setattr(models, "minimize", fake_minimize())
    rows = examples(name, per_fold=1)
    protected = {id(row) for row in rows}
    original = Example.__getattribute__

    def guarded(self, field):
        if id(self) in protected and field == "action":
            raise AssertionError("Unconditional fit inspected observed action")
        return original(self, field)

    monkeypatch.setattr(Example, "__getattribute__", guarded)
    result = synthetic_cv(rows, name)
    assert result["engineering_run_complete"]


def test_missing_targets_and_missing_fold_are_diagnostic_not_complete(monkeypatch):
    monkeypatch.setattr(models, "minimize", fake_minimize())
    rows = [replace(row, target=None) for row in examples(per_fold=1)]
    result = synthetic_cv(rows)
    assert result["counts"]["eligible"] == 0
    assert not result["complete_five_folds"]
    assert study.select_candidate(result)["selected_family"] is None


def test_p90_uses_lower_error_at_exact_ninety_percent_mass():
    rows = records(matches=20, cases=10)
    for row in rows:
        row["predictions"]["tree"] = 10.0 if row["key"]["t"] < 9 else 20.0
    result = evaluation.metrics(rows, task_spec("income_creep_30"), "tree")
    assert result["p90_absolute_error"] == 0


class ExactFeatureBackend:
    """Synthetic backend: the second input is the controlled signal, never a label read."""

    def predict(self, design):
        return design[:, 1].copy()

    def predict_proba(self, design):
        value = design[:, 1]
        return np.column_stack((1 - value, value))


def stub_families(monkeypatch, *, sequence_eligible=False):
    original = models.fit_model

    def fit(train, task, family, *, seed, max_iter):
        if family == "mean":
            return original(train, task, family, seed=seed, max_iter=max_iter)
        assert max_iter == (100 if family == "tree" else 1000)
        return {
            "task": task.name,
            "family": family,
            "kind": "tree",
            "backend": ExactFeatureBackend(),
            "input_columns": list(range(29 if task.condition_on_action else 28)),
            "diagnostics": {
                "status": "synthetic_test_backend",
                "eligible": family == "tree" or sequence_eligible,
            },
        }

    monkeypatch.setattr(study, "fit_model", fit)


def frozen_fixture(monkeypatch, name="income_creep_30"):
    stub_families(monkeypatch)
    rows, task = examples(name), task_spec(name)
    result = study.cross_validate(rows, task)
    selection = study.select_candidate(result)
    assert selection["selected_family"] == "tree"
    return study.fit_frozen(rows, task, selection), rows, selection


def test_development_selection_prefers_tree_on_exact_tie(monkeypatch):
    stub_families(monkeypatch, sequence_eligible=True)
    result = study.cross_validate(examples(), task_spec("income_creep_30"))
    assert result["comparisons"]["tree"]["eligible"]
    assert result["comparisons"]["sequence"]["eligible"]
    assert study.select_candidate(result)["selected_family"] == "tree"


def test_development_support_insufficient_is_diagnostic_and_cannot_freeze(monkeypatch):
    stub_families(monkeypatch)
    rows, task = examples(per_fold=1), task_spec("income_creep_30")
    result = study.cross_validate(rows, task)
    selection = study.select_candidate(result)
    assert selection["selected_family"] is None
    assert "fewer_than_20_matches" in selection["candidate_reasons"]["tree"]
    with pytest.raises(ValueError, match="No qualified"):
        study.fit_frozen(rows, task, selection)


def test_freeze_binds_exact_development_data_and_rejects_final_fit_failure(monkeypatch):
    frozen, rows, selection = frozen_fixture(monkeypatch)
    changed = [replace(rows[0], target=rows[0].target + 1), *rows[1:]]
    with pytest.raises(ValueError, match="changed after"):
        study.fit_frozen(changed, task_spec(frozen["task"]), selection)
    original = study.fit_model

    def failure(*args, **kwargs):
        state = original(*args, **kwargs)
        if state["family"] == "tree":
            state["diagnostics"]["eligible"] = False
        return state

    monkeypatch.setattr(study, "fit_model", failure)
    with pytest.raises(models.TrainingError, match="cannot be frozen"):
        study.fit_frozen(rows, task_spec(frozen["task"]), selection)


def test_prediction_never_reads_target_or_risk_action_and_keeps_missing_feature(monkeypatch):
    frozen, _, _ = frozen_fixture(monkeypatch, "risk_death_30")
    rows = examples("risk_death_30", partition="evaluation")
    protected = {id(row) for row in rows}
    original = Example.__getattribute__

    def guarded(self, name):
        if id(self) in protected and name in ("target", "action"):
            raise AssertionError(f"Prediction read {name}")
        return original(self, name)

    monkeypatch.setattr(Example, "__getattribute__", guarded)
    output = study.predict(frozen, rows)
    assert len(output) == len(rows)
    assert all(row["support"] for row in output)
    assert all("target" not in row and "action" not in row for row in output)


def test_frozen_evaluation_joins_keys_and_checks_disjointness_and_support(monkeypatch):
    frozen, train, _ = frozen_fixture(monkeypatch)
    observed = examples(partition="evaluation")
    prediction = study.predict(frozen, observed)
    first = study.evaluate_frozen(frozen, prediction, observed)
    second = study.evaluate_frozen(frozen, list(reversed(prediction)), list(reversed(observed)))
    assert first == second
    assert first["eligible"]
    assert first["counts"]["evaluated"] == len(observed)
    with pytest.raises(ValueError, match="identities differ"):
        study.evaluate_frozen(frozen, prediction[:-1], observed)
    with pytest.raises(ValueError, match="Duplicate"):
        study.evaluate_frozen(frozen, [*prediction, prediction[0]], observed)
    with pytest.raises(ValueError, match="evaluation partition"):
        study.evaluate_frozen(frozen, study.predict(frozen, train), train)
    bad = deepcopy(prediction)
    bad[0]["freeze_id"] = "wrong"
    with pytest.raises(ValueError, match="frozen task"):
        study.evaluate_frozen(frozen, bad, observed)
    changed = [replace(observed[0], action=ACTIONS[1]), *observed[1:]]
    with pytest.raises(ValueError, match="inputs changed"):
        study.evaluate_frozen(frozen, prediction, changed)
    missing = [
        replace(row, target=None) if row.key.match == observed[0].key.match else row
        for row in observed
    ]
    result = study.evaluate_frozen(frozen, prediction, missing)
    assert result["counts"]["missing_target"] == 4
    assert result["counts"]["all"] == len(observed)


def test_unknown_income_route_is_unsupported_without_dropping_identity(monkeypatch):
    frozen, _, _ = frozen_fixture(monkeypatch)
    rows = examples(partition="evaluation", per_fold=1)
    rows[0] = replace(rows[0], target=None, action=None)
    predictions = study.predict(frozen, rows)
    assert len(predictions) == len(rows)
    assert predictions[0]["candidate"] is None
    assert predictions[0]["reasons"] == ["unknown_conditioning_action"]
    result = study.evaluate_frozen(frozen, predictions, rows)
    assert not result["eligible"]
    assert result["counts"]["missing_target"] == 1


def test_non_finite_prediction_and_duplicate_evaluation_records_are_rejected():
    rows = records()
    rows[0]["predictions"]["tree"] = float("nan")
    with pytest.raises(ValueError, match="Invalid prediction"):
        evaluation.compare(rows, task_spec("income_creep_30"), "tree")
    rows = records()
    with pytest.raises(ValueError, match="Duplicate"):
        evaluation.compare([*rows, rows[0]], task_spec("income_creep_30"), "tree")


# Teaching examples for the next design. There is no production candidate or new task.
def test_income_mean_and_median_trade_places_under_absolute_and_tail_loss():
    task = task_spec("income_neutral_30")
    anchors = examples(task.name, per_fold=3, cases=1)

    def fold_rows(fold):
        keys = [r.key for r in anchors if r.fold == fold]
        return [
            Example(k, fold, (None,) * 7, ((None,) * 7,) * 3, y, ACTIONS[0])
            for k, y in zip(keys, (0.0, 0.0, 120.0), strict=True)
        ]

    train, test = fold_rows(1), fold_rows(0)
    assert {r.key.match for r in train}.isdisjoint({r.key.match for r in test})
    state = models.fit_model(train, task, "mean", seed=191, max_iter=0)
    # Compute this illustration using only the training cases on the same route.
    midpoint = float(np.median([r.target for r in train]))
    pred = models.predict_model(state, [replace(r, target=None) for r in test], task)
    assert midpoint == 0 and pred.tolist() == [40, 40, 40]
    scores = [
        dict(
            key=vars(r.key),
            action=r.action,
            target=r.target,
            predictions={"mean": float(p), "training_median": midpoint},
        )
        for r, p in zip(test, pred, strict=True)
    ]
    a = evaluation.metrics(scores, task, "mean")
    b = evaluation.metrics(scores, task, "training_median")
    assert a["mae"] == pytest.approx(160 / 3)
    assert b["mae"] == 40
    assert (a["p90_absolute_error"], b["p90_absolute_error"]) == (80, 120)
    for name, expected in (("mean", 3200), ("training_median", 4800)):
        assert np.mean([(r["target"] - r["predictions"][name]) ** 2 for r in scores]) == expected
    assert not evaluation.support(scores, task)["eligible"]


def test_case_and_match_weighted_absolute_error_can_favor_opposite_constants():
    task = task_spec("income_neutral_30")
    # Two fixed forecasts, independent of the evaluation outcomes.
    rows = records(task.name, matches=3, cases=4)
    rows = [r for r in rows if r["key"]["match"] == 1 or r["key"]["t"] == 0]
    for row in rows:
        row["action"] = ACTIONS[0]
        row["target"] = 0.0 if row["key"]["match"] == 1 else 100.0
        row["predictions"] = {"low": 0.0, "high": 100.0}
    absolute = {k: [abs(r["target"] - r["predictions"][k]) for r in rows] for k in ("low", "high")}
    assert np.mean(absolute["low"]) < np.mean(absolute["high"])
    assert evaluation.metrics(rows, task, "low")["mae"] == pytest.approx(200 / 3)
    assert evaluation.metrics(rows, task, "high")["mae"] == pytest.approx(100 / 3)


def test_perfect_aggregate_calibration_can_hide_uninformative_risk():
    name = "risk_death_30"
    rows = records(name, matches=4, cases=1)
    # Constant risk is perfectly calibrated in aggregate and never distinguishes a case.
    for row, y, score in zip(rows, (1, 0, 0, 0), (0.8, 0.2, 0.2, 0.2), strict=True):
        row.update(action=None, target=y, predictions={"constant": 0.25, "variable": score})
    flat = evaluation.metrics(rows, task_spec(name), "constant")
    spread = evaluation.metrics(rows, task_spec(name), "variable")
    assert flat["ece"] == 0 and flat["brier"] == 0.1875
    assert spread["ece"] == pytest.approx(0.2)
    assert spread["brier"] == pytest.approx(0.04)
    assert spread["log_loss"] < flat["log_loss"]
    assert not evaluation.support(rows, task_spec(name))["eligible"]


def test_route_means_reverse_with_a_change_in_resource_mix():
    # Resource level is known at the anchor. No episode has two realized outcomes.
    task = task_spec("income_creep_30")
    anchors = [r for r in examples(task.name, per_fold=8, cases=1) if r.fold == 1]
    observed = (
        [(ACTIONS[0], 0, 20)] * 3
        + [(ACTIONS[0], 1, 100), (ACTIONS[1], 0, 10)]
        + [(ACTIONS[1], 1, 90)] * 3
    )
    rows = [
        Example(r.key, r.fold, (None,) * 7, ((None,) * 7,) * 3, y, route)
        for r, (route, _, y) in zip(anchors, observed, strict=True)
    ]

    def means(cases):
        return models.fit_model(cases, task, "mean", seed=191, max_iter=0)["means"]

    assert means(rows) == {"stay_lane": 40.0, "move_to_jungle": 70.0}
    for level in (0, 1):
        group = [r for r, (_, resource, _) in zip(rows, observed, strict=True) if resource == level]
        by_action = means(group)
        assert by_action["stay_lane"] - by_action["move_to_jungle"] == 10
