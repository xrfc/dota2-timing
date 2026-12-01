"""Verify a registered engineering review packet; no gameplay admission or publication."""

from pathlib import Path

from dota_items.data.mechanics_patch_continuity import canonical_sha256
from dota_items.data.mechanics_patch_continuity_io import read_continuity
from dota_items.data.mechanics_review_closure import (
    SELECTION_PATH,
    SELECTION_SHA256,
    build_review_closure_evidence,
)
from dota_items.data.mechanics_review_packet import (
    CLOSED_CAPABILITIES,
    build_review_packet_evidence,
)
from dota_items.data.patch_asset_evidence import EvidencePins, validate_ref

PACKET_PATH = "knowledge/mechanics/reviews/patch742a-batch3-20261202/review.json"
PACKET_SHA256 = "b3e15ef46a626bb680535b635e09daafd73c0cd1a2c0eb5a08bd6fae026499c5"
BATCH4_PACKET_PATH = "knowledge/mechanics/reviews/patch742a-batch4-20261202/review.json"
BATCH4_PACKET_SHA256 = "e3acf43ba0cb30ae30b138bc1e31b543d46dbaea8bcae9b3c633e7e0e31ae87d"
COMPLETION_PACKETS = {
    "batch5": {
        "path": "knowledge/mechanics/reviews/patch742a-batch5-20261202/review.json",
        "sha256": "0b1ea758105c2ce589211fad143818eb4d3905915e208a71967803d09de3919b",
    },
    "batch6": {
        "path": "knowledge/mechanics/reviews/patch742a-batch6-20261202/review.json",
        "sha256": "bbedc4266edaa8f0c6571d687069bc7175b0c593f82d242642035fef71e4c6d6",
    },
    "batch7": {
        "path": "knowledge/mechanics/reviews/patch742a-batch7-20261202/review-r2.json",
        "sha256": "82261b7036845263789ac0313b6e44fc0e777aaab727cbcb35cb027713aa541e",
    },
}
CONTINUITY_PATH = "reports/patch742a-mechanics-20261201/r1"
CONTINUITY_SHA256 = "b8b057049b37b8ca1528a121c41dc5874bbc0591fc322188e66360532639d49f"
CONTINUITY_RECEIPT_SHA256 = "e5ac2669b5bb8738bc0a7830a1debd0bd0545ad7dc8f5b7799c44c025de1dfdc"
PURPOSE = "bounded_source_review_packet"
PRODUCER_FILES = (
    "src/dota_items/data/mechanics_review_packet.py",
    "src/dota_items/data/mechanics_review_packet_cases.py",
    "src/dota_items/data/mechanics_review_packet_io.py",
    "src/dota_items/data/mechanics_review_closure.py",
    "src/dota_items/data/mechanics_review_sources.py",
    "scripts/verify_mechanics_review_packet.py",
)


def _local_ref(ref, root):
    if not isinstance(ref, dict) or set(ref) != {"path", "sha256"}:
        raise ValueError("Explicit packet source reference required")
    name = ref["path"]
    if not isinstance(name, str) or Path(name).is_absolute():
        raise ValueError("Packet source paths must be relative")
    path = root / name
    if path.resolve() != path or not path.is_relative_to(root):
        raise ValueError("Packet source path must be canonical within repository")
    return {"path": str(path), "sha256": ref["sha256"]}


def _same(left, right):
    return canonical_sha256(left) == canonical_sha256(right)


def _registrations(root):
    return [
        ({"path": str(root / path), "sha256": digest}, batch)
        for path, digest, batch in (
            (PACKET_PATH, PACKET_SHA256, "batch3"),
            (BATCH4_PACKET_PATH, BATCH4_PACKET_SHA256, "batch4"),
            *((ref["path"], ref["sha256"], batch) for batch, ref in COMPLETION_PACKETS.items()),
        )
    ]


def _registration(packet_ref, root):
    # Select the case set from code-registered identity, never from packet content.
    for expected, batch in _registrations(root):
        if packet_ref == expected:
            return expected, batch
    raise ValueError("Unregistered review packet; explicit review required")


