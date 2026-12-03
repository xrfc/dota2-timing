"""Synthetic checks for premise-only plans and their public validation boundary."""

import hashlib
import json
from copy import deepcopy
from dataclasses import asdict, replace

import pytest

from dota_items.contracts.review_conclusion import (
    REQUIRED_CONDITIONS,
    ActionEvidence,
    ActionReason,
    Evidence,
    ReviewEligibility,
)
from dota_items.contracts.review_study import fold_for
from dota_items.data.review_study_conclusions import build_conclusion
from dota_items.data.review_study_plans import (
    build_conditional_plans,
    validate_conditional_plans,
)
from dota_items.workflow import review_study_report as report

PROTOCOL = "a" * 64
SOURCE = "b" * 64


def synthetic_projection():
    """No file reads or real match data; future canaries never enter plan inputs."""
    return {
        "schema": "review-study-cases/1",
        "patch": "7.42a",
        "build": 6999,
        "source_sha256": SOURCE,
        "match_id": 123,
        "training_allowed": False,
        "coverage": {"future_canary": "SECRET_FUTURE_COVERAGE"},
        "missing_reasons": [],
        "cases": [
            {
                "key": {"match": 123, "hero": "npc_dota_hero_antimage", "t": 900},
                "fold": fold_for(123),
                "static": [900, 100, 1, 0.8, 100.0, None, 0],
                "sequence": [[1, 400, 300, 3, 0, -4000, 100] for _ in range(3)],
                "action": "stay_lane",
                "labels": {"future_canary": "SECRET_FUTURE_LABEL"},
                "missing_reasons": {"future_canary": "SECRET_FUTURE_MISSING"},
                "observed": {"future_canary": "SECRET_FUTURE_ACTION_AND_OUTCOME"},
                "evidence": {
                    "t": 900,
                    "tick": 27001,
                    "observer_team": 2,
                    "position_rule": "U8_safelane_1_to_10min_lh15_gap25",
                    "coordinate_space": "world",
                    "front": [100, -4000],
                    "lane": "bot",
                    "visible_creeps": [
                        {"entity_index": 2, "entity_serial": 1, "pos": [200, -4000]}
                    ],
                    "history": [
                        {
                            "t": t,
                            "visible_enemies": [
                                {
                                    "hero": "synthetic_enemy",
                                    "pos": [300, -4000],
                                    "t": t,
                                    "tick": t * 30,
                                }
                            ],
                        }
                        for t in (890, 895, 900)
                    ],
                    "camps_are_geometry_only": True,
                    "save_means_source": None,
                },
            }
        ],
    }


def context(value=None):
    value = synthetic_projection() if value is None else value
    case = value["cases"][0]
    decision = report.decision_for_case(value, case, protocol_sha256=PROTOCOL)
    predecision = report._predecision(value, case, protocol_sha256=PROTOCOL)
    facts = report.derive_action_evidence(value, case, decision=decision)
    return decision, facts, predecision


def build(ctx):
    decision, facts, predecision = ctx
    return build_conditional_plans(
        decision=decision, action_evidence=facts, predecision=predecision
    )


def clip_for(ctx):
    decision, facts, _ = ctx
    return build_conclusion(
        decision=decision,
        action_evidence=facts,
        predictions=(),
        eligibility=ReviewEligibility(
            decision, "unavailable", reason_codes=("no_verified_models",)
        ),
    )


