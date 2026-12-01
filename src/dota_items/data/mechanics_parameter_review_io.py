"""Publish and reconstruct a bounded parameter review without admitting gameplay."""

import hashlib
import json
import tempfile
from pathlib import Path

from dota_items.data.atomic_directory import publish_directory
from dota_items.data.mechanics_parameter_review import build_parameter_review
from dota_items.data.mechanics_patch_continuity_io import read_continuity
from dota_items.data.patch_asset_evidence import EvidencePins, validate_ref

CONTINUITY_PATH = "reports/patch742a-mechanics-20261201/r1"
CONTINUITY_SHA256 = "b8b057049b37b8ca1528a121c41dc5874bbc0591fc322188e66360532639d49f"
CONTINUITY_RECEIPT_SHA256 = "e5ac2669b5bb8738bc0a7830a1debd0bd0545ad7dc8f5b7799c44c025de1dfdc"
PRODUCER_FILES = (
    "src/dota_items/data/mechanics_parameter_review.py",
    "src/dota_items/data/mechanics_parameter_review_io.py",
    "scripts/build_mechanics_parameter_review.py",
)
PURPOSE = "parameter_source_review"


def _bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode()


def _hash(value):
    return hashlib.sha256(value).hexdigest()


def _path(path, root):
    path = Path(path).absolute()
    if path.resolve() != path or not path.is_relative_to(root):
        raise ValueError("Review paths must be canonical and inside repository")
    return path


def _build(spec_ref, repository_root):
    root = Path(repository_root).resolve()
    pins = EvidencePins()
    for name in PRODUCER_FILES:
        pins.track(root / name)
    _path(validate_ref(spec_ref), root)
    spec = pins.read(spec_ref)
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
    expected = {
        "schema": "mechanics-parameter-review-spec/1",
        "target_patch": "7.42a",
        "continuity": refs,
    }
    if _bytes(spec) != _bytes(expected):
        raise ValueError("Only the registered continuity and parameter review scope are accepted")
    continuity = read_continuity(
        refs["output"], refs["receipt"], target_patch="7.42a", repository_root=root
    )
    receipt = pins.read(refs["receipt"])
    pins.add(refs["output"])
    for path, digest in receipt["used_files"].items():
        _path(path, root)
        pins.add({"path": path, "sha256": digest})
    for name, digest in receipt["output_sha256"].items():
        if Path(name).name != name:
            raise ValueError("Invalid upstream output name")
        pins.add({"path": str(root / CONTINUITY_PATH / name), "sha256": digest})
    doc = build_parameter_review(continuity, pins=pins, repository_root=root)
    doc["input_refs"] = {"spec": spec_ref, "continuity": refs}
    for path in pins.inventory:
        _path(path, root)
    return doc, pins


def _receipt(spec_ref, doc, pins):
    return {
        "schema": "mechanics-parameter-review-receipt/1",
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "purpose": PURPOSE,
        "spec": spec_ref,
        "used_files": pins.inventory,
        "output_sha256": {"review.json": _hash(_bytes(doc))},
        "formal_use_allowed": False,
        "action_review_allowed": False,
        "training_allowed": False,
        "scoring_allowed": False,
        "patch_admission_allowed": False,
        "target_user_approval": False,
    }


def _directory(directory, root):
    _path(directory, root)
    if not directory.is_dir() or {p.name for p in directory.iterdir()} != {
        "review.json",
        "receipt.json",
    }:
        raise ValueError("Review directory has missing or extra outputs")


def publish_parameter_review(spec_ref, output, *, repository_root):
    """Atomically create a new report, retaining every upstream blocker."""
    root = Path(repository_root).resolve()
    output = _path(output, root)
    if output.exists() or output.is_symlink():
        raise ValueError("Output already exists")
    doc, pins = _build(spec_ref, root)
    output.parent.mkdir(parents=True, exist_ok=True)
    _path(output, root)
    with tempfile.TemporaryDirectory(prefix=".parameter-review-", dir=output.parent) as tmp:
        staging = Path(tmp) / "result"
        staging.mkdir()
        (staging / "review.json").write_bytes(_bytes(doc))
        (staging / "receipt.json").write_bytes(_bytes(_receipt(spec_ref, doc, pins)))
        pins.verify()
        _path(output, root)
        publish_directory(staging, output)
    return {"target_patch": "7.42a", "output": str(output), "summary": doc["summary"]}


def read_parameter_review(receipt_ref, *, repository_root, target_patch="7.42a", purpose=PURPOSE):
    """Reconstruct the full input closure; a rehashed edit cannot bless a new result."""
    if target_patch != "7.42a" or purpose != PURPOSE:
        raise ValueError("Parameter evidence cannot admit another patch or gameplay use")
    root = Path(repository_root).resolve()
    directory = _path(validate_ref(receipt_ref), root).parent
    if Path(receipt_ref["path"]).name != "receipt.json":
        raise ValueError("Expected receipt.json")
    _directory(directory, root)
    outer = EvidencePins()
    receipt = outer.read(receipt_ref)
    if (
        not isinstance(receipt, dict)
        or receipt.get("schema") != "mechanics-parameter-review-receipt/1"
    ):
        raise ValueError("Invalid parameter review receipt")
    doc, pins = _build(receipt.get("spec"), root)
    if _bytes(receipt) != _bytes(_receipt(receipt["spec"], doc, pins)):
        raise ValueError("Review receipt or exact source/producer inventory mismatch")
    outer.add({"path": str(directory / "review.json"), "sha256": _hash(_bytes(doc))})
    pins.verify()
    outer.verify()
    _directory(directory, root)
    return doc