def _prior_rows(document, reference, root, batch):
    if not isinstance(document, dict):
        raise ValueError("Invalid prior coverage document")
    registered = next(
        (
            (ref, source_batch)
            for ref, source_batch in _registrations(root)
            if ref["path"] == reference["path"]
        ),
        None,
    )
    if registered is not None:
        # A prior packet contributes coverage only. Its source evidence is verified
        # separately; do not imply that reading its IDs reruns its verifier.
        expected, source_batch = registered
        order = ("batch3", "batch4", "batch5", "batch6", "batch7")
        if (
            order.index(source_batch) >= order.index(batch)
            or reference != expected
            or document.get("schema") != "mechanics-review-packet/1"
            or "rows" in document
            or not isinstance(document.get("evidence"), dict)
        ):
            raise ValueError("Unregistered prior coverage packet")
        rows = document.get("evidence", {}).get("rows")
    else:
        if document.get("schema") == "mechanics-review-packet/1":
            raise ValueError("Unregistered prior coverage packet")
        rows = document.get("rows")
    if not isinstance(rows, list) or any(
        not isinstance(row, dict)
        or not isinstance(row.get("review_id"), str)
        or not row["review_id"]
        for row in rows
    ):
        raise ValueError("Invalid prior coverage rows")
    return rows


