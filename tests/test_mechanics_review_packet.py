"""Fixed packet evidence keeps full-source comparison distinct from semantic judgments."""

import hashlib
import json
from copy import deepcopy
from pathlib import Path

import pytest

from dota_items.data import mechanics_review_packet as packet
from dota_items.data.mechanics_patch_continuity import canonical_sha256
from dota_items.data.mechanics_source_blocks import ability_definition_blocks
from dota_items.data.patch_asset_evidence import EvidencePins


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode()
    path.write_bytes(raw)
    return {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()}


def render_kv(values):
    return " ".join(
        f'"{key}" {{ {render_kv(value)} }}' if isinstance(value, dict) else f'"{key}" "{value}"'
        for key, value in values.items()
    )


@pytest.fixture
def scenario(tmp_path, monkeypatch):
    registered = deepcopy(packet.CASES)
    registered_batch4 = deepcopy(packet.BATCH4_CASES)

    def make(name="juggernaut_bladeform", *, batch="batch3"):
        case = deepcopy((registered if batch == "batch3" else registered_batch4)[name])
        item = case["hero_id"] is None
        prefix = "/items/0" if item else "/heroes/0/abilities/0"
        case["notes"] = [
            (f"{prefix}/ability_notes/{i}/note", text) for i, (_, text) in enumerate(case["notes"])
        ]
        monkeypatch.setattr(packet, "CASES" if batch == "batch3" else "BATCH4_CASES", {name: case})
        engine_name = "item_" + name if item else name
        proof = {
            "kind": "item" if item else "hero",
            "hero_ids": [] if item else [case["hero_id"]],
            "source_equivalent": False,
            "reasons": ["raw_record_changed", "script_block_changed"],
            "raw_source_refs": [],
            "script_source_refs": [],
        }
        for phase, date in (("old", "2026-11-19"), ("new", "2026-12-01")):
            for language in ("english",) if item else ("english", "schinese"):
                specials = [
                    {"name": f"unchanged_{i}", "values_float": [7]}
                    for i in range(max(a[0] for a in case["api"]) + 1)
                ]
                for index, parameter, old, new in case["api"]:
                    specials[index] = {
                        "name": parameter,
                        "values_float": deepcopy(old if phase == "old" else new),
                        "unchanged_effect": "same",
                    }
                record = {
                    "id": case["ability_id"],
                    "name": engine_name,
                    "is_item": item,
                    "desc_loc": "English description" if language == "english" else "中文描述",
                    "notes_loc": ["Conditions retained."],
                    "special_values": specials,
                    "target_rule": "same",
                }
                for field, old, new in case.get("api_fields", []):
                    record[field] = deepcopy(old if phase == "old" else new)
                for registered_language, pointer, old, new in case.get("api_text", []):
                    if language == registered_language:
                        assert pointer == "/desc_loc"
                        record["desc_loc"] = old if phase == "old" else new
                if item:
                    payload = {name: record}
                    pointer = "/" + name
                    path = tmp_path / f"knowledge/items/sources/itemdata-english-{date}/items.json"
                else:
                    abilities = [
                        {"id": 9000 + i, "name": f"another_{i}"}
                        for i in range(case["ability_index"])
                    ] + [record]
                    payload = {
                        "result": {
                            "data": {
                                "heroes": [
                                    {
                                        "id": case["hero_id"],
                                        "name": case["owner"],
                                        "abilities": abilities,
                                    }
                                ]
                            }
                        }
                    }
                    pointer = f"/result/data/heroes/0/abilities/{case['ability_index']}"
                    path = (
                        tmp_path
                        / f"knowledge/hero-capabilities/snapshots/{date}/sources"
                        / f"hero-{case['hero_id']}-{language}.json"
                    )
                ref = {
                    **write(path, payload),
                    "phase": phase,
                    "pointer": pointer,
                    "record_sha256": canonical_sha256(record),
                }
                if not item:
                    ref["language"] = language
                proof["raw_source_refs"].append(ref)
            tree = {"AbilityBehavior": "UNCHANGED", "IsBreakable": "1"}
            for key_path, old, new in case["kv"]:
                target = tree
                keys = key_path.split("/")
                for key in keys[:-1]:
                    target = target.setdefault(key, {})
                target[keys[-1]] = old if phase == "old" else new
            if item:
                full = {"DOTAAbilities": {engine_name: tree}}
                path = (
                    tmp_path
                    / f"knowledge/game-files/snapshots/{date}-items/sources/scripts/npc/items.txt"
                )
            else:
                full = {"DOTAHeroes": {case["owner"]: {"AbilityDefinitions": {engine_name: tree}}}}
                path = (
                    tmp_path
                    / f"knowledge/game-files/snapshots/{date}/sources/scripts/npc/heroes"
                    / f"{case['owner']}.txt"
                )
            text = render_kv(full)
            block = ability_definition_blocks(text)[0]
            proof["script_source_refs"].append(
                {
                    **write(path, text.encode()),
                    "phase": phase,
                    "block_sha256": canonical_sha256(block),
                }
            )
        ability = {
            "ability_id": case["ability_id"],
            "ability_notes": [{"note": text} for _, text in case["notes"]],
        }
        official = (
            {"items": [ability]}
            if item
            else {"heroes": [{"hero_id": case["hero_id"], "abilities": [ability]}]}
        )
        ref = write(tmp_path / packet._PATCHNOTES, official)
        ref["path"] = packet._PATCHNOTES
        scopes = [
            {
                "pointer": pointer,
                "note_sha256": hashlib.sha256(text.encode()).hexdigest(),
                "subjects": [name],
                "hero_ids": [],
                "mechanisms": [],
                "capability_blocks": [],
                "classification": "parameter_change",
                "scope_status": "resolved",
            }
            for pointer, text in case["notes"]
        ]
        rows = []
        for rid, mechanism in case["rows"].items():
            shard = name == "faceless_void_time_dilation" and mechanism == "haste"
            scepter = name == "grimstroke_dark_portrait"
            historical_approval = rid == "7.42:c079"
            baseline = {
                "review_id": rid,
                "subject": name,
                "mechanism": mechanism,
                "candidate_usable": True,
                "user_approved_for_patch": historical_approval,
                "condition": {
                    "context": "shard_upgrade" if shard else "base",
                    "requires_shard": shard,
                    "requires_scepter": scepter,
                },
                "quotes": ["An old quote, preserved without a new semantic judgment."],
                "unknown_historical_metadata": {"preserve": True},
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
                    "baseline_user_approved_for_patch": historical_approval,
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
                    "impact_note_pointers": [p for p, _ in case["notes"]],
                }
            )
        rows.append(
            {
                "review_id": "outside",
                "subject": "outside",
                "review_lane": "engineering_review_required",
            }
        )
        return {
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
                "patchnotes": ref,
                "notes": scopes,
            },
        }

    return make


