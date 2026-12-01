"""Signed decoding is bounded by provenance, flags and immutable old outputs."""

import json
from copy import deepcopy
from pathlib import Path

import pytest
from test_capture_tree_probe import fixture, write

from dota_items.data import daynight_source_io as io
from dota_items.data.daynight_source import (
    FLAGS,
    SOURCE,
    SOURCE_METADATA,
    decode_legacy_hero_id,
    project_daynight_source,
)
from dota_items.data.patch_asset_evidence import EvidencePins
from dota_items.data.patch_evidence_io import producer_files
from dota_items.experiments.awareness import daynight_source as runner
from dota_items.storage import file_hash


def document():
    return {
        "schema": "map-vision-evidence/1",
        "match_id": 123,
        "patch": "7.42",
        "game_build": 6993,
        "post_game_tick": 300,
        "parse_error": None,
        "truncated_at_tick": None,
        "coordinate_space": "world",
        "omniscient": True,
        "training_allowed": False,
        "action_review_allowed": False,
        "field_schemas": {
            "CDOTAGamerulesProxy": {
                "relevant_fields": {
                    SOURCE: deepcopy(SOURCE_METADATA),
                    **{name: {**SOURCE_METADATA, "var_type": "bool"} for name in FLAGS},
                }
            }
        },
        "frames": [
            {
                "tick": i * 30,
                "t": i - 1,
                "game_time": i - 0.8,
                "rules_raw": {SOURCE: value, **dict.fromkeys(FLAGS, False)},
            }
            for i, value in enumerate([0, 42, 9, None])
        ],
    }


@pytest.mark.parametrize(
    "raw,expected",
    [
        (0, 0),
        (1, -1),
        (9, -5),
        (42, 21),
        (270, 135),
        (2**32 - 1, -(2**31)),
        (2**32 - 2, 2**31 - 1),
        (None, None),
    ],
)
def test_signed_values_not_division_or_double_correction(raw, expected):
    assert decode_legacy_hero_id(raw) == expected


@pytest.mark.parametrize("raw", [True, False, -1, 2**32, 42.0, "42", {}, []])
def test_invalid_raw_ids_fail_closed(raw):
    with pytest.raises(ValueError):
        decode_legacy_hero_id(raw)


def test_inactive_sources_unknown_flags_and_conflicts_remain_separate():
    doc = document()
    before = deepcopy(doc)
    result = project_daynight_source(doc)
    assert doc == before
    assert [f["decoded_source_hero_id"] for f in result["frames"]] == [0, 21, -5, None]
    assert result["counts"]["nonzero_source_with_all_flags_false"] == 2
    assert not result["spell_source_attribution_verified"]
    assert not result["effective_vision_certified"]
    assert not result["training_allowed"]
    doc["frames"][0]["rules_raw"].pop(SOURCE)
    doc["frames"][0]["rules_raw"].pop(FLAGS[0])
    doc["frames"][1]["rules_raw"][FLAGS[1]] = True
    doc["frames"][2]["rules_raw"].update(dict.fromkeys(FLAGS, True))
    rows = project_daynight_source(doc)["frames"]
    assert [r["flag_context"] for r in rows] == [
        "unknown_flags",
        "some_flag_true",
        "conflicting_flags",
        "all_flags_false",
    ]
    assert rows[0]["field_presence"][SOURCE] is False
    assert rows[3]["field_presence"][SOURCE] is True
    assert rows[0]["decoded_source_hero_id"] is None


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.update(schema="daynight-source-evidence/1"),
        lambda d: d.update(patch="7.42a"),
        lambda d: d.update(game_build=6994),
        lambda d: d.update(game_build=6993.0),
        lambda d: d.update(training_allowed=True),
        lambda d: d.update(action_review_allowed=True),
        lambda d: d.update(omniscient=False),
        lambda d: d.update(parse_error="failed"),
        lambda d: d.pop("truncated_at_tick"),
        lambda d: d.update(frames=[]),
        lambda d: d["field_schemas"]["CDOTAGamerulesProxy"]["relevant_fields"][SOURCE].update(
            var_type="int32"
        ),
        lambda d: d["field_schemas"]["CDOTAGamerulesProxy"]["relevant_fields"][SOURCE].update(
            encoder="fixed8"
        ),
        lambda d: d["frames"][1].update(tick=301),
        lambda d: d["frames"][1].update(tick=0),
        lambda d: d["frames"][1].update(game_time=float("nan")),
        lambda d: d["frames"][1].update(t=2),
        lambda d: d["frames"][1]["rules_raw"].update({FLAGS[0]: 1}),
    ],
)
def test_unknown_schema_clock_and_purpose_rejected(mutate):
    doc = document()
    mutate(doc)
    with pytest.raises(ValueError):
        project_daynight_source(doc)


