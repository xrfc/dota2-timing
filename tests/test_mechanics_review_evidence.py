"""Small source fixtures exercise evidence integrity, not gameplay conclusions."""

import hashlib
import json
from copy import deepcopy

import pytest

from dota_items.data.mechanics_patch_continuity import canonical_sha256
from dota_items.data.mechanics_review_evidence import (
    _Evidence,
    _leaves,
    _pointer,
    verify_review_evidence,
)
from dota_items.data.mechanics_source_blocks import ability_definition_blocks, keyvalue_tokens
from dota_items.data.patch_asset_evidence import EvidencePins


@pytest.fixture
def batch(tmp_path):
    refs = {}

    def write(name, payload):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = (
            payload.encode()
            if isinstance(payload, str)
            else json.dumps(payload, ensure_ascii=False).encode()
        )
        path.write_bytes(raw)
        ref = {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()}
        refs[str(path)] = ref["sha256"]
        return ref

    names = ("nyx_assassin_jolt", "omniknight_purification", "riki_innate_backstab")
    mechanisms = ("unit_target_spell", "aoe_damage", "attack_modifier")
    owners = ("npc_dota_hero_nyx_assassin", "npc_dota_hero_omniknight", "npc_dota_hero_riki")
    ids = (88, 57, 32)
    review_ids = ("nyx:unit_target", "omni:aoe", "audit:riki_innate_backstab:attack_modifier:base")
    original_rows, raw_data, kv_data = [], {}, {}
    baseline_rows = []
    for name, mechanism, owner, hero_id, rid in zip(
        names, mechanisms, owners, ids, review_ids, strict=True
    ):
        raw_data[name], kv_data[name] = {}, {}
        for phase in ("old", "new"):
            for language in ("english", "schinese"):
                record = {
                    "name": name,
                    "desc_loc": "Attack tied to agility.",
                    "behavior": "8",
                    "target_team": 2,
                    "target_type": 19,
                    "special_values": [
                        {"name": "first", "value": 1},
                        {"name": "second", "value": 2},
                    ],
                }
                if name == names[0] and phase == "new" and language == "schinese":
                    record["desc_loc"] = "对目标施放。"
                hero = {
                    "id": hero_id,
                    "name": owner,
                    "abilities": [record],
                    "agi_gain": 1.7 if phase == "old" else 1.5,
                    "agi_base": 30 if phase == "old" else 26,
                    "primary_attr": 1,
                    "damage_min": 52,
                    "damage_max": 56,
                    "armor": 5,
                }
                # A true, same-valued sibling proves that belonging to a file is insufficient.
                hero["abilities"].append({"name": "sibling", "desc_loc": record["desc_loc"]})
                source = write(
                    f"{phase}/hero-{hero_id}-{language}.json",
                    {"result": {"data": {"heroes": [hero]}}},
                )
                raw_data[name][phase, language] = (
                    {
                        **source,
                        "phase": phase,
                        "language": language,
                        "pointer": "/result/data/heroes/0/abilities/0",
                        "record_sha256": canonical_sha256(record),
                    },
                    record,
                )
            agility = "1.7" if phase == "old" else "1.5"
            base = "30" if phase == "old" else "26"
            if hero_id == 88:
                agility, base = "1.7", "30"
            text = (
                f'"DOTAHeroes" {{ "{owner}" {{ "AttributeAgilityGain" "{agility}" '
                f'"AttributeBaseAgility" "{base}" "AttributePrimary" "DOTA_ATTRIBUTE_AGILITY" '
                '"AttackDamageMin" "52" "AttackDamageMax" "56" '
                f'"AbilityDefinitions" {{ "{name}" {{ '
                '"AbilityBehavior" "DOTA_ABILITY_BEHAVIOR_UNIT_TARGET" '
                '"AbilityUnitTargetTeam" "DOTA_UNIT_TARGET_TEAM_ENEMY" '
                '"AbilityUnitTargetType" "DOTA_UNIT_TARGET_HERO" '
                '"AbilityValues" { "max_mana_as_damage_pct" { "value" "20" } '
                '"mana_burn_pct" { "value" "12" } } } } } }'
            )
            source = write(f"{phase}/{owner}.txt", text)
            block = ability_definition_blocks(text)[0]
            kv_data[name][phase] = (
                {**source, "phase": phase, "block_sha256": canonical_sha256(block)},
                block,
            )
        baseline = {
            "review_id": rid,
            "subject": name,
            "mechanism": mechanism,
            "basis": "two_ai",
            "candidate_usable": True,
            "user_approved_for_patch": False,
            "condition": {"context": "base", "preserve_extra": ["old constraint"]},
            "quotes": ["Damage depends on own agility."],
        }
        baseline_rows.append(baseline)
        raw_refs = [ref for ref, _ in raw_data[name].values()]
        kv_refs = [ref for ref, _ in kv_data[name].values()]
        localized = hero_id == 88
        blockers = ["raw_record_changed"] if localized else ["official_note_scope_requires_review"]
        original_rows.append(
            {
                "review_id": rid,
                "subject": name,
                "mechanism": mechanism,
                "baseline_row": baseline,
                "baseline_row_sha256": canonical_sha256(baseline),
                "blockers": blockers,
                "baseline_candidate_usable": True,
                "baseline_user_approved_for_patch": False,
                "source_equivalent": not localized,
                "review_lane": "engineering_review_required",
                "engineering_continuity": {"continuous": True, "impact_note_pointers": []},
                "impact_note_pointers": []
                if localized
                else [f"/heroes/{0 if hero_id == 57 else 1}/hero_notes/0/note"],
                "source_evidence": {
                    "hero_ids": [hero_id],
                    "kind": "hero",
                    "raw_source_refs": raw_refs,
                    "script_source_refs": kv_refs,
                    "source_equivalent": not localized,
                    "reasons": ["raw_record_changed"] if localized else [],
                },
            }
        )
    baseline_ref = write("baseline.json", {"rows": baseline_rows})
    note_texts = ["Agility Gain decreased from 1.7 to 1.5", "Base Agility decreased from 30 to 26"]
    notes_ref = write(
        "notes.json",
        {
            "heroes": [
                {"hero_id": hid, "hero_notes": [{"note": text}]}
                for hid, text in zip((57, 32), note_texts, strict=True)
            ]
        },
    )
    scopes = [
        {
            "pointer": f"/heroes/{index}/hero_notes/0/note",
            "subjects": [],
            "hero_ids": [hid],
            "mechanisms": [],
            "capability_blocks": [],
            "scope_status": "resolved",
            "note_sha256": hashlib.sha256(text.encode()).hexdigest(),
        }
        for index, (hid, text) in enumerate(zip((57, 32), note_texts, strict=True))
    ]
    scope = {"patchnotes": notes_ref, "notes": scopes}
    scope_ref = write("scope.json", scope)
    continuity = {
        "schema": "mechanics-patch-continuity/1",
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "formal_use_allowed": False,
        "action_review_allowed": False,
        "training_allowed": False,
        "impact_scope": scope,
        "rows": original_rows,
    }
    continuity_ref = write("continuity.json", continuity)
    triage = {
        "recommended_batches": [
            {"priority": 1, "review_ids": [review_ids[0]]},
            {"priority": 2, "review_ids": []},
            {"priority": 3, "review_ids": list(review_ids[1:])},
        ]
    }
    triage_ref = write("triage.json", triage)
    vocab = {
        "mechanisms": [{"id": m, "definition": "Preserve original category."} for m in mechanisms]
    }
    vocab_ref = write("vocab.json", vocab)
    common = {
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "formal_use_allowed": False,
        "action_review_allowed": False,
        "training_allowed": False,
    }
    localization = {
        **common,
        "schema": "mechanics-localization-evidence-preparation/1",
        "target_user_approved_for_patch": False,
        "input": {
            "continuity": continuity_ref,
            "registered_scope": scope_ref,
            "official_patchnotes": notes_ref,
            "triage": triage_ref,
            "vocabulary": vocab_ref,
        },
        "rows": [],
        "subjects": [],
    }
    attribute = {
        **common,
        "schema": "patch742a-attribute-scope-engineering-review/1",
        "target_user_approval": False,
        "patch_admission_allowed": False,
        "new_collection_performed": False,
        "tracked_files_modified": False,
        "selection_ref": {**triage_ref, "pointer": "/recommended_batches/2/review_ids"},
        "selected_review_ids": list(review_ids[1:]),
        "rows": [],
        "subjects": {},
        "hero_parameter_evidence": [],
    }

    def fields(records, wanted, phases, *, hero=False):
        result = []
        for (phase, language), (ref, _record) in records.items():
            if phase not in phases:
                continue
            for field in wanted:
                pointer = ("/result/data/heroes/0" if hero else ref["pointer"]) + "/" + field
                value = _pointer(json.loads((tmp_path / ref["path"]).read_text()), pointer)
                result.append(
                    {
                        "path": ref["path"],
                        "sha256": ref["sha256"],
                        "phase": phase,
                        "language": language,
                        "pointer": pointer,
                        "value": value,
                    }
                )
        return result

    for index, old in enumerate(original_rows):
        name, rid, mechanism = old["subject"], old["review_id"], old["mechanism"]
        records, blocks = raw_data[name], kv_data[name]
        row = {
            "review_id": rid,
            "subject": name,
            "mechanism": mechanism,
            "baseline_row": old["baseline_row"],
            "baseline_row_sha256": old["baseline_row_sha256"],
            "original_blockers": old["blockers"],
            "continuity_ref": {**continuity_ref, "pointer": f"/rows/{index}"},
            "formal_use_allowed": False,
            "action_review_allowed": False,
            "training_allowed": False,
            "target_user_approved_for_patch": False,
            "vocabulary_ref": {
                **vocab_ref,
                "pointer": f"/mechanisms/{index}",
                "value": vocab["mechanisms"][index],
            },
        }
        if index == 0:
            new_ref, block = blocks["new"]
            subject = {
                "subject": name,
                "hero_ids": [88],
                "full_raw_objects": [
                    {"phase": p, "language": lang, "ref": ref, "value": record}
                    for (p, lang), (ref, record) in records.items()
                ],
                "complete_kv_blocks": [
                    {"phase": p, "ref": ref, "value": block} for p, (ref, block) in blocks.items()
                ],
                "english_complete_object_equal": True,
                "complete_kv_block_equal": True,
                "complete_kv_file_bytes_equal": True,
                "whole_localization_semantic_equivalence_certified": False,
                "raw_difference": {
                    "pointer": "/desc_loc",
                    "old": records["old", "schinese"][1]["desc_loc"],
                    "new": records["new", "schinese"][1]["desc_loc"],
                },
                "placeholder_multisets": {"old": {}, "new": {}},
                "difference_cause": "schinese_english_placeholder_replaced_by_localization",
                "positive_source_fields": fields(
                    records,
                    (
                        "desc_loc",
                        "behavior",
                        "target_team",
                        "target_type",
                        "special_values/0",
                        "special_values/1",
                    ),
                    {"new"},
                ),
                "kv_field_selection": {
                    "source_ref": new_ref,
                    "selector": {"name": name, "owner": owners[index]},
                    "scalars": [
                        {
                            "key_path": x["key_path"],
                            "raw_token": x["value_token"],
                            "token_pointer": "/tokens/" + str(x["token_index"]),
                        }
                        for x in _leaves(block["tokens"])
                    ],
                },
                "official_note_scope_matches": [],
                "limits": ["No runtime or numeric equivalence."],
            }
            localization["subjects"].append(subject)
            row.update(
                {
                    "baseline_ref": {**baseline_ref, "pointer": f"/rows/{index}"},
                    "subject_evidence_pointer": "/subjects/0",
                    "mechanics_admitted": False,
                    "reuse_eligible_changed": False,
                    "runtime_verified": False,
                    "semantic_admission_granted": False,
                    "source_difference_label_changed": False,
                    "original_candidate_usable": True,
                    "original_user_approved_for_patch": False,
                    "original_source_equivalent": False,
                    "proposed_resolution": {
                        "applied": False,
                        "tag": "raw_record_changed",
                        "status": "source_difference_explained_for_existing_predicate",
                    },
                    "preserved_conditions_and_limits": subject["limits"],
                    "historical_policy_ref": None,
                }
            )
            localization["rows"].append(row)
        else:
            attribute["subjects"][name] = {
                "raw_records": [{**ref, "record": record} for ref, record in records.values()],
                "kv_blocks": [
                    {
                        **ref,
                        "block": block,
                        "literal_fields": _leaves(block["tokens"]),
                        "selector": {
                            "kind": "complete_ability_definition",
                            "name": name,
                            "owner": owners[index],
                        },
                    }
                    for ref, block in blocks.values()
                ],
                "complete_english_object_identical": True,
                "complete_schinese_object_identical": True,
                "complete_kv_definition_identical": True,
                "source_evidence": old["source_evidence"],
            }
            retained = index == 2
            note_scope = scopes[index - 1]
            row.update(
                {
                    "original_review_lane": old["review_lane"],
                    "complete_source_equality_reverified": True,
                    "kv_evidence_subject_key": name,
                    "recommendation_applied": False,
                    "patch_admission_allowed": False,
                    "source_difference_labels_to_close": [],
                    "predicate_evidence": fields(
                        records,
                        ("desc_loc", "special_values", "behavior")
                        if retained
                        else ("desc_loc", "special_values"),
                        {"old", "new"},
                    ),
                    "note_evidence": [
                        {
                            **notes_ref,
                            "pointer": note_scope["pointer"],
                            "original_scope": note_scope,
                            "text": note_texts[index - 1],
                            "text_sha256": note_scope["note_sha256"],
                        }
                    ],
                    "scope_recommendation": "retain_scope_due_to_direct_numeric_dependency"
                    if retained
                    else "reviewed_nonimpacting_for_predicate",
                    "recommended_remove_blockers": [] if retained else old["blockers"],
                    "recommended_retain_blockers": old["blockers"] if retained else [],
                    "semantic_limits": ["Existing category only."],
                    "numeric_or_runtime_dependencies": ["Uncertified."],
                }
            )
            attribute["rows"].append(row)
            hero_fields = (
                ("agi_base", "agi_gain", "primary_attr", "damage_min", "damage_max", "armor")
                if retained
                else ("agi_gain", "primary_attr", "damage_min", "damage_max")
            )
            kv_keys = {
                "AttributeAgilityGain",
                "AttributePrimary",
                "AttackDamageMin",
                "AttackDamageMax",
            }
            if retained:
                kv_keys.add("AttributeBaseAgility")
            kv_fields = []
            for phase, (ref, _) in blocks.items():
                tokens = keyvalue_tokens((tmp_path / ref["path"]).read_text())
                for leaf in _leaves(tokens):
                    if len(leaf["key_path"]) == 3 and leaf["key_path"][-1] in kv_keys:
                        kv_fields.append(
                            {
                                "path": ref["path"],
                                "sha256": ref["sha256"],
                                "phase": phase,
                                "selector": {"kind": "kv_literal_leaf", **leaf},
                            }
                        )
            attribute["hero_parameter_evidence"].append(
                {
                    "hero_id": ids[index],
                    "api_fields": fields(records, hero_fields, {"old", "new"}, hero=True),
                    "kv_fields": kv_fields,
                }
            )
    localization["source_pins"] = deepcopy(refs)
    attribute["source_pins"] = [{"path": p, "sha256": sha} for p, sha in refs.items()]
    # Keep expected and supplied evidence independent, including nested objects.
    return deepcopy((localization, attribute, continuity, tmp_path))


