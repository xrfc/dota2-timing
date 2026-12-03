"""Export and serve predecision-first research reviews from admitted inputs.

The caller verifies projection provenance and model manifests, and owns access
to study partitions. This workflow does not load a model or open study data. It
accepts explicit projection objects plus strict prediction/eligibility DTOs.
"""

import hashlib
import json
import math
import re
from dataclasses import asdict, dataclass, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from dota_items.contracts.review_conclusion import (
    ACTION_SCHEMA,
    CONCLUSION_SCHEMA,
    OUTCOME_SCHEMA,
    REPORT_SCHEMA,
    ActionCondition,
    ActionEvidence,
    Evidence,
    ReviewDecision,
    ReviewEligibility,
    ReviewPrediction,
)
from dota_items.contracts.review_method import MethodObservation, MethodSourceQualification
from dota_items.contracts.review_study import (
    ACTIONS,
    HISTORY_OFFSETS,
    PATCH,
    SEQUENCE_FEATURES,
    STATIC_FEATURES,
    TASK_NAMES,
    CaseKey,
    fold_for,
    task_spec,
)
from dota_items.data.review_study_conclusions import build_conclusion, clip_id
from dota_items.data.review_study_methods import assess_method
from dota_items.data.review_study_plans import build_conditional_plans, validate_conditional_plans
from dota_items.data.source_io import parse_source_json, read_source_bytes

ASSETS = Path(__file__).resolve().parents[3] / "scripts" / "review_study_assets"
EXPORT_SCHEMA = "review-study-report-export/1"
ASSET_NAMES = ("index.html", "app.js", "style.css")
HASH = re.compile(r"[a-f0-9]{64}\Z")
CASE_FIELDS = {
    "key",
    "fold",
    "static",
    "sequence",
    "action",
    "labels",
    "missing_reasons",
    "evidence",
    "observed",
}
CLIP_FIELDS = {
    "schema",
    "clip_id",
    "decision_key",
    "patch",
    "build",
    "protocol_sha256",
    "input_sha256",
    "level",
    "headline",
    "preferred_action",
    "reasons",
    "conditions",
    "tradeoffs",
    "change_conditions",
    "missing_evidence",
    "retreat_conditions",
    "model_readings",
    "eligibility",
    "limits",
    "conditional_plans",
}
EVIDENCE_FIELDS = {"code", "text", "observed_at", "source_sha256", "kind"}
READING_FIELDS = {
    "task",
    "kind",
    "label",
    "action_condition",
    "value",
    "unit",
    "horizon_seconds",
    "meaning",
    "missing_reason",
    "artifact_sha256",
}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _fields(value, fields, message):
    _require(type(value) is dict and set(value) == fields, message)


def _hash(value):
    return type(value) is str and HASH.fullmatch(value) is not None


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _text(value):
    return type(value) is str and bool(value.strip())


