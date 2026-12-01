"""Publish pinned 7.42a source-continuity reviews without admitting gameplay use."""

import hashlib
import json
import tempfile
from html import escape
from pathlib import Path

from dota_items.data.atomic_directory import publish_directory
from dota_items.data.mechanics_evidence_admission import build_evidence_admission
from dota_items.data.mechanics_evidence_source import MechanicsEvidenceSource
from dota_items.data.mechanics_patch_continuity import build_continuity
from dota_items.data.patch_asset_evidence import EvidencePins
from dota_items.data.patch_source_delta_io import PRODUCER_FILES as DELTA_PRODUCERS
from dota_items.data.patch_source_delta_io import read_delta
from dota_items.storage import file_hash

BASELINE_RECEIPT_SHA256 = "842306870d25e96bc06b982aff98efe005d82b2af3bf53c1d5566bc38dbfb805"
IMPACT_SCOPE_PATH = "knowledge/mechanics/reviews/patch-update-2026-12-01/impact-scope.json"
# Registered engineering review scope; this is not a user mechanics approval.
IMPACT_SCOPE_SHA256 = "60c7d706005fd185b31997c1d8a85bb42fa8a1c4a68cad10213c10306eb3cc58"
PRODUCER_FILES = tuple(
    dict.fromkeys(
        (
            *DELTA_PRODUCERS,
            "src/dota_items/data/mechanics_source_blocks.py",
            "src/dota_items/data/mechanics_patch_continuity.py",
            "src/dota_items/data/mechanics_patch_continuity_io.py",
            "scripts/build_mechanics_patch_continuity.py",
        )
    )
)


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True)


def _registered_baseline(ref, pins, repository_root):
    if not isinstance(ref, dict) or ref.get("sha256") != BASELINE_RECEIPT_SHA256:
        raise ValueError("Unregistered augmented mechanics baseline; explicit migration required")
    receipt = pins.read(ref)
    if (
        receipt.get("schema") != "mechanics-evidence-assets-receipt/1"
        or receipt.get("exact_patch") != "7.42"
        or any(
            receipt.get(key) is not False
            for key in ("formal_use_allowed", "training_allowed", "action_review_allowed")
        )
    ):
        raise ValueError("Invalid augmented mechanics baseline receipt")
    for path, digest in receipt["used_files"].items():
        pins.add({"path": path, "sha256": digest})
    directory = Path(ref["path"]).parent
    for name, digest in receipt["output_sha256"].items():
        if Path(name).name != name:
            raise ValueError("Invalid registered baseline output name")
        pins.add({"path": str(directory / name), "sha256": digest})
    spec = pins.read(receipt["spec"])
    if (
        set(spec) != {"schema", "exact_patch", "baseline_receipt", "engineering_evidence"}
        or spec["schema"] != "mechanics-evidence-assets-spec/1"
        or spec["exact_patch"] != "7.42"
    ):
        raise ValueError("Invalid registered baseline specification")
    source = MechanicsEvidenceSource(
        spec["baseline_receipt"], spec["engineering_evidence"], repository_root=repository_root
    )
    baseline = build_evidence_admission(
        source.baseline,
        source.engineering,
        source.documents,
        exact_patch="7.42",
        source_refs=source.refs,
    )
    stored = pins.read(
        {
            "path": str(directory / "mechanics-admission.json"),
            "sha256": receipt["output_sha256"]["mechanics-admission.json"],
        }
    )
    if _canonical(stored) != _canonical(baseline):
        raise ValueError("Augmented baseline differs from deterministic reconstruction")
    for path, digest in source.pins.inventory.items():
        pins.add({"path": path, "sha256": digest})
    source.verify()
    return baseline


def _build(spec_ref, repository_root):
    repository_root = Path(repository_root).resolve()
    pins = EvidencePins()
    spec = pins.read(spec_ref)
    if (
        not isinstance(spec, dict)
        or set(spec)
        != {"schema", "baseline_patch", "target_patch", "baseline_receipt", "delta", "impact_scope"}
        or spec["schema"] != "mechanics-patch-continuity-spec/1"
        or spec["baseline_patch"] != "7.42"
        or spec["target_patch"] != "7.42a"
        or not isinstance(spec["delta"], dict)
        or set(spec["delta"]) != {"output", "receipt"}
    ):
        raise ValueError("Explicit 7.42 to 7.42a continuity specification required")
    expected_scope = {
        "path": str(repository_root / IMPACT_SCOPE_PATH),
        "sha256": IMPACT_SCOPE_SHA256,
    }
    if spec["impact_scope"] != expected_scope:
        raise ValueError("Unregistered patch impact scope; explicit review required")
    scope = pins.read(spec["impact_scope"])
    baseline = _registered_baseline(spec["baseline_receipt"], pins, repository_root)

    def verify_delta():
        return read_delta(
            spec["delta"]["output"],
            spec["delta"]["receipt"],
            target_patch="7.42a",
            repository_root=repository_root,
        )

    delta = verify_delta()
    delta_receipt = pins.read(spec["delta"]["receipt"])
    pins.add(spec["delta"]["output"])
    for path, digest in delta_receipt["used_files"].items():
        pins.add({"path": path, "sha256": digest})
    doc = build_continuity(baseline, delta, pins=pins, impact_scope=scope)
    doc["source_refs"] = {
        "baseline_receipt": spec["baseline_receipt"],
        "delta": spec["delta"],
        "impact_scope": spec["impact_scope"],
    }
    for filename in PRODUCER_FILES:
        pins.track(repository_root / filename)
    return doc, pins, verify_delta