def verify(batch, pins=None):
    local, attribute, continuity, root = batch
    return verify_review_evidence(
        local, attribute, continuity=continuity, pins=pins or EvidencePins(), repository_root=root
    )


def test_three_outcomes_preserve_assessments_and_original_constraints(batch):
    before = deepcopy(batch)
    result = verify(batch)
    assert [row["outcome"] for row in result["rows"]] == [
        "source_difference_label_review_complete",
        "scope_narrowing_recommended",
        "scope_blocker_retained",
    ]
    assert result["verification"]["baseline_rows_rechecked"] == 3
    assert result["verification"]["full_api_objects_rechecked"] == 12
    assert result["verification"]["complete_kv_blocks_rechecked"] == 6
    assert result["verification"]["literal_kv_field_values_rechecked"] == 18
    assert batch == before
    for row in result["rows"]:
        assert row["assessment"]["formal_use_allowed"] is False
        assert row["assessment"]["baseline_row"]["condition"]["preserve_extra"] == [
            "old constraint"
        ]
    result["rows"][0]["assessment"]["baseline_row"]["condition"].clear()
    assert batch == before


@pytest.mark.parametrize(
    "attack",
    [
        "old_row",
        "old_sha",
        "blocker",
        "capability",
        "duplicate_row",
        "missing_row",
        "wrong_subject",
        "wrong_continuity_pointer",
        "wrong_vocabulary",
        "truncated_raw",
        "truncated_kv",
        "truncated_fields",
        "truncated_scalars",
        "wrong_field_subject",
        "wrong_scalar_path",
        "wrong_literal_path",
        "negative_literal",
        "wrong_note",
        "missing_note",
        "missing_hero",
        "promote_backstab",
        "false_equivalence",
        "missing_pin",
    ],
)
def test_rejects_false_or_incomplete_evidence(batch, attack):
    local, attr, _, _ = batch
    row, subject = local["rows"][0], local["subjects"][0]
    if attack == "old_row":
        row["baseline_row"]["condition"]["preserve_extra"] = []
    elif attack == "old_sha":
        row["baseline_row_sha256"] = "0" * 64
    elif attack == "blocker":
        row["original_blockers"] = []
    elif attack == "capability":
        attr["rows"][0]["formal_use_allowed"] = True
    elif attack == "duplicate_row":
        local["rows"].append(deepcopy(row))
    elif attack == "missing_row":
        attr["rows"].pop()
    elif attack == "wrong_subject":
        row["subject"] = "sibling"
    elif attack == "wrong_continuity_pointer":
        row["continuity_ref"]["pointer"] = "/rows/1"
    elif attack == "wrong_vocabulary":
        row["vocabulary_ref"] = deepcopy(attr["rows"][0]["vocabulary_ref"])
    elif attack == "truncated_raw":
        subject["full_raw_objects"].pop()
    elif attack == "truncated_kv":
        subject["complete_kv_blocks"][0]["value"]["tokens"].pop()
    elif attack == "truncated_fields":
        attr["rows"][0]["predicate_evidence"].pop()
    elif attack == "truncated_scalars":
        subject["kv_field_selection"]["scalars"].pop()
    elif attack == "wrong_field_subject":
        subject["positive_source_fields"][0]["pointer"] = (
            "/result/data/heroes/0/abilities/1/desc_loc"
        )
    elif attack == "wrong_scalar_path":
        subject["kv_field_selection"]["scalars"][0]["key_path"] = ["other"]
    elif attack == "wrong_literal_path":
        attr["hero_parameter_evidence"][0]["kv_fields"][0]["selector"]["key_path"][-1] = (
            "AttackDamageMin"
        )
    elif attack == "negative_literal":
        attr["hero_parameter_evidence"][0]["kv_fields"][0]["selector"]["token_index"] = -1
    elif attack == "wrong_note":
        attr["rows"][0]["note_evidence"] = deepcopy(attr["rows"][1]["note_evidence"])
    elif attack == "missing_note":
        attr["rows"][0]["note_evidence"] = []
    elif attack == "missing_hero":
        attr["hero_parameter_evidence"].pop()
    elif attack == "promote_backstab":
        attr["rows"][1].update(
            scope_recommendation="reviewed_nonimpacting_for_predicate",
            recommended_remove_blockers=["official_note_scope_requires_review"],
            recommended_retain_blockers=[],
        )
    elif attack == "false_equivalence":
        subject["whole_localization_semantic_equivalence_certified"] = True
    elif attack == "missing_pin":
        path = subject["full_raw_objects"][0]["ref"]["path"]
        del local["source_pins"][path]
        attr["source_pins"] = [x for x in attr["source_pins"] if x["path"] != path]
    with pytest.raises(ValueError):
        verify(batch)


