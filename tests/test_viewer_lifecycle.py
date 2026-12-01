"""Keep protocol resets and censoring distinct from spell identity and duration."""

import json
from copy import deepcopy
from pathlib import Path

import pytest
from test_capture_tree_probe import write
from test_viewer_wire import example_capture, viewer_fixture

from dota_items.data.patch_asset_evidence import EvidencePins
from dota_items.data.viewer_lifecycle import project_lifecycle
from dota_items.data.viewer_lifecycle_io import PRODUCER_FILES, read_lifecycle
from dota_items.experiments.awareness import viewer_lifecycle as runner
from dota_items.storage import file_hash


def capture():
    return {
        **example_capture(),
        "match_id": 123,
        "patch": "7.42",
        "game_build": 6993,
        "post_game_tick": 300,
        "terminal_packet_ordinal": 10,
        "parse_error": None,
        "truncated_at_tick": None,
    }


def append(doc, *, writes=(), ordinal=None, time=None, **metadata):
    row = deepcopy(doc["events"][-1])
    row.update(created=False, entered=False, left=False, deleted=False)
    row["packet_ordinal"] = ordinal if ordinal is not None else row["packet_ordinal"] + 1
    row["tick"] = row["packet_ordinal"] * 10
    row["game_time"] = time if time is not None else row["packet_ordinal"] - 1.0
    row.update(metadata)
    row["writes"] = []
    for names, value in writes:
        doc["writes"] += 1
        row["writes"].append({"names": names, "value": value, "write_sequence": doc["writes"]})
    doc["events"].append(row)


def member(field):
    return ["m_TempViewerInfo", 0, field]


def test_raw_motion_keeps_segment_and_right_censoring_without_expiry_guess():
    doc = capture()
    append(doc, writes=[(member("m_nGridX"), 20)])
    append(doc)
    before = deepcopy(doc)
    result = project_lifecycle(doc)
    assert doc == before
    (segment,) = result["segments"]
    assert segment["observed_updates"] == 3
    assert segment["sample_ids"] == [0, 1]
    assert segment["left_censored"] and segment["right_censored"]
    assert segment["end_observed"] is None
    assert segment["last_observed"]["game_time"] == 2
    assert segment["observed_span_seconds"] == 3
    assert result["capture_horizon"]["game_time"] is None
    assert result["coordinate_units_verified"] is False
    assert result["source_identity_verified"] is False
    assert not result["training_allowed"] and not result["action_review_allowed"]


def test_false_then_true_in_one_packet_splits_even_when_membership_does_not_change():
    doc = capture()
    append(doc, writes=[(member("m_bValid"), False), (member("m_bValid"), True)])
    result = project_lifecycle(doc)
    first, second = result["segments"]
    assert first["end_reasons"] == ["valid_false_write"]
    assert first["end_observed"] == second["start_observed"]
    assert first["last_observed"]["packet_ordinal"] == 1
    assert second["start_observed"]["packet_ordinal"] == 2
    assert not second["left_censored"]
    assert result["counts"]["active_to_active_boundaries"] == 1


def test_multiple_callbacks_in_one_packet_are_not_multiple_spells():
    doc = capture()
    append(doc, writes=[(member("m_bValid"), False)])
    append(doc, ordinal=2, writes=[(member("m_bValid"), True)])
    append(doc, ordinal=2, writes=[(member("m_bValid"), False), (member("m_bValid"), True)])
    result = project_lifecycle(doc)
    assert len(result["segments"]) == 2
    assert result["counts"]["packet_entity_observations"] == 2


@pytest.mark.parametrize(
    "metadata,reason",
    [
        ({"version_raw": 2}, "version_change"),
        ({"team_raw": 3}, "team_change"),
    ],
)
def test_metadata_changes_split_continuity(metadata, reason):
    doc = capture()
    append(doc, **metadata)
    result = project_lifecycle(doc)
    assert len(result["segments"]) == 2
    assert reason in result["segments"][0]["end_reasons"]


def test_type_change_and_revert_within_packet_is_a_boundary():
    doc = capture()
    append(doc, writes=[(member("m_nViewerType"), 9), (member("m_nViewerType"), 3)])
    result = project_lifecycle(doc)
    assert len(result["segments"]) == 2
    assert result["segments"][0]["end_reasons"] == ["type_change"]


def test_shrink_regrow_requires_new_fields_and_cannot_revive_old_source():
    doc = capture()
    append(doc, writes=[(["m_TempViewerInfo"], 0), (["m_TempViewerInfo"], 1)])
    result = project_lifecycle(doc)
    (segment,) = result["segments"]
    assert segment["end_reasons"] == ["incomplete_fields", "length_shrink"]
    assert not segment["right_censored"]
    # A later complete new slot is a separate segment, despite the same index.
    writes = [(w["names"], w["value"]) for w in doc["events"][0]["writes"][1:]]
    append(doc, writes=writes)
    result = project_lifecycle(doc)
    assert len(result["segments"]) == 2
    assert result["segments"][1]["start_observed"]["packet_ordinal"] == 3


def test_depart_reenter_and_serial_reuse_are_separate():
    doc = capture()
    append(doc, left=True)
    append(doc, entered=True)
    append(doc, left=True, deleted=True)
    row = deepcopy(doc["events"][0])
    row.update(entity_serial=20, packet_ordinal=5, tick=50, game_time=4)
    for write_row in row["writes"]:
        doc["writes"] += 1
        write_row["write_sequence"] = doc["writes"]
    doc["events"].append(row)
    result = project_lifecycle(doc)
    assert len(result["segments"]) == 3
    assert [r["entity_serial"] for r in result["segments"]] == [2, 2, 20]
    assert result["segments"][0]["end_reasons"] == [
        "container_inactive",
        "container_interruption",
    ]


