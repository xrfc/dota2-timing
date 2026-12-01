"""Fixed packet verification with real references and a small reconstructed closure."""

import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from dota_items.data import mechanics_review_packet_io as io
from dota_items.data.patch_asset_evidence import EvidencePins


def ref(path):
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def write(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, ensure_ascii=False) + "\n", encoding="utf-8")
    return ref(path)


def read(reference):
    return json.loads(Path(reference["path"]).read_text(encoding="utf-8"))


def local(reference, root):
    return {**reference, "path": str(Path(reference["path"]).relative_to(root))}


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    repo = tmp_path / "repository"
    assert io.PRODUCER_FILES == (
        "src/dota_items/data/mechanics_review_packet.py",
        "src/dota_items/data/mechanics_review_packet_cases.py",
        "src/dota_items/data/mechanics_review_packet_io.py",
        "src/dota_items/data/mechanics_review_closure.py",
        "src/dota_items/data/mechanics_review_sources.py",
        "scripts/verify_mechanics_review_packet.py",
    )
    producers = [write(repo / name, {"producer": name}) for name in io.PRODUCER_FILES]
    source = write(repo / "knowledge/original.json", {"duration": [4.5, 5, 5.5]})
    note = write(repo / "knowledge/note.json", {"text": "Registered parameter change"})
    upstream_producer = write(repo / "src/upstream.json", {"producer": "continuity"})
    queue = ["prior-1", "prior-2", "current-1", "current-2", "pending-1", "pending-2"]
    original_rows = [
        {"review_id": name, "review_lane": "engineering_review_required"} for name in queue
    ]
    for index, subject, mechanism in ((2, "alpha", "slow"), (3, "beta", "stun")):
        baseline = {
            "review_id": queue[index],
            "subject": subject,
            "mechanism": mechanism,
            "basis": "two_ai",
            "condition": {
                "context": "upgrade",
                "requires_scepter": index == 2,
                "requires_shard": index == 3,
            },
        }
        original_rows[index].update(
            baseline_row=baseline,
            baseline_row_sha256=io.canonical_sha256(baseline),
            blockers=["official_note_scope_requires_review", "raw_record_changed"],
        )
    continuity = write(
        repo / io.CONTINUITY_PATH / "continuity.json",
        {
            "target_patch": "7.42a",
            "rows": original_rows + [{"review_id": "excluded", "review_lane": "excluded"}],
        },
    )
    extra_output = write(repo / io.CONTINUITY_PATH / "extra.json", {"upstream": "output"})
    upstream_receipt = write(
        repo / io.CONTINUITY_PATH / "receipt.json",
        {
            "used_files": {
                source["path"]: source["sha256"],
                upstream_producer["path"]: upstream_producer["sha256"],
            },
            "output_sha256": {
                "continuity.json": continuity["sha256"],
                "extra.json": extra_output["sha256"],
            },
        },
    )
    monkeypatch.setattr(io, "CONTINUITY_SHA256", continuity["sha256"])
    monkeypatch.setattr(io, "CONTINUITY_RECEIPT_SHA256", upstream_receipt["sha256"])
    prior = [
        write(repo / f"knowledge/prior-{i}.json", {"rows": [{"review_id": f"prior-{i}"}]})
        for i in (1, 2)
    ]
    evidence = {
        "schema": "mechanics-review-packet-evidence/1",
        "rows": [
            {"review_id": "current-1", "subject": "alpha", "mechanism": "slow"},
            {"review_id": "current-2", "subject": "beta", "mechanism": "stun"},
        ],
        "parameters": [{"name": "duration", "value": [4.5, 5, 5.5]}],
        "summary": {"rows": 2, "subjects": 2},
        "verification": {"complete_source_objects": 8},
    }
    assessment_rows = []
    for index, row in enumerate(evidence["rows"], 2):
        original = copy.deepcopy(original_rows[index])
        row.update(
            original_continuity_row=original,
            continuity_pointer=f"/rows/{index}",
            original_blockers=original["blockers"],
            condition=original["baseline_row"]["condition"],
        )
        assessment_rows.append(
            {
                "review_id": row["review_id"],
                "subject": row["subject"],
                "mechanism": row["mechanism"],
                "baseline_row_sha256": original["baseline_row_sha256"],
                "continuity_pointer": row["continuity_pointer"],
                "original_blockers": row["original_blockers"],
                "original_condition": row["condition"],
                "historical_basis": original["baseline_row"]["basis"],
                "target_user_approval": False,
            }
        )
    packet = write(
        repo / io.PACKET_PATH,
        {
            "schema": "mechanics-review-packet/1",
            "baseline_patch": "7.42",
            "target_patch": "7.42a",
            "purpose": io.PURPOSE,
            "evidence": evidence,
            "assessments": {
                "target_user_approval": False,
                "subjects": [{"subject": "alpha"}, {"subject": "beta"}],
                "rows": assessment_rows,
            },
            "previous_coverage": [
                {"report": local(reference, repo), "review_ids": [f"prior-{i}"]}
                for i, reference in enumerate(prior, 1)
            ],
        },
    )
    monkeypatch.setattr(io, "PACKET_SHA256", packet["sha256"])
    calls = SimpleNamespace(read=0, build=0, batch="batch3")

    def continuity_reader(output, receipt, *, repository_root, target_patch):
        assert output == continuity and receipt == upstream_receipt
        assert repository_root == repo and target_patch == "7.42a"
        calls.read += 1
        return read(continuity)

    def builder(actual, *, pins, repository_root, batch):
        assert actual == read(continuity) and repository_root == repo
        assert batch == calls.batch
        assert isinstance(pins, EvidencePins)
        assert pins.read(note) == {"text": "Registered parameter change"}
        calls.build += 1
        return copy.deepcopy(evidence)

    monkeypatch.setattr(io, "read_continuity", continuity_reader)
    monkeypatch.setattr(io, "build_review_packet_evidence", builder)
    return SimpleNamespace(
        repo=repo,
        packet=packet,
        continuity=continuity,
        upstream_receipt=upstream_receipt,
        extra_output=extra_output,
        source=source,
        note=note,
        upstream_producer=upstream_producer,
        producers=producers,
        prior=prior,
        evidence=evidence,
        calls=calls,
    )


