"""Narrow source-qualified cooldown conclusions, independent of model outcomes.

Pure DTO projection: no file reads, replay parsing, fitting or model imports.
Configuration hashes bind the common ability base as well as the exact hero KV.
Only Blink has current engineering support; Blade Fury remains factual/unknown.
"""

from dataclasses import asdict
from types import MappingProxyType

from dota_items.contracts.review_method import (
    METHOD_SCHEMA,
    REQUIRED_CERTIFICATIONS,
    MethodObservation,
    MethodSourceQualification,
    observation_digest,
)

SOURCE_BUILD = 6999
BASE_CONFIG_PATH = "knowledge/game-files/snapshots/2026-12-01/sources/scripts/npc/npc_abilities.txt"
BASE_CONFIG_SHA256 = "b177bb91247f9d9b279378773cc0250c6aca5cf3952bb3b7ec7845fdb1671478"
METHOD_CONFIGS = MappingProxyType(
    {
        "antimage_blink": (
            "knowledge/game-files/snapshots/2026-12-01/sources/scripts/npc/heroes/"
            "npc_dota_hero_antimage.txt",
            "cb325e48bdd42b036161ef2f8b0f2a513cace776202f9a7a03d46d9407a37f9e",
        ),
        "juggernaut_blade_fury": (
            "knowledge/game-files/snapshots/2026-12-01/sources/scripts/npc/heroes/"
            "npc_dota_hero_juggernaut.txt",
            "b685eb3875d47eceb86e2441be2767bb629c5bff27b403d82bd282a8e4f5f5ac",
        ),
    }
)
ENGINEERING_METHODS = frozenset(("antimage_blink",))
METHOD_LABELS = {"antimage_blink": "闪烁", "juggernaut_blade_fury": "剑刃风暴"}
SCOPE = "current_snapshot_direct_new_cast"
IDENTITY_LIMIT = (
    "技能行按所属英雄、帧内列表索引和精确技能名绑定；"
    "未提供独立技能实体句柄或serial，不能冒称已核验该实体身份。"
)
LIMITS = (
    "结论仅限当前记录快照下直接开始一次新的施放，不判断整条路线或未来30秒是否可行。",
    "冷却记录为零不证明精确归零，也不证明魔法、控制、目标和落点等施放条件满足。",
    "该技能已开始的施放或持续效果不被冷却结论否定；剑刃风暴可能仍在生效。",
    "不推断路线安全、收益优劣或因果效果，也不授予模型或产品行动建议资格。",
    IDENTITY_LIMIT,
)
CHANGE_CONDITIONS = (
    "冷却结束、刷新、升级或其他状态变化后，重新读取并核对当前技能条件。",
    "即使新的记录冷却为零，仍需另行核对充能、控制、魔法、目标与落点。",
    "不将当前读数当作必须等待的准确时长，也不据此预测未来30秒的可用性。",
)


def _qualification_reasons(observation, qualification):
    if qualification is None:
        return ["source_qualification_missing"], list(REQUIRED_CERTIFICATIONS)
    if type(qualification) is not MethodSourceQualification:
        raise ValueError("Expected independent MethodSourceQualification")
    if (
        qualification.decision != observation.decision
        or qualification.method != observation.method
        or qualification.observation_sha256 != observation_digest(observation)
    ):
        raise ValueError("Method qualification differs from the exact observation")
    if qualification.source_build is not None and (
        qualification.source_build != observation.decision.build
        or qualification.source_build != SOURCE_BUILD
    ):
        raise ValueError("Method qualification source build mismatch")
    for supplied, expected in (
        (qualification.base_config_sha256, BASE_CONFIG_SHA256),
        (qualification.method_config_sha256, METHOD_CONFIGS[observation.method][1]),
    ):
        if supplied is not None and supplied != expected:
            raise ValueError("Method qualification configuration source mismatch")
    reasons = []
    for value, reason in (
        (qualification.source_build, "source_build_missing"),
        (qualification.base_config_sha256, "base_configuration_missing"),
        (qualification.method_config_sha256, "method_configuration_missing"),
        (qualification.receipt_sha256, "source_receipt_missing"),
    ):
        if value is None:
            reasons.append(reason)
    if not qualification.no_charge_config_verified:
        reasons.append("no_charge_configuration_unverified")
    missing = [
        field for field in REQUIRED_CERTIFICATIONS if field not in qualification.certified_fields
    ]
    if missing:
        reasons.append("field_semantics_unverified")
    return reasons, missing


