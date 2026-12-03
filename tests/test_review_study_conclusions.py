"""Synthetic boundary checks; never read an evaluation match or real artifact."""

import ast
import json
from dataclasses import FrozenInstanceError, asdict, replace
from pathlib import Path

import pytest

from dota_items.contracts.review_conclusion import (
    REQUIRED_CONDITIONS,
    ActionCondition,
    ActionEvidence,
    ActionReason,
    Evidence,
    ReviewDecision,
    ReviewEligibility,
    ReviewPrediction,
)
from dota_items.contracts.review_study import CaseKey
from dota_items.data.review_study_conclusions import (
    PRIMARY_PREDICTIONS,
    build_conclusion,
    clip_id,
)

DIGEST = "a" * 64
ARTIFACT = "b" * 64
SOURCE = "c" * 64


@pytest.fixture
def decision():
    return ReviewDecision(CaseKey(123, "synthetic_carry", 900), "7.42a", 6999, DIGEST, SOURCE)


def evidence(decision, text="合成：当前条件有事前记录", code="synthetic"):
    return Evidence(decision.key, code, text, 899, SOURCE)


def complete_conditions(decision):
    return tuple(
        ActionCondition(action, name, "met", (evidence(decision, code=name),))
        for action, names in REQUIRED_CONDITIONS.items()
        for name in names
    )


def predictions(decision, value=0):
    return tuple(
        ReviewPrediction(
            decision.key,
            task,
            ARTIFACT,
            decision.protocol_sha256,
            decision.input_sha256,
            decision.patch,
            decision.build,
            value,
            action,
        )
        for task, action in PRIMARY_PREDICTIONS
    )


def eligible(decision, scope="product-advice"):
    return ReviewEligibility(
        decision,
        scope,
        tuple((task, ARTIFACT) for task in dict(PRIMARY_PREDICTIONS)),
        DIGEST,
    )


def conclude(decision, *, supplied=None, facts=None, permission=None):
    return build_conclusion(
        decision=decision,
        predictions=predictions(decision) if supplied is None else supplied,
        action_evidence=ActionEvidence(decision) if facts is None else facts,
        eligibility=eligible(decision) if permission is None else permission,
    )


def test_unknown_conditions_do_not_become_safety_or_rewards_from_three_predictions(decision):
    result = conclude(decision)
    assert result["level"] == "insufficient_evidence"
    assert result["preferred_action"] is None
    assert all(row["status"] == "unknown" for row in result["conditions"])
    assert len(result["missing_evidence"]) == 8
    assert all(row["value"] == 0 for row in result["model_readings"])
    assert "缺失" not in " ".join(result["missing_evidence"])
    assert "不区分候选动作" in result["model_readings"][-1]["meaning"]


def test_numeric_ordering_cannot_select_action_even_with_known_conditions(decision):
    facts = ActionEvidence(decision, complete_conditions(decision))
    first = conclude(decision, facts=facts)
    changed = tuple(
        replace(row, value=(99999 if row.action == "move_to_jungle" else 0))
        for row in predictions(decision)
    )
    second = conclude(decision, supplied=changed, facts=facts)
    assert first["model_readings"] != second["model_readings"]
    for field in ("level", "headline", "preferred_action", "reasons", "missing_evidence"):
        assert first[field] == second[field]
    assert first["level"] == "insufficient_evidence"


def test_explicit_directional_evidence_supports_conditional_tendency(decision):
    reason = ActionReason("stay_lane", "supports", evidence(decision, "合成：收线窗口可核对"))
    facts = ActionEvidence(decision, complete_conditions(decision), (reason,))
    result = conclude(decision, facts=facts)
    assert result["level"] == "conditional_tendency"
    assert result["preferred_action"] == "stay_lane"
    assert result["reasons"][0]["source_sha256"] == SOURCE
    assert "因果" in result["limits"][0]