def verify(inputs, reference=None, **kwargs):
    return io.verify_review_packet(
        reference or inputs.packet, repository_root=inputs.repo, **kwargs
    )


def register(inputs, monkeypatch, document):
    """Exercise content checks independently of the fixed packet digest boundary."""
    inputs.packet = write(Path(inputs.packet["path"]), document)
    if inputs.calls.batch in io.COMPLETION_PACKETS:
        registry = copy.deepcopy(io.COMPLETION_PACKETS)
        registry[inputs.calls.batch] = local(inputs.packet, inputs.repo)
        monkeypatch.setattr(io, "COMPLETION_PACKETS", registry)
    else:
        name = "PACKET_SHA256" if inputs.calls.batch == "batch3" else "BATCH4_PACKET_SHA256"
        monkeypatch.setattr(io, name, inputs.packet["sha256"])


def test_complete_verification_rebuilds_evidence_and_exact_inventory(inputs):
    before = {str(p): p.read_bytes() for p in inputs.repo.rglob("*") if p.is_file()}
    result = verify(inputs)
    assert result["status"] == "passed"
    assert result["packet"] == inputs.packet
    assert result["summary"] == inputs.evidence["summary"]
    assert result["verification"] == inputs.evidence["verification"]
    assert result["coverage"] == {
        "previous": 2,
        "current": 2,
        "union": 4,
        "unreviewed": 2,
        "effective_queue_unchanged": 6,
    }
    expected = [
        inputs.packet,
        inputs.continuity,
        inputs.upstream_receipt,
        inputs.extra_output,
        inputs.source,
        inputs.note,
        inputs.upstream_producer,
        *inputs.producers,
        *inputs.prior,
    ]
    assert result["used_files"] == {r["path"]: r["sha256"] for r in expected}
    for flag in (
        "formal_use_allowed",
        "action_review_allowed",
        "training_allowed",
        "scoring_allowed",
        "patch_admission_allowed",
        "target_user_approval",
    ):
        assert result[flag] is False
    assert inputs.calls.read == inputs.calls.build == 1
    assert before == {str(p): p.read_bytes() for p in inputs.repo.rglob("*") if p.is_file()}