def build(doc, root, pins=None, *, batch="batch3"):
    return packet.build_review_packet_evidence(
        doc, pins=pins or EvidencePins(), repository_root=root, batch=batch
    )


def proof(doc):
    return doc["rows"][0]["source_evidence"]


def api_ref(doc, *, language="english", phase="new"):
    return next(
        r
        for r in proof(doc)["raw_source_refs"]
        if r["phase"] == phase and r.get("language", "english") == language
    )


def edit_api(doc, edit, *, language="english", phase="new"):
    ref = api_ref(doc, language=language, phase=phase)
    path = Path(ref["path"])
    payload = json.loads(path.read_bytes())
    value = payload
    for key in ref["pointer"].split("/")[1:]:
        value = value[int(key)] if isinstance(value, list) else value[key]
    edit(payload, value)
    ref.update(write(path, payload))
    ref["record_sha256"] = canonical_sha256(value)


def edit_kv(doc, edit):
    ref = next(r for r in proof(doc)["script_source_refs"] if r["phase"] == "new")
    path = Path(ref["path"])
    text = edit(path.read_text())
    ref.update(write(path, text.encode()))
    ref["block_sha256"] = canonical_sha256(ability_definition_blocks(text)[0])


@pytest.mark.parametrize("name", tuple(packet.CASES))
def test_fixed_cases_preserve_rows_conditions_and_source_selectors(scenario, tmp_path, name):
    doc = scenario(name)
    before = deepcopy(doc)
    pins = EvidencePins()
    result = build(doc, tmp_path, pins)
    assert doc == before
    assert result["summary"]["rows"] == len(doc["rows"]) - 1
    assert result["summary"]["engineering_rows_outside_this_packet"] == 1
    assert result["verification"]["source_files_rechecked"] == len(pins.inventory)
    assert result["summary"]["production_labels_changed"] == 0
    for output in [result, *result["subjects"], *result["rows"]]:
        assert all(output[k] is False for k in packet.CLOSED_CAPABILITIES)
    for row, old in zip(result["rows"], doc["rows"], strict=False):
        assert row["original_continuity_row"] == old
        assert row["original_continuity_row"] is not old
        assert row["original_blockers"] == row["effective_blockers"] == old["blockers"]
        assert row["condition"] == old["baseline_row"]["condition"]
        assert "outcome" not in row and "assessment" not in row
    subject = result["subjects"][0]
    assert all(
        r["complete_object_sha256"] == r["source_ref"]["record_sha256"]
        for r in subject["api_objects"]
    )
    assert all(
        r["complete_definition_sha256"] == r["source_ref"]["block_sha256"]
        for r in subject["kv_definitions"]
    )
    for change in subject["kv_differences"]:
        assert change["key_path"] and change["occurrence"] == 1
        assert change["pointer"] == f"/tokens/{change['token_index']}"


