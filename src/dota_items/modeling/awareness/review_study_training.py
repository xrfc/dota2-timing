"""Explicit numerical learner for the versioned candidate engineering API.

Importing this module does not import an optimizer or sklearn. Actual fitting is
an explicit call; the caller remains responsible for research authorization.
The legacy numerical implementation is reused lazily without editing its frozen
source. Composite sequencing and split isolation live in review_study_candidates.
"""

from dataclasses import replace

import numpy as np

from dota_items.modeling.awareness.review_study_candidates import CalibrationFit, ComponentFit
from dota_items.modeling.awareness.review_study_inference import from_legacy_component


class NumericalLearner:
    """Own in-memory fitted tree backends; no model loading or artifact writing."""

    def __init__(self):
        self.backends = {}
        self._fit_index = 0

    def fit_component(self, rows, task, component, *, seed):
        from dota_items.modeling.awareness.review_study_models import fit_model

        family = component.family
        if family not in ("mean", "tree_classifier", "tree_regressor", "sequence"):
            raise ValueError("Component is not a base numerical learner")
        output = "probability" if family == "tree_classifier" or task.kind != "income" else "income"
        component_task = replace(task, kind="risk") if component.role == "nonzero" else task
        legacy = fit_model(
            rows,
            component_task,
            family="tree" if family.startswith("tree_") else family,
            seed=seed,
            max_iter=component.max_iter,
        )
        if legacy["diagnostics"].get("eligible") is not True:
            return ComponentFit({}, dict(legacy["diagnostics"]))
        backend_id = None
        if legacy["kind"] == "tree":
            self._fit_index += 1
            backend_id = f"{task.name}:{component.role}:{self._fit_index}"
        model = from_legacy_component(
            legacy,
            output=output,
            condition_on_action=task.condition_on_action,
            backend_id=backend_id,
        )
        if backend_id is not None:
            self.backends[backend_id] = legacy["backend"]
        return ComponentFit(model, dict(legacy["diagnostics"]))

    def fit_sigmoid(self, scores, targets, component, *, seed):
        from scipy.optimize import minimize
        from scipy.special import expit

        if component.family != "sigmoid" or component.role != "calibration":
            raise ValueError("Expected the registered sigmoid component")
        scores, targets = np.asarray(scores, dtype=float), np.asarray(targets, dtype=float)
        if (
            scores.ndim != 1
            or scores.shape != targets.shape
            or not np.isfinite(scores).all()
            or not np.isfinite(targets).all()
            or set(targets.tolist()) != {0, 1}
        ):
            raise ValueError("Sigmoid fitting requires complete finite OOF scores and both classes")

        def objective(parameters):
            logits = parameters[0] * scores + parameters[1]
            loss = np.mean(np.logaddexp(0, logits) - targets * logits)
            difference = expit(logits) - targets
            gradient = np.asarray([np.mean(difference * scores), np.mean(difference)])
            return float(loss), gradient

        result = minimize(
            objective,
            np.asarray([1.0, 0.0]),
            method="L-BFGS-B",
            jac=True,
            options={"maxiter": component.max_iter, "ftol": 1e-8},
        )
        parameters = np.asarray(result.x, dtype=float)
        loss, gradient = objective(parameters)
        eligible = bool(
            result.success
            and 0 <= result.nit <= component.max_iter
            and parameters.shape == (2,)
            and np.isfinite(parameters).all()
            and np.isfinite(loss)
            and np.isfinite(gradient).all()
        )
        diagnostics = {
            "eligible": eligible,
            "success": bool(result.success),
            "iterations": int(result.nit),
            "max_iter": component.max_iter,
            "seed": seed,
            "loss": loss,
            "message": str(result.message),
        }
        return CalibrationFit(float(parameters[0]), float(parameters[1]), diagnostics)

    def predict_backend(self, backend_id, design, output):
        if backend_id not in self.backends:
            raise ValueError("Unknown fitted backend identity")
        backend = self.backends[backend_id]
        if output == "probability":
            if np.asarray(backend.classes_).tolist() != [0, 1]:
                raise ValueError("Tree backend class ordering differs")
            return backend.predict_proba(design)[:, 1]
        if output != "income":
            raise ValueError("Unknown tree backend output")
        return backend.predict(design)
