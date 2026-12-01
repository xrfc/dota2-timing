"""Reconstruct the explicitly selected final engineering review batches.

Source equality, scope review, and historical approvals remain separate from
gameplay admission. The IO boundary pins the selection and each reviewed packet.
"""

import hashlib
from collections import Counter
from copy import deepcopy
from pathlib import Path

from dota_items.data.mechanics_patch_continuity import canonical_sha256
from dota_items.data.mechanics_review_packet import CLOSED_CAPABILITIES, PURPOSE
from dota_items.data.mechanics_review_sources import ReviewSources, pointer_at, require
from dota_items.data.patch_source_delta import json_changes

SELECTION_PATH = "knowledge/mechanics/reviews/patch742a-completion-20261202/selection.json"
SELECTION_SHA256 = "6d987a2d9aab291ad2968211d0656d079cdf39c008846a167e0bdd499c51ce78"


def _ids(rows):
    require(isinstance(rows, list), "Explicit row inventory required")
    ids = [row.get("review_id") for row in rows]
    require(
        all(isinstance(rid, str) and rid for rid in ids) and len(ids) == len(set(ids)),
        "Duplicate or missing review identity",
    )
    return set(ids)


def _selection_rows(continuity, selection, batch, sources):
    require(
        selection.get("schema") == "mechanics-review-completion-selection/1"
        and selection.get("baseline_patch") == "7.42"
        and selection.get("target_patch") == "7.42a"
        and selection.get("purpose") == PURPOSE,
        "Invalid completion selection",
    )
    require(isinstance(batch, str) and batch in selection["batches"], "Unknown completion batch")
    _ids(continuity["rows"])
    prior = set()
    for entry in selection["previous_coverage"]:
        ref = entry["report"]
        name = Path(ref["path"])
        require(not name.is_absolute(), "Prior report path must be relative")
        document = sources.json({**ref, "path": str(sources.root / name)})
        require(entry["rows_pointer"] in {"/rows", "/evidence/rows"}, "Invalid coverage selector")
        ids = _ids(pointer_at(document, entry["rows_pointer"]))
        require(
            sorted(ids) == entry["review_ids"] and not prior & ids,
            "Prior coverage mismatch or overlap",
        )
        prior.update(ids)
    selected = set()
    for spec in selection["batches"].values():
        ids = spec["review_ids"]
        require(
            isinstance(ids, list) and ids == sorted(set(ids)) and ids,
            "Invalid completion row selection",
        )
        require(not (selected | prior) & set(ids), "Overlapping completion batches")
        selected.update(ids)
    queue = {
        r["review_id"]
        for r in continuity["rows"]
        if r["review_lane"] == "engineering_review_required"
    }
    require(selected | prior == queue, "Completion selection must cover the entire remaining queue")
    ids = set(selection["batches"][batch]["review_ids"])
    rows = [r for r in continuity["rows"] if r["review_id"] in ids]
    require(
        sorted({r["subject"] for r in rows}) == selection["batches"][batch]["subjects"],
        "Completion subject inventory mismatch",
    )
    return rows


def _scope_hits(scopes, subjects, heroes, mechanisms):
    return sorted(
        p
        for p, s in scopes.items()
        if subjects & set(s["subjects"])
        or heroes & set(s["hero_ids"])
        or mechanisms & set(s["mechanisms"])
    )


def _dependency_checks(engineering, sources):
    results = []
    for dependency in engineering["dependencies"]:
        old_ref, new_ref = dependency["old"], dependency["new"]
        old = sources.json(old_ref)
        new = sources.json(new_ref) if new_ref is not None else None
        status = dependency["status"]
        if new_ref is None:
            require(
                status
                in {
                    "historical_policy_retained",
                    "missing_transition",
                    "whole_document_changed_or_missing",
                },
                "Dependency status mismatch",
            )
            differences = None
        else:
            differences = json_changes(old, new)
            require(
                status
                == (
                    "whole_document_changed_or_missing"
                    if differences
                    else "whole_document_identical"
                ),
                "Dependency equality mismatch",
            )
        results.append(
            {
                "original_dependency": deepcopy(dependency),
                "old_document_sha256": canonical_sha256(old),
                "new_document_sha256": canonical_sha256(new) if new_ref else None,
                "complete_document_differences": differences,
                "current_approval_inferred": False,
            }
        )
    return results


