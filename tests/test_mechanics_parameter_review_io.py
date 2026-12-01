"""Exercise parameter review IO with real pins and a small registered closure."""

import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from dota_items.data import mechanics_parameter_review_io as io
from dota_items.data.patch_asset_evidence import EvidencePins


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
    producer_names = (
        "src/dota_items/data/mechanics_parameter_review.py",
        "src/dota_items/data/mechanics_parameter_review_io.py",
        "scripts/build_mechanics_parameter_review.py",
    )
    assert io.PRODUCER_FILES == producer_names
    producers = []
    for name in producer_names:
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"fixture producer: {name}\n", encoding="utf-8")
        producers.append(ref(path))

    source = write(repo / "knowledge/original.json", {"patch": "7.42a", "cooldown": 20})
    note = write(repo / "knowledge/note.json", {"text": "Cooldown increased to 20"})
    upstream_producer = write(repo / "src/upstream-producer.json", {"revision": 1})
    directory = repo / "reports/registered-continuity/r1"
    continuity = write(
        directory / "continuity.json",
        {"target_patch": "7.42a", "rows": [{"review_id": "fixed", "blockers": ["scope"]}]},
    )
    upstream_output = write(directory / "additional-output.json", {"candidate": True})
    receipt = write(
        directory / "receipt.json",
        {
            "used_files": {
                source["path"]: source["sha256"],
                upstream_producer["path"]: upstream_producer["sha256"],
            },
            "output_sha256": {
                "continuity.json": continuity["sha256"],
                "additional-output.json": upstream_output["sha256"],
            },
        },
    )
    monkeypatch.setattr(io, "CONTINUITY_PATH", str(directory.relative_to(repo)))
    monkeypatch.setattr(io, "CONTINUITY_SHA256", continuity["sha256"])
    monkeypatch.setattr(io, "CONTINUITY_RECEIPT_SHA256", receipt["sha256"])
    spec = write(
        repo / "reports/parameter/spec.json",
        {
            "schema": "mechanics-parameter-review-spec/1",
            "target_patch": "7.42a",
            "continuity": {"output": continuity, "receipt": receipt},
        },
    )
    calls = SimpleNamespace(continuity=0, build=0, before_return=lambda: None)
    expected_doc = {
        "schema": "mechanics-parameter-review/1",
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "formal_use_allowed": False,
        "action_review_allowed": False,
        "training_allowed": False,
        "scoring_allowed": False,
        "patch_admission_allowed": False,
        "target_user_approval": False,
        "summary": {"rows": 1},
        "rows": [{"review_id": "fixed", "blockers": ["scope"], "admitted": False}],
    }

    def continuity_reader(output, upstream_receipt, *, target_patch, repository_root):
        assert output == continuity and upstream_receipt == receipt
        assert target_patch == "7.42a" and repository_root == repo
        calls.continuity += 1
        return read(continuity)

    def review_builder(actual, *, pins, repository_root):
        assert actual == read(continuity) and repository_root == repo
        assert isinstance(pins, EvidencePins)
        assert pins.read(note) == {"text": "Cooldown increased to 20"}
        calls.build += 1
        calls.before_return()
        return copy.deepcopy(expected_doc)

    monkeypatch.setattr(io, "read_continuity", continuity_reader)
    monkeypatch.setattr(io, "build_parameter_review", review_builder)
    return SimpleNamespace(
        repo=repo,
        spec=spec,
        output=repo / "reports/parameter/r1",
        continuity=continuity,
        receipt=receipt,
        source=source,
        note=note,
        upstream_output=upstream_output,
        upstream_producer=upstream_producer,
        producers=producers,
        expected_doc=expected_doc,
        calls=calls,
    )


def publish(inputs):
    io.publish_parameter_review(inputs.spec, inputs.output, repository_root=inputs.repo)
    return ref(inputs.output / "receipt.json")


def consume(inputs, receipt, **kwargs):
    return io.read_parameter_review(receipt, repository_root=inputs.repo, **kwargs)


