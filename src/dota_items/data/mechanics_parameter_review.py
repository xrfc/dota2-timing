"""Reconcile six registered cooldown/mana changes without altering mechanics admission.

The IO caller must first reconstruct the code-pinned original continuity. This
module authenticates each original source reference, compares complete ability
objects and KV definitions, and preserves all original rows and effective gates.
Matching source numbers are not proof of runtime behavior or semantic non-impact.
"""

import hashlib
import re
from collections import Counter
from copy import deepcopy
from pathlib import Path

from dota_items.data.mechanics_patch_continuity import canonical_sha256
from dota_items.data.mechanics_source_blocks import ability_definition_blocks
from dota_items.data.patch_asset_evidence import decode_json, validate_ref
from dota_items.data.source_io import read_source_bytes

PURPOSE = "parameter_source_review"
CLOSED_CAPABILITIES = {
    "formal_use_allowed": False,
    "action_review_allowed": False,
    "training_allowed": False,
    "scoring_allowed": False,
    "patch_admission_allowed": False,
    "target_user_approval": False,
    "target_user_approved_for_patch": False,
}
_BLOCKERS = ["official_note_scope_requires_review", "raw_record_changed", "script_block_changed"]
_ENGINEERING = {
    "continuous": True,
    "dependencies": [],
    "impact_note_pointers": [],
    "reasons": [],
    "required": False,
}
CASES = {
    "gyrocopter_flak_cannon": {
        "hero_id": 72,
        "category": "cooldown",
        "old": [25],
        "new": [24],
        "note_pointer": "/heroes/19/abilities/0/ability_notes/0/note",
        "note_text": "Cooldown decreased from 25s to 24s",
        "rows": {
            "3366bea3e838d5e55a61": "aoe_damage",
            "audit:gyrocopter_flak_cannon:cleave:base": "cleave",
        },
    },
    "shadow_shaman_shackles": {
        "hero_id": 27,
        "category": "cooldown",
        "old": [14, 13, 12, 11],
        "new": [15, 14, 13, 12],
        "note_pointer": "/heroes/6/abilities/0/ability_notes/0/note",
        "note_text": "Cooldown increased from 14/13/12/11s to 15/14/13/12s",
        "rows": {
            "8484ca69f1f6348c09a7": "aoe_damage",
            "3a8055b9f2959a6fb099": "channeled",
            "567240a99675ad2992cf": "healing",
            "31ec8223ed3d5758b599": "stun",
            "76ef20c74dfd01f1ed27": "unit_target_spell",
        },
    },
    "snapfire_firesnap_cookie": {
        "hero_id": 128,
        "category": "cooldown",
        "old": [18, 17, 16, 15],
        "new": [17, 16, 15, 14],
        "note_pointer": "/heroes/35/abilities/0/ability_notes/0/note",
        "note_text": "Cooldown decreased from 18/17/16/15s to 17/16/15/14s",
        "rows": {
            "1b47d6771ce1c732be02": "aoe_damage",
            "audit:snapfire_firesnap_cookie:displace_other:base": "displace_other",
            "10e8c5a87c2632a2d62b": "healing",
            "b8f0179e6a46c57cc389": "self_mobility",
            "a950e159a34cab1c1dd0": "stun",
            "audit:snapfire_firesnap_cookie:terrain_walk:base": "terrain_walk",
        },
    },
    "necrolyte_reapers_scythe": {
        "hero_id": 36,
        "category": "cooldown",
        "old": [100],
        "new": [95],
        "note_pointer": "/heroes/9/abilities/0/ability_notes/0/note",
        "note_text": "Cooldown decreased from 100s to 95s",
        "rows": {
            "audit:necrolyte_reapers_scythe:healing:base": "healing",
            "482eed8f9adbd4ac3335": "mana_gain",
            "013c855eae20c86185b9": "stun",
            "8b539b479d1f1f8a0893": "unit_target_spell",
        },
    },
    "snapfire_lil_shredder": {
        "hero_id": 128,
        "category": "mana_cost",
        "old": [70, 80, 90, 100],
        "new": [60, 65, 70, 75],
        "note_pointer": "/heroes/35/abilities/1/ability_notes/0/note",
        "note_text": "Mana Cost decreased from 70/80/90/100 to 60/65/70/75",
        "rows": {
            "d2e7a2505b322b072f33": "armor_reduction",
            "071b44d49a7d1b22263b": "attack_modifier",
        },
    },
    "juggernaut_healing_ward": {
        "hero_id": 8,
        "category": "mana_cost",
        "old": [120],
        "new": [110],
        "note_pointer": "/heroes/0/abilities/1/ability_notes/0/note",
        "note_text": "Mana Cost decreased from 120 to 110",
        "rows": {
            "audit:juggernaut_healing_ward:aura:base": "aura",
            "c20f8d937ae4e0dae860": "healing",
        },
    },
}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _same(left, right):
    return canonical_sha256(left) == canonical_sha256(right)


