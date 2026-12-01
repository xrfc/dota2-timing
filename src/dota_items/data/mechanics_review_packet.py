"""Recheck a fixed source review packet without interpreting or admitting mechanics.

The caller reconstructs the registered continuity with ``read_continuity`` first.
This module compares complete source objects/definitions; it neither publishes
dynamic artifacts nor turns unchanged text into a semantic non-impact judgment.
"""

import hashlib
import re
from collections import Counter
from copy import deepcopy
from pathlib import Path

from dota_items.data.mechanics_patch_continuity import canonical_sha256
from dota_items.data.mechanics_review_packet_cases import BATCH4_CASES
from dota_items.data.mechanics_source_blocks import ability_definition_blocks
from dota_items.data.patch_asset_evidence import decode_json, validate_ref
from dota_items.data.patch_source_delta import json_changes
from dota_items.data.source_io import read_source_bytes

PURPOSE = "bounded_source_review_packet"
CLOSED_CAPABILITIES = dict.fromkeys(
    (
        "formal_use_allowed",
        "action_review_allowed",
        "training_allowed",
        "scoring_allowed",
        "patch_admission_allowed",
        "target_user_approval",
        "target_user_approved_for_patch",
        "mechanics_admitted",
        "reuse_eligible",
        "runtime_verified",
        "semantic_nonimpact_certified",
    ),
    False,
)
_BLOCKERS = ["official_note_scope_requires_review", "raw_record_changed", "script_block_changed"]
_ENGINEERING = {
    "continuous": True,
    "dependencies": [],
    "impact_note_pointers": [],
    "reasons": [],
    "required": False,
}
_PATCHNOTES = (
    "knowledge/mechanics/reviews/patch-update-2026-12-01/valve-patchnotes-7.42a-english.json"
)

