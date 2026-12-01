"""Verified engineering fact reports for explicit non-holdout 7.42a replay bundles."""

import hashlib
import json
import tempfile
from html import escape
from pathlib import Path

from dota_items.data.atomic_directory import publish_directory
from dota_items.data.awareness_split import describe, is_holdout
from dota_items.data.patch_asset_evidence import EvidencePins
from dota_items.data.replay_bundle_input import open_bundle_input, validate_reference
from dota_items.data.replay_fact_view import render_report
from dota_items.data.replay_facts import project_facts
from dota_items.data.source_io import read_source_bytes
from dota_items.workflow.replay_collection import current_producer

ASSETS = (
    "scripts/replay_fact_report_assets/app.js",
    "scripts/replay_fact_report_assets/style.css",
)
PRODUCER_FILES = (
    "src/dota_items/__init__.py",
    "src/dota_items/contracts/__init__.py",
    "src/dota_items/data/__init__.py",
    "src/dota_items/sources/__init__.py",
    "src/dota_items/workflow/__init__.py",
    "src/dota_items/contracts/replay_collection.py",
    "src/dota_items/contracts/replay_context.py",
    "src/dota_items/data/atomic_directory.py",
    "src/dota_items/data/awareness_split.py",
    "src/dota_items/data/patch_asset_evidence.py",
    "src/dota_items/data/map_replay_source.py",
    "src/dota_items/data/replay_bundle.py",
    "src/dota_items/data/replay_bundle_input.py",
    "src/dota_items/data/replay_bundle_quality.py",
    "src/dota_items/data/replay_fact_view.py",
    "src/dota_items/data/replay_facts.py",
    "src/dota_items/data/replay_quality.py",
    "src/dota_items/data/source_io.py",
    "src/dota_items/normalize.py",
    "src/dota_items/sources/gem_capture.py",
    "src/dota_items/sources/gem_capture_creeps.py",
    "src/dota_items/sources/gem_capture_extras.py",
    "src/dota_items/sources/gem_capture_v3.py",
    "src/dota_items/sources/gem_replay.py",
    "src/dota_items/sources/opendota_budget.py",
    "src/dota_items/sources/replay_capture_bundle.py",
    "src/dota_items/sources/replay_collection_io.py",
    "src/dota_items/storage.py",
    "src/dota_items/workflow/replay_collection.py",
    "src/dota_items/workflow/replay_fact_report.py",
    "src/dota_items/workflow/replay_processing.py",
    "scripts/build_replay_fact_report.py",
    *ASSETS,
)


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True)


def _validated_spec(spec):
    if (
        not isinstance(spec, dict)
        or set(spec)
        != {"schema", "patch", "game_build", "compat", "references", "checkpoint_seconds"}
        or spec["schema"] != "replay-fact-report-spec/1"
        or spec["patch"] != "7.42a"
        or type(spec["game_build"]) is not int
        or spec["game_build"] != 6999
        or type(spec["checkpoint_seconds"]) is not int
        or not 1 <= spec["checkpoint_seconds"] <= 3600
        or not isinstance(spec["references"], list)
        or not spec["references"]
    ):
        raise ValueError("Explicit 7.42a/6999 fact report specification required")
    references = [validate_reference(value) for value in spec["references"]]
    ids = [value["match_id"] for value in references]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate report match reference")
    # Preflight the entire selection before any replay payload is accessed.
    if any(is_holdout(mid) for mid in ids):
        raise ValueError("Reserved match rejected before bundle access")
    if any(ref["patch"] != spec["patch"] for ref in references):
        raise ValueError("Reference patch is unsupported by this fact consumer")
    compat = Path(spec["compat"])
    if not compat.is_absolute() or not compat.is_dir() or compat.resolve() != compat:
        raise ValueError("Compatibility path must be an explicit canonical directory")
    return sorted(references, key=lambda value: value["match_id"]), compat


def _producer_pins(producer, pins):
    for ref in producer["sources"].values():
        pins.add(ref)
    parser = producer["parser"]
    root = Path(parser["compat_path"])
    manifest = pins.read({"path": str(root / "manifest.json"), "sha256": parser["manifest_sha256"]})
    for name, digest in manifest["patched"].items():
        pins.add({"path": str(root / "gem" / name), "sha256": digest})


