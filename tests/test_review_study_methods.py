"""Synthetic scope/counterexample checks for the narrow current-method rule."""

from dataclasses import asdict, replace

import pytest

from dota_items.contracts.review_conclusion import ReviewDecision, ReviewEligibility
from dota_items.contracts.review_method import (
    REQUIRED_CERTIFICATIONS,
    MethodObservation,
    MethodSourceQualification,
    observation_digest,
)
from dota_items.contracts.review_study import CaseKey
from dota_items.data.review_study_methods import (
    BASE_CONFIG_SHA256,
    METHOD_CONFIGS,
    assess_method,
)


@pytest.fixture
def observation():
    decision = ReviewDecision(
        CaseKey(123, "npc_dota_hero_antimage", 900), "7.42a", 6999, "a" * 64, "b" * 64
    )
    return MethodObservation(
        decision, "antimage_blink", 900, 30000, "c" * 64, "d" * 64, 100, 7, 0, 1, 1, 2.5, 0, False
    )


def qualified(observation):
    return MethodSourceQualification(
        observation.decision,
        observation.method,
        observation_digest(observation),
        source_build=6999,
        base_config_sha256=BASE_CONFIG_SHA256,
        method_config_sha256=METHOD_CONFIGS[observation.method][1],
        receipt_sha256="e" * 64,
        certified_fields=REQUIRED_CERTIFICATIONS,
        no_charge_config_verified=True,
    )


def test_certified_positive_cooldown_yields_only_a_current_method_constraint(observation):
    result = assess_method(observation=observation, qualification=qualified(observation))
    assert result["status"] == "cooldown_limited"
    assert result["scope"] == "current_snapshot_direct_new_cast"
    assert result["constraint_text"] == "当前记录状态下，新施放受冷却条件限制"
    assert "2.5秒" in result["fact_text"]
    assert result["observation"] == asdict(observation)
    assert result["source_refs"]["frame_pointer"] == "/heroes/0/abilities/1"
    assert not result["reason_codes"]
    assert not result["missing_certifications"]
    assert "刷新" in "".join(result["change_conditions"])
    assert "升级" in "".join(result["change_conditions"])
    assert "未来30秒" in "".join(result["limits"])
    assert "持续效果" in "".join(result["limits"])
    assert "独立技能实体" in "".join(result["limits"])
    assert not {"preferred_action", "route_status", "ready", "can_cast"} & result.keys()


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"cooldown": 0}, "nonpositive_cooldown_does_not_establish_readiness"),
        ({"cooldown": -0.1}, "nonpositive_cooldown_does_not_establish_readiness"),
        ({"cooldown": None}, "cooldown_missing"),
        ({"charges": 1}, "charge_count_outside_verified_configuration"),
        ({"charges": None}, "charge_count_missing"),
        ({"in_phase": True}, "cast_already_in_phase"),
        ({"in_phase": None}, "cast_phase_missing"),
        ({"level": 0, "cooldown": 0}, "learned_level_not_established"),
        ({"level": 0}, "learned_level_not_established"),
        ({"level": 5}, "learned_level_not_established"),
        ({"level": None}, "level_missing"),
    ],
)
def test_charge_cast_phase_level_and_zero_counterexamples_keep_unknown(
    observation, changes, reason
):
    changed = replace(observation, **changes)
    result = assess_method(observation=changed, qualification=qualified(changed))
    assert result["status"] == "unknown"
    assert result["constraint_text"] is None
    assert reason in result["reason_codes"]
    assert result["observation"] == asdict(changed)


def test_missing_qualification_preserves_observed_fact_without_admitting_it(observation):
    result = assess_method(observation=observation)
    assert result["status"] == "unknown"
    assert "2.5秒" in result["fact_text"]
    assert result["constraint_text"] is None
    assert "source_qualification_missing" in result["reason_codes"]


