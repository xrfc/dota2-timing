"""Persistent research boundaries survive restarts and deliberate bad state."""

import pytest

from dota_items.contracts.review_study import LIMITS, experiment_spec, partition_for
from dota_items.data import review_study_registry
from dota_items.data.review_study_registry import (
    atomic,
    begin_evaluation,
    finish_evaluation,
    initialize,
    read_registry,
    require_storage_budget,
    reserve,
    save_registry,
    storage_bytes,
    study_lock,
)


@pytest.fixture(autouse=True)
def isolated_authorization(tmp_path, monkeypatch):
    monkeypatch.setattr(
        review_study_registry, "AUTHORIZATION_ANCHOR", tmp_path / "authorization" / "study.json"
    )


def test_changing_root_cannot_reset_the_authorized_budget(tmp_path):
    initialize(tmp_path / "first")
    with pytest.raises(FileExistsError):
        initialize(tmp_path / "second")


def test_missing_registry_cannot_reset_budget(tmp_path):
    initialize(tmp_path)
    (tmp_path / "registry.json").unlink()
    with pytest.raises(ValueError, match="refusing to reset"):
        initialize(tmp_path)


def test_losing_both_files_does_not_create_a_new_allowance(tmp_path):
    initialize(tmp_path)
    (tmp_path / "registry.json").unlink()
    (tmp_path / "protocol.json").unlink()
    with pytest.raises(ValueError, match="refusing to reset"):
        initialize(tmp_path)


def test_initialization_does_not_reset_counters(tmp_path):
    registry = initialize(tmp_path)
    with study_lock(tmp_path):
        reserve(tmp_path, registry, "download_attempts")
    assert initialize(tmp_path)["counters"]["download_attempts"] == 1


def test_protocol_change_is_not_a_new_budget(tmp_path):
    initialize(tmp_path)
    changed = experiment_spec()
    changed["limits"]["download_attempts"] += 1
    atomic(tmp_path / "protocol.json", changed)
    with pytest.raises(ValueError, match="protocol"):
        read_registry(tmp_path)
    with pytest.raises(FileExistsError):
        initialize(tmp_path)


def test_reservation_precedes_network_and_enforces_total(tmp_path):
    registry = initialize(tmp_path)
    registry["counters"]["metadata_requests"] = LIMITS["metadata_requests"] - 1
    save_registry(tmp_path, registry)
    reserve(tmp_path, registry, "metadata_requests")
    with pytest.raises(ValueError, match="exhausted"):
        reserve(tmp_path, registry, "metadata_requests")
    assert read_registry(tmp_path)["counters"]["metadata_requests"] == 600


def test_partition_cannot_change_after_registration(tmp_path):
    registry = initialize(tmp_path)
    mid = 100
    registry["matches"][str(mid)] = {"partition": partition_for(mid)}
    save_registry(tmp_path, registry)
    assert read_registry(tmp_path)["matches"][str(mid)]["partition"] == partition_for(mid)
    registry["matches"][str(mid)]["partition"] = "other"
    save_registry(tmp_path, registry)
    with pytest.raises(ValueError, match="partition"):
        read_registry(tmp_path)


@pytest.mark.parametrize("success", [True, False])
def test_final_evaluation_is_consumed_even_after_failure(tmp_path, success):
    initialize(tmp_path)
    begin_evaluation(tmp_path, freeze_sha256="a" * 64)
    assert read_registry(tmp_path)["evaluation_state"] == "started"
    with pytest.raises(ValueError, match="consumed"):
        begin_evaluation(tmp_path, freeze_sha256="b" * 64)
    finish_evaluation(tmp_path, success=success, receipt_sha256="c" * 64)
    initialize(tmp_path)
    with pytest.raises(ValueError, match="consumed"):
        begin_evaluation(tmp_path, freeze_sha256="d" * 64)


def test_partial_downloads_count_and_hardlinks_do_not_double_count(tmp_path):
    initialize(tmp_path)
    downloads = tmp_path / "downloads"
    downloads.mkdir()
    source = downloads / "attempt.partial"
    source.write_bytes(b"x" * 512)
    (downloads / "completed.dem.bz2").hardlink_to(source)
    assert storage_bytes(tmp_path)["download_bytes"] == 512
    assert require_storage_budget(tmp_path)["download_bytes"] == 512


def test_symlink_cannot_hide_storage_from_budget(tmp_path):
    initialize(tmp_path)
    (tmp_path / "aliased").symlink_to(tmp_path / "protocol.json")
    with pytest.raises(ValueError, match="symlinks"):
        storage_bytes(tmp_path)