@pytest.mark.parametrize(
    "name,old,new", [("sven_wrath_of_god", "0.02", "0.01"), ("naga_siren_eelskin", "0.1", "0.1")]
)
def test_growth_coverage_does_not_claim_an_api_dimension(scenario, tmp_path, name, old, new):
    result = build(scenario(name), tmp_path)
    coverage = result["subjects"][0]["parameter_coverage"][-1]
    assert coverage["coverage"] == "kv_and_official_note_only"
    assert coverage["api_selector"] is None
    assert (coverage["old_literal"], coverage["new_literal"]) == (old, new)


@pytest.mark.parametrize(
    "edit",
    [
        lambda d, a: a.update(desc_loc="New semantic targeting rule."),
        lambda d, a: a.update(unknown_new_rule=True),
        lambda d, a: a["notes_loc"].append("New dispel condition."),
        lambda d, a: a.update(target_rule="different"),
        lambda d, a: a["special_values"][0].update(values_float=[13]),
        lambda d, a: a["special_values"][0].update(values_float=[12.0]),
        lambda d, a: a["special_values"].append(deepcopy(a["special_values"][0])),
        lambda d, a: a.update(id=99),
        lambda d, a: a.update(is_item=True),
        lambda d, a: d["result"]["data"]["heroes"][0].update(id=99),
        lambda d, a: d["result"]["data"]["heroes"][0].update(name="npc_dota_hero_wrong"),
        lambda d, a: d["result"]["data"]["heroes"][0]["abilities"].append(deepcopy(a)),
    ],
    ids=[
        "description",
        "unknown-field",
        "note",
        "targeting",
        "value",
        "numeric-type",
        "duplicate-special",
        "ability-id",
        "item-kind",
        "hero-id",
        "owner",
        "duplicate-ability",
    ],
)
def test_resigned_api_rejects_extra_difference_and_identity_drift(scenario, tmp_path, edit):
    doc = scenario()
    edit_api(doc, edit)
    with pytest.raises(ValueError):
        build(doc, tmp_path)


@pytest.mark.parametrize(
    "edit",
    [
        lambda s: s.replace('"UNCHANGED"', '"CHANGED"'),
        lambda s: s.replace('"max_stacks" "12"', '"max_stacks" "12" "max_stacks" "12"'),
        lambda s: s.replace('"max_stacks" "12"', '"max_stacks" { "value" "12" }'),
        lambda s: s.replace('"max_stacks" "12"', '"max_stacks" "13"'),
        lambda s: s.replace("npc_dota_hero_juggernaut", "npc_dota_hero_wrong"),
        lambda s: s + " " + s,
    ],
    ids=[
        "extra-behavior",
        "duplicate-key",
        "moved-selector",
        "value",
        "owner",
        "duplicate-definition",
    ],
)
def test_resigned_kv_rejects_structural_and_semantic_changes(scenario, tmp_path, edit):
    doc = scenario()
    edit_kv(doc, edit)
    with pytest.raises(ValueError):
        build(doc, tmp_path)


def test_sven_growth_difference_cannot_be_omitted(scenario, tmp_path):
    doc = scenario("sven_wrath_of_god")
    edit_kv(doc, lambda s: s.replace('"hero_levelup" "0.01"', '"hero_levelup" "0.02"'))
    with pytest.raises(ValueError, match="KV parameter"):
        build(doc, tmp_path)


