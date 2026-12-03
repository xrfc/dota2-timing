"""Synthetic report isolation, source binding and local HTTP boundary checks."""

import hashlib
import json
import threading
from copy import deepcopy
from dataclasses import replace
from http.client import HTTPConnection

import pytest

from dota_items.contracts.review_conclusion import ReviewEligibility, ReviewPrediction
from dota_items.contracts.review_method import (
    REQUIRED_CERTIFICATIONS,
    MethodObservation,
    MethodSourceQualification,
    observation_digest,
)
from dota_items.contracts.review_study import SEQUENCE_FEATURES, STATIC_FEATURES, fold_for
from dota_items.data.review_study_methods import BASE_CONFIG_SHA256, METHOD_CONFIGS
from dota_items.workflow import review_study_report as report

PROTOCOL = "a" * 64
SOURCE = "b" * 64
ARTIFACT = "c" * 64


def projection():
    case = {
        "key": {"match": 123, "hero": "synthetic_carry", "t": 900},
        "fold": fold_for(123),
        "static": [900, 100, 1, 0.8, 100, None, 0],
        "sequence": [[1, 400, 300, 3, 0, -4000, 100] for _ in range(3)],
        "action": "stay_lane",
        "labels": {
            "behavior_route": 0,
            **{f"income_{kind}_{h}": 120 for kind in ("creep", "neutral") for h in (20, 30)},
            "risk_death_20": 0,
            "risk_death_30": 0,
        },
        "missing_reasons": {},
        "evidence": {
            "t": 900,
            "tick": 27001,
            "observer_team": 2,
            "position_rule": "U8_safelane_1_to_10min_lh15_gap25",
            "coordinate_space": "world",
            "front": [100, -4000],
            "lane": "bot",
            "visible_creeps": [{"entity_index": 2, "entity_serial": 1, "pos": [200, -4000]}],
            "history": [
                {
                    "t": t,
                    "visible_enemies": [
                        {"hero": "synthetic_enemy", "pos": [300, -4000], "t": t, "tick": t * 30}
                    ],
                }
                for t in (890, 895, 900)
            ],
            "camps_are_geometry_only": True,
            "save_means_source": None,
        },
        "observed": {
            "action": "stay_lane",
            "route_reason": "stayed_near_front",
            "route_path": [[0, -4000]] * 7,
            "income": {
                str(h): {
                    kind: {"counter": 120, "event": 120, "reason": None, "difference": 0}
                    for kind in ("creep", "neutral")
                }
                for h in (20, 30)
            },
            "risk": {
                str(h): {
                    "target": 0,
                    "reason": None,
                    "death_seconds": [],
                    "observed_seconds": h + 1,
                }
                for h in (20, 30)
            },
        },
    }
    return {
        "schema": "review-study-cases/1",
        "patch": "7.42a",
        "build": 6999,
        "source_sha256": SOURCE,
        "match_id": 123,
        "cases": [case],
        "training_allowed": False,
        "coverage": {"future_outcome_canary": "never put this in the public list"},
        "missing_reasons": [],
    }


def bundle(value=None):
    return report.build_report([projection() if value is None else value], protocol_sha256=PROTOCOL)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def write_export(tmp_path, value=None):
    folder = tmp_path / "report"
    report.export_report(bundle(value), folder)
    return folder