# API selectors: (special_values index, exact name, old vector, new vector).
# KV selectors: (complete key path, old literal, new literal); equal values are coverage anchors.
CASES = {
    "juggernaut_bladeform": {
        "hero_id": 8,
        "ability_id": 1210,
        "owner": "npc_dota_hero_juggernaut",
        "ability_index": 3,
        "rows": {"400de0c681b1e02ea11d": "break_sensitive", "7569f06dc11d7079d504": "haste"},
        "api": [(0, "max_stacks", [10], [12])],
        "kv": [("AbilityValues/max_stacks", "10", "12")],
        "notes": [
            ("/heroes/0/abilities/0/ability_notes/0/note", "Max Stacks increased from 10 to 12")
        ],
    },
    "sven_wrath_of_god": {
        "hero_id": 18,
        "ability_id": 1234,
        "owner": "npc_dota_hero_sven",
        "ability_index": 4,
        "rows": {"ea48148a8a42a9c7126d": "break_sensitive"},
        "api": [(0, "bonus_damage_per_str", [0.08], [0.15])],
        "kv": [
            ("AbilityValues/bonus_damage_per_str/value", "0.08", "0.15"),
            ("AbilityValues/bonus_damage_per_str/hero_levelup", "0.02", "0.01"),
        ],
        "notes": [
            (
                "/heroes/4/abilities/0/ability_notes/0/note",
                "Damage per Strength rescaled from 0.08 + 0.02 per level to 0.15 + 0.01 per level",
            )
        ],
        "growth": (0, "bonus_damage_per_str", "0.02", "0.01"),
    },
    "sven_gods_strength": {
        "hero_id": 18,
        "ability_id": 5097,
        "owner": "npc_dota_hero_sven",
        "ability_index": 3,
        "rows": {"304df668c0602915d594": "slow_resistance"},
        "api": [(1, "bonus_slow_resistance", [40], [30])],
        "kv": [("AbilityValues/bonus_slow_resistance/value", "40", "30")],
        "notes": [
            (
                "/heroes/4/abilities/1/ability_notes/0/note",
                "Slow Resistance decreased from 40% to 30%",
            )
        ],
    },
    "naga_siren_eelskin": {
        "hero_id": 89,
        "ability_id": 1370,
        "owner": "npc_dota_hero_naga_siren",
        "ability_index": 3,
        "rows": {"64c11def15895d5fe6e9": "break_sensitive", "1e9247460912e9655999": "evasion"},
        "api": [(0, "evasion_per_naga", [4], [5]), (1, "radius", [900], [1200])],
        "kv": [
            ("AbilityValues/evasion_per_naga/value", "4.0", "5.0"),
            ("AbilityValues/radius/value", "900", "1200"),
            ("AbilityValues/evasion_per_naga/hero_levelup", "0.1", "0.1"),
        ],
        "notes": [
            (
                "/heroes/26/abilities/0/ability_notes/0/note",
                "Evasion per Naga increased from 4% + 0.1% per level to 5% + 0.1% per level",
            ),
            ("/heroes/26/abilities/0/ability_notes/1/note", "Radius increased from 900 to 1200"),
        ],
        "growth": (0, "evasion_per_naga", "0.1", "0.1"),
    },
    "primal_beast_colossal": {
        "hero_id": 137,
        "ability_id": 1432,
        "owner": "npc_dota_hero_primal_beast",
        "ability_index": 5,
        "rows": {
            "b594dce77cc2e1603cdc": "break_sensitive",
            "e508371d842a282a8e44": "slow_resistance",
        },
        "api": [(2, "slow_resistance_per_threshold", [1], [0.75])],
        "kv": [("AbilityValues/slow_resistance_per_threshold", "1", "0.75")],
        "notes": [
            (
                "/heroes/36/abilities/0/ability_notes/0/note",
                "Slow Resistance per 100 Max Health decreased from 1% to 0.75%",
            )
        ],
    },
    "faceless_void_time_dilation": {
        "hero_id": 41,
        "ability_id": 5691,
        "owner": "npc_dota_hero_faceless_void",
        "ability_index": 1,
        "rows": {
            "audit:faceless_void_time_dilation:aoe_damage:base": "aoe_damage",
            "audit:faceless_void_time_dilation:attack_slow:base": "attack_slow",
            "ecf43041929141ab3503": "haste",
            "d4e042c2a903cd1ec45d": "slow",
        },
        "api": [(5, "damage_per_stack", [6, 8, 10, 12], [9, 10, 11, 12])],
        "kv": [("AbilityValues/damage_per_stack/value", "6 8 10 12", "9 10 11 12")],
        "notes": [
            (
                "/heroes/11/abilities/0/ability_notes/0/note",
                "Bonus DPS per Stack increased from 6/8/10/12 to 9/10/11/12",
            )
        ],
    },
    "medusa_stone_gaze": {
        "hero_id": 94,
        "ability_id": 5507,
        "owner": "npc_dota_hero_medusa",
        "ability_index": 5,
        "rows": {
            "audit:medusa_stone_gaze:attack_slow:base": "attack_slow",
            "86588fbad855882e8615": "incoming_damage_amp",
            "c3497672954ef31d7a38": "slow",
            "1d7bad12136c50586554": "stun",
        },
        "api": [(1, "duration", [5, 5.5, 6], [4.5, 5, 5.5])],
        "kv": [("AbilityValues/duration/value", "5 5.5 6", "4.5 5 5.5")],
        "notes": [
            (
                "/heroes/28/abilities/0/ability_notes/0/note",
                "Duration decreased from 5/5.5/6s to 4.5/5/5.5s",
            )
        ],
    },
    "skadi": {
        "hero_id": None,
        "ability_id": 160,
        "owner": None,
        "ability_index": None,
        "rows": {
            "audit:skadi:attack_modifier:item": "attack_modifier",
            "audit:skadi:attack_slow:item": "attack_slow",
            "b3fb210d5160471afc78": "heal_reduction",
            "70c1ed32fadd612d1c9d": "slow",
        },
        "api": [(0, "bonus_all_stats", [35], [32])],
        "kv": [("AbilityValues/bonus_all_stats", "35", "32")],
        "notes": [
            ("/items/1/ability_notes/0/note", "All Attributes bonus decreased from +35 to +32")
        ],
    },
}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _same(left, right):
    return canonical_sha256(left) == canonical_sha256(right)


