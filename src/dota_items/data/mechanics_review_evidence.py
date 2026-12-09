"""Recheck the registered first-batch review evidence, without admitting mechanics.

The caller must authenticate both review documents against its registered hashes
and reconstruct continuity with its strict reader. This verifier independently
checks their source claims; it never treats a reviewed translation or an unchanged
ability block as proof of runtime behavior or patch approval.
"""

import hashlib
import re
from collections import Counter
from copy import deepcopy
from pathlib import Path

from dota_items.data.mechanics_patch_continuity import canonical_sha256
from dota_items.data.mechanics_source_blocks import ability_definition_blocks, keyvalue_tokens
from dota_items.data.patch_asset_evidence import decode_json, validate_ref
from dota_items.data.source_io import read_source_bytes

_CLOSED = (
    "formal_use_allowed",
    "action_review_allowed",
    "training_allowed",
    "target_user_approved_for_patch",
)
_PAIRS = {(phase, language) for phase in ("old", "new") for language in ("english", "schinese")}
_RETAINED = "audit:riki_innate_backstab:attack_modifier:base"
_PREDICATE_FIELDS = {
    "aoe_damage": ("desc_loc", "special_values"),
    "attack_modifier": ("desc_loc", "special_values", "behavior"),
    "aura": ("desc_loc", "notes_loc", "behavior", "special_values"),
    "break_sensitive": ("behavior",),
    "channeled": ("desc_loc", "behavior", "channel_times"),
    "damage_block": ("desc_loc", "special_values"),
    "debuff_immunity": ("desc_loc", "special_values"),
    "haste": ("scepter_loc", "special_values", "ability_has_scepter"),
    "healing": ("desc_loc", "notes_loc", "special_values"),
    "invulnerable_untargetable": ("desc_loc", "behavior"),
    "lifesteal": ("desc_loc", "notes_loc", "special_values"),
    "self_mobility": ("desc_loc", "behavior", "target_team", "target_type"),
    "slow": ("desc_loc", "notes_loc", "special_values"),
    "unit_target_spell": ("desc_loc", "behavior", "target_team", "target_type"),
}
_LOCAL_FIELDS = {
    "disruptor_kinetic_field": ("desc_loc", "notes_loc/0", "shard_loc", "ability_has_shard"),
    "mars_arena_of_blood": ("desc_loc", "scepter_loc", "ability_has_scepter"),
    "monkey_king_boundless_strike": ("desc_loc", "shard_loc", "ability_has_shard"),
    "monkey_king_jingu_mastery": (
        "desc_loc",
        "notes_loc/0",
        "notes_loc/4",
        "notes_loc/5",
        "special_values/0",
        "special_values/4",
    ),
    "nyx_assassin_jolt": (
        "desc_loc",
        "behavior",
        "target_team",
        "target_type",
        "special_values/0",
        "special_values/1",
    ),
}
_LOCAL_KV_KEYS = {
    "disruptor_kinetic_field": {
        "AbilityBehavior",
        "HasShardUpgrade",
        "radius",
        "formation_time",
        "duration",
        "strike_on_touch",
        "strike_knockback_pct_tooltip_only",
    },
    "mars_arena_of_blood": {
        "AbilityBehavior",
        "HasScepterUpgrade",
        "radius",
        "spear_damage",
        "duration",
        "arena_kill_buff_heal_pct",
        "arena_kill_buff_duration",
        "allied_reduction_pct",
    },
    "monkey_king_boundless_strike": {
        "AbilityBehavior",
        "HasShardUpgrade",
        "stun_duration",
        "strike_crit_mult",
        "strike_flat_damage",
        "strike_radius",
        "spring_channel_pct",
    },
    "monkey_king_jingu_mastery": {
        "AbilityBehavior",
        "IsBreakable",
        "required_hits",
        "counter_duration",
        "charges",
        "bonus_damage",
        "lifesteal",
    },
    "nyx_assassin_jolt": {
        "AbilityBehavior",
        "AbilityUnitTargetTeam",
        "AbilityUnitTargetType",
        "max_mana_as_damage_pct",
        "mana_burn_pct",
    },
}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _same(left, right):
    # Python equality alone considers True == 1 and 1 == 1.0.
    return canonical_sha256(left) == canonical_sha256(right)