@pytest.mark.parametrize("change", ["evidence", "assessment", "coverage", "extra_key"])
def test_resigning_packet_does_not_replace_registered_review(inputs, change):
    packet = read(inputs.packet)
    if change == "evidence":
        packet["evidence"]["parameters"][0]["value"] = [99]
    elif change == "assessment":
        packet["assessments"]["rows"][0]["target_user_approval"] = True
    elif change == "coverage":
        packet["previous_coverage"] = []
    else:
        packet["formal_use_allowed"] = True
    resigned = write(Path(inputs.packet["path"]), packet)
    with pytest.raises(ValueError, match="Unregistered"):
        verify(inputs, resigned)
    assert inputs.calls.read == inputs.calls.build == 0


def test_registered_reference_still_checks_actual_packet_bytes(inputs):
    Path(inputs.packet["path"]).write_text('{"replacement": true}\n')
    with pytest.raises(ValueError, match="digest mismatch"):
        verify(inputs)
    assert inputs.calls.read == inputs.calls.build == 0


@pytest.mark.parametrize("field,value", [("target_patch", "7.42"), ("purpose", "training")])
def test_registered_packet_must_preserve_its_patch_and_purpose(inputs, monkeypatch, field, value):
    packet = read(inputs.packet)
    packet[field] = value
    register(inputs, monkeypatch, packet)
    with pytest.raises(ValueError, match="Invalid registered review packet"):
        verify(inputs)
    assert inputs.calls.read == inputs.calls.build == 0


@pytest.mark.parametrize("change", ["missing_row", "extra_row", "parameter", "summary"])
def test_registered_packet_evidence_must_equal_full_reconstruction(inputs, monkeypatch, change):
    packet = read(inputs.packet)
    evidence = packet["evidence"]
    if change == "missing_row":
        evidence["rows"].pop()
    elif change == "extra_row":
        evidence["rows"].append({"review_id": "invented"})
    elif change == "parameter":
        evidence["parameters"][0]["value"] = [99]
    else:
        evidence["summary"]["rows"] = 999
    register(inputs, monkeypatch, packet)
    with pytest.raises(ValueError, match="deterministic source reconstruction"):
        verify(inputs)


@pytest.mark.parametrize(
    "change",
    ["duplicate_row", "subject", "mechanism", "row_approval", "approval", "subjects"],
)
def test_assessments_preserve_exact_row_identity_and_closed_approval(inputs, monkeypatch, change):
    packet = read(inputs.packet)
    assessments = packet["assessments"]
    if change == "duplicate_row":
        assessments["rows"][1] = copy.deepcopy(assessments["rows"][0])
    elif change in {"subject", "mechanism"}:
        assessments["rows"][0][change] = "different"
    elif change == "row_approval":
        assessments["rows"][0]["target_user_approval"] = True
    elif change == "approval":
        assessments["target_user_approval"] = True
    else:
        assessments["subjects"][1] = {"subject": "alpha"}
    register(inputs, monkeypatch, packet)
    with pytest.raises(ValueError, match="Assessments|subject inventory"):
        verify(inputs)


@pytest.mark.parametrize(
    "field,value",
    [
        ("baseline_row_sha256", "0" * 64),
        ("continuity_pointer", "/rows/3"),
        ("original_blockers", []),
        (
            "original_condition",
            {"context": "base", "requires_scepter": False, "requires_shard": False},
        ),
        ("historical_basis", "user:invented-approval"),
    ],
)
def test_assessment_cannot_rewrite_original_basis_or_upgrade_conditions(
    inputs, monkeypatch, field, value
):
    packet = read(inputs.packet)
    packet["assessments"]["rows"][0][field] = value
    register(inputs, monkeypatch, packet)
    with pytest.raises(ValueError, match="Assessment changes original evidence"):
        verify(inputs)


@pytest.mark.parametrize(
    "change", ["duplicate_report_row", "declared_ids", "overlap_prior", "overlap_current", "fake"]
)
def test_prior_batches_cannot_duplicate_or_invent_original_queue_rows(inputs, monkeypatch, change):
    packet = read(inputs.packet)
    coverage = packet["previous_coverage"]
    if change == "declared_ids":
        coverage[0]["review_ids"] = ["not-in-report"]
    elif change == "overlap_prior":
        coverage[1] = copy.deepcopy(coverage[0])
    else:
        ids = {
            "duplicate_report_row": ["prior-1", "prior-1"],
            "overlap_current": ["current-1"],
            "fake": ["excluded"],
        }[change]
        altered = write(Path(inputs.prior[0]["path"]), {"rows": [{"review_id": i} for i in ids]})
        coverage[0] = {"report": local(altered, inputs.repo), "review_ids": sorted(ids)}
    register(inputs, monkeypatch, packet)
    with pytest.raises(ValueError, match="Prior coverage|Overlapping|outside original"):
        verify(inputs)