def test_naga_unchanged_growth_is_rechecked(scenario, tmp_path):
    doc = scenario("naga_siren_eelskin")
    edit_kv(doc, lambda s: s.replace('"hero_levelup" "0.1"', '"hero_levelup" "0.2"'))
    with pytest.raises(ValueError, match="KV parameter"):
        build(doc, tmp_path)


@pytest.mark.parametrize("name", ["sven_wrath_of_god", "naga_siren_eelskin"])
def test_new_api_growth_field_invalidates_claimed_coverage(scenario, tmp_path, name):
    doc = scenario(name)
    edit_api(doc, lambda d, a: a["special_values"][0].update(hero_levelup=0.1))
    with pytest.raises(ValueError, match="growth coverage"):
        build(doc, tmp_path)


def rewrite_note(doc, root, edit):
    ref = doc["impact_scope"]["patchnotes"]
    path = root / ref["path"]
    official = json.loads(path.read_bytes())
    edit(official)
    ref.update(write(path, official))
    for scope in doc["impact_scope"]["notes"]:
        value = official
        for key in scope["pointer"].split("/")[1:]:
            value = value[int(key)] if isinstance(value, list) else value[key]
        scope["note_sha256"] = hashlib.sha256(value.encode()).hexdigest()


@pytest.mark.parametrize("mutation", ["text", "hero", "ability", "extra-scope"])
def test_official_text_identity_and_scope_remain_bound_after_resigning(
    scenario, tmp_path, mutation
):
    doc = scenario()

    def edit(official):
        hero = official["heroes"][0]
        if mutation == "text":
            hero["abilities"][0]["ability_notes"][0]["note"] = "Max Stacks increased from 10 to 13"
        elif mutation == "hero":
            hero["hero_id"] = 99
        elif mutation == "ability":
            hero["abilities"][0]["ability_id"] = 99
        else:
            official["extra"] = "An additional change."

    rewrite_note(doc, tmp_path, edit)
    if mutation == "extra-scope":
        scope = deepcopy(doc["impact_scope"]["notes"][0])
        scope.update(
            pointer="/extra", note_sha256=hashlib.sha256(b"An additional change.").hexdigest()
        )
        doc["impact_scope"]["notes"].append(scope)
    with pytest.raises(ValueError):
        build(doc, tmp_path)


def test_item_note_and_api_keep_item_identity(scenario, tmp_path):
    doc = scenario("skadi")
    rewrite_note(doc, tmp_path, lambda o: o["items"][0].update(ability_id=99))
    with pytest.raises(ValueError, match="item identity"):
        build(doc, tmp_path)


@pytest.mark.parametrize(
    "key", ["target_user_approved_for_patch", "mechanics_admitted", "reuse_eligible"]
)
def test_effective_capabilities_must_remain_closed(scenario, tmp_path, key):
    doc = scenario()
    doc["rows"][0][key] = True
    with pytest.raises(ValueError, match="capabilities"):
        build(doc, tmp_path)


@pytest.mark.parametrize(
    "kind", ["condition", "blocker", "dependency", "row", "duplicate", "summary", "source-proof"]
)
def test_original_row_binding_and_inventory(scenario, tmp_path, kind):
    doc = scenario("faceless_void_time_dilation")
    row = next(r for r in doc["rows"] if r.get("mechanism") == "haste")
    if kind == "condition":
        row["baseline_row"]["condition"]["requires_shard"] = False
    elif kind == "blocker":
        row["blockers"].pop()
    elif kind == "dependency":
        row["engineering_continuity"]["dependencies"].append("another")
    elif kind == "row":
        row["review_id"] = "unregistered"
    elif kind == "duplicate":
        doc["rows"].append(deepcopy(row))
    elif kind == "summary":
        doc["summary"]["review_lanes"]["engineering_review_required"] += 1
    else:
        row["source_evidence"] = deepcopy(row["source_evidence"])
        row["source_evidence"]["reasons"] = []
    with pytest.raises(ValueError):
        build(doc, tmp_path)