def _pointer(value, pointer):
    """RFC 6901 traversal with canonical, nonnegative array indices."""
    _require(isinstance(pointer, str), "JSON pointer must be a string")
    if not pointer:
        return value
    _require(pointer.startswith("/"), "JSON pointer must start with slash")
    for token in pointer[1:].split("/"):
        _require(not re.search(r"~(?![01])", token), "Invalid JSON pointer escape")
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(value, list):
            _require(bool(re.fullmatch(r"0|[1-9][0-9]*", token)), "Invalid array pointer index")
            _require(int(token) < len(value), "Array pointer out of bounds")
            value = value[int(token)]
        else:
            _require(isinstance(value, dict) and token in value, "JSON pointer missing field")
            value = value[token]
    return value


def _leaves(tokens):
    """Keep full KV paths, duplicate occurrences, and exact literal positions."""
    leaves, occurrences = [], Counter()

    def bare(token):
        return token[1:-1] if token.startswith('"') else token

    def walk(index, parents, nested=False):
        while index < len(tokens):
            key = tokens[index]
            if key == "}":
                _require(nested, "Unbalanced KV braces")
                return index + 1
            _require(key != "{" and index + 1 < len(tokens), "Incomplete KV entry")
            value = tokens[index + 1]
            _require(value != "}", "Missing KV value")
            path = (*parents, bare(key))
            if value == "{":
                index = walk(index + 2, path, True)
            else:
                leaves.append(
                    {
                        "key_path": list(path),
                        "occurrence": occurrences[path],
                        "token_index": index + 1,
                        "value_token": value,
                        "value_literal": bare(value),
                    }
                )
                occurrences[path] += 1
                index += 2
        _require(not nested, "Unbalanced KV braces")
        return index

    walk(0, ())
    return leaves


class _Evidence:
    def __init__(self, pins, repository_root):
        self.pins = pins
        self.root = Path(repository_root)
        _require(self.root.is_absolute() and self.root.resolve() == self.root, "Noncanonical root")
        self.raw_cache, self.json_cache, self.inventory = {}, {}, {}
        self.counts = Counter()

    def ref(self, source):
        _require(isinstance(source, dict), "Missing evidence reference")
        path = source.get("path")
        _require(isinstance(path, str) and path, "Missing evidence path")
        path = Path(path)
        if not path.is_absolute():
            path = self.root / path
        _require(path.is_relative_to(self.root), "Evidence is outside repository root")
        ref = {"path": str(path), "sha256": source.get("sha256")}
        validate_ref(ref)
        return ref

    def signature(self, source, fields=()):
        ref = self.ref(source)
        return (ref["path"], ref["sha256"], *(source.get(k) for k in fields))

    def inventory_for(self, report):
        raw = report.get("source_pins")
        if isinstance(raw, dict):
            raw = [{"path": path, "sha256": sha} for path, sha in raw.items()]
        _require(isinstance(raw, list) and raw, "Missing review source inventory")
        seen = set()
        for entry in raw:
            ref = self.ref(entry)
            name = ref["path"]
            _require(name not in seen, "Duplicate review source pin")
            _require(
                name not in self.inventory or self.inventory[name] == ref["sha256"],
                "Conflicting review source pins",
            )
            seen.add(name)
            self.inventory[name] = ref["sha256"]
            self.pins.add(ref)
            if "bytes" in entry:
                _require(
                    type(entry["bytes"]) is int and entry["bytes"] == Path(name).stat().st_size,
                    "Source byte count differs",
                )

    def raw(self, source):
        ref = self.ref(source)
        _require(
            self.inventory.get(ref["path"]) == ref["sha256"], "Reference missing from source pins"
        )
        key = self.signature(ref)
        if key not in self.raw_cache:
            raw = read_source_bytes(Path(ref["path"]))
            _require(hashlib.sha256(raw).hexdigest() == ref["sha256"], "Source digest mismatch")
            self.pins.add(ref)
            self.raw_cache[key] = raw
        return self.raw_cache[key]

    def json(self, source):
        key = self.signature(source)
        if key not in self.json_cache:
            self.json_cache[key] = decode_json(self.raw(source))
        return self.json_cache[key]

    def at(self, source):
        return _pointer(self.json(source), source.get("pointer"))

    def walk(self, value):
        """Recheck explicit values everywhere, including retained vocabulary proofs."""
        if isinstance(value, list):
            for nested in value:
                self.walk(nested)
        elif isinstance(value, dict):
            if {"path", "sha256", "pointer", "value"} <= value.keys():
                _require(_same(self.at(value), value["value"]), "JSON field evidence differs")
                self.counts["json_pointer_values_rechecked"] += 1
            if {"path", "sha256", "pointer", "text", "text_sha256"} <= value.keys():
                _require(
                    isinstance(value["text"], str) and self.at(value) == value["text"],
                    "Official note text differs",
                )
                _require(
                    hashlib.sha256(value["text"].encode()).hexdigest() == value["text_sha256"],
                    "Official note text hash differs",
                )
                self.counts["note_pointer_texts_rechecked"] += 1
            selector = value.get("selector")
            if isinstance(selector, dict) and selector.get("kind") == "kv_literal_leaf":
                leaves = _leaves(keyvalue_tokens(self.raw(value).decode("utf-8")))
                expected = {k: v for k, v in selector.items() if k != "kind"}
                matches = [x for x in leaves if x["key_path"] == selector.get("key_path")]
                _require(
                    len(matches) == 1 and _same(matches[0], expected),
                    "KV selector is missing, ambiguous, or structurally different",
                )
                self.counts["literal_kv_field_values_rechecked"] += 1
            for nested in value.values():
                self.walk(nested)