def build_review_closure_evidence(continuity, selection, *, batch, pins, repository_root):
    """Rebuild all evidence in one fixed batch while keeping every original blocker."""
    require(
        continuity.get("schema") == "mechanics-patch-continuity/1"
        and continuity.get("baseline_patch") == "7.42"
        and continuity.get("target_patch") == "7.42a",
        "Invalid continuity identity",
    )
    for flag in (
        "formal_use_allowed",
        "action_review_allowed",
        "training_allowed",
        "patch_verified",
    ):
        require(continuity.get(flag) is False, "Continuity capability gate opened")
    sources = ReviewSources(pins, repository_root)
    originals = _selection_rows(continuity, selection, batch, sources)
    scope_rows = continuity["impact_scope"]["notes"]
    scopes = {s["pointer"]: s for s in scope_rows}
    require(len(scopes) == len(scope_rows), "Duplicate note scope")
    note_ref = deepcopy(continuity["impact_scope"]["patchnotes"])
    if not Path(note_ref["path"]).is_absolute():
        note_ref["path"] = str(sources.root / note_ref["path"])
    official = sources.json(note_ref)
    for pointer, scope in scopes.items():
        text = pointer_at(official, pointer)
        require(
            isinstance(text, str)
            and hashlib.sha256(text.encode()).hexdigest() == scope["note_sha256"],
            "Official note digest mismatch",
        )
    subjects = []
    for name in sorted({r["subject"] for r in originals}):
        rows = [r for r in originals if r["subject"] == name]
        proof = rows[0]["source_evidence"]
        require(
            all(canonical_sha256(r["source_evidence"]) == canonical_sha256(proof) for r in rows),
            "Inconsistent source evidence within subject",
        )
        source = sources.subject(name, proof)
        pointers = sorted(
            {
                p
                for r in rows
                for p in r["impact_note_pointers"]
                + r["engineering_continuity"]["impact_note_pointers"]
            }
        )
        source["notes"] = [
            {
                "pointer": p,
                "text": pointer_at(official, p),
                "scope": deepcopy(scopes[p]),
                "source_ref": note_ref,
                "official_container": deepcopy(
                    pointer_at(official, "/" + "/".join(p.split("/")[1:3]))
                ),
            }
            for p in pointers
        ]
        subjects.append({**source, **CLOSED_CAPABILITIES})
    subject_positions = {s["subject"]: i for i, s in enumerate(subjects)}
    positions = {r["review_id"]: i for i, r in enumerate(continuity["rows"])}
    rows = []
    for old in originals:
        baseline = old["baseline_row"]
        require(
            canonical_sha256(baseline) == old["baseline_row_sha256"]
            and baseline["review_id"] == old["review_id"]
            and baseline["subject"] == old["subject"]
            and baseline["mechanism"] == old["mechanism"]
            and isinstance(baseline.get("condition"), dict)
            and type(baseline.get("user_approved_for_patch")) is bool
            and old["baseline_user_approved_for_patch"] is baseline["user_approved_for_patch"]
            and old["baseline_candidate_usable"] is True
            and baseline["candidate_usable"] is True,
            "Original row identity or basis mismatch",
        )
        require(
            all(
                old.get(k) is False
                for k in ("target_user_approved_for_patch", "mechanics_admitted", "reuse_eligible")
            ),
            "Original row gate opened",
        )
        hits = _scope_hits(
            scopes, {old["subject"]}, set(old["source_evidence"]["hero_ids"]), {old["mechanism"]}
        )
        require(hits == old["impact_note_pointers"], "Official row scope mismatch")
        engineering = old["engineering_continuity"]
        dependency_hits = _scope_hits(
            scopes,
            set(engineering.get("dependency_subjects", [])),
            set(engineering.get("dependency_hero_ids", [])),
            set(engineering.get("dependency_mechanisms", [])),
        )
        require(
            dependency_hits == engineering["impact_note_pointers"], "Engineering scope mismatch"
        )
        blockers = sorted(
            set(
                old["source_evidence"]["reasons"]
                + engineering["reasons"]
                + (["official_note_scope_requires_review"] if hits else [])
            )
        )
        require(blockers == old["blockers"] and blockers, "Original blocker inventory mismatch")
        rows.append(
            {
                "review_id": old["review_id"],
                "subject": old["subject"],
                "mechanism": old["mechanism"],
                "continuity_pointer": f"/rows/{positions[old['review_id']]}",
                "original_continuity_row": deepcopy(old),
                "original_blockers": deepcopy(blockers),
                "effective_blockers": deepcopy(blockers),
                "condition": deepcopy(baseline["condition"]),
                "subject_pointer": f"/subjects/{subject_positions[old['subject']]}",
                "engineering_dependency_checks": _dependency_checks(engineering, sources),
                **CLOSED_CAPABILITIES,
            }
        )
    changes = [c for s in subjects for c in s["api_differences"]]
    numeric = [
        c for c in changes if all(type(c[k]) in (int, float) for k in ("old", "new") if k in c)
    ]
    text = [c for c in changes if all(type(c[k]) is str for k in ("old", "new") if k in c)]
    queue_size = sum(r["review_lane"] == "engineering_review_required" for r in continuity["rows"])
    pins.verify()
    return {
        "schema": "mechanics-review-packet-evidence/1",
        "purpose": PURPOSE,
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "batch": batch,
        "continuity_document_sha256": canonical_sha256(continuity),
        "selection_document_sha256": canonical_sha256(selection),
        "source_refs": {"patchnotes": note_ref},
        "original_continuity_summary": deepcopy(continuity["summary"]),
        "summary": {
            "subjects": len(subjects),
            "rows": len(rows),
            "engineering_review_rows_unchanged": queue_size,
            "engineering_rows_outside_this_packet": queue_size - len(rows),
            "production_labels_changed": 0,
            "formal_admitted_rows": 0,
            "new_user_approvals": 0,
            "runtime_events_verified": 0,
        },
        "verification": {
            "complete_api_objects_rechecked": sum(len(s["api_objects"]) for s in subjects),
            "complete_kv_definitions_rechecked": sum(len(s["kv_definitions"]) for s in subjects),
            "api_changed_numeric_leaves": len(numeric),
            "api_changed_text_leaves": len(text),
            "api_other_changes": len(changes) - len(numeric) - len(text),
            "api_numeric_change_types": dict(Counter(c["change"] for c in numeric)),
            "kv_literal_changes": sum(len(s["kv_literal_changes"]) for s in subjects),
            "related_official_notes_rechecked": len(
                {n["pointer"] for s in subjects for n in s["notes"]}
            ),
            "official_notes_rechecked": len(scopes),
            "baseline_rows_rechecked": len(rows),
            "hero_contexts_rechecked": len(sources.contexts),
            "engineering_rows_rechecked": sum(
                r["engineering_continuity"]["required"] for r in originals
            ),
            "source_files_rechecked": len(sources.cache),
            "source_drift": [],
        },
        "subjects": subjects,
        "rows": rows,
        "hero_contexts": sources.contexts,
        "original_global_capability_blocks": deepcopy(continuity.get("capability_blocks", [])),
        "limits_zh": [
            "完整来源差异及作用域可复验；人工语义审阅不是自动非影响证明或用户批准。",
            "本体未变不等于英雄属性、天赋、升级及跨技能交互未受影响。",
            "原行、历史依据、条件、排除、阻断与全局能力门禁全部保留。",
            "历史工程依赖文件没有新版本时保留其历史身份；不把缺证当不符合或当前批准。",
            "本次没有游戏运行时实测；来源版本身份边界仍沿用原continuity。",
        ],
        **CLOSED_CAPABILITIES,
    }