@pytest.mark.parametrize(
    "which",
    ["source", "note", "continuity", "upstream_receipt", "extra_output", "upstream_producer"],
)
def test_original_pinned_sources_and_upstream_producer_cannot_drift(inputs, which):
    Path(getattr(inputs, which)["path"]).write_text('{"changed": true}\n')
    with pytest.raises(ValueError, match="digest mismatch"):
        verify(inputs)


@pytest.mark.parametrize("stage", ["read_continuity", "build_review_packet_evidence"])
@pytest.mark.parametrize("which", ["source", "producer"])
def test_source_and_producer_are_pinned_before_reconstruction(inputs, monkeypatch, stage, which):
    original = getattr(io, stage)

    def mutate(*args, **kwargs):
        result = original(*args, **kwargs)
        reference = inputs.source if which == "source" else inputs.producers[0]
        Path(reference["path"]).write_text("changed during verification")
        return result

    monkeypatch.setattr(io, stage, mutate)
    with pytest.raises(ValueError, match="digest mismatch|changed before publication"):
        verify(inputs)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"target_patch": "7.42"},
        {"purpose": "training"},
        {"purpose": "action_review"},
        {"purpose": "parameter_admission"},
        {"purpose": ""},
    ],
)
def test_wrong_patch_or_purpose_rejected_before_input_access(tmp_path, kwargs):
    with pytest.raises(ValueError, match="cannot admit"):
        io.verify_review_packet({}, repository_root=tmp_path, **kwargs)


@pytest.mark.parametrize("change", ["relative", "alias", "copy", "directory", "symlink"])
def test_packet_requires_registered_canonical_regular_path(inputs, change):
    reference = dict(inputs.packet)
    original = Path(reference["path"])
    if change == "relative":
        reference["path"] = str(original.relative_to(inputs.repo))
    elif change == "alias":
        reference["path"] = str(original.parent / ".." / original.parent.name / original.name)
    elif change == "copy":
        reference = write(inputs.repo / "other-packet.json", read(reference))
    elif change == "directory":
        original.unlink()
        original.mkdir()
    else:
        saved = inputs.repo / "saved-packet.json"
        saved.write_bytes(original.read_bytes())
        original.unlink()
        original.symlink_to(saved)
    with pytest.raises(ValueError, match="Unregistered|regular canonical"):
        verify(inputs, reference)


@pytest.mark.parametrize("change", ["absolute", "traversal", "symlink"])
def test_prior_report_reference_cannot_escape_canonical_repository(inputs, monkeypatch, change):
    packet = read(inputs.packet)
    report = packet["previous_coverage"][0]["report"]
    original = Path(inputs.prior[0]["path"])
    if change == "absolute":
        report["path"] = str(original)
    elif change == "traversal":
        report["path"] = "knowledge/../knowledge/prior-1.json"
    else:
        alias = inputs.repo / "knowledge/prior-alias.json"
        alias.symlink_to(original)
        report["path"] = str(alias.relative_to(inputs.repo))
    register(inputs, monkeypatch, packet)
    with pytest.raises(ValueError, match="relative|canonical"):
        verify(inputs)