def test_pause_time_and_unknown_team_do_not_invent_negative_duration_or_source():
    doc = capture()
    append(doc, time=-1.0, writes=[(member("m_nRadius"), 0)])
    append(doc, time=-1.0, team_raw=None)
    result = project_lifecycle(doc)
    (segment,) = result["segments"]
    assert segment["observed_span_seconds"] == 0
    assert "unsupported_team" in segment["end_reasons"]


def test_deleted_identity_cannot_reenter_using_stale_fields():
    doc = capture()
    append(doc, deleted=True)
    append(doc, entered=True)
    with pytest.raises(ValueError, match="after identity deletion"):
        project_lifecycle(doc)


def test_initial_incomplete_or_invalid_members_do_not_become_sources():
    doc = capture()
    doc["events"][0]["writes"][-1]["value"] = False
    append(doc, writes=[(member("m_bValid"), True)])
    result = project_lifecycle(doc)
    (segment,) = result["segments"]
    assert segment["start_observed"]["packet_ordinal"] == 2
    assert not segment["left_censored"]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.update(patch="7.42a"),
        lambda d: d.update(game_build=6993.0),
        lambda d: d.update(training_allowed=True),
        lambda d: d.update(parse_error="failure"),
        lambda d: d.pop("truncated_at_tick"),
        lambda d: d["events"][0].update(active_raw=1),
        lambda d: d["events"][0].update(created=1),
        lambda d: d["events"][0].update(team_raw=True),
        lambda d: d["events"][0].update(version_raw=1.0),
        lambda d: d["events"][0].update(game_time=float("nan")),
        lambda d: d["events"][0].update(created=False),
        lambda d: d["events"][0]["writes"][0].update(write_sequence=2),
    ],
)
def test_invalid_input_is_rejected(mutate):
    doc = capture()
    mutate(doc)
    with pytest.raises(ValueError):
        project_lifecycle(doc)


def production_case(tmp_path, monkeypatch):
    case = viewer_fixture(tmp_path, monkeypatch)
    case.capture.update(capture())
    case.capture_ref = write(Path(case.capture_ref["path"]), case.capture)
    case.receipt["output_sha256"] = {"capture.json": case.capture_ref["sha256"]}
    case.receipt_ref = write(Path(case.receipt_ref["path"]), case.receipt)
    for name in PRODUCER_FILES:
        path = case.root / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# new lifecycle producer\n")
    monkeypatch.setattr(runner, "ROOT", case.root)
    monkeypatch.setattr(runner, "is_holdout", lambda mid: False)
    return case


def output_ref(output, name):
    path = output / name
    return {"path": str(path), "sha256": file_hash(path)}


def test_publish_readback_and_no_overwrite(tmp_path, monkeypatch):
    case = production_case(tmp_path, monkeypatch)
    output = tmp_path / "new"
    original = Path(case.capture_ref["path"]).read_bytes()
    assert runner.run(case.capture_ref, case.receipt_ref, output)["counts"]["segments"] == 1
    result = read_lifecycle(
        output_ref(output, "lifecycle.json"),
        output_ref(output, "receipt.json"),
        pins=EvidencePins(),
        repository_root=case.root,
        match_allowed=lambda mid: mid == 123,
    )
    assert result["segments"][0]["right_censored"]
    assert Path(case.capture_ref["path"]).read_bytes() == original
    with pytest.raises(ValueError, match="already exists"):
        runner.run(case.capture_ref, case.receipt_ref, output)


@pytest.mark.parametrize("mutation", ["excluded", "producer", "drift"])
def test_failed_source_or_drift_never_publishes(tmp_path, monkeypatch, mutation):
    case = production_case(tmp_path, monkeypatch)
    if mutation == "excluded":
        monkeypatch.setattr(runner, "is_holdout", lambda mid: True)
    if mutation == "producer":
        (case.root / "src/dota_items/sources/viewer_wire_capture.py").write_text("changed")
    if mutation == "drift":

        def drifting(doc):
            result = project_lifecycle(doc)
            (case.root / PRODUCER_FILES[0]).write_text("changed")
            return result

        monkeypatch.setattr(runner, "project_lifecycle", drifting)
    with pytest.raises(ValueError):
        runner.run(case.capture_ref, case.receipt_ref, tmp_path / "new")
    assert not (tmp_path / "new").exists()


@pytest.mark.parametrize("mutation", ["segment", "inventory", "derivation", "purpose"])
def test_forged_derivation_rejected_even_with_new_output_hash(tmp_path, monkeypatch, mutation):
    case = production_case(tmp_path, monkeypatch)
    output = tmp_path / "new"
    runner.run(case.capture_ref, case.receipt_ref, output)
    doc = json.loads((output / "lifecycle.json").read_text())
    receipt = json.loads((output / "receipt.json").read_text())
    if mutation == "segment":
        doc["segments"][0]["entity_serial"] = 999
    if mutation == "inventory":
        receipt["used_files"].pop(str(case.root / PRODUCER_FILES[0]))
    if mutation == "derivation":
        receipt["derivation"] = "assume-slot-is-spell"
    if mutation == "purpose":
        receipt["training_allowed"] = 0
    ref = write(output / "lifecycle.json", doc)
    receipt["output_sha256"] = {"lifecycle.json": ref["sha256"]}
    receipt_ref = write(output / "receipt.json", receipt)
    with pytest.raises(ValueError):
        read_lifecycle(
            ref,
            receipt_ref,
            pins=EvidencePins(),
            repository_root=case.root,
            match_allowed=lambda mid: True,
        )