def rehash(ctx, predecision):
    """Rebinding cannot turn an out-of-schema future field into admissible input."""
    decision, facts, _ = ctx
    encoded = json.dumps(
        predecision, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()
    decision = replace(decision, input_sha256=hashlib.sha256(encoded).hexdigest())
    return decision, replace(facts, decision=decision), predecision


def replace_resource(ctx, *, status=None, evidence_changes=None, absent=False):
    decision, facts, predecision = ctx
    conditions = []
    for condition in facts.conditions:
        if condition.name == "lane_resource_present":
            if absent:
                continue
            if status is not None:
                condition = replace(condition, status=status)
            if evidence_changes:
                condition = replace(
                    condition,
                    evidence=(replace(condition.evidence[0], **evidence_changes),),
                )
        conditions.append(condition)
    return decision, replace(facts, conditions=tuple(conditions)), predecision


def with_blink_fact(ctx, *, condition_name="lane_exit_feasible", **changes):
    decision, facts, predecision = ctx
    evidence = Evidence(
        decision.key,
        "method_cooldown_limited_antimage_blink",
        "闪烁当前新施放受冷却条件限制。",
        decision.key.t,
        SOURCE,
        "derived",
    )
    evidence = replace(evidence, **changes)
    conditions = tuple(
        replace(condition, evidence=(*condition.evidence, evidence))
        if condition.name == condition_name
        else condition
        for condition in facts.conditions
    )
    return decision, replace(facts, conditions=conditions), predecision


def test_report_predecision_produces_two_bound_candidates_with_seven_unknowns():
    ctx = context()
    decision, facts, predecision = ctx
    result = build(ctx)
    assert set(result) == {
        "schema",
        "status",
        "scope",
        "rule",
        "source_sha256",
        "tick",
        "observer_team",
        "plans",
        "next_checks",
        "limits",
    }
    assert result["schema"] == "review-study-conditional-plans/1"
    assert result["status"] == "available"
    assert result["scope"] == "explicit_premises_not_current_feasibility"
    assert result["rule"] == "visible_lane_choice/1"
    assert result["source_sha256"] == SOURCE
    assert result["tick"] == predecision["evidence"]["tick"]
    assert result["observer_team"] == 2
    assert [plan["action"] for plan in result["plans"]] == ["stay_lane", "move_to_jungle"]
    lane, jungle = result["plans"]
    assert lane["target"] == {
        "kind": "visible_lane_units",
        "entities": predecision["evidence"]["visible_creeps"],
    }
    assert jungle["target"] == {"kind": "unconfirmed_camp", "entities": []}
    for plan in result["plans"]:
        assert set(plan) == {
            "action",
            "target",
            "anchor_codes",
            "statement",
            "prerequisites",
            "limitation",
        }
        assert plan["anchor_codes"] == ["visible_lane_resources"]
        assert "若" in plan["statement"] and "候选" in plan["statement"]
        assert plan["limitation"]
        assert [row["name"] for row in plan["prerequisites"]] == list(
            REQUIRED_CONDITIONS[plan["action"]]
        )
        assert all(set(row) == {"name", "status", "label"} for row in plan["prerequisites"])
    prerequisites = [row for plan in result["plans"] for row in plan["prerequisites"]]
    assert sum(row["status"] == "unknown" for row in prerequisites) == 7
    assert [row["name"] for row in prerequisites if row["status"] == "met"] == [
        "lane_resource_present"
    ]
    clip = clip_for(ctx)
    assert clip["level"] == "insufficient_evidence" and clip["preferred_action"] is None
    assert validate_conditional_plans(result, clip) is None
    assert facts.decision == decision
    assert "SECRET_FUTURE" not in json.dumps(result, ensure_ascii=False)


def test_future_outcomes_and_observed_route_do_not_change_the_plan():
    original = synthetic_projection()
    changed = deepcopy(original)
    changed["cases"][0]["labels"] = {"different_future": 987654}
    changed["cases"][0]["action"] = "move_to_jungle"
    changed["cases"][0]["observed"] = {"death_seconds": [929], "income": "SECRET_FUTURE"}
    changed["coverage"] = {"another_future": True}
    assert build(context(original)) == build(context(changed))


def test_plans_are_deep_copies_and_never_mutate_inputs_or_condition_statuses():
    ctx = context()
    before = deepcopy(ctx[2]), asdict(ctx[1])
    first = build(ctx)
    first["plans"][0]["target"]["entities"][0]["pos"][0] = 999999
    first["plans"][0]["target"]["entities"].append({"unexpected": True})
    first["plans"][0]["prerequisites"][0]["status"] = "unmet"
    assert ctx[2] == before[0] and asdict(ctx[1]) == before[1]
    second = build(ctx)
    assert second["plans"][0]["target"]["entities"] == before[0]["evidence"]["visible_creeps"]
    assert second["plans"][0]["prerequisites"][0]["status"] == "met"


@pytest.mark.parametrize("status", ["unknown", "unmet"])
def test_resource_unknown_or_unmet_never_generates_generic_plans(status):
    result = build(replace_resource(context(), status=status))
    assert result["status"] == "insufficient_anchors" and result["plans"] == []


def test_missing_anchor_produces_no_generic_plan_despite_visible_target_records():
    ctx = context()
    assert build(replace_resource(ctx, absent=True))["plans"] == []
    decision, _, predecision = ctx
    result = build((decision, ActionEvidence(decision), predecision))
    assert result["status"] == "insufficient_anchors" and result["plans"] == []


def test_zero_visible_count_remains_unknown_and_validates_as_empty_plans():
    value = synthetic_projection()
    value["cases"][0]["static"][2] = 0
    value["cases"][0]["evidence"]["visible_creeps"] = []
    ctx = context(value)
    result = build(ctx)
    assert result["status"] == "insufficient_anchors" and result["plans"] == []
    assert validate_conditional_plans(result, clip_for(ctx)) is None
    with pytest.raises(ValueError):
        build(replace_resource(ctx, status="met"))


@pytest.mark.parametrize("value", [None, 0])
def test_unknown_or_zero_nonanchor_scalars_do_not_become_feasibility(value):
    projection = synthetic_projection()
    projection["cases"][0]["static"][3:5] = [value, value]
    result = build(context(projection))
    assert result["status"] == "available"
    assert (
        sum(row["status"] == "unknown" for plan in result["plans"] for row in plan["prerequisites"])
        == 7
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_sha256", "c" * 64),
        ("observed_at", 899),
        ("kind", "derived"),
        ("text", "眼前可见2个敌方兵线单位。"),
    ],
)
def test_claimed_resource_anchor_requires_exact_source_time_kind_and_count_text(field, value):
    with pytest.raises(ValueError):
        build(replace_resource(context(), evidence_changes={field: value}))


