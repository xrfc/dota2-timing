"""Probe route dependence without fitting or loading any study artifacts."""

import numpy as np
import pytest

from dota_items.contracts.review_study import (
    ACTIONS,
    SEQUENCE_FEATURES,
    STATIC_FEATURES,
    CaseKey,
    Example,
    fold_for,
    task_spec,
)
from dota_items.modeling.awareness import review_study_inference as inference
from dota_items.modeling.awareness.review_study_models import predict_model


def paired_inputs():
    # Only the proposed route varies within a pair. No outcome is supplied.
    rows = []
    for match, distance in enumerate((100, 300, 500, 700), 100):
        key = CaseKey(match, "hero", 900)
        static = (900, distance, 3, 0.75, 200, None, 0)
        history = tuple((1, 600, 400, 2, 0, -4000, distance + lag) for lag in (100, 50, 0))
        for action in ACTIONS:
            rows.append(Example(key, fold_for(match), static, history, None, action))
    return rows


def manual_state(task, parameters):
    # Standardized front distances span -3, -1, 1, 3 in the current observation.
    def scale(features, name):
        center = np.zeros(len(features))
        center[features.index(name)] = 400
        return {"median": center, "scale": np.full(len(features), 100.0)}

    return dict(
        kind="sequence",
        family="sequence",
        task=task.name,
        static_scale=scale(STATIC_FEATURES, "front_distance"),
        sequence_scale=scale(SEQUENCE_FEATURES, "wave_front_distance"),
        parameters=parameters,
        target_mean=100.0,
        target_scale=10.0,
        diagnostics={"eligible": True},
    )


def read_both(task, parameters):
    rows = paired_inputs()
    original = manual_state(task, parameters)
    converted = inference.from_legacy_state(original, task)
    first = predict_model(original, rows, task)
    second = inference.predict(converted, rows)
    np.testing.assert_allclose(first, second, rtol=0, atol=1e-12)
    return first.reshape(-1, 2).T


@pytest.mark.parametrize("name", ["income_creep_30", "income_neutral_30"])
@pytest.mark.parametrize(
    "weight, expected_difference",
    [
        (2, [0, 10, 20, 20]),
        (0, [0, 0, 0, 0]),
        (-2, [0, 0, -10, -20]),
    ],
)
def test_clipping_can_tie_or_shrink_but_never_reverse_a_route_gap(
    name, weight, expected_difference
):
    assert ACTIONS == ("stay_lane", "move_to_jungle")
    parameters = np.zeros(256)
    # The head ends in standardized static features, missing flags, route and bias.
    offset = len(parameters) - 2 * len(STATIC_FEATURES) - 2
    parameters[offset + STATIC_FEATURES.index("front_distance")] = 1
    parameters[-2:] = weight, -10
    lane, jungle = read_both(task_spec(name), parameters)
    np.testing.assert_equal(lane, [0, 0, 10, 30])
    np.testing.assert_equal(jungle - lane, expected_difference)


def test_nonlinear_history_changes_both_estimates_by_the_same_amount():
    parameters = np.random.default_rng(191).normal(0, 0.1, 256)
    # Remove every static feature. All state variation must now come from the sequence.
    parameters[-2 * len(STATIC_FEATURES) - 2 :] = 0
    parameters[-2] = -1.5
    lane, jungle = read_both(task_spec("income_creep_30"), parameters)
    assert np.ptp(lane) > 0.01 and np.all(jungle > 0)
    np.testing.assert_allclose(jungle - lane, -15.0, rtol=0, atol=1e-12)


def test_conditional_tree_input_can_express_a_reversal_with_an_interaction():
    # Hand-picked leaves illustrate representation only, never observed alternatives.
    route_column = len(STATIC_FEATURES) + 3 * len(SEQUENCE_FEATURES)
    model = dict(
        kind="tree",
        output="income",
        condition_on_action=True,
        input_columns=[STATIC_FEATURES.index("front_distance"), route_column],
        backend_id="synthetic",
    )

    def split(identity, design, output):
        assert (identity, output) == ("synthetic", "income")
        distance, action = design.T
        leaves = np.array([[80, 40], [30, 70]])
        return leaves[(distance > 400).astype(int), action.astype(int)]

    state = inference.make_state("income_creep_30", "tree", model)
    amounts = inference.predict(state, paired_inputs(), backend_predict=split)
    lane, jungle = amounts.reshape(-1, 2).T
    np.testing.assert_equal(jungle - lane, [-40, -40, 40, 40])


def test_one_fixed_interaction_can_reverse_two_conditional_readings():
    """Handwritten parameters. No observed outcome, optimizer or artifact."""
    rows = paired_inputs()
    column = STATIC_FEATURES.index("front_distance")
    z = np.array([(r.static[column] - 400) / 100 for r in rows])
    action = np.array([ACTIONS.index(r.action) for r in rows])
    shared = 100 + 2 * z
    additive = shared + 5 * action
    interacting = additive + 10 * z * action
    two_slopes = np.where(action == 0, 100 + 2 * z, 105 + 12 * z)
    np.testing.assert_equal(interacting, two_slopes)
    np.testing.assert_equal(np.diff(additive.reshape(-1, 2)).ravel(), [5] * 4)
    np.testing.assert_equal(np.diff(interacting.reshape(-1, 2)).ravel(), [-25, -5, 15, 35])


def test_same_selected_actions_and_outcomes_can_hide_opposite_policy_values():
    """Two hypothetical worlds. Both actions occur at the same recorded state."""
    action = np.array([0, 1, 0, 1])
    # Columns are stay, move. Only one cell in each row is ever observed.
    worlds = (
        np.array([[80, 100], [40, 60], [90, 110], [50, 70]]),
        np.array([[80, 60], [80, 60], [90, 70], [90, 70]]),
    )
    selected = [v[np.arange(len(action)), action] for v in worlds]
    np.testing.assert_equal(selected[0], [80, 60, 90, 70])
    np.testing.assert_equal(selected[0], selected[1])
    assert [np.mean(v[:, 1] - v[:, 0]) for v in worlds] == [20, -20]
