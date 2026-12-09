"""Explicit-premise plans from bound current facts, without feasibility admission.

The trusted caller authenticates prepared sources and method qualifications. This
pure boundary accepts only the hashed predecision whitelist, never predictions,
actual actions, labels or outcomes. Public validation checks consistency, not the
truth of a frame: original entity identities remain the builder's responsibility.
"""

import hashlib
import json
import math
from copy import deepcopy
from dataclasses import asdict

from dota_items.contracts.review_conclusion import (
    REQUIRED_CONDITIONS,
    ActionEvidence,
    ReviewDecision,
)
from dota_items.contracts.review_study import ACTIONS, HISTORY_OFFSETS
from dota_items.data.review_study_conclusions import CONDITION_LABELS

SCHEMA = "review-study-conditional-plans/1"
SCOPE = "explicit_premises_not_current_feasibility"
RULE = "visible_lane_choice/1"
ANCHOR = "visible_lane_resources"
BLINK = "method_cooldown_limited_antimage_blink"
STATEMENTS = {
    "stay_lane": (
        "若这些具体兵线单位可交互，且可在计划停留窗口内处理并确认撤离办法，可将短留收线列为候选。"
    ),
    "move_to_jungle": (
        "若确认一个具体营地的当前资源、到达通路、清理能力及离开办法，可将离线转野列为候选。"
    ),
}
LIMITATIONS = {
    "stay_lane": (
        "可见目标仅证明当前选择场景；未满足或未知的执行前提仍须核对，"
        "不表示现在能处理完、能安全撤离或此方案更优。"
    ),
    "move_to_jungle": (
        "当前兵线事实只说明为何比较这两条路线，不证明野怪存在；"
        "目标营地尚未确认，不表示转野现在可执行或更优。"
    ),
}
BLINK_LIMIT = (
    "本快照闪烁的新施放受冷却限制，暂不能计作就绪退路；"
    "冷却、刷新或升级等状态变化后重新核对，不据此否定整条路线或未来30秒。"
)
NEXT_CHECKS = (
    "核对这些具体兵线单位能否交互、计划停留多久，以及处理后准备从哪里离开。",
    "若考虑转野，先确认具体目标营地及其当前资源，再核对到达、清理和离开办法。",
    "目标、敌方露头、路径或拟用手段变化后重新核对；当前两条方案保持并列。",
)
NO_ANCHOR = (
    "缺少具体可见兵线目标与同源资源事实的完整锚点，暂不生成通用路线方案；"
    "先核对当前快照，未见或未知不证明资源不存在。"
)
LIMITS = (
    "方案列出的执行前提仍须核实；未知仍为未知，不表示当前已经可执行。",
    "方案不排序，不证明某条路线更安全、收益更高或改变动作的因果优势。",
    "条件方案只依据当时事实；预测效果与局部可比性须分别核验，后续结果不作为事前理由。",
)

