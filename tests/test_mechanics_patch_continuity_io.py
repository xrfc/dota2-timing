"""Continuity publication reconstructs registered evidence and closes every receipt.

Small registered source inventories exercise the real source reader and IO builder;
only the large historical pure projections and delta reader are substituted.
"""

import copy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from dota_items.data import mechanics_evidence_source as evidence_source
from dota_items.data import mechanics_patch_continuity_io as io
from dota_items.data.mechanics_engineering_evidence import SOURCE_PATHS
from dota_items.data.patch_asset_evidence import EvidencePins


def ref(path):
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False) + "\n", encoding="utf-8")
    return ref(path)


def read(reference):
    return json.loads(Path(reference["path"]).read_text())


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    repo = tmp_path / "repository"
    for name in io.PRODUCER_FILES:
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)

    original = write(tmp_path / "original.json", {"source": "fixed baseline"})
    directory = tmp_path / "baseline"
    equivalent = write(directory / "mechanics-source-equivalence.json", {"used_files": {}})
    admission = write(
        directory / "mechanics-admission.json",
        {"source_refs": {"original": original, "equivalence": equivalent}},
    )
    baseline_outputs = {Path(r["path"]).name: r["sha256"] for r in (equivalent, admission)}
    for name in evidence_source.BASE_SCHEMAS:
        asset = write(directory / f"mechanics-{name}.json", {"source_refs": {}})
        baseline_outputs[Path(asset["path"]).name] = asset["sha256"]
    baseline_receipt = write(
        directory / "receipt.json",
        {
            "schema": "patch-review-assets-receipt/1",
            "exact_patch": "7.42",
            "training_allowed": False,
            "action_review_allowed": False,
            "used_files": {original["path"]: original["sha256"]},
            "output_sha256": baseline_outputs,
        },
    )
    documents = {key: {"registered_source": key} for key in SOURCE_PATHS}
    source_refs = {key: write(repo / name, documents[key]) for key, name in SOURCE_PATHS.items()}
    engineering = write(
        tmp_path / "engineering.json", {"source_refs": {**source_refs, "admission": admission}}
    )
    monkeypatch.setattr(evidence_source, "BASE_RECEIPT_SHA256", baseline_receipt["sha256"])

    rebuilt = {
        "schema": "mechanics-evidence-admission/1",
        "patch": "7.42",
        "formal_use_allowed": False,
        "training_allowed": False,
        "action_review_allowed": False,
        "rows": [
            {
                "review_id": "fact-1",
                "subject": "hero<script>unsafe</script>",
                "mechanism": "channel",
                "basis": "two_ai",
                "user_approved_for_patch": False,
                "engineering_admission": {
                    "conditions": {"requires_shard": True},
                    "unproven_capabilities": ["spell_reflect_interaction"],
                },
            }
        ],
    }
    calls = SimpleNamespace(admission=[], delta=0, before_delta_verify=lambda: None)

    def rebuild(actual_baseline, actual_engineering, actual_documents, *, exact_patch, source_refs):
        calls.admission.append((actual_baseline, actual_engineering, actual_documents, source_refs))
        assert exact_patch == "7.42"
        assert actual_baseline == read(admission)
        assert actual_engineering == read(engineering)
        assert actual_documents == documents
        assert set(source_refs) == set(SOURCE_PATHS) | {
            "baseline_admission",
            "engineering_evidence",
        }
        return copy.deepcopy(rebuilt)

    monkeypatch.setattr(io, "build_evidence_admission", rebuild)
    augmented = tmp_path / "augmented"
    augmented_spec = write(
        augmented / "spec.json",
        {
            "schema": "mechanics-evidence-assets-spec/1",
            "exact_patch": "7.42",
            "baseline_receipt": baseline_receipt,
            "engineering_evidence": engineering,
        },
    )
    augmented_admission = write(augmented / "mechanics-admission.json", rebuilt)
    projection = write(augmented / "mechanics-projection.json", {"conditions_preserved": True})
    augmented_receipt = write(
        augmented / "receipt.json",
        {
            "schema": "mechanics-evidence-assets-receipt/1",
            "exact_patch": "7.42",
            "formal_use_allowed": False,
            "training_allowed": False,
            "action_review_allowed": False,
            "spec": augmented_spec,
            "used_files": {original["path"]: original["sha256"]},
            "output_sha256": {
                Path(r["path"]).name: r["sha256"] for r in (augmented_admission, projection)
            },
        },
    )
    monkeypatch.setattr(io, "BASELINE_RECEIPT_SHA256", augmented_receipt["sha256"])
    scope = write(repo / io.IMPACT_SCOPE_PATH, {"reviewed_scope": "fixture"})
    monkeypatch.setattr(io, "IMPACT_SCOPE_SHA256", scope["sha256"])
    delta_source = write(tmp_path / "delta-source.json", {"fixed": "target source"})
    delta_output = write(tmp_path / "delta.json", {"target_patch": "7.42a"})
    delta_receipt = write(
        tmp_path / "delta-receipt.json",
        {"used_files": {delta_source["path"]: delta_source["sha256"]}},
    )

    def verify_delta(output, receipt, *, target_patch, repository_root):
        assert output == delta_output and receipt == delta_receipt
        assert target_patch == "7.42a" and repository_root == repo
        calls.delta += 1
        if calls.delta % 2 == 0:
            calls.before_delta_verify()
        return read(output)

    def continuity(baseline, delta, *, pins, impact_scope):
        assert baseline == rebuilt
        assert delta == read(delta_output) and impact_scope == read(scope)
        assert isinstance(pins, EvidencePins)
        return {
            "target_patch": "7.42a",
            "formal_use_allowed": False,
            "action_review_allowed": False,
            "training_allowed": False,
            "summary": {"rows": len(baseline["rows"])},
            "rows": [
                {
                    "review_id": row["review_id"],
                    "baseline_row": copy.deepcopy(row),
                    "review_lane": "source_continuity_only",
                    "impact_note_pointers": ["/notes/0"],
                }
                for row in baseline["rows"]
            ],
        }

    monkeypatch.setattr(io, "read_delta", verify_delta)
    monkeypatch.setattr(io, "build_continuity", continuity)
    spec = write(
        tmp_path / "spec.json",
        {
            "schema": "mechanics-patch-continuity-spec/1",
            "baseline_patch": "7.42",
            "target_patch": "7.42a",
            "baseline_receipt": augmented_receipt,
            "delta": {"output": delta_output, "receipt": delta_receipt},
            "impact_scope": scope,
        },
    )
    return SimpleNamespace(
        repo=repo,
        spec=spec,
        output=tmp_path / "output",
        calls=calls,
        original=original,
        equivalent=equivalent,
        source_refs=source_refs,
        baseline_receipt=baseline_receipt,
        engineering=engineering,
        rebuilt=rebuilt,
        augmented_spec=augmented_spec,
        augmented_receipt=augmented_receipt,
        augmented_admission=augmented_admission,
        projection=projection,
        delta_source=delta_source,
        delta_output=delta_output,
        delta_receipt=delta_receipt,
        scope=scope,
    )


