"""Hand-constructed fitted states; this suite never performs optimization."""

import copy
import json
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from dota_items.contracts.review_study import task_spec
from dota_items.modeling.awareness.review_study_inference import (
    backend_ids,
    from_legacy_state,
    make_state,
    predict,
    raw_scores,
    validate_state,
)


def sequence_model(*, income=False):
    return {
        "kind": "sequence",
        "output": "income" if income else "probability",
        "condition_on_action": income,
        "static_scale": {"median": [0.0] * 7, "scale": [1.0] * 7},
        "sequence_scale": {"median": [0.0] * 7, "scale": [1.0] * 7},
        "parameters": [0.0] * (256 if income else 255),
        "target_mean": 10.0 if income else 0.0,
        "target_scale": 2.0 if income else 1.0,
    }


def example(*, action="stay_lane"):
    return SimpleNamespace(
        static=(1.0, None, 3.0, 4.0, 5.0, 6.0, 7.0), sequence=((None,) * 7,) * 3, action=action
    )


def constant(value, output, *, conditioned=True):
    return {
        "kind": "constant",
        "output": output,
        "condition_on_action": conditioned,
        "value": value,
    }


def tree(backend_id, output="income", *, conditioned=True):
    return {
        "kind": "tree",
        "output": output,
        "condition_on_action": conditioned,
        "backend_id": backend_id,
        "input_columns": [0, 7, 27] + ([28] if conditioned else []),
    }


def test_sequence_raw_logits_and_composite_equations():
    model = sequence_model()
    model["parameters"][-1] = 2.0
    state = make_state("risk_death_30", "sequence", model)
    np.testing.assert_equal(raw_scores(state, [example()]), [2.0])
    np.testing.assert_allclose(predict(state, [example()]), [1 / (1 + np.exp(-2))])
    calibrated = make_state(
        "risk_death_30",
        "calibrated_sequence",
        {"kind": "calibrated_sequence", "base": model, "a": 2.0, "b": -1.0},
    )
    np.testing.assert_equal(raw_scores(calibrated, [example()]), [2.0])
    np.testing.assert_allclose(predict(calibrated, [example()]), [1 / (1 + np.exp(-3))])
    two_stage = make_state(
        "income_neutral_30",
        "two_stage_tree",
        {
            "kind": "two_stage_tree",
            "occurrence": tree("probability", "probability"),
            "positive": tree("income", "income"),
        },
    )
    np.testing.assert_equal(
        predict(
            two_stage,
            [example()],
            backend_predict=lambda identity, design, output: [
                0.6 if output == "probability" else 100
            ],
        ),
        [60],
    )


@pytest.mark.parametrize("task_name", ["risk_death_30", "income_neutral_30"])
def test_manual_legacy_sequence_matches_frozen_forward_without_fitting(task_name):
    from dota_items.modeling.awareness.review_study_models import predict_model

    task = task_spec(task_name)
    model = sequence_model(income=task.kind == "income")
    generator = np.random.default_rng(421)
    parameters = generator.normal(size=len(model["parameters"])) * 0.1
    legacy = {
        "kind": "sequence",
        "family": "sequence",
        "task": task.name,
        "static_scale": {
            "median": np.arange(7, dtype=float),
            "scale": np.arange(1, 8, dtype=float),
        },
        "sequence_scale": {
            "median": np.arange(7, dtype=float),
            "scale": np.arange(1, 8, dtype=float),
        },
        "parameters": parameters,
        "target_mean": model["target_mean"],
        "target_scale": model["target_scale"],
        "diagnostics": {"eligible": True, "success": True},
    }
    rows = [example(), example(action="move_to_jungle")]
    rows[1].sequence = ((1.0, 2.0, None, 4.0, 5.0, 6.0, 100.0),) * 3
    state = from_legacy_state(legacy, task)
    np.testing.assert_allclose(
        predict(state, rows), predict_model(legacy, rows, task), rtol=0, atol=0
    )
    parameters[:] = 55
    assert state["model"]["parameters"] != parameters.tolist()