def _at(value, pointer):
    _require(isinstance(pointer, str) and pointer.startswith("/"), "Invalid source pointer")
    for token in pointer[1:].split("/"):
        _require(not re.search(r"~(?![01])", token), "Invalid pointer escape")
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(value, list):
            _require(bool(re.fullmatch(r"0|[1-9][0-9]*", token)), "Invalid array index")
            _require(int(token) < len(value), "Source pointer out of bounds")
            value = value[int(token)]
        else:
            _require(isinstance(value, dict) and token in value, "Source pointer field missing")
            value = value[token]
    return value


def _index(rows, key):
    _require(isinstance(rows, list), "Explicit inventory required")
    result = {}
    for row in rows:
        value = row.get(key) if isinstance(row, dict) else None
        _require(
            isinstance(value, str) and value and value not in result, "Duplicate or missing ID"
        )
        result[value] = row
    return result


class _Sources:
    def __init__(self, pins, root):
        self.root = Path(root)
        _require(self.root.is_absolute() and self.root.resolve() == self.root, "Noncanonical root")
        self.pins, self.cache, self.documents = pins, {}, {}

    def ref(self, source):
        _require(isinstance(source, dict), "Missing source reference")
        name = source.get("path")
        _require(isinstance(name, str) and name, "Missing source path")
        path = Path(name)
        _require(path.is_absolute() and path.is_relative_to(self.root), "Source outside repository")
        ref = {"path": str(path), "sha256": source.get("sha256")}
        validate_ref(ref)
        return ref

    def raw(self, source):
        ref = self.ref(source)
        key = (ref["path"], ref["sha256"])
        if key not in self.cache:
            raw = read_source_bytes(Path(ref["path"]))
            _require(hashlib.sha256(raw).hexdigest() == ref["sha256"], "Source digest mismatch")
            self.pins.add(ref)
            self.cache[key] = raw
        return self.cache[key]

    def json(self, source):
        ref = self.ref(source)
        key = (ref["path"], ref["sha256"])
        if key not in self.documents:
            self.documents[key] = decode_json(self.raw(source))
        return self.documents[key]


def _kv_leaves(tokens):
    result = []

    def unquote(token):
        return token[1:-1] if token.startswith('"') else token

    def walk(index, parents, nested=False):
        while index < len(tokens):
            key = tokens[index]
            if key == "}":
                _require(nested, "Unbalanced KV structure")
                return index + 1
            _require(key != "{" and index + 1 < len(tokens), "Incomplete KV entry")
            value = tokens[index + 1]
            _require(value != "}", "Missing KV value")
            key_path = (*parents, unquote(key))
            if value == "{":
                index = walk(index + 2, key_path, True)
            else:
                result.append(
                    {
                        "key_path": list(key_path),
                        "token_index": index + 1,
                        "raw_token": value,
                        "literal": unquote(value),
                    }
                )
                index += 2
        _require(not nested, "Unbalanced KV structure")
        return index

    walk(0, ())
    return result