def publish(inputs):
    io.publish_continuity(inputs.spec, inputs.output, repository_root=inputs.repo)
    return ref(inputs.output / "continuity.json"), ref(inputs.output / "receipt.json")


def consume(inputs, output, receipt, **kwargs):
    return io.read_continuity(
        output, receipt, repository_root=inputs.repo, target_patch="7.42a", **kwargs
    )


def register_augmented(inputs, monkeypatch, value):
    updated = write(Path(inputs.augmented_receipt["path"]), value)
    monkeypatch.setattr(io, "BASELINE_RECEIPT_SHA256", updated["sha256"])
    spec = read(inputs.spec)
    spec["baseline_receipt"] = updated
    inputs.spec = write(Path(inputs.spec["path"]), spec)


def test_roundtrip_rebuilds_complete_engineering_baseline_and_pins_nested_sources(inputs):
    output, receipt = publish(inputs)
    actual = consume(inputs, output, receipt)
    assert actual["rows"][0]["baseline_row"] == inputs.rebuilt["rows"][0]
    assert len(inputs.calls.admission) == 2 and inputs.calls.delta == 4
    used = read(receipt)["used_files"]
    for source in (
        inputs.spec,
        inputs.original,
        inputs.equivalent,
        inputs.baseline_receipt,
        inputs.engineering,
        inputs.augmented_spec,
        inputs.augmented_receipt,
        inputs.augmented_admission,
        inputs.projection,
        inputs.scope,
        inputs.delta_source,
        inputs.delta_output,
        inputs.delta_receipt,
        *inputs.source_refs.values(),
    ):
        assert used[source["path"]] == source["sha256"]
    for name in io.PRODUCER_FILES:
        assert used[str(inputs.repo / name)] == ref(inputs.repo / name)["sha256"]
    html = (inputs.output / "report.html").read_text()
    assert "<script>unsafe</script>" not in html
    assert "&lt;script&gt;unsafe&lt;/script&gt;" in html


