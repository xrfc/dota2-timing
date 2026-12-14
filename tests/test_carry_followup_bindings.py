import shutil

import pytest

from dota_items.storage import digest, file_hash, read_json, write_json
from dota_items.workflow import carry_followup as study


def test_registered_partitions_reuse_only_old_training_and_exclude_previous_validation():
    old = [set(study.base.matches(s)) for s in ("engineering", "development", "validation")]
    assert study.matches("development") == study.base.matches("development")
    new = study.matches("validation")
    assert len(set(new)) == len(new) == 20
    assert set(new).isdisjoint(set.union(*old))
    assert not any(study.is_holdout(mid) for mid in new)
    with pytest.raises(ValueError, match="partition"):
        study.matches("engineering")


@pytest.fixture
def cohort(tmp_path, monkeypatch):
    old = tmp_path / "old"
    root = tmp_path / "new"
    registry = tmp_path / "registry"
    monkeypatch.setattr(study.base, "ROOT", old)
    monkeypatch.setattr(study.base, "REGISTRY", registry)
    groups = {"development": [42, 41], "engineering": [43], "validation": [44]}
    monkeypatch.setattr(study.base, "matches", groups.__getitem__)
    monkeypatch.setattr(study.base, "model_version", lambda: "old-model-producer")
    monkeypatch.setattr(study.base, "capture_version", lambda: "capture-producer")
    monkeypatch.setattr(study, "version", lambda: "new-model-producer")

    ids = [i for i in range(100, 200) if not study.is_holdout(i)][:20]
    plan_name = "synthetic-plan.json"
    plan = {"matches": [{"match_id": mid, "split": "validation"} for mid in ids]}
    write_json(registry / plan_name, plan)
    monkeypatch.setattr(study, "PLAN", file_hash(registry / plan_name))
    folder = old / "experiment"
    write_json(folder / "development.json", {"kind": "synthetic training"})
    for mid in groups["development"]:
        write_json(study.base.evidence_path(old, "development", mid), {"synthetic": mid})
    original = {
        "capture_version": study.base.capture_version(),
        "plan_sha256": study.base.PLAN,
        "protocol_sha256": study.base.PROTOCOL,
        "model_version": study.base.model_version(),
        "model": {"development_ids": [41, 42], "model_sha256": digest("synthetic model")},
        "report_sha256": file_hash(folder / "development.json"),
        "development_evidence": study.base.evidence_hashes(old, "development"),
    }
    write_json(folder / "frozen.json", original)
    write_json(folder / "freeze-receipt.json", {"sha256": digest(original)})
    spec = {
        "plan": plan_name,
        "base_frozen_sha256": file_hash(folder / "frozen.json"),
        "base_model_sha256": original["model"]["model_sha256"],
    }
    protocol_path = registry / "carry-followup-protocol-003.json"
    write_json(protocol_path, spec)
    monkeypatch.setattr(study, "PROTOCOL", file_hash(protocol_path))
    root.mkdir()
    shutil.copyfile(registry / plan_name, root / "plan.json")
    return root


@pytest.mark.parametrize("error", ["duplicate", "old_training", "holdout", "partition"])
def test_rehashed_but_invalid_plan_is_rejected(cohort, monkeypatch, error):
    path = study.base.REGISTRY / study.protocol()["plan"]
    plan = read_json(path)
    rows = plan["matches"]
    if error == "partition":
        rows[0]["split"] = "development"
    else:
        rows[0]["match_id"] = {
            "duplicate": rows[1]["match_id"],
            "old_training": 41,
            "holdout": next(i for i in range(200, 500) if study.is_holdout(i)),
        }[error]
    write_json(path, plan)
    with pytest.raises(ValueError, match="registration"):
        study.matches("validation")
    monkeypatch.setattr(study, "PLAN", file_hash(path))
    with pytest.raises(ValueError, match="cohort"):
        study.matches("validation")


def freeze_inputs():
    ids = sorted(study.matches("development"))
    return {"binding": study.binding()}, {
        "hp_change": {"development_ids": ids},
        "arrival": {"train_ids": ids},
    }


