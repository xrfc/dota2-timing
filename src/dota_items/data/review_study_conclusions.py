"""Deterministic presentation of trusted predictions and predecision evidence.

No model imports, fitting, file access, postdecision payloads or scalar utility.
Conditional income, behavior frequency and observational death risk retain their
distinct meanings; their numerical ordering never chooses a preferred action.
"""

import hashlib
import json
from dataclasses import asdict

from dota_items.contracts.review_conclusion import (
    CONCLUSION_SCHEMA,
    REQUIRED_CONDITIONS,
    ActionEvidence,
    ReviewDecision,
    ReviewEligibility,
    ReviewPrediction,
)
from dota_items.contracts.review_study import ACTIONS, task_spec

ACTION_LABELS = {"stay_lane": "继续收线", "move_to_jungle": "离线转野"}
CONDITION_LABELS = {
    "lane_resource_present": "眼前兵线资源存在",
    "lane_accessible": "兵线位置可达",
    "lane_clearance_feasible": "具备在窗口内收线的能力",
    "lane_exit_feasible": "收线后的撤离条件可核对",
    "camp_resource_present": "目标营地当前资源存在",
    "jungle_route_reachable": "到达目标营地的路径与耗时可核对",
    "camp_clearance_feasible": "具备清理目标营地的能力",
    "jungle_exit_feasible": "转野后的撤离条件可核对",
}
SEMANTICS = {
    "behavior": "相似局面中玩家转野的频率估计，不代表最优动作。",
    "income": "以所列路线为条件的观察性分类收入估计；不是改变动作的因果收益。",
    "risk": "当前局面下的观察性死亡风险，不区分候选动作，也不证明某条路线安全。",
}
PRIMARY_PREDICTIONS = (
    *((task, action) for task in ("income_creep_30", "income_neutral_30") for action in ACTIONS),
    ("risk_death_30", None),
)
# These facts describe the scene; their presence is never a relative action advantage.
DIAGNOSTIC_CODES = frozenset(
    (
        "visible_lane_resources",
        "current_health_and_damage",
        "visible_history_minus_10",
        "visible_history_minus_5",
        "visible_history_current",
        "visible_geometry_limits",
        "method_record_antimage_blink",
        "method_record_juggernaut_blade_fury",
        "method_cooldown_limited_antimage_blink",
        "method_cooldown_limited_juggernaut_blade_fury",
    )
)


