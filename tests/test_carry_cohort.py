"""Collection and experiment partition failures must stop before decoding the holdout."""

import pytest

from dota_items.storage import digest, file_hash, write_json
from dota_items.workflow import carry_cohort as cohort


def test_pilot_development_and_validation_are_distinct_and_locked(tmp_path):
    pilot, dev, validation = [
        set(cohort.matches(split)) for split in ("engineering", "development", "validation")
    ]
    assert (len(pilot), len(dev), len(validation)) == (9, 30, 20)
    assert len(pilot | dev | validation) == 59
    with pytest.raises(ValueError, match="outside registered"):
        cohort.sources("development", min(validation), tmp_path)
    with pytest.raises(FileNotFoundError):
        cohort.frozen_model(tmp_path)


def test_immutable_freeze_binds_training_matches_files_and_model(tmp_path):
    folder = tmp_path / "experiment"
    write_json(folder / "development.json", {"training": "synthetic"})
    ids = sorted(cohort.matches("development"))
    for mid in ids:
        write_json(cohort.evidence_path(tmp_path, "development", mid), {"match_id": mid})
    lock = {
        "plan_sha256": cohort.PLAN,
        "protocol_sha256": cohort.PROTOCOL,
        "capture_version": cohort.capture_version(),
        "model_version": cohort.model_version(),
        "model": {"development_ids": ids},
        "report_sha256": file_hash(folder / "development.json"),
        "development_evidence": cohort.evidence_hashes(tmp_path, "development"),
    }
    write_json(folder / "frozen.json", lock)
    write_json(folder / "freeze-receipt.json", {"sha256": digest(lock)})
    assert cohort.frozen_model(tmp_path) == lock
    write_json(folder / "frozen.json", {**lock, "unexpected": True})
    with pytest.raises(ValueError, match="changed after freeze"):
        cohort.frozen_model(tmp_path)
    write_json(folder / "frozen.json", lock)
    write_json(cohort.evidence_path(tmp_path, "development", ids[0]), {})
    with pytest.raises(ValueError, match="development evidence differ"):
        cohort.frozen_model(tmp_path)
