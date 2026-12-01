"""Publication races and strict consumption, separate from source projection tests."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from dota_items.data import patch_source_delta_io as io
from dota_items.data.patch_asset_evidence import EvidencePins


def ref(path):
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def write(path, value):
    path.write_text(json.dumps(value) + "\n")
    return ref(path)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    repo = tmp_path / "repository"
    for name in io.PRODUCER_FILES:
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)
    spec = tmp_path / "spec.json"
    spec_ref = write(spec, {"target_patch": "7.42a", "value": 7})
    guard = SimpleNamespace(verify_unchanged=lambda: None)

    def project(doc, *, repository_root):
        return (
            {"target_patch": doc["target_patch"], "value": doc["value"], "training": False},
            EvidencePins(),
            guard,
        )

    monkeypatch.setattr(io, "build_delta", project)
    output = tmp_path / "output"
    return repo, spec_ref, output, guard


def publish(setup):
    repo, spec, output, _ = setup
    io.publish_delta(spec, output, repository_root=repo)
    return ref(output / "delta.json"), ref(output / "receipt.json")


def test_roundtrip_does_not_admit_other_capabilities(setup):
    output, receipt = publish(setup)
    doc = io.read_delta(output, receipt, repository_root=setup[0], target_patch="7.42a")
    assert doc == {"target_patch": "7.42a", "value": 7, "training": False}
    for purpose in ("training", "mechanics_admission", "action_review"):
        with pytest.raises(ValueError, match="cannot admit"):
            io.read_delta(
                output, receipt, repository_root=setup[0], target_patch="7.42a", purpose=purpose
            )
    with pytest.raises(ValueError, match="Exact target"):
        io.read_delta(output, receipt, repository_root=setup[0], target_patch="7.42")


def test_modified_output_rejected_even_after_rehashing_receipt(setup):
    output, receipt = publish(setup)
    output = write(Path(output["path"]), {"target_patch": "7.42a", "value": 8, "training": True})
    value = json.loads(Path(receipt["path"]).read_text())
    value["output_sha256"]["delta.json"] = output["sha256"]
    receipt = write(Path(receipt["path"]), value)
    with pytest.raises(ValueError, match="deterministic"):
        io.read_delta(output, receipt, repository_root=setup[0], target_patch="7.42a")


@pytest.mark.parametrize(
    "change", ["omit_source", "add_source", "admit_training", "producer_drift"]
)
def test_source_closure_and_capabilities_cannot_be_relabeled(setup, change):
    output, receipt = publish(setup)
    value = json.loads(Path(receipt["path"]).read_text())
    if change == "omit_source":
        value["used_files"].pop(next(iter(value["used_files"])))
    elif change == "add_source":
        value["used_files"][str(setup[2] / "unexpected")] = "0" * 64
    elif change == "admit_training":
        value["training"] = True
    else:
        (setup[0] / io.PRODUCER_FILES[0]).write_text("changed producer")
    receipt = write(Path(receipt["path"]), value)
    with pytest.raises(ValueError, match="closure mismatch"):
        io.read_delta(output, receipt, repository_root=setup[0], target_patch="7.42a")


def test_source_drift_before_publish_leaves_no_result(setup):
    repo, spec, output, guard = setup
    guard.verify_unchanged = lambda: Path(spec["path"]).write_text('{"changed": true}')
    with pytest.raises(ValueError, match="changed before publication"):
        io.publish_delta(spec, output, repository_root=repo)
    assert not output.exists()


def test_existing_output_is_untouched(setup):
    publish(setup)
    before = {path.name: path.read_bytes() for path in setup[2].iterdir()}
    with pytest.raises(ValueError, match="already exists"):
        publish(setup)
    assert before == {path.name: path.read_bytes() for path in setup[2].iterdir()}


def test_atomic_publication_loses_race_without_replacing_other_output(setup, monkeypatch):
    original = io.publish_directory

    def race(staging, destination):
        destination.mkdir()
        (destination / "other-output").write_text("preserve")
        return original(staging, destination)

    monkeypatch.setattr(io, "publish_directory", race)
    with pytest.raises(FileExistsError):
        publish(setup)
    assert list(path.name for path in setup[2].iterdir()) == ["other-output"]
    assert (setup[2] / "other-output").read_text() == "preserve"


def test_changed_spec_is_rejected_before_deriving(setup):
    repo, spec, output, _ = setup
    Path(spec["path"]).write_text('{"target_patch":"7.42a","value":8}')
    with pytest.raises(ValueError, match="digest mismatch"):
        io.publish_delta(spec, output, repository_root=repo)
    assert not output.exists()