def test_roundtrip_reconstructs_exact_source_and_producer_closure(inputs):
    receipt = publish(inputs)
    actual = consume(inputs, receipt)
    expected = copy.deepcopy(inputs.expected_doc)
    expected["input_refs"] = {
        "spec": inputs.spec,
        "continuity": {"output": inputs.continuity, "receipt": inputs.receipt},
    }
    assert actual == expected
    assert json.loads((inputs.output / "review.json").read_text()) == expected
    assert inputs.calls.continuity == inputs.calls.build == 2
    sources = (
        inputs.spec,
        inputs.continuity,
        inputs.receipt,
        inputs.source,
        inputs.note,
        inputs.upstream_output,
        inputs.upstream_producer,
        *inputs.producers,
    )
    assert read(receipt)["used_files"] == {item["path"]: item["sha256"] for item in sources}
    assert read(receipt)["output_sha256"] == {
        "review.json": ref(inputs.output / "review.json")["sha256"]
    }
    assert {p.name for p in inputs.output.iterdir()} == {"review.json", "receipt.json"}


@pytest.mark.parametrize("change", ["patch", "extra_scope", "alternate_continuity"])
def test_spec_only_accepts_registered_scope_before_upstream_reads(inputs, change):
    spec = read(inputs.spec)
    if change == "patch":
        spec["target_patch"] = "7.42"
    elif change == "extra_scope":
        spec["review_ids"] = []
    else:
        spec["continuity"]["output"] = write(
            inputs.repo / "reports/alternative.json", read(inputs.continuity)
        )
    altered = write(Path(inputs.spec["path"]), spec)
    with pytest.raises(ValueError, match="Only the registered"):
        io.publish_parameter_review(altered, inputs.output, repository_root=inputs.repo)
    assert inputs.calls.continuity == inputs.calls.build == 0
    assert not inputs.output.exists()


def test_stale_spec_digest_is_not_accepted(inputs):
    Path(inputs.spec["path"]).write_text("{}")
    with pytest.raises(ValueError, match="digest mismatch"):
        publish(inputs)
    assert inputs.calls.continuity == 0


@pytest.mark.parametrize(
    "kwargs",
    [
        {"target_patch": "7.42"},
        {"target_patch": "7.42b"},
        {"purpose": "training"},
        {"purpose": "action_review"},
        {"purpose": "parameter_admission"},
        {"purpose": ""},
    ],
)
def test_wrong_patch_or_purpose_fails_before_input_access(tmp_path, kwargs):
    with pytest.raises(ValueError, match="cannot admit"):
        io.read_parameter_review({}, repository_root=tmp_path, **kwargs)


@pytest.mark.parametrize(
    "change",
    [
        "omit_source",
        "add_source",
        "omit_producer",
        "formal_use_allowed",
        "action_review_allowed",
        "training_allowed",
        "scoring_allowed",
        "patch_admission_allowed",
        "target_user_approval",
        "purpose",
        "target_patch",
        "extra_field",
    ],
)
def test_resigning_receipt_cannot_change_permissions_or_closure(inputs, change):
    receipt = publish(inputs)
    document = read(receipt)
    if change == "omit_source":
        document["used_files"].pop(inputs.source["path"])
    elif change == "omit_producer":
        document["used_files"].pop(inputs.producers[0]["path"])
    elif change == "add_source":
        extra = write(inputs.repo / "knowledge/unrelated.json", {"extra": True})
        document["used_files"][extra["path"]] = extra["sha256"]
    elif change == "purpose":
        document[change] = "training"
    elif change == "target_patch":
        document[change] = "7.42"
    else:
        document[change] = True
    resigned = write(Path(receipt["path"]), document)
    with pytest.raises(ValueError, match="inventory mismatch"):
        consume(inputs, resigned)


