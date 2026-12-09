"""Exercise interrupted publication and accounting using only temporary study authorities."""

from pathlib import Path

import pytest
from test_review_study_processing import registered, worker

from dota_items.contracts.review_study import LIMITS
from dota_items.contracts.review_study_versions import candidate_spec
from dota_items.data import review_study_registry as registry_io
from dota_items.data.review_q17_ledger import FitLedger
from dota_items.data.review_study_artifacts import reference
from dota_items.data.review_study_registry import (
    atomic,
    load,
    read_registry,
    reserve,
    save_registry,
    study_lock,
)
from dota_items.workflow import review_study_recovery as recovery
from dota_items.workflow.review_q17 import run_step


class Crash(BaseException):
    """Abrupt termination outside ordinary worker-error handling."""


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(registry_io, "AUTHORIZATION_ANCHOR", tmp_path / "authority.json")
    # These crash tests isolate attempt publication. AD5 tests exercise the real preflight.
    monkeypatch.setattr(recovery, "preflight", lambda compat: None)
    root = registered(tmp_path)
    registry = read_registry(root)
    registry["snapshot"] = reference(root / "protocol.json")
    item = next(iter(registry["matches"].values()))
    item.update(metadata=registry["snapshot"], demo=registry["snapshot"])
    registry["counters"]["metadata_requests"] = LIMITS["metadata_requests"]
    reserve(root, registry, "download_attempts")
    return root


def only_item(root):
    return next(iter(read_registry(root)["matches"].values()))


def forbid(*args, **kwargs):
    pytest.fail("Recovery dispatched new work")


def completed_worker(root, mid, attempt, **kwargs):
    worker(root, mid, attempt, **kwargs)
    registry = read_registry(root)
    item = registry["matches"][str(mid)]
    manifest = load(attempt / "manifest.json")
    manifest.update(
        schema="review-study-preparation/1",
        partition="development",
        demo=item["demo"],
        metadata=item["metadata"],
        patch_snapshot=registry["snapshot"],
        capture_origin=item.get("reuse_capture"),
        recapture_origin=item.get("recapture_origin"),
    )
    atomic(attempt / "manifest.json", manifest)


@pytest.mark.parametrize(
    "boundary,expected",
    [
        ("before_registration", "downloaded"),
        ("after_registration", "parse_failed"),
        ("partial_capture", "parse_failed"),
        ("complete_manifest", "prepared"),
        ("before_terminal_commit", "prepared"),
        ("after_terminal_commit", "prepared"),
    ],
)
def test_crash_reopen_twice_keeps_attempt_budget_and_history(root, monkeypatch, boundary, expected):
    counters = read_registry(root)["counters"]

    def save(directory, registry):
        state = next(iter(registry["matches"].values()))["status"]
        marker = "registration" if state == "processing" else "terminal_commit"
        if boundary == "before_" + marker:
            raise Crash
        save_registry(directory, registry)
        if boundary == "after_" + marker:
            raise Crash

    def dispatch(directory, mid, attempt, **kwargs):
        if boundary == "partial_capture":
            (attempt / "frames.jsonl.gz").write_bytes(b"partial")
            raise Crash
        completed_worker(directory, mid, attempt)
        if boundary == "complete_manifest":
            raise Crash

    monkeypatch.setattr(recovery, "save_registry", save)
    monkeypatch.setattr(recovery, "_run_worker", dispatch)
    with pytest.raises(Crash):
        recovery.prepare_development(root)
    monkeypatch.setattr(recovery, "save_registry", save_registry)
    monkeypatch.setattr(recovery, "_run_worker", forbid)
    if only_item(root)["status"] == "processing":
        with pytest.raises(ValueError, match="Run recover"):
            recovery.prepare_development(root, retry_failed=True)

    recovery.recover_development(root)
    contents = (root / "registry.json").read_bytes()
    assert recovery.recover_development(root)["recovered"] == {}
    assert (root / "registry.json").read_bytes() == contents
    item = only_item(root)
    assert item["status"] == expected
    assert read_registry(root)["counters"] == counters
    assert read_registry(root)["evaluation_state"] == "sealed"
    with pytest.raises(ValueError, match="exhausted"):
        reserve(root, read_registry(root), "metadata_requests")
    (attempt,) = (root / "prepared").glob("*/*")
    if expected == "downloaded":
        assert "processing_attempt" not in item and "preparation_history" not in item
    else:
        (outcome,) = item["preparation_history"]
        assert item["processing_attempt"] == outcome["attempt"] == str(attempt)
        assert outcome["status"] == expected
        if expected == "prepared":
            assert outcome["parsed"] == item["parsed"] == reference(attempt / "manifest.json")
        if boundary == "partial_capture":
            assert (attempt / "frames.jsonl.gz").read_bytes() == b"partial"