@pytest.mark.parametrize(
    "pointer",
    ["/items/-1", "/items/01", "/items/+1", "/items/-", "/items/2", "items/0", "/bad~2escape"],
)
def test_rejects_noncanonical_json_pointer(pointer):
    with pytest.raises(ValueError):
        _pointer({"items": [10, 20]}, pointer)


def test_json_pointer_unescapes_keys_once():
    assert _pointer({"a/b": {"~key": ["kept"]}}, "/a~1b/~0key/0") == "kept"
    assert _pointer({"~1": "literal"}, "/~01") == "literal"


def test_relative_source_ref_is_resolved_inside_canonical_root(batch):
    local, attr, _, root = batch
    ref = local["subjects"][0]["positive_source_fields"][0]
    ref["path"] = str((root / ref["path"]).relative_to(root))
    note = attr["rows"][0]["note_evidence"][0]
    note["path"] = str((root / note["path"]).relative_to(root))
    assert len(verify(batch)["rows"]) == 3


@pytest.mark.parametrize("ambiguous", [False, True])
def test_true_kv_token_does_not_prove_its_claimed_key_or_unique_identity(tmp_path, ambiguous):
    text = '"x" "1" "x" "1"' if ambiguous else '"x" "1" "y" "1"'
    path = tmp_path / "source.txt"
    path.write_text(text)
    ref = {"path": str(path), "sha256": hashlib.sha256(text.encode()).hexdigest()}
    evidence = _Evidence(EvidencePins(), tmp_path)
    evidence.inventory_for({"source_pins": [ref]})
    selector = {
        "kind": "kv_literal_leaf",
        "key_path": ["x"],
        "occurrence": 0,
        "token_index": 1 if ambiguous else 3,
        "value_token": '"1"',
        "value_literal": "1",
    }
    with pytest.raises(ValueError, match="structurally|ambiguous"):
        evidence.walk({**ref, "selector": selector})