def _index(rows, key):
    _require(isinstance(rows, list), "Missing explicit evidence inventory")
    result = {}
    for row in rows:
        identity = row.get(key) if isinstance(row, dict) else None
        _require(
            isinstance(identity, str) and identity and identity not in result,
            "Missing or duplicate evidence identity",
        )
        result[identity] = row
    return result


def _full_subject(evidence, name, subject, original, kind):
    source = original["source_evidence"]
    records, blocks, heroes = {}, {}, set()
    raw_items = subject["full_raw_objects"] if kind == "localization" else subject["raw_records"]
    raw_refs = source["raw_source_refs"]
    signatures = {
        evidence.signature(x, ("phase", "language", "pointer", "record_sha256")) for x in raw_refs
    }
    _require(len(raw_refs) == len(signatures) == 4, "Incomplete original bilingual inventory")
    for item in raw_items:
        ref, value = (
            (item["ref"], item["value"]) if kind == "localization" else (item, item["record"])
        )
        pair = (item.get("phase"), item.get("language"))
        _require(pair not in records and pair in _PAIRS, "Duplicate or invalid raw phase/language")
        _require(pair == (ref.get("phase"), ref.get("language")), "Raw metadata differs")
        _require(
            evidence.signature(ref, ("phase", "language", "pointer", "record_sha256"))
            in signatures,
            "Raw object is outside original subject sources",
        )
        actual = evidence.at(ref)
        _require(
            _same(actual, value) and canonical_sha256(actual) == ref["record_sha256"],
            "Complete raw object differs or is truncated",
        )
        _require(actual.get("name") == name, "Raw ability subject differs")
        pointer = ref["pointer"]
        _require(
            bool(re.fullmatch(r"/result/data/heroes/0/abilities/(0|[1-9][0-9]*)", pointer)),
            "Raw object is not a complete ability",
        )
        hero_list = evidence.json(ref)["result"]["data"]["heroes"]
        _require(
            len(hero_list) == 1 and type(hero_list[0].get("id")) is int, "Ambiguous hero container"
        )
        hero = hero_list[0]
        _require(
            sum(x.get("name") == name for x in hero["abilities"]) == 1,
            "Duplicate ability subject in hero container",
        )
        heroes.add(hero["id"])
        records[pair] = (ref, actual)
        evidence.counts["full_api_objects_rechecked"] += 1
    _require(
        set(records) == _PAIRS and sorted(heroes) == source["hero_ids"] and len(heroes) == 1,
        "Bilingual source matrix or hero ownership differs",
    )
    items = subject["complete_kv_blocks"] if kind == "localization" else subject["kv_blocks"]
    script_refs = source["script_source_refs"]
    signatures = {evidence.signature(x, ("phase", "block_sha256")) for x in script_refs}
    _require(len(script_refs) == len(signatures) == 2, "Incomplete original KV inventory")
    for item in items:
        ref, value = (
            (item["ref"], item["value"]) if kind == "localization" else (item, item["block"])
        )
        phase = item.get("phase")
        _require(
            phase in {"old", "new"} and phase not in blocks and ref.get("phase") == phase,
            "Duplicate or invalid KV phase",
        )
        _require(
            evidence.signature(ref, ("phase", "block_sha256")) in signatures,
            "KV block is outside original subject sources",
        )
        matches = [
            x
            for x in ability_definition_blocks(evidence.raw(ref).decode("utf-8"))
            if x["name"] == name
        ]
        _require(
            len(matches) == 1
            and _same(matches[0], value)
            and canonical_sha256(value) == ref["block_sha256"],
            "Complete KV block differs or is ambiguous",
        )
        owners = {
            evidence.json(r)["result"]["data"]["heroes"][0]["name"]
            for (p, _), (r, _) in records.items()
            if p == phase
        }
        _require(owners == {value["owner"]}, "KV and API hero ownership differ")
        if kind == "attribute_scope":
            _require(
                item["selector"]
                == {"kind": "complete_ability_definition", "name": name, "owner": value["owner"]},
                "KV block selector differs",
            )
            _require(
                _same(item["literal_fields"], _leaves(value["tokens"])),
                "KV literal inventory is truncated or changed",
            )
        blocks[phase] = (ref, value)
        evidence.counts["complete_kv_blocks_rechecked"] += 1
    _require(set(blocks) == {"old", "new"}, "Incomplete KV phase matrix")
    _require(_same(blocks["old"][1], blocks["new"][1]), "KV definition changed")
    _require(
        _same(records[("old", "english")][1], records[("new", "english")][1]),
        "English object changed",
    )
    if kind == "attribute_scope":
        _require(
            _same(records[("old", "schinese")][1], records[("new", "schinese")][1]),
            "Chinese object changed in attribute review",
        )
        _require(_same(subject["source_evidence"], source), "Subject continuity evidence differs")
        for field in (
            "complete_english_object_identical",
            "complete_schinese_object_identical",
            "complete_kv_definition_identical",
        ):
            _require(subject.get(field) is True, "Source equality declaration differs")
    return records, blocks, next(iter(heroes))