def _parameter(case):
    return (
        ("cooldowns", "AbilityCooldown")
        if case["category"] == "cooldown"
        else ("mana_costs", "AbilityManaCost")
    )


def _raw_objects(name, case, proof, sources):
    field, parameter = _parameter(case)
    records, normalized, owners, ability_ids, locations = {}, {}, set(), set(), {}
    refs = proof["raw_source_refs"]
    _require(isinstance(refs, list) and len(refs) == 4, "Four complete API references required")
    for ref in refs:
        phase, language = ref.get("phase"), ref.get("language")
        pair = (phase, language)
        _require(
            phase in {"old", "new"} and language in {"english", "schinese"} and pair not in records,
            "Duplicate or invalid API phase/language",
        )
        pointer = ref.get("pointer")
        _require(
            isinstance(pointer, str)
            and re.fullmatch(r"/result/data/heroes/0/abilities/(0|[1-9][0-9]*)", pointer),
            "API reference must select a complete ability",
        )
        doc = sources.json(ref)
        heroes = _at(doc, "/result/data/heroes")
        _require(isinstance(heroes, list) and len(heroes) == 1, "Ambiguous API hero container")
        hero = heroes[0]
        _require(type(hero.get("id")) is int and hero["id"] == case["hero_id"], "Hero ID mismatch")
        _require(isinstance(hero.get("name"), str), "Missing hero owner")
        owners.add(hero["name"])
        value = _at(doc, pointer)
        _require(
            isinstance(value, dict)
            and value.get("name") == name
            and sum(item.get("name") == name for item in hero["abilities"]) == 1,
            "Ability name or uniqueness mismatch",
        )
        _require(type(value.get("id")) is int, "Missing ability ID")
        ability_ids.add(value["id"])
        _require(canonical_sha256(value) == ref.get("record_sha256"), "API record digest mismatch")
        _require(_same(value.get(field), case[phase]), "API parameter values differ")
        specials = value.get("special_values")
        _require(isinstance(specials, list), "Missing API parameter mirror")
        matches = [i for i, item in enumerate(specials) if item.get("name") == parameter]
        _require(len(matches) == 1, "Missing or ambiguous API parameter mirror")
        index = matches[0]
        _require(
            _same(specials[index].get("values_float"), case[phase]), "API mirror values differ"
        )
        clean = deepcopy(value)
        clean[field] = "<registered-parameter-values>"
        clean["special_values"][index]["values_float"] = "<registered-parameter-values>"
        normalized[pair] = clean
        records[pair] = {"source_ref": deepcopy(ref), "record": deepcopy(value)}
        locations[pair] = index
    _require(len(owners) == len(ability_ids) == 1, "API owner or ability ID differs across sources")
    changes = []
    for language in ("english", "schinese"):
        _require(
            _same(normalized[("old", language)], normalized[("new", language)]),
            "API has an additional semantic or structural change",
        )
        index = locations[("old", language)]
        _require(index == locations[("new", language)], "API mirror position changed")
        for value_index, (old, new) in enumerate(zip(case["old"], case["new"], strict=True)):
            if not _same(old, new):
                for pointer in (
                    f"/{field}/{value_index}",
                    f"/special_values/{index}/values_float/{value_index}",
                ):
                    changes.append(
                        {"language": language, "pointer": pointer, "old": old, "new": new}
                    )
    return (
        [records[(p, language)] for p in ("old", "new") for language in ("english", "schinese")],
        changes,
        next(iter(owners)),
        next(iter(ability_ids)),
    )


