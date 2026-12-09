"""Closed task semantics cannot silently become new targets or recommendation approval."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from dota_items.contracts.b5_experiment import (
    CaseKey,
    Example,
    experiment_spec,
    fold_for,
    task_spec,
    validate_example,
)


def sample():
    key = CaseKey(9080976703, "hero", 900)
    return Example(key, fold_for(key.match), (900, 1, 1, 1, None, 1, 0), ((0,) * 7,) * 3, 1)


def test_reviewed_config_matches_registered_semantics():
    path = Path(__file__).resolve().parents[1] / "configs/experiments/b5-farm-risk-v1.json"
    spec = json.loads(path.read_text())
    assert spec == experiment_spec()
    assert not spec["recommendation_available"]
    assert spec["promotion"]["minimum_effect"] is None
    assert not task_spec("risk_death_30").condition_on_action
    assert task_spec("income_creep_30").condition_on_action


@pytest.mark.parametrize("name", ["gold", "u191-action-wave/1", "risk_death_60", None])
def test_unregistered_task_is_not_a_fallback(name):
    with pytest.raises(ValueError, match="unregistered"):
        task_spec(name)


def test_changed_window_cannot_reuse_a_task_identity():
    with pytest.raises(ValueError, match="semantics"):
        validate_example(sample(), replace(task_spec("risk_death_30"), horizon=20))


@pytest.mark.parametrize(
    "changes",
    [
        {"fold": 99},
        {"target": float("nan")},
        {"target": True},
        {"target": 2},
        {"sequence": ((0,) * 7,) * 4},
        {"static": (float("inf"),) * 7},
    ],
)
def test_invalid_or_changed_example_is_rejected(changes):
    with pytest.raises(ValueError):
        validate_example(replace(sample(), **changes), task_spec("risk_death_30"))
