"""Real file/receipt/atomic boundaries, with only large historical proofs substituted."""

import copy
import hashlib
import json
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from dota_items.data import mechanics_review_io as io
from dota_items.data.mechanics_patch_continuity import canonical_sha256
from dota_items.data.mechanics_review import CLOSED_CAPABILITIES


def ref(path):
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False) + "\n", encoding="utf-8")
    return ref(path)


def read(reference):
    return json.loads(Path(reference["path"]).read_text(encoding="utf-8"))


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    repo = tmp_path / "repository"
    for name in io.PRODUCER_FILES:
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name, encoding="utf-8")
    leaf = write(repo / "source/leaf.json", {"fixed_source": "keep this source"})
    baseline = {
        "review_id": "fact-1",
        "subject": "skill<script>alert(1)</script>",
        "mechanism": "stun",
        "condition": {"requires_shard": True},
        "user_approved_for_patch": True,
    }
    old = {
        "review_id": "fact-1",
        "subject": baseline["subject"],
        "mechanism": "stun",
        "baseline_row": baseline,
        "baseline_row_sha256": canonical_sha256(baseline),
        "blockers": ["raw_record_changed", "another_unresolved_dependency"],
        "review_lane": "engineering_review_required",
        "reuse_eligible": False,
        "mechanics_admitted": False,
    }
    continuity = {
        "schema": "mechanics-patch-continuity/1",
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "patch_verified": False,
        "rows": [old],
        "summary": {"review_lanes": {"engineering_review_required": 1}},
        **CLOSED_CAPABILITIES,
    }
    continuity_ref = write(repo / "old/continuity.json", continuity)
    old_html = repo / "old/report.html"
    old_html.write_text("historical report", encoding="utf-8")
    old_receipt = write(
        repo / "old/receipt.json",
        {
            "used_files": {leaf["path"]: leaf["sha256"]},
            "output_sha256": {
                "continuity.json": continuity_ref["sha256"],
                "report.html": ref(old_html)["sha256"],
            },
        },
    )
    assessment = {
        "review_id": "fact-1",
        "subject": baseline["subject"],
        "mechanism": "stun",
        "baseline_row": copy.deepcopy(baseline),
        "baseline_row_sha256": old["baseline_row_sha256"],
        "original_blockers": list(old["blockers"]),
        "preserved_conditions_and_limits": ["Source explanation is not runtime proof"],
        **CLOSED_CAPABILITIES,
    }
    localization = write(repo / "evidence/localization.json", {"rows": [assessment]})
    attribute = write(repo / "evidence/attribute.json", {"rows": []})

    def relative(reference):
        return {**reference, "path": str(Path(reference["path"]).relative_to(repo))}

    registration = {
        "schema": "mechanics-review-registration/1",
        "review_key": "small_registered_test",
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "purpose": "bounded_mechanics_review",
        "continuity": {"output": relative(continuity_ref), "receipt": relative(old_receipt)},
        "evidence": {
            "localization": relative(localization),
            "attribute_scope": relative(attribute),
        },
        "rows": [
            {
                "review_id": "fact-1",
                "baseline_row_sha256": old["baseline_row_sha256"],
                "assessment_sha256": canonical_sha256(assessment),
                "kind": "localization",
                "index": 0,
                "outcome": "source_difference_label_review_complete",
            }
        ],
        "limits_zh": ["不新增准入 <img src=x onerror=alert(1)>"],
    }
    registered = write(repo / io.REGISTRATION_PATH, registration)
    monkeypatch.setattr(io, "REGISTRATION_SHA256", registered["sha256"])
    spec = {
        "schema": "mechanics-review-spec/1",
        "target_patch": "7.42a",
        "registration": registered,
    }
    spec_ref = write(repo / "spec.json", spec)
    calls = []

    def reconstructed(output_ref, receipt_ref, **kwargs):
        assert output_ref == continuity_ref and receipt_ref == old_receipt
        assert kwargs == {
            "target_patch": "7.42a",
            "repository_root": repo,
            "purpose": "source_continuity_review",
        }
        calls.append("continuity")
        return read(output_ref)

    def verified(local, attributes, *, continuity, pins, repository_root):
        assert local == read(localization) and attributes == read(attribute)
        assert continuity == read(continuity_ref) and repository_root == repo
        pins.read(leaf)
        calls.append("evidence")
        return {
            "rows": [
                {
                    "kind": "localization",
                    "index": 0,
                    "assessment": local["rows"][0],
                    "outcome": "source_difference_label_review_complete",
                }
            ],
            "verification": {"source_rows_verified": 1},
        }

    monkeypatch.setattr(io, "read_continuity", reconstructed)
    monkeypatch.setattr(io, "verify_review_evidence", verified)
    return SimpleNamespace(
        repo=repo,
        spec=spec,
        spec_ref=spec_ref,
        registration=registration,
        registered=registered,
        continuity=continuity,
        leaf=leaf,
        localization=localization,
        output=repo / "published",
        calls=calls,
    )