def test_source_value_type_is_not_coerced_by_python_equality(batch):
    field = batch[0]["subjects"][0]["positive_source_fields"][2]
    assert field["value"] == 2
    field["value"] = 2.0
    with pytest.raises(ValueError, match="field evidence differs"):
        verify(batch)


def test_kv_selector_keeps_structure_duplicate_occurrences_and_literal_indices():
    actual = _leaves(['"Outer"', "{", '"x"', '"1"', '"x"', '"2"', "}", '"x"', '"1"'])
    assert actual == [
        {
            "key_path": ["Outer", "x"],
            "occurrence": 0,
            "token_index": 3,
            "value_token": '"1"',
            "value_literal": "1",
        },
        {
            "key_path": ["Outer", "x"],
            "occurrence": 1,
            "token_index": 5,
            "value_token": '"2"',
            "value_literal": "2",
        },
        {
            "key_path": ["x"],
            "occurrence": 0,
            "token_index": 8,
            "value_token": '"1"',
            "value_literal": "1",
        },
    ]


def test_source_drift_and_outside_root_refs_fail(batch, tmp_path):
    local, attr, _, root = batch
    source = local["subjects"][0]["full_raw_objects"][0]["ref"]
    (root / source["path"]).write_text("{}")
    with pytest.raises(ValueError, match="digest"):
        verify(batch)
    outside = tmp_path.parent / (tmp_path.name + "-outside.json")
    outside.write_text("{}")
    local["source_pins"] = {str(outside): hashlib.sha256(b"{}").hexdigest()}
    attr["source_pins"] = []
    with pytest.raises(ValueError, match="outside"):
        verify(batch)


def test_final_pins_are_rechecked(batch):
    class DriftPins(EvidencePins):
        def verify(self):
            name = next(iter(self.inventory))
            from pathlib import Path

            Path(name).write_text("changed during verification")
            super().verify()

    with pytest.raises(ValueError, match="changed before publication"):
        verify(batch, DriftPins())