def test_historical_approval_and_conflicting_quote_are_retained_without_judgment(
    scenario, tmp_path
):
    doc = scenario("skadi")
    row = next(r for r in doc["rows"] if r.get("mechanism") == "slow")
    row["baseline_row"].update(
        user_approved_for_patch=True, quotes=["Movement -25% for melee and -50% for ranged."]
    )
    row["baseline_user_approved_for_patch"] = True
    row["baseline_row_sha256"] = canonical_sha256(row["baseline_row"])
    output = next(r for r in build(doc, tmp_path)["rows"] if r["mechanism"] == "slow")
    assert output["original_continuity_row"]["baseline_row"] == row["baseline_row"]
    assert output["target_user_approval"] is False
    assert "assessment" not in output


@pytest.mark.parametrize(
    "kind",
    [
        "record-hash",
        "definition-hash",
        "file-hash",
        "duplicate-json",
        "alias-path",
        "symlink",
        "selector",
        "language",
        "kv-phase",
    ],
)
def test_source_hashes_canonical_paths_and_exact_matrices(scenario, tmp_path, kind):
    doc = scenario()
    ref = api_ref(doc)
    path = Path(ref["path"])
    if kind == "record-hash":
        ref["record_sha256"] = "0" * 64
    elif kind == "definition-hash":
        proof(doc)["script_source_refs"][0]["block_sha256"] = "0" * 64
    elif kind == "file-hash":
        path.write_text("{}")
    elif kind == "duplicate-json":
        raw = path.read_bytes().replace(b'"id": 8', b'"id": 8, "id": 8', 1)
        ref.update(write(path, raw))
    elif kind == "alias-path":
        ref["path"] = str(path.parent / ".." / path.parent.name / path.name)
    elif kind == "symlink":
        target = path.with_name("real.json")
        path.rename(target)
        path.symlink_to(target)
    elif kind == "selector":
        ref["pointer"] += "/special_values"
    elif kind == "language":
        ref["language"] = "schinese"
    else:
        proof(doc)["script_source_refs"][1]["phase"] = "old"
    with pytest.raises(ValueError):
        build(doc, tmp_path)


def test_final_pin_verification_rejects_mid_build_change(scenario, tmp_path):
    doc = scenario()

    class Drift(EvidencePins):
        def verify(self):
            Path(api_ref(doc)["path"]).write_text("{}")
            super().verify()

    with pytest.raises(ValueError, match="changed before publication"):
        build(doc, tmp_path, Drift())


def test_default_batch3_has_unchanged_output_shape_and_bytes(scenario, tmp_path):
    doc = scenario()
    implicit = packet.build_review_packet_evidence(
        doc, pins=EvidencePins(), repository_root=tmp_path
    )
    explicit = build(doc, tmp_path, batch="batch3")
    assert json.dumps(implicit, ensure_ascii=False) == json.dumps(explicit, ensure_ascii=False)
    assert set(implicit["verification"]) == {
        "complete_api_objects_rechecked",
        "complete_kv_definitions_rechecked",
        "api_changed_numeric_leaves",
        "kv_changed_scalars",
        "parameter_notes_reconciled",
        "official_notes_rechecked",
        "baseline_rows_rechecked",
        "source_files_rechecked",
        "source_drift",
    }


@pytest.mark.parametrize("batch", ["batch5", "batch04", "", None, {}, [], 4, True])
def test_unknown_batch_rejected_before_reading_sources(tmp_path, batch):
    with pytest.raises(ValueError, match="Unknown mechanics review batch"):
        build({}, tmp_path, batch=batch)