def publish(inputs):
    io.publish_review(inputs.spec_ref, inputs.output, repository_root=inputs.repo)
    return ref(inputs.output / "receipt.json")


def test_publish_read_reconstructs_sources_and_keeps_closed_review(inputs):
    receipt_ref = publish(inputs)
    receipt = read(receipt_ref)
    doc = io.read_review(receipt_ref, repository_root=inputs.repo)
    assert inputs.calls == ["continuity", "evidence", "continuity", "evidence"]
    assert set(p.name for p in inputs.output.iterdir()) == io.OUTPUT_NAMES
    assert doc["rows"][0]["effective_blockers"] == [
        "raw_record_changed",
        "another_unresolved_dependency",
    ]
    assert doc["rows"][0]["original_continuity_row"]["baseline_row"]["user_approved_for_patch"]
    for value in (doc, receipt, doc["rows"][0]):
        assert all(value[k] is False for k in CLOSED_CAPABILITIES)
    assert receipt["used_files"][inputs.leaf["path"]] == inputs.leaf["sha256"]
    assert receipt["used_files"][inputs.spec_ref["path"]] == inputs.spec_ref["sha256"]
    assert all(str(inputs.repo / p) in receipt["used_files"] for p in io.PRODUCER_FILES)
    html = (inputs.output / "report.html").read_text(encoding="utf-8")
    assert "<script>" not in html and "<img " not in html
    assert "&lt;script&gt;" in html and "&lt;img " in html
    assert "default-src 'none'" in html
    assert "不新增正式机制准入" in html
    assert "another_unresolved_dependency" in html
    assert "Source explanation is not runtime proof" in html


@pytest.mark.parametrize("extra", [{"ignore_blockers": []}, {"target_patch": "7.42"}])
def test_spec_cannot_override_review_scope_or_version(inputs, extra):
    changed = {**inputs.spec, **extra}
    reference = write(Path(inputs.spec_ref["path"]), changed)
    with pytest.raises(ValueError, match="specification"):
        io.publish_review(reference, inputs.output, repository_root=inputs.repo)
    assert inputs.calls == [] and not inputs.output.exists()


def test_changed_registration_even_resigned_spec_is_not_accepted(inputs):
    changed = copy.deepcopy(inputs.registration)
    changed["rows"] = []
    registered = write(Path(inputs.registered["path"]), changed)
    spec = write(Path(inputs.spec_ref["path"]), {**inputs.spec, "registration": registered})
    with pytest.raises(ValueError, match="specification"):
        io.publish_review(spec, inputs.output, repository_root=inputs.repo)
    assert inputs.calls == []


@pytest.mark.parametrize(
    "name", ["../other.json", "/absolute/other.json", "evidence/./localization.json"]
)
def test_registered_source_paths_are_repository_relative_and_canonical(inputs, monkeypatch, name):
    changed = copy.deepcopy(inputs.registration)
    changed["evidence"]["localization"]["path"] = name
    registered = write(Path(inputs.registered["path"]), changed)
    monkeypatch.setattr(io, "REGISTRATION_SHA256", registered["sha256"])
    spec = write(Path(inputs.spec_ref["path"]), {**inputs.spec, "registration": registered})
    with pytest.raises(ValueError, match="repository-relative"):
        io.publish_review(spec, inputs.output, repository_root=inputs.repo)
    assert inputs.calls == []


