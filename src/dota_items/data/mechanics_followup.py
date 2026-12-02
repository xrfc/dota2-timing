"""Verify source-bound follow-up proposals; never admit gameplay or alter old facts."""

import hashlib
import re
from pathlib import Path

from dota_items.data.mechanics_patch_continuity import canonical_sha256
from dota_items.data.mechanics_patch_continuity_io import read_continuity
from dota_items.data.patch_asset_evidence import EvidencePins, decode_json
from dota_items.data.source_io import read_source_bytes

PURPOSE = "mechanics_followup_proposals"
SCHEMA = "mechanics-followup/1"
INPUT_DIRECTORY = "reports/patch742a-followup-20261202/inputs"
INPUTS = {
    "batch1": (
        "reports/patch742a-review-consumer-20261202/r1/review.json",
        "27a686eb72b5d3f4c5ec1c866dfcda2533e59497c7989a4092ace8988b21c0d6",
    ),
    "batch2": (
        "reports/patch742a-parameter-review-20261202/r1/review.json",
        "26f2accde9c29a513070b7f5ab08f9e613d38416a373fff433a1850523ea5c92",
    ),
    "batch3": (
        f"{INPUT_DIRECTORY}/batch3-review.json",
        "b3e15ef46a626bb680535b635e09daafd73c0cd1a2c0eb5a08bd6fae026499c5",
    ),
    "batch4": (
        f"{INPUT_DIRECTORY}/batch4-review.json",
        "e3acf43ba0cb30ae30b138bc1e31b543d46dbaea8bcae9b3c633e7e0e31ae87d",
    ),
    "batch5": (
        f"{INPUT_DIRECTORY}/batch5-review.json",
        "0b1ea758105c2ce589211fad143818eb4d3905915e208a71967803d09de3919b",
    ),
    "batch6": (
        f"{INPUT_DIRECTORY}/batch6-review.json",
        "bbedc4266edaa8f0c6571d687069bc7175b0c593f82d242642035fef71e4c6d6",
    ),
    "batch7": (
        f"{INPUT_DIRECTORY}/batch7-review.json",
        "82261b7036845263789ac0313b6e44fc0e777aaab727cbcb35cb027713aa541e",
    ),
    "followups": (
        f"{INPUT_DIRECTORY}/followups-r2.json",
        "d7da837bd8f7e8e007241b51db6ef5527f739649f9844b0662720d78d272b758",
    ),
}
CLOSED = (
    "formal_use_allowed",
    "action_review_allowed",
    "training_allowed",
    "scoring_allowed",
    "patch_admission_allowed",
    "target_user_approval",
    "runtime_verified",
    "mechanics_admitted",
    "reuse_eligible",
    "semantic_nonimpact_certified",
    "target_user_approved_for_patch",
    "applied_to_continuity",
)
PRODUCER_FILES = (
    "src/dota_items/data/mechanics_followup.py",
    "scripts/verify_mechanics_followup.py",
)
CONTINUITY_DIRECTORY = "reports/patch742a-mechanics-20261201/r1"
CONTINUITY_SHA256 = "b8b057049b37b8ca1528a121c41dc5874bbc0591fc322188e66360532639d49f"
RECEIPT_SHA256 = "e5ac2669b5bb8738bc0a7830a1debd0bd0545ad7dc8f5b7799c44c025de1dfdc"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def same(a, b):
    return canonical_sha256(a) == canonical_sha256(b)


def pointer_at(document, pointer):
    require(
        isinstance(pointer, str) and (pointer == "" or pointer.startswith("/")), "Invalid pointer"
    )
    value = document
    for raw in pointer.split("/")[1:]:
        require(re.search(r"~(?![01])", raw) is None, "Invalid pointer escape")
        key = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(value, list):
            require(re.fullmatch(r"0|[1-9][0-9]*", key) is not None, "Invalid array index")
            require(int(key) < len(value), "Array index outside source")
            value = value[int(key)]
        else:
            require(isinstance(value, dict) and key in value, "Missing pointer member")
            value = value[key]
    return value