@pytest.mark.parametrize("field", REQUIRED_CERTIFICATIONS)
def test_each_independent_field_certification_is_required(observation, field):
    qualification = replace(
        qualified(observation),
        certified_fields=tuple(x for x in REQUIRED_CERTIFICATIONS if x != field),
    )
    result = assess_method(observation=observation, qualification=qualification)
    assert result["status"] == "unknown"
    assert result["missing_certifications"] == [field]


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"source_build": None}, "source_build_missing"),
        ({"base_config_sha256": None}, "base_configuration_missing"),
        ({"method_config_sha256": None}, "method_configuration_missing"),
        ({"no_charge_config_verified": False}, "no_charge_configuration_unverified"),
    ],
)
def test_configuration_dependencies_cannot_be_inferred(observation, changes, reason):
    result = assess_method(
        observation=observation, qualification=replace(qualified(observation), **changes)
    )
    assert result["status"] == "unknown"
    assert reason in result["reason_codes"]


@pytest.mark.parametrize(
    "changes",
    [
        {"source_build": 6993},
        {"base_config_sha256": "f" * 64},
        {"method_config_sha256": METHOD_CONFIGS["juggernaut_blade_fury"][1]},
        {"observation_sha256": "f" * 64},
    ],
)
def test_wrong_qualification_sources_fail_instead_of_downgrading(observation, changes):
    with pytest.raises(ValueError, match="mismatch|differs"):
        assess_method(
            observation=observation, qualification=replace(qualified(observation), **changes)
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"tick": 30001},
        {"source_sha256": "f" * 64},
        {"frame_sha256": "f" * 64},
        {"hero_entity_serial": 8},
        {"ability_index": 2},
        {"cooldown": 1.5},
    ],
)
def test_qualification_cannot_be_reused_for_a_different_snapshot(observation, changes):
    with pytest.raises(ValueError, match="exact observation"):
        assess_method(
            observation=replace(observation, **changes), qualification=qualified(observation)
        )


@pytest.mark.parametrize("field", ("input_sha256", "protocol_sha256"))
def test_decision_binding_is_not_interchangeable(observation, field):
    changed = replace(observation, decision=replace(observation.decision, **{field: "f" * 64}))
    with pytest.raises(ValueError, match="exact observation"):
        assess_method(observation=changed, qualification=qualified(observation))


def test_blade_fury_cannot_inherit_blink_engineering_qualification(observation):
    decision = replace(
        observation.decision, key=replace(observation.decision.key, hero="npc_dota_hero_juggernaut")
    )
    fury = replace(observation, decision=decision, method="juggernaut_blade_fury")
    result = assess_method(observation=fury, qualification=qualified(fury))
    assert result["status"] == "unknown"
    assert "method_engineering_not_verified" in result["reason_codes"]
    assert "剑刃风暴" in result["fact_text"]
    assert "仍在生效" in "".join(result["limits"])


def test_other_build_can_only_retain_facts(observation):
    changed = replace(observation, decision=replace(observation.decision, build=7000))
    assert assess_method(observation=changed)["status"] == "unknown"


def test_model_eligibility_or_caller_dict_cannot_grant_method_authority(observation):
    model = ReviewEligibility(observation.decision, "unavailable", reason_codes=("not_fitted",))
    for untrusted in (model, {"status": "cooldown_limited"}, asdict(qualified(observation))):
        with pytest.raises(ValueError, match="independent"):
            assess_method(observation=observation, qualification=untrusted)
    with pytest.raises(ValueError, match="exact MethodObservation"):
        assess_method(observation=asdict(observation), qualification=qualified(observation))


def test_future_use_or_reset_cannot_be_supplied_as_evidence(observation):
    for field in ("future_ability_event", "refresh_at", "actual_action", "death_30"):
        with pytest.raises(TypeError):
            assess_method(
                observation=observation, qualification=qualified(observation), **{field: 1}
            )
    before = assess_method(observation=observation, qualification=qualified(observation))
    zero = replace(observation, tick=30001, cooldown=0)
    after = assess_method(observation=zero, qualification=qualified(zero))
    assert before["status"] == "cooldown_limited"
    assert after["status"] == "unknown"
    assert after["constraint_text"] is None