def cli_module(inputs, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "scripts/verify_mechanics_review_packet.py"
    spec = importlib.util.spec_from_file_location("test_review_packet_cli", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "__file__", str(inputs.repo / "scripts" / path.name))
    monkeypatch.chdir(inputs.repo)
    return module


def test_cli_verifies_explicit_packet_digest_and_prints_closed_result(inputs, monkeypatch, capsys):
    module = cli_module(inputs, monkeypatch)
    monkeypatch.setattr(
        sys,
        "argv",
        ["verify", "--packet", io.PACKET_PATH, "--packet-sha256", inputs.packet["sha256"]],
    )
    module.main()
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "passed" and result["packet"] == inputs.packet
    assert result["coverage"]["unreviewed"] == 2
    assert result["formal_use_allowed"] is False


def test_cli_requires_explicit_packet_hash(inputs, monkeypatch, capsys):
    module = cli_module(inputs, monkeypatch)
    monkeypatch.setattr(sys, "argv", ["verify", "--packet", io.PACKET_PATH])
    with pytest.raises(SystemExit) as error:
        module.main()
    assert error.value.code == 2
    assert "--packet-sha256" in capsys.readouterr().err
    assert inputs.calls.read == inputs.calls.build == 0


@pytest.fixture
def fourth_batch(inputs, monkeypatch):
    packet = read(inputs.packet)
    prior_packet = write(
        inputs.repo / io.PACKET_PATH,
        {
            "schema": "mechanics-review-packet/1",
            "evidence": {"rows": [{"review_id": "prior-2"}]},
        },
    )
    monkeypatch.setattr(io, "PACKET_SHA256", prior_packet["sha256"])
    packet["previous_coverage"][1] = {
        "report": local(prior_packet, inputs.repo),
        "review_ids": ["prior-2"],
    }
    inputs.packet = write(inputs.repo / io.BATCH4_PACKET_PATH, packet)
    monkeypatch.setattr(io, "BATCH4_PACKET_SHA256", inputs.packet["sha256"])
    inputs.calls.batch = "batch4"
    inputs.prior[1] = prior_packet
    return inputs


def test_fourth_batch_uses_registered_case_set_and_nested_prior_rows(fourth_batch):
    result = verify(fourth_batch)
    assert result["coverage"] == {
        "previous": 2,
        "current": 2,
        "union": 4,
        "unreviewed": 2,
        "effective_queue_unchanged": 6,
    }
    assert result["used_files"][fourth_batch.prior[1]["path"]] == io.PACKET_SHA256
    assert fourth_batch.calls.read == fourth_batch.calls.build == 1


@pytest.mark.parametrize("swap", ["path", "digest"])
def test_registered_batches_reject_cross_paired_identity_before_reads(fourth_batch, swap):
    reference = dict(fourth_batch.packet)
    if swap == "path":
        reference["path"] = str(fourth_batch.repo / io.PACKET_PATH)
    else:
        reference["sha256"] = io.PACKET_SHA256
    with pytest.raises(ValueError, match="Unregistered review packet"):
        verify(fourth_batch, reference)
    assert fourth_batch.calls.read == fourth_batch.calls.build == 0


def test_packet_subjects_do_not_select_internal_batch(fourth_batch, monkeypatch):
    packet = read(fourth_batch.packet)
    packet["evidence"]["rows"][0]["subject"] = "juggernaut_bladeform"
    register(fourth_batch, monkeypatch, packet)
    with pytest.raises(ValueError, match="deterministic source reconstruction"):
        verify(fourth_batch)
    assert fourth_batch.calls.build == 1  # Fixture builder also asserts batch4.


@pytest.mark.parametrize(
    "change", ["copy", "top_rows", "wrong_schema", "missing_rows", "duplicate", "overlap"]
)
def test_nested_prior_packet_cannot_redirect_or_inflate_coverage(fourth_batch, monkeypatch, change):
    packet = read(fourth_batch.packet)
    prior = read(fourth_batch.prior[1])
    path = Path(fourth_batch.prior[1]["path"])
    if change == "copy":
        path = fourth_batch.repo / "knowledge/copy-prior.json"
    elif change == "top_rows":
        prior["rows"] = [{"review_id": "pending-1"}]
    elif change == "wrong_schema":
        prior["schema"] = "different-format"
    elif change == "missing_rows":
        prior["evidence"].pop("rows")
    elif change == "duplicate":
        prior["evidence"]["rows"].append({"review_id": "prior-2"})
    else:
        prior["evidence"]["rows"] = [{"review_id": "current-1"}]
        packet["previous_coverage"][1]["review_ids"] = ["current-1"]
    reference = write(path, prior)
    if change != "copy":
        monkeypatch.setattr(io, "PACKET_SHA256", reference["sha256"])
    packet["previous_coverage"][1]["report"] = local(reference, fourth_batch.repo)
    register(fourth_batch, monkeypatch, packet)
    with pytest.raises(ValueError, match="prior coverage|Prior coverage|Overlapping"):
        verify(fourth_batch)


def test_nested_prior_packet_bytes_are_pinned(fourth_batch):
    Path(fourth_batch.prior[1]["path"]).write_text('{"changed": true}\n')
    with pytest.raises(ValueError, match="digest mismatch"):
        verify(fourth_batch)


def test_fourth_batch_cli_uses_same_explicit_interface(fourth_batch, monkeypatch, capsys):
    module = cli_module(fourth_batch, monkeypatch)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "verify",
            "--packet",
            io.BATCH4_PACKET_PATH,
            "--packet-sha256",
            fourth_batch.packet["sha256"],
        ],
    )
    module.main()
    result = json.loads(capsys.readouterr().out)
    assert result["packet"] == fourth_batch.packet
    assert result["coverage"]["unreviewed"] == 2
    assert result["target_user_approval"] is False