def orphan(root, monkeypatch):
    def interrupted(*args, **kwargs):
        completed_worker(*args, **kwargs)
        raise Crash

    monkeypatch.setattr(recovery, "_run_worker", interrupted)
    with pytest.raises(Crash):
        recovery.prepare_development(root)
    return Path(only_item(root)["processing_attempt"])


@pytest.mark.parametrize(
    "field",
    [
        "match_id",
        "partition",
        "protocol_sha256",
        "metadata",
        "capture_origin",
        "frames",
        "capture",
        "prepared",
        "path",
    ],
)
def test_damaged_or_cross_match_evidence_cannot_advance(root, monkeypatch, field):
    attempt = orphan(root, monkeypatch)
    path = attempt / "manifest.json"
    receipt = load(path)
    if field in ("frames", "capture", "prepared"):
        Path(receipt[field]["path"]).write_bytes(b"changed after publication")
    elif field == "path":
        receipt["prepared"] = receipt["capture"]
    else:
        receipt[field] = "different"
    atomic(path, receipt)
    before = (root / "registry.json").read_bytes()
    with pytest.raises(ValueError):
        recovery.recover_development(root)
    assert (root / "registry.json").read_bytes() == before


def test_missing_or_held_lock_and_symlink_are_never_taken_over(root, monkeypatch):
    attempt = orphan(root, monkeypatch)
    with study_lock(attempt / "worker-lock"), pytest.raises(ValueError, match="already"):
        recovery.recover_development(root)
    lock = attempt / "worker-lock" / ".study.lock"
    lock.rename(lock.with_suffix(".original"))
    with pytest.raises(ValueError, match="worker termination"):
        recovery.recover_development(root)
    lock.symlink_to(lock.with_suffix(".original"))
    with pytest.raises(ValueError, match="worker termination"):
        recovery.recover_development(root)
    assert only_item(root)["status"] == "processing"


@pytest.mark.parametrize("state", ["started", "failed", "completed"])
def test_consumed_evaluation_never_restores_an_attempt(root, monkeypatch, state):
    orphan(root, monkeypatch)
    registry = read_registry(root)
    registry.update(
        evaluation_state=state,
        evaluation_token={"token": "spent"},
        evaluation_scoring_state="started",
    )
    save_registry(root, registry)
    before = (root / "registry.json").read_bytes()
    monkeypatch.setattr(recovery, "_manifest_result", forbid)
    for command in (recovery.recover_development, recovery.prepare_development):
        with pytest.raises(ValueError, match="consumption"):
            command(root)
    assert (root / "registry.json").read_bytes() == before


def test_failed_preparation_only_retried_explicitly_keeps_old_attempt(root, monkeypatch):
    monkeypatch.setattr(recovery, "_run_worker", lambda *a, **kw: None)
    assert recovery.prepare_development(root)["counts"] == {"parse_failed": 1}
    old = only_item(root)["processing_attempt"]
    monkeypatch.setattr(recovery, "_run_worker", forbid)
    assert recovery.prepare_development(root)["counts"] == {"parse_failed": 1}
    monkeypatch.setattr(recovery, "_run_worker", completed_worker)
    assert recovery.prepare_development(root, retry_failed=True)["counts"] == {"prepared": 1}
    item = only_item(root)
    assert [r["status"] for r in item["preparation_history"]] == ["parse_failed", "prepared"]
    assert item["processing_attempt"] != old and Path(old).is_dir()
    assert "preparation_error" not in item
    monkeypatch.setattr(recovery, "_run_worker", forbid)
    assert recovery.prepare_development(root)["counts"] == {"prepared": 1}


