"""Publish and reconstruct a registered engineering review with closed capabilities."""

import hashlib
import json
import tempfile
from html import escape
from pathlib import Path

from dota_items.data.atomic_directory import publish_directory
from dota_items.data.mechanics_patch_continuity_io import PRODUCER_FILES as CONTINUITY_PRODUCERS
from dota_items.data.mechanics_patch_continuity_io import read_continuity
from dota_items.data.mechanics_review import CLOSED_CAPABILITIES, PURPOSE, build_review
from dota_items.data.mechanics_review_evidence import verify_review_evidence
from dota_items.data.patch_asset_evidence import EvidencePins, validate_ref

REGISTRATION_PATH = "knowledge/mechanics/reviews/patch742a-batch1-20261201/registration.json"
REGISTRATION_SHA256 = "ca8d013bf5639751cfce627fbf9b6fc29a96af7e6558be47ad835a1b6d09e2f6"
PRODUCER_FILES = tuple(
    dict.fromkeys(
        (
            *CONTINUITY_PRODUCERS,
            "src/dota_items/data/mechanics_review.py",
            "src/dota_items/data/mechanics_review_evidence.py",
            "src/dota_items/data/mechanics_review_io.py",
            "scripts/build_mechanics_review.py",
        )
    )
)
OUTPUT_NAMES = {"review.json", "report.html", "receipt.json"}


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def _canonical_path(value):
    path = Path(value).absolute()
    if path.is_symlink() or path.resolve() != path:
        raise ValueError("Canonical paths without symbolic links are required")
    return path


def _registered_ref(ref, repository_root):
    if not isinstance(ref, dict) or set(ref) != {"path", "sha256"}:
        raise ValueError("Invalid registered source reference")
    name = ref["path"]
    if (
        not isinstance(name, str)
        or not name
        or Path(name).is_absolute()
        or ".." in Path(name).parts
        or Path(name).as_posix() != name
    ):
        raise ValueError("Registered source paths must be canonical repository-relative paths")
    path = _canonical_path(repository_root / name)
    if not path.is_relative_to(repository_root):
        raise ValueError("Registered source is outside the repository")
    result = {"path": str(path), "sha256": ref["sha256"]}
    validate_ref(result)
    return result


def _build(spec_ref, repository_root):
    repository_root = _canonical_path(repository_root)
    pins = EvidencePins()
    spec = pins.read(spec_ref)
    if (
        not isinstance(spec, dict)
        or set(spec) != {"schema", "target_patch", "registration"}
        or spec["schema"] != "mechanics-review-spec/1"
        or spec["target_patch"] != "7.42a"
        or spec["registration"]
        != {
            "path": str(repository_root / REGISTRATION_PATH),
            "sha256": REGISTRATION_SHA256,
        }
    ):
        raise ValueError("Explicit registered 7.42a mechanics review specification required")
    registration = pins.read(spec["registration"])
    if (
        not isinstance(registration, dict)
        or not isinstance(registration.get("continuity"), dict)
        or set(registration["continuity"]) != {"output", "receipt"}
        or not isinstance(registration.get("evidence"), dict)
        or set(registration["evidence"]) != {"localization", "attribute_scope"}
    ):
        raise ValueError("Registered continuity and review evidence are required")
    source_refs = {
        "registration": spec["registration"],
        **{
            group: {
                key: _registered_ref(ref, repository_root)
                for key, ref in registration[group].items()
            }
            for group in ("continuity", "evidence")
        },
    }
    continuity_refs = source_refs["continuity"]
    continuity = read_continuity(
        continuity_refs["output"],
        continuity_refs["receipt"],
        target_patch="7.42a",
        repository_root=repository_root,
        purpose="source_continuity_review",
    )
    receipt = pins.read(continuity_refs["receipt"])
    original = pins.read(continuity_refs["output"])
    if _canonical(original) != _canonical(continuity):
        raise ValueError("Reconstructed continuity changed before review")
    for path, digest in receipt["used_files"].items():
        pins.add({"path": path, "sha256": digest})
    directory = Path(continuity_refs["receipt"]["path"]).parent
    for name, digest in receipt["output_sha256"].items():
        if not isinstance(name, str) or Path(name).name != name:
            raise ValueError("Invalid continuity output inventory")
        pins.add({"path": str(directory / name), "sha256": digest})
    evidence = {key: pins.read(ref) for key, ref in source_refs["evidence"].items()}
    verified = verify_review_evidence(
        evidence["localization"],
        evidence["attribute_scope"],
        continuity=continuity,
        pins=pins,
        repository_root=repository_root,
    )
    doc = build_review(continuity, verified, registration, source_refs=source_refs)
    for filename in PRODUCER_FILES:
        pins.track(repository_root / filename)
    return doc, pins