@pytest.mark.parametrize(
    "change",
    [
        lambda pre: pre.__setitem__("source_sha256", "d" * 64),
        lambda pre: pre["evidence"]["visible_creeps"][0]["pos"].__setitem__(0, 201),
        lambda pre: pre["evidence"]["visible_creeps"][0].__setitem__("entity_serial", 2),
        lambda pre: pre["evidence"].__setitem__("tick", 27002),
    ],
)
def test_changed_source_target_or_tick_without_new_input_digest_is_rejected(change):
    decision, facts, predecision = context()
    changed = deepcopy(predecision)
    change(changed)
    with pytest.raises(ValueError):
        build((decision, facts, changed))


@pytest.mark.parametrize(
    "change",
    [
        lambda pre: pre.__setitem__("labels", {"death": 1}),
        lambda pre: pre["key"].__setitem__("actual_action", "move_to_jungle"),
        lambda pre: pre["evidence"].__setitem__("observed", {"income": 500}),
        lambda pre: pre["evidence"]["visible_creeps"][0].__setitem__("future_health", 0),
        lambda pre: pre["evidence"]["history"][0].__setitem__("outcome", "death"),
        lambda pre: pre["evidence"]["history"][0]["visible_enemies"][0].__setitem__(
            "death_seconds", [902]
        ),
        lambda pre: pre["evidence"]["visible_creeps"][0]["pos"].__setitem__(0, {"future_x": 12}),
    ],
)
def test_nested_future_fields_are_rejected_even_with_a_matching_recomputed_digest(change):
    ctx = context()
    changed = deepcopy(ctx[2])
    change(changed)
    with pytest.raises(ValueError):
        build(rehash(ctx, changed))


@pytest.mark.parametrize(
    "change",
    [
        lambda pre: pre["evidence"]["history"][0].__setitem__("t", 901),
        lambda pre: pre["evidence"]["history"][0]["visible_enemies"][0].__setitem__("tick", 27002),
        lambda pre: pre["evidence"].__setitem__("visible_creeps", None),
        lambda pre: pre["static"].__setitem__(2, None),
    ],
)
def test_future_times_or_missing_anchor_geometry_are_rejected_after_rebinding(change):
    ctx = context()
    changed = deepcopy(ctx[2])
    change(changed)
    with pytest.raises(ValueError):
        build(rehash(ctx, changed))


