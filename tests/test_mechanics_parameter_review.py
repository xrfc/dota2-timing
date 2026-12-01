"""Parameter sources are reconciled only while complete source semantics stay intact."""

import hashlib
import json
from copy import deepcopy
from pathlib import Path

import pytest

from dota_items.data import mechanics_parameter_review as review
from dota_items.data.mechanics_patch_continuity import canonical_sha256
from dota_items.data.mechanics_source_blocks import ability_definition_blocks
from dota_items.data.patch_asset_evidence import EvidencePins


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode()
    path.write_bytes(raw)
    return {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()}


@pytest.fixture
def scenario(tmp_path, monkeypatch):
    cases = deepcopy(review.CASES)

    def make(name="gyrocopter_flak_cannon", *, nested=False):
        case = deepcopy(cases[name])
        case["note_pointer"] = "/heroes/0/abilities/0/ability_notes/0/note"
        monkeypatch.setattr(review, "CASES", {name: case})
        field, parameter = (
            ("cooldowns", "AbilityCooldown")
            if case["category"] == "cooldown"
            else ("mana_costs", "AbilityManaCost")
        )
        owner = "npc_dota_hero_test"
        proof = {
            "kind": "hero",
            "hero_ids": [case["hero_id"]],
            "source_equivalent": False,
            "reasons": ["raw_record_changed", "script_block_changed"],
            "raw_source_refs": [],
            "script_source_refs": [],
        }
        for phase in ("old", "new"):
            for language in ("english", "schinese"):
                record = {
                    "id": 1001,
                    "name": name,
                    "desc_loc": "A complete description."
                    if language == "english"
                    else "完整描述。",
                    "notes_loc": ["Conditions remain in force."],
                    "behavior": {"channeled": False, "requires_scepter": False},
                    field: deepcopy(case[phase]),
                    "special_values": [
                        {"name": parameter, "values_float": deepcopy(case[phase])},
                        {"name": "other", "values_float": [7], "flags": ["unchanged"]},
                    ],
                }
                doc = {
                    "result": {
                        "data": {
                            "heroes": [
                                {"id": case["hero_id"], "name": owner, "abilities": [record]}
                            ]
                        }
                    }
                }
                proof["raw_source_refs"].append(
                    {
                        **write(tmp_path / f"{phase}-{language}.json", doc),
                        "phase": phase,
                        "language": language,
                        "pointer": "/result/data/heroes/0/abilities/0",
                        "record_sha256": canonical_sha256(record),
                    }
                )
            literal = " ".join(map(str, case[phase]))
            scalar = f'"{parameter}" "{literal}"'
            if nested:
                scalar = f'"AbilityValues" {{ "{parameter}" {{ "value" "{literal}" }} }}'
            text = (
                f'"DOTAHeroes" {{ "{owner}" {{ "AbilityDefinitions" {{ "{name}" {{ '
                f'"AbilityBehavior" "UNCHANGED" {scalar} "Effect" {{ "Value" "7" }} '
                "} } } }"
            )
            block = ability_definition_blocks(text)[0]
            proof["script_source_refs"].append(
                {
                    **write(tmp_path / f"{phase}.txt", text.encode()),
                    "phase": phase,
                    "block_sha256": canonical_sha256(block),
                }
            )
        notes = {
            "heroes": [
                {
                    "hero_id": case["hero_id"],
                    "abilities": [
                        {"ability_id": 1001, "ability_notes": [{"note": case["note_text"]}]}
                    ],
                }
            ]
        }
        note_ref = write(tmp_path / "notes.json", notes)
        # The historical continuity stores this particular reference relative to the repo.
        note_ref["path"] = "notes.json"
        scope = {
            "pointer": case["note_pointer"],
            "subjects": [name],
            "hero_ids": [],
            "mechanisms": [],
            "capability_blocks": [],
            "scope_status": "resolved",
            "classification": "parameter_change",
            "note_sha256": hashlib.sha256(case["note_text"].encode()).hexdigest(),
        }
        rows = []
        for rid, mechanism in case["rows"].items():
            baseline = {
                "review_id": rid,
                "subject": name,
                "mechanism": mechanism,
                "candidate_usable": True,
                "user_approved_for_patch": False,
                "condition": {"context": "base", "requires_scepter": False},
                "quotes": ["An existing claim with unchanged limitations."],
                "extra_old_metadata": {"preserve": True},
            }
            rows.append(
                {
                    "review_id": rid,
                    "subject": name,
                    "mechanism": mechanism,
                    "review_lane": "engineering_review_required",
                    "baseline_row": baseline,
                    "baseline_row_sha256": canonical_sha256(baseline),
                    "baseline_candidate_usable": True,
                    "baseline_user_approved_for_patch": False,
                    "source_evidence": proof,
                    "source_equivalent": False,
                    "blockers": [
                        "official_note_scope_requires_review",
                        "raw_record_changed",
                        "script_block_changed",
                    ],
                    "engineering_continuity": {
                        "continuous": True,
                        "dependencies": [],
                        "impact_note_pointers": [],
                        "reasons": [],
                        "required": False,
                    },
                    "target_user_approved_for_patch": False,
                    "mechanics_admitted": False,
                    "reuse_eligible": False,
                    "impact_note_pointers": [case["note_pointer"]],
                }
            )
        rows.append(
            {
                "review_id": "outside",
                "subject": "outside",
                "review_lane": "engineering_review_required",
            }
        )
        continuity = {
            "schema": "mechanics-patch-continuity/1",
            "baseline_patch": "7.42",
            "target_patch": "7.42a",
            "formal_use_allowed": False,
            "action_review_allowed": False,
            "training_allowed": False,
            "patch_verified": False,
            "summary": {"review_lanes": {"engineering_review_required": len(rows)}},
            "rows": rows,
            "impact_scope": {
                "schema": "mechanics-patch-impact-scope/1",
                "baseline_patch": "7.42",
                "target_patch": "7.42a",
                "patchnotes": note_ref,
                "notes": [scope],
            },
        }
        return continuity

    return make


