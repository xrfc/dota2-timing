"""Spy adapters only: no real numerical fitting is executed in these tests."""

import subprocess
import sys
from dataclasses import replace
from types import ModuleType, SimpleNamespace

import numpy as np
import pytest

from dota_items.contracts.review_study import CaseKey, Example, fold_for, task_spec
from dota_items.contracts.review_study_versions import candidate_spec
from dota_items.modeling.awareness.review_study_training import NumericalLearner


def test_legacy_nonzero_adapter_preserves_conditioning_and_fixed_config(monkeypatch):
    calls = []

    class Backend:
        classes_ = np.asarray([0.0, 1.0])

        def fit(self, *args, **kwargs):
            raise AssertionError("Prediction must never call fit")

        def predict_proba(self, design):
            return np.asarray([[0.4, 0.6]] * len(design))

        def predict(self, design):
            return np.full(len(design), 100)

    def fit_model(rows, task, family, *, seed, max_iter):
        calls.append((rows, task, family, seed, max_iter))
        return {
            "kind": "tree",
            "backend": Backend(),
            "input_columns": [0, 28],
            "diagnostics": {"eligible": True, "iterations": max_iter, "max_iter": max_iter},
        }

    stub = ModuleType("dota_items.modeling.awareness.review_study_models")
    stub.fit_model = fit_model
    monkeypatch.setitem(sys.modules, stub.__name__, stub)
    learner = NumericalLearner()
    task = task_spec("income_neutral_30")
    component = candidate_spec("two_stage_tree", task.name).components[0]
    row = Example(
        CaseKey(1, "synthetic", 0), fold_for(1), (0.0,) * 7, ((0.0,) * 7,) * 3, 1.0, "stay_lane"
    )
    fitted = learner.fit_component([row], task, component, seed=193)
    assert calls == [([row], replace(task, kind="risk"), "tree", 193, 100)]
    assert fitted.model["condition_on_action"] is True
    assert fitted.model["output"] == "probability"
    identifier = fitted.model["backend_id"]
    assert learner.predict_backend(identifier, np.zeros((1, 2)), "probability").tolist() == [0.6]
    assert learner.predict_backend(identifier, np.zeros((1, 2)), "income").tolist() == [100]
    learner.backends[identifier].classes_ = np.asarray([1, 0])
    with pytest.raises(ValueError, match="class ordering"):
        learner.predict_backend(identifier, np.zeros((1, 2)), "probability")
    with pytest.raises(ValueError, match="identity"):
        learner.predict_backend("wrong", np.zeros((1, 2)), "income")


@pytest.mark.parametrize(
    "success, iterations, eligible", [(True, 5, True), (False, 1000, False), (True, 1001, False)]
)
def test_sigmoid_adapter_fixed_objective_and_failure_diagnostics(
    monkeypatch, success, iterations, eligible
):
    import scipy.optimize

    calls = []

    def minimize(objective, initial, *, method, jac, options):
        calls.append((initial.copy(), method, jac, options))
        loss, gradient = objective(np.asarray([0.0, 0.0]))
        assert loss == pytest.approx(np.log(2))
        np.testing.assert_equal(gradient, [-0.5, 0.0])
        return SimpleNamespace(
            x=np.asarray([1.0, -0.5]), success=success, nit=iterations, message="spy only"
        )

    monkeypatch.setattr(scipy.optimize, "minimize", minimize)
    component = candidate_spec("calibrated_sequence", "risk_death_30").components[1]
    result = NumericalLearner().fit_sigmoid([-1.0, 1.0], [0.0, 1.0], component, seed=191)
    assert result.diagnostics["eligible"] is eligible
    assert result.diagnostics["iterations"] == iterations
    assert result.diagnostics["max_iter"] == component.max_iter
    assert result.a == 1 and result.b == -0.5
    initial, method, jac, options = calls[0]
    np.testing.assert_equal(initial, [1.0, 0.0])
    assert (method, jac, options) == ("L-BFGS-B", True, {"maxiter": 1000, "ftol": 1e-8})


@pytest.mark.parametrize(
    "scores, targets",
    [
        ([0.0, float("nan")], [0.0, 1.0]),
        ([0.0], [1.0]),
        ([[0.0, 1.0]], [0.0, 1.0]),
        ([0.0, 1.0], [0.0]),
    ],
)
def test_invalid_sigmoid_training_inputs_rejected_before_optimizer(monkeypatch, scores, targets):
    import scipy.optimize

    def forbidden(*args, **kwargs):
        raise AssertionError("Invalid training input reached optimizer")

    monkeypatch.setattr(scipy.optimize, "minimize", forbidden)
    component = candidate_spec("calibrated_sequence", "risk_death_30").components[1]
    with pytest.raises(ValueError, match="OOF scores"):
        NumericalLearner().fit_sigmoid(scores, targets, component, seed=191)


def test_importing_training_adapter_does_not_import_training_dependencies():
    code = """
import sys
from importlib.abc import MetaPathFinder
class Block(MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        blocked = ("scipy.optimize", "sklearn",
                   "dota_items.modeling.awareness.review_study_models")
        if fullname.startswith(blocked):
            raise AssertionError("Eager fitting dependency: " + fullname)
sys.meta_path.insert(0, Block())
from dota_items.modeling.awareness.review_study_training import NumericalLearner
assert NumericalLearner().backends == {}
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
