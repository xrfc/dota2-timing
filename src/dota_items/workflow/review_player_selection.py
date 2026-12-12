"""Freeze a facilitator-only selection from the original development report."""

import hashlib
from pathlib import Path

from dota_items.contracts.review_study import ACTIONS, partition_for
from dota_items.data.review_study_registry import atomic
from dota_items.data.source_io import parse_source_json, read_source_bytes

REPO = Path(__file__).resolve().parents[3]
REPORT_ROOT = REPO / "data/review-study-742a-20261202/reports/development-models-v2-001"
CLOSEOUT = REPO / "docs/acceptance/review-study-development-20261203.json"
CLOSEOUT_SHA256 = "002fb5ff31b062be2a2f33a9411948b0f0537e41a656534ac1841b2ea8b50e03"
RULES = {
    "conditional_income": "同一时点有留线、转野两条非空的30秒线上及敌方召唤物条件收入读数。",
    "model_not_qualified": "野怪收入与死亡风险未达到开发门槛，原报告没有这两项的数值读数。",
    "action_unknown": "原报告0–6秒行动文件记录行动未知，同时给出了未识别原因。",
    "insufficient_route_support": (
        "两条条件收入可计算，但报告只核验模型可调用，缺少该局面两路线的局部可比证据。"
    ),
}
FAILED_TASKS = {"income_neutral_30", "risk_death_30"}


def _bound_json(path, expected):
    data = read_source_bytes(path)
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Frozen development source differs: {path.name}")
    return parse_source_json(data)


def _pool_membership(clip, action, local_support_unverified):
    readings = clip["model_readings"]
    creep = [r for r in readings if r["task"] == "income_creep_30"]
    usable = {r["action_condition"] for r in creep if r["value"] is not None}
    conditions = set()
    if usable == set(ACTIONS):
        conditions.add("conditional_income")
        if local_support_unverified:
            conditions.add("insufficient_route_support")
    if not any(r["task"] in FAILED_TASKS and r["value"] is not None for r in readings):
        conditions.add("model_not_qualified")
    if action["action"] is None and action["missing_reason"]:
        conditions.add("action_unknown")
    missing_route_reading = any(r["value"] is None and r["missing_reason"] for r in creep)
    return conditions, missing_route_reading


def _rank(purpose, clip_id):
    return hashlib.sha256(f"review-player-readthrough/1/{purpose}/{clip_id}".encode()).digest()


def _choose(pools, matches, unknown):
    """Fill scarce categories first, preserving distinct clips and preferring new matches."""
    used, used_matches, selected, coverage = set(), set(), [], {}
    for category in sorted(pools, key=lambda key: (len(pools[key]), key)):
        pool = pools[category]
        chosen = []
        while len(chosen) < 2:
            candidates = pool - used
            if not candidates:
                break
            clip_id = min(
                candidates,
                key=lambda key: (
                    matches[key] in used_matches,
                    key in unknown,
                    _rank(category, key),
                ),
            )
            used.add(clip_id)
            used_matches.add(matches[clip_id])
            chosen.append(clip_id)
            selected.append(dict(clip_id=clip_id, category=category, match=matches[clip_id]))
        coverage[category] = {
            "rule": RULES[category],
            "eligible_clips": len(pool),
            "eligible_matches": len({matches[key] for key in pool}),
            "action_known_clips": len(pool - unknown),
            "action_known_matches": len({matches[key] for key in pool - unknown}),
            "requested": 2,
            "selected": len(chosen),
            "shortfall": 2 - len(chosen),
        }
    # Presentation order is independent of both the category order and the recording's outcomes.
    return sorted(selected, key=lambda row: _rank("presentation", row["clip_id"])), coverage


def freeze_selection(destination: Path) -> dict:
    """Publish selection.json under the local pack. Identical restarts reuse the freeze."""
    closeout = _bound_json(CLOSEOUT, CLOSEOUT_SHA256)
    source = closeout["report"]
    if source["root"] != REPORT_ROOT.relative_to(REPO).as_posix():
        raise ValueError("Unexpected source report")
    receipt = _bound_json(REPORT_ROOT / "study-receipt.json", source["study_receipt"]["sha256"])
    manifest = _bound_json(
        REPORT_ROOT / "export-manifest.json", source["export_manifest"]["sha256"]
    )
    report = _bound_json(REPORT_ROOT / "review.json", source["public"]["sha256"])
    files = manifest["files"]
    clips = report["clips"]
    matches = {clip["clip_id"]: clip["decision_key"]["match"] for clip in clips}
    failed = closeout["tasks"]
    if (
        len(clips) != len(matches)
        or len(clips) != source["cases"]
        or len(set(matches.values())) != source["matches"]
        or set(matches.values()) != set(receipt["sample_matches"])
        or any(partition_for(match) != "development" for match in set(matches.values()))
        or receipt["sample_partition"] != "development"
        or receipt["evaluation_state"] != "sealed"
        or report["protocol_sha256"] != receipt["protocol_sha256"]
        or files["review.json"] != source["public"]["sha256"]
        or any(failed[k]["frozen"] or failed[k]["status"] != "completed" for k in FAILED_TASKS)
        or not FAILED_TASKS.isdisjoint(receipt["model_artifacts"])
    ):
        raise ValueError("Unexpected cohort, model qualification, or report binding")

    pools = {key: set() for key in RULES}
    unavailable = set()
    local_support_unverified = (
        receipt["prediction_support_meaning"] == "callability_only_not_local_comparability"
    )
    for clip in clips:
        key = clip["clip_id"]
        name = f"after-action/{key}.json"
        action = _bound_json(REPORT_ROOT / name, files[name])
        if action["clip_id"] != key or action["decision_key"] != clip["decision_key"]:
            raise ValueError("Action belongs to another decision")
        categories, missing_reading = _pool_membership(clip, action, local_support_unverified)
        for category in categories:
            pools[category].add(key)
        if missing_reading:
            unavailable.add(key)

    cases, coverage = _choose(pools, matches, pools["action_unknown"])
    for row in cases:
        key = row["clip_id"]
        row["action_sha256"] = files[f"after-action/{key}.json"]
        row["outcome_sha256"] = files[f"after-outcome/{key}.json"]
    selection = {
        "schema": "review-player-selection/1",
        "source": {
            "root": source["root"],
            "development_matches": source["matches"],
            "opportunities": source["cases"],
            "closeout_sha256": CLOSEOUT_SHA256,
            "public_sha256": source["public"]["sha256"],
            "manifest_sha256": source["export_manifest"]["sha256"],
            "study_receipt_sha256": source["study_receipt"]["sha256"],
        },
        "selection_rule": (
            "各类可重叠。按候选时点数从少到多、同数按类别键排序，每类最多两例。"
            "不复用时点；先选新比赛，再优先行动可辨的时点，同条件以固定SHA-256排序。"
            "最终另按presentation哈希排列。仅查看行动是否可辨；未按实际路线或后果挑例。"
        ),
        "coverage": coverage,
        "distinct_selected_matches": len({row["match"] for row in cases}),
        "alternative_support_definition": {
            "rule": "原报告已返回特定路线的creep读数条目，但支持检查使数值缺失并记载原因。",
            "eligible_clips": len(unavailable),
            "eligible_matches": len({matches[key] for key in unavailable}),
            "examined_clips": len(clips),
            "examined_matches": source["matches"],
            "shortfall_for_two": max(0, 2 - len(unavailable)),
        },
        "cases": cases,
    }
    atomic(Path(destination) / "selection.json", selection, immutable=True)
    return selection