def _canonical(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _sha(payload):
    return hashlib.sha256(payload).hexdigest()


def _identity(projection, *, protocol_sha256):
    _fields(
        projection,
        {
            "schema",
            "patch",
            "build",
            "source_sha256",
            "match_id",
            "cases",
            "training_allowed",
            "coverage",
            "missing_reasons",
        }
        | (
            {"protocol_sha256"}
            if type(projection) is dict and "protocol_sha256" in projection
            else set()
        ),
        "Projection fields differ from the registered case schema",
    )
    _require(
        projection["schema"] == "review-study-cases/1"
        and projection["patch"] == PATCH
        and type(projection["build"]) is int
        and projection["build"] > 0
        and type(projection["match_id"]) is int
        and projection["match_id"] > 0
        and _hash(projection["source_sha256"])
        and type(projection["cases"]) is list,
        "Invalid exact patch/build/source projection identity",
    )
    if "protocol_sha256" in projection:
        _require(
            projection["protocol_sha256"] == protocol_sha256,
            "Registered projection protocol differs from the caller protocol",
        )


def _predecision(projection, case, *, protocol_sha256):
    """Validate and copy only the predecision whitelist; never inspect observed values."""
    _identity(projection, protocol_sha256=protocol_sha256)
    _fields(case, CASE_FIELDS, "Unregistered projection case fields")
    _fields(case["key"], {"match", "hero", "t"}, "Invalid projection decision key")
    key = CaseKey(**case["key"])
    _require(key.match == projection["match_id"], "Case/projection match mismatch")
    _require(
        type(case["fold"]) is int and case["fold"] == fold_for(key.match), "Case fold mismatch"
    )
    static, sequence = case["static"], case["sequence"]
    _require(type(static) in (tuple, list) and len(static) == 7, "Invalid static width")
    _require(type(sequence) in (tuple, list) and len(sequence) == 3, "Invalid history length")
    _require(static[0] == key.t and type(static[0]) is int, "Decision/static time mismatch")
    for frame in (static, *sequence):
        _require(type(frame) in (tuple, list) and len(frame) == 7, "Invalid feature frame")
        _require(all(v is None or _number(v) for v in frame), "Invalid numerical feature")
    evidence = case["evidence"]
    _fields(
        evidence,
        {
            "t",
            "tick",
            "observer_team",
            "position_rule",
            "coordinate_space",
            "front",
            "lane",
            "visible_creeps",
            "history",
            "camps_are_geometry_only",
            "save_means_source",
        },
        "Unregistered predecision evidence fields",
    )
    _require(
        type(evidence["t"]) is int
        and evidence["t"] == key.t
        and type(evidence["tick"]) is int
        and evidence["tick"] >= 0
        and type(evidence["observer_team"]) is int
        and evidence["observer_team"] in (2, 3)
        and evidence["position_rule"] == "U8_safelane_1_to_10min_lh15_gap25"
        and evidence["coordinate_space"] == "world"
        and evidence["camps_are_geometry_only"] is True
        and evidence["lane"] in ("top", "mid", "bot")
        and (evidence["save_means_source"] is None or _hash(evidence["save_means_source"])),
        "Invalid observer/time/geometry evidence semantics",
    )
    _point(evidence["front"])
    creeps = evidence["visible_creeps"]
    _require(type(creeps) is list, "Visible creep records must be explicit")
    identities = set()
    for creep in creeps:
        _fields(creep, {"entity_index", "entity_serial", "pos"}, "Invalid visible creep evidence")
        pair = (creep["entity_index"], creep["entity_serial"])
        _require(all(type(v) is int and v >= 0 for v in pair), "Invalid creep entity identity")
        _require(pair not in identities, "Duplicate visible creep identity")
        identities.add(pair)
        _point(creep["pos"])
    _require(type(static[2]) is int and static[2] == len(creeps), "Visible creep count mismatch")
    history = evidence["history"]
    _require(type(history) is list and len(history) == 3, "Missing predecision history")
    for frame, offset in zip(history, (-10, -5, 0), strict=True):
        _fields(frame, {"t", "visible_enemies"}, "Unregistered history evidence fields")
        _require(
            type(frame["t"]) is int and frame["t"] == key.t + offset and frame["t"] >= 0,
            "Future or mismatched historical evidence",
        )
        _require(type(frame["visible_enemies"]) is list, "Invalid visible enemy evidence")
        names = set()
        for marker in frame["visible_enemies"]:
            _fields(marker, {"hero", "pos", "t", "tick"}, "Unregistered visible marker fields")
            _require(
                _text(marker["hero"])
                and marker["hero"] not in names
                and type(marker["t"]) is int
                and marker["t"] == frame["t"]
                and type(marker["tick"]) is int
                and 0 <= marker["tick"] <= evidence["tick"],
                "Future, duplicate or mismatched enemy observation",
            )
            names.add(marker["hero"])
            _point(marker["pos"])
    return {
        "key": asdict(key),
        "patch": projection["patch"],
        "build": projection["build"],
        "source_sha256": projection["source_sha256"],
        "static": list(static),
        "sequence": [list(frame) for frame in sequence],
        "evidence": parse_source_json(_canonical(evidence)),
    }


def _point(value):
    _require(
        type(value) in (list, tuple) and len(value) == 2 and all(map(_number, value)),
        "Coordinates must be a finite pair",
    )


def decision_for_case(projection, case, *, protocol_sha256):
    """Public identity helper for caller-produced ReviewPrediction/Eligibility DTOs.

    The digest binds decision features/evidence plus their admitted source identity;
    it does not include observed route, labels, coverage or future outcomes.
    """
    pre = _predecision(projection, case, protocol_sha256=protocol_sha256)
    return ReviewDecision(
        CaseKey(**pre["key"]), pre["patch"], pre["build"], protocol_sha256, _sha(_canonical(pre))
    )


def derive_action_evidence(projection, case, *, decision, methods=()):
    """Only visible lane resources can currently be certified from this projection.

    Straight-line distances, nearby spawners and ready-save counts do not establish
    path feasibility, camp inventory, clear time, castability or a safe exit.
    """
    expected = decision_for_case(projection, case, protocol_sha256=decision.protocol_sha256)
    _require(decision == expected, "Evidence/decision input binding mismatch")
    static = dict(zip(STATIC_FEATURES, case["static"], strict=True))

    def fact(code, text, *, at=decision.key.t, kind="derived"):
        return Evidence(decision.key, code, text, at, projection["source_sha256"], kind)

    count = len(case["evidence"]["visible_creeps"])
    resource = fact(
        "visible_lane_resources",
        f"眼前可见{count}个敌方兵线单位。"
        if count
        else "眼前可见0个敌方兵线单位；未看见不证明资源不存在。",
        kind="visible",
    )
    hp, damage = static["hp_fraction"], static["recent_damage"]
    _require(damage is None or damage in (0, 1), "Recent damage must be a record flag")
    health_text = "当前生命比例未知" if hp is None else f"当前生命为最大生命的{hp * 100:.1f}%"
    damage_text = (
        "近4秒敌方英雄伤害记录无法判定"
        if damage is None
        else "近4秒有敌方英雄伤害记录（记录标记1，不是伤害量）"
        if damage == 1
        else "近4秒未记录到敌方英雄伤害（记录标记0，不代表未受任何伤害）"
    )
    state = fact(
        "current_health_and_damage",
        health_text + "；" + damage_text + "。仅使用决策快照之前的伤害记录。",
    )
    history = []
    codes = {
        -10: "visible_history_minus_10",
        -5: "visible_history_minus_5",
        0: "visible_history_current",
    }
    for offset, values in zip(HISTORY_OFFSETS, case["sequence"], strict=True):
        fields = dict(zip(SEQUENCE_FEATURES, values, strict=True))
        visible = fields["visible_enemies"]
        enemy, ally = fields["nearest_visible_enemy"], fields["nearest_ally"]
        _require(
            visible is None or type(visible) is int and visible >= 0,
            "Visible enemy count must be a nonnegative integer or missing",
        )
        _require(
            all(value is None or value >= 0 for value in (enemy, ally)),
            "Observed distances must be nonnegative or missing",
        )
        visible_text = (
            "队伍可见的存活敌方英雄人数未知"
            if visible is None
            else "队伍视野内未见存活敌方英雄（0名）"
            if visible == 0
            else f"队伍可见且可定位的存活敌方英雄：{visible}名"
        )
        enemy_text = (
            "最近可见敌方距离不适用（未见存活敌方英雄）"
            if enemy is None and visible == 0
            else "最近可见敌方直线距离未知"
            if enemy is None
            else f"最近可见敌方直线距离{enemy:g}游戏单位"
        )
        ally_text = (
            "最近存活队友直线距离未知（无可用目标或状态、位置证据不全）"
            if ally is None
            else f"最近存活队友直线距离{ally:g}游戏单位"
        )
        history.append(
            fact(
                codes[offset],
                "；".join((visible_text, enemy_text, ally_text)) + "。",
                at=decision.key.t + offset,
            )
        )
    history.append(
        fact(
            "visible_geometry_limits",
            "敌方可见记录和队友距离均覆盖全地图；直线距离不能证明通路可达、支援耗时或脱身条件，未见敌方不代表安全。",
        )
    )
    conditions = (
        ActionCondition(
            "stay_lane", "lane_resource_present", "met" if count else "unknown", (resource,)
        ),
        ActionCondition("stay_lane", "lane_clearance_feasible", "unknown", (state,)),
        ActionCondition("stay_lane", "lane_exit_feasible", "unknown", tuple(history)),
        ActionCondition("move_to_jungle", "camp_clearance_feasible", "unknown", (state,)),
        ActionCondition("move_to_jungle", "jungle_exit_feasible", "unknown", tuple(history)),
    )
    _require(
        type(methods) in (tuple, list), "Methods must be explicit observation/qualification pairs"
    )
    method_facts, method_changes, seen_methods = {}, [], set()
    for pair in methods:
        _require(type(pair) in (tuple, list) and len(pair) == 2, "Invalid method evidence pair")
        observation, qualification = pair
        _require(
            type(observation) is MethodObservation
            and observation.decision == decision
            and observation.source_sha256 == projection["source_sha256"]
            and observation.tick == case["evidence"]["tick"],
            "Method evidence differs from the decision's original frame",
        )
        _require(observation.method not in seen_methods, "Duplicate method observation")
        seen_methods.add(observation.method)
        _require(
            qualification is None or type(qualification) is MethodSourceQualification,
            "Expected independent method source qualification",
        )
        assessment = assess_method(observation=observation, qualification=qualification)
        limited = assessment["status"] == "cooldown_limited"
        code = f"method_{'cooldown_limited' if limited else 'record'}_{observation.method}"
        text = assessment["fact_text"]
        if limited:
            text += "；" + assessment["constraint_text"]
            method_changes.extend(assessment["change_conditions"])
        else:
            text += "；完整施放条件尚未确认，不能当作已就绪。"
        evidence = fact(code, text)
        names = (
            ("lane_exit_feasible", "jungle_exit_feasible")
            if observation.method == "antimage_blink"
            else ("lane_clearance_feasible", "camp_clearance_feasible")
        )
        for name in names:
            method_facts.setdefault(name, []).append(evidence)
    conditions = tuple(
        replace(condition, evidence=(*condition.evidence, *method_facts.get(condition.name, ())))
        for condition in conditions
    )
    return ActionEvidence(
        decision,
        conditions,
        change_conditions=(
            *dict.fromkeys(method_changes),
            "若计划短留，先确认收线需要的时间和可用撤离路径；这些条件成立后，再考虑继续收线。",
            "若准备转野，先确认目标营地当前资源、可达通路和清理能力；仅有营地位置还不够。",
            "敌方最新露头、队友接应或脱身手段变化后，重新核对原方案的暴露时间与撤离条件。",
        ),
        retreat_conditions=(
            "如果短留所需时间或脱身条件无法核实，可把先撤离作为待核备选；仍须确认撤向哪里、沿哪条可行路径。",
        ),
    )


def _after(clip, case):
    """Explicit second projection: future values enter only these separate payloads."""
    observed = case["observed"]
    _fields(
        observed,
        {"action", "route_reason", "route_path", "income", "risk"},
        "Observed fields differ from the registered projection",
    )
    action = observed["action"]
    _require(
        action in (*ACTIONS, "unknown") and case["action"] == action,
        "Observed route identity mismatch",
    )
    _require(_text(observed["route_reason"]), "Missing route observation reason")
    _fields(case["labels"], set(TASK_NAMES), "Observed label registry mismatch")
    behavior = None if action == "unknown" else int(action == "move_to_jungle")
    _require(case["labels"]["behavior_route"] == behavior, "Observed behavior label mismatch")
    binding = {
        name: clip[name]
        for name in ("clip_id", "decision_key", "patch", "build", "protocol_sha256", "input_sha256")
    }
    after_action = {
        "schema": ACTION_SCHEMA,
        **binding,
        "window_seconds": [0, 6],
        "action": None if action == "unknown" else action,
        "missing_reason": observed["route_reason"] if action == "unknown" else None,
    }
    _fields(observed["income"], {"20", "30"}, "Missing actual income windows")
    _fields(observed["risk"], {"20", "30"}, "Missing actual risk windows")
    observations = []
    for horizon in (30, 20):
        income = observed["income"][str(horizon)]
        _fields(income, {"creep", "neutral"}, "Missing actual income categories")
        for kind in ("creep", "neutral"):
            entry = income[kind]
            _fields(
                entry,
                {"counter", "event", "reason", "difference"}
                | (
                    {"gold_stream_reason"}
                    if type(entry) is dict and "gold_stream_reason" in entry
                    else set()
                ),
                "Invalid actual income",
            )
            stream_reason = entry.get("gold_stream_reason")
            _require(
                stream_reason
                in (
                    None,
                    "missing_recipient_gold_stream",
                    "unknown_gold_recipient",
                    "invalid_gold_amount",
                ),
                "Unregistered classified income stream diagnosis",
            )
            value = entry["counter"]
            _require(
                value is None or (_number(value) and value >= 0), "Invalid actual income value"
            )
            _require(
                (value is None) == (entry["reason"] is not None), "Income missingness mismatch"
            )
            task = f"income_{kind}_{horizon}"
            expected = None if action == "unknown" or stream_reason is not None else value
            _require(case["labels"][task] == expected, "Conditional income label mismatch")
            observations.append({"task": task, "value": value})
        risk = observed["risk"][str(horizon)]
        _fields(
            risk, {"target", "reason", "death_seconds", "observed_seconds"}, "Invalid actual risk"
        )
        value = risk["target"]
        _require(
            value is None or (type(value) is int and value in (0, 1)), "Invalid death observation"
        )
        _require((value is None) == (risk["reason"] is not None), "Risk missingness mismatch")
        task = f"risk_death_{horizon}"
        _require(case["labels"][task] == value, "Observed risk label mismatch")
        observations.append({"task": task, "value": value})
    return after_action, {
        "schema": OUTCOME_SCHEMA,
        **binding,
        "window_seconds": [0, 30],
        "observations": observations,
        "unchosen_outcomes": "unknown",
    }


@dataclass(frozen=True, slots=True)
class ReportBundle:
    """Immutable serialized stages; inspection properties return detached copies."""

    public_bytes: bytes
    action_bytes: tuple[tuple[str, bytes], ...]
    outcome_bytes: tuple[tuple[str, bytes], ...]

    @property
    def public(self):
        return parse_source_json(self.public_bytes)

    @property
    def after_action(self):
        return {key: parse_source_json(value) for key, value in self.action_bytes}

    @property
    def after_outcome(self):
        return {key: parse_source_json(value) for key, value in self.outcome_bytes}


def _model_limits(context, decisions, allowed, report_matches):
    """Render verified workflow status, never sample outcomes or eligibility grants."""
    if context is None:
        return {}
    _fields(
        context,
        {"validation_status", "training_matches_in_report", "task_validation"},
        "Unexpected model context fields",
    )
    statuses = {
        "no_frozen_model": "模型验证：尚无可信冻结模型，仅展示条件诊断。",
        "development_qualified_only": "模型验证：仅完成开发阶段检查，独立验证尚未完成。",
        "independent_completed": "模型验证：独立验证已结束，各任务是否通过须分别查看。",
        "independent_failed": "模型验证：独立验证流程失败，尚无可用的独立验收结论。",
    }
    status = context["validation_status"]
    _require(type(status) is str and status in statuses, "Unknown model validation status")
    training, tasks = context["training_matches_in_report"], context["task_validation"]
    _require(
        type(training) in (tuple, list)
        and all(type(mid) is int and mid > 0 for mid in training)
        and len(set(training)) == len(training)
        and set(training) <= report_matches,
        "Model context training matches differ from report inputs",
    )
    _require(
        type(tasks) is dict
        and set(tasks) <= set(TASK_NAMES)
        and all(value is None or type(value) is bool for value in tasks.values()),
        "Unexpected model task validation",
    )
    admitted = {name for item in allowed.values() for name, _artifact in item.admitted_models}
    _require(
        not decisions or set(tasks) == admitted,
        "Model task validation differs from trusted eligibility",
    )
    if status == "no_frozen_model":
        _require(not tasks and not training, "No-model context contains model claims")
    else:
        _require(bool(tasks), "Model context has no tasks")
        _require(
            all(
                type(value) is bool if status == "independent_completed" else value is None
                for value in tasks.values()
            ),
            "Model task validation conflicts with the verification stage",
        )
    task_notes = []
    for name in TASK_NAMES:
        if name not in tasks:
            continue
        task = task_spec(name)
        label = (
            "转野行为参照"
            if task.kind == "behavior"
            else f"{task.horizon}秒观察性死亡风险"
            if task.kind == "risk"
            else f"{'线上及敌方召唤物' if 'creep' in name else '野怪'}{task.horizon}秒收入"
        )
        result = (
            "通过独立验收（不代表行动建议已准入）"
            if tasks[name] is True
            else "独立验收未通过"
            if tasks[name] is False
            else "未完成独立验收"
        )
        task_notes.append(f"{label}：{result}")
    common = [statuses[status]]
    if task_notes:
        common.append("任务验证：" + "；".join(task_notes) + "。")
    return {
        key: (
            ["样本用途：本场比赛属于模型开发数据；这是开发样本回看，不能作为独立泛化验证。"]
            if key.match in training
            else []
        )
        + common
        for key in decisions
    }


def build_report(
    projections,
    *,
    protocol_sha256,
    predictions=(),
    eligibilities=(),
    model_context=None,
    methods=(),
):
    """Build three independent payload collections, never importing a fitted model.

    Absent eligibility means diagnosis only. Extra/duplicate/mismatched predictions
    or eligibility are rejected instead of being silently dropped or self-admitted.
    Optional model_context contains only verified workflow validation status and
    training membership; its fixed text templates cannot grant model eligibility.
    """
    _require(_hash(protocol_sha256), "Explicit protocol digest required")
    _require(type(projections) in (tuple, list), "Expected explicit projections")
    decisions, cases = {}, {}
    for projection in projections:
        _identity(projection, protocol_sha256=protocol_sha256)
        for case in projection["cases"]:
            decision = decision_for_case(projection, case, protocol_sha256=protocol_sha256)
            _require(decision.key not in cases, "Duplicate projected decision")
            decisions[decision.key] = decision
            cases[decision.key] = (projection, case)
    _require(
        type(predictions) in (tuple, list) and type(eligibilities) in (tuple, list),
        "Predictions and eligibility must be explicit DTO sequences",
    )
    grouped, allowed = {key: [] for key in cases}, {}
    for prediction in predictions:
        _require(
            type(prediction) is ReviewPrediction and prediction.key in cases,
            "Extra or untyped report prediction",
        )
        grouped[prediction.key].append(prediction)
    for eligibility in eligibilities:
        _require(
            type(eligibility) is ReviewEligibility and eligibility.decision.key in cases,
            "Extra or untrusted report eligibility",
        )
        key = eligibility.decision.key
        _require(key not in allowed, "Duplicate report eligibility")
        allowed[key] = eligibility
    model_limits = _model_limits(
        model_context, decisions, allowed, {projection["match_id"] for projection in projections}
    )
    _require(
        type(methods) in (tuple, list), "Methods must be explicit observation/qualification pairs"
    )
    method_groups, method_ids = {key: [] for key in cases}, set()
    for pair in methods:
        _require(type(pair) in (tuple, list) and len(pair) == 2, "Invalid method evidence pair")
        observation, qualification = pair
        _require(
            type(observation) is MethodObservation
            and observation.decision.key in cases
            and observation.decision == decisions[observation.decision.key],
            "Extra or mismatched method observation",
        )
        identity = observation.decision.key, observation.method
        _require(identity not in method_ids, "Duplicate method observation")
        method_ids.add(identity)
        method_groups[observation.decision.key].append((observation, qualification))
    clips, actions, outcomes = [], [], []
    for key, (projection, case) in cases.items():
        decision = decisions[key]
        eligibility = allowed.get(key) or ReviewEligibility(
            decision, "unavailable", reason_codes=("no_verified_model_eligibility",)
        )
        action_evidence = derive_action_evidence(
            projection, case, decision=decision, methods=method_groups[key]
        )
        conclusion = build_conclusion(
            decision=decision,
            predictions=grouped[key],
            eligibility=eligibility,
            action_evidence=action_evidence,
        )
        conclusion["conditional_plans"] = build_conditional_plans(
            decision=decision,
            action_evidence=action_evidence,
            predecision=_predecision(projection, case, protocol_sha256=protocol_sha256),
        )
        conclusion["limits"] = model_limits.get(key, []) + conclusion["limits"]
        action, outcome = _after(conclusion, case)
        clips.append(conclusion)
        actions.append((conclusion["clip_id"], _canonical(action)))
        outcomes.append((conclusion["clip_id"], _canonical(outcome)))
    public = {
        "schema": REPORT_SCHEMA,
        "patch": PATCH,
        "protocol_sha256": protocol_sha256,
        "clips": clips,
    }
    return ReportBundle(_canonical(public), tuple(actions), tuple(outcomes))


def _public_shape(public):
    """Reject additional fields at every public level, including diagnostic lists."""
    _fields(
        public, {"schema", "patch", "protocol_sha256", "clips"}, "Unexpected public report fields"
    )
    _require(
        public["schema"] == REPORT_SCHEMA
        and public["patch"] == PATCH
        and _hash(public["protocol_sha256"])
        and type(public["clips"]) is list,
        "Invalid public report identity",
    )
    ids, keys = set(), set()
    for clip in public["clips"]:
        _fields(clip, CLIP_FIELDS, "Unexpected public clip fields")
        _fields(clip["decision_key"], {"match", "hero", "t"}, "Invalid public decision key")
        key = CaseKey(**clip["decision_key"])
        decision = ReviewDecision(
            key, clip["patch"], clip["build"], clip["protocol_sha256"], clip["input_sha256"]
        )
        _require(
            clip["schema"] == CONCLUSION_SCHEMA
            and clip["protocol_sha256"] == public["protocol_sha256"]
            and clip["clip_id"] == clip_id(decision)
            and clip["clip_id"] not in ids
            and key not in keys,
            "Public clip binding or identity mismatch",
        )
        ids.add(clip["clip_id"])
        keys.add(key)
        for reason in clip["reasons"]:
            _fields(reason, EVIDENCE_FIELDS | {"action", "direction"}, "Unexpected reason fields")
        for row in clip["tradeoffs"]:
            _fields(row, EVIDENCE_FIELDS, "Unexpected tradeoff fields")
        for row in clip["conditions"]:
            _fields(
                row,
                {"action", "name", "label", "status", "evidence"},
                "Unexpected condition fields",
            )
            for item in row["evidence"]:
                _fields(item, EVIDENCE_FIELDS, "Unexpected condition evidence fields")
        for reading in clip["model_readings"]:
            _fields(reading, READING_FIELDS, "Unexpected model reading fields")
        validate_conditional_plans(clip["conditional_plans"], clip)
        _fields(
            clip["eligibility"],
            {"capability", "receipt_sha256", "reason_codes"},
            "Unexpected eligibility fields",
        )
        for field in ("change_conditions", "missing_evidence", "retreat_conditions", "limits"):
            _require(
                type(clip[field]) is list and all(_text(x) for x in clip[field]),
                "Invalid public diagnostic list",
            )
    return {clip["clip_id"]: clip for clip in public["clips"]}


def _validate_after(payload, clip, kind):
    base = {
        "schema",
        "clip_id",
        "decision_key",
        "patch",
        "build",
        "protocol_sha256",
        "input_sha256",
        "window_seconds",
    }
    extra = (
        {"action", "missing_reason"} if kind == "action" else {"observations", "unchosen_outcomes"}
    )
    _fields(payload, base | extra, "Unexpected reveal fields")
    _require(
        payload["schema"] == (ACTION_SCHEMA if kind == "action" else OUTCOME_SCHEMA),
        "Wrong reveal stage",
    )
    _require(
        all(payload[name] == clip[name] for name in base - {"schema", "window_seconds"}),
        "Reveal identity/source mismatch",
    )
    _require(
        payload["window_seconds"] == ([0, 6] if kind == "action" else [0, 30]),
        "Reveal window mismatch",
    )
    if kind == "action":
        _require(
            (payload["action"] in ACTIONS and payload["missing_reason"] is None)
            or (payload["action"] is None and _text(payload["missing_reason"])),
            "Invalid actual action",
        )
    else:
        _require(
            payload["unchosen_outcomes"] == "unknown" and type(payload["observations"]) is list,
            "Unselected outcomes must stay unknown",
        )
        seen = set()
        for row in payload["observations"]:
            _fields(row, {"task", "value"}, "Unexpected observation fields")
            _require(
                row["task"] in TASK_NAMES
                and row["task"] != "behavior_route"
                and row["task"] not in seen,
                "Invalid or duplicate observation task",
            )
            seen.add(row["task"])
            value = row["value"]
            _require(
                value is None
                or (
                    _number(value)
                    and value >= 0
                    and (
                        not row["task"].startswith("risk_")
                        or type(value) is int
                        and value in (0, 1)
                    )
                ),
                "Invalid observation value",
            )


def _no_symlinks(path):
    path = Path(path).absolute()
    _require(
        not any(part.is_symlink() for part in (path, *path.parents)),
        "Report paths must not contain symlinks",
    )
    return path


def export_report(bundle, destination, *, max_bytes=None):
    """Write a new report directory; existing files are never overwritten.

    The final manifest marks a complete export. A failed partial directory remains
    unservable and must not be mistaken for a completed report or auto-cleaned.
    """
    _require(type(bundle) is ReportBundle, "Expected a ReportBundle")
    _require(
        max_bytes is None or (type(max_bytes) is int and max_bytes >= 0),
        "Export byte budget must be an explicit nonnegative integer or None",
    )
    public = bundle.public
    clips = _public_shape(public)
    files = {"review.json": bundle.public_bytes}
    for kind, entries in (("action", bundle.action_bytes), ("outcome", bundle.outcome_bytes)):
        seen = set()
        for identity, payload in entries:
            _require(
                identity in clips and identity not in seen and type(payload) is bytes,
                "Invalid reveal inventory",
            )
            seen.add(identity)
            _validate_after(parse_source_json(payload), clips[identity], kind)
            files[f"after-{kind}/{identity}.json"] = payload
        _require(seen == set(clips), "Missing reveal stage for a clip")
    for name in ASSET_NAMES:
        files[name] = read_source_bytes(_no_symlinks(ASSETS / name))
    manifest = {
        "schema": EXPORT_SCHEMA,
        "protocol_sha256": public["protocol_sha256"],
        "files": {name: _sha(payload) for name, payload in files.items()},
    }
    manifest_bytes = _canonical(manifest)
    size_bytes = sum(map(len, files.values())) + len(manifest_bytes)
    _require(
        max_bytes is None or size_bytes <= max_bytes,
        "Report export exceeds the remaining storage budget",
    )
    destination = _no_symlinks(destination)
    destination.mkdir(parents=True, exist_ok=False)
    for name, payload in files.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(payload)
    with (destination / "export-manifest.json").open("xb") as stream:
        stream.write(manifest_bytes)
    return {
        "schema": EXPORT_SCHEMA,
        "directory": str(destination),
        "clips": len(clips),
        "public_sha256": manifest["files"]["review.json"],
        "manifest_sha256": _sha(manifest_bytes),
        "size_bytes": size_bytes,
    }


def make_server(report_root, *, port=0):
    """Return a loopback-only server; the caller owns serve_forever and shutdown.

    Only the exported file allowlist is addressable. Future payloads are opened and
    verified on their explicit GET, never while reading the initial public report.
    """
    _require(type(port) is int and 0 <= port <= 65535, "Invalid local report port")
    root = _no_symlinks(report_root).resolve(strict=True)
    _require(root.is_dir(), "Report root must be a directory")
    manifest = parse_source_json(read_source_bytes(_no_symlinks(root / "export-manifest.json")))
    _fields(manifest, {"schema", "protocol_sha256", "files"}, "Invalid export manifest")
    _require(
        manifest["schema"] == EXPORT_SCHEMA
        and _hash(manifest["protocol_sha256"])
        and type(manifest["files"]) is dict,
        "Invalid manifest identity",
    )

    def read_registered(name):
        expected = manifest["files"].get(name)
        _require(_hash(expected), "Unregistered report file")
        path = _no_symlinks(root / name)
        _require(path.resolve(strict=True).is_relative_to(root), "Report path escapes export root")
        payload = read_source_bytes(path)
        _require(_sha(payload) == expected, "Exported report file digest changed")
        return payload

    public_bytes = read_registered("review.json")
    public = parse_source_json(public_bytes)
    clips = _public_shape(public)
    _require(
        public["protocol_sha256"] == manifest["protocol_sha256"],
        "Manifest/public protocol mismatch",
    )
    names = {"review.json", *ASSET_NAMES}
    names.update(
        f"after-{kind}/{identity}.json" for kind in ("action", "outcome") for identity in clips
    )
    _require(
        set(manifest["files"]) == names
        and all(_hash(value) for value in manifest["files"].values()),
        "Report manifest contains missing or unregistered files",
    )
    types = {
        "index.html": "text/html; charset=utf-8",
        "app.js": "text/javascript; charset=utf-8",
        "style.css": "text/css; charset=utf-8",
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def respond(self, status, payload=b"", kind="text/plain; charset=utf-8", *, head=False):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
                "base-uri 'none'; form-action 'none'",
            )
            self.end_headers()
            if not head:
                self.wfile.write(payload)

        def handle_read(self, *, head=False):
            hosts = (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")
            if self.headers.get_all("Host", []) not in ([hosts[0]], [hosts[1]]) or any(
                name.lower() == "forwarded" or name.lower().startswith("x-forwarded-")
                for name in self.headers
            ):
                return self.respond(403, head=head)
            if self.headers.get("Origin") not in (None, *(f"http://{host}" for host in hosts)):
                return self.respond(403, head=head)
            if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
                return self.respond(403, head=head)
            path = urlsplit(self.path)
            if path.scheme or path.netloc or path.query or path.fragment:
                return self.respond(404, head=head)
            name = "index.html" if path.path == "/" else path.path.removeprefix("/")
            if name not in names or not path.path.startswith("/"):
                return self.respond(404, head=head)
            try:
                payload = public_bytes if name == "review.json" else read_registered(name)
                if name.startswith("after-"):
                    folder, identity = name.split("/")
                    _validate_after(
                        parse_source_json(payload),
                        clips[identity.removesuffix(".json")],
                        folder.removeprefix("after-"),
                    )
            except (OSError, ValueError):
                return self.respond(409, head=head)
            return self.respond(
                200, payload, types.get(name, "application/json; charset=utf-8"), head=head
            )

        def do_GET(self):
            self.handle_read()

        def do_HEAD(self):
            self.handle_read(head=True)

        def do_POST(self):
            self.respond(405)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