@pytest.fixture
def completion_inputs(inputs, monkeypatch):
    packet = read(inputs.packet)
    inputs.calls.batch = "batch5"
    selection = {
        "previous_coverage": copy.deepcopy(packet["previous_coverage"]),
        "batches": {
            "batch5": {"review_ids": ["current-1", "current-2"]},
            "batch6": {"review_ids": ["pending-1"]},
            "batch7": {"review_ids": ["pending-2"]},
        },
    }
    selection_ref = write(inputs.repo / io.SELECTION_PATH, selection)
    monkeypatch.setattr(io, "SELECTION_SHA256", selection_ref["sha256"])
    originals = {r["review_id"]: r["original_continuity_row"] for r in inputs.evidence["rows"]}
    for row in packet["assessments"]["rows"]:
        original = originals[row["review_id"]]
        baseline = original["baseline_row"]
        row.update(
            original_quotes=baseline.get("quotes"),
            original_condition_notes=baseline.get("condition_notes"),
            applied_user_decision=baseline.get("applied_user_decision"),
            baseline_user_approved_for_patch=baseline.get("user_approved_for_patch"),
            original_continuity_row=copy.deepcopy(original),
            outcome="scope_context_retained",
            assessment_zh="保留原条件及来源范围，未认证运行时。",
        )
    path = inputs.repo / io.COMPLETION_PACKETS["batch5"]["path"]
    inputs.packet = write(path, packet)
    register(inputs, monkeypatch, packet)
    original_builder = io.build_review_packet_evidence

    def closure_builder(actual, actual_selection, *, batch, pins, repository_root):
        assert actual_selection == read(selection_ref)
        return original_builder(actual, batch=batch, pins=pins, repository_root=repository_root)

    monkeypatch.setattr(io, "build_review_closure_evidence", closure_builder)
    inputs.selection = selection_ref
    return inputs


def test_completion_uses_pinned_selection_and_closed_manual_result(completion_inputs):
    result = verify(completion_inputs)
    assert result["used_files"][completion_inputs.selection["path"]] == io.SELECTION_SHA256
    assert result["coverage"]["current"] == 2
    assert result["formal_use_allowed"] is False
    assert completion_inputs.calls.build == 1


def test_completion_selection_tamper_rejected_before_reconstruction(completion_inputs):
    Path(completion_inputs.selection["path"]).write_text('{"batches":{}}')
    with pytest.raises(ValueError, match="digest mismatch"):
        verify(completion_inputs)
    assert completion_inputs.calls.build == 0


def test_completion_cannot_omit_a_prior_batch_even_with_registered_packet(
    completion_inputs, monkeypatch
):
    packet = read(completion_inputs.packet)
    packet["previous_coverage"].pop()
    register(completion_inputs, monkeypatch, packet)
    with pytest.raises(ValueError, match="every earlier review batch"):
        verify(completion_inputs)


@pytest.mark.parametrize(
    "field,value",
    [
        ("original_quotes", ["new quote"]),
        ("original_condition_notes", ["new condition"]),
        ("applied_user_decision", "invented user approval"),
        ("baseline_user_approved_for_patch", True),
        ("original_continuity_row", {}),
        ("outcome", "automatic_admission"),
        ("assessment_zh", "   "),
        ("training_allowed", True),
        ("semantic_nonimpact_certified", True),
    ],
)
def test_completion_manual_fields_and_capabilities_are_checked(
    completion_inputs, monkeypatch, field, value
):
    packet = read(completion_inputs.packet)
    packet["assessments"]["rows"][0][field] = value
    register(completion_inputs, monkeypatch, packet)
    with pytest.raises(ValueError, match="Completion assessment|completion assessment"):
        verify(completion_inputs)


