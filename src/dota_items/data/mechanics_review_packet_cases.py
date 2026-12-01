"""Fixed fourth-batch source selectors; no readers, semantic judgments, or admission rules."""

_BATTLE_ZH_OLD = (
    "巨魔战将释放出强大的战斗专注，强迫自身持续攻击%range%距离内最近的敌方单位，以英雄优先。"
    "攻击时不会被减速。专注期间不会因伤害而阵亡。提供额外吸血、攻击速度、状态抗性和移动速度。"
    "施放时施加弱驱散。 \n\n驱散类型：弱驱散"
)
_BATTLE_ZH_NEW = (
    "巨魔战将释放出强大的战斗专注，强迫自身持续攻击%range%距离内最近的敌方单位，以英雄优先。"
    "攻击时不会被减速。专注期间不会因伤害而阵亡。提供额外吸血、攻击速度、"
    "<font color='#b99012'>状态抗性</font>和移动速度。施放时施加弱驱散。 \n\n驱散类型：弱驱散"
)

# api uses the existing special_values selectors. api_fields names explicit
# top-level mirrors; api_text permits exact text only in its registered language.
BATCH4_CASES = {
    "grimstroke_dark_artistry": {
        "hero_id": 121,
        "ability_id": 8000,
        "owner": "npc_dota_hero_grimstroke",
        "ability_index": 0,
        "rows": {"5559e4adca027a5b936a": "aoe_damage", "7b070a48bba8ec1b1a8a": "slow"},
        "api": [(2, "damage", [100, 160, 220, 280], [110, 160, 210, 260])],
        "kv": [("AbilityValues/damage/value", "100 160 220 280", "110 160 210 260")],
        "notes": [
            (
                "/heroes/34/abilities/0/ability_notes/0/note",
                "Base Damage rescaled from 100/160/220/280 to 110/160/210/260",
            )
        ],
    },
    "grimstroke_soul_chain": {
        "hero_id": 121,
        "ability_id": 6491,
        "owner": "npc_dota_hero_grimstroke",
        "ability_index": 4,
        "rows": {
            "11f8deeb7ed20df6128f": "grant_vision",
            "6a0747abebee385b69d5": "leash",
            "9d96698bc4e903ca63d6": "unit_target_spell",
        },
        "api": [(7, "AbilityCastRange", [700, 800, 900], [800])],
        "api_fields": [("cast_ranges", [700, 800, 900], [800])],
        "kv": [("AbilityCastRange", "700 800 900", "800")],
        "notes": [
            (
                "/heroes/34/abilities/1/ability_notes/0/note",
                "Cast Range rescaled from 700/800/900 to 800",
            )
        ],
    },
    "grimstroke_dark_portrait": {
        "hero_id": 121,
        "ability_id": 7852,
        "owner": "npc_dota_hero_grimstroke",
        "ability_index": 3,
        "rows": {
            "c3d3ed7133c57caf557f": "debuff_immunity",
            "537fa7ccf80ca313ed93": "illusions",
            "710dbecd684b40663ea5": "unit_target_spell",
        },
        "api": [(6, "images_movespeed_bonus", [30], [25])],
        "kv": [("AbilityValues/images_movespeed_bonus/value", "30", "25")],
        "notes": [
            (
                "/heroes/34/abilities/2/ability_notes/0/note",
                "Illusion Bonus Movespeed decreased from 30% to 25%",
            )
        ],
    },
    "broodmother_spawn_spiderlings": {
        "hero_id": 61,
        "ability_id": 5279,
        "owner": "npc_dota_hero_broodmother",
        "ability_index": 5,
        "rows": {
            "aff92ef822270c470a09": "slow",
            "audit:broodmother_spawn_spiderlings:summons:base": "summons",
            "b1a4b491256547016908": "unit_target_spell",
        },
        "api": [(13, "AbilityManaCost", [100], [100, 125, 150])],
        "api_fields": [("mana_costs", [100], [100, 125, 150])],
        "kv": [("AbilityManaCost", "100", "100 125 150")],
        "notes": [
            (
                "/heroes/18/abilities/0/ability_notes/0/note",
                "Mana cost increased from 100 to 100/125/150",
            )
        ],
    },
    "troll_warlord_berserkers_rage": {
        "hero_id": 95,
        "ability_id": 5508,
        "owner": "npc_dota_hero_troll_warlord",
        "ability_index": 4,
        "rows": {
            "audit:troll_warlord_berserkers_rage:attack_modifier:base": "attack_modifier",
            "audit:troll_warlord_berserkers_rage:attack_slow:base": "attack_slow",
            "c9b54a71e7ad30afe50c": "break_sensitive",
            "4ff724ada5d9ad33a99b": "haste",
            "audit:troll_warlord_berserkers_rage:root:base": "root",
            "4a47a8d0b3c72d8d160a": "slow",
        },
        "api": [(0, "bonus_move_speed", [15, 25, 35, 45], [15, 20, 25, 30])],
        "kv": [("AbilityValues/bonus_move_speed/value", "15 25 35 45", "15 20 25 30")],
        "notes": [
            (
                "/heroes/29/abilities/0/ability_notes/0/note",
                "Bonus Move Speed decreased from 15/25/35/45 to 15/20/25/30",
            )
        ],
    },
    "troll_warlord_battle_trance": {
        "hero_id": 95,
        "ability_id": 5512,
        "owner": "npc_dota_hero_troll_warlord",
        "ability_index": 5,
        "rows": {
            "9030410c6da5414d485d": "applies_basic_dispel",
            "audit:troll_warlord_battle_trance:death_prevention:base": "death_prevention",
            "062386e9d9312364613b": "grant_vision",
            "67c4f04a8aafa1268b03": "haste",
            "c369a97a09d616e0584d": "lifesteal",
            "7.42:c079": "status_resistance",
            "audit:troll_warlord_battle_trance:forced_action:base": "taunt",
        },
        "api": [(4, "movement_speed", [35], [30])],
        "api_text": [("schinese", "/desc_loc", _BATTLE_ZH_OLD, _BATTLE_ZH_NEW)],
        "kv": [("AbilityValues/movement_speed/value", "35", "30")],
        "notes": [
            (
                "/heroes/29/abilities/1/ability_notes/0/note",
                "Movement Speed Bonus decreased from 35% to 30%",
            )
        ],
    },
    "shadow_demon_disruption": {
        "hero_id": 79,
        "ability_id": 5421,
        "owner": "npc_dota_hero_shadow_demon",
        "ability_index": 0,
        "rows": {
            "3613421bda72b259b8c4": "cyclone_banish",
            "cd1b6d6c3d0388af8a27": "illusions",
            "df98599364e4ec1316f4": "unit_target_spell",
        },
        "api": [(4, "illusion_flat_damage", [20, 35, 50, 65], [15, 30, 45, 60])],
        "kv": [("AbilityValues/illusion_flat_damage/value", "20 35 50 65", "15 30 45 60")],
        "notes": [
            (
                "/heroes/22/abilities/0/ability_notes/0/note",
                "Bonus Base Damage decreased from 20/35/50/65 to 15/30/45/60",
            )
        ],
    },
}