def test_independent_action_evidence_for_another_decision_is_rejected():
    decision, facts, predecision = context()
    other = replace(decision, protocol_sha256="e" * 64)
    with pytest.raises(ValueError):
        build((other, facts, predecision))


def test_unmet_exit_condition_is_preserved_without_removing_or_ranking_a_conditional_plan():
    decision, facts, predecision = context()
    facts = replace(
        facts,
        conditions=tuple(
            replace(condition, status="unmet")
            if condition.name == "lane_exit_feasible"
            else condition
            for condition in facts.conditions
        ),
    )
    ctx = decision, facts, predecision
    result = build(ctx)
    exit_row = next(
        row for row in result["plans"][0]["prerequisites"] if row["name"] == "lane_exit_feasible"
    )
    assert exit_row["status"] == "unmet"
    assert len(result["plans"]) == 2 and "preferred_action" not in result
    assert validate_conditional_plans(result, clip_for(ctx)) is None


def test_blink_constraint_only_adds_a_narrow_limitation_without_promoting_any_prerequisite():
    baseline = build(context())
    ctx = with_blink_fact(context())
    result = build(ctx)
    assert [p["prerequisites"] for p in result["plans"]] == [
        p["prerequisites"] for p in baseline["plans"]
    ]
    assert [p["target"] for p in result["plans"]] == [p["target"] for p in baseline["plans"]]
    assert any("闪烁" in plan["limitation"] for plan in result["plans"])
    assert validate_conditional_plans(result, clip_for(ctx)) is None


def test_model_predictions_are_not_an_accepted_plan_input():
    decision, facts, predecision = context()
    with pytest.raises(TypeError):
        build_conditional_plans(
            decision=decision,
            action_evidence=facts,
            predecision=predecision,
            predictions=[{"income": 99999}],
        )


@pytest.mark.parametrize(
    "change",
    [
        lambda result: result.__setitem__("predictions", []),
        lambda result: result["plans"].reverse(),
        lambda result: result["plans"][0].__setitem__("preferred", True),
        lambda result: result["plans"][0]["target"].__setitem__("kind", "reachable_lane"),
        lambda result: result["plans"][1]["target"]["entities"].append(
            {"entity_index": 999, "entity_serial": 1, "pos": [0, 0]}
        ),
        lambda result: result["plans"][0]["prerequisites"][1].__setitem__("status", "met"),
        lambda result: result["plans"][0]["prerequisites"][1].__setitem__("label", "可安全抵达"),
        lambda result: result["plans"][0]["prerequisites"].pop(),
        lambda result: result["plans"][0]["anchor_codes"].append("model_income_advantage"),
        lambda result: result.__setitem__("source_sha256", "f" * 64),
        lambda result: result["plans"][0]["target"]["entities"].append(
            {"entity_index": 9, "entity_serial": 1, "pos": [210, -4000]}
        ),
    ],
)
def test_public_validator_rejects_schema_directional_or_anchor_mismatches(change):
    ctx = context()
    result = build(ctx)
    change(result)
    with pytest.raises(ValueError):
        validate_conditional_plans(result, clip_for(ctx))


@pytest.mark.parametrize("where", ["condition", "reason"])
def test_public_available_plans_require_corresponding_same_time_source_anchor_in_clip(where):
    ctx = context()
    result, clip = build(ctx), clip_for(ctx)
    if where == "condition":
        resource = next(row for row in clip["conditions"] if row["name"] == "lane_resource_present")
        resource["evidence"][0]["observed_at"] = 899
    else:
        clip["reasons"] = [
            row for row in clip["reasons"] if row["code"] != "visible_lane_resources"
        ]
    with pytest.raises(ValueError):
        validate_conditional_plans(result, clip)


