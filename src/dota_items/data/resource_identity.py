"""Bounded static resource identities, separate from engine behavior or admission.

KeyValues remain ordered pairs. No inheritance, include loading, numeric-domain
coercion or runtime ownership inference is performed here.
"""

import hashlib
import re
from copy import deepcopy
from dataclasses import dataclass

from dota_items.data.mechanics_source_blocks import keyvalue_tokens
from dota_items.data.patch_source_delta import canonical_sha

IDS = "scripts/npc/npc_ability_ids.txt"
UNITS = "scripts/npc/npc_units.txt"
HEROES = "scripts/npc/npc_heroes.txt"
LONE = "scripts/npc/heroes/npc_dota_hero_lone_druid.txt"
UNDERLORD = "scripts/npc/heroes/npc_dota_hero_abyssal_underlord.txt"
VISAGE = "scripts/npc/heroes/npc_dota_hero_visage.txt"
ENGLISH = "resource/localization/abilities_english.txt"
REQUIRED_RESOURCES = (IDS, UNITS, HEROES, LONE, UNDERLORD, VISAGE, ENGLISH)
MAX_BYTES = 16 * 1024 * 1024
BEAR = "lone_druid_spirit_bear_summon_druid"
PORTAL = "abyssal_underlord_portal_warp"
GATE = "abyssal_underlord_dark_portal"
CLOAK = "visage_gravekeepers_cloak"
SUMMON = "visage_summon_familiars"
SELF_CAST = "visage_stone_form_self_cast"
STONE = "visage_summon_familiars_stone_form"
CLOSED = (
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
    "applied_to_continuity",
    "semantic_nonimpact_certified",
)
PORTAL_NOTE = "Underlord’s Fiend’s Gate Portal"
MORPH_NOTE = "Aghanim's Scepter no longer triggers additional casts on certain abilities"
BEAR_NOTE = (
    "Now Lone Druid drops Everlasting items (Divine Rapier, Gem of True Sight) "
    "before his spirit is stored with the Spirit Bear"
)


@dataclass(frozen=True)
class _Pair:
    key: str
    value: str | tuple
    literal_key: str
    literal_value: str | None
    token_index: int
    end: int


def _spelling(token):
    return token[1:-1] if token.startswith('"') else token


def _parse(text):
    tokens = keyvalue_tokens(text)

    def block(index, depth):
        if depth > 64:
            raise ValueError("KeyValues nesting exceeds supported depth")
        entries = []
        while index < len(tokens):
            key = tokens[index]
            if key == "}":
                if not depth:
                    raise ValueError("Unexpected KeyValues closing brace")
                return tuple(entries), index + 1
            if key == "{" or index + 1 >= len(tokens) or tokens[index + 1] == "}":
                raise ValueError("KeyValues entry requires a key and value")
            start, literal = index, tokens[index + 1]
            if literal == "{":
                value, index = block(index + 2, depth + 1)
                literal = None
            else:
                value, index = _spelling(literal), index + 2
            entries.append(_Pair(_spelling(key), value, key, literal, start, index))
        if depth:
            raise ValueError("Unclosed KeyValues block")
        return tuple(entries), index

    root, _ = block(0, 0)
    return root, tokens


def _query(root, path):
    if (
        not isinstance(path, tuple)
        or not path
        or any(not isinstance(k, str) or not k for k in path)
    ):
        raise ValueError("Expected a nonempty exact KeyValues path tuple")
    current = root
    for key in path:
        if not isinstance(current, tuple):
            raise ValueError("KeyValues path traverses a scalar")
        matches = [p for p in current if p.key == key]
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous KeyValues path: " + "/".join(path))
        pair = matches[0]
        current = pair.value
    return pair


def kv_scalar(text: str, path: tuple[str, ...]) -> str:
    """Read one exact scalar, removing outer quotes but retaining escape spelling."""
    pair = _query(_parse(text)[0], path)
    if not isinstance(pair.value, str):
        raise ValueError("Expected a KeyValues scalar")
    return pair.value


def _reference(file, path, pair):
    if not isinstance(pair.value, str):
        raise ValueError("Expected a KeyValues scalar reference")
    return {
        "file": file,
        "kv_path": list(path),
        "literal_key": pair.literal_key,
        "literal_value": pair.literal_value,
        "value": pair.value,
        "token_index": pair.token_index,
    }


