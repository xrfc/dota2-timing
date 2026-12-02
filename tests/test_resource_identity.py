"""Static identity bridges must not collapse ID domains or certify behavior."""

from copy import deepcopy

import pytest

from dota_items.data import resource_identity as module


def make_notes():
    heroes = [{} for _ in range(40)]
    heroes[1] = {
        "hero_id": 10,
        "hero_notes": [
            {"indent_level": 1, "note": module.MORPH_NOTE, "aghanims": "scepter"},
            *[{} for _ in range(6)],
            {"indent_level": 2, "note": module.PORTAL_NOTE},
        ],
    }
    heroes[39] = {
        "hero_id": 1961,
        "abilities": [
            {"ability_id": 1888, "ability_notes": [{"indent_level": 1, "note": module.BEAR_NOTE}]}
        ],
    }
    return {"heroes": heroes}


def make_resources():
    portal_slots = " ".join(f'"Ability{i}" ""' for i in range(1, 9))
    ids = " ".join(
        f'"{name}" "{number}"'
        for name, number in (
            (module.BEAR, 1888),
            (module.PORTAL, 842),
            (module.GATE, 865),
            (module.CLOAK, 5482),
            (module.SUMMON, 5483),
            (module.SELF_CAST, 7116),
            (module.STONE, 5484),
        )
    )
    resources = {
        module.IDS: f'''"DOTAAbilityIDs" {{ "Version" "1"
            "UnitAbilities" {{ "Locked" {{ {ids} "ability_base" "0" "base2" "0" }}
                               "Floating" {{ }} }}
            "ItemAbilities" {{ "Locked" {{ "{module.BEAR}" "1876" }} }} }}''',
        module.UNITS: f'''"DOTAUnits" {{ "Version" "1"
            "npc_dota_lone_druid_bear1" {{ "BaseClass" "npc_dota_lone_druid_bear"
                                          "Ability4" "{module.BEAR}" }}
            "npc_dota_unit_underlord_portal" {{ {portal_slots} }} }}''',
        module.HEROES: """#base "heroes/npc_dota_hero_lone_druid.txt"
            #base "heroes/npc_dota_hero_abyssal_underlord.txt"
            #base "heroes/npc_dota_hero_visage.txt"
            "DOTAHeroes" { "Version" "1" }""",
        module.LONE: f'''"DOTAHeroes" {{ "npc_dota_hero_lone_druid" {{ "HeroID" "80"
            "AbilityDefinitions" {{ "{module.BEAR}" {{
                "AbilityBehavior" "DOTA_ABILITY_BEHAVIOR_NO_TARGET"
                "MaxLevel" "1" "IsGrantedByScepter" "1" }} }} }} }}''',
        module.UNDERLORD: f'''"DOTAHeroes" {{ "npc_dota_hero_abyssal_underlord" {{
            "HeroID" "108" "Ability6" "{module.GATE}"
            "AbilityDefinitions" {{ "{module.PORTAL}" {{
                "MaxLevel" "1" "IsCastableWhileHidden" "1"
                "AbilityChannelTime" "3.5" }} }} }} }}''',
    }
    common = f'''"MaxLevel" "3" "DependentOnAbility" "{module.SUMMON}"
        "AbilityValues" {{ "stun_delay" "0.55" "stun_damage" "60 100 140"
            "stun_duration" "0.8 1.0 1.2" "stone_duration" "6.0"
            "stun_radius" {{ "value" "375" }} }}'''
    resources[module.VISAGE] = f'''"DOTAHeroes" {{ "npc_dota_hero_visage" {{
        "HeroID" "92" "Ability3" "{module.CLOAK}" "Ability6" "{module.SUMMON}"
        "Ability4" "{module.SELF_CAST}" "Ability7" "{module.STONE}"
        "AbilityDefinitions" {{
            "{module.CLOAK}" {{ "MaxLevel" "4" "HasShardUpgrade" "1" }}
            "{module.SUMMON}" {{ "AbilityType" "ABILITY_TYPE_ULTIMATE"
                "AbilityDraftExtraAbilities" {{ "{module.SELF_CAST}" "" }} }}
            "{module.SELF_CAST}" {{ {common} }} "{module.STONE}" {{ {common} }}
        }} }} }}'''
    titles = {
        module.BEAR: "Summon Lone Druid",
        module.BEAR + "_Description": "Stored spirit.",
        module.BEAR + "_Note1": "Drops Divine Rapier and Gem.",
        module.BEAR + "_Note2": "Does not keep alive on cooldown.",
        module.GATE: "Fiend's Gate",
        module.CLOAK + "_shard_Description": r"Ability says \"Stone Form\".",
    }
    entries = " ".join(f'"DOTA_Tooltip_ability_{k}" "{v}"' for k, v in titles.items())
    resources[module.ENGLISH] = f'\ufeff"lang" {{ "Language" "English" "Tokens" {{ {entries} }} }}'
    return {k: v.encode() for k, v in resources.items()}