_PRE_FIELDS = {"key", "patch", "build", "source_sha256", "static", "sequence", "evidence"}
_EVIDENCE_FIELDS = {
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
}
_VALUE_FIELDS = {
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
_PLAN_FIELDS = {
    "action",
    "target",
    "anchor_codes",
    "statement",
    "prerequisites",
    "limitation",
}
_FACT_FIELDS = {"code", "text", "observed_at", "source_sha256", "kind"}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _fields(value, expected, message):
    _require(type(value) is dict and set(value) == expected, message)


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _hash(value):
    return (
        type(value) is str
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
    )


def _point(value):
    _require(
        type(value) is list and len(value) == 2 and all(map(_number, value)),
        "Plan coordinates must be an explicit finite pair",
    )


def _entities(value):
    _require(type(value) is list, "Plan targets must be explicit entities")
    seen = set()
    for entity in value:
        _fields(entity, {"entity_index", "entity_serial", "pos"}, "Unexpected target fields")
        identity = entity["entity_index"], entity["entity_serial"]
        _require(
            all(type(n) is int and n >= 0 for n in identity) and identity[0] not in seen,
            "Invalid or duplicate target identity",
        )
        seen.add(identity[0])
        _point(entity["pos"])


def _predecision(value, decision):
    _fields(value, _PRE_FIELDS, "Only the complete predecision whitelist is accepted")
    _fields(value["key"], {"match", "hero", "t"}, "Unexpected decision key fields")
    _require(
        value["key"] == asdict(decision.key)
        and type(value["key"]["match"]) is int
        and type(value["key"]["t"]) is int
        and type(value["key"]["hero"]) is str
        and value["patch"] == decision.patch
        and type(value["patch"]) is str
        and value["build"] == decision.build
        and type(value["build"]) is int
        and _hash(value["source_sha256"]),
        "Predecision identity or source differs from the decision",
    )
    static, sequence = value["static"], value["sequence"]
    _require(
        type(static) is list and len(static) == 7 and type(sequence) is list and len(sequence) == 3,
        "Unexpected predecision feature shape",
    )
    for row in (static, *sequence):
        _require(
            type(row) is list
            and len(row) == 7
            and all(item is None or _number(item) for item in row),
            "Invalid predecision feature values",
        )
    _require(type(static[0]) is int and static[0] == decision.key.t, "Static time mismatch")
    evidence = value["evidence"]
    _fields(evidence, _EVIDENCE_FIELDS, "Unexpected predecision evidence fields")
    _require(
        type(evidence["t"]) is int
        and evidence["t"] == decision.key.t
        and type(evidence["tick"]) is int
        and evidence["tick"] >= 0
        and type(evidence["observer_team"]) is int
        and evidence["observer_team"] in (2, 3)
        and evidence["position_rule"] == "U8_safelane_1_to_10min_lh15_gap25"
        and evidence["coordinate_space"] == "world"
        and evidence["camps_are_geometry_only"] is True
        and evidence["lane"] in ("top", "mid", "bot")
        and (evidence["save_means_source"] is None or _hash(evidence["save_means_source"])),
        "Predecision time, observer or coordinate semantics differ",
    )
    _point(evidence["front"])
    _entities(evidence["visible_creeps"])
    _require(
        type(static[2]) is int and static[2] == len(evidence["visible_creeps"]),
        "Visible target count differs from the source",
    )
    history = evidence["history"]
    _require(type(history) is list and len(history) == 3, "Missing predecision history")
    for row, offset in zip(history, HISTORY_OFFSETS, strict=True):
        _fields(row, {"t", "visible_enemies"}, "Unexpected historical fields")
        _require(
            type(row["t"]) is int
            and row["t"] == decision.key.t + offset
            and row["t"] >= 0
            and type(row["visible_enemies"]) is list,
            "Historical time differs from the decision",
        )
        seen = set()
        for marker in row["visible_enemies"]:
            _fields(marker, {"hero", "pos", "t", "tick"}, "Unexpected enemy marker fields")
            _require(
                type(marker["hero"]) is str
                and bool(marker["hero"].strip())
                and marker["hero"] not in seen
                and type(marker["t"]) is int
                and marker["t"] == row["t"]
                and type(marker["tick"]) is int
                and 0 <= marker["tick"] <= evidence["tick"],
                "Future, duplicate or mismatched enemy observation",
            )
            seen.add(marker["hero"])
            _point(marker["pos"])
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    _require(hashlib.sha256(encoded).hexdigest() == decision.input_sha256, "Input SHA mismatch")
    return evidence


def _resource_text(count):
    return (
        f"眼前可见{count}个敌方兵线单位。"
        if count
        else "眼前可见0个敌方兵线单位；未看见不证明资源不存在。"
    )


def _prerequisites(conditions, action):
    return [
        {
            "name": name,
            "status": conditions.get((action, name), "unknown"),
            "label": CONDITION_LABELS[name],
        }
        for name in REQUIRED_CONDITIONS[action]
    ]


def _limitation(action, blink):
    return LIMITATIONS[action] + (BLINK_LIMIT if blink else "")


def build_conditional_plans(*, decision, action_evidence, predecision):
    """Build parallel plans with unchanged premise states and copied source targets.

    ActionEvidence is supplied by the trusted workflow, including any separately
    authenticated method assessment. This function cannot grant that qualification.
    """
    _require(type(decision) is ReviewDecision, "Expected exact ReviewDecision")
    _require(
        type(action_evidence) is ActionEvidence and action_evidence.decision == decision,
        "Action evidence differs from the decision",
    )
    evidence = _predecision(predecision, decision)
    source = predecision["source_sha256"]
    facts = (
        *(item for condition in action_evidence.conditions for item in condition.evidence),
        *(reason.evidence for reason in action_evidence.reasons),
        *action_evidence.tradeoffs,
    )
    for fact in facts:
        _require(
            fact.key == decision.key and fact.source_sha256 == source,
            "Action evidence source differs from the original frame",
        )
        if fact.code in (ANCHOR, BLINK):
            _require(fact.observed_at == decision.key.t, "Current fact time mismatch")
            _require(
                fact.kind == ("visible" if fact.code == ANCHOR else "derived"),
                "Current fact observation kind mismatch",
            )
        if fact.code == ANCHOR:
            _require(
                fact.text == _resource_text(len(evidence["visible_creeps"])),
                "Resource fact differs from exact visible targets",
            )
    declared = {(row.action, row.name): row for row in action_evidence.conditions}
    statuses = {identity: row.status for identity, row in declared.items()}
    lane = declared.get(("stay_lane", "lane_resource_present"))
    anchors = [] if lane is None else [fact for fact in lane.evidence if fact.code == ANCHOR]
    _require(len(anchors) <= 1, "Duplicate lane resource anchor")
    if lane is not None and lane.status == "met":
        _require(bool(evidence["visible_creeps"]), "Resource met contradicts empty targets")
    available = bool(evidence["visible_creeps"] and anchors and lane.status == "met")
    blink_facts = []
    for row in action_evidence.conditions:
        current_blink = [fact for fact in row.evidence if fact.code == BLINK]
        if current_blink:
            _require(
                row.name in ("lane_exit_feasible", "jungle_exit_feasible"),
                "Blink limitation must remain attached to an exit condition",
            )
            blink_facts.extend(current_blink)
    _require(
        all(fact in blink_facts for fact in facts if fact.code == BLINK),
        "A reason alone cannot grant a Blink limitation",
    )
    blink = bool(blink_facts)
    plans = (
        [
            {
                "action": action,
                "target": {
                    "kind": "visible_lane_units" if action == "stay_lane" else "unconfirmed_camp",
                    "entities": deepcopy(evidence["visible_creeps"])
                    if action == "stay_lane"
                    else [],
                },
                "anchor_codes": [ANCHOR],
                "statement": STATEMENTS[action],
                "prerequisites": _prerequisites(statuses, action),
                "limitation": _limitation(action, blink),
            }
            for action in ACTIONS
        ]
        if available
        else []
    )
    return {
        "schema": SCHEMA,
        "status": "available" if available else "insufficient_anchors",
        "scope": SCOPE,
        "rule": RULE,
        "source_sha256": source,
        "tick": evidence["tick"],
        "observer_team": evidence["observer_team"],
        "plans": plans,
        "next_checks": list(NEXT_CHECKS) if available else [NO_ANCHOR],
        "limits": list(LIMITS),
    }


def validate_conditional_plans(value, clip):
    """Validate public shape and fact consistency; never authenticate original frames.

    The clip supplies its already validated decision identity and public evidence.
    No public payload contains the independent raw entity/tick/team reference, so
    this is deliberately not a substitute for build_conditional_plans or provenance.
    """
    _fields(value, _VALUE_FIELDS, "Unexpected conditional-plan fields")
    _require(
        value["schema"] == SCHEMA
        and value["scope"] == SCOPE
        and value["rule"] == RULE
        and value["status"] in ("available", "insufficient_anchors")
        and _hash(value["source_sha256"])
        and type(value["tick"]) is int
        and value["tick"] >= 0
        and type(value["observer_team"]) is int
        and value["observer_team"] in (2, 3)
        and type(value["plans"]) is list
        and type(value["next_checks"]) is list
        and value["limits"] == list(LIMITS),
        "Invalid conditional-plan identity or scope",
    )
    _require(type(clip) is dict, "Expected a public clip")
    _fields(clip.get("decision_key"), {"match", "hero", "t"}, "Missing public decision key")
    current = clip["decision_key"]["t"]
    _require(type(current) is int and current >= 0, "Invalid public decision time")
    _require(type(clip.get("conditions")) is list, "Missing public conditions")
    _require(type(clip.get("reasons")) is list, "Missing public reasons")
    expected = [(action, name) for action in ACTIONS for name in REQUIRED_CONDITIONS[action]]
    _require(len(clip["conditions"]) == len(expected), "Public conditions are incomplete")
    statuses, condition_facts = {}, []
    for row, identity in zip(clip["conditions"], expected, strict=True):
        _fields(row, {"action", "name", "label", "status", "evidence"}, "Invalid condition")
        _require(
            (row["action"], row["name"]) == identity
            and row["label"] == CONDITION_LABELS[identity[1]]
            and row["status"] in ("met", "unmet", "unknown")
            and type(row["evidence"]) is list,
            "Public condition order, label or status differs",
        )
        statuses[identity] = row["status"]
        for fact in row["evidence"]:
            _fields(fact, _FACT_FIELDS, "Invalid condition evidence")
            condition_facts.append((identity, fact))
    reasons = []
    for reason in clip["reasons"]:
        _fields(reason, _FACT_FIELDS | {"action", "direction"}, "Invalid public reason")
        if reason["code"] in (ANCHOR, BLINK):
            _require(
                reason["action"] is None and reason["direction"] == "diagnostic",
                "Current resource and method facts cannot become directional support",
            )
        reasons.append({name: reason[name] for name in _FACT_FIELDS})
    facts = [fact for _identity, fact in condition_facts] + reasons
    source = value["source_sha256"]
    _require(
        any(fact["source_sha256"] == source and fact["observed_at"] == current for fact in facts),
        "Plan source has no current public evidence",
    )
    for fact in facts:
        if fact["source_sha256"] is not None:
            _require(fact["source_sha256"] == source, "Public fact source mismatch")
        if fact["code"] in (ANCHOR, BLINK):
            _require(
                fact["source_sha256"] == source
                and type(fact["observed_at"]) is int
                and fact["observed_at"] == current
                and fact["kind"] == ("visible" if fact["code"] == ANCHOR else "derived"),
                "Public anchor source, time or kind mismatch",
            )
    anchors = [
        fact
        for identity, fact in condition_facts
        if identity == ("stay_lane", "lane_resource_present") and fact["code"] == ANCHOR
    ]
    _require(len(anchors) <= 1, "Duplicate public resource anchor")
    _require(
        sum(fact["code"] == ANCHOR for fact in reasons) <= 1,
        "Duplicate public resource reason",
    )
    blink_facts = []
    for identity, fact in condition_facts:
        if fact["code"] == BLINK:
            _require(
                identity[1] in ("lane_exit_feasible", "jungle_exit_feasible"),
                "Public Blink evidence escaped its exit scope",
            )
            _require(fact in reasons, "Public Blink condition lacks its diagnostic reason")
            blink_facts.append(fact)
    _require(
        all(fact in blink_facts for fact in facts if fact["code"] == BLINK),
        "A public reason alone cannot grant a Blink limitation",
    )
    blink = bool(blink_facts)
    if value["status"] == "insufficient_anchors":
        _require(not value["plans"] and value["next_checks"] == [NO_ANCHOR], "Unexpected plans")
        _require(
            not anchors or statuses["stay_lane", "lane_resource_present"] != "met",
            "Public resource anchor contradicts insufficient status",
        )
        return
    _require(
        len(value["plans"]) == 2
        and value["next_checks"] == list(NEXT_CHECKS)
        and len(anchors) == 1
        and statuses["stay_lane", "lane_resource_present"] == "met"
        and anchors[0] in reasons,
        "Available plans lack a matching public resource fact",
    )
    for plan, action in zip(value["plans"], ACTIONS, strict=True):
        _fields(plan, _PLAN_FIELDS, "Unexpected plan fields")
        _require(
            plan["action"] == action
            and plan["anchor_codes"] == [ANCHOR]
            and plan["statement"] == STATEMENTS[action]
            and plan["limitation"] == _limitation(action, blink)
            and plan["prerequisites"] == _prerequisites(statuses, action),
            "Plan order, premise states or fixed statements differ",
        )
        _fields(plan["target"], {"kind", "entities"}, "Unexpected plan target fields")
        target = plan["target"]
        _entities(target["entities"])
        _require(
            target["kind"]
            == ("visible_lane_units" if action == "stay_lane" else "unconfirmed_camp"),
            "Plan target kind mismatch",
        )
        if action == "stay_lane":
            _require(
                bool(target["entities"])
                and anchors[0]["text"] == _resource_text(len(target["entities"])),
                "Plan target count differs from the public resource anchor",
            )
        else:
            _require(not target["entities"], "Unconfirmed camp cannot claim entity targets")