def assess_method(*, observation, qualification=None):
    """Return facts and a current cooldown constraint, never readiness or a route.

    The caller authenticates source bytes before constructing the independent
    qualification DTO. Unknown input is retained, and contradictory qualification
    bindings raise instead of silently degrading to a seemingly valid report.
    """
    if type(observation) is not MethodObservation:
        raise ValueError("Expected exact MethodObservation")
    reasons, missing = _qualification_reasons(observation, qualification)
    if observation.decision.build != SOURCE_BUILD:
        reasons.append("observation_build_not_supported")
    if observation.method not in ENGINEERING_METHODS:
        reasons.append("method_engineering_not_verified")
    if observation.level is None:
        reasons.append("level_missing")
    elif not 1 <= observation.level <= 4:
        reasons.append("learned_level_not_established")
    if observation.charges is None:
        reasons.append("charge_count_missing")
    elif observation.charges != 0:
        reasons.append("charge_count_outside_verified_configuration")
    if observation.in_phase is None:
        reasons.append("cast_phase_missing")
    elif observation.in_phase:
        reasons.append("cast_already_in_phase")
    if observation.cooldown is None:
        reasons.append("cooldown_missing")
    elif observation.cooldown <= 0:
        reasons.append("nonpositive_cooldown_does_not_establish_readiness")
    blocked = not reasons
    if blocked:
        headline = "当前记录状态下，新施放受冷却条件限制"
    elif observation.cooldown is not None and observation.cooldown > 0:
        headline = "记录到正的冷却读数；该技能当前完整施放条件尚未确认"
    else:
        headline = "保留当前技能记录；尚不能确认该技能现在可施放"
    level = "缺失" if observation.level is None else str(observation.level)
    cooldown = "缺失" if observation.cooldown is None else f"{observation.cooldown:g}秒"
    fact_text = (
        f"{METHOD_LABELS[observation.method]}的技能等级记录为{level}，冷却读数为{cooldown}。"
    )
    pointer = f"/heroes/{observation.hero_index}/abilities/{observation.ability_index}"
    return {
        "schema": METHOD_SCHEMA,
        "method": observation.method,
        "label": METHOD_LABELS[observation.method],
        "scope": SCOPE,
        "status": "cooldown_limited" if blocked else "unknown",
        "headline": headline,
        "fact_text": fact_text,
        "constraint_text": headline if blocked else None,
        "observation": asdict(observation),
        "observation_sha256": observation_digest(observation),
        "qualification": None if qualification is None else asdict(qualification),
        "reason_codes": reasons,
        "missing_certifications": missing,
        "source_refs": {
            "capture_sha256": observation.source_sha256,
            "frame_sha256": observation.frame_sha256,
            "frame_pointer": pointer,
            "base_configuration": {
                "path": BASE_CONFIG_PATH,
                "sha256": None if qualification is None else qualification.base_config_sha256,
            },
            "method_configuration": {
                "path": METHOD_CONFIGS[observation.method][0],
                "sha256": None if qualification is None else qualification.method_config_sha256,
            },
            "qualification_receipt_sha256": None
            if qualification is None
            else qualification.receipt_sha256,
        },
        "change_conditions": list(CHANGE_CONDITIONS),
        "limits": list(LIMITS),
    }