@pytest.mark.parametrize(
    "name,numeric,text,kinds",
    [
        ("grimstroke_dark_artistry", 6, 0, {"replaced": 6}),
        ("grimstroke_soul_chain", 12, 0, {"replaced": 4, "deleted": 8}),
        ("grimstroke_dark_portrait", 2, 0, {"replaced": 2}),
        ("broodmother_spawn_spiderlings", 8, 0, {"added": 8}),
        ("troll_warlord_berserkers_rage", 6, 0, {"replaced": 6}),
        ("troll_warlord_battle_trance", 2, 1, {"replaced": 2}),
        ("shadow_demon_disruption", 8, 0, {"replaced": 8}),
    ],
)
def test_batch4_reuses_full_source_validation_and_counts_real_change_types(
    scenario, tmp_path, name, numeric, text, kinds
):
    doc = scenario(name, batch="batch4")
    before = deepcopy(doc)
    output = build(doc, tmp_path, batch="batch4")
    assert doc == before
    assert output["verification"]["api_changed_numeric_leaves"] == numeric
    assert output["verification"]["api_changed_text_leaves"] == text
    assert output["verification"]["api_numeric_change_types"] == kinds
    assert output["verification"]["complete_api_objects_rechecked"] == 4
    assert output["verification"]["complete_kv_definitions_rechecked"] == 2
    assert output["verification"]["kv_changed_scalars"] == 1
    assert len(output["subjects"][0]["api_differences"]) == numeric + text
    for row, original in zip(output["rows"], doc["rows"], strict=False):
        assert row["original_continuity_row"] == original
        assert row["condition"] == original["baseline_row"]["condition"]
        assert row["original_blockers"] == row["effective_blockers"] == original["blockers"]
        assert all(row[k] is False for k in packet.CLOSED_CAPABILITIES)
    if name == "grimstroke_dark_portrait":
        assert all(r["condition"]["requires_scepter"] is True for r in output["rows"])


@pytest.mark.parametrize(
    "name,field,index,bad",
    [
        ("grimstroke_soul_chain", "cast_ranges", 7, [800, 800, 800]),
        ("grimstroke_soul_chain", "cast_ranges", 7, [800, 900]),
        ("broodmother_spawn_spiderlings", "mana_costs", 13, [100]),
        ("broodmother_spawn_spiderlings", "mana_costs", 13, [100, 150, 125]),
    ],
)
@pytest.mark.parametrize("target", ["top-level", "special-values"])
def test_batch4_array_length_order_and_both_mirrors_are_exact(
    scenario, tmp_path, name, field, index, bad, target
):
    doc = scenario(name, batch="batch4")

    def mutate(payload, ability):
        if target == "top-level":
            ability[field] = bad
        else:
            ability["special_values"][index]["values_float"] = bad

    edit_api(doc, mutate)
    with pytest.raises(ValueError, match="API .*values mismatch"):
        build(doc, tmp_path, batch="batch4")


@pytest.mark.parametrize(
    "name,old,new",
    [
        ("grimstroke_soul_chain", '"AbilityCastRange" "800"', '"AbilityCastRange" "800 800 800"'),
        (
            "broodmother_spawn_spiderlings",
            '"AbilityManaCost" "100 125 150"',
            '"AbilityManaCost" "100"',
        ),
    ],
)
def test_batch4_kv_vectors_cannot_be_padded_or_truncated(scenario, tmp_path, name, old, new):
    doc = scenario(name, batch="batch4")
    edit_kv(doc, lambda text: text.replace(old, new))
    with pytest.raises(ValueError, match="KV parameter"):
        build(doc, tmp_path, batch="batch4")


@pytest.mark.parametrize("phase", ["old", "new"])
@pytest.mark.parametrize("mutation", ["wording", "whitespace", "color", "other-term"])
def test_battle_chinese_allows_only_registered_exact_text(scenario, tmp_path, phase, mutation):
    doc = scenario("troll_warlord_battle_trance", batch="batch4")

    def mutate(payload, ability):
        text = ability["desc_loc"]
        if mutation == "wording":
            text = text.replace("不会因伤害而阵亡", "可能因伤害而阵亡")
        elif mutation == "whitespace":
            text += " "
        elif mutation == "color":
            text = (
                text.replace("#b99012", "#ffffff")
                if phase == "new"
                else text.replace("状态抗性", "<b>状态抗性</b>")
            )
        else:
            text = text.replace("吸血", "<b>吸血</b>")
        ability["desc_loc"] = text

    edit_api(doc, mutate, language="schinese", phase=phase)
    with pytest.raises(ValueError, match="Registered API text differs"):
        build(doc, tmp_path, batch="batch4")


def test_battle_text_permission_is_not_shared_with_english(scenario, tmp_path):
    doc = scenario("troll_warlord_battle_trance", batch="batch4")
    edit_api(doc, lambda d, a: a.update(desc_loc="<font>English description</font>"))
    with pytest.raises(ValueError, match="Unexpected complete API difference"):
        build(doc, tmp_path, batch="batch4")


