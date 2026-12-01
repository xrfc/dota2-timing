"""A source delta retains all evidence and cannot silently promote candidate facts."""

import hashlib
import json
from collections import Counter
from pathlib import Path

import pytest

from dota_items.data import patch_source_delta as delta
from dota_items.data.mechanics_candidate import PRODUCER_PATHS


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode()
    path.write_bytes(raw)
    return {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()}


def source(root, schema, files, *, patch=None):
    records = []
    for name, value in files.items():
        record = write(root / name, value)
        records.append({"file": name, "sha256": record["sha256"]})
    doc = {"schema": schema, "records": records}
    if patch is not None:
        doc["target_patch"] = patch
    return write(root / "manifest.json", doc)


def hero_source(root, heroes, *, patch=None):
    files = {}
    for language in ("english", "schinese"):
        listed = [{"id": key, "name": row["name"]} for key, row in heroes.items()]
        files[f"sources/herolist-{language}.json"] = {"result": {"data": {"heroes": listed}}}
        for identifier, hero in heroes.items():
            files[f"sources/hero-{identifier}-{language}.json"] = {
                "result": {"data": {"heroes": [{"id": identifier, **hero}]}}
            }
    ref = source(root, "hero-source-manifest/2", files, patch=patch)
    doc = json.loads(Path(ref["path"]).read_text())
    doc["heroes"] = len(heroes)
    return write(Path(ref["path"]), doc)


