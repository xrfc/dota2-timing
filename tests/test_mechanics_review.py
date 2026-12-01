"""Review annotation preserves old decisions and cannot erase effective blockers."""

from copy import deepcopy

import pytest

from dota_items.data.mechanics_patch_continuity import canonical_sha256
from dota_items.data.mechanics_review import CLOSED_CAPABILITIES, build_review


@pytest.fixture
def inputs():
    baseline = {
        "review_id": "fact-1",
        "subject": "skill",
        "mechanism": "stun",
        "condition": {"requires_shard": True},
        "condition_notes": ["keep old condition"],
        "user_approved_for_patch": True,
        "basis": "user:historical",
    }
    sha = canonical_sha256(baseline)
    old = {
        "review_id": "fact-1",
        "subject": "skill",
        "mechanism": "stun",
        "baseline_row": baseline,
        "baseline_row_sha256": sha,
        "blockers": ["raw_record_changed", "dependency_unresolved"],
        "review_lane": "engineering_review_required",
        "reuse_eligible": False,
        "mechanics_admitted": False,
    }
    assessment = {
        "review_id": "fact-1",
        "subject": "skill",
        "mechanism": "stun",
        "baseline_row": deepcopy(baseline),
        "baseline_row_sha256": sha,
        "original_blockers": list(old["blockers"]),
        "preserved_conditions_and_limits": ["no runtime proof"],
        **CLOSED_CAPABILITIES,
    }
    outcome = "source_difference_label_review_complete"
    continuity = {
        "schema": "mechanics-patch-continuity/1",
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "rows": [old, {"review_id": "out-of-batch", "review_lane": "engineering_review_required"}],
        "summary": {
            "review_lanes": {"engineering_review_required": 2},
            "historical_user_approvals": 1,
        },
        "patch_verified": False,
        **CLOSED_CAPABILITIES,
    }
    registration = {
        "schema": "mechanics-review-registration/1",
        "review_key": "fixture",
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "purpose": "bounded_mechanics_review",
        "continuity": {},
        "evidence": {},
        "limits_zh": ["not semantic certification"],
        "rows": [
            {
                "review_id": "fact-1",
                "baseline_row_sha256": sha,
                "assessment_sha256": canonical_sha256(assessment),
                "kind": "localization",
                "index": 0,
                "outcome": outcome,
            }
        ],
    }
    verified = {
        "rows": [
            {"kind": "localization", "index": 0, "assessment": assessment, "outcome": outcome}
        ],
        "verification": {"full_api_objects_rechecked": 4},
    }
    refs = {"evidence": {"localization": {"path": "/fixed/review.json", "sha256": "a" * 64}}}
    return continuity, verified, registration, refs


def project(inputs):
    old, verified, registration, refs = inputs
    return build_review(old, verified, registration, source_refs=refs)


def test_review_keeps_all_blockers_conditions_history_and_closed_capabilities(inputs):
    before = deepcopy(inputs)
    doc = project(inputs)
    row = doc["rows"][0]
    assert inputs == before
    assert row["original_continuity_row"] == inputs[0]["rows"][0]
    assert row["effective_blockers"] == ["raw_record_changed", "dependency_unresolved"]
    assert row["original_continuity_row"]["baseline_row"]["user_approved_for_patch"] is True
    assert row["target_user_approved_for_patch"] is False
    assert row["assessment"]["preserved_conditions_and_limits"] == ["no runtime proof"]
    assert row["evidence_ref"]["pointer"] == "/rows/0"
    assert doc["summary"]["engineering_review_rows_unchanged"] == 2
    assert doc["summary"]["engineering_rows_outside_this_review"] == 1
    assert doc["summary"]["formal_admitted_rows"] == 0
    for value in (doc, row):
        for flag in CLOSED_CAPABILITIES:
            assert value[flag] is False
    row["assessment"]["baseline_row"]["condition"]["requires_shard"] = False
    assert inputs == before