def _field_inventory(evidence, fields, records, required, phases):
    """Require the prescribed complete selection, not just individually true values."""
    expected = set()
    for (phase, _language), (ref, _) in records.items():
        if phase in phases:
            for field in required:
                expected.add((*evidence.signature(ref), ref["pointer"] + "/" + field))
    actual = []
    for field in fields:
        actual.append((*evidence.signature(field), field.get("pointer")))
        if "phase" in field or "language" in field:
            pair = (field.get("phase"), field.get("language"))
            _require(
                pair in records
                and evidence.signature(field) == evidence.signature(records[pair][0]),
                "Field phase or language differs from subject",
            )
        _require("value" in field, "Missing selected field value")
    _require(
        len(actual) == len(set(actual)) and set(actual) == expected,
        "Field evidence is truncated, duplicated, or belongs to another subject",
    )


def _local_subject(evidence, name, subject, records, blocks):
    _require(name in _LOCAL_FIELDS, "Unregistered localization subject")
    for key in (
        "english_complete_object_equal",
        "complete_kv_block_equal",
        "complete_kv_file_bytes_equal",
    ):
        _require(subject.get(key) is True, "Localization equality declaration differs")
    _require(
        subject.get("whole_localization_semantic_equivalence_certified") is False,
        "Localization cannot certify full semantic equivalence",
    )
    _require(
        evidence.raw(blocks["old"][0]) == evidence.raw(blocks["new"][0]), "Complete KV file changed"
    )
    old, new = records[("old", "schinese")][1], records[("new", "schinese")][1]
    difference = subject["raw_difference"]
    field = difference.get("pointer", "").removeprefix("/")
    _require(field in {"desc_loc", "shard_loc", "scepter_loc"}, "Unexpected localization field")
    _require(
        set(old) == set(new) and [k for k in old if not _same(old[k], new[k])] == [field],
        "Localization change is not the declared single field",
    )
    _require(
        difference == {"pointer": "/" + field, "old": old[field], "new": new[field]},
        "Localization difference values differ",
    )
    _require(
        isinstance(old[field], str)
        and isinstance(new[field], str)
        and old[field] == records[("old", "english")][1][field],
        "Old Chinese field is not the English placeholder",
    )
    placeholders = {
        phase: dict(Counter(re.findall(r"%[A-Za-z0-9_]+%", value)))
        for phase, value in (("old", old[field]), ("new", new[field]))
    }
    _require(
        _same(placeholders, subject["placeholder_multisets"])
        and placeholders["old"] == placeholders["new"],
        "Localization placeholders differ",
    )
    _require(
        subject.get("difference_cause") == "schinese_english_placeholder_replaced_by_localization",
        "Unregistered localization explanation",
    )
    _field_inventory(
        evidence, subject["positive_source_fields"], records, _LOCAL_FIELDS[name], {"new"}
    )
    selection = subject["kv_field_selection"]
    ref, block = blocks["new"]
    _require(
        evidence.signature(selection["source_ref"], ("phase", "block_sha256"))
        == evidence.signature(ref, ("phase", "block_sha256"))
        and selection["selector"] == {"name": name, "owner": block["owner"]},
        "Localization KV selector belongs to another definition",
    )
    leaves = _leaves(block["tokens"])
    expected_scalars = [
        {
            "key_path": x["key_path"],
            "token_pointer": "/tokens/" + str(x["token_index"]),
            "raw_token": x["value_token"],
        }
        for x in leaves
        if set(x["key_path"]) & _LOCAL_KV_KEYS[name]
    ]
    _require(
        _same(selection["scalars"], expected_scalars),
        "Localization KV field inventory is truncated",
    )
    seen = set()
    _require(bool(selection["scalars"]), "Missing localization KV fields")
    for scalar in selection["scalars"]:
        path = tuple(scalar["key_path"])
        matches = [x for x in leaves if x["key_path"] == scalar["key_path"]]
        _require(
            path not in seen
            and len(matches) == 1
            and scalar
            == {
                "key_path": matches[0]["key_path"],
                "token_pointer": "/tokens/" + str(matches[0]["token_index"]),
                "raw_token": matches[0]["value_token"],
            },
            "Localization KV scalar selector is ambiguous or changed",
        )
        seen.add(path)