def test_public_validator_does_not_claim_to_authenticate_raw_target_coordinates():
    ctx = context()
    result = build(ctx)
    result["plans"][0]["target"]["entities"][0]["pos"][0] += 1
    # Its input has no raw frame. Raw target binding belongs to the builder,
    # covered above; this is deliberately only a structural public boundary.
    assert validate_conditional_plans(result, clip_for(ctx)) is None


def test_builder_rejects_same_tick_entity_index_reuse_even_with_new_digest_and_serial():
    ctx = context()
    predecision = deepcopy(ctx[2])
    predecision["evidence"]["visible_creeps"].append(
        {"entity_index": 2, "entity_serial": 2, "pos": [210, -4000]}
    )
    predecision["static"][2] = 2
    rebound = replace_resource(
        rehash(ctx, predecision),
        evidence_changes={"text": "眼前可见2个敌方兵线单位。"},
    )
    # Count, text, serial pairs and input digest agree. At a single frame, the
    # same entity index still cannot identify two concurrently visible units.
    with pytest.raises(ValueError):
        build(rebound)


def test_public_validator_rejects_duplicate_entity_index_with_different_serials():
    value = synthetic_projection()
    value["cases"][0]["static"][2] = 2
    value["cases"][0]["evidence"]["visible_creeps"].append(
        {"entity_index": 3, "entity_serial": 2, "pos": [210, -4000]}
    )
    ctx = context(value)
    result = build(ctx)
    result["plans"][0]["target"]["entities"][1]["entity_index"] = 2
    with pytest.raises(ValueError):
        validate_conditional_plans(result, clip_for(ctx))


@pytest.mark.parametrize(
    "changes",
    [
        {"action": "stay_lane"},
        {"direction": "supports"},
        {"action": "move_to_jungle", "direction": "supports"},
    ],
)
def test_public_resource_anchor_reason_cannot_become_action_support(changes):
    ctx = context()
    clip = clip_for(ctx)
    anchor = next(row for row in clip["reasons"] if row["code"] == "visible_lane_resources")
    anchor.update(changes)
    with pytest.raises(ValueError):
        validate_conditional_plans(build(ctx), clip)


def test_builder_rejects_blink_constraint_supplied_only_as_a_reason():
    decision, facts, predecision = context()
    forged = Evidence(
        decision.key,
        "method_cooldown_limited_antimage_blink",
        "闪烁当前新施放受冷却条件限制。",
        decision.key.t,
        SOURCE,
        "derived",
    )
    facts = replace(facts, reasons=(ActionReason("stay_lane", "opposes", forged),))
    with pytest.raises(ValueError):
        build((decision, facts, predecision))


def test_public_blink_reason_without_its_exit_condition_cannot_authorize_a_limitation():
    ctx = with_blink_fact(context())
    result, clip = build(ctx), clip_for(ctx)
    for condition in clip["conditions"]:
        condition["evidence"] = [
            fact
            for fact in condition["evidence"]
            if fact["code"] != "method_cooldown_limited_antimage_blink"
        ]
    assert any(
        reason["code"] == "method_cooldown_limited_antimage_blink" for reason in clip["reasons"]
    )
    with pytest.raises(ValueError):
        validate_conditional_plans(result, clip)


@pytest.mark.parametrize(
    "field,value", [("source_sha256", "c" * 64), ("observed_at", 899), ("kind", "visible")]
)
def test_blink_exit_constraint_requires_current_source_time_and_derived_kind(field, value):
    with pytest.raises(ValueError):
        build(with_blink_fact(context(), **{field: value}))
    ctx = with_blink_fact(context())
    result, clip = build(ctx), clip_for(ctx)
    for condition in clip["conditions"]:
        for fact in condition["evidence"]:
            if fact["code"] == "method_cooldown_limited_antimage_blink":
                fact[field] = value
    for reason in clip["reasons"]:
        if reason["code"] == "method_cooldown_limited_antimage_blink":
            reason[field] = value
    with pytest.raises(ValueError):
        validate_conditional_plans(result, clip)


def test_blink_constraint_cannot_be_attached_to_clearance_instead_of_exit():
    with pytest.raises(ValueError):
        build(with_blink_fact(context(), condition_name="lane_clearance_feasible"))
