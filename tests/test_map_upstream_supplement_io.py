"""Map review publication boundaries, with real pins and an isolated projection."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from dota_items.data import map_upstream_supplement_io as io
from dota_items.data.patch_asset_evidence import EvidencePins


def ref(path):
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False) + "\n", encoding="utf-8")
    return ref(path)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    repository = tmp_path / "repository"
    for filename in io.PRODUCER_FILES:
        path = repository / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(filename, encoding="utf-8")
    source = tmp_path / "source.json"
    source_ref = write(source, {"camps": 28, "note": "<script>untrusted()</script>"})
    spec_ref = write(
        tmp_path / "spec.json",
        {"schema": "map-upstream-supplement-spec/1", "source": source_ref},
    )

    def project(spec, *, repository_root):
        assert repository_root == repository
        pins = EvidencePins()
        summary = pins.read(spec["source"])
        return (
            {
                "schema": "map-upstream-supplement/1",
                "summary": summary,
                "formal_use_allowed": False,
                "action_review_allowed": False,
                "training_allowed": False,
                "map_replacement_allowed": False,
                "native_tree_id_compatibility_certified": False,
            },
            pins,
        )

    monkeypatch.setattr(io, "build_supplement", project)
    return SimpleNamespace(
        repository=repository,
        source=source,
        source_ref=source_ref,
        spec_ref=spec_ref,
        output=tmp_path / "output",
    )


def publish(setup):
    io.publish_supplement(setup.spec_ref, setup.output, repository_root=setup.repository)
    return ref(setup.output / "supplement.json"), ref(setup.output / "receipt.json")


def read(setup, output, receipt, **kwargs):
    return io.read_supplement(output, receipt, repository_root=setup.repository, **kwargs)


def test_roundtrip_keeps_capabilities_closed_and_pins_complete(setup):
    output, receipt_ref = publish(setup)
    document = read(setup, output, receipt_ref)
    assert document["summary"]["camps"] == 28
    receipt = json.loads(Path(receipt_ref["path"]).read_text())
    expected_paths = {str(setup.repository / name) for name in io.PRODUCER_FILES}
    expected_paths.update((setup.spec_ref["path"], setup.source_ref["path"]))
    assert set(receipt["used_files"]) == expected_paths
    for capability in (
        "formal_use_allowed",
        "action_review_allowed",
        "training_allowed",
        "map_replacement_allowed",
        "native_tree_id_compatibility_certified",
    ):
        assert document[capability] is False
        assert receipt[capability] is False
    html = (setup.output / "report.html").read_text()
    assert "<script>untrusted()</script>" not in html
    assert "&lt;script&gt;untrusted()&lt;/script&gt;" in html


@pytest.mark.parametrize("purpose", ["training", "action_review", "runtime_map"])
def test_wrong_purpose_is_rejected_before_any_evidence_read(setup, purpose):
    with pytest.raises(ValueError, match="cannot grant"):
        read(setup, None, None, purpose=purpose)


@pytest.mark.parametrize("mutation", ["content", "capability"])
def test_resigned_output_and_receipt_cannot_override_reconstruction(setup, mutation):
    output, receipt_ref = publish(setup)
    document = json.loads(Path(output["path"]).read_text())
    if mutation == "content":
        document["summary"]["camps"] = 29
    else:
        document["map_replacement_allowed"] = True
    output = write(Path(output["path"]), document)
    receipt = json.loads(Path(receipt_ref["path"]).read_text())
    receipt["output_sha256"]["supplement.json"] = output["sha256"]
    receipt_ref = write(Path(receipt_ref["path"]), receipt)
    with pytest.raises(ValueError, match="deterministic reconstruction"):
        read(setup, output, receipt_ref)


@pytest.mark.parametrize(
    "capability",
    ["training_allowed", "map_replacement_allowed", "native_tree_id_compatibility_certified"],
)
def test_resigned_receipt_cannot_grant_capability(setup, capability):
    output, receipt_ref = publish(setup)
    receipt = json.loads(Path(receipt_ref["path"]).read_text())
    receipt[capability] = True
    receipt_ref = write(Path(receipt_ref["path"]), receipt)
    with pytest.raises(ValueError, match="closure mismatch"):
        read(setup, output, receipt_ref)


@pytest.mark.parametrize("target", ["source", "producer", "omit_source"])
def test_source_and_producer_closure_drift_prevents_consumption(setup, target):
    output, receipt_ref = publish(setup)
    if target == "source":
        write(setup.source, {"camps": 29})
    elif target == "producer":
        (setup.repository / io.PRODUCER_FILES[0]).write_text("changed producer")
    else:
        receipt = json.loads(Path(receipt_ref["path"]).read_text())
        del receipt["used_files"][str(setup.source)]
        receipt_ref = write(Path(receipt_ref["path"]), receipt)
    with pytest.raises(ValueError, match="digest mismatch|closure mismatch"):
        read(setup, output, receipt_ref)


@pytest.mark.parametrize("resign", [False, True])
def test_html_drift_is_rejected_even_with_updated_receipt(setup, resign):
    output, receipt_ref = publish(setup)
    html = setup.output / "report.html"
    html.write_text("<p>Runtime map replacement is now certified.</p>")
    if resign:
        receipt = json.loads(Path(receipt_ref["path"]).read_text())
        receipt["output_sha256"]["report.html"] = ref(html)["sha256"]
        receipt_ref = write(Path(receipt_ref["path"]), receipt)
    with pytest.raises(ValueError, match="digest mismatch|closure mismatch"):
        read(setup, output, receipt_ref)


@pytest.mark.parametrize("target", ["source", "producer"])
def test_drift_after_projection_aborts_without_publishing(setup, monkeypatch, target):
    original_report = io._report

    def drift(document):
        if target == "source":
            write(setup.source, {"camps": 29})
        else:
            (setup.repository / io.PRODUCER_FILES[0]).write_text("changed producer")
        return original_report(document)

    monkeypatch.setattr(io, "_report", drift)
    with pytest.raises(ValueError, match="changed before publication"):
        publish(setup)
    assert not setup.output.exists()
    assert not list(setup.output.parent.glob(".map-supplement-*"))


def test_changed_spec_is_rejected_before_projecting(setup, monkeypatch):
    Path(setup.spec_ref["path"]).write_text('{"source": "changed"}')

    def forbidden(*args, **kwargs):
        pytest.fail("A stale specification must not reach projection")

    monkeypatch.setattr(io, "build_supplement", forbidden)
    with pytest.raises(ValueError, match="digest mismatch"):
        publish(setup)
    assert not setup.output.exists()


def test_existing_output_is_untouched(setup):
    publish(setup)
    before = {path.name: path.read_bytes() for path in setup.output.iterdir()}
    with pytest.raises(ValueError, match="already exists"):
        publish(setup)
    assert before == {path.name: path.read_bytes() for path in setup.output.iterdir()}


def test_atomic_race_preserves_competing_output_and_removes_staging(setup, monkeypatch):
    original_publish = io.publish_directory

    def race(staging, destination):
        destination.mkdir()
        (destination / "other-output").write_text("preserve")
        return original_publish(staging, destination)

    monkeypatch.setattr(io, "publish_directory", race)
    with pytest.raises(FileExistsError):
        publish(setup)
    assert {path.name for path in setup.output.iterdir()} == {"other-output"}
    assert (setup.output / "other-output").read_text() == "preserve"
    assert not list(setup.output.parent.glob(".map-supplement-*"))