def _hero_parameters(evidence, report, subject_data):
    heroes = {}
    for records, blocks, hero_id in subject_data.values():
        heroes.setdefault(hero_id, (records, blocks))
    seen = set()
    for item in report["hero_parameter_evidence"]:
        hero_id = item.get("hero_id")
        _require(
            type(hero_id) is int and hero_id in heroes and hero_id not in seen,
            "Hero parameter inventory differs",
        )
        seen.add(hero_id)
        records, blocks = heroes[hero_id]
        api_fields = (
            {"agi_gain", "primary_attr", "damage_min", "damage_max"}
            if hero_id == 57
            else {"agi_base", "agi_gain", "primary_attr", "damage_min", "damage_max", "armor"}
        )
        _require(hero_id in {57, 32}, "Unregistered attribute-scope hero")
        hero_records = {
            key: ({**ref, "pointer": "/result/data/heroes/0"}, value)
            for key, (ref, value) in records.items()
        }
        _field_inventory(evidence, item["api_fields"], hero_records, api_fields, {"old", "new"})
        changed = "agi_gain" if hero_id == 57 else "agi_base"
        expected_values = (1.7, 1.5) if hero_id == 57 else (30, 26)
        for phase, expected in zip(("old", "new"), expected_values, strict=True):
            for language in ("english", "schinese"):
                ref = records[(phase, language)][0]
                actual = evidence.json(ref)["result"]["data"]["heroes"][0][changed]
                _require(_same(actual, expected), "Registered hero attribute change differs")
        kv_names = {
            "AttributePrimary",
            "AttackDamageMin",
            "AttackDamageMax",
            "AttributeAgilityGain",
        }
        if hero_id == 32:
            kv_names.add("AttributeBaseAgility")
        actual = []
        for field in item["kv_fields"]:
            phase = field.get("phase")
            _require(
                phase in blocks
                and evidence.signature(field) == evidence.signature(blocks[phase][0]),
                "Hero KV field source differs",
            )
            path = field["selector"]["key_path"]
            _require(
                len(path) == 3 and path[:2] == ["DOTAHeroes", blocks[phase][1]["owner"]],
                "Hero KV field belongs to another container",
            )
            change_key = "AttributeAgilityGain" if hero_id == 57 else "AttributeBaseAgility"
            if path[-1] == change_key:
                expected = expected_values[0 if phase == "old" else 1]
                _require(
                    field["selector"]["value_literal"] == str(expected),
                    "KV attribute change differs",
                )
            actual.append((phase, path[-1]))
        _require(
            len(actual) == len(set(actual))
            and set(actual) == {(phase, key) for phase in ("old", "new") for key in kv_names},
            "Hero KV parameter inventory incomplete",
        )
    _require(seen == set(heroes), "Missing hero parameter evidence")


