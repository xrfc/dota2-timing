"""Synthetic method boundary checks; no replay or study registry access."""

from dataclasses import FrozenInstanceError, asdict, replace

import pytest

from dota_items.contracts.review_conclusion import ReviewDecision
from dota_items.contracts.review_method import (
    MethodObservation,
    MethodSourceQualification,
    observation_digest,
)
from dota_items.contracts.review_study import CaseKey


@pytest.fixture
def observation():
    decision = ReviewDecision(
        CaseKey(123, "npc_dota_hero_antimage", 900), "7.42a", 6999, "a" * 64, "b" * 64
    )
    return MethodObservation(
        decision, "antimage_blink", 900, 30000, "c" * 64, "d" * 64, 100, 7, 0, 1, 1, 2.5, 0, False
    )


@pytest.mark.parametrize("second", [899, 901, None, True, 900.0])
def test_observation_requires_exact_current_second(observation, second):
    with pytest.raises(ValueError, match="exact decision second"):
        replace(observation, observed_at=second)


@pytest.mark.parametrize(
    "field,value",
    [
        ("method", "antimage_mana_overload"),
        ("method", "antimage_blink_fragment"),
        ("method", "blink"),
        ("method", "juggernaut_blade_fury"),
        ("tick", -1),
        ("tick", True),
        ("hero_entity_serial", None),
        ("hero_index", 10),
        ("ability_index", 32),
        ("level", True),
        ("level", 1.0),
        ("charges", -1),
        ("charges", False),
        ("in_phase", 0),
        ("cooldown", True),
        ("cooldown", float("nan")),
        ("cooldown", float("inf")),
        ("source_sha256", "C" * 64),
        ("frame_sha256", "missing"),
    ],
)
def test_invalid_or_ambiguous_fields_are_not_coerced(observation, field, value):
    with pytest.raises(ValueError):
        replace(observation, **{field: value})


def test_missing_and_zero_are_distinct_immutable_observations(observation):
    missing = replace(observation, level=None, cooldown=None, charges=None, in_phase=None)
    zero = replace(observation, level=0, cooldown=0, charges=0, in_phase=False)
    assert observation_digest(missing) != observation_digest(zero)
    assert asdict(missing)["charges"] is None
    with pytest.raises(FrozenInstanceError):
        missing.charges = 0
    assert not hasattr(observation, "ability_entity_serial")


def test_digest_binds_fields_provenance_tick_and_decision(observation):
    changes = (
        {"cooldown": 2},
        {"tick": 30001},
        {"source_sha256": "e" * 64},
        {"frame_sha256": "e" * 64},
        {"hero_entity_index": 101},
        {"hero_entity_serial": 8},
        {"hero_index": 1},
        {"ability_index": 2},
        {"decision": replace(observation.decision, input_sha256="e" * 64)},
        {"decision": replace(observation.decision, protocol_sha256="e" * 64)},
        {
            "decision": replace(
                observation.decision, key=replace(observation.decision.key, match=124)
            )
        },
    )
    for change in changes:
        assert observation_digest(replace(observation, **change)) != observation_digest(observation)
    assert observation_digest(replace(observation)) == observation_digest(observation)


def test_future_outcomes_and_independent_ability_identity_are_not_input_fields(observation):
    for extra in ("future_ability_event", "actual_action", "death_30", "ability_handle"):
        with pytest.raises(TypeError):
            MethodObservation(**{**asdict(observation), extra: 1})


def test_certifications_require_receipt_and_known_unique_names(observation):
    args = (observation.decision, observation.method, observation_digest(observation))
    for changes in (
        {"certified_fields": ("remaining_cooldown",)},
        {"no_charge_config_verified": True},
        {"certified_fields": ("model_passed",), "receipt_sha256": "e" * 64},
        {"certified_fields": ("level", "level"), "receipt_sha256": "e" * 64},
        {"no_charge_config_verified": 1},
        {"source_build": True},
    ):
        with pytest.raises(ValueError):
            MethodSourceQualification(*args, **changes)
    qualification = MethodSourceQualification(
        *args, certified_fields=["level"], receipt_sha256="e" * 64
    )
    assert qualification.certified_fields == ("level",)
    with pytest.raises(FrozenInstanceError):
        qualification.source_build = 6999