def test_prediction_cannot_read_future_targets_or_unconditional_actual_action():
    class Decision:
        static = (0.0,) * 7
        sequence = ((0.0,) * 7,) * 3

        def __getattr__(self, name):
            raise AssertionError(f"Inference tried reading unavailable field: {name}")

    state = make_state("risk_death_30", "sequence", sequence_model())
    assert predict(state, [Decision()]).tolist() == [0.5]
    assert raw_scores(state, [Decision()]).tolist() == [0]
    assert predict(state, []).tolist() == []


def test_tree_backend_identity_and_selected_design_are_explicit():
    model = {
        "kind": "two_stage_tree",
        "occurrence": tree("occurrence", "probability"),
        "positive": tree("amount"),
    }
    state = make_state("income_neutral_30", "two_stage_tree", model)
    calls = []

    def resolve(identity, design, output):
        calls.append((identity, design.copy(), output))
        return [0.6 if output == "probability" else 100.0] * len(design)

    assert backend_ids(state) == ("amount", "occurrence")
    assert predict(state, [example(action="move_to_jungle")], backend_predict=resolve).tolist() == [
        60
    ]
    assert [(call[0], call[2]) for call in calls] == [
        ("occurrence", "probability"),
        ("amount", "income"),
    ]
    np.testing.assert_equal(calls[0][1], [[1, np.nan, np.nan, 1]])
    with pytest.raises(ValueError, match="authenticated backend"):
        predict(state, [example()])


@pytest.mark.parametrize("invalid", [[float("nan")], [1.5], [[0.5]], []])
def test_bad_tree_probability_output_fails(invalid):
    state = make_state("risk_death_30", "tree", tree("risk", "probability", conditioned=False))
    with pytest.raises(ValueError):
        predict(state, [example()], backend_predict=lambda *args: invalid)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda s: s.update(extra=1),
        lambda s: s.update(schema="review-study-state/1"),
        lambda s: s.update(task="unknown"),
        lambda s: s["model"].update(extra=1),
        lambda s: s["model"].update(parameters=[0.0] * 254),
        lambda s: s["model"]["parameters"].__setitem__(0, float("nan")),
        lambda s: s["model"]["parameters"].__setitem__(0, True),
        lambda s: s["model"]["static_scale"]["scale"].__setitem__(0, 0),
        lambda s: s["model"].update(target_scale=2),
        lambda s: s["model"].update(condition_on_action=0),
    ],
)
def test_state_fields_shapes_and_ranges_are_strict(mutation):
    state = make_state("risk_death_30", "sequence", sequence_model())
    mutation(state)
    with pytest.raises(ValueError):
        validate_state(state)


@pytest.mark.parametrize("columns", [[0, 0], [28], [-1], [True], [], [1, 0]])
def test_invalid_backend_columns_rejected(columns):
    model = tree("risk", "probability", conditioned=False)
    model["input_columns"] = columns
    with pytest.raises(ValueError):
        make_state("risk_death_30", "tree", model)


def test_legacy_conversion_requires_eligibility_and_separate_tree_binding():
    task = task_spec("income_neutral_30")
    legacy = {
        "task": task.name,
        "family": "tree",
        "kind": "tree",
        "backend": object(),
        "input_columns": [0],
        "diagnostics": {"eligible": True},
    }
    with pytest.raises(ValueError, match="separately bound"):
        from_legacy_state(legacy, task)
    assert backend_ids(from_legacy_state(legacy, task, backend_id="tree-1")) == ("tree-1",)
    legacy["diagnostics"]["eligible"] = False
    with pytest.raises(ValueError, match="successful fit"):
        from_legacy_state(legacy, task, backend_id="tree-1")


def test_state_is_detached_and_json_roundtrippable():
    state = make_state("risk_death_30", "sequence", sequence_model())
    validated = validate_state(state)
    assert json.loads(json.dumps(validated, allow_nan=False)) == validated
    original = copy.deepcopy(state)
    validated["model"]["parameters"][0] = 999
    assert state == original