def verify_review_evidence(localization, attribute_scope, *, continuity, pins, repository_root):
    """Return preserved assessments and computed checks for authenticated review docs."""
    evidence = _Evidence(pins, repository_root)
    reports = {"localization": localization, "attribute_scope": attribute_scope}
    schemas = {
        "localization": "mechanics-localization-evidence-preparation/1",
        "attribute_scope": "patch742a-attribute-scope-engineering-review/1",
    }
    _require(
        continuity.get("schema") == "mechanics-patch-continuity/1"
        and continuity.get("baseline_patch") == "7.42"
        and continuity.get("target_patch") == "7.42a",
        "Expected reconstructed 7.42a continuity",
    )
    for kind, report in reports.items():
        _require(
            report.get("schema") == schemas[kind]
            and report.get("baseline_patch") == "7.42"
            and report.get("target_patch") == "7.42a",
            "Review schema or patch differs",
        )
        for flag in _CLOSED[:3]:
            _require(
                report.get(flag) is False and continuity.get(flag) is False,
                "Review capability is open",
            )
        evidence.inventory_for(report)
    _require(
        localization.get("target_user_approved_for_patch") is False
        and attribute_scope.get("target_user_approval") is False
        and attribute_scope.get("patch_admission_allowed") is False
        and attribute_scope.get("new_collection_performed") is False
        and attribute_scope.get("tracked_files_modified") is False,
        "Review cannot approve a patch",
    )
    inputs = localization["input"]
    _require(_same(evidence.json(inputs["continuity"]), continuity), "Continuity input differs")
    _require(
        _same(evidence.json(inputs["registered_scope"]), continuity["impact_scope"]),
        "Registered impact scope differs",
    )
    notes_ref = continuity["impact_scope"]["patchnotes"]
    _require(
        evidence.signature(notes_ref) == evidence.signature(inputs["official_patchnotes"]),
        "Official note source differs",
    )
    notes = _index(continuity["impact_scope"]["notes"], "pointer")
    for pointer, note in notes.items():
        text = _pointer(evidence.json(notes_ref), pointer)
        _require(
            isinstance(text, str)
            and hashlib.sha256(text.encode()).hexdigest() == note["note_sha256"],
            "Registered official note differs",
        )
    triage = evidence.json(inputs["triage"])
    batches = triage["recommended_batches"]
    selected = {}
    for kind, priorities in (("localization", {1, 2}), ("attribute_scope", {3})):
        chosen = [x for x in batches if x["priority"] in priorities]
        _require(len(chosen) == len(priorities), "Review selection priorities differ")
        ids = [rid for batch in chosen for rid in batch["review_ids"]]
        _require(len(ids) == len(set(ids)), "Duplicate selected review identity")
        selected[kind] = set(ids)
    _require(
        evidence.signature(attribute_scope["selection_ref"]) == evidence.signature(inputs["triage"])
        and set(evidence.at(attribute_scope["selection_ref"])) == selected["attribute_scope"]
        and set(attribute_scope["selected_review_ids"]) == selected["attribute_scope"],
        "Attribute selection differs",
    )
    originals = _index(continuity["rows"], "review_id")
    seen, result = set(), []
    subject_data = {}
    for kind, report in reports.items():
        rows = _index(report["rows"], "review_id")
        _require(
            set(rows) == selected[kind] and not seen.intersection(rows),
            "Review row inventory differs",
        )
        seen.update(rows)
        subjects = (
            _index(report["subjects"], "subject") if kind == "localization" else report["subjects"]
        )
        _require(
            set(subjects) == {row["subject"] for row in rows.values()}, "Subject inventory differs"
        )
        subject_data[kind] = {}
        for name, subject in subjects.items():
            matching = [originals[rid] for rid, row in rows.items() if row["subject"] == name]
            _require(
                all(
                    x["subject"] == name
                    and _same(x["source_evidence"], matching[0]["source_evidence"])
                    for x in matching
                ),
                "Inconsistent source evidence for subject",
            )
            data = _full_subject(evidence, name, subject, matching[0], kind)
            subject_data[kind][name] = data
            if kind == "localization":
                _require(
                    subject.get("hero_ids") == matching[0]["source_evidence"]["hero_ids"],
                    "Localization hero ownership differs",
                )
                _local_subject(evidence, name, subject, *data[:2])
        for index, row in enumerate(report["rows"]):
            rid, name = row["review_id"], row["subject"]
            old = originals[rid]
            _require(
                row["subject"] == old["subject"]
                and row["mechanism"] == old["mechanism"]
                and row["baseline_row_sha256"]
                == old["baseline_row_sha256"]
                == canonical_sha256(row["baseline_row"])
                and _same(row["baseline_row"], old["baseline_row"])
                and _same(row["original_blockers"], old["blockers"]),
                "Original row or blockers differ",
            )
            _require(
                evidence.signature(row["continuity_ref"])
                == evidence.signature(inputs["continuity"])
                and _same(evidence.at(row["continuity_ref"]), old),
                "Continuity row pointer differs",
            )
            for flag in _CLOSED:
                _require(row.get(flag) is False, "Assessment capability is open")
            vocabulary = row["vocabulary_ref"]
            _require(
                evidence.signature(vocabulary) == evidence.signature(inputs["vocabulary"])
                and vocabulary["value"].get("id") == row["mechanism"],
                "Vocabulary mechanism differs",
            )
            records, blocks, hero_id = subject_data[kind][name]
            expected_hits = [
                p
                for p, note in notes.items()
                if name in note["subjects"]
                or hero_id in note["hero_ids"]
                or row["mechanism"] in note["mechanisms"]
            ]
            _require(
                set(expected_hits) == set(old["impact_note_pointers"]),
                "Original note scope differs",
            )
            _require(
                old["engineering_continuity"]["continuous"] is True
                and old["engineering_continuity"]["impact_note_pointers"] == [],
                "Engineering dependency review remains unresolved",
            )
            if kind == "localization":
                _require(
                    row["original_blockers"] == ["raw_record_changed"]
                    and expected_hits == []
                    and subjects[name]["official_note_scope_matches"] == []
                    and old["source_equivalent"] is False,
                    "Localization has additional blockers",
                )
                _require(
                    _pointer(report, row["subject_evidence_pointer"]) is subjects[name],
                    "Localization subject evidence pointer differs",
                )
                _require(
                    _same(evidence.at(row["baseline_ref"]), row["baseline_row"]),
                    "Baseline row pointer differs",
                )
                for flag in (
                    "mechanics_admitted",
                    "reuse_eligible_changed",
                    "runtime_verified",
                    "semantic_admission_granted",
                    "source_difference_label_changed",
                ):
                    _require(row.get(flag) is False, "Localization applied an unauthorized change")
                for field, original_field in (
                    ("original_candidate_usable", "baseline_candidate_usable"),
                    ("original_user_approved_for_patch", "baseline_user_approved_for_patch"),
                    ("original_source_equivalent", "source_equivalent"),
                ):
                    _require(
                        _same(row.get(field), old[original_field]), "Historical status differs"
                    )
                proposal = row["proposed_resolution"]
                _require(
                    proposal.get("applied") is False
                    and proposal.get("tag") == "raw_record_changed"
                    and proposal.get("status")
                    == "source_difference_explained_for_existing_predicate",
                    "Unregistered localization resolution",
                )
                _require(
                    row["preserved_conditions_and_limits"][: len(subjects[name]["limits"])]
                    == subjects[name]["limits"],
                    "Localization conditions were lost",
                )
                historical = row["historical_policy_ref"]
                _require(
                    (historical is not None)
                    == (row["baseline_row"]["basis"] == "user:U98" and row["mechanism"] == "slow"),
                    "Historical ruling reference missing",
                )
                if historical is not None:
                    lines = evidence.raw(historical).decode("utf-8").splitlines()
                    line = historical.get("line")
                    _require(
                        historical.get("decision") == "U98"
                        and type(line) is int
                        and 1 <= line <= len(lines)
                        and "减速" in lines[line - 1]
                        and row["baseline_row"]["basis"] == "user:U98",
                        "Historical ruling differs",
                    )
                    _require(
                        row["mechanism_source_support"]
                        == "historical_user_definition_retained_not_reproved",
                        "Historical ruling was promoted to current source proof",
                    )
                outcome = "source_difference_label_review_complete"
            else:
                _require(
                    row["original_blockers"] == ["official_note_scope_requires_review"]
                    and old["source_equivalent"] is True
                    and row["original_review_lane"] == old["review_lane"]
                    and row["complete_source_equality_reverified"] is True
                    and row["kv_evidence_subject_key"] == name,
                    "Attribute continuity differs",
                )
                _require(
                    row["recommendation_applied"] is False
                    and row["patch_admission_allowed"] is False
                    and row["source_difference_labels_to_close"] == [],
                    "Attribute review changed admission",
                )
                _field_inventory(
                    evidence,
                    row["predicate_evidence"],
                    records,
                    _PREDICATE_FIELDS[row["mechanism"]],
                    {"old", "new"},
                )
                note_rows = _index(row["note_evidence"], "pointer")
                _require(
                    set(note_rows) == set(expected_hits), "Attribute note evidence is incomplete"
                )
                for pointer, note in note_rows.items():
                    scope = notes[pointer]
                    _require(
                        evidence.signature(note) == evidence.signature(notes_ref)
                        and _same(note["original_scope"], scope)
                        and scope["hero_ids"] == [hero_id]
                        and not scope["subjects"]
                        and not scope["mechanisms"]
                        and not scope["capability_blocks"]
                        and scope["scope_status"] == "resolved",
                        "Attribute note scope differs",
                    )
                    match = re.fullmatch(
                        r"/heroes/(0|[1-9][0-9]*)/hero_notes/(0|[1-9][0-9]*)/note", pointer
                    )
                    _require(
                        match is not None
                        and evidence.json(note)["heroes"][int(match[1])]["hero_id"] == hero_id,
                        "Official note belongs to another hero",
                    )
                retain = rid == _RETAINED
                _require((name == "riki_innate_backstab") == retain, "Unregistered backstab review")
                _require(
                    row["scope_recommendation"]
                    == (
                        "retain_scope_due_to_direct_numeric_dependency"
                        if retain
                        else "reviewed_nonimpacting_for_predicate"
                    )
                    and row["recommended_remove_blockers"] == ([] if retain else old["blockers"])
                    and row["recommended_retain_blockers"] == (old["blockers"] if retain else []),
                    "Attribute recommendation differs from registered bounded review",
                )
                _require(
                    bool(row["semantic_limits"]) and bool(row["numeric_or_runtime_dependencies"]),
                    "Attribute semantic or runtime limits missing",
                )
                outcome = "scope_blocker_retained" if retain else "scope_narrowing_recommended"
            result.append(
                {"kind": kind, "index": index, "assessment": deepcopy(row), "outcome": outcome}
            )
            evidence.counts["baseline_rows_rechecked"] += 1
    _hero_parameters(evidence, attribute_scope, subject_data["attribute_scope"])
    for report in reports.values():
        evidence.walk(report)
    pins.verify()
    return {
        "rows": result,
        "verification": {
            **dict(evidence.counts),
            "triage_selection_exact": True,
            "official_notes_rechecked": len(notes),
            "source_drift": [],
        },
    }
