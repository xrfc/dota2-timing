"""Synthetic historical receipts and native frames only."""

import gzip
import json
from dataclasses import replace
from hashlib import sha256

import pytest

from dota_items.contracts.review_study import partition_for
from dota_items.workflow import lane_forecast_inputs as inputs

DEVELOPMENT = [i for i in range(1, 500) if partition_for(i) == "development"]
MID = DEVELOPMENT[0]
OTHER = DEVELOPMENT[140]
HOLDOUT = next(i for i in range(1, 500) if partition_for(i) != "development")
KEY = f"{MID}-2-40"


def write(path, obj):
    raw = json.dumps(obj).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return sha256(raw).hexdigest()


@pytest.fixture
def cohort(tmp_path, monkeypatch):
    rows = [
        {"match_id": mid, "partition": "development", "build": 6999}
        for mid in reversed(DEVELOPMENT[:140])
    ]
    monkeypatch.setattr(inputs.native, "ROOT", tmp_path)
    monkeypatch.setattr(inputs.native, "load_development_sources", lambda: rows)
    monkeypatch.setattr(inputs.native, "_registered", lambda *_: pytest.fail("native frames"))
    monkeypatch.setattr(inputs.native, "read_match", lambda *a, **k: pytest.fail("replay access"))
    write(tmp_path / inputs.native.RECEIPT, {})
    return rows


def packets(monkeypatch, *, wave, frames_sha="frames", foreign=False, wrong_end=False):
    book = inputs.WAVE if wave else inputs.KNIFE
    directory = inputs.native.ROOT / book.directory
    common = {"id": KEY, "t": 40, "match": MID, "actor": "core"}
    assessment = {**common, "team": 2} if wave else {**common, "match": str(MID)}
    digest = inputs.waves._sha(assessment)
    assessment["fingerprint"] = digest
    review = {
        "id": KEY,
        "match": assessment["match"],
        "start": 40,
        "end": 39 if wrong_end else 40 + (49 if wave else 8),
        "fingerprint": digest,
    }
    if wave:
        row = {**common, "team": 2}
        before = assessment
        after = {**review, "team": 2, "before_sha256": digest}
        sources = {
            str(mid): {"match_id": mid, "frames_sha256": frames_sha} for mid in DEVELOPMENT[:140]
        }
        extra = {"sources": sources}
    else:
        row = {"id": KEY, "match": MID, "t": 40, "side": 2, "hero": "core"}
        before = {"id": KEY, "case": {**common, "team": 2}, "assessment": assessment}
        after = {"id": KEY, "review": review}
        extra = {"original": inputs.KNIFE_ORIGINAL}
        monkeypatch.setattr(inputs, "KNIFE_MATCHES", 1)
    if foreign:
        row.update(match=OTHER, id=f"{OTHER}-2-40")
    original = {"catalog.json": {"cases": [row]}, f"before/{KEY}.json": before}
    receipts = {}
    for stage in ("frozen", "published"):
        folder = directory / stage
        items = dict(original)
        receipt = dict(extra, schema=book.frozen_schema)
        if stage == "published":
            receipt.update(schema=book.published_schema, frozen_sha256=receipts["frozen_sha256"])
            items[f"after/{KEY}.json"] = after
        receipt["files"] = {
            key: write(folder / "public" / key, value) for key, value in items.items()
        }
        receipts[stage + "_sha256"] = write(folder / "receipt.json", receipt)
    monkeypatch.setattr(inputs, "WAVE" if wave else "KNIFE", replace(book, cases=1, **receipts))
    return directory, before, after


def test_cohort_and_match_guard(cohort):
    assert inputs.historical_matches() == DEVELOPMENT[:140]
    for mid in (True, float(MID), OTHER, HOLDOUT):
        with pytest.raises(ValueError):
            inputs.wave(mid, followup=False)
    for bad in (1, None, "false"):
        with pytest.raises(ValueError, match="boolean"):
            inputs.knife(followup=bad)
    cohort[0]["match_id"] = HOLDOUT
    with pytest.raises(ValueError, match="cohort"):
        inputs.historical_matches()
    cohort.pop()
    with pytest.raises(ValueError, match="cohort"):
        inputs.historical_matches()