def test_repeated_freeze_preserves_files_and_rejects_different_parameters_or_report(cohort):
    report, params = freeze_inputs()
    frozen = study.save(cohort, report, params)
    out = cohort / "experiment"
    initial = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in out.iterdir()}
    assert study.save(cohort, report, params) == frozen
    with pytest.raises(FileExistsError):
        study.save(cohort, {**report, "other": True}, params)
    with pytest.raises(FileExistsError):
        study.save(cohort, report, {**params, "hp_change": {**params["hp_change"], "trained": 321}})
    assert {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in out.iterdir()} == initial
    assert study.load(cohort) == frozen


@pytest.mark.parametrize(
    "field", ["hp_change", "arrival", "binding", "development", "receipt", "parameters"]
)
def test_load_checks_ids_sources_report_and_parameter_receipt(cohort, field):
    freeze = study.save(cohort, *freeze_inputs())
    folder = cohort / "experiment"
    if field == "development":
        write_json(folder / "development.json", {"other": 1})
    elif field == "receipt":
        write_json(folder / "freeze-receipt.json", {"sha256": digest("unrelated")})
    else:
        if field in {"hp_change", "arrival"}:
            key = "development_ids" if field == "hp_change" else "train_ids"
            freeze[field][key] = [41, study.matches("validation")[0]]
        elif field == "binding":
            freeze["binding"]["base_model_version"] = "other producer"
        else:
            freeze["hp_change"]["trained"] = 2000
        write_json(folder / "frozen.json", freeze)
        if field != "parameters":
            # Exercise semantic validation even when the envelope checksum is consistent.
            write_json(folder / "freeze-receipt.json", {"sha256": digest(freeze)})
    with pytest.raises(ValueError, match="after freeze"):
        study.load(cohort)


@pytest.mark.parametrize("key", ["base_model_sha256", "base_frozen_sha256"])
def test_valid_old_model_from_another_release_is_not_the_registered_baseline(
    cohort, monkeypatch, key
):
    spec = dict(study.protocol(), **{key: digest("another release")})
    monkeypatch.setattr(study, "protocol", lambda: spec)
    with pytest.raises(ValueError, match="original frozen"):
        study.baseline()


def fabricate_source(root, mid):
    demo = root / "demos" / f"{mid}.dem.bz2"
    demo.parent.mkdir(parents=True)
    demo.write_bytes(b"synthetic source bytes, no replay decoding")
    meta = root / "metadata" / f"{mid}.json"
    write_json(meta, {"match_id": mid})
    receipt = root / "downloads" / f"{mid}.json"
    write_json(
        receipt, {"match_id": mid, "sha256": file_hash(demo), "metadata_sha256": file_hash(meta)}
    )
    return demo, meta, receipt


@pytest.mark.parametrize(
    "breakage",
    [
        "archive",
        "metadata",
        "metadata_id",
        "receipt_id",
        "receipt_hash",
        "repeat",
        "summary_plan",
        "local_plan",
    ],
)
def test_validation_archive_checks_source_and_inventory(cohort, breakage):
    mid = study.matches("validation")[0]
    demo, meta, receipt_path = fabricate_source(cohort, mid)
    receipt = read_json(receipt_path)
    summary_path = cohort / "download-summary.json"
    entry = {
        "match_id": mid,
        "archive_sha256": file_hash(demo),
        "receipt_sha256": file_hash(receipt_path),
    }
    summary = {"matches": [entry], "plan_sha256": study.PLAN}
    write_json(summary_path, summary)
    selected, out, binding = study.archive(cohort, mid, "synthetic-freeze")
    assert (selected, out) == (demo, cohort / "evidence" / f"{mid}.json.zst")
    assert binding == {
        "match_id": mid,
        "split": "validation",
        "archive_sha256": file_hash(demo),
        "capture_version": study.base.capture_version(),
        "frozen_model_sha256": "synthetic-freeze",
        "protocol_sha256": study.PROTOCOL,
    }
    if breakage == "archive":
        demo.write_bytes(b"different synthetic archive")
    elif breakage == "metadata":
        write_json(meta, {"match_id": mid, "changed": True})
    elif breakage in {"metadata_id", "receipt_id"}:
        if breakage == "metadata_id":
            write_json(meta, {"match_id": mid + 1})
            receipt["metadata_sha256"] = file_hash(meta)
        else:
            receipt["match_id"] += 1
        write_json(receipt_path, receipt)
        entry["receipt_sha256"] = file_hash(receipt_path)
    elif breakage == "receipt_hash":
        entry["receipt_sha256"] = digest("other receipt")
    elif breakage == "repeat":
        summary["matches"].append(entry)
    elif breakage == "summary_plan":
        summary["plan_sha256"] = digest("other plan")
    else:
        write_json(cohort / "plan.json", {})
    write_json(summary_path, summary)
    with pytest.raises(ValueError, match="validation"):
        study.archive(cohort, mid, "synthetic-freeze")