def _kv_blocks(name, case, proof, sources, owner):
    _, parameter = _parameter(case)
    blocks, normalized, selectors = {}, {}, {}
    refs = proof["script_source_refs"]
    _require(isinstance(refs, list) and len(refs) == 2, "Two complete KV references required")
    allowed_paths = {(parameter,), ("AbilityValues", parameter, "value")}
    for ref in refs:
        phase = ref.get("phase")
        _require(phase in {"old", "new"} and phase not in blocks, "Invalid KV phase inventory")
        matches = [
            x for x in ability_definition_blocks(sources.raw(ref).decode()) if x["name"] == name
        ]
        _require(len(matches) == 1 and matches[0]["owner"] == owner, "KV name or owner ambiguous")
        block = matches[0]
        _require(canonical_sha256(block) == ref.get("block_sha256"), "KV block digest mismatch")
        leaves = [x for x in _kv_leaves(block["tokens"]) if tuple(x["key_path"]) in allowed_paths]
        _require(len(leaves) == 1, "Missing or ambiguous KV parameter scalar")
        leaf = leaves[0]
        _require(leaf["literal"] == " ".join(map(str, case[phase])), "KV parameter values differ")
        clean = deepcopy(block)
        clean["tokens"][leaf["token_index"]] = "<registered-parameter-values>"
        normalized[phase] = clean
        selectors[phase] = leaf
        blocks[phase] = {
            "source_ref": deepcopy(ref),
            "definition": deepcopy(block),
            "selector": leaf,
        }
    _require(
        _same(normalized["old"], normalized["new"]), "KV has another structural or semantic change"
    )
    _require(
        selectors["old"]["key_path"] == selectors["new"]["key_path"]
        and selectors["old"]["token_index"] == selectors["new"]["token_index"],
        "KV parameter selector changed",
    )
    return [blocks[p] for p in ("old", "new")]


def _note(name, case, scopes, note_ref, note_doc, ability_id):
    pointer = case["note_pointer"]
    _require(pointer in scopes, "Registered parameter note missing")
    note = scopes[pointer]
    _require(
        note.get("subjects") == [name]
        and note.get("hero_ids") == []
        and note.get("mechanisms") == []
        and note.get("capability_blocks") == []
        and note.get("scope_status") == "resolved"
        and note.get("classification") == "parameter_change",
        "Parameter note is not an isolated direct ability scope",
    )
    text = _at(note_doc, pointer)
    _require(text == case["note_text"], "Official parameter note or numbers differ")
    match = re.fullmatch(
        r"/heroes/(0|[1-9][0-9]*)/abilities/(0|[1-9][0-9]*)/ability_notes/0/note", pointer
    )
    _require(match is not None, "Unexpected official ability note pointer")
    hero = note_doc["heroes"][int(match[1])]
    ability = hero["abilities"][int(match[2])]
    _require(
        type(hero.get("hero_id")) is int
        and hero["hero_id"] == case["hero_id"]
        and type(ability.get("ability_id")) is int
        and ability["ability_id"] == ability_id,
        "Official note ability or hero identity differs",
    )
    return {**deepcopy(note_ref), "pointer": pointer, "text": text, "scope": deepcopy(note)}