def test_battle_old_c079_approval_survives_only_in_original_row(scenario, tmp_path):
    doc = scenario("troll_warlord_battle_trance", batch="batch4")
    output = build(doc, tmp_path, batch="batch4")
    row = next(r for r in output["rows"] if r["review_id"] == "7.42:c079")
    assert row["original_continuity_row"]["baseline_user_approved_for_patch"] is True
    assert row["original_continuity_row"]["baseline_row"]["user_approved_for_patch"] is True
    assert row["target_user_approval"] is row["target_user_approved_for_patch"] is False
    assert output["summary"]["new_user_approvals"] == 0


@pytest.mark.parametrize("mechanism", ["slow_resistance", "execute"])
def test_battle_excluded_mechanisms_cannot_enter_registered_batch(scenario, tmp_path, mechanism):
    doc = scenario("troll_warlord_battle_trance", batch="batch4")
    row = deepcopy(doc["rows"][0])
    row.update(review_id=f"unregistered:{mechanism}", mechanism=mechanism)
    doc["rows"].append(row)
    doc["summary"]["review_lanes"]["engineering_review_required"] += 1
    with pytest.raises(ValueError, match="Fixed review row inventory"):
        build(doc, tmp_path, batch="batch4")


@pytest.fixture
def completion_scenario(scenario, tmp_path):
    """Reuse the source fixture but require an exact remaining-queue partition."""
    doc = scenario()
    prior = write(tmp_path / "prior.json", {"rows": [{"review_id": "outside"}]})
    selection = {
        "schema": "mechanics-review-completion-selection/1",
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "purpose": packet.PURPOSE,
        "previous_coverage": [
            {
                "report": {**prior, "path": "prior.json"},
                "rows_pointer": "/rows",
                "review_ids": ["outside"],
            }
        ],
        "batches": {
            "batch5": {
                "review_ids": sorted(r["review_id"] for r in doc["rows"][:-1]),
                "subjects": ["juggernaut_bladeform"],
            }
        },
    }
    return doc, selection


def completion_build(inputs, root):
    from dota_items.data.mechanics_review_closure import build_review_closure_evidence

    doc, selection = inputs
    return build_review_closure_evidence(
        doc, selection, batch="batch5", pins=EvidencePins(), repository_root=root
    )


def test_completion_reconstructs_full_context_and_original_rows(completion_scenario, tmp_path):
    doc, selection = completion_scenario
    before = deepcopy((doc, selection))
    result = completion_build(completion_scenario, tmp_path)
    assert (doc, selection) == before
    assert result["summary"]["rows"] == 2
    assert result["verification"]["complete_api_objects_rechecked"] == 4
    assert result["verification"]["complete_kv_definitions_rechecked"] == 2
    assert set(result["hero_contexts"]) == {"8"}
    assert result["subjects"][0]["api_special_value_alignment"][0]["name"] == "max_stacks"
    for row in result["rows"]:
        old = next(r for r in doc["rows"] if r["review_id"] == row["review_id"])
        assert row["original_continuity_row"] == old
        assert row["effective_blockers"] == old["blockers"]
        assert all(row[k] is False for k in packet.CLOSED_CAPABILITIES)


@pytest.mark.parametrize(
    "change", ["omit", "extra", "overlap", "duplicate", "subject", "prior_ids"]
)
def test_completion_requires_entire_queue_partition(completion_scenario, tmp_path, change):
    doc, selection = completion_scenario
    spec = selection["batches"]["batch5"]
    if change == "omit":
        spec["review_ids"].pop()
    elif change == "extra":
        spec["review_ids"] = sorted(spec["review_ids"] + ["invented"])
    elif change == "overlap":
        selection["batches"]["batch6"] = deepcopy(spec)
    elif change == "duplicate":
        spec["review_ids"].append(spec["review_ids"][0])
    elif change == "subject":
        spec["subjects"] = ["unrelated"]
    else:
        selection["previous_coverage"][0]["review_ids"] = ["invented"]
    with pytest.raises(ValueError, match="selection|overlap|Overlapping|inventory|coverage"):
        completion_build(completion_scenario, tmp_path)


@pytest.mark.parametrize(
    "field",
    ["blockers", "impact_note_pointers", "baseline_row_sha256", "target_user_approved_for_patch"],
)
def test_completion_rejects_changed_original_bounds(completion_scenario, tmp_path, field):
    doc, _ = completion_scenario
    doc["rows"][0][field] = (
        True if field.startswith("target") else [] if field != "baseline_row_sha256" else "0" * 64
    )
    with pytest.raises(ValueError, match="mismatch|gate opened"):
        completion_build(completion_scenario, tmp_path)