@pytest.mark.parametrize("purpose", ["training", "mechanics_admission", "action_review", ""])
def test_other_capabilities_rejected_before_opening_inputs(tmp_path, purpose):
    with pytest.raises(ValueError, match="cannot admit"):
        io.read_continuity({}, {}, repository_root=tmp_path, target_patch="7.42a", purpose=purpose)


def test_other_patch_rejected_before_opening_inputs(tmp_path):
    with pytest.raises(ValueError, match="Exact target"):
        io.read_continuity({}, {}, repository_root=tmp_path, target_patch="7.42")


@pytest.mark.parametrize(
    "change",
    [
        "omit_source",
        "add_source",
        "formal_use_allowed",
        "action_review_allowed",
        "training_allowed",
        "purpose",
        "extra_field",
        "producer_drift",
    ],
)
def test_receipt_closure_and_capabilities_cannot_be_resigned(inputs, change):
    output, receipt = publish(inputs)
    document = read(receipt)
    if change == "omit_source":
        document["used_files"].pop(inputs.original["path"])
    elif change == "add_source":
        document["used_files"][str(inputs.output / "extra")] = "0" * 64
    elif change == "producer_drift":
        (inputs.repo / io.PRODUCER_FILES[-1]).write_text("changed producer")
    elif change == "purpose":
        document[change] = "training"
    else:
        document[change] = True
    receipt = write(Path(receipt["path"]), document)
    with pytest.raises(ValueError, match="closure mismatch"):
        consume(inputs, output, receipt)


def test_output_cannot_be_modified_by_rehashing_both_output_and_receipt(inputs):
    output, receipt = publish(inputs)
    document = read(output)
    document["rows"][0]["baseline_row"]["engineering_admission"]["conditions"] = {}
    output = write(Path(output["path"]), document)
    value = read(receipt)
    value["output_sha256"]["continuity.json"] = output["sha256"]
    receipt = write(Path(receipt["path"]), value)
    with pytest.raises(ValueError, match="deterministic reconstruction"):
        consume(inputs, output, receipt)


@pytest.mark.parametrize("resign", [False, True])
def test_html_drift_is_rejected_even_with_a_new_receipt(inputs, resign):
    output, receipt = publish(inputs)
    html = inputs.output / "report.html"
    html.write_text("<html>unsupported certification</html>")
    if resign:
        value = read(receipt)
        value["output_sha256"]["report.html"] = ref(html)["sha256"]
        receipt = write(Path(receipt["path"]), value)
    with pytest.raises(ValueError, match="closure mismatch|digest mismatch"):
        consume(inputs, output, receipt)