@pytest.fixture
def sample():
    return make_resources(), make_notes()


def analyze(sample):
    return module.analyze_resources(*sample)


def replace(sample, file, old, new):
    assert old.encode() in sample[0][file]
    sample[0][file] = sample[0][file].replace(old.encode(), new.encode())


def test_domains_ownership_and_unresolved_notes_are_independent(sample):
    before = deepcopy(sample)
    result = analyze(sample)
    assert sample == before
    assert result == analyze((dict(reversed(list(sample[0].items()))), sample[1]))
    identities = result["ability_registry"]["entries"]
    bear = [entry for entry in identities if entry["name"] == module.BEAR]
    assert [(e["domain"], e["id"]) for e in bear] == [
        ("UnitAbilities", 1888),
        ("ItemAbilities", 1876),
    ]
    assert bear[0]["reference"]["kv_path"] == [
        "DOTAAbilityIDs",
        "UnitAbilities",
        "Locked",
        module.BEAR,
    ]
    assert bear[0]["reference"]["literal_value"] == '"1888"'
    assert result["bear"]["unit_ability_slot"]["value"] == module.BEAR
    assert result["bear"]["definition"]["lexical_owner"] == "npc_dota_hero_lone_druid"
    assert result["bear"]["hero_container_id"] == 1961
    assert result["bear"]["hero_container_identity_resolved"] is False
    assert result["bear"]["runtime_actor_binding_verified"] is False
    assert result["portal"]["resource_subability_id"] == 842
    assert result["portal"]["resource_gate_ability_id"] == 865
    assert result["portal"]["official_note_ability_id"] is None
    assert result["portal"]["official_note_identity_resolved"] is False
    assert result["summary"]["source_static_ability_links_resolved"] == 1
    assert result["summary"]["fully_resolved_note_identities"] == 0
    assert result["official_notes"]["portal"]["hero_id"] == 10
    assert result["official_notes"]["bear"]["ability_id"] == 1888
    assert len(result["visage"]["abilities"]) == 4
    assert result["visage"]["runtime_level_mapping_verified"] is False
    assert all(result[key] is False for key in module.CLOSED)
    assert len(result["hero_context"]["declared_includes"]) == 3
    assert '\\"Stone Form\\"' in result["visage"]["shard_description"]["value"]


def test_reverse_scan_is_scoped_to_the_full_unit_domain(sample):
    # A numeric collision in another domain is not a UnitAbilities alias.
    replace(
        sample,
        module.IDS,
        f'"{module.BEAR}" "1876"',
        f'"{module.BEAR}" "1876" "item_unrelated" "1888"',
    )
    assert analyze(sample)["bear"]["ability_id_static_link_resolved"] is True