def item_source(root, items):
    files = {"items.json": items}
    for item in items.values():
        files[f"sources/item-{item['id']}-english.json"] = {
            "result": {"data": {"items": [item]}, "status": 1}
        }
    ref = source(root, "selected-item-source-manifest/1", files)
    doc = json.loads(Path(ref["path"]).read_text())
    doc["items"] = len(items)
    by_file = {row["file"]: row for row in doc["records"]}
    for subject, item in items.items():
        by_file[f"sources/item-{item['id']}-english.json"].update(
            subject=subject, item_id=item["id"]
        )
    return write(Path(ref["path"]), doc)


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    output = tmp_path / "candidate"
    rows = [
        {"review_id": "r1", "subject": "skill_a", "decision": "accept", "nested": {"x": 1}},
        {"review_id": "r2", "subject": "other_skill", "decision": "reject", "basis": "two_ai"},
    ]
    build = {
        "schema": "mechanics-facts-build/1",
        "version": 27,
        "base": "inputs/base.json",
        "inputs": "inputs/overlay.json",
        "vocabulary": "inputs/vocabulary.json",
        "rules": "inputs/rules.json",
        "enums": "inputs/enums.json",
        "registry": "inputs/registry.json",
        "item_registry": "inputs/item-registry.json",
        "decision_reviews": "inputs/reviews.json",
        "game_npc": "npc",
        "items_txt": "items.txt",
    }
    documents = {
        "inputs/base.json": {"rows": rows},
        "inputs/overlay.json": {
            "schema": "mechanics-overlay-inputs/1",
            "version": 27,
            "note": "Pending explicit review",
            "operations": [],
        },
        "inputs/vocabulary.json": {},
        "inputs/rules.json": {},
        "inputs/enums.json": {},
        "inputs/registry.json": {
            "target_patch": "7.42",
            "heroes": [
                {
                    "hero_id": 1,
                    "npc_name": "npc_dota_hero_a",
                    "abilities": [{"id": 1001, "name": "skill_a"}],
                }
            ],
        },
        "inputs/item-registry.json": {"items": {"item_a": {"id": 202}}},
        "inputs/reviews.json": {"schema": "mechanics-recheck-742/1", "rows": []},
        "npc/npc_abilities.txt": b'"a" "1"\n"a" "2"\n',
        "npc/heroes/one.txt": b'"hero" {}',
        "items.txt": b'"items" {}',
    }
    input_hashes = {name: write(repo / name, value)["sha256"] for name, value in documents.items()}
    producer_hashes = {
        name: write(repo / name, b"# synthetic producer\n")["sha256"] for name in PRODUCER_PATHS
    }
    for name in delta.PRODUCERS:
        if not (repo / name).exists():
            write(repo / name, b"# synthetic supporting producer\n")
    facts = {
        "schema": "mechanics-facts/27",
        "extractor_version": "mechanics-reviewed/27",
        "patch_verified": False,
        "vocabulary": build["vocabulary"],
        "rows": rows,
        "retired_rows": [],
        "counts": {"rows": 2, "decisions": {"accept": 1, "reject": 1}, "retired_rows": 0},
    }
    products = {
        "facts-v27.json": facts,
        "rules-expanded.json": {"schema": "mechanics-rules/1", "source": build["rules"]},
        "rules-evaluation.json": {"schema": "mechanics-rules-evaluation/3"},
    }
    manifest = {
        "schema": "mechanics-extraction-receipt/1",
        "extractor_version": "mechanics-reviewed/27",
        "patch_verified": False,
        "build_spec": build,
        "input_sha256": input_hashes,
        "implementation_sha256": producer_hashes,
        "output_sha256": {
            name: write(output / name, value)["sha256"] for name, value in products.items()
        },
    }
    candidate = write(output / "manifest.json", manifest)
    patchnotes = write(
        tmp_path / "patchnotes.json",
        {
            "patch_number": "7.42a",
            "patch_name": "7.42a",
            "success": True,
            "general_notes": [{"generic": [{"note": "Global rule"}]}],
            "heroes": [
                {
                    "hero_id": 1,
                    "abilities": [
                        {"ability_id": 1001, "ability_notes": [{"note": "Changed skill"}]}
                    ],
                }
            ],
            "neutral_creeps": [
                {
                    "name": "npc_dota_neutral_one",
                    "neutral_creep_notes": [{"note": "Changed neutral"}],
                }
            ],
            "unknown_future_section": [{"note": "Keep future note"}],
        },
    )
    pairs = {}
    pairs["heroes"] = {
        "old": hero_source(
            repo / "old-heroes",
            {
                1: {"name": "npc_dota_hero_a", "rare": {"flag": True}},
                2: {"name": "npc_dota_hero_removed"},
            },
        ),
        "new": hero_source(
            tmp_path / "new-heroes",
            {
                1: {"name": "npc_dota_hero_a", "rare": {"flag": False}, "new": [1]},
                3: {"name": "npc_dota_hero_added"},
            },
            patch="7.42a",
        ),
    }
    pairs["game_scripts"] = {
        "old": source(
            repo / "old-game",
            "game-files-manifest/1",
            {"sources/kv.txt": b'"x" "1"\n"x" "2"\n'},
        ),
        "new": source(
            tmp_path / "new-game",
            "game-files-manifest/1",
            {"sources/kv.txt": b'"x" "1"\n"x" "3"\n'},
        ),
    }
    old_item_root = repo / "old-items"
    old_items = {"item_a": {"id": 202, "is_item": True, "name": "item_item_a", "rare_field": [2]}}
    old_aggregate = write(old_item_root / "items.json", old_items)
    pairs["items"] = {
        "old": write(
            old_item_root / "manifest.json",
            {
                "schema": "item-sources/1",
                "items": 1,
                "records": [{"subject": "item_a", "sha256": "0" * 64}],
                "sha256": old_aggregate["sha256"],
            },
        ),
        "new": item_source(tmp_path / "new-items", old_items),
    }
    spec = {
        "schema": delta.SCHEMA,
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "candidate": {"root": str(output), "manifest_sha256": candidate["sha256"]},
        "patchnotes": patchnotes,
        "sources": pairs,
    }
    monkeypatch.setattr(
        delta,
        "BASELINE_MANIFESTS",
        {
            group: {
                "path": str(Path(pair["old"]["path"]).relative_to(repo)),
                "sha256": pair["old"]["sha256"],
            }
            for group, pair in pairs.items()
        },
    )
    monkeypatch.setattr(
        delta,
        "BASELINE_REGISTRY",
        {"path": build["registry"], "sha256": input_hashes[build["registry"]]},
    )
    write(repo / delta.SOURCE_PATH, Path(delta.__file__).read_bytes())
    return spec, repo, facts, manifest


def build(inputs):
    return delta.build_delta(inputs[0], repository_root=inputs[1])


def replace_ref_json(ref, edit):
    value = json.loads(Path(ref["path"]).read_bytes())
    edit(value)
    ref.update(write(Path(ref["path"]), value))