@pytest.fixture
def server(tmp_path):
    root = write_export(tmp_path)
    service = report.make_server(root)
    thread = threading.Thread(
        target=service.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    yield root, service
    service.shutdown()
    service.server_close()
    thread.join(timeout=2)


def request(service, path, headers=None, method="GET"):
    connection = HTTPConnection("127.0.0.1", service.server_port, timeout=3)
    try:
        connection.request(method, path, headers=headers or {})
        response = connection.getresponse()
        return response.status, response.read(), dict(response.getheaders())
    finally:
        connection.close()


def test_default_export_is_honest_diagnostic_with_seven_specific_condition_gaps():
    result = bundle()
    clip = result.public["clips"][0]
    assert clip["level"] == "insufficient_evidence"
    assert clip["headline"] == "眼前可见1个敌方兵线单位；转野库存与通路未核实"
    assert clip["preferred_action"] is None
    assert clip["tradeoffs"] == []
    assert clip["model_readings"] == []
    assert clip["eligibility"]["reason_codes"] == ["no_verified_model_eligibility"]
    met = [row for row in clip["conditions"] if row["status"] == "met"]
    assert [row["name"] for row in met] == ["lane_resource_present"]
    assert sum(row["status"] == "unknown" for row in clip["conditions"]) == 7
    assert met[0]["evidence"][0]["source_sha256"] == SOURCE
    assert "never put this" not in result.public_bytes.decode()
    for forbidden in ("observed", "route_path", "death_seconds", "labels", "actual_action"):
        assert f'"{forbidden}":' not in result.public_bytes.decode()
    identity = clip["clip_id"]
    assert result.after_action[identity]["action"] == "stay_lane"
    assert result.after_outcome[identity]["unchosen_outcomes"] == "unknown"


def test_conditional_plans_keep_targets_and_unknown_premises_without_admitting_preference():
    value = projection()
    clip = bundle(value).public["clips"][0]
    plans = clip["conditional_plans"]
    assert plans["status"] == "available"
    assert plans["source_sha256"] == value["source_sha256"]
    assert plans["tick"] == value["cases"][0]["evidence"]["tick"]
    lane, jungle = plans["plans"]
    assert lane["target"]["entities"] == value["cases"][0]["evidence"]["visible_creeps"]
    assert jungle["target"] == {"kind": "unconfirmed_camp", "entities": []}
    declared = {(row["action"], row["name"]): row["status"] for row in clip["conditions"]}
    for plan in plans["plans"]:
        assert plan["anchor_codes"] == ["visible_lane_resources"]
        assert len(plan["prerequisites"]) == 4
        for premise in plan["prerequisites"]:
            assert premise["status"] == declared[plan["action"], premise["name"]]
    assert clip["preferred_action"] is None
    assert clip["eligibility"]["capability"] == "unavailable"


@pytest.mark.parametrize("tamper", ("future", "source", "promoted", "camp_target"))
def test_public_plan_validation_rejects_future_fields_and_false_certainty(tamper):
    public = bundle().public
    plans = public["clips"][0]["conditional_plans"]
    if tamper == "future":
        plans["future_outcome"] = "must not leak"
    elif tamper == "source":
        plans["source_sha256"] = "e" * 64
    elif tamper == "promoted":
        plans["plans"][1]["prerequisites"][0]["status"] = "met"
    else:
        plans["plans"][1]["target"]["entities"] = deepcopy(plans["plans"][0]["target"]["entities"])
    with pytest.raises(ValueError):
        report._public_shape(public)


def test_bound_predecision_facts_explain_zero_missing_and_history_without_directional_claims():
    value = projection()
    case = value["cases"][0]
    case["static"][STATIC_FEATURES.index("hp_fraction")] = 0.625
    case["static"][STATIC_FEATURES.index("recent_damage")] = 1
    entries = [(0, None, 0), (None, None, None), (1, 0, 2345.125)]
    for frame, historical, (visible, enemy, ally) in zip(
        case["sequence"], case["evidence"]["history"], entries, strict=True
    ):
        for name, measured in (
            ("visible_enemies", visible),
            ("nearest_visible_enemy", enemy),
            ("nearest_ally", ally),
        ):
            frame[SEQUENCE_FEATURES.index(name)] = measured
        if visible in (0, None):
            historical["visible_enemies"] = []
        else:
            historical["visible_enemies"][0]["pos"] = [
                frame[SEQUENCE_FEATURES.index("self_x")],
                frame[SEQUENCE_FEATURES.index("self_y")],
            ]
    decision = report.decision_for_case(value, case, protocol_sha256=PROTOCOL)
    facts = report.derive_action_evidence(value, case, decision=decision)
    assert facts.reasons == ()  # Even a visible resource is not a comparative advantage.
    clip = bundle(value).public["clips"][0]
    rows = {row["code"]: row for row in clip["reasons"]}
    assert len(rows) == len(clip["reasons"]) == 6
    assert all(row["action"] is None and row["direction"] == "diagnostic" for row in rows.values())
    assert all(row["source_sha256"] == SOURCE for row in rows.values())
    assert "62.5%" in rows["current_health_and_damage"]["text"]
    assert "记录标记1，不是伤害量" in rows["current_health_and_damage"]["text"]
    first, missing, current = (
        rows[name]
        for name in (
            "visible_history_minus_10",
            "visible_history_minus_5",
            "visible_history_current",
        )
    )
    assert [row["observed_at"] for row in (first, missing, current)] == [890, 895, 900]
    assert "0名" in first["text"] and "距离不适用" in first["text"]
    assert "队友直线距离0游戏单位" in first["text"]
    assert "人数未知" in missing["text"] and "敌方直线距离未知" in missing["text"]
    assert "无可用目标或状态、位置证据不全" in missing["text"]
    assert "敌方直线距离0游戏单位" in current["text"]
    assert "队友直线距离2345.12游戏单位" in current["text"]
    assert "未见敌方不代表安全" in rows["visible_geometry_limits"]["text"]
    assert sum(row["status"] == "unknown" for row in clip["conditions"]) == 7
    assert clip["level"] == "insufficient_evidence" and clip["preferred_action"] is None


@pytest.mark.parametrize(
    "hp,damage,health_text,damage_text",
    [
        (None, None, "生命比例未知", "伤害记录无法判定"),
        (0, 0, "最大生命的0.0%", "记录标记0，不代表未受任何伤害"),
        (1.02, 1, "最大生命的102.0%", "记录标记1，不是伤害量"),
    ],
)
def test_health_and_damage_diagnostics_do_not_clamp_or_replace_unknown_with_zero(
    hp, damage, health_text, damage_text
):
    value = projection()
    value["cases"][0]["static"][STATIC_FEATURES.index("hp_fraction")] = hp
    value["cases"][0]["static"][STATIC_FEATURES.index("recent_damage")] = damage
    row = next(
        row
        for row in bundle(value).public["clips"][0]["reasons"]
        if row["code"] == "current_health_and_damage"
    )
    assert health_text in row["text"] and damage_text in row["text"]


@pytest.mark.parametrize(
    "change",
    [
        lambda case: case["static"].__setitem__(STATIC_FEATURES.index("recent_damage"), 35),
        lambda case: case["sequence"][0].__setitem__(
            SEQUENCE_FEATURES.index("visible_enemies"), 0.5
        ),
        lambda case: case["sequence"][0].__setitem__(SEQUENCE_FEATURES.index("nearest_ally"), -1),
    ],
)
def test_invalid_record_flags_counts_and_distances_are_not_explained_as_facts(change):
    value = projection()
    change(value["cases"][0])
    with pytest.raises(ValueError):
        bundle(value)


def method_pair(value, *, qualified=True):
    case = value["cases"][0]
    case["key"]["hero"] = "npc_dota_hero_antimage"
    decision = report.decision_for_case(value, case, protocol_sha256=PROTOCOL)
    observation = MethodObservation(
        decision,
        "antimage_blink",
        decision.key.t,
        case["evidence"]["tick"],
        SOURCE,
        "f" * 64,
        hero_entity_index=17,
        hero_entity_serial=2,
        hero_index=0,
        ability_index=1,
        level=3,
        cooldown=2.5,
        charges=0,
        in_phase=False,
    )
    qualification = (
        MethodSourceQualification(
            decision,
            observation.method,
            observation_digest(observation),
            source_build=6999,
            base_config_sha256=BASE_CONFIG_SHA256,
            method_config_sha256=METHOD_CONFIGS[observation.method][1],
            receipt_sha256="d" * 64,
            certified_fields=REQUIRED_CERTIFICATIONS,
            no_charge_config_verified=True,
        )
        if qualified
        else None
    )
    return observation, qualification


@pytest.mark.parametrize("qualified", [False, True])
def test_method_constraint_is_shown_without_certifying_either_route_or_model(qualified):
    value = projection()
    pair = method_pair(value, qualified=qualified)
    result = report.build_report([value], protocol_sha256=PROTOCOL, methods=[pair])
    clip = result.public["clips"][0]
    method_rows = [row for row in clip["reasons"] if row["code"].startswith("method_")]
    assert len(method_rows) == 1
    assert method_rows[0]["direction"] == "diagnostic" and method_rows[0]["action"] is None
    assert method_rows[0]["source_sha256"] == SOURCE and method_rows[0]["observed_at"] == 900
    assert "2.5" in method_rows[0]["text"]
    assert ("method_cooldown_limited" in method_rows[0]["code"]) is qualified
    assert ("闪烁的新施放尚受冷却限制" in clip["headline"]) is qualified
    assert clip["preferred_action"] is None and clip["level"] == "insufficient_evidence"
    assert clip["eligibility"]["capability"] == "unavailable"
    assert sum(row["status"] == "unknown" for row in clip["conditions"]) == 7
    if qualified:
        assert any("刷新" in text for text in clip["change_conditions"])


def test_method_explanation_does_not_inspect_action_or_future_payloads():
    value = projection()
    pair = method_pair(value)
    case = value["cases"][0]
    original = report.derive_action_evidence(value, case, decision=pair[0].decision, methods=[pair])
    for field in ("action", "observed", "labels", "missing_reasons"):
        case[field] = object()
    assert (
        report.derive_action_evidence(value, case, decision=pair[0].decision, methods=[pair])
        == original
    )


@pytest.mark.parametrize("field,value", [("tick", 27002), ("source_sha256", "e" * 64)])
def test_method_from_another_frame_or_capture_is_rejected(field, value):
    projected = projection()
    observation, _ = method_pair(projected, qualified=False)
    observation = replace(observation, **{field: value})
    with pytest.raises(ValueError, match="original frame"):
        report.build_report([projected], protocol_sha256=PROTOCOL, methods=[(observation, None)])


def test_duplicate_or_self_declared_method_results_are_rejected():
    value = projection()
    pair = method_pair(value)
    with pytest.raises(ValueError, match="Duplicate method"):
        report.build_report([value], protocol_sha256=PROTOCOL, methods=[pair, pair])
    with pytest.raises(ValueError, match="pair"):
        report.build_report(
            [value], protocol_sha256=PROTOCOL, methods=[{"status": "cooldown_limited"}]
        )


def test_registered_projection_protocol_is_checked_against_explicit_caller_protocol():
    value = projection()
    original = bundle(value)
    value["protocol_sha256"] = PROTOCOL
    assert bundle(value).public_bytes == original.public_bytes
    value["protocol_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="projection protocol"):
        bundle(value)
    with pytest.raises(ValueError, match="projection protocol"):
        report.decision_for_case(value, value["cases"][0], protocol_sha256=PROTOCOL)


@pytest.mark.parametrize(
    "status,eligible,stage_text,task_text",
    [
        ("development_qualified_only", None, "独立验证尚未完成", "未完成独立验收"),
        ("independent_failed", None, "独立验证流程失败", "未完成独立验收"),
        ("independent_completed", False, "独立验证已结束", "独立验收未通过"),
        ("independent_completed", True, "独立验证已结束", "不代表行动建议已准入"),
    ],
)
def test_verified_model_status_is_visible_but_does_not_grant_advice(
    status, eligible, stage_text, task_text
):
    value = projection()
    decision = report.decision_for_case(value, value["cases"][0], protocol_sha256=PROTOCOL)
    eligibility = ReviewEligibility(
        decision, "research-prediction", (("risk_death_30", ARTIFACT),), SOURCE
    )
    result = report.build_report(
        [value],
        protocol_sha256=PROTOCOL,
        eligibilities=[eligibility],
        model_context={
            "validation_status": status,
            "training_matches_in_report": [123],
            "task_validation": {"risk_death_30": eligible},
        },
    )
    clip = result.public["clips"][0]
    notes = " ".join(clip["limits"])
    assert "训练样本回看" in notes and "不能作为独立泛化验证" in notes
    assert stage_text in notes and task_text in notes
    assert "30秒观察性死亡风险" in notes
    assert clip["level"] == "insufficient_evidence" and clip["preferred_action"] is None
    assert clip["eligibility"]["capability"] == "research-prediction"


def test_training_review_warning_belongs_only_to_the_matching_clip():
    values, eligibilities = [], []
    for mid in (123, 124):
        value = projection()
        value["match_id"] = value["cases"][0]["key"]["match"] = mid
        value["cases"][0]["fold"] = fold_for(mid)
        decision = report.decision_for_case(value, value["cases"][0], protocol_sha256=PROTOCOL)
        eligibilities.append(
            ReviewEligibility(
                decision, "research-prediction", (("risk_death_30", ARTIFACT),), SOURCE
            )
        )
        values.append(value)
    result = report.build_report(
        values,
        protocol_sha256=PROTOCOL,
        eligibilities=eligibilities,
        model_context={
            "validation_status": "development_qualified_only",
            "training_matches_in_report": [123],
            "task_validation": {"risk_death_30": None},
        },
    )
    assert "训练样本回看" in " ".join(result.public["clips"][0]["limits"])
    assert "训练样本回看" not in " ".join(result.public["clips"][1]["limits"])


@pytest.mark.parametrize(
    "change",
    [
        lambda context: context.update(actual_action="stay_lane"),
        lambda context: context.update(training_matches_in_report=[999]),
        lambda context: context.update(task_validation={"risk_death_30": 0}),
        lambda context: context.update(task_validation={"risk_death_30": True}),
        lambda context: context.update(task_validation={"future_risk": None}),
        lambda context: context.update(task_validation={}),
        lambda context: context.update(validation_status="validated"),
    ],
)
def test_model_status_rejects_unknown_payloads_and_inconsistent_claims(change):
    value = projection()
    decision = report.decision_for_case(value, value["cases"][0], protocol_sha256=PROTOCOL)
    context = {
        "validation_status": "development_qualified_only",
        "training_matches_in_report": [123],
        "task_validation": {"risk_death_30": None},
    }
    change(context)
    with pytest.raises(ValueError):
        report.build_report(
            [value],
            protocol_sha256=PROTOCOL,
            eligibilities=[
                ReviewEligibility(
                    decision, "research-prediction", (("risk_death_30", ARTIFACT),), SOURCE
                )
            ],
            model_context=context,
        )


def test_no_model_status_remains_an_explicit_visible_diagnosis():
    result = report.build_report(
        [projection()],
        protocol_sha256=PROTOCOL,
        model_context={
            "validation_status": "no_frozen_model",
            "training_matches_in_report": [],
            "task_validation": {},
        },
    )
    assert "尚无可信冻结模型" in result.public["clips"][0]["limits"][0]


def test_zero_opportunity_training_match_does_not_create_a_clip_or_model_claim():
    value = projection()
    value["cases"] = []
    result = report.build_report(
        [value],
        protocol_sha256=PROTOCOL,
        model_context={
            "validation_status": "development_qualified_only",
            "training_matches_in_report": [123],
            "task_validation": {"risk_death_30": None},
        },
    )
    assert result.public["clips"] == []
    assert result.after_action == result.after_outcome == {}


def test_future_route_and_outcome_changes_cannot_change_public_or_decision_identity():
    original, changed = projection(), projection()
    case = changed["cases"][0]
    case["action"] = case["observed"]["action"] = "move_to_jungle"
    case["observed"]["route_reason"] = "committed_departure"
    case["labels"]["behavior_route"] = 1
    case["observed"]["route_path"] = [[999999, 999999]] * 7
    case["labels"]["risk_death_30"] = case["observed"]["risk"]["30"]["target"] = 1
    case["observed"]["risk"]["30"]["death_seconds"] = [912]
    first, second = bundle(original), bundle(changed)
    assert first.public_bytes == second.public_bytes
    assert first.action_bytes != second.action_bytes
    assert first.outcome_bytes != second.outcome_bytes


def test_decision_helper_never_even_inspects_the_future_namespace():
    value = projection()
    case = value["cases"][0]
    first = report.decision_for_case(value, case, protocol_sha256=PROTOCOL)
    original_facts = report.derive_action_evidence(value, case, decision=first)
    for field in ("observed", "action", "labels", "missing_reasons"):
        case[field] = object()  # Cannot be serialized, iterated, or treated as a record.
    assert report.decision_for_case(value, case, protocol_sha256=PROTOCOL) == first
    assert report.derive_action_evidence(value, case, decision=first) == original_facts


@pytest.mark.parametrize(
    "change",
    [
        lambda p: p["cases"][0]["evidence"].update(actual_death=1),
        lambda p: p["cases"][0]["evidence"]["history"][-1].update(t=901),
        lambda p: p["cases"][0]["evidence"]["history"][-1]["visible_enemies"][0].update(t=901),
        lambda p: p["cases"][0]["evidence"]["visible_creeps"][0].update(hidden=True),
        lambda p: p["cases"][0]["key"].update(match=124),
        lambda p: p.update(patch="7.41f"),
        lambda p: p["cases"][0]["static"].__setitem__(2, 2),
        lambda p: p["cases"][0]["static"].__setitem__(1, float("nan")),
    ],
)
def test_future_unknown_fields_identity_and_inconsistent_evidence_rejected(change):
    value = projection()
    change(value)
    with pytest.raises(ValueError):
        bundle(value)


def test_known_zero_visible_creeps_does_not_prove_absence_or_unmet_lane_condition():
    value = projection()
    value["cases"][0]["evidence"]["visible_creeps"] = []
    value["cases"][0]["static"][2] = 0
    clip = bundle(value).public["clips"][0]
    assert all(row["status"] == "unknown" for row in clip["conditions"])
    assert "资源尚未确认" in clip["headline"]
    assert "没有兵" not in clip["headline"]


def test_unknown_route_retains_known_actual_income_only_in_reveal():
    value = projection()
    case = value["cases"][0]
    case["action"] = case["observed"]["action"] = "unknown"
    case["observed"]["route_reason"] = "missing_camp_geometry"
    for task in case["labels"]:
        if not task.startswith("risk_"):
            case["labels"][task] = None
    result = bundle(value)
    identity = result.public["clips"][0]["clip_id"]
    assert result.after_action[identity]["action"] is None
    assert result.after_action[identity]["missing_reason"] == "missing_camp_geometry"
    assert result.after_outcome[identity]["observations"][0]["value"] == 120


def test_missing_outcome_preserved_and_known_zero_never_replaced():
    value = projection()
    case = value["cases"][0]
    case["observed"]["income"]["30"]["creep"].update(
        counter=None, event=None, reason="truncated", difference=None
    )
    case["labels"]["income_creep_30"] = None
    result = bundle(value)
    values = {
        row["task"]: row["value"]
        for row in next(iter(result.after_outcome.values()))["observations"]
    }
    assert values["income_creep_30"] is None
    assert values["risk_death_30"] == 0


@pytest.mark.parametrize(
    "stream_reason",
    [None, "missing_recipient_gold_stream", "unknown_gold_recipient", "invalid_gold_amount"],
)
def test_income_stream_diagnosis_preserves_actual_counter_without_admitting_label(stream_reason):
    value = projection()
    case = value["cases"][0]
    case["observed"]["income"]["30"]["creep"]["gold_stream_reason"] = stream_reason
    if stream_reason is not None:
        case["labels"]["income_creep_30"] = None
    result = bundle(value)
    outcome = next(iter(result.after_outcome.values()))
    assert (
        next(row for row in outcome["observations"] if row["task"] == "income_creep_30")["value"]
        == 120
    )
    assert "gold_stream_reason" not in result.public_bytes.decode()
    if stream_reason is not None:
        case["labels"]["income_creep_30"] = 120
        with pytest.raises(ValueError, match="income label mismatch"):
            bundle(value)


def test_prediction_requires_separate_trusted_eligibility_and_same_predecision_digest():
    value = projection()
    decision = report.decision_for_case(value, value["cases"][0], protocol_sha256=PROTOCOL)
    prediction = ReviewPrediction(
        decision.key, "risk_death_30", ARTIFACT, PROTOCOL, decision.input_sha256, "7.42a", 6999, 0.1
    )
    eligibility = ReviewEligibility(
        decision, "research-prediction", (("risk_death_30", ARTIFACT),), SOURCE
    )
    with pytest.raises(ValueError, match="trusted"):
        report.build_report([value], protocol_sha256=PROTOCOL, predictions=[prediction])
    result = report.build_report(
        [value], protocol_sha256=PROTOCOL, predictions=[prediction], eligibilities=[eligibility]
    )
    assert result.public["clips"][0]["model_readings"][0]["value"] == 0.1
    assert result.public["clips"][0]["level"] == "insufficient_evidence"
    with pytest.raises(ValueError, match="mismatch"):
        report.build_report(
            [value],
            protocol_sha256=PROTOCOL,
            predictions=[replace(prediction, input_sha256="f" * 64)],
            eligibilities=[eligibility],
        )


def test_duplicate_cases_or_extra_eligibility_cannot_disappear_silently():
    value = projection()
    with pytest.raises(ValueError, match="Duplicate"):
        report.build_report([value, deepcopy(value)], protocol_sha256=PROTOCOL)
    decision = report.decision_for_case(value, value["cases"][0], protocol_sha256=PROTOCOL)
    eligibility = ReviewEligibility(decision, "unavailable", reason_codes=("not_admitted",))
    with pytest.raises(ValueError, match="Extra"):
        report.build_report([], protocol_sha256=PROTOCOL, eligibilities=[eligibility])


def test_bundle_views_are_detached_and_export_never_overwrites(tmp_path):
    result = bundle()
    public = result.public
    public["clips"][0]["headline"] = "changed"
    assert result.public["clips"][0]["headline"] != "changed"
    root = tmp_path / "report"
    receipt = report.export_report(result, root)
    assert receipt["clips"] == 1
    assert (
        hashlib.sha256((root / "review.json").read_bytes()).hexdigest() == receipt["public_sha256"]
    )
    assert set(path.name for path in root.iterdir()) == {
        "index.html",
        "app.js",
        "style.css",
        "review.json",
        "after-action",
        "after-outcome",
        "export-manifest.json",
    }
    with pytest.raises(FileExistsError):
        report.export_report(result, root)


def test_export_budget_includes_frozen_asset_bytes_and_manifest_before_any_write(tmp_path):
    result = bundle()
    receipt = report.export_report(result, tmp_path / "sized")
    size = sum(path.stat().st_size for path in (tmp_path / "sized").rglob("*") if path.is_file())
    assert size == receipt["size_bytes"]
    with pytest.raises(ValueError, match="storage budget"):
        report.export_report(result, tmp_path / "refused", max_bytes=size - 1)
    assert not (tmp_path / "refused").exists()
    assert report.export_report(result, tmp_path / "exact", max_bytes=size)["size_bytes"] == size
    with pytest.raises(ValueError, match="byte budget"):
        report.export_report(result, tmp_path / "invalid", max_bytes=True)


def test_export_rejects_future_fields_and_wrong_reveal_bindings_before_creating_directory(tmp_path):
    result = bundle()
    public = result.public
    public["clips"][0]["actual_action"] = "move_to_jungle"
    with pytest.raises(ValueError, match="public clip"):
        report.export_report(replace(result, public_bytes=canonical(public)), tmp_path / "bad")
    assert not (tmp_path / "bad").exists()
    identity, raw = result.action_bytes[0]
    changed = json.loads(raw)
    changed["input_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="mismatch"):
        report.export_report(
            replace(result, action_bytes=((identity, canonical(changed)),)), tmp_path / "bad"
        )
    with pytest.raises(ValueError, match="inventory"):
        report.export_report(replace(result, action_bytes=(("../outside", raw),)), tmp_path / "bad")


def test_export_rejects_symlink_destination(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "alias"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        report.export_report(bundle(), link / "report")


def test_server_startup_and_initial_get_do_not_open_future_payloads(tmp_path, monkeypatch):
    root = write_export(tmp_path)
    reads = []
    original = report.read_source_bytes

    def recording(path):
        reads.append(str(path))
        return original(path)

    monkeypatch.setattr(report, "read_source_bytes", recording)
    service = report.make_server(root)
    thread = threading.Thread(
        target=service.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    try:
        assert len(reads) == 2
        assert all("after-" not in name for name in reads)
        status, body, headers = request(service, "/review.json")
        assert status == 200
        assert all("after-" not in name for name in reads)
        assert headers["Cache-Control"] == "no-store"
        identity = json.loads(body)["clips"][0]["clip_id"]
        assert request(service, f"/after-action/{identity}.json")[0] == 200
        assert sum("after-action" in name for name in reads) == 1
        assert all("after-outcome" not in name for name in reads)
        assert request(service, f"/after-outcome/{identity}.json")[0] == 200
    finally:
        service.shutdown()
        service.server_close()
        thread.join(timeout=2)


@pytest.mark.parametrize(
    "path",
    [
        "/../outside",
        "/%2e%2e/outside",
        "/after-action/",
        "/export-manifest.json",
        "/after-outcome/../../outside",
        "/.git/config",
        "/review.json?future=1",
        "/unknown.json",
    ],
)
def test_server_has_no_traversal_directory_listing_or_manifest_endpoint(server, path):
    _, service = server
    assert request(service, path)[0] == 404


@pytest.mark.parametrize(
    "headers",
    [
        {"Host": "attacker.invalid"},
        {"Origin": "https://attacker.invalid"},
        {"X-Forwarded-Host": "localhost"},
        {"Sec-Fetch-Site": "cross-site"},
    ],
)
def test_server_rejects_cross_origin_or_forwarded_access(server, headers):
    _, service = server
    assert request(service, "/review.json", headers)[0] == 403


def test_server_serves_only_readonly_http_and_never_reports_root_paths(server):
    _, service = server
    status, body, headers = request(service, "/")
    assert (
        status == 200 and b"review.json" not in body
    )  # JS performs the only initial JSON request.
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    assert request(service, "/review.json", method="POST")[0] == 405


def test_server_checks_future_hashes_lazily_and_rejects_symlink_escape(server, tmp_path):
    root, service = server
    clip = json.loads(request(service, "/review.json")[1])["clips"][0]
    name = f"after-outcome/{clip['clip_id']}.json"
    (root / name).write_bytes(b'{"unexpected":true}')
    assert request(service, "/" + name)[0] == 409
    action = root / "after-action" / f"{clip['clip_id']}.json"
    outside = tmp_path / "outside.json"
    outside.write_text("private")
    action.unlink()
    action.symlink_to(outside)
    status, body, _ = request(service, "/after-action/" + action.name)
    assert status == 409 and b"private" not in body


def test_server_rejects_extra_manifest_files_before_listening(tmp_path):
    root = write_export(tmp_path)
    manifest = json.loads((root / "export-manifest.json").read_bytes())
    manifest["files"]["../outside"] = "a" * 64
    (root / "export-manifest.json").write_bytes(canonical(manifest))
    with pytest.raises(ValueError, match="unregistered"):
        report.make_server(root)
