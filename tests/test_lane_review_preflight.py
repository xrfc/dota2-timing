"""Batch admission precedes replay access and keeps historical exceptions narrow."""

import hashlib
import importlib
import json
import sys
from pathlib import Path

import pytest
from test_replay_bundle_input import pinned
from test_replay_bundle_quality import MID, PRODUCER, make_bundle, reference, save_manifest

from dota_items.contracts.replay_collection import PatchWindow
from dota_items.data.awareness_split import is_holdout

ROOT = Path(__file__).resolve().parents[1]
START = 1794102760
HISTORICAL = 9080976703


@pytest.fixture
def review(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    module = importlib.import_module("lane_decision_review_v2")
    monkeypatch.setattr(module, "current_producer", lambda _: PRODUCER)
    return module


def bundle(tmp_path, **meta_changes):
    root, manifest = make_bundle(tmp_path)
    metadata = tmp_path / "meta.json"
    meta = json.loads(metadata.read_text()) | {"patch": 60, "start_time": START} | meta_changes
    metadata.write_text(json.dumps(meta))
    snapshot = tmp_path / "patches.json"
    snapshot.write_text(
        json.dumps(
            {
                "patches": [
                    {"patch_number": "7.41f", "patch_timestamp": 1789455600},
                    {"patch_number": "7.42", "patch_timestamp": 1794988800},
                ]
            }
        )
    )
    manifest["identity"].update(
        patch_window=PatchWindow.from_snapshot(
            snapshot.read_bytes(), patch="7.41f", retrieved_at="2026-11-26T14:50:23+00:00"
        ).to_dict(),
        source_references=[reference(p) for p in (snapshot, metadata, tmp_path / "m.dem")],
    )
    save_manifest(root, manifest)
    ref_path = tmp_path / "reference.json"
    ref_path.write_text(json.dumps(pinned(root)))
    return root, manifest, ref_path


def metadata(root, mid=MID, **changes):
    path = root / "meta" / f"{mid}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"match_id": mid, "patch": 60, "start_time": START} | changes))
    return path


def forbid_body_reads(monkeypatch):
    original = Path.open
    opened = []

    def guarded(path, *args, **kwargs):
        if path.suffix in {".gz", ".dem"} or path.parent.name in {"state-v3", "parsed"}:
            opened.append(str(path))
            pytest.fail(f"Replay body opened before batch admission: {path}")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded)
    return opened


def invoke(review, monkeypatch, out, mode, matches):
    monkeypatch.setattr(
        sys, "argv", ["review", *mode, "--matches", *map(str, matches), "--out", str(out)]
    )
    review.main()


def test_valid_real_bundle_passes_payload_and_producer_reverification(review, tmp_path):
    _, _, path = bundle(tmp_path)
    sources, producer = review.open_review_sources([MID], [path], Path("compat"))
    assert producer == PRODUCER
    assert sources[MID].verify()["reference"]["patch"] == "7.41f"


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"start_time": None}, "missing start_time"),
        ({"start_time": 1794988800}, "outside"),
        ({"start_time": True}, "invalid"),
        ({"patch": 61}, "patch"),
        ({"match_id": MID + 1}, "match"),
        ({"duration": 1000000}, "ends outside"),
    ],
)
def test_bundle_metadata_rejected_before_body_or_report(
    review, tmp_path, monkeypatch, changes, reason
):
    _, _, path = bundle(tmp_path, **changes)
    opened = forbid_body_reads(monkeypatch)
    out = tmp_path / "never-created" / "report"
    with pytest.raises(ValueError, match=reason) as error:
        invoke(review, monkeypatch, out, ["--bundle-reference", str(path)], [MID])
    assert str(MID) in str(error.value)
    assert opened == [] and not out.parent.exists()


@pytest.mark.parametrize("failure", ["payload", "producer", "incomplete"])
def test_invalid_bundle_never_retries_legacy_or_publishes(review, tmp_path, monkeypatch, failure):
    root, manifest, path = bundle(tmp_path)
    if failure == "payload":
        artifact = root / manifest["artifacts"]["normalized"]["path"]
        artifact.write_bytes(artifact.read_bytes() + b"corrupt")
    elif failure == "producer":
        monkeypatch.setattr(review, "current_producer", lambda _: {"schema": "wrong/1"})
    else:
        (root / manifest["artifacts"]["extras"]["path"]).unlink()

    def no_legacy(*args):
        pytest.fail("Bundle failure must never retry legacy")

    monkeypatch.setattr(review, "preflight_legacy", no_legacy)
    out = tmp_path / "never-created" / "report"
    with pytest.raises(ValueError) as error:
        invoke(review, monkeypatch, out, ["--bundle-reference", str(path)], [MID])
    assert str(MID) in str(error.value) and not out.parent.exists()


@pytest.mark.parametrize("mode", ["legacy", "bundle"])
def test_mixed_normal_and_real_holdout_rejects_before_any_replay_body(
    review, tmp_path, monkeypatch, mode
):
    holdout = next(mid for mid in range(MID + 1, MID + 100) if is_holdout(mid))
    if mode == "legacy":
        metadata(tmp_path)
        metadata(tmp_path, holdout)
        args = ["--root", str(tmp_path)]
    else:
        _, _, path = bundle(tmp_path)
        # The valid match comes first. Even its body must remain unopened.
        args = ["--bundle-reference", str(path), "--bundle-reference", str(tmp_path / "held")]
    opened = forbid_body_reads(monkeypatch)
    out = tmp_path / "never-created" / "report"
    with pytest.raises(ValueError, match=f"{holdout}: reserved holdout"):
        invoke(review, monkeypatch, out, args, [MID, holdout])
    assert opened == [] and not out.parent.exists()


@pytest.mark.parametrize(
    "mid,changes,reason",
    [
        (MID, {"start_time": None}, "missing start_time"),
        (HISTORICAL, {"start_time": 1}, "outside"),
        (HISTORICAL, {"patch": 61, "start_time": None}, "patch"),
        (HISTORICAL, {"match_id": MID, "start_time": None}, "match"),
    ],
)
def test_legacy_history_cannot_override_existing_conflicts(
    review, tmp_path, monkeypatch, mid, changes, reason
):
    metadata(tmp_path, mid, **changes)
    opened = forbid_body_reads(monkeypatch)
    with pytest.raises(ValueError, match=reason):
        review.preflight_legacy([mid], tmp_path)
    assert opened == []


def test_legacy_receipt_distinguishes_metadata_history_and_missing(review, tmp_path):
    path = metadata(tmp_path)
    metadata(tmp_path, HISTORICAL, start_time=None)
    rows = review.preflight_legacy([MID, HISTORICAL], tmp_path)
    assert [row["time_source"] for row in rows] == ["metadata", "historical_registration"]
    assert [row["metadata_time_status"] for row in rows] == ["present", "missing"]
    assert rows[0]["metadata_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert all(not row["producer_verified"] and not row["exact_patch_verified"] for row in rows)


def test_registered_absent_metadata_is_traceable_but_unknown_is_rejected(review, tmp_path):
    row = review.preflight_legacy([HISTORICAL], tmp_path)[0]
    assert row["time_source"] == "historical_registration"
    assert row["metadata_sha256"] is None
    with pytest.raises(ValueError, match="no historical registration"):
        review.preflight_legacy([MID], tmp_path)


def test_root_must_be_explicit(review, tmp_path, monkeypatch):
    out = tmp_path / "out"
    with pytest.raises(SystemExit):
        invoke(review, monkeypatch, out, [], [MID])
    assert not out.exists()