def test_all_notes_all_rows_raw_kv_and_no_admission(inputs):
    spec, repo, facts, _ = inputs
    current = write(repo / "knowledge/mechanics/current.json", {"patch": "7.41f"})
    doc, pins, candidate = build(inputs)
    assert doc["counts"] == {
        "official_notes": 4,
        "candidate_rows": 2,
        "directly_touched_rows": 1,
        "admitted_rows": 0,
    }
    assert {row["review_id"] for row in doc["review_queue"]} == {"r1", "r2"}
    assert doc["review_queue"][0]["canonical_sha256"] == delta.canonical_sha(facts["rows"][0])
    assert all(
        row["review_status"] == "pending" and row["admitted"] is False
        for row in doc["review_queue"]
    )
    assert any(note["pointer"].startswith("/neutral_creeps/") for note in doc["official_notes"])
    assert any(
        note["pointer"].startswith("/unknown_future_section/") for note in doc["official_notes"]
    )
    assert doc["capabilities"] == {
        "source_inspection": True,
        "mechanics_admission": False,
        "action_review": False,
        "training": False,
    }
    files = doc["source_comparisons"]["heroes"]["files"]
    assert {row["bytes_status"] for row in files} == {"different", "added", "deleted"}
    changed = next(row for row in files if row["file"] == "sources/hero-1-english.json")
    assert {row["pointer"] for row in changed["json_changes"]} == {
        "/result/data/heroes/0/rare/flag",
        "/result/data/heroes/0/new",
    }
    kv = doc["source_comparisons"]["game_scripts"]["files"][0]
    assert kv["raw_text"]["old"] == '"x" "1"\n"x" "2"\n'
    assert kv["raw_text"]["new"] == '"x" "1"\n"x" "3"\n'
    assert doc["source_comparisons"]["items"]["old"]["historical_response_hashes_verified"] is False
    assert current["sha256"] == hashlib.sha256(Path(current["path"]).read_bytes()).hexdigest()
    assert str(Path(current["path"])) not in pins.inventory
    candidate.verify_unchanged()
    pins.verify()
    assert spec["candidate"]["root"] != str(Path(current["path"]).parent)


@pytest.mark.parametrize("location", ["spec", "patchnotes", "manifest", "candidate"])
def test_rejects_wrong_patch(inputs, location):
    spec, repo, _, manifest = inputs
    if location == "spec":
        spec["target_patch"] = "7.42b"
    elif location == "patchnotes":
        replace_ref_json(spec["patchnotes"], lambda value: value.update(patch_name="7.42"))
    elif location == "manifest":
        replace_ref_json(
            spec["sources"]["heroes"]["new"], lambda value: value.update(source_patch="7.42")
        )
    else:
        name = manifest["build_spec"]["registry"]
        ref = {"path": str(repo / name), "sha256": manifest["input_sha256"][name]}
        replace_ref_json(ref, lambda value: value.update(target_patch="7.41f"))
        manifest["input_sha256"][name] = ref["sha256"]
        spec["candidate"]["manifest_sha256"] = write(
            Path(spec["candidate"]["root"]) / "manifest.json", manifest
        )["sha256"]
    with pytest.raises(ValueError, match="patch|transition"):
        build(inputs)