def test_legacy_reprojection_and_recapture_keep_their_bound_sources(root, monkeypatch):
    monkeypatch.setattr(recovery, "_run_worker", completed_worker)
    recovery.prepare_development(root)
    for revision in ("reuse_capture", "recapture_origin"):
        registry = read_registry(root)
        item = next(iter(registry["matches"].values()))
        prior = item["parsed"]
        item.pop("reuse_capture", None)
        item.update({revision: prior}, status="downloaded", recapture_pending=True)
        save_registry(root, registry)

        def revise(directory, mid, attempt, *, revision=revision, prior=prior, **kwargs):
            completed_worker(directory, mid, attempt)
            path = attempt / "manifest.json"
            manifest = load(path)
            if revision == "reuse_capture":
                origin = load(Path(prior["path"]))
                manifest.update(capture=origin["capture"], frames=origin["frames"])
            atomic(path, manifest)
            raise Crash

        monkeypatch.setattr(recovery, "_run_worker", revise)
        with pytest.raises(Crash):
            recovery.prepare_development(root)
        recovery.recover_development(root)
        item = only_item(root)
        assert item["status"] == "prepared" and "recapture_pending" not in item
        assert item[revision] == prior


@pytest.mark.parametrize("state", ["running", "failed", "frozen", "no_qualified_candidate"])
def test_modeling_record_is_preserved_without_starting_or_replacing_a_run(root, monkeypatch, state):
    attempt = orphan(root, monkeypatch)
    registry = read_registry(root)
    registry["modeling"] = {"state": state, "run_id": "original", "history": ["prior"]}
    save_registry(root, registry)
    before = (root / "registry.json").read_bytes()
    monkeypatch.setattr(recovery, "_run_worker", forbid)
    result = recovery.recover_development(root)
    assert result["blocked_attempts"] == [attempt.parent.name] and result["recovered"] == {}
    assert result["modeling_state"] == state and result["modeling_run_id"] == "original"
    with pytest.raises(ValueError, match="modeling"):
        recovery.prepare_development(root)
    assert (root / "registry.json").read_bytes() == before


def test_recovery_and_q17_reentry_keep_precharged_fit_after_interruption(root, tmp_path):
    spec = candidate_spec("calibrated_sequence", "risk_death_30")
    path, output, identity = tmp_path / "fit-ledger.json", tmp_path / "q17", {"fixture": "fit"}
    fits = FitLedger(path, output, identity)
    fits.begin(spec, 0)
    fits.reserve(spec, 0, "base", 196)
    ledger_bytes = path.read_bytes()
    recovery.recover_development(root)
    assert path.read_bytes() == ledger_bytes
    reopened = FitLedger(path, output, identity)
    receipt = run_step(spec, [], {}, 0, reopened, {}, learner_factory=forbid)
    assert receipt["error"] == "interrupted_step_no_retry"
    assert receipt["attempts"] == [["base", 196]]
    assert run_step(spec, [], {}, 0, reopened, {}, learner_factory=forbid) == receipt


def test_missing_registry_cannot_reset_budget(root):
    path = root / "registry.json"
    path.rename(root / "retained-registry.json")
    with pytest.raises(FileNotFoundError):
        recovery.recover_development(root)
    assert not path.exists()


def test_sealed_with_consumption_evidence_stays_blocked(root, monkeypatch):
    registry = read_registry(root)
    registry["evaluation_freeze_sha256"] = "f" * 64
    save_registry(root, registry)
    with pytest.raises(ValueError, match="consumption"):
        recovery.recover_development(root)


@pytest.fixture
def q17(root, tmp_path, monkeypatch):
    from dota_items.workflow import review_q17_recovery

    (root / "modeling").mkdir()
    path = tmp_path / "review-q17-20261208-ledger.json"
    output, identity = tmp_path / "output", {"fixture": "existing Q17 identity"}
    plan = {"candidates": {"risk_death_30": "calibrated_sequence"}}
    monkeypatch.setattr(review_q17_recovery, "ROOT", root)
    monkeypatch.setattr(review_q17_recovery, "OUTPUT", output)
    monkeypatch.setattr(review_q17_recovery, "AUTHORIZATION_ANCHOR", tmp_path / "authority.json")
    monkeypatch.setattr(review_q17_recovery, "development_inputs", lambda: (plan, identity, {}, {}))
    ledger = FitLedger(path, output, identity)
    return review_q17_recovery, ledger, candidate_spec("calibrated_sequence", "risk_death_30")