def build(doc, root, *, pins=None):
    return review.build_parameter_review(doc, pins=pins or EvidencePins(), repository_root=root)


def raw_ref(doc, phase="new", language="english"):
    return next(
        x
        for x in doc["rows"][0]["source_evidence"]["raw_source_refs"]
        if x["phase"] == phase and x["language"] == language
    )


def edit_api(doc, edit):
    ref = raw_ref(doc)
    path = Path(ref["path"])
    value = json.loads(path.read_bytes())
    hero = value["result"]["data"]["heroes"][0]
    edit(hero, hero["abilities"][0])
    ref.update(write(path, value))
    ref["record_sha256"] = canonical_sha256(hero["abilities"][0])


def edit_kv(doc, edit):
    ref = next(
        x for x in doc["rows"][0]["source_evidence"]["script_source_refs"] if x["phase"] == "new"
    )
    path = Path(ref["path"])
    text = edit(path.read_text())
    ref.update(write(path, text.encode()))
    ref["block_sha256"] = canonical_sha256(ability_definition_blocks(text)[0])


def edit_notes(doc, root, edit):
    ref = doc["impact_scope"]["patchnotes"]
    path = root / ref["path"]
    value = json.loads(path.read_bytes())
    edit(value)
    ref.update(write(path, value))
    text = value["heroes"][0]["abilities"][0]["ability_notes"][0]["note"]
    doc["impact_scope"]["notes"][0]["note_sha256"] = hashlib.sha256(text.encode()).hexdigest()


@pytest.mark.parametrize(
    "name", ["gyrocopter_flak_cannon", "shadow_shaman_shackles", "snapfire_lil_shredder"]
)
@pytest.mark.parametrize("nested", [False, True])
def test_complete_parameter_proof_preserves_old_rows_and_closed_gates(
    scenario, tmp_path, name, nested
):
    doc = scenario(name, nested=nested)
    before = deepcopy(doc)
    pins = EvidencePins()
    result = build(doc, tmp_path, pins=pins)
    assert doc == before
    assert result["summary"]["engineering_rows_outside_this_review"] == 1
    assert result["summary"]["production_labels_changed"] == 0
    assert result["verification"]["source_files_rechecked"] == len(pins.inventory) == 7
    assert result["verification"]["complete_api_objects_rechecked"] == 4
    assert result["verification"]["complete_kv_blocks_rechecked"] == 2
    assert result["source_refs"]["patchnotes"]["path"] == str(tmp_path / "notes.json")
    subject = result["subjects"][0]
    assert len(subject["complete_api_objects"]) == 4
    assert len(subject["complete_kv_blocks"]) == 2
    assert subject["parameter_sources_verified"] is True
    for output, original in zip(result["rows"], doc["rows"], strict=False):
        assert output["original_continuity_row"] == original
        assert output["original_blockers"] == output["effective_blockers"] == original["blockers"]
        assert output["original_continuity_row"] is not original
        assert output["reuse_eligible"] is output["mechanics_admitted"] is False
    for output in [result, subject, *result["rows"]]:
        assert all(output[key] is False for key in review.CLOSED_CAPABILITIES)
    assert all(row["runtime_verified"] is False for row in result["rows"])