def test_all_literal_references_point_back_to_exact_original_tokens(sample):
    result = analyze(sample)
    references = []

    def walk(value):
        if isinstance(value, dict):
            if "literal_value" in value:
                references.append(value)
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(result)
    assert len(references) > 40
    for ref in references:
        tokens = module.keyvalue_tokens(sample[0][ref["file"]].decode())
        index = ref["token_index"]
        assert tokens[index : index + 2] == [ref["literal_key"], ref["literal_value"]]
        if ref["kv_path"] != ["#base"]:
            assert (
                module.kv_scalar(sample[0][ref["file"]].decode(), tuple(ref["kv_path"]))
                == ref["value"]
            )


def test_full_definition_hash_preserves_unselected_fields_and_duplicates(sample):
    first = analyze(sample)
    replace(
        sample,
        module.LONE,
        '"MaxLevel" "1"',
        '"extra_context" "a" "extra_context" "b" "MaxLevel" "1"',
    )
    second = analyze(sample)
    assert (
        first["bear"]["definition"]["complete_tokens_sha256"]
        != (second["bear"]["definition"]["complete_tokens_sha256"])
    )
    # Extra fields are preserved by whole-block evidence, not interpreted as behavior.
    assert second["bear"]["runtime_actor_binding_verified"] is False
    assert second["bear"]["drop_order_verified"] is False


@pytest.mark.parametrize("branch", ["Locked", "Floating"])
def test_unit_domain_numeric_alias_is_rejected_even_outside_locked(sample, branch):
    if branch == "Locked":
        replace(sample, module.IDS, '"ability_base" "0"', '"alias_bear" "1888"')
    else:
        replace(sample, module.IDS, '"Floating" { }', '"Floating" { "alias_bear" "1888" }')
    with pytest.raises(ValueError, match="ambiguous within its domain"):
        analyze(sample)


@pytest.mark.parametrize(
    "replacement",
    [
        '"lone_druid_spirit_bear_summon_druid" "1876"',
        '"lone_druid_spirit_bear_summon_druid" "01888"',
        '"lone_druid_spirit_bear_summon_druid" "1888" "lone_druid_spirit_bear_summon_druid" "1888"',
        '"lone_druid_spirit_bear_summon_druid" { "id" "1888" }',
        '"wrong_ability" "1888"',
        "",
    ],
)
def test_bear_id_cannot_be_missing_collapsed_or_reinterpreted(sample, replacement):
    replace(sample, module.IDS, f'"{module.BEAR}" "1888"', replacement)
    with pytest.raises(ValueError):
        analyze(sample)


@pytest.mark.parametrize(
    "file,old,new",
    [
        (module.IDS, '"Floating" { }', '"Floating" { } "Locked" { }'),
        (module.IDS, '"Floating" { }', '"Floating" { } "Alias" { "x" "1888" }'),
        (module.UNITS, '"Ability4"', '"Ability40"'),
        (module.UNITS, '"Ability4"', '"Ability4" "wrong" "Ability4"'),
        (module.LONE, '"HeroID" "80"', '"HeroID" "1961"'),
        (module.LONE, '"IsGrantedByScepter" "1"', '"IsGrantedByScepter" "0"'),
        (module.LONE, '"AbilityDefinitions"', '"Facets"'),
        (module.VISAGE, '"DependentOnAbility"', '"MissingDependency"'),
        (module.VISAGE, '"stun_duration" "0.8 1.0 1.2"', '"stun_duration" "0.8 1.0 1.2 1.4"'),
        (module.ENGLISH, '"Tokens"', '"Tokens" { } "Tokens"'),
        (module.HEROES, '#base "heroes/npc_dota_hero_visage.txt"', ""),
    ],
)
def test_structure_and_required_field_drift_is_rejected(sample, file, old, new):
    replace(sample, file, old, new)
    with pytest.raises(ValueError):
        analyze(sample)