def local_ref(root, reference):
    require(
        isinstance(reference, dict) and set(reference) == {"path", "sha256"},
        "Explicit reference required",
    )
    name = reference["path"]
    require(isinstance(name, str) and not Path(name).is_absolute(), "Relative source path required")
    path = root / name
    require(path.resolve() == path and path.is_relative_to(root), "Source escapes repository")
    return {"path": str(path), "sha256": reference["sha256"]}


def verify_citation(citation, *, root, pins):
    require(isinstance(citation, dict), "Invalid citation")
    kind = citation.get("kind")
    fields = {"path", "sha256", "kind"}
    fields |= {"pointer", "value"} if kind == "json_pointer" else {"start", "end", "lines"}
    require(
        set(citation) == fields and kind in {"json_pointer", "text_lines"},
        "Invalid citation fields",
    )
    reference = local_ref(root, {k: citation[k] for k in ("path", "sha256")})
    pins.add(reference)
    raw = read_source_bytes(Path(reference["path"]))
    require(hashlib.sha256(raw).hexdigest() == reference["sha256"], "Citation source drift")
    if kind == "json_pointer":
        require(
            same(pointer_at(decode_json(raw), citation["pointer"]), citation["value"]),
            "Citation value mismatch",
        )
    else:
        start, end = citation["start"], citation["end"]
        lines = raw.decode("utf-8-sig").splitlines()
        require(
            type(start) is int and type(end) is int and 1 <= start <= end <= len(lines),
            "Invalid source lines",
        )
        require(lines[start - 1 : end] == citation["lines"], "Citation lines mismatch")


def prose(value):
    if isinstance(value, str):
        return value
    require(
        isinstance(value, list) and all(isinstance(v, str) for v in value),
        "Expected prose or prose list",
    )
    return "\n".join(value)


def normalize_test(test):
    require(
        test.get("execution_status") in {"not_run", "not_executed", "planned_not_executed"},
        "Runtime result not allowed",
    )
    require(all(test[k] is False for k in CLOSED if k in test), "Test capability claim")
    require(
        not ({"observed_result", "actual_result"} & set(test)), "Unexpected runtime observation"
    )

    def pick(*keys):
        found = [key for key in keys if key in test]
        require(len(found) == 1, "Ambiguous or absent test field")
        return prose(test[found[0]])

    conditions = pick("conditions", "conditions_zh")
    for key in ("steps_zh", "runtime_prerequisite_zh"):
        if key in test:
            conditions += "\n" + prose(test[key])
    return {
        "conditions": conditions,
        "control": pick("control", "control_zh", "controls_zh"),
        "observations": pick(
            "observations", "observation_fields", "required_record_fields", "record_fields"
        ),
        "limits": pick(
            "limits", "inference_limit_zh", "inference_boundary_zh", "forbidden_inferences_zh"
        ),
        "execution_status": "not_run",
    }


def verify_identity_scan(document, *, root, pins):
    audit = document.get("identity_search_audit")
    if audit is None:
        return
    manifest_path = "knowledge/hero-capabilities/snapshots/2026-12-01/manifest.json"
    refs = {ref["path"]: ref["sha256"] for ref in document["source_inventory"]}
    require(manifest_path in refs, "Identity scan manifest omitted")
    manifest = pins.read(local_ref(root, {"path": manifest_path, "sha256": refs[manifest_path]}))
    expected = {
        str(Path(manifest_path).parent / row["file"]): row["sha256"]
        for row in manifest["records"]
        if re.fullmatch(r"sources/hero-[0-9]+-(english|schinese)\.json", row["file"])
    }
    require(
        len(expected) == 2 * manifest["heroes"] == audit["api_files_scanned"],
        "Identity scan coverage mismatch",
    )
    require(
        all(refs.get(path) == digest for path, digest in expected.items()),
        "Identity scan source omitted",
    )
    require(
        audit["searched_ability_names"]
        == ["abyssal_underlord_portal_warp", "lone_druid_spirit_bear_summon_druid"]
        and audit["searched_numeric_ids"] == [1888, 1961],
        "Identity search changed",
    )
    matches = []
    for path, digest in expected.items():
        doc = pins.read(local_ref(root, {"path": path, "sha256": digest}))
        for hero in doc["result"]["data"]["heroes"]:
            if hero.get("id") == 1961:
                matches.append({"path": path, "hero_id": 1961})
            for ability in hero["abilities"]:
                if (
                    ability.get("name") in audit["searched_ability_names"]
                    or ability.get("id") in audit["searched_numeric_ids"]
                ):
                    matches.append(
                        {"path": path, "name": ability.get("name"), "id": ability.get("id")}
                    )
    require(
        not matches
        and audit["matching_numeric_or_named_subability_records"] == []
        and audit["numeric_identity_resolved"] is False,
        "Identity gap must be re-reviewed",
    )