def test_duplicate_spec_keys_fail_before_upstream_reads(inputs):
    path = Path(inputs.spec_ref["path"])
    path.write_text('{"target_patch":"7.42a","target_patch":"7.42a"}', encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate"):
        io.publish_review(ref(path), inputs.output, repository_root=inputs.repo)
    assert inputs.calls == []


@pytest.mark.parametrize("field", list(CLOSED_CAPABILITIES))
def test_receipt_capability_promotion_fails_even_with_new_receipt_hash(inputs, field):
    receipt_ref = publish(inputs)
    receipt = read(receipt_ref)
    receipt[field] = True
    changed = write(Path(receipt_ref["path"]), receipt)
    with pytest.raises(ValueError, match="closure mismatch"):
        io.read_review(changed, repository_root=inputs.repo)


@pytest.mark.parametrize("kind", ["review", "html", "missing_source", "extra_source"])
def test_rehashed_output_or_receipt_inventory_tampering_is_rejected(inputs, kind):
    receipt_ref = publish(inputs)
    receipt = read(receipt_ref)
    if kind == "review":
        path = inputs.output / "review.json"
        doc = json.loads(path.read_text())
        doc["rows"][0]["effective_blockers"] = []
        receipt["output_sha256"][path.name] = write(path, doc)["sha256"]
    elif kind == "html":
        path = inputs.output / "report.html"
        path.write_text("<h1>Mechanics admitted</h1>", encoding="utf-8")
        receipt["output_sha256"][path.name] = ref(path)["sha256"]
    elif kind == "missing_source":
        del receipt["used_files"][inputs.leaf["path"]]
    else:
        source = write(inputs.repo / "extra.json", {"unexpected": True})
        receipt["used_files"][source["path"]] = source["sha256"]
    changed = write(Path(receipt_ref["path"]), receipt)
    with pytest.raises(ValueError, match="closure mismatch"):
        io.read_review(changed, repository_root=inputs.repo)


@pytest.mark.parametrize("kind", ["extra_file", "extra_directory", "missing_html", "symlink_json"])
def test_exact_output_directory_and_regular_files_are_required(inputs, kind):
    receipt_ref = publish(inputs)
    if kind == "extra_file":
        (inputs.output / "extra.txt").write_text("unexpected")
    elif kind == "extra_directory":
        (inputs.output / "extra").mkdir()
    elif kind == "missing_html":
        (inputs.output / "report.html").unlink()
    else:
        target = inputs.output / "review.json"
        outside = inputs.repo / "copy.json"
        outside.write_bytes(target.read_bytes())
        target.unlink()
        target.symlink_to(outside)
    with pytest.raises(ValueError, match="exact declared|canonical|symbolic"):
        io.read_review(receipt_ref, repository_root=inputs.repo)


def test_current_producer_drift_and_unpinned_source_changes_are_rejected(inputs):
    receipt_ref = publish(inputs)
    producer = inputs.repo / "src/dota_items/data/mechanics_review_io.py"
    producer.write_text("different producer", encoding="utf-8")
    with pytest.raises(ValueError, match="closure mismatch"):
        io.read_review(receipt_ref, repository_root=inputs.repo)
    Path(inputs.leaf["path"]).write_text("changed evidence", encoding="utf-8")
    with pytest.raises(ValueError, match="digest mismatch"):
        io.read_review(receipt_ref, repository_root=inputs.repo)


@pytest.mark.parametrize("kwargs", [{"target_patch": "7.42"}, {"purpose": "training"}])
def test_read_does_not_open_inputs_for_wrong_version_or_use(inputs, kwargs):
    with pytest.raises(ValueError, match="cannot admit"):
        io.read_review(
            {"path": "/does/not/exist", "sha256": "0" * 64}, repository_root=inputs.repo, **kwargs
        )
    assert inputs.calls == []


def test_publication_refuses_existing_output_without_touching_it(inputs):
    inputs.output.mkdir()
    marker = inputs.output / "keep.txt"
    marker.write_text("already here")
    with pytest.raises(ValueError, match="already exists"):
        io.publish_review(inputs.spec_ref, inputs.output, repository_root=inputs.repo)
    assert inputs.calls == [] and marker.read_text() == "already here"


@pytest.mark.parametrize("kind", ["root", "output", "source"])
def test_symlinked_ancestors_and_source_paths_are_rejected(inputs, kind):
    if kind == "root":
        alias = inputs.repo.parent / "alias"
        alias.symlink_to(inputs.repo, target_is_directory=True)
        root, output = alias, inputs.output
    elif kind == "output":
        alias = inputs.repo / "alias"
        alias.symlink_to(inputs.repo / "evidence", target_is_directory=True)
        root, output = inputs.repo, alias / "published"
    else:
        source = Path(inputs.localization["path"])
        copy_path = inputs.repo / "copy-source.json"
        copy_path.write_bytes(source.read_bytes())
        source.unlink()
        source.symlink_to(copy_path)
        root, output = inputs.repo, inputs.output
    with pytest.raises(ValueError, match="Canonical|canonical|symbolic"):
        io.publish_review(inputs.spec_ref, output, repository_root=root)


def test_source_drift_before_atomic_publication_leaves_no_output(inputs, monkeypatch):
    render = io._report

    def change_source(doc):
        text = render(doc)
        Path(inputs.leaf["path"]).write_text("changed while building")
        return text

    monkeypatch.setattr(io, "_report", change_source)
    with pytest.raises(ValueError, match="changed before publication"):
        io.publish_review(inputs.spec_ref, inputs.output, repository_root=inputs.repo)
    assert not inputs.output.exists()
    assert not list(inputs.output.parent.glob(".mechanics-review-*"))


def test_atomic_race_never_replaces_winning_directory(inputs, monkeypatch):
    atomic = io.publish_directory

    def competitor(staging, destination):
        destination.mkdir()
        (destination / "winner.txt").write_text("keep winner")
        atomic(staging, destination)

    monkeypatch.setattr(io, "publish_directory", competitor)
    with pytest.raises(FileExistsError):
        io.publish_review(inputs.spec_ref, inputs.output, repository_root=inputs.repo)
    assert (inputs.output / "winner.txt").read_text() == "keep winner"
    assert not (inputs.output / "review.json").exists()
    assert not list(inputs.output.parent.glob(".mechanics-review-*"))


def test_extra_output_added_during_read_is_detected(inputs, monkeypatch):
    receipt_ref = publish(inputs)
    payloads = io._payloads

    def changed(doc):
        result = payloads(doc)
        (inputs.output / "late.txt").write_text("race")
        return result

    monkeypatch.setattr(io, "_payloads", changed)
    with pytest.raises(ValueError, match="directory changed"):
        io.read_review(receipt_ref, repository_root=inputs.repo)


def test_cli_only_builds_explicit_ref_and_calls_public_publisher(inputs, monkeypatch, capsys):
    script = Path(__file__).resolve().parents[1] / "scripts/build_mechanics_review.py"
    module = runpy.run_path(str(script))
    calls = []

    def fake(reference, output, *, repository_root):
        calls.append((reference, output, repository_root))
        return {"status": "test_only"}

    module["main"].__globals__["publish_review"] = fake
    monkeypatch.setattr(
        sys,
        "argv",
        [
            str(script),
            "--spec",
            inputs.spec_ref["path"],
            "--spec-sha256",
            inputs.spec_ref["sha256"],
            "--output",
            str(inputs.output),
        ],
    )
    module["main"]()
    assert calls == [(inputs.spec_ref, str(inputs.output), script.parents[1])]
    assert json.loads(capsys.readouterr().out) == {"status": "test_only"}