@pytest.mark.parametrize("mutation", ["gate_id", "title", "note_id", "context", "parent"])
def test_portal_cannot_be_certified_using_gate_or_changed_note(sample, mutation):
    if mutation == "gate_id":
        replace(sample, module.IDS, f'"{module.PORTAL}" "842"', f'"{module.PORTAL}" "865"')
    elif mutation == "title":
        replace(
            sample,
            module.ENGLISH,
            '"Tokens" {',
            f'"Tokens" {{ "DOTA_Tooltip_ability_{module.PORTAL}" "Fiend\'s Gate Portal"',
        )
    elif mutation == "note_id":
        sample[1]["heroes"][1]["hero_notes"][7]["ability_id"] = 865
    elif mutation == "context":
        sample[1]["heroes"][1]["hero_id"] = 108
    else:
        sample[1]["heroes"][1]["hero_notes"][0]["aghanims"] = "shard"
    with pytest.raises(ValueError):
        analyze(sample)


@pytest.mark.parametrize("mutation", ["hero80", "item1876", "text", "boolean_indent", "missing"])
def test_original_bear_note_and_numeric_domains_are_bound(sample, mutation):
    hero = sample[1]["heroes"][39]
    if mutation == "hero80":
        hero["hero_id"] = 80
    elif mutation == "item1876":
        hero["abilities"][0]["ability_id"] = 1876
    elif mutation == "text":
        hero["abilities"][0]["ability_notes"][0]["note"] = "Changed conclusion"
    elif mutation == "boolean_indent":
        hero["abilities"][0]["ability_notes"][0]["indent_level"] = True
    else:
        hero.clear()
    with pytest.raises(ValueError):
        analyze(sample)


def test_unobserved_hero_id_does_not_become_a_proven_namespace_bridge(sample):
    replace(sample, module.UNITS, '"BaseClass"', '"UnitID" "1961" "BaseClass"')
    result = analyze(sample)
    assert result["bear"]["selected_unit_identity_fields"][0]["value"] == "1961"
    assert result["bear"]["hero_container_identity_resolved"] is False


@pytest.mark.parametrize("mutation", ["missing", "extra", "not_bytes", "utf8", "oversize"])
def test_exact_bounded_resource_inventory(sample, mutation):
    if mutation == "missing":
        sample[0].pop(module.UNITS)
    elif mutation == "extra":
        sample[0]["scripts/npc/extra.txt"] = b'"x" "1"'
    else:
        sample[0][module.UNITS] = {
            "not_bytes": "text",
            "utf8": b"\xff",
            "oversize": b"x" * (module.MAX_BYTES + 1),
        }[mutation]
    with pytest.raises(ValueError):
        analyze(sample)


def test_kv_scalar_preserves_literals_and_scope_without_executing_includes():
    text = '\ufeff#base "unread-file" "appid" "999" "AppState" { "appid" "570" "Text" "a\\n\\"b" }'
    assert module.kv_scalar(text, ("AppState", "appid")) == "570"
    assert module.kv_scalar(text, ("AppState", "Text")) == 'a\\n\\"b'


@pytest.mark.parametrize(
    "text,path",
    [
        ('"x" "1" "x" "2"', ("x",)),
        ('"x" { "y" "1" } "x" { "y" "1" }', ("x", "y")),
        ('"x" { "y" "1" }', ("y",)),
        ('"x" "1"', ("x", "y")),
        ('"x" { "y" "1" }', ("x",)),
        ('"x" "1"', ["x"]),
        ('"x" "1"', ()),
        ('"x" "1"', ("",)),
        ('"x" "1"', (True,)),
        ('"x" "unfinished', ("x",)),
        ('"x" {', ("x",)),
        ('"x" { "y" }', ("x",)),
        ('"x"', ("x",)),
        ('{ "x" "1" }', ("x",)),
        ('"x" "1" }', ("x",)),
        ('"x" { ' * 66 + '"y" "1"' + " }" * 66, ("x",)),
    ],
)
def test_kv_scalar_rejects_ambiguity_missing_fields_and_malformed_input(text, path):
    with pytest.raises(ValueError):
        module.kv_scalar(text, path)