def legacy_case(tmp_path, monkeypatch):
    case = fixture(tmp_path, monkeypatch)
    spec_ref = write(
        tmp_path / "vision-spec.json",
        {
            **case.spec,
            "schema": "patch-evidence-capture-spec/1",
            "kind": "vision",
        },
    )
    used = {**case.old["used_files"], spec_ref["path"]: spec_ref["sha256"]}
    used.update({ref["path"]: ref["sha256"] for ref in case.spec["anchor"].values()})
    for name in (*producer_files("vision"), *io.PRODUCER_FILES):
        path = case.root / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# synthetic producer\n")
        if name in producer_files("vision"):
            used[str(path)] = file_hash(path)
    decoder_root = case.root / "data/replay-pilot-2026-10-22/compat-v1/gem"
    decoder_hashes = {}
    for name in io.LEGACY_DECODERS:
        p = decoder_root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# synthetic frozen decoder\n")
        used[str(p)] = decoder_hashes[name] = file_hash(p)
    monkeypatch.setattr(io, "LEGACY_DECODERS", decoder_hashes)
    directory = case.root / "reports/patch742-evidence-20261127/vision-r1/123"
    capture_ref = write(directory / "capture.json", document())
    receipt_ref = write(
        directory / "receipt.json",
        {
            "schema": "patch-evidence-capture-receipt/1",
            "kind": "vision",
            "spec": spec_ref,
            "anchor": case.spec["anchor"],
            "manifest": case.old["manifest"],
            "match_id": 123,
            "patch": "7.42",
            "game_build": 6993,
            "demo_sha256": case.old["demo_sha256"],
            "dependencies": case.old["dependencies"],
            "used_files": used,
            "output_sha256": {"capture.json": capture_ref["sha256"]},
            "training_allowed": False,
            "action_review_allowed": False,
        },
    )
    monkeypatch.setattr(io, "REGISTERED_RECEIPTS", {123: receipt_ref["sha256"]})
    monkeypatch.setattr(runner, "ROOT", case.root)
    monkeypatch.setattr(runner, "is_holdout", lambda mid: False)
    return case.root, capture_ref, receipt_ref


def test_registered_publication_roundtrip_and_immutable_inputs(tmp_path, monkeypatch):
    root, capture_ref, receipt_ref = legacy_case(tmp_path, monkeypatch)
    before = {r["path"]: Path(r["path"]).read_bytes() for r in (capture_ref, receipt_ref)}
    output = tmp_path / "new"
    assert runner.run(capture_ref, receipt_ref, output)["counts"]["frames"] == 4

    def ref(name):
        return {"path": str(output / name), "sha256": file_hash(output / name)}

    doc = io.read_daynight_source(
        ref("daynight.json"),
        ref("receipt.json"),
        pins=EvidencePins(),
        repository_root=root,
        match_allowed=lambda mid: mid == 123,
    )
    assert doc["frames"][1]["decoded_source_hero_id"] == 21
    assert all(Path(path).read_bytes() == raw for path, raw in before.items())
    with pytest.raises(ValueError, match="already exists"):
        runner.run(capture_ref, receipt_ref, output)


@pytest.mark.parametrize("mutation", ["unregistered", "decoder", "producer", "denied"])
def test_source_failures_do_not_publish(tmp_path, monkeypatch, mutation):
    root, capture_ref, receipt_ref = legacy_case(tmp_path, monkeypatch)
    if mutation == "unregistered":
        monkeypatch.setattr(io, "REGISTERED_RECEIPTS", {})
    if mutation == "decoder":
        monkeypatch.setattr(
            io, "LEGACY_DECODERS", {"schema/field_decoder/type_resolver.py": "0" * 64}
        )
    if mutation == "producer":
        (root / "src/dota_items/sources/map_vision_evidence.py").write_text("changed")
    if mutation == "denied":
        monkeypatch.setattr(runner, "is_holdout", lambda mid: True)
    output = tmp_path / "new"
    with pytest.raises(ValueError):
        runner.run(capture_ref, receipt_ref, output)
    assert not output.exists()


def test_exclusion_happens_before_capture_read(tmp_path, monkeypatch):
    root, capture_ref, receipt_ref = legacy_case(tmp_path, monkeypatch)
    original = EvidencePins.read

    def read(self, ref):
        assert ref != capture_ref, "Excluded capture bytes were opened"
        return original(self, ref)

    monkeypatch.setattr(EvidencePins, "read", read)
    with pytest.raises(ValueError, match="excluded"):
        io.read_legacy_source(
            capture_ref,
            receipt_ref,
            pins=EvidencePins(),
            repository_root=root,
            match_allowed=lambda mid: False,
        )


@pytest.mark.parametrize(
    "mutation", ["migration", "inventory", "flag", "double_decode", "identity", "purpose_type"]
)
def test_forged_derived_receipt_or_body_rejected(tmp_path, monkeypatch, mutation):
    root, capture_ref, receipt_ref = legacy_case(tmp_path, monkeypatch)
    output = tmp_path / "new"
    runner.run(capture_ref, receipt_ref, output)
    receipt = json.loads((output / "receipt.json").read_text())
    body = json.loads((output / "daynight.json").read_text())
    if mutation == "migration":
        receipt["migration"]["global_parser_changed"] = True
    if mutation == "purpose_type":
        receipt["training_allowed"] = 0
    if mutation == "inventory":
        receipt["used_files"].pop(str(root / io.PRODUCER_FILES[0]))
    if mutation == "flag":
        body["frames"][1]["raw_fields"][FLAGS[0]] = True
    if mutation == "double_decode":
        body["frames"][1]["decoded_source_hero_id"] = 10
    if mutation == "identity":
        body["match_id"] = 123.0
    output_ref = write(output / "daynight.json", body)
    receipt["output_sha256"]["daynight.json"] = output_ref["sha256"]
    new_receipt_ref = write(output / "receipt.json", receipt)
    with pytest.raises(ValueError):
        io.read_daynight_source(
            output_ref,
            new_receipt_ref,
            pins=EvidencePins(),
            repository_root=root,
            match_allowed=lambda mid: True,
        )


def test_input_drift_aborts_atomic_publication(tmp_path, monkeypatch):
    root, capture_ref, receipt_ref = legacy_case(tmp_path, monkeypatch)
    original = runner.project_daynight_source

    def drifting(doc):
        result = original(doc)
        (root / io.PRODUCER_FILES[0]).write_text("changed during derivation")
        return result

    monkeypatch.setattr(runner, "project_daynight_source", drifting)
    with pytest.raises(ValueError):
        runner.run(capture_ref, receipt_ref, tmp_path / "new")
    assert not (tmp_path / "new").exists()