@pytest.mark.parametrize(
    "edit",
    [
        lambda h, a: a.update(desc_loc="Different targeting center."),
        lambda h, a: a["behavior"].update(requires_scepter=True),
        lambda h, a: a["notes_loc"].append("New immunity rule."),
        lambda h, a: a.update(unknown_new_effect=True),
        lambda h, a: a["special_values"][1].update(values_float=[8]),
        lambda h, a: a["special_values"][0].update(values_float=[25]),
        lambda h, a: a["special_values"].append(deepcopy(a["special_values"][0])),
        lambda h, a: a.update(cooldowns=[True]),
        lambda h, a: a.update(cooldowns=[24.0]),
        lambda h, a: a.update(id=1002),
        lambda h, a: h.update(id=99),
        lambda h, a: h.update(name="npc_dota_hero_other"),
        lambda h, a: h["abilities"].append(deepcopy(a)),
    ],
    ids=[
        "description",
        "condition",
        "note",
        "new-field",
        "other-value",
        "mirror-value",
        "mirror-duplicate",
        "bool",
        "float",
        "ability-id",
        "hero-id",
        "owner",
        "duplicate-ability",
    ],
)
def test_resigning_api_does_not_permit_extra_semantics_or_identity_drift(scenario, tmp_path, edit):
    doc = scenario()
    edit_api(doc, edit)
    with pytest.raises(ValueError):
        build(doc, tmp_path)


@pytest.mark.parametrize(
    "edit",
    [
        lambda text: text.replace('"Value" "7"', '"Value" "8"'),
        lambda text: text.replace('"UNCHANGED"', '"CHANGED_TARGET_RULE"'),
        lambda text: text.replace(
            '"AbilityCooldown" "24"', '"AbilityCooldown" "24" "AbilityCooldown" "24"'
        ),
        lambda text: text.replace(
            '"AbilityCooldown" "24"', '"AbilityValues" { "AbilityCooldown" { "value" "24" } }'
        ),
        lambda text: text.replace('"AbilityCooldown" "24"', '"AbilityCooldown" "23"'),
        lambda text: text.replace("npc_dota_hero_test", "npc_dota_hero_other"),
        lambda text: text + " " + text,
    ],
    ids=[
        "other-value",
        "behavior",
        "duplicate-scalar",
        "moved-scalar",
        "wrong-value",
        "owner",
        "duplicate-definition",
    ],
)
def test_resigning_kv_does_not_permit_other_changes(scenario, tmp_path, edit):
    doc = scenario()
    edit_kv(doc, edit)
    with pytest.raises(ValueError):
        build(doc, tmp_path)


@pytest.mark.parametrize(
    "edit",
    [
        lambda value: value["heroes"][0].update(hero_id=99),
        lambda value: value["heroes"][0]["abilities"][0].update(ability_id=999),
        lambda value: value["heroes"][0]["abilities"][0]["ability_notes"][0].update(
            note="Cooldown decreased from 25s to 23s"
        ),
    ],
    ids=["hero", "ability", "numbers"],
)
def test_resigned_official_note_must_match_registered_identity_and_text(scenario, tmp_path, edit):
    doc = scenario()
    edit_notes(doc, tmp_path, edit)
    with pytest.raises(ValueError):
        build(doc, tmp_path)


@pytest.mark.parametrize("field", ["subjects", "hero_ids", "mechanisms"])
def test_additional_matching_scope_is_not_hidden_by_direct_note(scenario, tmp_path, field):
    doc = scenario()
    edit_notes(doc, tmp_path, lambda value: value.update(extra="Another official change."))
    scope = deepcopy(doc["impact_scope"]["notes"][0])
    scope.update(
        pointer="/extra",
        note_sha256=hashlib.sha256(b"Another official change.").hexdigest(),
        subjects=[],
        hero_ids=[],
        mechanisms=[],
    )
    scope[field] = {
        "subjects": ["gyrocopter_flak_cannon"],
        "hero_ids": [72],
        "mechanisms": ["aoe_damage"],
    }[field]
    doc["impact_scope"]["notes"].append(scope)
    with pytest.raises(ValueError, match="Additional parameter note scope"):
        build(doc, tmp_path)


@pytest.mark.parametrize(
    "key", ["target_user_approved_for_patch", "mechanics_admitted", "reuse_eligible"]
)
def test_existing_effective_capabilities_cannot_be_promoted(scenario, tmp_path, key):
    doc = scenario()
    doc["rows"][0][key] = True
    with pytest.raises(ValueError, match="changed capabilities"):
        build(doc, tmp_path)