def _at(value, pointer):
    _require(isinstance(pointer, str) and pointer.startswith("/"), "Invalid source selector")
    for token in pointer[1:].split("/"):
        _require(not re.search(r"~(?![01])", token), "Invalid pointer escape")
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(value, list):
            _require(
                bool(re.fullmatch(r"0|[1-9][0-9]*", token)) and int(token) < len(value),
                "Invalid source index",
            )
            value = value[int(token)]
        else:
            _require(isinstance(value, dict) and token in value, "Missing source member")
            value = value[token]
    return value


def _index(rows, key):
    _require(isinstance(rows, list), "Explicit inventory required")
    result = {}
    for row in rows:
        value = row.get(key) if isinstance(row, dict) else None
        _require(
            isinstance(value, str) and value and value not in result,
            "Duplicate or missing inventory ID",
        )
        result[value] = row
    return result


class _Sources:
    def __init__(self, pins, root):
        self.root, self.pins, self.cache = Path(root), pins, {}
        _require(
            self.root.is_absolute() and self.root.resolve() == self.root,
            "Noncanonical repository root",
        )

    def raw(self, ref, expected):
        _require(
            isinstance(ref, dict) and ref.get("path") == str(self.root / expected),
            "Source path identity mismatch",
        )
        pin = {"path": ref["path"], "sha256": ref.get("sha256")}
        path = validate_ref(pin)
        key = (pin["path"], pin["sha256"])
        if key not in self.cache:
            raw = read_source_bytes(path)
            _require(hashlib.sha256(raw).hexdigest() == pin["sha256"], "Source digest mismatch")
            self.pins.add(pin)
            self.cache[key] = raw
        return self.cache[key]


def _source_path(case, phase, language=None):
    date = {"old": "2026-11-19", "new": "2026-12-01"}[phase]
    if language is not None:
        if case["hero_id"] is None:
            return f"knowledge/items/sources/itemdata-english-{date}/items.json"
        return (
            f"knowledge/hero-capabilities/snapshots/{date}/sources/"
            f"hero-{case['hero_id']}-{language}.json"
        )
    suffix = (
        f"{date}-items/sources/scripts/npc/items.txt"
        if case["hero_id"] is None
        else f"{date}/sources/scripts/npc/heroes/{case['owner']}.txt"
    )
    return "knowledge/game-files/snapshots/" + suffix