def _preflight_manifests(references, expected_build, pins):
    """Check pinned declarations before opening any payload; full verification follows."""
    for reference in references:
        manifest = pins.read(
            {
                "path": str(Path(reference["bundle"]) / "manifest.json"),
                "sha256": reference["manifest_sha256"],
            }
        )
        if not isinstance(manifest, dict):
            raise ValueError("Invalid pinned replay manifest")
        quality = manifest.get("quality", {})
        parser = quality.get("parser", {}) if isinstance(quality, dict) else {}
        build = parser.get("game_build") if isinstance(parser, dict) else None
        if type(build) is not int or build != expected_build:
            raise ValueError("Replay build is unsupported by this fact consumer")


def _bundle_pins(reference, pins):
    root = Path(reference["bundle"])
    manifest_ref = {"path": str(root / "manifest.json"), "sha256": reference["manifest_sha256"]}
    manifest = pins.read(manifest_ref)
    for ref in manifest["identity"]["source_references"]:
        pins.add({"path": ref["path"], "sha256": ref["sha256"]})
    artifacts = []
    for role, artifact in manifest["artifacts"].items():
        name = artifact["path"]
        if Path(name).name != name:
            raise ValueError("Bundle artifact must be a direct child")
        ref = {"path": str(root / name), "sha256": artifact["compressed_sha256"]}
        pins.add(ref)
        if role in ("state", "extras"):
            artifacts.append({"role": role, **ref})
    return manifest, manifest_ref, sorted(artifacts, key=lambda value: value["role"])


def _quality_summary(quality):
    return {
        "status": quality["status"],
        "adapter_issue_count": len(quality["adapter_issues"]),
        "state_excluded_rows": quality["state"]["excluded_rows"],
        "extras_excluded_rows": quality["extras"]["excluded_rows"],
        "core_missing": dict(quality["state"]["field_missing"]),
        "errors": list(quality["errors"]),
    }


def _build(spec_ref, repository_root):
    repository_root = Path(repository_root).resolve()
    pins = EvidencePins()
    spec = pins.read(spec_ref)
    references, compat = _validated_spec(spec)
    _preflight_manifests(references, spec["game_build"], pins)
    expected = current_producer(compat)
    _producer_pins(expected, pins)
    for name in PRODUCER_FILES:
        pins.track(repository_root / name)
    javascript, stylesheet = (
        read_source_bytes(repository_root / name).decode("utf-8") for name in ASSETS
    )
    documents, inputs = [], []
    for reference in references:
        source = open_bundle_input(
            reference,
            match_id=reference["match_id"],
            allowed_patches=("7.42a",),
            expected_producer=expected,
            match_allowed=lambda mid: not is_holdout(mid),
        )
        receipt = source.receipt()
        if receipt["game_build"] != spec["game_build"]:
            raise ValueError("Replay build is unsupported by this fact consumer")
        manifest, manifest_ref, artifacts = _bundle_pins(reference, pins)
        document = project_facts(
            source.rows("state"),
            source.rows("extras"),
            match_id=reference["match_id"],
            patch=spec["patch"],
            game_build=receipt["game_build"],
            duration=receipt["duration"],
            checkpoint_seconds=spec["checkpoint_seconds"],
            quality_summary=_quality_summary(manifest["quality"]),
        )
        document["provenance"] = {
            "manifest": manifest_ref,
            "sources": artifacts,
            "producer": {
                "schema": expected["schema"],
                "parser_schema": expected["parser"]["schema"],
                "compat_manifest_sha256": expected["parser"]["manifest_sha256"],
            },
            "integrity_and_quality_verified": True,
            "source_kind": manifest["schema"],
        }
        inputs.append(source.verify())
        documents.append(document)

    def verify():
        if _canonical(current_producer(compat)) != _canonical(expected):
            raise ValueError("Replay producer changed during fact report construction")
        pins.verify()

    verify()
    return documents, inputs, pins, verify, javascript, stylesheet