def verify_review_packet(packet_ref, *, repository_root, target_patch="7.42a", purpose=PURPOSE):
    """Rebuild evidence and check fixed assessments without turning them into rulings."""
    if target_patch != "7.42a" or purpose != PURPOSE:
        raise ValueError("Review packet cannot admit another patch or gameplay use")
    root = Path(repository_root).resolve()
    expected, batch = _registration(packet_ref, root)
    pins = EvidencePins()
    for name in PRODUCER_FILES:
        pins.track(root / name)
    packet = pins.read(packet_ref)
    if (
        not isinstance(packet, dict)
        or set(packet)
        != {
            "schema",
            "baseline_patch",
            "target_patch",
            "purpose",
            "evidence",
            "assessments",
            "previous_coverage",
        }
        or packet["schema"] != "mechanics-review-packet/1"
        or packet["baseline_patch"] != "7.42"
        or packet["target_patch"] != "7.42a"
        or packet["purpose"] != PURPOSE
    ):
        raise ValueError("Invalid registered review packet")
    refs = {
        "output": {
            "path": str(root / CONTINUITY_PATH / "continuity.json"),
            "sha256": CONTINUITY_SHA256,
        },
        "receipt": {
            "path": str(root / CONTINUITY_PATH / "receipt.json"),
            "sha256": CONTINUITY_RECEIPT_SHA256,
        },
    }
    continuity = read_continuity(
        refs["output"], refs["receipt"], target_patch="7.42a", repository_root=root
    )
    receipt = pins.read(refs["receipt"])
    pins.add(refs["output"])
    for path, digest in receipt["used_files"].items():
        pins.add({"path": path, "sha256": digest})
    for name, digest in receipt["output_sha256"].items():
        if Path(name).name != name:
            raise ValueError("Invalid upstream output name")
        pins.add({"path": str(root / CONTINUITY_PATH / name), "sha256": digest})
    selection = None
    if batch in COMPLETION_PACKETS:
        selection = pins.read({"path": str(root / SELECTION_PATH), "sha256": SELECTION_SHA256})
        evidence = build_review_closure_evidence(
            continuity, selection, batch=batch, pins=pins, repository_root=root
        )
    else:
        evidence = build_review_packet_evidence(
            continuity, pins=pins, repository_root=root, batch=batch
        )
    if not _same(packet["evidence"], evidence):
        raise ValueError("Packet evidence differs from deterministic source reconstruction")
    current = {r["review_id"] for r in evidence["rows"]}
    assessments = packet["assessments"]
    if selection is not None:
        for field in ("used_source_files", "reviewed_source_inventory"):
            inventory = assessments.get(field, [])
            if isinstance(inventory, dict):
                inventory = [{"path": path, "sha256": digest} for path, digest in inventory.items()]
            if not isinstance(inventory, list):
                raise ValueError("Invalid manual source inventory")
            for reference in inventory:
                if not validate_ref(reference).is_relative_to(root):
                    raise ValueError("Manual review source outside repository")
                pins.add(reference)
    rows = assessments.get("rows", [])
    originals = {r["review_id"]: r for r in evidence["rows"]}
    if (
        assessments.get("target_user_approval") is not False
        or len(rows) != len(current)
        or {r.get("review_id") for r in rows} != current
        or any(r.get("target_user_approval") is not False for r in rows)
        or any(
            r.get("subject") != originals[r["review_id"]]["subject"]
            or r.get("mechanism") != originals[r["review_id"]]["mechanism"]
            for r in rows
        )
    ):
        raise ValueError("Assessments must preserve exact rows and closed approval")
    subjects = assessments.get("subjects", [])
    expected_subjects = {r["subject"] for r in evidence["rows"]}
    if (
        len(subjects) != len(expected_subjects)
        or {s.get("subject") for s in subjects} != expected_subjects
    ):
        raise ValueError("Assessment subject inventory mismatch")
    if selection is not None and any(
        value[flag] is not False
        for value in [assessments, *subjects, *rows]
        for flag in CLOSED_CAPABILITIES
        if flag in value
    ):
        raise ValueError("Completion assessment cannot open a capability gate")
    for row in rows:
        source = originals[row["review_id"]]
        original = source["original_continuity_row"]
        expected_basis = {
            "baseline_row_sha256": original["baseline_row_sha256"],
            "continuity_pointer": source["continuity_pointer"],
            "original_blockers": source["original_blockers"],
            "original_condition": source["condition"],
            "historical_basis": original["baseline_row"]["basis"],
        }
        if not _same({key: row.get(key) for key in expected_basis}, expected_basis):
            raise ValueError("Assessment changes original evidence, conditions or historical basis")
        if selection is not None:
            original_fields = {
                "original_quotes": original["baseline_row"].get("quotes"),
                "original_condition_notes": original["baseline_row"].get("condition_notes"),
                "applied_user_decision": original["baseline_row"].get("applied_user_decision"),
                "baseline_user_approved_for_patch": original["baseline_row"].get(
                    "user_approved_for_patch"
                ),
                "original_continuity_row": original,
            }
            if not _same({key: row.get(key) for key in original_fields}, original_fields):
                raise ValueError(
                    "Completion assessment changes original quotes, decision or approval"
                )
            if row.get("outcome") not in {
                "source_change_documented",
                "scope_context_retained",
                "evidence_gap_retained",
            }:
                raise ValueError("Invalid completion assessment outcome")
            if not isinstance(row.get("assessment_zh"), str) or not row["assessment_zh"].strip():
                raise ValueError("Completion assessment needs an explicit explanation")
    previous = set()
    for entry in packet["previous_coverage"]:
        reference = _local_ref(entry["report"], root)
        document = pins.read(reference)
        ids = [row["review_id"] for row in _prior_rows(document, reference, root, batch)]
        if len(ids) != len(set(ids)) or sorted(ids) != entry["review_ids"]:
            raise ValueError("Prior coverage differs from its fixed report")
        if previous.intersection(ids) or current.intersection(ids):
            raise ValueError("Overlapping review batches")
        previous.update(ids)
    queue = {
        r["review_id"]
        for r in continuity["rows"]
        if r["review_lane"] == "engineering_review_required"
    }
    if not (previous | current).issubset(queue):
        raise ValueError("Coverage includes rows outside original engineering queue")
    if selection is not None:
        expected_prior = {
            rid for entry in selection["previous_coverage"] for rid in entry["review_ids"]
        }
        for earlier in ("batch5", "batch6", "batch7"):
            if earlier == batch:
                break
            expected_prior.update(selection["batches"][earlier]["review_ids"])
        if previous != expected_prior:
            raise ValueError("Completion packet must include every earlier review batch")
    for path, digest in pins.inventory.items():
        if not validate_ref({"path": path, "sha256": digest}).is_relative_to(root):
            raise ValueError("Packet source outside repository")
    pins.verify()
    return {
        "schema": "mechanics-review-packet-verification/1",
        "status": "passed",
        "packet": expected,
        "summary": evidence["summary"],
        "verification": evidence["verification"],
        "coverage": {
            "previous": len(previous),
            "current": len(current),
            "union": len(previous | current),
            "unreviewed": len(queue - previous - current),
            "effective_queue_unchanged": len(queue),
        },
        "used_files": pins.inventory,
        "manual_assessments": "registered_engineering_review_not_new_user_rulings",
        "formal_use_allowed": False,
        "action_review_allowed": False,
        "training_allowed": False,
        "scoring_allowed": False,
        "patch_admission_allowed": False,
        "target_user_approval": False,
    }
