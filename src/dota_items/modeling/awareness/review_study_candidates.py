"""Fixed candidate orchestration with an explicit, injected learner.

This engineering API does not read study files, authorize real fitting, select a
winner, or open evaluation data. The registered plan owns folds, seeds and fit
budgets. An unsuccessful component invalidates the complete candidate.
"""

from collections import Counter
from dataclasses import dataclass, replace
from hashlib import sha256

import numpy as np

from dota_items.contracts.review_study import ACTIONS, partition_for, task_spec, validate_example
from dota_items.contracts.review_study_versions import (
    canonical_bytes,
    fit_counts,
    fit_seed,
    training_plan,
    validate_candidate_spec,
)
from dota_items.modeling.awareness.review_study_inference import make_state, predict, raw_scores


@dataclass(frozen=True)
class ComponentFit:
    model: dict
    diagnostics: dict


@dataclass(frozen=True)
class CalibrationFit:
    a: float
    b: float
    diagnostics: dict


@dataclass(frozen=True)
class FittedCandidate:
    state: dict
    trace: tuple[dict, ...]
    planned_fit_counts: dict
    unknown_targets: int


class CandidateFitError(ValueError):
    def __init__(self, message, *, trace=()):
        super().__init__(message)
        self.trace = tuple(trace)


def _examples(spec, examples):
    validate_candidate_spec(spec)
    task = task_spec(spec.task_name)
    rows = tuple(examples)
    seen = set()
    for row in rows:
        validate_example(row, task)
        if partition_for(row.key.match) != "development":
            raise ValueError("Candidate fitting accepts development matches only")
        if row.key in seen:
            raise ValueError("Duplicate candidate case identity")
        seen.add(row.key)
    if not rows:
        raise ValueError("Candidate input is empty")
    return task, rows


def _binary_support(rows):
    if {row.target for row in rows} != {0, 1}:
        raise ValueError("Each binary training pool must contain both classes")


def _eligible(result, expected):
    if type(result) is not expected or type(result.diagnostics) is not dict:
        raise ValueError("Learner returned an invalid fitted component")
    if result.diagnostics.get("eligible") is not True:
        raise ValueError("Component fit was not eligible")
    if result.diagnostics.get("success", True) is not True:
        raise ValueError("Component optimizer did not converge")
    if result.diagnostics.get("converged") is False:
        raise ValueError("Component optimizer did not converge")
    return result


def _iteration_budget(diagnostics, component, *, fixed=False):
    iterations = diagnostics.get("iterations")
    if (
        type(iterations) is not int
        or type(diagnostics.get("max_iter")) is not int
        or diagnostics["max_iter"] != component.max_iter
        or not 0 <= iterations <= component.max_iter
        or fixed
        and iterations != component.max_iter
    ):
        raise ValueError("Component did not respect its registered iteration budget")