@pytest.mark.parametrize("change", ["row", "capability"])
def test_resigning_output_and_receipt_cannot_replace_reconstructed_result(inputs, change):
    receipt = publish(inputs)
    path = inputs.output / "review.json"
    document = json.loads(path.read_text())
    if change == "row":
        document["rows"][0]["blockers"] = []
    else:
        document["formal_use_allowed"] = True
    altered = write(path, document)
    receipt_doc = read(receipt)
    receipt_doc["output_sha256"]["review.json"] = altered["sha256"]
    resigned = write(Path(receipt["path"]), receipt_doc)
    with pytest.raises(ValueError, match="inventory mismatch"):
        consume(inputs, resigned)


@pytest.mark.parametrize(
    "which", ["source", "note", "continuity", "receipt", "upstream_output", "upstream_producer"]
)
def test_changed_pinned_source_or_upstream_output_rejected(inputs, which):
    receipt = publish(inputs)
    Path(getattr(inputs, which)["path"]).write_text('{"changed": true}\n')
    with pytest.raises(ValueError, match="digest mismatch"):
        consume(inputs, receipt)


@pytest.mark.parametrize("index", [0, 1, 2])
def test_current_producer_drift_rejected_without_trusting_receipt(inputs, index):
    receipt = publish(inputs)
    Path(inputs.producers[index]["path"]).write_text("different implementation\n")
    with pytest.raises(ValueError, match="inventory mismatch"):
        consume(inputs, receipt)


@pytest.mark.parametrize("stage", ["read_continuity", "build_parameter_review"])
def test_producer_is_pinned_before_upstream_read_and_pure_build(inputs, monkeypatch, stage):
    original = getattr(io, stage)

    def change_producer_during_work(*args, **kwargs):
        result = original(*args, **kwargs)
        Path(inputs.producers[0]["path"]).write_text("producer changed during reconstruction\n")
        return result

    monkeypatch.setattr(io, stage, change_producer_during_work)
    with pytest.raises(ValueError, match="changed before publication"):
        publish(inputs)
    assert not inputs.output.exists()
    assert not list(inputs.output.parent.glob(".parameter-review-*"))


@pytest.mark.parametrize("phase", ["publish", "read"])
def test_source_changed_after_pinning_is_rejected(inputs, phase):
    receipt = publish(inputs) if phase == "read" else None
    inputs.calls.before_return = lambda: Path(inputs.source["path"]).write_text("changed late")
    with pytest.raises(ValueError, match="changed before publication"):
        consume(inputs, receipt) if receipt else publish(inputs)
    if phase == "publish":
        assert not inputs.output.exists()
        assert not list(inputs.output.parent.glob(".parameter-review-*"))


@pytest.mark.parametrize("which", ["source", "producer"])
def test_source_or_producer_drift_after_staging_aborts_publication(inputs, monkeypatch, which):
    original = io._receipt

    def drift_after_receipt(*args):
        receipt = original(*args)
        source = inputs.source if which == "source" else inputs.producers[0]
        Path(source["path"]).write_text("changed immediately before publication")
        return receipt

    monkeypatch.setattr(io, "_receipt", drift_after_receipt)
    with pytest.raises(ValueError, match="changed before publication"):
        publish(inputs)
    assert not inputs.output.exists()
    assert not list(inputs.output.parent.glob(".parameter-review-*"))


def test_existing_output_is_preserved_before_any_source_work(inputs):
    inputs.output.mkdir()
    marker = inputs.output / "user-file"
    marker.write_text("keep")
    with pytest.raises(ValueError, match="already exists"):
        publish(inputs)
    assert marker.read_text() == "keep"
    assert inputs.calls.continuity == 0


def test_competing_publication_is_not_overwritten(inputs, monkeypatch):
    original = io.publish_directory

    def concurrent_destination(staging, destination):
        destination.mkdir()
        (destination / "winner").write_text("other writer")
        return original(staging, destination)

    monkeypatch.setattr(io, "publish_directory", concurrent_destination)
    with pytest.raises(FileExistsError):
        publish(inputs)
    assert {p.name for p in inputs.output.iterdir()} == {"winner"}
    assert (inputs.output / "winner").read_text() == "other writer"
    assert not list(inputs.output.parent.glob(".parameter-review-*"))