@pytest.mark.parametrize(
    "source", ["original", "equivalent", "projection", "delta_source", "scope"]
)
def test_source_drift_after_publication_is_rejected(inputs, source):
    output, receipt = publish(inputs)
    Path(getattr(inputs, source)["path"]).write_text("{}")
    with pytest.raises(ValueError, match="digest mismatch"):
        consume(inputs, output, receipt)


@pytest.mark.parametrize("source", ["original", "producer"])
def test_drift_during_final_verification_does_not_publish(inputs, source):
    path = (
        (inputs.repo / io.PRODUCER_FILES[-1])
        if source == "producer"
        else Path(inputs.original["path"])
    )
    inputs.calls.before_delta_verify = lambda: path.write_text("changed during build")
    with pytest.raises(ValueError, match="changed before publication"):
        publish(inputs)
    assert not inputs.output.exists()
    assert not list(inputs.output.parent.glob(".mechanics-continuity-*"))


def test_existing_output_is_preserved_before_inputs_are_read(inputs):
    publish(inputs)
    before = {path.name: path.read_bytes() for path in inputs.output.iterdir()}
    with pytest.raises(ValueError, match="already exists"):
        io.publish_continuity({}, inputs.output, repository_root=inputs.repo)
    assert before == {path.name: path.read_bytes() for path in inputs.output.iterdir()}


def test_atomic_publication_preserves_a_competing_result(inputs, monkeypatch):
    original = io.publish_directory

    def race(staging, destination):
        destination.mkdir()
        (destination / "competing-result").write_text("preserve")
        return original(staging, destination)

    monkeypatch.setattr(io, "publish_directory", race)
    with pytest.raises(FileExistsError):
        publish(inputs)
    assert [path.name for path in inputs.output.iterdir()] == ["competing-result"]
    assert (inputs.output / "competing-result").read_text() == "preserve"
    assert not list(inputs.output.parent.glob(".mechanics-continuity-*"))


@pytest.mark.parametrize("change", ["target_patch", "baseline_patch", "extra_field", "delta_shape"])
def test_specification_rejects_wrong_version_or_open_shape(inputs, change):
    value = read(inputs.spec)
    if change == "delta_shape":
        value["delta"]["extra"] = inputs.scope
    else:
        value[change] = "7.41f"
    inputs.spec = write(Path(inputs.spec["path"]), value)
    with pytest.raises(ValueError, match="Explicit 7.42 to 7.42a"):
        publish(inputs)
    assert not inputs.calls.admission and not inputs.output.exists()


def test_changed_spec_is_rejected_before_reconstruction(inputs):
    Path(inputs.spec["path"]).write_text("{}")
    with pytest.raises(ValueError, match="digest mismatch"):
        publish(inputs)
    assert not inputs.calls.admission and not inputs.output.exists()


@pytest.mark.parametrize("raw", ['{"schema":"first","schema":"second"}', '{"value":NaN}'])
def test_strict_json_rejects_duplicate_keys_and_nonfinite_values(inputs, raw):
    path = Path(inputs.spec["path"])
    path.write_text(raw)
    inputs.spec = ref(path)
    with pytest.raises(ValueError, match="Duplicate evidence|Non-finite evidence"):
        publish(inputs)
    assert not inputs.calls.admission and not inputs.output.exists()


def test_reader_rejects_a_nonobject_receipt_before_reconstruction(inputs):
    receipt = write(inputs.output.parent / "invalid-receipt.json", [])
    with pytest.raises(ValueError, match="Invalid continuity receipt"):
        consume(inputs, {}, receipt)
    assert not inputs.calls.admission


def test_reader_rejects_symlink_substitution_even_with_the_correct_digest(inputs):
    output, receipt = publish(inputs)
    alternate = inputs.output.parent / "linked-continuity.json"
    alternate.symlink_to(output["path"])
    # Put the companion report in the expected directory, so the reference itself
    # is the reason for rejection rather than a missing HTML file.
    (alternate.parent / "report.html").write_bytes((inputs.output / "report.html").read_bytes())
    output = {**output, "path": str(alternate)}
    with pytest.raises(ValueError, match="without symbolic links"):
        consume(inputs, output, receipt)


