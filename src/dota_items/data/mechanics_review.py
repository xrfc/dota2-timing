"""Project registered engineering reviews without changing mechanics admission.

The IO boundary pins the registration and reconstructs continuity and source
evidence first. This layer binds each assessment to its exact old row and keeps
review outcomes separate from the unchanged effective blockers and capabilities.
"""

from collections import Counter
from copy import deepcopy

from dota_items.data.mechanics_patch_continuity import canonical_sha256

PURPOSE = "bounded_mechanics_review"
OUTCOMES = {
    "source_difference_label_review_complete": "localization",
    "scope_narrowing_recommended": "attribute_scope",
    "scope_blocker_retained": "attribute_scope",
}
CLOSED_CAPABILITIES = {
    "formal_use_allowed": False,
    "action_review_allowed": False,
    "training_allowed": False,
    "scoring_allowed": False,
    "patch_admission_allowed": False,
    "target_user_approved_for_patch": False,
}


def _index(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Explicit nonempty review inventory required")
    result = {}
    for row in rows:
        rid = row.get("review_id") if isinstance(row, dict) else None
        if not isinstance(rid, str) or not rid or rid in result:
            raise ValueError("Missing or duplicate review identity")
        result[rid] = row
    return result


def _registration(registration):
    if (
        not isinstance(registration, dict)
        or set(registration)
        != {
            "schema",
            "review_key",
            "baseline_patch",
            "target_patch",
            "purpose",
            "continuity",
            "evidence",
            "rows",
            "limits_zh",
        }
        or registration["schema"] != "mechanics-review-registration/1"
        or registration["baseline_patch"] != "7.42"
        or registration["target_patch"] != "7.42a"
        or registration["purpose"] != PURPOSE
        or not isinstance(registration["review_key"], str)
        or not registration["review_key"]
        or not isinstance(registration["limits_zh"], list)
        or not registration["limits_zh"]
        or any(not isinstance(x, str) or not x for x in registration["limits_zh"])
    ):
        raise ValueError("Invalid bounded review registration")
    entries = _index(registration["rows"])
    positions = set()
    for entry in entries.values():
        if (
            set(entry)
            != {
                "review_id",
                "baseline_row_sha256",
                "assessment_sha256",
                "kind",
                "index",
                "outcome",
            }
            or entry["outcome"] not in OUTCOMES
            or OUTCOMES[entry["outcome"]] != entry["kind"]
            or type(entry["index"]) is not int
            or entry["index"] < 0
        ):
            raise ValueError("Invalid registered review outcome or source position")
        position = (entry["kind"], entry["index"])
        if position in positions:
            raise ValueError("Duplicate registered source position")
        positions.add(position)
    return entries


def build_review(continuity, verified, registration, *, source_refs):
    """Bind every verified assessment to a registered identity, without promotion.

    Registration hashes are authoritative only after IO checks the code-pinned
    registration file. This function does not infer semantic truth from text or
    treat an AI review as a user approval.
    """
    entries = _registration(registration)
    if (
        continuity.get("schema") != "mechanics-patch-continuity/1"
        or continuity.get("baseline_patch") != "7.42"
        or continuity.get("target_patch") != "7.42a"
        or any(
            continuity.get(key) is not False
            for key in (
                "formal_use_allowed",
                "action_review_allowed",
                "training_allowed",
                "patch_verified",
            )
        )
    ):
        raise ValueError("Reconstructed closed 7.42a continuity required")
    old_rows = _index(continuity.get("rows"))
    lanes = dict(Counter(row.get("review_lane") for row in old_rows.values()))
    if continuity.get("summary", {}).get("review_lanes") != lanes:
        raise ValueError("Continuity lane summary differs from its rows")
    if not isinstance(verified, dict) or set(verified) != {"rows", "verification"}:
        raise ValueError("Verified evidence rows and checks required")
    if not isinstance(verified["verification"], dict) or not verified["verification"]:
        raise ValueError("Evidence verification counters missing")
    if not isinstance(verified["rows"], list):
        raise ValueError("Verified evidence inventory missing")
    assessments = {}
    for item in verified["rows"]:
        if not isinstance(item, dict) or set(item) != {"kind", "index", "assessment", "outcome"}:
            raise ValueError("Invalid verified assessment envelope")
        row = item["assessment"]
        rid = row.get("review_id") if isinstance(row, dict) else None
        if not isinstance(rid, str) or rid in assessments:
            raise ValueError("Missing or duplicate verified review identity")
        assessments[rid] = item
    if set(assessments) != set(entries) or not set(entries).issubset(old_rows):
        raise ValueError("Registered, verified and baseline review inventories differ")
    rows = []
    for rid, entry in entries.items():
        item, original = assessments[rid], old_rows[rid]
        assessment = item["assessment"]
        if (
            item["kind"] != entry["kind"]
            or type(item["index"]) is not int
            or item["index"] != entry["index"]
            or item["outcome"] != entry["outcome"]
            or canonical_sha256(assessment) != entry["assessment_sha256"]
            or original.get("baseline_row_sha256") != entry["baseline_row_sha256"]
            or canonical_sha256(original.get("baseline_row")) != entry["baseline_row_sha256"]
            or assessment.get("baseline_row") != original["baseline_row"]
            or assessment.get("baseline_row_sha256") != entry["baseline_row_sha256"]
            or assessment.get("original_blockers") != original.get("blockers")
            or any(assessment.get(k) != original.get(k) for k in ("subject", "mechanism"))
        ):
            raise ValueError("Assessment differs from registered evidence or original row")
        if (
            original.get("review_lane") != "engineering_review_required"
            or original.get("reuse_eligible") is not False
            or original.get("mechanics_admitted") is not False
            or not isinstance(original.get("blockers"), list)
            or not original["blockers"]
            or any(
                assessment.get(key) is not False
                for key in (
                    "formal_use_allowed",
                    "action_review_allowed",
                    "training_allowed",
                    "target_user_approved_for_patch",
                )
            )
        ):
            raise ValueError("Review cannot promote a baseline row or capability")
        required = (
            "raw_record_changed"
            if entry["kind"] == "localization"
            else "official_note_scope_requires_review"
        )
        if required not in original["blockers"]:
            raise ValueError("Review outcome does not address the original blocker")
        evidence = source_refs["evidence"][entry["kind"]]
        rows.append(
            {
                "review_id": rid,
                "subject": original["subject"],
                "mechanism": original["mechanism"],
                "outcome": entry["outcome"],
                "baseline_row_sha256": entry["baseline_row_sha256"],
                "original_continuity_row": deepcopy(original),
                "assessment": deepcopy(assessment),
                "evidence_ref": {**deepcopy(evidence), "pointer": f"/rows/{entry['index']}"},
                "original_blockers": deepcopy(original["blockers"]),
                "effective_blockers": deepcopy(original["blockers"]),
                "applied_to_continuity": False,
                "reuse_eligible": False,
                "mechanics_admitted": False,
                "runtime_verified": False,
                **CLOSED_CAPABILITIES,
            }
        )
    counts = dict(Counter(row["outcome"] for row in rows))
    return {
        "schema": "mechanics-review/1",
        "policy": "mechanics-bounded-review/7.42a-v1",
        "purpose": PURPOSE,
        "review_key": registration["review_key"],
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "status": "verified_engineering_review_no_admission_change",
        "source_refs": deepcopy(source_refs),
        "continuity_document_sha256": canonical_sha256(continuity),
        "original_continuity_summary": deepcopy(continuity["summary"]),
        "summary": {
            "rows": len(rows),
            "review_outcomes": counts,
            "engineering_review_rows_unchanged": lanes.get("engineering_review_required", 0),
            "engineering_rows_outside_this_review": lanes.get("engineering_review_required", 0)
            - len(rows),
            "production_labels_changed": 0,
            "formal_admitted_rows": 0,
            "new_user_approvals": 0,
            "runtime_events_verified": 0,
        },
        "verification": deepcopy(verified["verification"]),
        "rows": rows,
        "limits_zh": deepcopy(registration["limits_zh"]),
        **CLOSED_CAPABILITIES,
    }