@pytest.mark.parametrize("boundary", ["begun", "reserved", "receipt_unlinked", "linked"])
def test_q17_recovery_visits_only_recorded_steps(root, q17, monkeypatch, boundary):
    module, ledger, spec = q17
    ledger.begin(spec, 0)
    if boundary != "begun":
        ledger.reserve(spec, 0, "base", 196)
    if boundary == "receipt_unlinked":

        def stop_before_link():
            raise Crash

        monkeypatch.setattr(ledger, "_save", stop_before_link)
        with pytest.raises(Crash):
            ledger.finish(spec, 0, {"status": "completed"})
    if boundary == "linked":
        ledger.finish(spec, 0, {"status": "completed"})
    parent = (root / "registry.json").read_bytes()
    summary = module.recover_q17(root)
    value = ledger.path.read_bytes()
    assert module.recover_q17(root) == summary and ledger.path.read_bytes() == value
    assert (root / "registry.json").read_bytes() == parent
    ((key, step),) = summary["steps"].items()
    assert key == ledger.key(spec, 0)
    assert step["status"] == ("completed" if boundary == "linked" else "failed")
    assert step["charged_fits"] == summary["charged_fits"] == (boundary != "begun")
    assert load(ledger.path)["steps"][key]["attempts"] == ledger.data["steps"][key]["attempts"]
    if boundary == "receipt_unlinked":
        assert load(ledger.output / (key + ".json"))["status"] == "completed"
        assert load(ledger.output / (key + "-interrupted.json"))["status"] == "failed"


def test_q17_recovery_cannot_initialize_or_relocate_budget(root, q17, tmp_path):
    module, ledger, spec = q17
    with pytest.raises(ValueError, match="original development study"):
        module.recover_q17(tmp_path)
    with study_lock(root / "modeling"), pytest.raises(ValueError, match="already"):
        module.recover_q17(root)
    ledger.path.rename(ledger.path.with_suffix(".retained"))
    with pytest.raises(ValueError, match="missing"):
        module.recover_q17(root)
    assert not ledger.path.exists()


@pytest.mark.parametrize("damage", ["charge", "duplicate", "receipt"])
def test_q17_corrupt_charge_or_linked_receipt_fails_closed(root, q17, damage):
    module, ledger, spec = q17
    ledger.begin(spec, 0)
    ledger.reserve(spec, 0, "base", 196)
    ledger.finish(spec, 0, {"status": "completed"})
    step = ledger.data["steps"][ledger.key(spec, 0)]
    if damage == "receipt":
        Path(step["receipt"]["path"]).write_bytes(b"altered")
    else:
        step["attempts"].append(["base", 196 if damage == "duplicate" else -1])
        atomic(ledger.path, ledger.data)
    before = ledger.path.read_bytes()
    with pytest.raises(ValueError):
        module.recover_q17(root)
    assert ledger.path.read_bytes() == before


def test_cli_recovers_registered_v1_attempt_without_dispatch(root, monkeypatch, capsys):
    import json
    import runpy

    from dota_items.workflow import review_study_processing as frozen

    # v1 creates the worker lock in the child. Kill the supervisor after publication.
    def legacy_worker(directory, mid, attempt, **kwargs):
        with study_lock(attempt / "worker-lock"):
            completed_worker(directory, mid, attempt)
        raise Crash

    def supervisor_lost(directory, registry):
        if next(iter(registry["matches"].values()))["status"] == "parse_failed":
            raise Crash
        save_registry(directory, registry)

    monkeypatch.setattr(frozen, "_run_worker", legacy_worker)
    monkeypatch.setattr(frozen, "save_registry", supervisor_lost)
    with pytest.raises(Crash):
        frozen.prepare(root)
    mid = next(iter(read_registry(root)["matches"]))
    assert only_item(root)["status"] == "processing"
    monkeypatch.setattr(recovery, "_run_worker", forbid)
    cli = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/review_study_recovery.py")
    )["main"]
    assert cli(["recover", "--root", str(root)]) == 0
    assert json.loads(capsys.readouterr().out)["recovered"] == {mid: "prepared"}
    assert cli(["prepare", "--root", str(root)]) == 0
    assert json.loads(capsys.readouterr().out)["counts"] == {"prepared": 1}


def test_recovery_interrupted_while_closing_q17_step_reuses_failure_receipt(root, q17, monkeypatch):
    module, ledger, spec = q17
    ledger.begin(spec, 0)
    ledger.reserve(spec, 0, "base", 196)
    before = ledger.path.read_bytes()

    def interrupted(_ledger):
        raise Crash

    with monkeypatch.context() as patch:
        patch.setattr(FitLedger, "_save", interrupted)
        with pytest.raises(Crash):
            module.recover_q17(root)
    assert ledger.path.read_bytes() == before
    receipt_path = ledger.output / (ledger.key(spec, 0) + "-interrupted.json")
    receipt = reference(receipt_path)
    assert module.recover_q17(root)["charged_fits"] == 1
    assert load(ledger.path)["steps"][ledger.key(spec, 0)]["receipt"] == receipt