def test_development_reuses_old_archive_and_rejects_cross_partition(cohort, monkeypatch):
    old = study.base.ROOT
    new_mid = study.matches("validation")[0]
    with pytest.raises(ValueError, match="outside registered"):
        study.archive(cohort, new_mid, None)
    with pytest.raises(ValueError, match="registered validation"):
        study.archive(cohort, 41, "frozen")
    write_json(old / "plan.json", {"synthetic": "old plan"})
    monkeypatch.setattr(study.base, "PLAN", file_hash(old / "plan.json"))
    demo, _, _ = fabricate_source(old, 41)
    resolved, path, required = study.archive(cohort, 41, None)
    assert resolved == demo
    assert path == study.base.evidence_path(old, "development", 41)
    assert required["frozen_model_sha256"] is None
    assert required["protocol_sha256"] == study.base.PROTOCOL
    assert required["archive_sha256"] == file_hash(demo)
    assert required["split"] == "development"


def test_packed_capture_is_repeatable_and_rejects_source_model_and_entity_mismatch(cohort):
    path = cohort / "capture.zst"
    binding = {
        "match_id": 101,
        "archive_sha256": digest("archive"),
        "frozen_model_sha256": digest("model"),
    }
    captured = {
        "schema": "carry-lane-evidence/1",
        "binding": binding,
        "identity": {"match_id": 101},
    }
    sha = study.pack(path, captured)
    assert study.pack(path, dict(reversed(captured.items()))) == sha
    assert study.read_capture(path, sha, binding) == captured
    with pytest.raises(FileExistsError):
        study.pack(path, dict(captured, packets=[]))
    for key in ("archive_sha256", "frozen_model_sha256"):
        with pytest.raises(ValueError, match="binding mismatch"):
            study.read_capture(path, sha, dict(binding, **{key: digest("unrelated")}))
    with pytest.raises(ValueError, match="since capture"):
        study.read_capture(path, digest("unrelated"), binding)
    for key, value in (("schema", "obsolete"), ("identity", {"match_id": 102})):
        alternate = cohort / f"mismatched-{key}.zst"
        fresh_hash = study.pack(alternate, dict(captured, **{key: value}))
        with pytest.raises(ValueError, match="identity or model"):
            study.read_capture(alternate, fresh_hash, binding)


@pytest.mark.parametrize("invalid", ["hp_ids", "arrival_ids", "binding"])
def test_rejected_initial_freeze_leaves_directory_reusable(cohort, invalid):
    good_report, good_params = freeze_inputs()
    report, params = freeze_inputs()
    if invalid == "hp_ids":
        params["hp_change"]["development_ids"] = [41]
    elif invalid == "arrival_ids":
        params["arrival"]["train_ids"] = [41, 42, study.matches("validation")[0]]
    else:
        report["binding"]["capture_version"] = "obsolete producer"
    with pytest.raises(ValueError):
        study.save(cohort, report, params)
    out = cohort / "experiment"
    assert not any(out.glob("*.json"))
    assert study.save(cohort, good_report, good_params) == study.load(cohort)