@pytest.mark.parametrize(
    "mutation",
    [
        "missing_assessment",
        "extra_assessment",
        "duplicate_assessment",
        "duplicate_registration",
        "unregistered_outcome",
        "wrong_kind",
        "wrong_position",
        "boolean_position",
        "negative_position",
        "changed_assessment",
        "changed_baseline",
        "removed_blocker",
        "wrong_subject",
        "wrong_mechanism",
        "old_lane",
        "old_eligible",
        "old_admitted",
        "capability",
        "summary",
        "patch",
        "missing_checks",
        "ignore_list",
        "old_patch_verified",
    ],
)
def test_rejects_inventory_identity_and_capability_changes(inputs, mutation):
    old, verified, registration, _ = inputs
    item = verified["rows"][0]
    row = item["assessment"]
    if mutation == "missing_assessment":
        verified["rows"].clear()
    elif mutation == "extra_assessment":
        extra = deepcopy(item)
        extra["assessment"]["review_id"] = "another"
        verified["rows"].append(extra)
    elif mutation == "duplicate_assessment":
        verified["rows"].append(deepcopy(item))
    elif mutation == "duplicate_registration":
        registration["rows"].append(deepcopy(registration["rows"][0]))
    elif mutation == "unregistered_outcome":
        item["outcome"] = "admitted"
    elif mutation == "wrong_kind":
        item["kind"] = "attribute_scope"
    elif mutation == "wrong_position":
        item["index"] = 1
    elif mutation == "boolean_position":
        item["index"] = False
    elif mutation == "negative_position":
        item["index"] = registration["rows"][0]["index"] = -1
    elif mutation == "changed_assessment":
        row["preserved_conditions_and_limits"].clear()
    elif mutation == "changed_baseline":
        row["baseline_row"]["condition"]["requires_shard"] = False
    elif mutation == "removed_blocker":
        row["original_blockers"].clear()
    elif mutation == "wrong_subject":
        row["subject"] = "other_skill"
    elif mutation == "wrong_mechanism":
        row["mechanism"] = "heal"
    elif mutation == "old_lane":
        old["rows"][0]["review_lane"] = "source_continuity_candidate"
        old["summary"]["review_lanes"] = {
            "source_continuity_candidate": 1,
            "engineering_review_required": 1,
        }
    elif mutation == "old_eligible":
        old["rows"][0]["reuse_eligible"] = True
    elif mutation == "old_admitted":
        old["rows"][0]["mechanics_admitted"] = True
    elif mutation == "capability":
        row["training_allowed"] = True
    elif mutation == "summary":
        old["summary"]["review_lanes"]["engineering_review_required"] = 1
    elif mutation == "patch":
        registration["target_patch"] = "7.42"
    elif mutation == "missing_checks":
        verified["verification"] = {}
    elif mutation == "ignore_list":
        registration["ignore_blockers"] = ["raw_record_changed"]
    elif mutation == "old_patch_verified":
        old["patch_verified"] = True
    # Even re-signing a changed assessment cannot erase its baseline or promotion guards.
    if mutation not in {"changed_assessment", "missing_assessment"}:
        registration["rows"][0]["assessment_sha256"] = canonical_sha256(row)
    with pytest.raises(ValueError):
        project(inputs)


@pytest.mark.parametrize("outcome", ["scope_narrowing_recommended", "scope_blocker_retained"])
def test_scope_advice_never_removes_original_effective_blocker(inputs, outcome):
    old, verified, registration, refs = inputs
    prior = old["rows"][0]
    item = verified["rows"][0]
    prior["blockers"] = item["assessment"]["original_blockers"] = [
        "official_note_scope_requires_review"
    ]
    item.update(kind="attribute_scope", outcome=outcome)
    entry = registration["rows"][0]
    entry.update(
        kind="attribute_scope",
        outcome=outcome,
        assessment_sha256=canonical_sha256(item["assessment"]),
    )
    refs["evidence"]["attribute_scope"] = refs["evidence"].pop("localization")
    row = project(inputs)["rows"][0]
    assert row["outcome"] == outcome
    assert row["effective_blockers"] == ["official_note_scope_requires_review"]
    assert row["applied_to_continuity"] is False
    assert row["reuse_eligible"] is False