def _report(doc):
    rows = []
    for row in doc["rows"]:
        baseline = row["baseline_row"]
        cells = (
            row["review_id"],
            baseline["subject"],
            baseline["mechanism"],
            row["review_lane"],
            ", ".join(row["impact_note_pointers"]),
        )
        rows.append("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in cells) + "</tr>")
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>7.42a 机制来源连续性复核</title>
<style>body{{font:16px/1.6 system-ui;margin:24px}}table{{border-collapse:collapse}}
td,th{{border:1px solid #ddd;padding:6px}}td{{overflow-wrap:anywhere}}
pre{{white-space:pre-wrap}}</style>
<h1>7.42a 机制来源连续性复核</h1>
<p>复用资格仅说明已检查来源与已登记影响范围满足条件；不是游戏行为认证。
原有工程条件和用户裁定保留；7.42a 正式准入、行动复盘及训练尚未开放。</p>
<p><a href="continuity.json">逐行证据与未覆盖项</a> · <a href="receipt.json">完整回执</a></p>
<pre>{escape(json.dumps(doc["summary"], ensure_ascii=False, indent=2))}</pre>
<table><thead><tr><th>事实 ID</th><th>主体</th><th>机制</th><th>复核分流</th><th>说明指针</th>
</tr></thead><tbody>{"".join(rows)}</tbody></table></html>"""


def _receipt(spec_ref, hashes, inventory):
    return {
        "schema": "mechanics-patch-continuity-receipt/1",
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "spec": spec_ref,
        "used_files": inventory,
        "output_sha256": hashes,
        "purpose": "source_continuity_review",
        "formal_use_allowed": False,
        "action_review_allowed": False,
        "training_allowed": False,
    }


def publish_continuity(spec_ref, output, *, repository_root):
    """Publish a new complete review directory; never replace an existing result."""
    output = Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Output already exists")
    doc, pins, verify_delta = _build(spec_ref, repository_root)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".mechanics-continuity-", dir=output.parent) as tmp:
        staging = Path(tmp) / "result"
        staging.mkdir()
        (staging / "continuity.json").write_text(_canonical(doc) + "\n", encoding="utf-8")
        (staging / "report.html").write_text(_report(doc), encoding="utf-8")
        hashes = {p.name: file_hash(p) for p in sorted(staging.iterdir())}
        receipt = _receipt(spec_ref, hashes, pins.inventory)
        (staging / "receipt.json").write_text(_canonical(receipt) + "\n", encoding="utf-8")
        verify_delta()
        pins.verify()
        publish_directory(staging, output)
    return {"target_patch": "7.42a", "output": str(output), "summary": doc["summary"]}


def read_continuity(
    output_ref, receipt_ref, *, target_patch, repository_root, purpose="source_continuity_review"
):
    """Require the registered sources, exact producer closure and full deterministic body."""
    if purpose != "source_continuity_review":
        raise ValueError("Source continuity cannot admit mechanics, action review or training")
    if target_patch != "7.42a":
        raise ValueError("Exact target patch mismatch")
    outer = EvidencePins()
    receipt = outer.read(receipt_ref)
    if (
        not isinstance(receipt, dict)
        or receipt.get("schema") != "mechanics-patch-continuity-receipt/1"
    ):
        raise ValueError("Invalid continuity receipt")
    doc, pins, verify_delta = _build(receipt.get("spec"), repository_root)
    report_ref = {
        "path": str(Path(output_ref["path"]).parent / "report.html"),
        "sha256": hashlib.sha256(_report(doc).encode()).hexdigest(),
    }
    hashes = {"continuity.json": output_ref["sha256"], "report.html": report_ref["sha256"]}
    if _canonical(receipt) != _canonical(_receipt(receipt["spec"], hashes, pins.inventory)):
        raise ValueError("Continuity receipt or producer closure mismatch")
    actual = outer.read(output_ref)
    if _canonical(actual) != _canonical(doc):
        raise ValueError("Continuity differs from deterministic reconstruction")
    outer.add(report_ref)
    verify_delta()
    pins.verify()
    outer.verify()
    return actual
