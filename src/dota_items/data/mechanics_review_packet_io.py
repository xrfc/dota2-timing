"""Verify a registered engineering review packet; no gameplay admission or publication."""

from pathlib import Path

from dota_items.data.mechanics_patch_continuity import canonical_sha256
from dota_items.data.mechanics_patch_continuity_io import read_continuity
from dota_items.data.mechanics_review_packet import build_review_packet_evidence
from dota_items.data.patch_asset_evidence import EvidencePins, validate_ref

PACKET_PATH = "knowledge/mechanics/reviews/patch742a-batch3-20261202/review.json"
PACKET_SHA256 = "b3e15ef46a626bb680535b635e09daafd73c0cd1a2c0eb5a08bd6fae026499c5"
BATCH4_PACKET_PATH = "knowledge/mechanics/reviews/patch742a-batch4-20261202/review.json"
BATCH4_PACKET_SHA256 = "e3acf43ba0cb30ae30b138bc1e31b543d46dbaea8bcae9b3c633e7e0e31ae87d"
CONTINUITY_PATH = "reports/patch742a-mechanics-20261201/r1"
CONTINUITY_SHA256 = "b8b057049b37b8ca1528a121c41dc5874bbc0591fc322188e66360532639d49f"
CONTINUITY_RECEIPT_SHA256 = "e5ac2669b5bb8738bc0a7830a1debd0bd0545ad7dc8f5b7799c44c025de1dfdc"
PURPOSE = "bounded_source_review_packet"
PRODUCER_FILES = (
    "src/dota_items/data/mechanics_review_packet.py",
    "src/dota_items/data/mechanics_review_packet_cases.py",
    "src/dota_items/data/mechanics_review_packet_io.py",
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


def _registration(packet_ref, root):
    # Select the case set from code-registered identity, never from packet content.
    for path, digest, batch in (
        (PACKET_PATH, PACKET_SHA256, "batch3"),
        (BATCH4_PACKET_PATH, BATCH4_PACKET_SHA256, "batch4"),
    ):
        expected = {"path": str(root / path), "sha256": digest}
        if packet_ref == expected:
            return expected, batch
    raise ValueError("Unregistered review packet; explicit review required")


def _prior_rows(document, reference, root, batch):
    if not isinstance(document, dict):
        raise ValueError("Invalid prior coverage document")
    if reference["path"] == str(root / PACKET_PATH):
        # A prior packet contributes coverage only. Its source evidence is verified
        # separately; do not imply that reading its IDs reruns its verifier.
        registered = {"path": str(root / PACKET_PATH), "sha256": PACKET_SHA256}
        if (
            batch != "batch4"
            or reference != registered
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
    evidence = build_review_packet_evidence(
        continuity, pins=pins, repository_root=root, batch=batch
    )
    if not _same(packet["evidence"], evidence):
        raise ValueError("Packet evidence differs from deterministic source reconstruction")
    current = {r["review_id"] for r in evidence["rows"]}
    assessments = packet["assessments"]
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