def _api(name, case, proof, sources):
    item = case["hero_id"] is None
    engine_name = "item_" + name if item else name
    expected_pairs = {
        (p, lang)
        for p in ("old", "new")
        for lang in (("english",) if item else ("english", "schinese"))
    }
    refs, objects = proof.get("raw_source_refs"), {}
    _require(
        isinstance(refs, list) and len(refs) == len(expected_pairs), "Incomplete API inventory"
    )
    inventory = []
    for ref in refs:
        _require(
            isinstance(ref, dict)
            and set(ref)
            == {"path", "sha256", "phase", "pointer", "record_sha256"}
            | (set() if item else {"language"}),
            "Unexpected API reference fields",
        )
        pair = (ref["phase"], ref.get("language", "english"))
        _require(pair in expected_pairs and pair not in objects, "Duplicate API phase/language")
        phase, language = pair
        pointer = "/" + name if item else f"/result/data/heroes/0/abilities/{case['ability_index']}"
        _require(ref["pointer"] == pointer, "API selector identity mismatch")
        doc = decode_json(sources.raw(ref, _source_path(case, phase, language)))
        if not item:
            heroes = _at(doc, "/result/data/heroes")
            _require(isinstance(heroes, list) and len(heroes) == 1, "Ambiguous hero container")
            hero = heroes[0]
            _require(
                type(hero.get("id")) is int
                and hero["id"] == case["hero_id"]
                and hero.get("name") == case["owner"],
                "API hero identity mismatch",
            )
            _require(
                sum(isinstance(a, dict) and a.get("name") == engine_name for a in hero["abilities"])
                == 1,
                "Duplicate ability identity",
            )
        value = _at(doc, pointer)
        _require(
            isinstance(value, dict)
            and value.get("name") == engine_name
            and type(value.get("id")) is int
            and value["id"] == case["ability_id"]
            and value.get("is_item") is item,
            "API ability identity mismatch",
        )
        _require(
            canonical_sha256(value) == ref["record_sha256"], "Complete API object digest mismatch"
        )
        specials = value.get("special_values")
        _index(specials, "name")
        for index, parameter, old, new in case["api"]:
            _require(
                index < len(specials)
                and specials[index]["name"] == parameter
                and _same(specials[index].get("values_float"), old if phase == "old" else new),
                "API parameter selector or values mismatch",
            )
        for field, old, new in case.get("api_fields", []):
            _require(
                _same(value.get(field), old if phase == "old" else new),
                "API mirror field or values mismatch",
            )
        for registered_language, pointer, old, new in case.get("api_text", []):
            if language == registered_language:
                _require(
                    _at(value, pointer) == (old if phase == "old" else new),
                    "Registered API text differs",
                )
        if "growth" in case:
            index, _, _, _ = case["growth"]
            _require("hero_levelup" not in specials[index], "API growth coverage changed")
        objects[pair] = value
        inventory.append(
            {"source_ref": deepcopy(ref), "complete_object_sha256": canonical_sha256(value)}
        )
    expected_changes = [
        change
        for index, _, old, new in case["api"]
        for change in json_changes(old, new, f"/special_values/{index}/values_float")
    ]
    expected_changes.extend(
        change
        for field, old, new in case.get("api_fields", [])
        for change in json_changes(old, new, f"/{field}")
    )
    differences = []
    for language in ("english",) if item else ("english", "schinese"):
        changes = json_changes(objects[("old", language)], objects[("new", language)])
        expected = expected_changes + [
            change
            for registered_language, pointer, old, new in case.get("api_text", [])
            if language == registered_language
            for change in json_changes(old, new, pointer)
        ]
        _require(
            _same(
                {c["pointer"]: c for c in changes},
                {c["pointer"]: c for c in expected},
            ),
            "Unexpected complete API difference",
        )
        differences.extend({"language": language, **change} for change in changes)
    return inventory, differences