def verify_supporting_document(document, *, root, pins):
    """Pin every declared reference, including scan inventories, and check all citations."""
    if isinstance(document, list):
        for item in document:
            verify_supporting_document(item, root=root, pins=pins)
    elif isinstance(document, dict):
        for field in ("source_inventory", "source_files_read", "scanned_files"):
            if field in document:
                refs = document[field]
                require(isinstance(refs, list) and refs, "Invalid declared source list")
                require(
                    all(
                        isinstance(ref, dict) and "path" in ref and "sha256" in ref for ref in refs
                    ),
                    "Incomplete declared source reference",
                )
        if document.get("kind") in {"json_pointer", "text_lines"}:
            verify_citation(document, root=root, pins=pins)
        elif "path" in document and "sha256" in document:
            name = document["path"]
            require(isinstance(name, str), "Invalid attachment source path")
            path = Path(name)
            if path.is_absolute():
                require(path.is_relative_to(root), "Attachment reference outside repository")
                name = str(path.relative_to(root))
            pins.add(local_ref(root, {"path": name, "sha256": document["sha256"]}))
        inventory = document.get("used_files")
        if inventory is not None:
            require(isinstance(inventory, dict), "Invalid declared source inventory")
            for name, digest in inventory.items():
                verify_supporting_document({"path": name, "sha256": digest}, root=root, pins=pins)
        for key, value in document.items():
            if key != "used_files":
                verify_supporting_document(value, root=root, pins=pins)


def index_rows(rows):
    require(isinstance(rows, list), "Rows required")
    result = {}
    for row in rows:
        require(isinstance(row, dict) and isinstance(row.get("review_id"), str), "Invalid row")
        rid = row["review_id"]
        require(rid and rid not in result, "Duplicate review ID")
        result[rid] = row
    return result


def _nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def _closed(document):
    require(
        all(document.get(key) is False for key in CLOSED), "Follow-up cannot grant capabilities"
    )