def test_knife_standalone_phase_separation(cohort, monkeypatch):
    directory, before, after = packets(monkeypatch, wave=False)
    assert inputs.status() == {
        "study": True,
        "knife_frozen": True,
        "knife_published": True,
        "wave_frozen": False,
        "wave_published": False,
    }
    published = directory / "published"
    published.rename(directory / "hidden")
    assert inputs.knife(followup=False) == [(before, None)]
    with pytest.raises(FileNotFoundError, match="published"):
        inputs.knife(followup=True)
    (directory / "hidden").rename(published)
    assert inputs.knife(followup=True) == [(before, after)]


@pytest.mark.parametrize("wave", [True, False])
def test_foreign_anchor_stops_before_packet_or_replay(cohort, monkeypatch, wave):
    packets(monkeypatch, wave=wave, foreign=True)
    with pytest.raises(ValueError, match="anchor"):
        if wave:
            inputs.wave(MID, followup=False)
        else:
            inputs.knife(followup=False)


@pytest.mark.parametrize("wave", [True, False])
def test_wrong_horizon_rejected_even_in_signed_packet(cohort, monkeypatch, wave):
    packets(monkeypatch, wave=wave, wrong_end=True)
    with pytest.raises(ValueError, match="follow-up"):
        if wave:
            inputs.wave(MID, followup=True)
        else:
            inputs.knife(followup=True)


@pytest.mark.parametrize(
    "name", ["receipt.json", "public/catalog.json", f"public/before/{KEY}.json"]
)
def test_reject_changed_artifacts_after_first_read(cohort, monkeypatch, name):
    directory, _, _ = packets(monkeypatch, wave=False)
    inputs.knife(followup=False)
    write(directory / "frozen" / name, {})
    with pytest.raises(ValueError, match="SHA-256"):
        inputs.knife(followup=False)


def test_packet_symlink_rejected(cohort, monkeypatch):
    directory, _, _ = packets(monkeypatch, wave=False)
    packet = directory / "published/public/after" / (KEY + ".json")
    target = packet.rename(directory / "other.json")
    packet.symlink_to(target)
    with pytest.raises(ValueError, match="symlink"):
        inputs.knife(followup=True)


def test_wave_reads_native_evidence_and_only_visible_own_deaths(cohort, monkeypatch, tmp_path):
    def hero(name, life, team=2, state="visible"):
        return {
            "team": team,
            "hero": name,
            "life_state": life,
            "visibility": {"radiant": state, "dire": "visible"},
        }

    raw = {
        "t": 42,
        "tick": 123,
        "status": "observed",
        "heroes": [
            hero("core", 2),
            hero("other", 1, team=3),
            hero("unseen", 2, state="hidden"),
            hero("alive", 0),
            hero("missing", None),
            hero("bad", True),
        ],
    }
    path = tmp_path / "sample.gz"
    path.write_bytes(gzip.compress(json.dumps(raw).encode()))
    frames_sha = sha256(path.read_bytes()).hexdigest()
    directory, before, after = packets(monkeypatch, wave=True, frames_sha=frames_sha)
    views = {s: [{"t": 42, "tick": 123}] for s in (2, 3)}
    evidence = {"match_id": MID, "frames_sha256": frames_sha}
    monkeypatch.setattr(inputs.native, "read_match", lambda *a, **k: (views, evidence))
    published = directory / "published"
    published.rename(directory / "hidden")
    assert inputs.wave(MID, followup=False) == (views, evidence, {KEY: (before, None)}, None)
    (directory / "hidden").rename(published)
    manifest = {"frames": {"path": path.name, "sha256": frames_sha}}
    monkeypatch.setattr(inputs.native, "_registered", lambda *_: (tmp_path, manifest))
    assert inputs.wave(MID, followup=True) == (
        views,
        evidence,
        {KEY: (before, after)},
        {(42, "core"), (42, "other")},
    )
    views[2][0]["tick"] += 1
    with pytest.raises(ValueError, match="clock"):
        inputs.wave(MID, followup=True)
    evidence["frames_sha256"] = "changed"
    with pytest.raises(ValueError, match="receipt"):
        inputs.wave(MID, followup=False)
