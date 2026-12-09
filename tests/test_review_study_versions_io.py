"""Only tmp_path synthetic authority/ledger files; no data or reports reads."""

import hashlib
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from dota_items.contracts.review_study import partition_for
from dota_items.contracts.review_study_versions import (
    ENGINEERING_SCHEMA,
    LEGACY_SCHEMA,
    canonical_bytes,
    protocol_digest,
    protocol_spec,
)
from dota_items.data import review_study_versions as io


def _sha(contents):
    return hashlib.sha256(contents).hexdigest()


def _write(path, value):
    path.write_bytes(canonical_bytes(value))


def _read(path):
    return json.loads(path.read_bytes())


def _consume(registry, state="started"):
    registry["evaluation_state"] = state
    registry["evaluation_freeze_sha256"] = "1" * 64
    if state in ("completed", "failed"):
        registry["evaluation_receipt_sha256"] = "2" * 64


@pytest.fixture
def legacy(tmp_path):
    root = tmp_path / "legacy"
    root.mkdir()
    authority = tmp_path / "legacy-authority.json"
    protocol = protocol_spec(LEGACY_SCHEMA)
    _write(root / "protocol.json", protocol)
    _write(
        authority,
        {
            "schema": "review-study-authorization/1",
            "root": str(root),
            "protocol_sha256": protocol_digest(protocol),
        },
    )
    _write(
        root / "registry.json",
        {
            "schema": "review-study-registry/1",
            "protocol_sha256": protocol_digest(protocol),
            "matches": {"1": {"partition": partition_for(1)}},
            "counters": {
                "metadata_requests": 600,
                "candidate_pages": 7,
                "download_attempts": 30,
                "snapshot_requests": 1,
                "anchor_requests": 1,
            },
            "evaluation_state": "sealed",
        },
    )
    return root, authority, _sha(authority.read_bytes())


def _inspect(study):
    root, authority, digest = study
    return io.read_versioned_study(root, authority_path=authority, authority_sha256=digest)


def _child(tmp_path, parent, name="engineering"):
    root = tmp_path / name
    root.mkdir()
    documents = io.engineering_study_documents(root, parent)
    for name, contents in documents.items():
        (root / name).write_bytes(contents)
    return root, root / "authority.json", _sha(documents["authority.json"])


def _fingerprint(root):
    return {
        str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()
    }


def test_explicit_v1_reader_is_read_only_and_does_not_grant_training(legacy, tmp_path):
    before = _fingerprint(tmp_path)
    snapshot = _inspect(legacy)
    assert snapshot.protocol_version == LEGACY_SCHEMA
    assert snapshot.read_only is True
    assert snapshot.real_training_allowed is snapshot.independent_evaluation_allowed is False
    assert snapshot.evaluation_state == "sealed"
    assert dict(snapshot.counters)["metadata_requests"] == 600
    assert _fingerprint(tmp_path) == before


def test_v2_reuses_actual_parent_budget_and_current_holdout_state(legacy, tmp_path):
    parent = _inspect(legacy)
    child = _child(tmp_path, parent)
    before = _fingerprint(tmp_path)
    initial = _inspect(child)
    assert initial.protocol_version == ENGINEERING_SCHEMA
    assert initial.budget_identity == parent.budget_identity
    assert initial.evaluation_identity == parent.evaluation_identity
    assert initial.counters == parent.counters
    assert _fingerprint(tmp_path) == before
    registry = _read(legacy[0] / "registry.json")
    registry["counters"]["download_attempts"] += 1
    _consume(registry, "completed")
    _write(legacy[0] / "registry.json", registry)
    updated = _inspect(child)
    assert dict(updated.counters)["download_attempts"] == 31
    assert updated.evaluation_state == "completed"
    assert updated.independent_evaluation_allowed is False
    assert updated.parent_registry_sha256 != initial.parent_registry_sha256
    second = _child(tmp_path, _inspect(legacy), name="new-run")
    fresh_root = _inspect(second)
    assert fresh_root.budget_identity == parent.budget_identity
    assert fresh_root.evaluation_identity == parent.evaluation_identity
    assert fresh_root.evaluation_state == "completed"
    assert dict(fresh_root.counters)["metadata_requests"] == 600


@pytest.mark.parametrize("field", ["counters", "evaluation_state", "run_id"])
def test_child_cannot_install_local_budget_or_fresh_holdout(legacy, tmp_path, field):
    child = _child(tmp_path, _inspect(legacy))
    registry = _read(child[0] / "registry.json")
    registry[field] = {} if field == "counters" else "sealed"
    _write(child[0] / "registry.json", registry)
    with pytest.raises(ValueError, match="single parent ledger"):
        _inspect(child)


@pytest.mark.parametrize(
    "target", ["authority", "parent-authority", "checkpoint", "parent-protocol"]
)
def test_actual_authority_parent_and_checkpoint_bytes_are_verified(legacy, tmp_path, target):
    child = _child(tmp_path, _inspect(legacy))
    paths = {
        "authority": child[1],
        "parent-authority": legacy[1],
        "checkpoint": child[0] / "parent-registry.json",
        "parent-protocol": legacy[0] / "protocol.json",
    }
    path = paths[target]
    if target == "parent-protocol":
        value = _read(path)
        value["split"]["folds"] = 4
        _write(path, value)
    else:
        path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError):
        _inspect(child)