def fit_candidate(spec, examples, *, learner, outer_fold=None):
    """Fit one outer training pool, or the final pool when outer_fold is None.

    Learners implement fit_component(rows, task, component, seed=...),
    fit_sigmoid(scores, targets, component, seed=...), and optionally
    predict_backend(id, design, output). They receive only their training pool.
    No previously generated global OOF scores can enter this interface.
    """
    task, population = _examples(spec, examples)
    fit_seed(outer_fold=outer_fold)  # Validate before indexing the registered plan.
    if outer_fold is not None and any(row.fold == outer_fold for row in population):
        raise ValueError("Outer validation matches must not enter candidate training")
    rows = tuple(row for row in population if row.target is not None)
    trace = []
    components = {component.role: component for component in spec.components}
    plan = training_plan(
        spec, sorted({row.key.match for row in population}), final=outer_fold is None
    )
    fold = plan["folds"][0 if outer_fold is None else outer_fold]

    def component_fit(training, component, *, seed, inner_fold=None):
        if spec.name in ("two_stage_tree", "calibrated_sequence") and not (
            task.condition_on_action
            or any(
                value is not None
                for row in training
                for value in (*row.static, *(value for frame in row.sequence for value in frame))
            )
        ):
            raise ValueError("Component training requires observed input features")
        trace.append(
            {
                "role": component.role,
                "family": component.family,
                "max_iter": component.max_iter,
                "seed": seed,
                "outer_fold": outer_fold,
                "inner_fold": inner_fold,
                "train_matches": sorted({row.key.match for row in training}),
                "train_cases": len(training),
                "train_case_keys": [(row.key.match, row.key.hero, row.key.t) for row in training],
                "target_counts": dict(Counter(row.target for row in training)),
            }
        )
        try:
            result = learner.fit_component(training, task, component, seed=seed)
        except Exception as exc:
            trace[-1]["error"] = str(exc)
            if type(getattr(exc, "diagnostics", None)) is dict:
                trace[-1]["diagnostics"] = dict(exc.diagnostics)
            raise
        if type(result) is ComponentFit:
            trace[-1]["diagnostics"] = dict(result.diagnostics)
        result = _eligible(result, ComponentFit)
        if result.model.get("kind") == "tree":
            _iteration_budget(result.diagnostics, component, fixed=True)
        if result.model.get("kind") == "sequence":
            if result.diagnostics.get("success") is not True:
                raise ValueError("Sequence component requires successful optimizer diagnostics")
            _iteration_budget(result.diagnostics, component)
        trace[-1]["model_sha256"] = sha256(canonical_bytes(result.model)).hexdigest()
        return result.model

    try:
        if not rows:
            raise ValueError("Candidate has no known targets")
        if spec.name == "two_stage_tree":
            positive = tuple(row for row in rows if row.target > 0)
            nonzero = tuple(replace(row, target=float(row.target > 0)) for row in rows)
            _binary_support(nonzero)
            if len(positive) < 40:
                raise ValueError("Positive stage requires at least 40 known positive targets")
            if any(not any(row.action == action for row in positive) for action in ACTIONS):
                raise ValueError("Both routes require positive training support")
            occurrence = component_fit(nonzero, components["nonzero"], seed=fold["base_seed"])
            amount = component_fit(positive, components["positive"], seed=fold["base_seed"])
            if occurrence.get("kind") != "tree" or amount.get("kind") != "tree":
                raise ValueError("Two-stage fits cannot substitute constant fallback models")
            model = {"kind": "two_stage_tree", "occurrence": occurrence, "positive": amount}
        elif spec.requires_raw_scores:
            _binary_support(rows)
            scores_by_key = {}
            for inner in fold["inner_folds"]:
                training_matches = set(inner["train_matches"])
                score_matches = set(inner["score_matches"])
                training = tuple(row for row in rows if row.key.match in training_matches)
                scoring = tuple(row for row in rows if row.key.match in score_matches)
                _binary_support(training)
                if not scoring:
                    raise ValueError("Calibration inner scoring fold has no known targets")
                model = component_fit(
                    training, components["base"], seed=inner["seed"], inner_fold=inner["fold"]
                )
                state = make_state(task.name, "sequence", model)
                scores = raw_scores(state, scoring)
                for row, score in zip(scoring, scores, strict=True):
                    if row.key in scores_by_key:
                        raise ValueError("Duplicate inner OOF case")
                    scores_by_key[row.key] = float(score)
            if set(scores_by_key) != {row.key for row in rows}:
                raise ValueError("Inner OOF scores do not cover every calibration case")
            scores = np.asarray([scores_by_key[row.key] for row in rows])
            targets = np.asarray([row.target for row in rows])
            calibration = components["calibration"]
            trace.append(
                {
                    "role": calibration.role,
                    "family": calibration.family,
                    "max_iter": calibration.max_iter,
                    "seed": fold["base_seed"],
                    "outer_fold": outer_fold,
                    "inner_fold": None,
                    "train_matches": sorted({row.key.match for row in rows}),
                    "train_cases": len(rows),
                }
            )
            try:
                calibrated = learner.fit_sigmoid(
                    scores, targets, calibration, seed=fold["base_seed"]
                )
            except Exception as exc:
                trace[-1]["error"] = str(exc)
                if type(getattr(exc, "diagnostics", None)) is dict:
                    trace[-1]["diagnostics"] = dict(exc.diagnostics)
                raise
            if type(calibrated) is CalibrationFit:
                trace[-1]["diagnostics"] = dict(calibrated.diagnostics)
            calibrated = _eligible(calibrated, CalibrationFit)
            if calibrated.diagnostics.get("success") is not True:
                raise ValueError("Sigmoid component requires successful optimizer diagnostics")
            _iteration_budget(calibrated.diagnostics, calibration)
            trace[-1]["oof_case_keys"] = [(row.key.match, row.key.hero, row.key.t) for row in rows]
            trace[-1]["oof_scores"] = scores.tolist()
            make_state(
                task.name,
                spec.name,
                {
                    "kind": "calibrated_sequence",
                    "base": model,
                    "a": calibrated.a,
                    "b": calibrated.b,
                },
            )
            base = component_fit(rows, components["base"], seed=fold["base_seed"])
            model = {
                "kind": "calibrated_sequence",
                "base": base,
                "a": calibrated.a,
                "b": calibrated.b,
            }
        else:
            model = component_fit(rows, components["base"], seed=fold["base_seed"])
        state = make_state(task.name, spec.name, model)
        expected = fit_counts(spec, final=True)
        if dict(Counter(item["family"] for item in trace)) != expected:
            raise ValueError("Executed fitting operations differ from the fixed candidate budget")
    except Exception as exc:
        raise CandidateFitError(str(exc), trace=trace) from exc
    return FittedCandidate(state, tuple(trace), expected, len(population) - len(rows))


