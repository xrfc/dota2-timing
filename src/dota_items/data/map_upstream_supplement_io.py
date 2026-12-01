"""Publish and reread a fixed upstream map supplement without replacing runtime maps."""

import hashlib
import json
import tempfile
from html import escape
from pathlib import Path

from dota_items.data.atomic_directory import publish_directory
from dota_items.data.map_upstream_supplement import build_supplement
from dota_items.data.patch_asset_evidence import EvidencePins
from dota_items.storage import file_hash

PRODUCER_FILES = (
    "src/dota_items/__init__.py",
    "src/dota_items/data/__init__.py",
    "src/dota_items/data/atomic_directory.py",
    "src/dota_items/data/map_replay_source.py",
    "src/dota_items/data/map_snapshot.py",
    "src/dota_items/data/tree_identity.py",
    "src/dota_items/data/patch_asset_evidence.py",
    "src/dota_items/data/source_io.py",
    "src/dota_items/data/map_upstream_supplement.py",
    "src/dota_items/data/map_upstream_supplement_io.py",
    "src/dota_items/storage.py",
    "scripts/build_map_upstream_supplement.py",
)


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True)


def _build(spec_ref, repository_root):
    source = EvidencePins()
    spec = source.read(spec_ref)
    doc, pins = build_supplement(spec, repository_root=repository_root)
    for path, digest in source.inventory.items():
        pins.add({"path": path, "sha256": digest})
    for name in PRODUCER_FILES:
        pins.track(Path(repository_root) / name)
    return doc, pins


def _report(doc):
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>7.42 上游地图补缺核验</title>
<style>body{{font:16px/1.7 system-ui;max-width:1100px;margin:24px auto;padding:0 16px}}
pre{{white-space:pre-wrap;overflow-wrap:anywhere}}</style>
<h1>7.42 上游地图补缺核验</h1>
<p>固定上游提交并与本地官方导出逐项核对。营地配置与命名点是来源候选，
不代表真实动态阶段、刷新时刻或有效视野已经认证。</p>
<p>高度差异保留为诊断；营地多边形仍用原有证据。树坐标相同不认证6993全表ID。
原生格网与兼容导出格网分别记录，不直接替换运行时地图。</p>
<p><a href="supplement.json">完整补缺与差异</a> · <a href="receipt.json">来源及生产者回执</a></p>
<pre>{escape(json.dumps(doc["summary"], ensure_ascii=False, indent=2))}</pre></html>"""


def _receipt(spec_ref, inventory, hashes):
    return {
        "schema": "map-upstream-supplement-receipt/1",
        "upstream_commit": "2376f9770e8365318fb94231bf1a36c82636acbb",
        "spec": spec_ref,
        "used_files": inventory,
        "output_sha256": hashes,
        "purpose": "map_source_supplement",
        "formal_use_allowed": False,
        "action_review_allowed": False,
        "training_allowed": False,
        "map_replacement_allowed": False,
        "native_tree_id_compatibility_certified": False,
    }


def publish_supplement(spec_ref, output, *, repository_root):
    """Create a new pinned review artifact; never replace an earlier result."""
    output = Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Output already exists")
    doc, pins = _build(spec_ref, repository_root)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".map-supplement-", dir=output.parent) as tmp:
        staging = Path(tmp) / "result"
        staging.mkdir()
        (staging / "supplement.json").write_text(_canonical(doc) + "\n", encoding="utf-8")
        (staging / "report.html").write_text(_report(doc), encoding="utf-8")
        hashes = {p.name: file_hash(p) for p in sorted(staging.iterdir())}
        receipt = _receipt(spec_ref, pins.inventory, hashes)
        (staging / "receipt.json").write_text(_canonical(receipt) + "\n", encoding="utf-8")
        pins.verify()
        publish_directory(staging, output)
    return {"output": str(output), "summary": doc["summary"]}


def read_supplement(output_ref, receipt_ref, *, repository_root, purpose="map_source_supplement"):
    """Rebuild complete content and the producer closure before exposing a review."""
    if purpose != "map_source_supplement":
        raise ValueError("Map supplement cannot grant gameplay or runtime-map capabilities")
    outer = EvidencePins()
    receipt = outer.read(receipt_ref)
    if (
        not isinstance(receipt, dict)
        or receipt.get("schema") != "map-upstream-supplement-receipt/1"
    ):
        raise ValueError("Invalid map supplement receipt")
    doc, pins = _build(receipt.get("spec"), repository_root)
    report_ref = {
        "path": str(Path(output_ref["path"]).parent / "report.html"),
        "sha256": hashlib.sha256(_report(doc).encode()).hexdigest(),
    }
    hashes = {"supplement.json": output_ref["sha256"], "report.html": report_ref["sha256"]}
    if _canonical(receipt) != _canonical(_receipt(receipt["spec"], pins.inventory, hashes)):
        raise ValueError("Map supplement receipt or producer closure mismatch")
    actual = outer.read(output_ref)
    if _canonical(actual) != _canonical(doc):
        raise ValueError("Map supplement differs from deterministic reconstruction")
    outer.add(report_ref)
    pins.verify()
    outer.verify()
    return actual