def _report(doc):
    labels = {
        "source_difference_label_review_complete": "来源差异已解释",
        "scope_narrowing_recommended": "限定谓词的范围缩窄建议",
        "scope_blocker_retained": "保留范围阻断",
    }
    rows = []
    for row in doc["rows"]:
        title = " · ".join(
            (
                row["subject"],
                row["mechanism"],
                labels.get(row["outcome"], row["outcome"]),
            )
        )
        rows.append(
            "<details><summary>"
            + escape(title)
            + "</summary><p>原有且继续生效的阻断："
            + escape(", ".join(row["effective_blockers"]))
            + "</p><p>事实 ID：<code>"
            + escape(row["review_id"])
            + "</code></p><pre>"
            + escape(json.dumps(row, ensure_ascii=False, indent=2))
            + "</pre></details>"
        )
    limits = "".join("<li>" + escape(line) + "</li>" for line in doc["limits_zh"])
    summary = escape(json.dumps(doc["summary"], ensure_ascii=False, indent=2))
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>7.42a 机制审阅证据</title>
<style>*{{box-sizing:border-box}}body{{font:16px/1.65 system-ui;margin:0;color:#193345}}
main{{max-width:1100px;margin:auto;padding:24px 16px}}section,details{{margin:16px 0;
padding:16px;border:1px solid #c7d5dc;border-radius:8px}}summary{{cursor:pointer}}
pre{{white-space:pre-wrap;font-size:13px}}pre,code,li,summary{{overflow-wrap:anywhere}}
h1{{font-size:1.7rem}}.boundary{{background:#edf4f6}}a{{color:#086c79}}</style>
<main><h1>7.42a 机制审阅证据</h1><section class="boundary">
<p>这是限定范围的工程审阅：来源解释、范围缩窄建议与保留阻断分别记录。
原有阻断和准入队列不改变；不新增正式机制准入、用户批准、运行时认证、行动建议、训练或评分资格。</p>
<p><a href="review.json">完整逐行证据</a> · <a href="receipt.json">来源与生产者回执</a></p>
<pre>{summary}</pre></section><section><h2>保留条件与未覆盖范围</h2><ul>{limits}</ul></section>
<section><h2>逐条核对</h2>{"".join(rows)}</section></main></html>"""


def _payloads(doc):
    return {
        "review.json": (_canonical(doc) + "\n").encode("utf-8"),
        "report.html": _report(doc).encode("utf-8"),
    }


def _receipt(doc, spec_ref, hashes, inventory):
    return {
        "schema": "mechanics-review-receipt/1",
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "purpose": PURPOSE,
        "review_key": doc["review_key"],
        "spec": spec_ref,
        "registration": doc["source_refs"]["registration"],
        "used_files": inventory,
        "output_sha256": hashes,
        **CLOSED_CAPABILITIES,
    }


def publish_review(spec_ref, output, *, repository_root):
    """Write one registered review to a new directory without replacing old artifacts."""
    output = _canonical_path(output)
    if output.exists():
        raise ValueError("Output already exists")
    doc, pins = _build(spec_ref, repository_root)
    payloads = _payloads(doc)
    hashes = {name: hashlib.sha256(raw).hexdigest() for name, raw in payloads.items()}
    receipt = _receipt(doc, spec_ref, hashes, pins.inventory)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".mechanics-review-", dir=output.parent) as tmp:
        staging = Path(tmp) / "result"
        staging.mkdir()
        for name, raw in payloads.items():
            (staging / name).write_bytes(raw)
        (staging / "receipt.json").write_text(_canonical(receipt) + "\n", encoding="utf-8")
        pins.verify()
        # Recheck ancestors immediately before the atomic, no-replace operation.
        _canonical_path(output)
        publish_directory(staging, output)
    return {"target_patch": "7.42a", "output": str(output), "summary": doc["summary"]}


def read_review(receipt_ref, *, repository_root, target_patch="7.42a", purpose=PURPOSE):
    """Reconstruct sources, producer closure and exact output bytes before returning facts."""
    if purpose != PURPOSE or target_patch != "7.42a":
        raise ValueError("Bounded reviews cannot admit mechanics, training or action use")
    path = validate_ref(receipt_ref)
    if path.name != "receipt.json" or {p.name for p in path.parent.iterdir()} != OUTPUT_NAMES:
        raise ValueError("Review output directory must contain the exact declared files")
    outer = EvidencePins()
    receipt = outer.read(receipt_ref)
    if not isinstance(receipt, dict) or receipt.get("schema") != "mechanics-review-receipt/1":
        raise ValueError("Invalid mechanics review receipt")
    doc, pins = _build(receipt.get("spec"), repository_root)
    hashes = {name: hashlib.sha256(raw).hexdigest() for name, raw in _payloads(doc).items()}
    expected = _receipt(doc, receipt["spec"], hashes, pins.inventory)
    if _canonical(receipt) != _canonical(expected):
        raise ValueError("Review receipt, registered source or producer closure mismatch")
    for name, digest in hashes.items():
        outer.add({"path": str(path.parent / name), "sha256": digest})
    pins.verify()
    outer.verify()
    if {p.name for p in path.parent.iterdir()} != OUTPUT_NAMES:
        raise ValueError("Review output directory changed during reading")
    return doc