def test_completion_exposes_hero_change_without_certifying_unchanged_ability(
    completion_scenario, tmp_path
):
    doc, _ = completion_scenario
    for language in ("english", "schinese"):
        old_ref = api_ref(doc, language=language, phase="old")
        old_doc = json.loads(Path(old_ref["path"]).read_bytes())
        old_ability = old_doc["result"]["data"]["heroes"][0]["abilities"][-1]

        def edit(payload, value, old_ability=old_ability):
            value.clear()
            value.update(deepcopy(old_ability))
            payload["result"]["data"]["heroes"][0]["strength_base"] = 21

        edit_api(doc, edit, language=language)
    old_script = next(r for r in proof(doc)["script_source_refs"] if r["phase"] == "old")
    edit_kv(doc, lambda _: Path(old_script["path"]).read_text())
    proof(doc).update(reasons=[], source_equivalent=True)
    for row in doc["rows"][:-1]:
        row.update(source_equivalent=True, blockers=["official_note_scope_requires_review"])
    result = completion_build(completion_scenario, tmp_path)
    assert result["subjects"][0]["api_differences"] == []
    assert result["subjects"][0]["kv_differences"] == []
    assert any(
        c["pointer"] == "/strength_base" for c in result["hero_contexts"]["8"]["api_differences"]
    )
    assert result["semantic_nonimpact_certified"] is False
    assert result["rows"][0]["effective_blockers"] == ["official_note_scope_requires_review"]


@pytest.mark.parametrize(
    "status", ["whole_document_changed_or_missing", "whole_document_identical"]
)
def test_engineering_dependency_compares_entire_document(completion_scenario, tmp_path, status):
    doc, _ = completion_scenario
    old = write(tmp_path / "dependency-old.json", {"ability": "same", "other_talent": 30})
    new = write(tmp_path / "dependency-new.json", {"ability": "same", "other_talent": 25})
    row = doc["rows"][0]
    row["engineering_continuity"] = {
        "required": True,
        "continuous": False,
        "dependencies": [{"old": old, "new": new, "status": status}],
        "dependency_subjects": [row["subject"]],
        "dependency_hero_ids": [],
        "dependency_mechanisms": [],
        "impact_note_pointers": row["impact_note_pointers"],
        "reasons": [
            "engineering_dependency_changed_or_missing",
            "engineering_dependency_note_scope_requires_review",
        ],
    }
    row["blockers"] = sorted(set(row["blockers"] + row["engineering_continuity"]["reasons"]))
    if status == "whole_document_identical":
        with pytest.raises(ValueError, match="Dependency equality mismatch"):
            completion_build(completion_scenario, tmp_path)
    else:
        result = completion_build(completion_scenario, tmp_path)
        checks = result["rows"][0]["engineering_dependency_checks"]
        assert checks[0]["complete_document_differences"] == [
            {"pointer": "/other_talent", "change": "replaced", "old": 30, "new": 25}
        ]
        assert checks[0]["current_approval_inferred"] is False


def test_completion_rejects_engineering_scope_omission(completion_scenario, tmp_path):
    doc, _ = completion_scenario
    row = doc["rows"][0]
    row["engineering_continuity"].update(
        required=True,
        dependency_subjects=[row["subject"]],
        dependency_hero_ids=[],
        dependency_mechanisms=[],
        impact_note_pointers=[],
    )
    with pytest.raises(ValueError, match="Engineering scope mismatch"):
        completion_build(completion_scenario, tmp_path)


def test_historical_dependency_stays_historical_without_new_approval(completion_scenario, tmp_path):
    doc, _ = completion_scenario
    old = write(tmp_path / "historical-policy.json", {"basis": "old-review", "approved": True})
    row = doc["rows"][0]
    row["engineering_continuity"].update(
        required=True,
        dependencies=[{"old": old, "new": None, "status": "historical_policy_retained"}],
    )
    result = completion_build(completion_scenario, tmp_path)
    dependency = result["rows"][0]["engineering_dependency_checks"][0]
    assert dependency["new_document_sha256"] is None
    assert dependency["complete_document_differences"] is None
    assert dependency["current_approval_inferred"] is False
    assert result["target_user_approval"] is False