def test_two_stage_state_cannot_bypass_candidate_rules_with_constant_fallback():
    with pytest.raises(ValueError, match="component model kind"):
        make_state(
            "income_neutral_30",
            "two_stage_tree",
            {
                "kind": "two_stage_tree",
                "occurrence": constant(0.6, "probability"),
                "positive": tree("amount"),
            },
        )


@pytest.mark.parametrize("calibrated", [False, True])
def test_overflowing_finite_parameters_cannot_saturate_into_a_valid_probability(calibrated):
    model = sequence_model()
    model["parameters"][240] = 1e308
    model["parameters"][-1] = 1e308
    state = make_state("risk_death_30", "sequence", model)
    if calibrated:
        state = make_state(
            "risk_death_30",
            "calibrated_sequence",
            {"kind": "calibrated_sequence", "base": model, "a": 1.0, "b": 0.0},
        )
    with pytest.raises(ValueError, match="Non-finite"):
        predict(state, [example()])
    with pytest.raises(ValueError, match="Non-finite"):
        raw_scores(state, [example()])


def test_calibration_affine_overflow_and_invalid_features_are_rejected():
    model = sequence_model()
    model["parameters"][-1] = 2.0
    state = make_state(
        "risk_death_30",
        "calibrated_sequence",
        {"kind": "calibrated_sequence", "base": model, "a": 1e308, "b": 0.0},
    )
    with pytest.raises(ValueError, match="calibration logits"):
        predict(state, [example()])
    invalid = example()
    invalid.static = (float("nan"),) + (0.0,) * 6
    with pytest.raises(ValueError):
        predict(make_state("risk_death_30", "sequence", model), [invalid])


@pytest.mark.parametrize("composite", [False, True])
def test_nonfinite_income_backend_output_is_rejected_before_nonnegative_clip(composite):
    state = make_state("income_neutral_30", "tree", tree("amount"))
    if composite:
        state = make_state(
            "income_neutral_30",
            "two_stage_tree",
            {
                "kind": "two_stage_tree",
                "occurrence": tree("occurrence", "probability"),
                "positive": tree("amount"),
            },
        )
    with pytest.raises(ValueError, match="finite number"):
        predict(
            state,
            [example()],
            backend_predict=lambda identity, design, output: [
                0.6 if output == "probability" else -np.inf
            ],
        )
    assert predict(
        state,
        [example()],
        backend_predict=lambda identity, design, output: [0.6 if output == "probability" else -1.0],
    ).tolist() == [0.0]


def test_nonfinite_income_inverse_scaling_is_rejected_before_nonnegative_clip():
    model = sequence_model(income=True)
    model["parameters"][-1] = -1e308
    state = make_state("income_neutral_30", "sequence", model)
    with pytest.raises(ValueError, match="income scaling"):
        predict(state, [example()])
    model["parameters"][-1] = -100
    assert predict(make_state("income_neutral_30", "sequence", model), [example()]).tolist() == [
        0.0
    ]


def test_fresh_process_predicts_with_optimizer_training_and_sklearn_imports_blocked():
    code = """
import sys
from importlib.abc import MetaPathFinder
class Block(MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        blocked = ("scipy.optimize", "sklearn",
                   "dota_items.modeling.awareness.review_study_models",
                   "dota_items.modeling.awareness.review_study_training",
                   "dota_items.modeling.awareness.review_study_candidates")
        if fullname.startswith(blocked):
            raise AssertionError("Forbidden inference dependency: " + fullname)
sys.meta_path.insert(0, Block())
from types import SimpleNamespace
from dota_items.modeling.awareness.review_study_inference import make_state, predict, raw_scores
scale = {"median": [0.0]*7, "scale": [1.0]*7}
base = {"kind":"sequence", "output":"probability", "condition_on_action":False,
        "static_scale":scale,"sequence_scale":scale,"parameters":[0.0]*255,"target_mean":0.,"target_scale":1.}
state = make_state("risk_death_30", "calibrated_sequence",
                   {"kind":"calibrated_sequence", "base":base,"a":2.,"b":0.})
row = SimpleNamespace(static=(0.,)*7, sequence=((0.,)*7,)*3)
assert predict(state,[row]).tolist() == [.5]
assert raw_scores(state,[row]).tolist() == [0.]
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