def test_resource_presence_is_diagnostic_even_if_a_caller_marks_it_supportive(decision):
    resource = evidence(decision, "眼前可见3个敌方兵线单位。", "visible_lane_resources")
    facts = ActionEvidence(
        decision,
        complete_conditions(decision),
        (ActionReason("stay_lane", "supports", resource),),
    )
    result = conclude(decision, facts=facts)
    assert result["level"] == "insufficient_evidence"
    assert result["preferred_action"] is None
    row = next(row for row in result["reasons"] if row["code"] == resource.code)
    assert row["action"] is None and row["direction"] == "diagnostic"
    assert row["source_sha256"] == SOURCE and row["observed_at"] == 899
    assert row["kind"] == "visible"


def test_shared_partial_condition_facts_are_displayed_once_without_satisfying_conditions(decision):
    fact = evidence(decision, "最近存活队友直线距离300游戏单位。", "visible_history_current")
    conditions = tuple(
        ActionCondition(action, name, "unknown", (fact,))
        for action, name in (
            ("stay_lane", "lane_exit_feasible"),
            ("move_to_jungle", "jungle_exit_feasible"),
        )
    )
    result = conclude(decision, facts=ActionEvidence(decision, conditions))
    rows = [row for row in result["reasons"] if row["code"] == fact.code]
    assert len(rows) == 1 and rows[0]["direction"] == "diagnostic"
    assert all(row["status"] == "unknown" for row in result["conditions"])
    assert result["preferred_action"] is None


def test_competing_supported_evidence_preserves_tradeoff(decision):
    facts = ActionEvidence(
        decision,
        complete_conditions(decision),
        tuple(
            ActionReason(action, "supports", evidence(decision)) for action in REQUIRED_CONDITIONS
        ),
        (evidence(decision, "合成：留线可收兵，离线可改变位置，各有代价"),),
    )
    result = conclude(decision, facts=facts)
    assert result["level"] == "tradeoff"
    assert result["preferred_action"] is None
    assert len(result["tradeoffs"]) == 1


def test_one_unmet_condition_can_exclude_route_but_unknown_still_blocks_preference(decision):
    conditions = list(complete_conditions(decision))
    conditions[4] = replace(conditions[4], status="unmet")
    result = conclude(decision, facts=ActionEvidence(decision, tuple(conditions)))
    assert result["preferred_action"] == "stay_lane"
    assert result["reasons"][0]["action"] == "move_to_jungle"
    conditions[5] = replace(conditions[5], status="unknown", evidence=())
    unknown = conclude(decision, facts=ActionEvidence(decision, tuple(conditions)))
    assert unknown["level"] == "insufficient_evidence"


def test_research_eligibility_cannot_be_promoted_by_full_conditions(decision):
    facts = ActionEvidence(
        decision,
        complete_conditions(decision),
        (ActionReason("stay_lane", "supports", evidence(decision)),),
    )
    result = conclude(decision, facts=facts, permission=eligible(decision, "research-prediction"))
    assert result["level"] == "insufficient_evidence"
    assert result["model_readings"]
    assert any("研究预测" in text for text in result["missing_evidence"])


def test_denied_eligibility_retains_diagnosis_but_never_leaks_predictions(decision):
    denial = ReviewEligibility(decision, "unavailable", reason_codes=("artifact_not_admitted",))
    result = conclude(decision, supplied=(), permission=denial)
    assert result["model_readings"] == []
    assert result["eligibility"]["reason_codes"] == ["artifact_not_admitted"]
    with pytest.raises(ValueError, match="trusted"):
        conclude(decision, permission=denial)


@pytest.mark.parametrize(
    "field,value",
    [
        ("key", CaseKey(124, "synthetic_carry", 900)),
        ("build", 7000),
        ("input_sha256", "d" * 64),
        ("protocol_sha256", "e" * 64),
        ("artifact_sha256", "f" * 64),
    ],
)
def test_cross_identity_predictions_rejected(decision, field, value):
    rows = predictions(decision)
    with pytest.raises(ValueError):
        conclude(decision, supplied=(replace(rows[0], **{field: value}), *rows[1:]))