@pytest.mark.parametrize("raw", [b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":1e999}'])
def test_rejects_duplicate_or_nonfinite_json_even_with_correct_hash(inputs, raw):
    spec = inputs[0]
    ref = spec["sources"]["heroes"]["new"]
    root = Path(ref["path"]).parent
    payload = write(root / "sources/hero-1-english.json", raw)

    def edit(doc):
        for row in doc["records"]:
            if row["file"] == "sources/hero-1-english.json":
                row["sha256"] = payload["sha256"]

    replace_ref_json(ref, edit)
    with pytest.raises(ValueError, match="Duplicate|finite"):
        build(inputs)


def test_hash_missing_and_unlisted_file_rejected(inputs):
    path = (
        Path(inputs[0]["sources"]["heroes"]["new"]["path"]).parent / "sources/hero-1-english.json"
    )
    original = path.read_bytes()
    path.write_bytes(b"{}")
    with pytest.raises(ValueError, match="digest"):
        build(inputs)
    path.unlink()
    with pytest.raises(ValueError, match="regular canonical file"):
        build(inputs)
    path.write_bytes(original)
    path.with_name("undeclared.json").write_text("{}")
    with pytest.raises(ValueError, match="inventory"):
        build(inputs)


def test_directory_addition_after_build_rejected_at_publication(inputs):
    _, pins, _ = build(inputs)
    root = Path(inputs[0]["sources"]["heroes"]["new"]["path"]).parent
    (root / "late.json").write_text("{}")
    with pytest.raises(ValueError, match="inventory changed"):
        pins.verify()


def test_duplicate_manifest_record_rejected(inputs):
    ref = inputs[0]["sources"]["heroes"]["new"]
    replace_ref_json(ref, lambda doc: doc["records"].append(dict(doc["records"][0])))
    with pytest.raises(ValueError, match="Duplicate"):
        build(inputs)


def test_all_3292_candidate_rows_remain_in_queue(inputs):
    spec, _, facts, manifest = inputs
    rows = [
        {"review_id": str(i), "subject": "skill_a", "decision": "accept", "extra": [i]}
        for i in range(3292)
    ]
    facts.update(
        rows=rows,
        counts={
            "rows": len(rows),
            "decisions": dict(Counter(row["decision"] for row in rows)),
            "retired_rows": 0,
        },
    )
    root = Path(spec["candidate"]["root"])
    manifest["output_sha256"]["facts-v27.json"] = write(root / "facts-v27.json", facts)["sha256"]
    spec["candidate"]["manifest_sha256"] = write(root / "manifest.json", manifest)["sha256"]
    doc, _, _ = build(inputs)
    assert len(doc["review_queue"]) == 3292
    assert len({row["review_id"] for row in doc["review_queue"]}) == 3292
    assert [row["canonical_sha256"] for row in doc["review_queue"]] == [
        delta.canonical_sha(row) for row in rows
    ]
    assert doc["counts"]["admitted_rows"] == 0


def test_json_semantics_cover_types_arrays_escaped_keys_and_formatting():
    old = {"a/b~": [True, {"not_preselected": 1}], "z": 0}
    new = {"a/b~": [1, {"not_preselected": 2}, None], "added": []}
    changes = delta.json_changes(old, new)
    assert {row["pointer"] for row in changes} == {
        "/a~1b~0/0",
        "/a~1b~0/1/not_preselected",
        "/a~1b~0/2",
        "/z",
        "/added",
    }
    assert delta.json_changes({"x": 1, "y": 2}, {"y": 2, "x": 1}) == []


def test_itemlist_direct_id_link_and_unknown_bear_are_not_guessed(inputs):
    spec = inputs[0]
    ref = spec["sources"]["items"]["new"]
    payload = write(
        Path(ref["path"]).parent / "sources/itemlist-english.json",
        {
            "result": {
                "data": {
                    "itemabilities": [
                        {"id": 1942, "name": "item_sling_grenade"},
                        {"id": 202, "name": "item_item_a"},
                    ]
                }
            }
        },
    )
    replace_ref_json(
        ref,
        lambda doc: doc["records"].append(
            {"file": "sources/itemlist-english.json", "sha256": payload["sha256"]}
        ),
    )
    replace_ref_json(
        spec["patchnotes"],
        lambda doc: doc.update(
            items=[{"ability_id": 1942, "ability_notes": [{"note": "Changed item"}]}],
            heroes=[
                {
                    "hero_id": 1961,
                    "abilities": [{"ability_id": 1888, "ability_notes": [{"note": "Bear spell"}]}],
                }
            ],
        ),
    )
    doc, _, _ = build(inputs)
    notes = {note["note"]: note for note in doc["official_notes"]}
    assert notes["Changed item"]["direct_subjects"] == ["sling_grenade"]
    assert notes["Bear spell"]["identity_status"] == "unresolved"
    assert notes["Bear spell"]["direct_subjects"] == []


def test_same_json_with_different_whitespace_is_not_full_byte_equal(inputs):
    spec = inputs[0]
    ref = spec["sources"]["items"]["new"]
    path = Path(ref["path"]).parent / "items.json"
    value = json.loads(path.read_text())
    updated = write(path, json.dumps(value, indent=2).encode())
    replace_ref_json(ref, lambda doc: doc["records"][0].update(sha256=updated["sha256"]))
    doc, _, _ = build(inputs)
    row = doc["source_comparisons"]["items"]["files"][0]
    assert row["bytes_status"] == "different" and row["json_semantically_equal"] is True


@pytest.mark.parametrize(
    "name", ["../outside.json", "/tmp/outside.json", "sources/../outside.json"]
)
def test_manifest_path_escape_rejected(inputs, name):
    ref = inputs[0]["sources"]["heroes"]["new"]
    replace_ref_json(ref, lambda doc: doc["records"][0].update(file=name))
    with pytest.raises(ValueError, match="canonical relative"):
        build(inputs)


@pytest.mark.parametrize("failure", ["count", "language", "detail", "missing"])
def test_hero_bilingual_identity_and_complete_inventory(inputs, failure):
    ref = inputs[0]["sources"]["heroes"]["new"]
    root = Path(ref["path"]).parent
    if failure == "count":
        replace_ref_json(ref, lambda doc: doc.update(heroes=99))
    else:
        name = (
            "sources/herolist-schinese.json"
            if failure == "language"
            else "sources/hero-1-english.json"
        )
        path = root / name
        if failure == "missing":
            path.unlink()
            replace_ref_json(
                ref,
                lambda doc: doc.update(
                    records=[row for row in doc["records"] if row["file"] != name]
                ),
            )
        else:
            doc = json.loads(path.read_text())
            doc["result"]["data"]["heroes"][0]["id"] = 99
            updated = write(path, doc)
            replace_ref_json(
                ref,
                lambda doc: [
                    row.update(sha256=updated["sha256"])
                    for row in doc["records"]
                    if row["file"] == name
                ],
            )
    with pytest.raises(ValueError, match="Hero|hero"):
        build(inputs)


def test_group_schema_mismatch_rejected(inputs):
    ref = inputs[0]["sources"]["heroes"]["new"]
    replace_ref_json(ref, lambda doc: doc.update(schema="game-files-manifest/1"))
    with pytest.raises(ValueError, match="schema.*group"):
        build(inputs)


def test_unregistered_old_snapshot_rejected_despite_null_source_patch(inputs):
    ref = inputs[0]["sources"]["heroes"]["old"]
    replace_ref_json(ref, lambda doc: doc.update(source_patch=None, note="different snapshot"))
    with pytest.raises(ValueError, match="registered 7.42 baseline"):
        build(inputs)


def test_changed_repository_delta_producer_rejected(inputs):
    (inputs[1] / delta.SOURCE_PATH).write_text("# unrelated implementation")
    with pytest.raises(ValueError, match="Loaded delta producer"):
        build(inputs)


def replace_payload(ref, name, edit):
    path = Path(ref["path"]).parent / name
    value = json.loads(path.read_bytes())
    edit(value)
    updated = write(path, value)

    def update_record(doc):
        for record in doc["records"]:
            if record["file"] == name:
                record["sha256"] = updated["sha256"]
                if "bytes" in record:
                    record["bytes"] = path.stat().st_size

    replace_ref_json(ref, update_record)


@pytest.mark.parametrize(
    "failure", ["count", "missing_subject", "duplicate_subject", "duplicate_id"]
)
def test_selected_item_record_population_is_strict(inputs, failure):
    ref = inputs[0]["sources"]["items"]["new"]
    if failure == "count":
        replace_ref_json(ref, lambda doc: doc.update(items=2))
    elif failure == "missing_subject":
        replace_ref_json(ref, lambda doc: doc["records"][1].pop("subject"))
    else:
        root = Path(ref["path"]).parent
        raw = json.loads((root / "sources/item-202-english.json").read_text())
        subject = "item_a" if failure == "duplicate_subject" else "item_b"
        identifier = 203 if failure == "duplicate_subject" else 202
        raw["result"]["data"]["items"][0].update(id=identifier, name="item_" + subject)
        extra = write(root / "sources/extra-item.json", raw)
        replace_ref_json(
            ref,
            lambda doc: doc["records"].append(
                {
                    "file": "sources/extra-item.json",
                    "sha256": extra["sha256"],
                    "subject": subject,
                    "item_id": identifier,
                }
            ),
        )
    with pytest.raises(ValueError, match="item count|subject/ID"):
        build(inputs)


@pytest.mark.parametrize("failure", ["id", "name", "multiple_objects", "aggregate_value"])
def test_item_aggregate_requires_complete_matching_raw_object(inputs, failure):
    ref = inputs[0]["sources"]["items"]["new"]
    if failure == "aggregate_value":
        replace_payload(ref, "items.json", lambda doc: doc["item_a"].update(rare_field=[3]))
    else:

        def edit(doc):
            items = doc["result"]["data"]["items"]
            if failure == "multiple_objects":
                items.append(dict(items[0]))
            elif failure == "id":
                items[0]["id"] = 203
            else:
                items[0]["name"] = "item_different"

        replace_payload(ref, "sources/item-202-english.json", edit)
    with pytest.raises(ValueError, match="identity differs|complete raw object"):
        build(inputs)


def test_missing_item_detail_is_not_hidden_by_valid_aggregate_and_hashes(inputs):
    ref = inputs[0]["sources"]["items"]["new"]
    (Path(ref["path"]).parent / "sources/item-202-english.json").unlink()
    replace_ref_json(ref, lambda doc: doc.update(records=[doc["records"][0]]))
    with pytest.raises(ValueError, match="do not cover aggregate"):
        build(inputs)


def add_item_catalog(ref, rows):
    path = Path(ref["path"]).parent / "sources/itemlist-english.json"
    payload = write(path, {"result": {"data": {"itemabilities": rows}}})
    replace_ref_json(
        ref,
        lambda doc: doc["records"].append(
            {
                "file": "sources/itemlist-english.json",
                "sha256": payload["sha256"],
            }
        ),
    )


@pytest.mark.parametrize("failure", ["duplicate_id", "duplicate_name", "conflict", "missing"])
def test_item_catalog_rejects_identity_duplicates_and_selected_conflicts(inputs, failure):
    ref = inputs[0]["sources"]["items"]["new"]
    rows = [{"id": 202, "name": "item_item_a"}]
    if failure == "duplicate_id":
        rows.append({"id": 202, "name": "item_other"})
    elif failure == "duplicate_name":
        rows.append({"id": 203, "name": "item_item_a"})
    elif failure == "conflict":
        rows[0]["name"] = "item_other"
    else:
        rows = [{"id": 203, "name": "item_other"}]
    add_item_catalog(ref, rows)
    with pytest.raises(ValueError, match="catalog identity|conflicts with catalog"):
        build(inputs)


def test_item_catalog_does_not_require_or_claim_all_catalog_details(inputs):
    ref = inputs[0]["sources"]["items"]["new"]
    add_item_catalog(ref, [{"id": 202, "name": "item_item_a"}, {"id": 203, "name": "item_other"}])
    doc, _, _ = build(inputs)
    coverage = doc["source_comparisons"]["items"]["new"]["selected_item_collection"]
    assert coverage == {
        "selected_detail_count": 1,
        "catalog_item_count": 2,
        "aggregate_matches_complete_detail_objects": True,
        "selection_scope": "explicit_selected_subjects",
        "full_item_detail_inventory_verified": False,
    }


@pytest.mark.parametrize("wrong_hash", [False, True])
def test_explicit_item_catalog_probe_is_pinned_metadata(inputs, wrong_hash):
    ref = inputs[0]["sources"]["items"]["new"]
    add_item_catalog(ref, [{"id": 202, "name": "item_item_a"}])
    root = Path(ref["path"]).parent
    raw = (root / "sources/itemlist-english.json").read_bytes()
    probe = write(
        root / "catalog-probe.json",
        {
            "file": "sources/itemlist-english.json",
            "bytes": len(raw),
            "status": 200,
            "sha256": "0" * 64 if wrong_hash else hashlib.sha256(raw).hexdigest(),
            "valid_json": True,
        },
    )
    replace_ref_json(
        ref,
        lambda doc: doc["records"].append(
            {
                "file": "catalog-probe.json",
                "sha256": probe["sha256"],
                "purpose": "HTTP catalog probe metadata",
            }
        ),
    )
    if wrong_hash:
        with pytest.raises(ValueError, match="probe metadata differs"):
            build(inputs)
    else:
        doc, _, _ = build(inputs)
        coverage = doc["source_comparisons"]["items"]["new"]["selected_item_collection"]
        assert coverage["selected_detail_count"] == coverage["catalog_item_count"] == 1
        assert coverage["full_item_detail_inventory_verified"] is False