@pytest.mark.parametrize(
    "current,source", [("batch5", "batch5"), ("batch5", "batch6"), ("batch6", "batch7")]
)
def test_prior_packet_cannot_be_self_or_future(tmp_path, current, source):
    registration = io.COMPLETION_PACKETS[source]
    reference = {"path": str(tmp_path / registration["path"]), "sha256": registration["sha256"]}
    document = {"schema": "mechanics-review-packet/1", "evidence": {"rows": [{"review_id": "x"}]}}
    with pytest.raises(ValueError, match="Unregistered prior coverage"):
        io._prior_rows(document, reference, tmp_path, current)


@pytest.mark.parametrize(
    "current,source", [("batch5", "batch4"), ("batch6", "batch5"), ("batch7", "batch6")]
)
def test_prior_packet_reads_only_its_own_rows_not_recursive_coverage(tmp_path, current, source):
    reference = next(ref for ref, batch in io._registrations(tmp_path) if batch == source)
    document = {
        "schema": "mechanics-review-packet/1",
        "evidence": {"rows": [{"review_id": "x"}]},
        "previous_coverage": [{"review_ids": ["already-counted"]}],
        "assessments": {"rows": [{"review_id": "not-the-evidence-row"}]},
    }
    assert io._prior_rows(document, reference, tmp_path, current) == [{"review_id": "x"}]


def test_completion_selection_is_pinned_before_builder(completion_inputs, monkeypatch):
    original = io.build_review_closure_evidence

    def drift(*args, **kwargs):
        result = original(*args, **kwargs)
        Path(completion_inputs.selection["path"]).write_text('{"changed":true}')
        return result

    monkeypatch.setattr(io, "build_review_closure_evidence", drift)
    with pytest.raises(ValueError, match="changed before publication"):
        verify(completion_inputs)


@pytest.mark.parametrize("field", ["used_source_files", "reviewed_source_inventory"])
def test_declared_manual_sources_are_pinned(completion_inputs, monkeypatch, field):
    reference = write(completion_inputs.repo / "historical-ruling.json", {"old_ruling": True})
    packet = read(completion_inputs.packet)
    packet["assessments"][field] = (
        {reference["path"]: reference["sha256"]} if field == "used_source_files" else [reference]
    )
    register(completion_inputs, monkeypatch, packet)
    result = verify(completion_inputs)
    assert result["used_files"][reference["path"]] == reference["sha256"]
    assert result["target_user_approval"] is False


@pytest.mark.parametrize("field", ["used_source_files", "reviewed_source_inventory"])
def test_declared_manual_source_drift_is_rejected(completion_inputs, monkeypatch, field):
    reference = write(completion_inputs.repo / "historical-ruling.json", {"old_ruling": True})
    packet = read(completion_inputs.packet)
    packet["assessments"][field] = (
        {reference["path"]: reference["sha256"]} if field == "used_source_files" else [reference]
    )
    register(completion_inputs, monkeypatch, packet)
    Path(reference["path"]).write_text('{"new_approval":true}')
    with pytest.raises(ValueError, match="digest mismatch"):
        verify(completion_inputs)


@pytest.mark.parametrize(
    "shape", ["outside", "invalid_inventory", "invalid_ref", "conflicting_ref"]
)
def test_manual_source_inventory_cannot_escape_or_change_identity(
    completion_inputs, monkeypatch, shape
):
    packet = read(completion_inputs.packet)
    reference = write(completion_inputs.repo / "historical-ruling.json", {"old_ruling": True})
    values = [reference]
    if shape == "outside":
        values = [write(completion_inputs.repo.parent / "outside.json", {"old": True})]
    elif shape == "invalid_inventory":
        values = "ignore-sources"
    elif shape == "invalid_ref":
        values = [{**reference, "allow_drift": True}]
    else:
        values.append({**reference, "sha256": "0" * 64})
    packet["assessments"]["reviewed_source_inventory"] = values
    register(completion_inputs, monkeypatch, packet)
    with pytest.raises(ValueError):
        verify(completion_inputs)