def validate_dossier(packet, *, continuity, inputs, root, pins):
    """Check coverage, original bindings and cited bytes, not the truth of human proposals."""
    require(isinstance(packet, dict) and packet.get("schema") == SCHEMA, "Invalid follow-up schema")
    require(
        packet.get("purpose") == PURPOSE and packet.get("target_patch") == "7.42a",
        "Invalid follow-up scope",
    )
    _closed(packet)
    require(packet.get("baseline_patch") == "7.42", "Invalid baseline patch")
    original = index_rows(continuity["rows"])
    prior, reviewed = {}, {}
    for i in range(1, 8):
        doc = inputs[f"batch{i}"]
        rows = index_rows(doc["rows"] if i <= 2 else doc["evidence"]["rows"])
        require(not (set(rows) & set(reviewed)), "Review batches overlap")
        for rid, row in rows.items():
            require(
                rid in original and same(row["original_continuity_row"], original[rid]),
                "Prior row does not bind continuity",
            )
        reviewed.update(rows)
        if i <= 4:
            prior.update(rows)
    queue = {
        rid for rid, row in original.items() if row["review_lane"] == "engineering_review_required"
    }
    require(set(reviewed) == queue, "Original engineering queue coverage mismatch")
    gaps = index_rows(inputs["followups"]["priority_gaps"])
    require(not (set(gaps) & set(prior)), "Priority gaps overlap prior batches")
    for rid, gap in gaps.items():
        require(
            rid in reviewed and gap["subject"] == original[rid]["subject"],
            "Invalid priority gap identity",
        )
    scope = packet.get("scope")
    expected_scope = {
        "priority_rows": len(gaps),
        "prior_rows_screened": len(prior),
        "engineering_queue_unchanged": len(queue),
    }
    require(same(scope, expected_scope), "Follow-up coverage counters mismatch")
    inventory = index_rows(packet.get("inventory"))
    require(set(inventory) == set(prior) | set(gaps), "Incomplete follow-up inventory")
    selected = set()
    for rid, item in inventory.items():
        require(same(item.get("original_continuity_row"), original[rid]), "Original row altered")
        require(
            item.get("origin") == ("priority49" if rid in gaps else "prior109"),
            "Wrong inventory origin",
        )
        require(
            _nonempty(item.get("reason_zh")) and type(item.get("followup_required")) is bool,
            "Inventory disposition required",
        )
        require(rid not in gaps or item["followup_required"], "Priority gap omitted")
        _closed(item)
        if item["followup_required"]:
            selected.add(rid)
    cases = packet.get("cases")
    require(isinstance(cases, list) and cases, "Follow-up cases required")
    covered, case_ids = set(), set()
    citation_count = test_count = 0
    for case in cases:
        require(isinstance(case, dict) and _nonempty(case.get("case_id")), "Case identity required")
        require(case["case_id"] not in case_ids, "Duplicate case identity")
        case_ids.add(case["case_id"])
        ids = case.get("review_ids")
        require(
            isinstance(ids, list) and ids and all(isinstance(i, str) for i in ids),
            "Case rows required",
        )
        require(len(ids) == len(set(ids)) and not (set(ids) & covered), "Duplicate case coverage")
        require(set(ids) <= selected, "Case contains unselected rows")
        require(
            all(original[i]["subject"] == case.get("subject") for i in ids), "Case subject mismatch"
        )
        covered.update(ids)
        _closed(case)
        for key in ("new_evidence_zh", "candidate_revision_zh", "remaining_gap_zh"):
            require(_nonempty(case.get(key)), "Case evidence and limits required")
        citations = case.get("citations")
        require(isinstance(citations, list) and citations, "Cited source evidence required")
        for citation in citations:
            verify_citation(citation, root=root, pins=pins)
        citation_count += len(citations)
        tests = case.get("test_cases")
        require(isinstance(tests, list) and tests, "Minimal verification cases required")
        for test in tests:
            require(
                isinstance(test, dict) and test.get("execution_status") == "not_run",
                "Runtime evidence is not accepted by this interface",
            )
            require(
                set(test)
                == {"conditions", "control", "observations", "limits", "execution_status"},
                "Unexpected test claim",
            )
            for key in ("conditions", "control", "observations", "limits"):
                require(_nonempty(test.get(key)), "Incomplete verification case")
        test_count += len(tests)
    require(covered == selected, "Selected follow-ups lack evidence cases")
    return {
        **expected_scope,
        "followup_rows": len(selected),
        "prior_followup_rows": len(selected & set(prior)),
        "cases": len(cases),
        "citations": citation_count,
        "planned_tests": test_count,
        "runtime_tests_executed": 0,
        "production_rows_changed": 0,
        "formal_admitted_rows": 0,
        "screened_without_additional_specific_gap": len(prior) - len(selected & set(prior)),
    }