@pytest.mark.parametrize(
    "patch,build", [("7.41f", 6999), ("7.42", 6999), (None, 6999), ("7.42a", None), ("7.42a", True)]
)
def test_patch_and_build_cannot_be_inferred(decision, patch, build):
    with pytest.raises(ValueError):
        replace(decision, patch=patch, build=build)


def test_duplicate_predictions_and_untrusted_dict_eligibility_rejected(decision):
    rows = predictions(decision)
    with pytest.raises(ValueError, match="Duplicate"):
        conclude(decision, supplied=(*rows, rows[0]))
    with pytest.raises(ValueError, match="Trusted"):
        conclude(decision, permission={"validated": True, "capability": "product-advice"})
    with pytest.raises(ValueError, match="Prediction"):
        conclude(decision, supplied=[{"validated": True, "value": 10}])


def test_future_or_omniscient_evidence_is_rejected(decision):
    with pytest.raises(ValueError, match="before"):
        replace(evidence(decision), observed_at=901)
    with pytest.raises(ValueError, match="visible"):
        replace(evidence(decision), kind="omniscient")
    with pytest.raises(TypeError):
        ReviewDecision(**{**asdict(decision), "actual_action": "stay_lane"})


def test_wrong_evidence_key_and_unsupported_known_conditions_rejected(decision):
    other = replace(evidence(decision), key=CaseKey(124, "synthetic_carry", 900))
    with pytest.raises(ValueError, match="another decision"):
        ActionEvidence(decision, reasons=(ActionReason("stay_lane", "supports", other),))
    with pytest.raises(ValueError, match="requires"):
        ActionCondition("stay_lane", "lane_resource_present", "met")


def test_mutation_cannot_change_a_projection_or_its_inputs(decision):
    reasons = [ActionReason("stay_lane", "supports", evidence(decision))]
    facts = ActionEvidence(decision, list(complete_conditions(decision)), reasons)
    reasons.clear()
    first = conclude(decision, facts=facts)
    first["conditions"][0]["evidence"][0]["text"] = "mutated"
    second = conclude(decision, facts=facts)
    assert second["conditions"][0]["evidence"][0]["text"] != "mutated"
    with pytest.raises(FrozenInstanceError):
        facts.decision = None
    with pytest.raises(TypeError):
        REQUIRED_CONDITIONS["stay_lane"] = ()


def test_missing_predictions_differ_from_observed_zero_and_require_reasons(decision):
    rows = predictions(decision)
    with pytest.raises(ValueError):
        replace(rows[0], value=None)
    missing = replace(rows[0], value=None, missing_reason="synthetic absent estimate")
    result = conclude(decision, supplied=(missing, *rows[1:]))
    assert result["model_readings"][0]["value"] is None
    assert result["model_readings"][1]["value"] == 0
    assert any("估计不完整" in text for text in result["missing_evidence"])


def test_observational_risk_cannot_be_given_an_action_and_probabilities_are_bounded(decision):
    risk = predictions(decision)[-1]
    with pytest.raises(ValueError, match="not action-conditioned"):
        replace(risk, action="move_to_jungle")
    for value in (1.1, -0.1, True, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            replace(risk, value=value)


def test_case_identity_changes_with_protocol_or_source_and_no_postdecision_contract(decision):
    result = conclude(decision)
    assert result["clip_id"] == clip_id(decision)
    assert clip_id(replace(decision, input_sha256="d" * 64)) != clip_id(decision)
    assert clip_id(replace(decision, protocol_sha256="e" * 64)) != clip_id(decision)
    encoded = json.dumps(result)
    assert "actual_action" not in encoded and "actual_outcome" not in encoded
    assert "unchosen_outcomes" not in encoded
    with pytest.raises(TypeError):
        build_conclusion(
            decision=decision,
            predictions=(),
            action_evidence=ActionEvidence(decision),
            eligibility=eligible(decision),
            actual_action="stay_lane",
        )


def test_projection_has_no_model_or_workflow_imports():
    source = Path("src/dota_items/data/review_study_conclusions.py").read_text()
    tree = ast.parse(source)
    imports = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    assert not any("modeling" in name or "workflow" in name for name in imports)