def build_parameter_review(continuity, *, pins, repository_root):
    """Return exact parameter-source reconciliation; all gameplay capabilities stay closed."""
    _require(
        isinstance(continuity, dict)
        and continuity.get("schema") == "mechanics-patch-continuity/1"
        and continuity.get("baseline_patch") == "7.42"
        and continuity.get("target_patch") == "7.42a"
        and all(
            continuity.get(k) is False
            for k in (
                "formal_use_allowed",
                "action_review_allowed",
                "training_allowed",
                "patch_verified",
            )
        ),
        "Closed reconstructed 7.42a continuity required",
    )
    originals = _index(continuity.get("rows"), "review_id")
    lanes = dict(Counter(row.get("review_lane") for row in originals.values()))
    _require(
        _same(lanes, continuity.get("summary", {}).get("review_lanes")),
        "Original lane summary differs",
    )
    selected = {
        rid: row
        for rid, row in originals.items()
        if row.get("subject") in CASES and row.get("review_lane") == "engineering_review_required"
    }
    registered = {rid for case in CASES.values() for rid in case["rows"]}
    _require(set(selected) == registered, "Registered parameter review row inventory differs")
    sources = _Sources(pins, repository_root)
    impact = continuity.get("impact_scope", {})
    _require(
        impact.get("schema") == "mechanics-patch-impact-scope/1"
        and impact.get("baseline_patch") == "7.42"
        and impact.get("target_patch") == "7.42a",
        "Registered patch impact scope required",
    )
    scopes = _index(impact.get("notes"), "pointer")
    original_note_ref = impact.get("patchnotes")
    _require(
        isinstance(original_note_ref, dict) and set(original_note_ref) == {"path", "sha256"},
        "Explicit original patchnote reference required",
    )
    note_path = original_note_ref.get("path")
    _require(isinstance(note_path, str) and note_path, "Missing original patchnote path")
    note_ref = sources.ref({**original_note_ref, "path": str(sources.root / note_path)})
    note_doc = sources.json(note_ref)
    for pointer, scope in scopes.items():
        text = _at(note_doc, pointer)
        _require(
            isinstance(text, str)
            and hashlib.sha256(text.encode()).hexdigest() == scope.get("note_sha256"),
            "Original official note digest differs",
        )
    subjects, rows, differences = [], [], 0
    original_positions = {row["review_id"]: i for i, row in enumerate(continuity["rows"])}
    for name, case in CASES.items():
        original = [selected[rid] for rid in case["rows"]]
        proof = original[0]["source_evidence"]
        _require(
            proof.get("kind") == "hero"
            and proof.get("hero_ids") == [case["hero_id"]]
            and proof.get("source_equivalent") is False
            and proof.get("reasons") == ["raw_record_changed", "script_block_changed"],
            "Unexpected parameter source status",
        )
        for old in original:
            baseline = old.get("baseline_row")
            _require(
                isinstance(baseline, dict)
                and old["subject"] == name
                and old["mechanism"] == case["rows"][old["review_id"]]
                and baseline.get("review_id") == old["review_id"]
                and baseline.get("subject") == name
                and baseline.get("mechanism") == old["mechanism"]
                and canonical_sha256(baseline) == old.get("baseline_row_sha256")
                and baseline.get("candidate_usable") is True
                and old.get("baseline_candidate_usable") is True
                and type(baseline.get("user_approved_for_patch")) is bool
                and old.get("baseline_user_approved_for_patch")
                is baseline["user_approved_for_patch"],
                "Original row identity, conditions or digest differ",
            )
            _require(
                _same(old.get("source_evidence"), proof)
                and old.get("source_equivalent") is False
                and old.get("blockers") == _BLOCKERS
                and _same(old.get("engineering_continuity"), _ENGINEERING)
                and all(
                    old.get(k) is False
                    for k in (
                        "target_user_approved_for_patch",
                        "mechanics_admitted",
                        "reuse_eligible",
                    )
                ),
                "Parameter review has additional blockers or changed capabilities",
            )
            hits = sorted(
                pointer
                for pointer, scope in scopes.items()
                if name in scope["subjects"]
                or case["hero_id"] in scope["hero_ids"]
                or old["mechanism"] in scope["mechanisms"]
            )
            _require(
                hits == [case["note_pointer"]] == old.get("impact_note_pointers"),
                "Additional parameter note scope",
            )
        records, changes, owner, ability_id = _raw_objects(name, case, proof, sources)
        blocks = _kv_blocks(name, case, proof, sources, owner)
        note = _note(name, case, scopes, note_ref, note_doc, ability_id)
        differences += len(changes)
        field, parameter = _parameter(case)
        subjects.append(
            {
                "subject": name,
                "hero_id": case["hero_id"],
                "ability_id": ability_id,
                "category": case["category"],
                "parameter": parameter,
                "api_field": field,
                "old_values": deepcopy(case["old"]),
                "new_values": deepcopy(case["new"]),
                "official_note": note,
                "complete_api_objects": records,
                "complete_kv_blocks": blocks,
                "api_differences": changes,
                "parameter_sources_verified": True,
                "semantic_nonimpact_certified": False,
                "runtime_verified": False,
                **CLOSED_CAPABILITIES,
            }
        )
        for old in original:
            rows.append(
                {
                    "review_id": old["review_id"],
                    "subject": name,
                    "mechanism": old["mechanism"],
                    "baseline_row_sha256": old["baseline_row_sha256"],
                    "continuity_pointer": f"/rows/{original_positions[old['review_id']]}",
                    "original_continuity_row": deepcopy(old),
                    "original_blockers": deepcopy(old["blockers"]),
                    "effective_blockers": deepcopy(old["blockers"]),
                    "outcome": "parameter_sources_reconciled",
                    "parameter_subject_pointer": f"/subjects/{len(subjects) - 1}",
                    "applied_to_continuity": False,
                    "mechanics_admitted": False,
                    "reuse_eligible": False,
                    "runtime_verified": False,
                    "semantic_nonimpact_certified": False,
                    **CLOSED_CAPABILITIES,
                }
            )
    pins.verify()
    kinds = Counter(case["category"] for case in CASES.values())
    return {
        "schema": "mechanics-parameter-review/1",
        "purpose": PURPOSE,
        "policy": "registered-parameter-sources/7.42a-v1",
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "status": "verified_parameter_sources_no_admission_change",
        "continuity_document_sha256": canonical_sha256(continuity),
        "source_refs": {"patchnotes": note_ref},
        "original_continuity_summary": deepcopy(continuity["summary"]),
        "summary": {
            "subjects": len(subjects),
            "rows": len(rows),
            "parameter_categories": dict(kinds),
            "engineering_review_rows_unchanged": lanes.get("engineering_review_required", 0),
            "engineering_rows_outside_this_review": lanes.get("engineering_review_required", 0)
            - len(rows),
            "production_labels_changed": 0,
            "formal_admitted_rows": 0,
            "new_user_approvals": 0,
            "runtime_events_verified": 0,
        },
        "verification": {
            "complete_api_objects_rechecked": len(subjects) * 4,
            "complete_kv_blocks_rechecked": len(subjects) * 2,
            "api_changed_numeric_leaves": differences,
            "kv_changed_scalars": len(subjects),
            "parameter_notes_reconciled": len(subjects),
            "official_notes_rechecked": len(scopes),
            "baseline_rows_rechecked": len(rows),
            "source_files_rechecked": len(sources.cache),
            "source_drift": [],
        },
        "subjects": subjects,
        "rows": rows,
        "limits_zh": [
            "这里只确认固定官方说明、双语API完整对象与完整KV定义中的冷却/耗魔数值对应，不是运行时机制认证。",
            "这些数值会影响施法可用时刻、资源门槛与机会频率；数值变化不自动等于原机制谓词不受影响。",
            "原条件、历史裁定和全部原阻断保留；不增加补丁批准、行动建议、评分或训练资格。",
            "API精确版本仍以原来源边界解释，文件连续与数字一致不证明整份游戏安装或全部机制一致。",
            "Cookie的AbilityChargeRestoreTime仍为21/19/17/15；新冷却17/16/15/14不能代替充能恢复时长。",
            "Shackles的神杖条件下可目标友方或蛇棒，友方不受控制；冷却核对不扩大控制谓词。",
            "Necro的永久生命/魔法恢复以击杀为前提，不是施放即回血回蓝。",
            "Flak英文around it与中文目标附近的作用中心歧义仍保留，参数对账不消除该歧义。",
        ],
        **CLOSED_CAPABILITIES,
    }