class _Resources:
    def __init__(self, resources):
        if not isinstance(resources, dict) or set(resources) != set(REQUIRED_RESOURCES):
            raise ValueError("Expected exactly the seven registered resource members")
        self.trees, self.tokens, self.inventory = {}, {}, []
        for name in REQUIRED_RESOURCES:
            raw = resources[name]
            if not isinstance(raw, bytes) or not raw or len(raw) > MAX_BYTES:
                raise ValueError("Invalid or oversized resource bytes")
            try:
                tree, tokens = _parse(raw.decode("utf-8"))
            except UnicodeDecodeError as exc:
                raise ValueError("Resource is not UTF-8 KeyValues") from exc
            self.trees[name], self.tokens[name] = tree, tokens
            self.inventory.append(
                {"file": name, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
            )

    def node(self, file, path):
        pair = _query(self.trees[file], path)
        if not isinstance(pair.value, tuple):
            raise ValueError("Expected a KeyValues block")
        return pair

    def scalar(self, file, path, expected=None):
        ref = _reference(file, path, _query(self.trees[file], path))
        if expected is not None and ref["value"] != expected:
            raise ValueError("Unexpected registered resource value: " + "/".join(path))
        return ref

    def definition(self, file, owner, name, fields):
        path = ("DOTAHeroes", owner, "AbilityDefinitions", name)
        pair = self.node(file, path)
        return {
            "file": file,
            "kv_path": list(path),
            "name": name,
            "lexical_owner": owner,
            "complete_tokens_sha256": canonical_sha(
                self.tokens[file][pair.token_index + 2 : pair.end - 1]
            ),
            "fields": [self.scalar(file, path + suffix, value) for suffix, value in fields],
        }


def _registry(resources):
    resources.scalar(IDS, ("DOTAAbilityIDs", "Version"), "1")
    domains = {}
    for domain in ("UnitAbilities", "ItemAbilities"):
        path = ("DOTAAbilityIDs", domain)
        branches = resources.node(IDS, path).value
        if any(p.key not in {"Locked", "Floating"} for p in branches):
            raise ValueError("Unsupported ability ID registry branch")
        resources.node(IDS, path + ("Locked",))
        entries = []
        for branch in branches:
            # Query each branch, rejecting even an empty duplicate block.
            node = resources.node(IDS, path + (branch.key,))
            for pair in node.value:
                ref = _reference(IDS, path + (branch.key, pair.key), pair)
                if not re.fullmatch(r"0|[1-9][0-9]*", ref["value"]):
                    raise ValueError("Noncanonical ability ID literal")
                entries.append({**ref, "domain": domain, "id": int(ref["value"])})
        domains[domain] = entries
    return domains


def _identity(domains, domain, name, number):
    entries = domains[domain]
    forward = [e for e in entries if e["kv_path"][-1] == name]
    reverse = [e for e in entries if e["id"] == number]
    if len(forward) != 1 or len(reverse) != 1 or forward[0] != reverse[0]:
        raise ValueError("Ability ID is missing or ambiguous within its domain")
    if forward[0]["kv_path"][-2] != "Locked":
        raise ValueError("Expected a Locked ability ID entry")
    return {"name": name, "id": number, "domain": domain, "reference": forward[0]}


def _notes(notes):
    try:
        if not isinstance(notes, dict) or not isinstance(notes["heroes"], list):
            raise ValueError("Expected an official note object and hero list")
        morph = notes["heroes"][1]
        parent, portal = morph["hero_notes"][0], morph["hero_notes"][7]
        bear_hero = notes["heroes"][39]
        bear_ability = bear_hero["abilities"][0]
        bear = bear_ability["ability_notes"][0]
        valid = (
            type(morph["hero_id"]) is int
            and morph["hero_id"] == 10
            and all(type(entry["indent_level"]) is int for entry in (parent, portal, bear))
            and parent == {"indent_level": 1, "note": MORPH_NOTE, "aghanims": "scepter"}
            and portal == {"indent_level": 2, "note": PORTAL_NOTE}
            and type(bear_hero["hero_id"]) is int
            and bear_hero["hero_id"] == 1961
            and type(bear_ability["ability_id"]) is int
            and bear_ability["ability_id"] == 1888
            and bear == {"indent_level": 1, "note": BEAR_NOTE}
            and "ability_id" not in morph
            and "ability_id" not in portal
        )
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError("Missing fixed official note contexts") from exc
    if not valid:
        raise ValueError("Official note identity, scope or wording changed")
    return {
        "portal": {
            "pointer": "/heroes/1/hero_notes/7",
            "hero_id": 10,
            "ability_id": None,
            "entry": deepcopy(portal),
            "parent_pointer": "/heroes/1/hero_notes/0",
            "parent_entry": deepcopy(parent),
        },
        "bear": {
            "pointer": "/heroes/39/abilities/0/ability_notes/0",
            "hero_id": 1961,
            "ability_id": 1888,
            "entry": deepcopy(bear),
        },
    }


def analyze_resources(resources: dict[str, bytes], notes: dict) -> dict:
    """Inspect seven fixed resource members; never modify historical queue gates."""
    official_notes = _notes(notes)
    source = _Resources(resources)
    domains = _registry(source)
    identities = [
        _identity(domains, domain, name, identifier)
        for domain, name, identifier in (
            ("UnitAbilities", BEAR, 1888),
            ("ItemAbilities", BEAR, 1876),
            ("UnitAbilities", PORTAL, 842),
            ("UnitAbilities", GATE, 865),
            ("UnitAbilities", CLOAK, 5482),
            ("UnitAbilities", SUMMON, 5483),
            ("UnitAbilities", SELF_CAST, 7116),
            ("UnitAbilities", STONE, 5484),
        )
    ]
    source.scalar(UNITS, ("DOTAUnits", "Version"), "1")
    source.scalar(HEROES, ("DOTAHeroes", "Version"), "1")
    source.scalar(ENGLISH, ("lang", "Language"), "English")
    hero_refs, includes = [], []
    for file, hero, number in (
        (LONE, "npc_dota_hero_lone_druid", "80"),
        (UNDERLORD, "npc_dota_hero_abyssal_underlord", "108"),
        (VISAGE, "npc_dota_hero_visage", "92"),
    ):
        hero_refs.append(source.scalar(file, ("DOTAHeroes", hero, "HeroID"), number))
        value = file.removeprefix("scripts/npc/")
        matches = [p for p in source.trees[HEROES] if p.key == "#base" and p.value == value]
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous declared hero include")
        # #base repeats by design; token_index identifies the exact occurrence.
        includes.append(_reference(HEROES, ("#base",), matches[0]))

    bear_path = ("DOTAUnits", "npc_dota_lone_druid_bear1")
    bear_definition = source.definition(
        LONE,
        "npc_dota_hero_lone_druid",
        BEAR,
        [
            (("AbilityBehavior",), "DOTA_ABILITY_BEHAVIOR_NO_TARGET"),
            (("MaxLevel",), "1"),
            (("IsGrantedByScepter",), "1"),
        ],
    )
    tokens_path = ("lang", "Tokens")
    localization = source.node(ENGLISH, tokens_path).value
    portal_title = "DOTA_Tooltip_ability_" + PORTAL
    if any(p.key == portal_title for p in localization):
        raise ValueError("Portal title changed; the fixed unresolved scope needs review")

    def title(name):
        return source.scalar(ENGLISH, tokens_path + ("DOTA_Tooltip_ability_" + name,))

    bear_localization = [
        title(BEAR + suffix) for suffix in ("", "_Description", "_Note1", "_Note2")
    ]
    unit_identity_refs = []
    for unit in source.node(UNITS, ("DOTAUnits",)).value:
        if not isinstance(unit.value, tuple):
            continue
        for pair in unit.value:
            if pair.key in {"HeroID", "UnitID"}:
                path = ("DOTAUnits", unit.key, pair.key)
                unit_identity_refs.append(source.scalar(UNITS, path))

    visage_abilities = []
    base = ("DOTAHeroes", "npc_dota_hero_visage")
    for name, slot, fields in (
        (CLOAK, "Ability3", [(("MaxLevel",), "4"), (("HasShardUpgrade",), "1")]),
        (
            SUMMON,
            "Ability6",
            [
                (("AbilityType",), "ABILITY_TYPE_ULTIMATE"),
                (("AbilityDraftExtraAbilities", SELF_CAST), ""),
            ],
        ),
        (SELF_CAST, "Ability4", [(("MaxLevel",), "3"), (("DependentOnAbility",), SUMMON)]),
        (STONE, "Ability7", [(("MaxLevel",), "3"), (("DependentOnAbility",), SUMMON)]),
    ):
        if name in (SELF_CAST, STONE):
            fields += [
                (("AbilityValues", key), value)
                for key, value in (
                    ("stun_delay", "0.55"),
                    ("stun_damage", "60 100 140"),
                    ("stun_duration", "0.8 1.0 1.2"),
                    ("stone_duration", "6.0"),
                )
            ]
            fields.append((("AbilityValues", "stun_radius", "value"), "375"))
        definition = source.definition(VISAGE, "npc_dota_hero_visage", name, fields)
        visage_abilities.append(
            {
                "name": name,
                "slot": source.scalar(VISAGE, base + (slot,), name),
                "definition": definition,
            }
        )

    return {
        "schema": "resource-identity-evidence/1",
        "evidence_kind": "static_resource_observations",
        "resource_files": source.inventory,
        "official_notes": official_notes,
        "ability_registry": {
            "entries": identities,
            "domain_entries_scanned": {k: len(v) for k, v in domains.items()},
            "uniqueness_scope": "requested names and IDs within each complete domain",
        },
        "hero_context": {
            "declared_includes": includes,
            "hero_id_references": hero_refs,
            "includes_executed": False,
        },
        "bear": {
            "ability_id_static_link_resolved": True,
            "unit_ability_id": 1888,
            "item_domain_same_name_id": 1876,
            "hero_container_id": 1961,
            "hero_container_identity_resolved": False,
            "definition": bear_definition,
            "unit_ability_slot": source.scalar(UNITS, bear_path + ("Ability4",), BEAR),
            "unit_base_class": source.scalar(
                UNITS, bear_path + ("BaseClass",), "npc_dota_lone_druid_bear"
            ),
            "selected_unit_identity_fields": unit_identity_refs,
            "localization": bear_localization,
            "runtime_actor_binding_verified": False,
            "drop_order_verified": False,
        },
        "portal": {
            "resource_subability_id": 842,
            "resource_gate_ability_id": 865,
            "official_note_ability_id": None,
            "official_note_identity_resolved": False,
            "title_search": {
                "file": ENGLISH,
                "kv_path": list(tokens_path + (portal_title,)),
                "occurrences": 0,
                "scope": "this complete Tokens block only",
            },
            "gate_title": title(GATE),
            "hero_gate_slot": source.scalar(
                UNDERLORD,
                ("DOTAHeroes", "npc_dota_hero_abyssal_underlord", "Ability6"),
                GATE,
            ),
            "portal_unit_slots": [
                source.scalar(
                    UNITS, ("DOTAUnits", "npc_dota_unit_underlord_portal", f"Ability{i}"), ""
                )
                for i in range(1, 9)
            ],
            "definition": source.definition(
                UNDERLORD,
                "npc_dota_hero_abyssal_underlord",
                PORTAL,
                [
                    (("MaxLevel",), "1"),
                    (("IsCastableWhileHidden",), "1"),
                    (("AbilityChannelTime",), "3.5"),
                ],
            ),
            "morph_additional_cast_exclusion_verified": False,
        },
        "visage": {
            "abilities": visage_abilities,
            "shard_description": title(CLOAK + "_shard_Description"),
            "runtime_level_mapping_verified": False,
            "runtime_execution_path_verified": False,
        },
        "summary": {
            "resource_files": 7,
            "registry_entries_verified": 8,
            "official_notes_reviewed": 2,
            "source_static_ability_links_resolved": 1,
            "fully_resolved_note_identities": 0,
            "unresolved_note_identities": 2,
            "visage_abilities_prepared": 4,
            "runtime_events_verified": 0,
            "production_rows_changed": 0,
            "original_blockers_removed": 0,
            "formal_admitted_rows": 0,
            "new_user_approvals": 0,
        },
        "limits_zh": [
            "1888只在UnitAbilities域直接绑定；ItemAbilities同名1876另存，数字域不合并。",
            "1961仍未绑定；HeroID80是德鲁伊定义，不替代官方容器ID；不按#base顺序推导ID。",
            "Portal资源842与Gate865不同；原note无数字且本文件无Portal标题，说明身份仍未闭合。",
            "定义owner、单位技能槽和运行施法者分别记录；静态关联不证明存魂、掉物或复制执行。",
            "Visage三档关联只为运行核验准备，不从斗篷四级映射、数组相同或字段值推执行路径。",
            "只检查所列七文件；不执行include、不解释继承，不把缺项推广为整个安装不存在。",
            "资源身份不更改原引文、条件、用户决定、队列阻断或正式准入。",
        ],
        **dict.fromkeys(CLOSED, False),
    }