@pytest.mark.parametrize("change", ["extra", "missing", "review_directory"])
def test_output_directory_must_contain_exact_regular_artifacts(inputs, change):
    receipt = publish(inputs)
    if change == "extra":
        (inputs.output / "extra.html").write_text("unregistered")
    else:
        (inputs.output / "review.json").unlink()
        if change == "review_directory":
            (inputs.output / "review.json").mkdir()
    with pytest.raises(ValueError, match="missing or extra|regular canonical"):
        consume(inputs, receipt)


@pytest.mark.parametrize("which", ["review.json", "receipt.json", "directory"])
def test_symlinked_published_artifacts_are_rejected(inputs, which):
    receipt = publish(inputs)
    if which == "directory":
        alias = inputs.repo / "reports/alias"
        alias.symlink_to(inputs.output, target_is_directory=True)
        receipt = {**receipt, "path": str(alias / "receipt.json")}
    else:
        path = inputs.output / which
        saved = inputs.repo / f"saved-{which}"
        saved.write_bytes(path.read_bytes())
        path.unlink()
        path.symlink_to(saved)
    with pytest.raises(ValueError, match="canonical"):
        consume(inputs, receipt)


@pytest.mark.parametrize("which", ["spec", "source", "output_parent", "output", "outside"])
def test_publication_rejects_symlinks_and_outside_repository_paths(inputs, tmp_path, which):
    spec, output = inputs.spec, inputs.output
    if which in {"spec", "source"}:
        reference = getattr(inputs, which)
        original = Path(reference["path"])
        saved = inputs.repo / f"saved-{which}.json"
        saved.write_bytes(original.read_bytes())
        original.unlink()
        original.symlink_to(saved)
    elif which == "output_parent":
        alias = inputs.repo / "reports/alias"
        alias.symlink_to(inputs.output.parent, target_is_directory=True)
        output = alias / "new-output"
    elif which == "output":
        output.symlink_to(inputs.repo / "absent", target_is_directory=True)
    else:
        output = tmp_path / "outside-repository"
    with pytest.raises(ValueError, match="canonical"):
        io.publish_parameter_review(spec, output, repository_root=inputs.repo)
    assert not inputs.output.exists()


def cli_module(monkeypatch, inputs):
    script = Path(__file__).resolve().parents[1] / "scripts/build_mechanics_parameter_review.py"
    spec = importlib.util.spec_from_file_location("parameter_review_test_cli", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "__file__", str(inputs.repo / "scripts" / script.name))
    monkeypatch.chdir(inputs.repo)
    return module


def test_cli_publishes_from_explicit_spec_hash_and_emits_machine_result(
    inputs, monkeypatch, capsys
):
    module = cli_module(monkeypatch, inputs)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "build_mechanics_parameter_review.py",
            "--spec",
            "reports/parameter/spec.json",
            "--spec-sha256",
            inputs.spec["sha256"],
            "--output",
            "reports/parameter/r1",
        ],
    )
    module.main()
    result = json.loads(capsys.readouterr().out)
    assert result == {
        "target_patch": "7.42a",
        "output": str(inputs.output),
        "summary": {"rows": 1},
    }
    assert (
        consume(inputs, ref(inputs.output / "receipt.json"))["rows"] == inputs.expected_doc["rows"]
    )


def test_cli_requires_explicit_spec_digest(inputs, monkeypatch, capsys):
    module = cli_module(monkeypatch, inputs)
    monkeypatch.setattr(sys, "argv", ["review", "--spec", inputs.spec["path"], "--output", "out"])
    with pytest.raises(SystemExit) as error:
        module.main()
    assert error.value.code == 2
    assert "--spec-sha256" in capsys.readouterr().err
    assert inputs.calls.continuity == inputs.calls.build == 0