@pytest.mark.parametrize("rollback", ["budget", "holdout", "match", "token", "scoring"])
def test_parent_checkpoint_prevents_accounting_and_consumption_rollback(legacy, tmp_path, rollback):
    registry_path = legacy[0] / "registry.json"
    registry = _read(registry_path)
    _consume(registry)
    registry["evaluation_token"] = {"path": "token.json", "sha256": "3" * 64}
    registry["evaluation_scoring_state"] = "started"
    _write(registry_path, registry)
    child = _child(tmp_path, _inspect(legacy))
    if rollback == "budget":
        registry["counters"]["download_attempts"] = 0
    elif rollback == "holdout":
        for key in list(registry):
            if key.startswith("evaluation_"):
                del registry[key]
        registry["evaluation_state"] = "sealed"
    elif rollback == "match":
        registry["matches"] = {}
    elif rollback == "token":
        registry["evaluation_token"]["sha256"] = "4" * 64
    else:
        registry["evaluation_scoring_state"] = "not_started"
    _write(registry_path, registry)
    with pytest.raises(ValueError, match="backwards|identity changed"):
        _inspect(child)


def test_parent_identity_cannot_be_only_a_caller_supplied_string(legacy, tmp_path):
    child = _child(tmp_path, _inspect(legacy))
    authority = _read(child[1])
    authority["parent"]["budget_identity"] = "0" * 64
    registry = _read(child[0] / "registry.json")
    registry["parent"] = authority["parent"]
    _write(child[1], authority)
    _write(child[0] / "registry.json", registry)
    with pytest.raises(ValueError, match="shared consumption identities"):
        _inspect((child[0], child[1], _sha(child[1].read_bytes())))


def test_new_root_cannot_reuse_old_authority_or_create_a_lineage_chain(legacy, tmp_path):
    child = _child(tmp_path, _inspect(legacy))
    clone = tmp_path / "clone"
    clone.mkdir()
    for path in child[0].iterdir():
        (clone / path.name).write_bytes(path.read_bytes())
    with pytest.raises(ValueError, match="fixed lineage"):
        _inspect((clone, clone / "authority.json", child[2]))
    with pytest.raises(ValueError, match="legacy parent"):
        io.engineering_study_documents(tmp_path / "grandchild", _inspect(child))
    with pytest.raises(ValueError, match="snapshot bytes"):
        io.engineering_study_documents(
            tmp_path / "forged", replace(_inspect(legacy), registry_bytes=b"{}")
        )


def test_missing_parent_registry_is_not_reinitialized(legacy, tmp_path):
    child = _child(tmp_path, _inspect(legacy))
    (legacy[0] / "registry.json").unlink()
    before = _fingerprint(tmp_path)
    with pytest.raises(FileNotFoundError):
        _inspect(child)
    assert _fingerprint(tmp_path) == before


@pytest.mark.parametrize("change", ["bool-counter", "sealed-marker", "partition", "unknown"])
def test_legacy_exact_accounting_and_protocol_guard(legacy, change):
    registry = _read(legacy[0] / "registry.json")
    if change == "bool-counter":
        registry["counters"]["snapshot_requests"] = True
    elif change == "sealed-marker":
        registry["evaluation_freeze_sha256"] = "1" * 64
    elif change == "partition":
        registry["matches"]["1"]["partition"] = "other"
    else:
        authority = _read(legacy[1])
        authority["schema"] = "review-study-authorization/99"
        _write(legacy[1], authority)
        legacy = legacy[0], legacy[1], _sha(legacy[1].read_bytes())
    _write(legacy[0] / "registry.json", registry)
    with pytest.raises(ValueError):
        _inspect(legacy)


def test_duplicate_json_and_symlink_paths_are_rejected(legacy, tmp_path):
    path = legacy[0] / "registry.json"
    value = path.read_bytes()
    path.write_bytes(value[:-1] + b', "evaluation_state": "sealed"}')
    with pytest.raises(ValueError, match="Duplicate"):
        _inspect(legacy)
    path.write_bytes(value)
    alias = tmp_path / "alias"
    alias.symlink_to(legacy[0], target_is_directory=True)
    with pytest.raises(ValueError, match="canonical"):
        _inspect((alias, legacy[1], legacy[2]))


def test_inspection_detects_current_ledger_changing_mid_read(legacy, monkeypatch):
    original = io.read_source_bytes
    path = legacy[0] / "registry.json"
    changed = False

    def changing_reader(source, **kwargs):
        nonlocal changed
        result = original(source, **kwargs)
        if source == path and not changed:
            changed = True
            registry = json.loads(result)
            registry["counters"]["download_attempts"] += 1
            _write(path, registry)
        return result

    monkeypatch.setattr(io, "read_source_bytes", changing_reader)
    with pytest.raises(ValueError, match="changed during inspection"):
        _inspect(legacy)


def test_read_only_entry_import_does_not_load_training_or_optional_dependencies(legacy):
    program = """
import importlib.abc
import sys

class BlockTraining(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'numpy', 'scipy', 'sklearn'} or fullname.startswith(
            ('dota_items.modeling', 'dota_items.workflow')
        ):
            raise AssertionError('Read-only inspection imported a training dependency')

sys.meta_path.insert(0, BlockTraining())
from dota_items.data.review_study_versions import read_versioned_study
snapshot = read_versioned_study(
    sys.argv[1], authority_path=sys.argv[2], authority_sha256=sys.argv[3]
)
assert snapshot.read_only and not snapshot.real_training_allowed
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", program, *(str(value) for value in legacy)],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