def clip_id(decision):
    """Identity includes the input and protocol; a revised source is a new clip."""
    if type(decision) is not ReviewDecision:
        raise ValueError("Expected exact ReviewDecision")
    payload = json.dumps(asdict(decision), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _bound(prediction, decision):
    return all(
        getattr(prediction, name) == getattr(decision, name)
        for name in ("key", "patch", "build", "protocol_sha256", "input_sha256")
    )


def _evidence(evidence):
    return {
        "code": evidence.code,
        "text": evidence.text,
        "observed_at": evidence.observed_at,
        "source_sha256": evidence.source_sha256,
        "kind": evidence.kind,
    }


def _reading(prediction):
    task = task_spec(prediction.task)
    if task.kind == "behavior":
        label = "相似局面的转野行为"
    elif task.kind == "risk":
        label = f"未来{task.horizon}秒观察性死亡风险"
    else:
        resource = "线上及敌方召唤物" if "creep" in task.name else "野怪"
        label = f"{ACTION_LABELS[prediction.action]}条件下 · {resource}{task.horizon}秒收入"
    return {
        "task": prediction.task,
        "kind": task.kind,
        "label": label,
        "action_condition": prediction.action,
        "value": prediction.value,
        "unit": "gold" if task.kind == "income" else "probability",
        "horizon_seconds": task.horizon,
        "meaning": SEMANTICS[task.kind],
        "missing_reason": prediction.missing_reason,
        "artifact_sha256": prediction.artifact_sha256,
    }


def _diagnostic_headline(conditions, action_evidence):
    """State the specific known fact and missing premise, without choosing an action."""
    method_codes = {
        evidence.code for condition in action_evidence.conditions for evidence in condition.evidence
    }
    if "method_cooldown_limited_antimage_blink" in method_codes:
        return "闪烁的新施放尚受冷却限制；暂不能计作就绪退路，两路线优先次序仍未定"
    if "method_cooldown_limited_juggernaut_blade_fury" in method_codes:
        return "剑刃风暴的新施放尚受冷却限制；不能据此否定已生效效果或其他清理手段"
    statuses = {(row["action"], row["name"]): row["status"] for row in conditions}
    visible = next(
        (
            evidence.text.rstrip("。")
            for condition in action_evidence.conditions
            if condition.action == "stay_lane"
            and condition.name == "lane_resource_present"
            and condition.status == "met"
            for evidence in condition.evidence
            if evidence.code == "visible_lane_resources"
        ),
        None,
    )
    gaps = [
        label
        for name, label in (("camp_resource_present", "库存"), ("jungle_route_reachable", "通路"))
        if statuses["move_to_jungle", name] == "unknown"
    ]
    if gaps:
        return f"{visible or '眼前的收线资源尚未确认'}；转野{'与'.join(gaps)}未核实"
    if visible:
        return f"{visible}；两条路线的优先次序仍需证据"
    return "当前证据仍不足以确定收线或转野的优先次序"


def build_conclusion(*, decision, predictions, action_evidence, eligibility):
    """Project strict DTOs; the caller supplies already authenticated eligibility.

    Research-only predictions may be displayed, but do not authorize an action
    preference. With product eligibility, explicit action conditions and directional
    evidence can support a conditional preference or a stated tradeoff. There are
    no probability cutoffs, reward weights, ranking from predictions or fallback.
    """
    if type(decision) is not ReviewDecision:
        raise ValueError("Expected exact ReviewDecision")
    if type(action_evidence) is not ActionEvidence or action_evidence.decision != decision:
        raise ValueError("Action evidence is not bound to this decision")
    if type(eligibility) is not ReviewEligibility or eligibility.decision != decision:
        raise ValueError("Trusted eligibility is not bound to this decision")
    if type(predictions) not in (list, tuple):
        raise ValueError("Predictions must be an explicit sequence of strict DTOs")
    identities = set()
    for prediction in predictions:
        if type(prediction) is not ReviewPrediction or not _bound(prediction, decision):
            raise ValueError("Prediction identity, patch, build, protocol or input mismatch")
        identity = (prediction.task, prediction.action)
        if identity in identities:
            raise ValueError("Duplicate task/route prediction")
        identities.add(identity)
        if (prediction.task, prediction.artifact_sha256) not in eligibility.admitted_models:
            raise ValueError("Prediction is absent from trusted task/artifact eligibility")

    declared = {(c.action, c.name): c for c in action_evidence.conditions}
    conditions, missing, feasible = [], [], {}
    for action in ACTIONS:
        statuses = []
        for name in REQUIRED_CONDITIONS[action]:
            condition = declared.get((action, name))
            status = "unknown" if condition is None else condition.status
            statuses.append(status)
            conditions.append(
                {
                    "action": action,
                    "name": name,
                    "label": CONDITION_LABELS[name],
                    "status": status,
                    "evidence": []
                    if condition is None
                    else list(map(_evidence, condition.evidence)),
                }
            )
            if status == "unknown":
                missing.append(f"{ACTION_LABELS[action]}：{CONDITION_LABELS[name]}尚未核实。")
        feasible[action] = all(status == "met" for status in statuses)

    readings = [_reading(prediction) for prediction in predictions]
    available = {(p.task, p.action) for p in predictions if p.value is not None}
    if any(identity not in available for identity in PRIMARY_PREDICTIONS):
        missing.append("30秒分类收入或观察性风险估计不完整；缺失不按零处理。")
    if eligibility.capability == "unavailable":
        missing.append("模型资格未通过；保留事前条件诊断。")
    elif eligibility.capability == "research-prediction":
        missing.append("当前资格限于研究预测，尚未具备产品行动建议资格。")

    directional = [
        reason for reason in action_evidence.reasons if reason.evidence.code not in DIAGNOSTIC_CODES
    ]
    reasons = [
        {
            "action": reason.action,
            "direction": reason.direction,
            **_evidence(reason.evidence),
        }
        for reason in directional
    ]
    shown = {reason.evidence for reason in directional}
    for condition in action_evidence.conditions:
        if condition.status == "unmet":
            reasons.extend(
                {"action": condition.action, "direction": "opposes", **_evidence(evidence)}
                for evidence in condition.evidence
            )
            shown.update(condition.evidence)
    facts = [
        *(reason.evidence for reason in action_evidence.reasons if reason not in directional),
        *(evidence for condition in action_evidence.conditions for evidence in condition.evidence),
    ]
    for evidence in facts:
        if evidence not in shown:
            reasons.append({"action": None, "direction": "diagnostic", **_evidence(evidence)})
            shown.add(evidence)
    tradeoffs = list(map(_evidence, action_evidence.tradeoffs))
    preferred, level = None, "insufficient_evidence"
    headline = "先核对关键条件，再比较收线与离线转野"
    if not missing:
        viable = [action for action, allowed in feasible.items() if allowed]
        positive = {reason.action for reason in directional if reason.direction == "supports"}
        negative = {reason.action for reason in directional if reason.direction == "opposes"}
        if not viable:
            headline = "两条路线都存在未满足的前提，先检查撤离条件"
        elif len(viable) == 1:
            if viable[0] not in negative and not tradeoffs:
                preferred = viable[0]
            else:
                missing.append("可行路线仍有反对证据或代价，尚不能确认条件倾向。")
        elif tradeoffs or len(positive) == 2 or (positive & negative):
            level = "tradeoff"
            headline = "两条路线各有条件与代价，需要保留取舍"
        elif len(positive) == 1 and not negative:
            preferred = next(iter(positive))
        else:
            missing.append("已核对可行性，但尚无足够方向性证据比较两条路线。")
        if preferred is not None:
            level = "conditional_tendency"
            headline = f"在已核对条件成立时，可优先考虑{ACTION_LABELS[preferred]}"
    if not reasons:
        reasons.append(
            {
                "action": None,
                "direction": "diagnostic",
                "code": "no_directional_evidence",
                "text": "现有模型数值不能单独决定行动；需要核对当前资源、路径与脱身条件。",
                "observed_at": None,
                "source_sha256": None,
                "kind": "diagnostic",
            }
        )
    change_conditions = list(action_evidence.change_conditions)
    if not change_conditions:
        change_conditions = [
            "目标资源、可达路径、清理能力或撤离条件发生变化时，重新比较两条路线。",
            "敌方最新露头或队友接应信息变化时，重新核对暴露时间与撤离条件。",
        ]
    if level == "insufficient_evidence" and headline == "先核对关键条件，再比较收线与离线转野":
        headline = _diagnostic_headline(conditions, action_evidence)
    return {
        "schema": CONCLUSION_SCHEMA,
        "clip_id": clip_id(decision),
        "decision_key": asdict(decision.key),
        "patch": decision.patch,
        "build": decision.build,
        "protocol_sha256": decision.protocol_sha256,
        "input_sha256": decision.input_sha256,
        "level": level,
        "headline": headline,
        "preferred_action": preferred,
        "reasons": reasons,
        "conditions": conditions,
        "tradeoffs": tradeoffs,
        "change_conditions": change_conditions,
        "missing_evidence": missing,
        "retreat_conditions": list(action_evidence.retreat_conditions),
        "model_readings": readings,
        "eligibility": {
            "capability": eligibility.capability,
            "receipt_sha256": eligibility.receipt_sha256,
            "reason_codes": list(eligibility.reason_codes),
        },
        "limits": [
            "条件倾向依据当前已核对证据；不是已验证的最优动作或因果效果。",
            "撤离仅作为带前提的分支，不是本轮拟合的动作或价值预测。",
        ],
    }