def test_historical_user_approval_is_preserved_without_target_approval(scenario, tmp_path):
    doc = scenario()
    old = doc["rows"][0]
    old["baseline_row"]["user_approved_for_patch"] = True
    old["baseline_user_approved_for_patch"] = True
    old["baseline_row_sha256"] = canonical_sha256(old["baseline_row"])
    result = build(doc, tmp_path)
    assert result["rows"][0]["original_continuity_row"]["baseline_user_approved_for_patch"] is True
    assert result["rows"][0]["target_user_approval"] is False
    assert result["summary"]["new_user_approvals"] == 0


@pytest.mark.parametrize(
    "mutation",
    [
        "baseline-digest",
        "extra-dependency",
        "missing-row",
        "unknown-row",
        "duplicate-row",
        "extra-blocker",
        "summary",
    ],
)
def test_original_inventory_conditions_and_blockers_are_bound(scenario, tmp_path, mutation):
    doc = scenario()
    row = doc["rows"][0]
    if mutation == "baseline-digest":
        row["baseline_row"]["condition"]["requires_scepter"] = True
    elif mutation == "extra-dependency":
        row["engineering_continuity"]["dependencies"].append({"subject": "another"})
    elif mutation == "missing-row":
        doc["rows"].pop(0)
    elif mutation == "unknown-row":
        row["review_id"] = "unregistered"
    elif mutation == "duplicate-row":
        doc["rows"].append(deepcopy(row))
    elif mutation == "extra-blocker":
        row["blockers"].append("unresolved_condition")
    else:
        doc["summary"]["review_lanes"]["engineering_review_required"] += 1
    with pytest.raises(ValueError):
        build(doc, tmp_path)


@pytest.mark.parametrize(
    "pointer",
    [
        "/result/data/heroes/0/abilities/-1",
        "/result/data/heroes/0/abilities/00",
        "/result/data/heroes/0/abilities/0/cooldowns",
        "/result/data/heroes/0/abilities/99",
    ],
)
def test_api_selector_must_address_complete_unambiguous_ability(scenario, tmp_path, pointer):
    doc = scenario()
    raw_ref(doc)["pointer"] = pointer
    with pytest.raises(ValueError):
        build(doc, tmp_path)


@pytest.mark.parametrize(
    "kind",
    [
        "incomplete-api",
        "duplicate-language",
        "duplicate-kv",
        "record-digest",
        "block-digest",
        "note-digest",
    ],
)
def test_reference_matrices_and_object_hashes_are_rechecked(scenario, tmp_path, kind):
    doc = scenario()
    proof = doc["rows"][0]["source_evidence"]
    if kind == "incomplete-api":
        proof["raw_source_refs"].pop()
    elif kind == "duplicate-language":
        proof["raw_source_refs"][-1]["language"] = "english"
    elif kind == "duplicate-kv":
        proof["script_source_refs"][-1]["phase"] = "old"
    elif kind == "record-digest":
        raw_ref(doc)["record_sha256"] = "0" * 64
    elif kind == "block-digest":
        proof["script_source_refs"][0]["block_sha256"] = "0" * 64
    else:
        doc["impact_scope"]["notes"][0]["note_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        build(doc, tmp_path)


def test_changed_source_bytes_cannot_be_hidden_by_old_ref(scenario, tmp_path):
    doc = scenario()
    Path(raw_ref(doc)["path"]).write_text("{}")
    with pytest.raises(ValueError, match="digest mismatch"):
        build(doc, tmp_path)


@pytest.mark.parametrize("kind", ["symlink", "outside", "traversal"])
def test_sources_must_remain_canonical_and_inside_repository(scenario, tmp_path, kind):
    doc = scenario()
    ref = raw_ref(doc)
    target = Path(ref["path"])
    if kind == "symlink":
        link = tmp_path / "alias.json"
        link.symlink_to(target)
        ref["path"] = str(link)
    elif kind == "outside":
        ref["path"] = str(tmp_path.parent / "unrelated.json")
    else:
        ref["path"] = str(tmp_path / "nested" / ".." / target.name)
    with pytest.raises(ValueError):
        build(doc, tmp_path)


def test_final_pins_reject_source_drift_during_build(scenario, tmp_path):
    doc = scenario()

    class DriftingPins(EvidencePins):
        def verify(self):
            Path(raw_ref(doc)["path"]).write_text("{}")
            super().verify()

    with pytest.raises(ValueError, match="changed before publication"):
        build(doc, tmp_path, pins=DriftingPins())