def _index(documents):
    rows = []
    for doc in documents:
        mid = doc["match_id"]
        cells = (mid, doc["patch"], doc["game_build"], doc["duration"], len(doc["heroes"]))
        rows.append(
            "<tr>"
            + "".join(f"<td>{escape(str(v))}</td>" for v in cells)
            + f'<td><a href="{mid}.html">查看事实报告</a></td></tr>'
        )
    return (
        """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>7.42a 录像事实报告</title>
<style>body{font:16px/1.7 system-ui;max-width:1100px;margin:32px auto;padding:0 16px}
.table-scroll{overflow-x:auto}table{border-collapse:collapse}
td,th{padding:10px;border:1px solid #ddd;white-space:nowrap}</style>
<h1>7.42a 录像事实报告</h1><p>全知录像观察；用于工程核验，不是当时可知的信息、行动评分或建议。</p>
<p>现金余额不等于收入；装备槽位变化不直接证明购买或出售。缺失保持未知。</p>
<div class="table-scroll" role="region" aria-label="录像列表，可横向滚动" tabindex="0">
<table><thead><tr><th>比赛</th><th>补丁</th><th>Build</th><th>时长（秒）</th><th>英雄数</th>
<th>报告</th></tr></thead><tbody>"""
        + "".join(rows)
        + """</tbody></table></div>
<p><a href="receipt.json">核验来源与输出摘要</a></p></html>"""
    )


def _payloads(documents, javascript, stylesheet):
    payloads = {"index.html": _index(documents).encode("utf-8")}
    for doc in documents:
        stem = str(doc["match_id"])
        payloads[f"{stem}.json"] = (_canonical(doc) + "\n").encode("utf-8")
        payloads[f"{stem}.html"] = render_report(
            doc, javascript=javascript, stylesheet=stylesheet
        ).encode("utf-8")
    return payloads


def _receipt(spec_ref, inputs, pins, payloads):
    return {
        "schema": "replay-fact-report-receipt/1",
        "spec": spec_ref,
        "purpose": "engineering_facts",
        "patch": "7.42a",
        "game_build": 6999,
        "inputs": inputs,
        "exclusion_policy": describe(),
        "used_files": pins.inventory,
        "output_sha256": {name: hashlib.sha256(raw).hexdigest() for name, raw in payloads.items()},
        "omniscient": True,
        "observer_safe": False,
        "training_allowed": False,
        "action_advice_allowed": False,
        "scoring_allowed": False,
    }


def publish_report(spec_ref, output, *, repository_root):
    """Build self-contained offline reports in a new directory after full source verification."""
    output = Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Output already exists")
    documents, inputs, pins, verify, javascript, stylesheet = _build(spec_ref, repository_root)
    payloads = _payloads(documents, javascript, stylesheet)
    receipt = _receipt(spec_ref, inputs, pins, payloads)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".replay-facts-", dir=output.parent) as tmp:
        staging = Path(tmp) / "result"
        staging.mkdir()
        for name, raw in payloads.items():
            (staging / name).write_bytes(raw)
        (staging / "receipt.json").write_text(_canonical(receipt) + "\n", encoding="utf-8")
        verify()
        publish_directory(staging, output)
    return {"output": str(output), "matches": [doc["match_id"] for doc in documents]}


def read_report(receipt_ref, *, repository_root, purpose="engineering_facts"):
    """Recreate every JSON and HTML output; a rehashed edited receipt cannot grant capability."""
    if purpose != "engineering_facts":
        raise ValueError("Replay fact reports cannot grant training, scoring or advice")
    outer = EvidencePins()
    receipt = outer.read(receipt_ref)
    if not isinstance(receipt, dict) or receipt.get("schema") != "replay-fact-report-receipt/1":
        raise ValueError("Invalid replay fact report receipt")
    documents, inputs, pins, verify, javascript, stylesheet = _build(
        receipt.get("spec"), repository_root
    )
    payloads = _payloads(documents, javascript, stylesheet)
    expected = _receipt(receipt["spec"], inputs, pins, payloads)
    if _canonical(receipt) != _canonical(expected):
        raise ValueError("Fact report receipt or deterministic output closure mismatch")
    root = Path(receipt_ref["path"]).parent
    if {path.name for path in root.iterdir()} != set(payloads) | {Path(receipt_ref["path"]).name}:
        raise ValueError("Fact report output inventory differs")
    for name, digest in expected["output_sha256"].items():
        outer.add({"path": str(root / name), "sha256": digest})
    verify()
    outer.verify()
    return documents