def _leaves(tokens):
    """Keep lossless KV positions and reject duplicate keys instead of collapsing them."""
    result = []

    def unquote(token):
        return token[1:-1] if token.startswith('"') else token

    def walk(index, parents, nested=False):
        seen = set()
        while index < len(tokens):
            key = tokens[index]
            if key == "}":
                _require(nested, "Unbalanced KV structure")
                return index + 1
            _require(key != "{" and index + 1 < len(tokens), "Incomplete KV entry")
            name, value = unquote(key), tokens[index + 1]
            _require(name not in seen, "Duplicate KV key")
            seen.add(name)
            _require(value != "}", "Missing KV value")
            path = parents + (name,)
            if value == "{":
                index = walk(index + 2, path, True)
            else:
                result.append(
                    {
                        "key_path": list(path),
                        "occurrence": 1,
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


def _kv(name, case, proof, sources):
    refs, blocks, leaves, inventory = proof.get("script_source_refs"), {}, {}, []
    _require(isinstance(refs, list) and len(refs) == 2, "Incomplete KV inventory")
    for ref in refs:
        _require(
            isinstance(ref, dict) and set(ref) == {"path", "sha256", "phase", "block_sha256"},
            "Unexpected KV reference fields",
        )
        phase = ref["phase"]
        _require(phase in {"old", "new"} and phase not in blocks, "Duplicate KV phase")
        engine_name = "item_" + name if case["hero_id"] is None else name
        matches = [
            b
            for b in ability_definition_blocks(sources.raw(ref, _source_path(case, phase)).decode())
            if b["name"] == engine_name
        ]
        _require(
            len(matches) == 1 and matches[0]["owner"] == case["owner"],
            "KV definition identity mismatch",
        )
        block = matches[0]
        _require(
            canonical_sha256(block) == ref["block_sha256"], "Complete KV definition digest mismatch"
        )
        blocks[phase] = block
        leaves[phase] = {"/".join(leaf["key_path"]): leaf for leaf in _leaves(block["tokens"])}
        inventory.append(
            {"source_ref": deepcopy(ref), "complete_definition_sha256": canonical_sha256(block)}
        )
    differences, selectors, expected = [], [], []
    for path, old, new in case["kv"]:
        left, right = leaves["old"].get(path), leaves["new"].get(path)
        _require(
            left is not None
            and right is not None
            and left["literal"] == old
            and right["literal"] == new
            and left["token_index"] == right["token_index"],
            "KV parameter selector or values mismatch",
        )
        selector = {k: left[k] for k in ("key_path", "occurrence", "token_index")}
        selectors.append({**selector, "old": old, "new": new})
        if old != new:
            change = {
                "pointer": f"/tokens/{left['token_index']}",
                "change": "replaced",
                "old": left["raw_token"],
                "new": right["raw_token"],
            }
            expected.append(change)
            differences.append({**selector, **change})
    changes = json_changes(blocks["old"], blocks["new"])
    _require(
        _same(changes, sorted(expected, key=lambda c: int(c["pointer"].rsplit("/", 1)[1]))),
        "Unexpected complete KV difference",
    )
    return inventory, differences, selectors


def _notes(name, case, scopes, official, note_ref):
    result = []
    for pointer, text in case["notes"]:
        scope = scopes.get(pointer)
        _require(
            isinstance(scope, dict)
            and scope.get("subjects") == [name]
            and scope.get("hero_ids") == []
            and scope.get("mechanisms") == []
            and scope.get("capability_blocks") == []
            and scope.get("classification") == "parameter_change"
            and scope.get("scope_status") == "resolved",
            "Nonlocal or unresolved official scope",
        )
        _require(
            _at(official, pointer) == text
            and hashlib.sha256(text.encode()).hexdigest() == scope.get("note_sha256"),
            "Official note text or digest mismatch",
        )
        if case["hero_id"] is None:
            item = _at(official, pointer.split("/ability_notes/")[0])
            _require(
                type(item.get("ability_id")) is int and item["ability_id"] == case["ability_id"],
                "Official item identity mismatch",
            )
        else:
            ability = _at(official, pointer.split("/ability_notes/")[0])
            hero = _at(official, pointer.split("/abilities/")[0])
            _require(
                type(hero.get("hero_id")) is int
                and hero["hero_id"] == case["hero_id"]
                and type(ability.get("ability_id")) is int
                and ability["ability_id"] == case["ability_id"],
                "Official hero/ability identity mismatch",
            )
        result.append(
            {
                "source_ref": deepcopy(note_ref),
                "pointer": pointer,
                "text": text,
                "scope": deepcopy(scope),
            }
        )
    return result


def build_review_packet_evidence(continuity, *, pins, repository_root, batch="batch3"):
    """Recheck registered sources and return evidence only, with every effective gate closed."""
    _require(
        isinstance(batch, str) and batch in {"batch3", "batch4"}, "Unknown mechanics review batch"
    )
    cases = CASES if batch == "batch3" else BATCH4_CASES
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
        "Original lane summary mismatch",
    )
    selected = {
        rid: r
        for rid, r in originals.items()
        if r.get("subject") in cases and r.get("review_lane") == "engineering_review_required"
    }
    _require(
        set(selected) == {rid for case in cases.values() for rid in case["rows"]},
        "Fixed review row inventory mismatch",
    )
    sources = _Sources(pins, repository_root)
    impact = continuity.get("impact_scope", {})
    _require(
        impact.get("schema") == "mechanics-patch-impact-scope/1"
        and impact.get("baseline_patch") == "7.42"
        and impact.get("target_patch") == "7.42a",
        "Patch impact identity mismatch",
    )
    scopes = _index(impact.get("notes"), "pointer")
    ref = impact.get("patchnotes")
    _require(
        isinstance(ref, dict)
        and set(ref) == {"path", "sha256"}
        and ref["path"] in {_PATCHNOTES, str(sources.root / _PATCHNOTES)},
        "Official source identity mismatch",
    )
    note_ref = {**ref, "path": str(sources.root / _PATCHNOTES)}
    official = decode_json(sources.raw(note_ref, _PATCHNOTES))
    for pointer, scope in scopes.items():
        text = _at(official, pointer)
        _require(
            isinstance(text, str)
            and hashlib.sha256(text.encode()).hexdigest() == scope.get("note_sha256"),
            "Original official note digest mismatch",
        )
    positions = {r["review_id"]: i for i, r in enumerate(continuity["rows"])}
    subjects, rows = [], []
    for name, case in cases.items():
        old_rows = [selected[rid] for rid in case["rows"]]
        proof = old_rows[0].get("source_evidence", {})
        _require(
            proof.get("kind") == ("item" if case["hero_id"] is None else "hero")
            and proof.get("hero_ids") == ([] if case["hero_id"] is None else [case["hero_id"]])
            and proof.get("source_equivalent") is False
            and proof.get("reasons") == ["raw_record_changed", "script_block_changed"],
            "Unexpected source evidence identity",
        )
        for old in old_rows:
            baseline = old.get("baseline_row")
            _require(
                isinstance(baseline, dict)
                and baseline.get("review_id") == old["review_id"]
                and old.get("subject") == name
                and baseline.get("subject") == name
                and baseline.get("mechanism")
                == old.get("mechanism")
                == case["rows"][old["review_id"]]
                and canonical_sha256(baseline) == old.get("baseline_row_sha256")
                and baseline.get("candidate_usable") is True
                and old.get("baseline_candidate_usable") is True
                and type(baseline.get("user_approved_for_patch")) is bool
                and old.get("baseline_user_approved_for_patch")
                is baseline["user_approved_for_patch"]
                and isinstance(baseline.get("condition"), dict),
                "Original row identity, conditions or digest mismatch",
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
                "Original blockers or capabilities changed",
            )
            hits = sorted(
                pointer
                for pointer, scope in scopes.items()
                if name in scope["subjects"]
                or case["hero_id"] in scope["hero_ids"]
                or old["mechanism"] in scope["mechanisms"]
            )
            _require(
                hits == sorted(p for p, _ in case["notes"]) == old.get("impact_note_pointers"),
                "Additional or missing official scope",
            )
        api_refs, api_diff = _api(name, case, proof, sources)
        kv_refs, kv_diff, selectors = _kv(name, case, proof, sources)
        notes = _notes(name, case, scopes, official, note_ref)
        coverage = [
            {
                "parameter": parameter,
                "api_selector": f"/special_values/{index}/values_float",
                "old_values": deepcopy(old),
                "new_values": deepcopy(new),
                "coverage": "registered_api_kv_note_values",
            }
            for index, parameter, old, new in case["api"]
        ]
        coverage.extend(
            {
                "parameter": field,
                "api_selector": f"/{field}",
                "old_values": deepcopy(old),
                "new_values": deepcopy(new),
                "coverage": "registered_api_mirror_values",
            }
            for field, old, new in case.get("api_fields", [])
        )
        if "growth" in case:
            index, parameter, old, new = case["growth"]
            coverage.append(
                {
                    "parameter": parameter + "/hero_levelup",
                    "api_selector": None,
                    "api_coverage": "growth_not_exposed_in_registered_special_values_entry",
                    "api_entry_checked": f"/special_values/{index}",
                    "kv_key_path": ["AbilityValues", parameter, "hero_levelup"],
                    "old_literal": old,
                    "new_literal": new,
                    "coverage": "kv_and_official_note_only",
                }
            )
        subjects.append(
            {
                "subject": name,
                "source_kind": proof["kind"],
                "hero_id": case["hero_id"],
                "ability_id": case["ability_id"],
                "owner": case["owner"],
                "api_objects": api_refs,
                "kv_definitions": kv_refs,
                "api_differences": api_diff,
                "kv_differences": kv_diff,
                "kv_parameter_selectors": selectors,
                "notes": notes,
                "parameter_coverage": coverage,
                **CLOSED_CAPABILITIES,
            }
        )
        for old in old_rows:
            rows.append(
                {
                    "review_id": old["review_id"],
                    "subject": name,
                    "mechanism": old["mechanism"],
                    "continuity_pointer": f"/rows/{positions[old['review_id']]}",
                    "original_continuity_row": deepcopy(old),
                    "original_blockers": deepcopy(old["blockers"]),
                    "effective_blockers": deepcopy(old["blockers"]),
                    "condition": deepcopy(old["baseline_row"]["condition"]),
                    "subject_pointer": f"/subjects/{len(subjects) - 1}",
                    **CLOSED_CAPABILITIES,
                }
            )
    pins.verify()
    changes = [change for subject in subjects for change in subject["api_differences"]]
    numeric_changes = [
        c
        for c in changes
        if all(type(c[key]) in (int, float) for key in ("old", "new") if key in c)
    ]
    result = {
        "schema": "mechanics-review-packet-evidence/1",
        "purpose": PURPOSE,
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "continuity_document_sha256": canonical_sha256(continuity),
        "source_refs": {"patchnotes": note_ref},
        "original_continuity_summary": deepcopy(continuity["summary"]),
        "summary": {
            "subjects": len(subjects),
            "rows": len(rows),
            "engineering_review_rows_unchanged": lanes.get("engineering_review_required", 0),
            "engineering_rows_outside_this_packet": lanes.get("engineering_review_required", 0)
            - len(rows),
            "production_labels_changed": 0,
            "formal_admitted_rows": 0,
            "new_user_approvals": 0,
            "runtime_events_verified": 0,
        },
        "verification": {
            "complete_api_objects_rechecked": sum(len(s["api_objects"]) for s in subjects),
            "complete_kv_definitions_rechecked": sum(len(s["kv_definitions"]) for s in subjects),
            "api_changed_numeric_leaves": len(numeric_changes),
            "kv_changed_scalars": sum(len(s["kv_differences"]) for s in subjects),
            "parameter_notes_reconciled": sum(len(s["notes"]) for s in subjects),
            "official_notes_rechecked": len(scopes),
            "baseline_rows_rechecked": len(rows),
            "source_files_rechecked": len(sources.cache),
            "source_drift": [],
        },
        "subjects": subjects,
        "rows": rows,
        "limits_zh": [
            "本包仅核对固定来源及完整差异，不自动裁定旧机制标签、语义不受影响或运行时行为。",
            "原条件、历史批准状态、旧引文及所有原阻断原样保存；不产生准入或解除阻断建议。",
            "Sven与Naga的成长项在登记API对象中不展示；该维度只由完整KV定义及官方说明核对。",
            "来源版本边界沿用原continuity；数字对应不等于精确安装版本或整份地图机制认证。",
        ],
        **CLOSED_CAPABILITIES,
    }
    if batch == "batch4":
        result["verification"].update(
            api_changed_text_leaves=len(changes) - len(numeric_changes),
            api_numeric_change_types=dict(Counter(c["change"] for c in numeric_changes)),
        )
        result["limits_zh"][2] = (
            "数组增删按完整向量核对，不补齐或丢弃等级；"
            "唯一登记文本差异是Battle Trance中文状态抗性的字体包装，"
            "不能据此忽略其他文本、条件或旧引文冲突。"
        )
    return result