def cross_validate_candidate(spec, examples, *, learner):
    """Run the registered outer five folds; return diagnostics, never a promotion."""
    task, population = _examples(spec, examples)
    plan = training_plan(spec, sorted({row.key.match for row in population}))
    records, fold_results, trace = [], [], []
    eligible = True
    for fold in plan["folds"]:
        training_matches = set(fold["train_matches"])
        validation_matches = set(fold["validation_matches"])
        training = tuple(row for row in population if row.key.match in training_matches)
        validation = tuple(
            row
            for row in population
            if row.key.match in validation_matches and row.target is not None
        )
        fitted = None
        error = None
        values = [None] * len(validation)
        try:
            if not validation:
                raise ValueError("Outer validation fold has no known targets")
            fitted = fit_candidate(spec, training, learner=learner, outer_fold=fold["outer_fold"])
            trace.extend(fitted.trace)
            values = predict(
                fitted.state, validation, backend_predict=getattr(learner, "predict_backend", None)
            ).tolist()
        except Exception as exc:
            if isinstance(exc, CandidateFitError):
                trace.extend(exc.trace)
            eligible = False
            error = str(exc)
        fold_results.append(
            {"outer_fold": fold["outer_fold"], "eligible": error is None, "error": error}
        )
        records.extend(
            {"key": row.key, "fold": row.fold, "target": row.target, "prediction": value}
            for row, value in zip(validation, values, strict=True)
        )
    expected = fit_counts(spec)
    if eligible and dict(Counter(item["family"] for item in trace)) != expected:
        raise CandidateFitError(
            "Outer execution differs from the registered fit budget", trace=trace
        )
    return {
        "status": "engineering-only",
        "task": task.name,
        "candidate": spec.name,
        "eligible": eligible,
        "folds": fold_results,
        "records": records,
        "trace": trace,
        "planned_fit_counts": expected,
        "unknown_targets": sum(row.target is None for row in population),
    }