def verify_followup(packet_ref, *, repository_root, target_patch="7.42a", purpose=PURPOSE):
    """Verify a caller-pinned proposal dossier against registered earlier review snapshots."""
    require(target_patch == "7.42a" and purpose == PURPOSE, "Unsupported follow-up use")
    root = Path(repository_root).resolve()
    pins = EvidencePins()
    for name in PRODUCER_FILES:
        pins.track(root / name)
    require(Path(packet_ref["path"]).is_relative_to(root), "Dossier outside repository")
    packet = pins.read(packet_ref)
    expected_inputs = {k: {"path": path, "sha256": sha} for k, (path, sha) in INPUTS.items()}
    require(same(packet.get("input_refs"), expected_inputs), "Unregistered prior review sources")
    inputs = {k: pins.read(local_ref(root, ref)) for k, ref in expected_inputs.items()}
    continuity_ref = {
        "path": str(root / CONTINUITY_DIRECTORY / "continuity.json"),
        "sha256": CONTINUITY_SHA256,
    }
    receipt_ref = {
        "path": str(root / CONTINUITY_DIRECTORY / "receipt.json"),
        "sha256": RECEIPT_SHA256,
    }
    receipt = pins.read(receipt_ref)
    pins.add(continuity_ref)
    continuity = read_continuity(
        continuity_ref, receipt_ref, target_patch="7.42a", repository_root=root
    )
    for path, digest in receipt["used_files"].items():
        require(Path(path).is_relative_to(root), "Continuity source outside repository")
        pins.add({"path": path, "sha256": digest})
    attachments = packet.get("attachments")
    require(
        isinstance(attachments, dict) and attachments, "Supporting evidence attachments required"
    )
    attachment_docs = {}
    for name, ref in attachments.items():
        document = pins.read(local_ref(root, ref))
        verify_supporting_document(document, root=root, pins=pins)
        verify_identity_scan(document, root=root, pins=pins)
        attachment_docs[name] = document
    screening = packet.get("screening_inventory")
    require(
        isinstance(screening, dict) and set(screening) == {"attachment", "pointer"},
        "Screening inventory binding required",
    )
    require(screening["attachment"] in attachment_docs, "Unknown screening attachment")
    source_inventory = index_rows(
        pointer_at(attachment_docs[screening["attachment"]], screening["pointer"])
    )
    prior_ids = set()
    for i in range(1, 5):
        prior_ids.update(
            index_rows(
                inputs[f"batch{i}"]["rows"] if i <= 2 else inputs[f"batch{i}"]["evidence"]["rows"]
            )
        )
    require(set(source_inventory) == prior_ids, "Incomplete source screening inventory")
    for item in packet.get("inventory", []):
        if item.get("review_id") in prior_ids:
            original_item = source_inventory[item["review_id"]]
            for key in ("followup_required", "reason_zh", "original_continuity_row"):
                require(
                    same(item.get(key), original_item.get(key)), "Screening disposition altered"
                )
    for case in packet.get("cases", []):
        reference = case.get("source_case")
        require(
            isinstance(reference, dict) and set(reference) == {"attachment", "pointer", "sha256"},
            "Source case binding required",
        )
        require(reference["attachment"] in attachment_docs, "Unknown source case attachment")
        original_case = pointer_at(attachment_docs[reference["attachment"]], reference["pointer"])
        require(
            canonical_sha256(original_case) == reference["sha256"], "Source case selector mismatch"
        )
        require(
            same(original_case.get("review_ids"), case.get("review_ids"))
            and original_case.get("subject") == case.get("subject"),
            "Source case identity mismatch",
        )
        for key in ("new_evidence_zh", "candidate_revision_zh", "remaining_gap_zh"):
            require(case.get(key) == prose(original_case.get(key)), "Source case prose mismatch")
        require(
            same(case.get("citations"), original_case.get("citations")),
            "Source case citations mismatch",
        )
        require(
            same(case.get("test_cases"), [normalize_test(t) for t in original_case["test_cases"]]),
            "Source test projection mismatch",
        )
    summary = validate_dossier(packet, continuity=continuity, inputs=inputs, root=root, pins=pins)
    pins.verify()
    return {
        "schema": "mechanics-followup-verification/1",
        "status": "passed",
        "packet": packet_ref,
        "summary": summary,
        "used_files": pins.inventory,
        **{k: False for k in CLOSED},
        "limitations": [
            "Checks cited bytes and original bindings; human proposals are not new rulings.",
            "Planned runtime cases are not executed or authorized by this verifier.",
        ],
    }