def test_broken_existing_output_symlink_is_never_replaced(inputs):
    inputs.output.symlink_to(inputs.output.parent / "missing-directory")
    with pytest.raises(ValueError, match="already exists"):
        io.publish_continuity({}, inputs.output, repository_root=inputs.repo)
    assert inputs.output.is_symlink()
    assert inputs.output.readlink() == inputs.output.parent / "missing-directory"


def test_unregistered_baseline_hash_rejected_before_opening_its_path(inputs):
    value = read(inputs.spec)
    value["baseline_receipt"] = {"path": str(inputs.repo / "absent.json"), "sha256": "0" * 64}
    inputs.spec = write(Path(inputs.spec["path"]), value)
    with pytest.raises(ValueError, match="Unregistered augmented mechanics baseline"):
        publish(inputs)
    assert not inputs.calls.admission


@pytest.mark.parametrize("change", ["sha256", "path"])
def test_unregistered_scope_rejected_before_baseline_reconstruction(inputs, change):
    value = read(inputs.spec)
    value["impact_scope"][change] = (
        "0" * 64 if change == "sha256" else str(inputs.repo / "absent.json")
    )
    inputs.spec = write(Path(inputs.spec["path"]), value)
    with pytest.raises(ValueError, match="Unregistered patch impact scope"):
        publish(inputs)
    assert not inputs.calls.admission


@pytest.mark.parametrize(
    "field", ["formal_use_allowed", "action_review_allowed", "training_allowed"]
)
def test_registered_baseline_still_cannot_grant_capabilities(inputs, monkeypatch, field):
    value = read(inputs.augmented_receipt)
    value[field] = True
    register_augmented(inputs, monkeypatch, value)
    with pytest.raises(ValueError, match="Invalid augmented mechanics baseline receipt"):
        publish(inputs)
    assert not inputs.calls.admission


def test_registered_baseline_requires_full_deterministic_engineering_reconstruction(
    inputs, monkeypatch
):
    changed = copy.deepcopy(inputs.rebuilt)
    changed["rows"][0]["engineering_admission"]["unproven_capabilities"] = []
    altered = write(Path(inputs.augmented_admission["path"]), changed)
    value = read(inputs.augmented_receipt)
    value["output_sha256"]["mechanics-admission.json"] = altered["sha256"]
    register_augmented(inputs, monkeypatch, value)
    with pytest.raises(
        ValueError, match="Augmented baseline differs from deterministic reconstruction"
    ):
        publish(inputs)
    assert len(inputs.calls.admission) == 1 and not inputs.output.exists()


def test_registered_baseline_cannot_reference_an_output_outside_its_directory(inputs, monkeypatch):
    value = read(inputs.augmented_receipt)
    value["output_sha256"]["../original.json"] = inputs.original["sha256"]
    register_augmented(inputs, monkeypatch, value)
    with pytest.raises(ValueError, match="Invalid registered baseline output name"):
        publish(inputs)


def test_real_engineering_source_reader_rejects_omitted_registered_proof(inputs, monkeypatch):
    engineering = read(inputs.engineering)
    engineering["source_refs"].pop(next(iter(SOURCE_PATHS)))
    changed_engineering = write(Path(inputs.engineering["path"]), engineering)
    spec = read(inputs.augmented_spec)
    spec["engineering_evidence"] = changed_engineering
    changed_spec = write(Path(inputs.augmented_spec["path"]), spec)
    value = read(inputs.augmented_receipt)
    value["spec"] = changed_spec
    register_augmented(inputs, monkeypatch, value)
    with pytest.raises(ValueError, match="Engineering source inventory differs"):
        publish(inputs)
    assert not inputs.calls.admission
