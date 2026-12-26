"""Pure standard-library rules for 7.42a post-match Carry (Pos 1) checkup.

Produces structured, auditable facts and bounded flags from a single OpenDota
match payload plus optional offline replay timeline evidence. Never claims
optimal decisions and explicitly marks missing evidence as unknown.
"""

from __future__ import annotations

import statistics
from typing import Any

from .selector import select_replay_decision_slices

CHECKUP_SCHEMA = "carry-checkup/1"

# Explicit 7.42a carry archetype mapping (hero_id -> (cn_name, en_name, archetype)).
# Unlisted heroes fall back to archetype="unknown" rather than guessing.
HERO_ARCHETYPES: dict[int, tuple[str, str, str]] = {
    1: ("敌法师", "Anti-Mage", "farm_push"),
    6: ("卓尔游侠", "Drow Ranger", "positioning_ranged"),
    8: ("主宰", "Juggernaut", "tempo_skirmish"),
    10: ("变体精灵", "Morphling", "tempo_skirmish"),
    12: ("幻影长矛手", "Phantom Lancer", "farm_push"),
    18: ("斯温", "Sven", "farm_push"),
    32: ("力丸", "Riki", "tempo_skirmish"),
    41: ("虚空假面", "Faceless Void", "chrono_combo"),
    42: ("冥魂大帝", "Wraith King", "farm_push"),
    44: ("幻影刺客", "Phantom Assassin", "farm_push"),
    48: ("露娜", "Luna", "farm_push"),
    54: ("噬魂鬼", "Lifestealer", "tempo_skirmish"),
    56: ("克林克兹", "Clinkz", "tempo_skirmish"),
    67: ("幽鬼", "Spectre", "global_scaler"),
    70: ("熊战士", "Ursa", "tempo_skirmish"),
    93: ("斯拉克", "Slark", "tempo_skirmish"),
    94: ("美杜莎", "Medusa", "farm_push"),
    95: ("巨魔战将", "Troll Warlord", "farm_push"),
    109: ("恐怖利刃", "Terrorblade", "farm_push"),
    114: ("齐天大圣", "Monkey King", "tempo_skirmish"),
    138: ("琼英碧灵", "Muerta", "positioning_ranged"),
}

ARCHETYPE_LABELS: dict[str, str] = {
    "farm_push": "刷推站桩核",
    "tempo_skirmish": "节奏打架核",
    "positioning_ranged": "阵地远程核",
    "chrono_combo": "大招团控爆发核",
    "global_scaler": "全图参战后期核",
    "unknown": "未归类",
}

# Enemy heroes with strong instant/chain hard-disable, catch, or heavy magic burst.
HIGH_THREAT_ENEMY_HEROES: dict[int, str] = {
    2: "Axe",
    5: "Crystal Maiden",
    7: "Earthshaker",
    13: "Puck",
    14: "Pudge",
    16: "Sand King",
    17: "Storm Spirit",
    22: "Zeus",
    26: "Lion",
    27: "Shadow Shaman",
    29: "Tidehunter",
    36: "Necrophos",
    39: "Queen of Pain",
    60: "Night Stalker",
    68: "Ancient Apparition",
    69: "Doom",
    71: "Spirit Breaker",
    74: "Invoker",
    76: "Outworld Destroyer",
    87: "Disruptor",
    88: "Nyx Assassin",
    97: "Magnus",
    104: "Legion Commander",
    106: "Ember Spirit",
    126: "Void Spirit",
    129: "Mars",
}

# Minimal built-in item ID -> key fallback so unit tests work without external constants.
BUILTIN_ITEM_KEYS: dict[int, str] = {
    36: "magic_wand",
    63: "power_treads",
    116: "black_king_bar",
    123: "sphere",
    137: "radiance",
    141: "greater_crit",
    143: "basher",
    145: "bfury",
    147: "manta",
    154: "sange_and_yasha",
    156: "satanic",
    158: "mjollnir",
    160: "skadi",
    166: "maelstrom",
    172: "mask_of_madness",
    174: "diffusal_blade",
    178: "soul_ring",
    208: "abyssal_blade",
    225: "nullifier",
    249: "silver_edge",
    252: "echo_sabre",
    263: "hurricane_pike",
    1097: "harpoon",
    1122: "disperser",
}

# Key ability IDs for 7.42a Level 1-10 skill-build checks (OpenDota ability_ids).
TROLL_MELEE_AXES_ID = 5510
MK_JINGU_MASTERY_ID = 5723

DEFENSIVE_KEYS = frozenset(
    {"black_king_bar", "manta", "sphere", "satanic", "hurricane_pike", "sange_and_yasha"}
)
VOID_BURST_KEYS = frozenset(
    {"maelstrom", "mjollnir", "butterfly", "greater_crit", "nullifier", "monkey_king_bar"}
)


def _safe_float(value: Any, default: float = 0.0) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return default


def _safe_int(value: Any, default: int = 0) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return default


def _item_key(item_id: int, item_id_to_key: dict[int, str] | None) -> str | None:
    if item_id <= 0:
        return None
    if item_id_to_key and item_id in item_id_to_key:
        return item_id_to_key[item_id]
    return BUILTIN_ITEM_KEYS.get(item_id)


def _find_player(
    match: dict[str, Any],
    *,
    account_id: int | None = None,
    player_slot: int | None = None,
) -> dict[str, Any]:
    players = match.get("players")
    if not isinstance(players, list) or not players:
        raise ValueError("Match payload contains no players list")
    if account_id is not None:
        for player in players:
            if player.get("account_id") == account_id:
                return player
        raise ValueError(f"account_id {account_id} not found in match {match.get('match_id')}")
    if player_slot is not None:
        for player in players:
            if player.get("player_slot") == player_slot:
                return player
        raise ValueError(f"player_slot {player_slot} not found in match {match.get('match_id')}")
    raise ValueError("Must specify either account_id or player_slot")


def _bracket_context(player: dict[str, Any], players: list[dict[str, Any]]) -> dict[str, Any]:
    player_rank = player.get("rank_tier")
    room_ranks = [
        p["rank_tier"]
        for p in players
        if isinstance(p.get("rank_tier"), int) and p["rank_tier"] > 0
    ]
    party_size = _safe_int(player.get("party_size"), 1)
    if not room_ranks:
        return {
            "party_size": party_size,
            "player_rank_tier": player_rank,
            "room_avg_rank_tier": None,
            "rank_gap": None,
            "regime": "unknown",
            "label": "未知分段（缺少公开段位）",
        }
    avg_rank = round(statistics.mean(room_ranks), 1)
    rank_gap = round(avg_rank - player_rank, 1) if isinstance(player_rank, int) else None
    if party_size > 1 and rank_gap is not None and rank_gap >= 4.0:
        regime = "duo_high_pressure"
        label = f"跨分段高压组排（房间均分高出本人 +{rank_gap:.1f} 阶）"
    elif party_size > 1:
        regime = "party_peer"
        label = "同分段组排"
    else:
        regime = "solo_peer"
        label = "同分段单排"
    return {
        "party_size": party_size,
        "player_rank_tier": player_rank,
        "room_avg_rank_tier": avg_rank,
        "rank_gap": rank_gap,
        "regime": regime,
        "label": label,
    }


def _extract_item_keys(
    player: dict[str, Any],
    item_id_to_key: dict[int, str] | None,
) -> tuple[list[str], list[str]]:
    inv: list[str] = []
    bp: list[str] = []
    for idx in range(6):
        key = _item_key(_safe_int(player.get(f"item_{idx}")), item_id_to_key)
        if key:
            inv.append(key)
    for idx in range(3):
        key = _item_key(_safe_int(player.get(f"backpack_{idx}")), item_id_to_key)
        if key:
            bp.append(key)
    return inv, bp


def checkup_match(
    match: dict[str, Any],
    *,
    account_id: int | None = None,
    player_slot: int | None = None,
    item_id_to_key: dict[int, str] | None = None,
    hero_id_to_name: dict[int, str] | None = None,
    replay_evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run the 4-dimension Position 1 post-match checkup on one match."""
    players = match.get("players") or []
    me = _find_player(match, account_id=account_id, player_slot=player_slot)
    is_radiant = _safe_int(me.get("player_slot")) < 128
    win = bool(match.get("radiant_win")) == is_radiant
    duration_s = max(1, _safe_int(match.get("duration"), 1))
    duration_min = round(duration_s / 60.0, 1)

    allies = [p for p in players if (_safe_int(p.get("player_slot")) < 128) == is_radiant]
    enemies = [p for p in players if (_safe_int(p.get("player_slot")) < 128) != is_radiant]

    hero_id = _safe_int(me.get("hero_id"))
    if hero_id in HERO_ARCHETYPES:
        hero_cn, hero_en, archetype = HERO_ARCHETYPES[hero_id]
    else:
        hero_en = (hero_id_to_name or {}).get(hero_id, f"Hero#{hero_id}")
        hero_cn = hero_en
        archetype = "unknown"

    kills = _safe_int(me.get("kills"))
    deaths = _safe_int(me.get("deaths"))
    assists = _safe_int(me.get("assists"))
    last_hits = _safe_int(me.get("last_hits"))
    gpm = _safe_int(me.get("gold_per_min"))
    xpm = _safe_int(me.get("xp_per_min"))
    net_worth = _safe_int(me.get("net_worth"))
    hero_damage = _safe_int(me.get("hero_damage"))
    tower_damage = _safe_int(me.get("tower_damage"))

    lh_per_min = round(last_hits / (duration_s / 60.0), 2)
    team_kills = sum(_safe_int(p.get("kills")) for p in allies) or 1
    team_hd = sum(_safe_int(p.get("hero_damage")) for p in allies) or 1
    kp_pct = round(100.0 * (kills + assists) / team_kills, 1)
    hd_share_pct = round(100.0 * hero_damage / team_hd, 1)
    enemy_top_nw = max((_safe_int(p.get("net_worth")) for p in enemies), default=0)
    nw_diff_enemy_top = net_worth - enemy_top_nw

    benchmarks = me.get("benchmarks") or {}
    lh_pct = (
        round(_safe_float((benchmarks.get("last_hits_per_min") or {}).get("pct")) * 100, 1)
        if isinstance(benchmarks.get("last_hits_per_min"), dict)
        else None
    )
    gpm_pct = (
        round(_safe_float((benchmarks.get("gold_per_min") or {}).get("pct")) * 100, 1)
        if isinstance(benchmarks.get("gold_per_min"), dict)
        else None
    )

    inv_keys, bp_keys = _extract_item_keys(me, item_id_to_key)
    all_items = set(inv_keys) | set(bp_keys)
    has_bkb = "black_king_bar" in all_items
    has_shard = bool(me.get("aghanims_shard"))
    has_aghs = bool(me.get("aghanims_scepter")) or "ultimate_scepter" in all_items

    findings: list[dict[str, Any]] = []

    # 1. Farm -> Gold -> Tower conversion funnel
    conversion_flags: list[str] = []
    if duration_min >= 25.0 and lh_per_min >= 7.5 and gpm < 480:
        conversion_flags.append("high_lh_low_gpm")
        findings.append(
            {
                "dimension": "conversion",
                "severity": "high",
                "code": "high_lh_low_gpm",
                "title": "高补刀未转化为有效经济",
                "evidence": (
                    f"每分钟补刀 {lh_per_min:.1f}（分位 {lh_pct}%）但 GPM 仅 {gpm}，"
                    f"阵亡 {deaths} 次，落后敌方最高经济 {nw_diff_enemy_top:+d} 金。"
                ),
                "action": "回看 15–35 分钟阵亡前 30 秒：减少敌方硬控消失时的深线与外野贪刷。",
            }
        )
    if duration_min >= 25.0 and tower_damage < 500:
        conversion_flags.append("near_zero_tower_damage")
        findings.append(
            {
                "dimension": "conversion",
                "severity": "medium" if win else "high",
                "code": "near_zero_tower_damage",
                "title": "推进转化极低（建筑伤害不足 500）",
                "evidence": (
                    f"全场建筑伤害仅 {tower_damage}，参战率 {kp_pct}%，"
                    f"全队伤害占比 {hd_share_pct}%。"
                ),
                "action": "赢下局部团战或敌方 3–4 人在另一路露头时，优先把线推进塔拿团队塔金。",
            }
        )
    if deaths >= 7:
        conversion_flags.append("high_death_drag")
        findings.append(
            {
                "dimension": "conversion",
                "severity": "high",
                "code": "high_death_drag",
                "title": "阵亡次数偏高拖垮节奏",
                "evidence": (
                    f"本局阵亡 {deaths} 次（K/D/A {kills}/{deaths}/{assists}），"
                    "单次死亡非对称代价远超多收一波线。"
                ),
                "action": "把防被抓优先级排在补刀之上，无视野且无 BKB/逃生时主动让出危险线。",
            }
        )

    # 2. Defense / BKB check against enemy threat lineup
    enemy_threats = [
        HIGH_THREAT_ENEMY_HEROES[_safe_int(e.get("hero_id"))]
        for e in enemies
        if _safe_int(e.get("hero_id")) in HIGH_THREAT_ENEMY_HEROES
    ]
    defense_flags: list[str] = []
    if len(enemy_threats) >= 2 and not has_bkb and duration_min >= 24.0:
        defense_flags.append("missing_bkb_vs_threats")
        findings.append(
            {
                "dimension": "defense",
                "severity": "high",
                "code": "missing_bkb_vs_threats",
                "title": "面对多控制/高爆发阵容缺少黑皇杖（BKB）",
                "evidence": (
                    f"敌方存在 {len(enemy_threats)} 个高威胁先手/爆发点"
                    f"（{', '.join(enemy_threats)}），本局终局装备未包含 BKB。"
                ),
                "action": "第 2 或第 3 件大件提前锁定 BKB，避免团战未输出先被连控秒杀。",
            }
        )

    # 3. Item identity vs hero archetype check
    item_flags: list[str] = []
    if archetype == "tempo_skirmish" and "bfury" in all_items and hero_id != 8:
        item_flags.append("tempo_hero_battle_fury")
        findings.append(
            {
                "dimension": "item_identity",
                "severity": "high",
                "code": "tempo_hero_battle_fury",
                "title": "节奏打架核出了狂战斧，错失前中期强势期",
                "evidence": (
                    f"{hero_cn} 属于{ARCHETYPE_LABELS[archetype]}，本局装备含 bfury（狂战斧）。"
                ),
                "action": "改走散失/连击刀 → BKB/A杖 等打架装，15–25 分钟主动控图与接团。",
            }
        )
    if hero_id == 93 and "radiance" in all_items:
        item_flags.append("slark_radiance_risk")
        findings.append(
            {
                "dimension": "item_identity",
                "severity": "medium",
                "code": "slark_radiance_risk",
                "title": "斯拉克裸辉耀偏贪，高压局容错低",
                "evidence": "斯拉克（小鱼人）本局出装包含 radiance（辉耀）。",
                "action": "跨分段或高压局优先散失/连击刀 + BKB + 魔晶，避免真空期过长。",
            }
        )
    if hero_id == 44 and "bfury" in all_items and "mask_of_madness" in all_items:
        item_flags.append("pa_double_farm_item")
        findings.append(
            {
                "dimension": "item_identity",
                "severity": "high",
                "code": "pa_double_farm_item",
                "title": "幻影刺客双刷钱装（狂战 + 疯脸）自沉默且拖慢 BKB",
                "evidence": (
                    "本局同时持有 bfury 与 mask_of_madness；PA 幻影突袭自带攻速，疯脸减甲且自沉默。"
                ),
                "action": "狂战后直接转暗灭或 BKB，不补疯狂面具。",
            }
        )
    if hero_id == 114 and "radiance" in all_items and not has_bkb:
        item_flags.append("mk_radiance_no_bkb")
        findings.append(
            {
                "dimension": "item_identity",
                "severity": "high",
                "code": "mk_radiance_no_bkb",
                "title": "齐天大圣辉耀无 BKB，团战进场即融化",
                "evidence": "本局齐天大圣持有 radiance 且未出 BKB。",
                "action": "7.42a 大圣优先连击刀/鱼叉/大电锤 + BKB 抢节奏。",
            }
        )
    if hero_id == 41 and "bfury" in all_items and not (all_items & VOID_BURST_KEYS):
        item_flags.append("void_low_chrono_dps")
        findings.append(
            {
                "dimension": "item_identity",
                "severity": "high",
                "code": "void_low_chrono_dps",
                "title": "虚空假面罩内缺少攻速/暴击爆发装",
                "evidence": (
                    f"本局时长 {duration_min} 分钟，持有狂战但缺少"
                    "电锤/大电锤/蝴蝶/大炮/否决等罩内击杀装。"
                ),
                "action": "围绕时间结界秒人窗口补齐电锤/蝴蝶/大炮，面对虚无救人时补否决。",
            }
        )
    if hero_id == 93 and not has_shard and duration_min >= 25.0:
        item_flags.append("slark_missing_shard")
        findings.append(
            {
                "dimension": "item_identity",
                "severity": "low",
                "code": "slark_missing_shard",
                "title": "斯拉克 25 分钟后未补阿哈利姆魔晶（深海护罩）",
                "evidence": (
                    "本局时长超过 25 分钟且未购买魔晶；7.42a 小鱼人魔晶团战保命与救队友容错极高。"
                ),
                "action": "在第一件核心装与 BKB 前后优先预留 1400 金补魔晶。",
            }
        )

    # 4. Level 1-10 skill build check
    skill_flags: list[str] = []
    upgrades = me.get("ability_upgrades_arr")
    first10 = upgrades[:10] if isinstance(upgrades, list) else []
    if not first10:
        skill_status = "unknown"
    else:
        skill_status = "checked"
        if hero_id == 95 and TROLL_MELEE_AXES_ID not in first10:
            skill_flags.append("troll_no_melee_axes_l10")
            findings.append(
                {
                    "dimension": "skill_build",
                    "severity": "medium",
                    "code": "troll_no_melee_axes_l10",
                    "title": "巨魔战将前 10 级未点近战旋风飞斧",
                    "evidence": (
                        "1–10 级加点未包含近战旋风飞斧（60% 物理致盲 + 瞬发 AOE 清野/换血）。"
                    ),
                    "action": "对线与中期至少在前 4–7 级补出近战斧，对抗物理核与加快刷野。",
                }
            )
        if hero_id == 114 and first10[:8].count(MK_JINGU_MASTERY_ID) == 0:
            skill_flags.append("mk_no_jingu_l8")
            findings.append(
                {
                    "dimension": "skill_build",
                    "severity": "high",
                    "code": "mk_no_jingu_l8",
                    "title": "齐天大圣前 8 级未点如意棒法（Jingu Mastery）",
                    "evidence": "1–8 级加点中如意棒法为 0 级，放弃了大圣核心对线压制与续航机制。",
                    "action": "对线近战三号位时 1–7 级优先点高如意棒法压血线。",
                }
            )

    context = _bracket_context(me, players)
    if context["regime"] == "duo_high_pressure" and not win:
        findings.append(
            {
                "dimension": "match_context",
                "severity": "info",
                "code": "cross_bracket_pressure",
                "title": "跨分段高压组排局：需提前一件装备接团",
                "evidence": context["label"],
                "action": "高分段 15–25 分钟控图节奏更快，尽量减少慢热刷钱装并提前备好 BKB。",
            }
        )

    replay_flags: list[str] = []
    limitations = [
        "公开结算数据不含逐秒视野与出装精确秒数；未提供兼容录像时，时间线证据保持未知。",
        "规则体检反映高代价失误线索与 7.42a 机制对照，不宣称最优决策或因果胜率保证。",
    ]
    if isinstance(replay_evidence, dict) and replay_evidence.get("status") == "ok":
        mid_summary = replay_evidence.get("midgame_death_summary") or {}
        fog_deep = int(mid_summary.get("fog_deep_deaths") or 0)
        unused_bkb = int(mid_summary.get("unused_bkb_deaths") or 0)
        if fog_deep >= 1:
            replay_flags.append("replay_fog_deep_death")
            findings.append(
                {
                    "dimension": "replay_timeline",
                    "severity": "high",
                    "code": "replay_fog_deep_death",
                    "title": f"15–35 分钟存在 {fog_deep} 次敌方多人消失时的深线/河道阵亡",
                    "evidence": (
                        f"录像时间线显示 15–35 分钟共阵亡 {mid_summary.get('total_deaths', 0)} 次，"
                        f"其中 {fog_deep} 次在死前 5 秒敌方 ≥4 人消失于视野且位于河道或敌方半区。"
                    ),
                    "action": (
                        "敌方关键先手消失超过 5 秒且缺乏视野保护时，"
                        "立即放弃深线或退回己方半区/塔下。"
                    ),
                }
            )
        if unused_bkb >= 1:
            replay_flags.append("replay_bkb_unused_death")
            findings.append(
                {
                    "dimension": "replay_timeline",
                    "severity": "high",
                    "code": "replay_bkb_unused_death",
                    "title": f"15–35 分钟存在 {unused_bkb} 次持有 BKB 却疑似未开出即阵亡",
                    "evidence": (
                        f"已有黑皇杖且阵亡前 95 秒内无 BKB 开启战斗日志（共 {unused_bkb} 次）。"
                    ),
                    "action": "预判敌方先手链时提前手放 BKB，避免被无缝控制秒杀导致带 BKB 阵亡。",
                }
            )
        limitations.append(
            "录像时间线补充说明：半区由坐标对角线近似划分；敌方可见人数取阵亡前 5 秒视野事件重放；"
            "BKB 冷却状态按 95 秒保守窗口推估（未直读技能实体冷却）。"
        )

    # Sort findings by severity so the top 3-5 actionable items surface first.
    rank_order = {"high": 0, "medium": 1, "low": 2, "info": 3}
    findings.sort(key=lambda item: rank_order.get(item["severity"], 9))

    decision_slices = select_replay_decision_slices(
        hero_id=hero_id,
        hero_cn=hero_cn,
        replay_evidence=replay_evidence,
    )

    return {
        "schema": CHECKUP_SCHEMA,
        "match_id": match.get("match_id"),
        "patch": match.get("patch"),
        "duration_min": duration_min,
        "result": "win" if win else "loss",
        "side": "radiant" if is_radiant else "dire",
        "hero": {
            "hero_id": hero_id,
            "name_cn": hero_cn,
            "name_en": hero_en,
            "archetype": archetype,
            "archetype_label": ARCHETYPE_LABELS[archetype],
        },
        "metrics": {
            "kills": kills,
            "deaths": deaths,
            "assists": assists,
            "last_hits": last_hits,
            "lh_per_min": lh_per_min,
            "lh_benchmark_pct": lh_pct,
            "gpm": gpm,
            "gpm_benchmark_pct": gpm_pct,
            "xpm": xpm,
            "net_worth": net_worth,
            "nw_diff_enemy_top": nw_diff_enemy_top,
            "kp_pct": kp_pct,
            "hd_share_pct": hd_share_pct,
            "tower_damage": tower_damage,
        },
        "items": {
            "inventory": inv_keys,
            "backpack": bp_keys,
            "has_bkb": has_bkb,
            "has_shard": has_shard,
            "has_aghs": has_aghs,
            "enemy_threats": enemy_threats,
        },
        "skill_build_status": skill_status,
        "match_context": context,
        "flags": {
            "conversion": conversion_flags,
            "defense": defense_flags,
            "item_identity": item_flags,
            "skill_build": skill_flags,
            "replay_timeline": replay_flags,
        },
        "findings": findings,
        "decision_slices": decision_slices,
        "replay_evidence": replay_evidence or {"status": "not_provided"},
        "limitations": limitations,
    }


def summarize_checkups(reports: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate multiple single-match checkups into a batch summary."""
    total = len(reports)
    wins = [r for r in reports if r["result"] == "win"]
    losses = [r for r in reports if r["result"] == "loss"]

    def _mean(group: list[dict[str, Any]], key: str) -> float | None:
        vals = [r["metrics"][key] for r in group if r["metrics"].get(key) is not None]
        return round(statistics.mean(vals), 2) if vals else None

    flag_counts: dict[str, int] = {}
    for report in reports:
        for finding in report["findings"]:
            code = finding["code"]
            flag_counts[code] = flag_counts.get(code, 0) + 1

    bkb_wins = sum(1 for r in wins if r["items"]["has_bkb"])
    bkb_losses = sum(1 for r in losses if r["items"]["has_bkb"])
    no_bkb_wins = sum(1 for r in wins if not r["items"]["has_bkb"])
    no_bkb_losses = sum(1 for r in losses if not r["items"]["has_bkb"])

    return {
        "schema": "carry-checkup-batch/1",
        "total_matches": total,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": round(100.0 * len(wins) / total, 1) if total else None,
        "averages": {
            "all": {
                "lh_per_min": _mean(reports, "lh_per_min"),
                "gpm": _mean(reports, "gpm"),
                "deaths": _mean(reports, "deaths"),
                "tower_damage": _mean(reports, "tower_damage"),
                "kp_pct": _mean(reports, "kp_pct"),
            },
            "win": {
                "lh_per_min": _mean(wins, "lh_per_min"),
                "gpm": _mean(wins, "gpm"),
                "deaths": _mean(wins, "deaths"),
                "tower_damage": _mean(wins, "tower_damage"),
                "kp_pct": _mean(wins, "kp_pct"),
            },
            "loss": {
                "lh_per_min": _mean(losses, "lh_per_min"),
                "gpm": _mean(losses, "gpm"),
                "deaths": _mean(losses, "deaths"),
                "tower_damage": _mean(losses, "tower_damage"),
                "kp_pct": _mean(losses, "kp_pct"),
            },
        },
        "bkb_split": {
            "with_bkb": {"wins": bkb_wins, "losses": bkb_losses},
            "without_bkb": {"wins": no_bkb_wins, "losses": no_bkb_losses},
        },
        "flag_counts": dict(sorted(flag_counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        "matches": reports,
    }


def synthetic_checkup_fixtures() -> list[tuple[dict[str, Any], int]]:
    """Return deterministic synthetic matches for offline CI and demo usage."""
    win_troll = {
        "match_id": 9900000001,
        "patch": 61,
        "duration": 2460,
        "radiant_win": False,
        "players": [
            {
                "player_slot": 128,
                "account_id": 10001,
                "hero_id": 95,
                "kills": 14,
                "deaths": 4,
                "assists": 12,
                "last_hits": 410,
                "gold_per_min": 695,
                "xp_per_min": 1180,
                "net_worth": 26500,
                "hero_damage": 38000,
                "tower_damage": 16200,
                "item_0": 63,
                "item_1": 145,
                "item_2": 116,
                "item_3": 154,
                "item_4": 208,
                "item_5": 156,
                "aghanims_shard": 1,
                "party_size": 1,
                "rank_tier": 54,
                "ability_upgrades_arr": [5509, 5511, 5509, 5510, 5509, 5512, 5509, 5510, 5510],
                "benchmarks": {
                    "last_hits_per_min": {"pct": 0.85},
                    "gold_per_min": {"pct": 0.82},
                },
            },
            {
                "player_slot": 129,
                "hero_id": 29,
                "kills": 4,
                "deaths": 5,
                "assists": 18,
                "net_worth": 15000,
                "hero_damage": 18000,
                "rank_tier": 53,
            },
            {
                "player_slot": 0,
                "hero_id": 41,
                "kills": 6,
                "deaths": 7,
                "assists": 8,
                "net_worth": 18500,
                "hero_damage": 21000,
                "rank_tier": 54,
            },
            {
                "player_slot": 1,
                "hero_id": 16,
                "kills": 3,
                "deaths": 8,
                "assists": 9,
                "net_worth": 13000,
                "hero_damage": 19000,
                "rank_tier": 53,
            },
        ],
    }

    loss_slark = {
        "match_id": 9900000002,
        "patch": 61,
        "duration": 2100,
        "radiant_win": False,
        "players": [
            {
                "player_slot": 0,
                "account_id": 10001,
                "hero_id": 93,
                "kills": 2,
                "deaths": 8,
                "assists": 4,
                "last_hits": 315,
                "gold_per_min": 440,
                "xp_per_min": 610,
                "net_worth": 14800,
                "hero_damage": 9200,
                "tower_damage": 0,
                "item_0": 63,
                "item_1": 145,
                "item_2": 178,
                "item_3": 36,
                "item_4": 0,
                "item_5": 0,
                "aghanims_shard": 0,
                "party_size": 2,
                "rank_tier": 54,
                "ability_upgrades_arr": [5495, 5496, 5494, 5494, 5494, 5497, 5494, 5495, 5495],
                "benchmarks": {
                    "last_hits_per_min": {"pct": 0.91},
                    "gold_per_min": {"pct": 0.28},
                },
            },
            {
                "player_slot": 1,
                "hero_id": 129,
                "kills": 5,
                "deaths": 6,
                "assists": 8,
                "net_worth": 14000,
                "hero_damage": 22000,
                "rank_tier": 65,
            },
            {
                "player_slot": 128,
                "hero_id": 126,
                "kills": 12,
                "deaths": 2,
                "assists": 10,
                "net_worth": 24500,
                "hero_damage": 31000,
                "rank_tier": 63,
            },
            {
                "player_slot": 129,
                "hero_id": 39,
                "kills": 9,
                "deaths": 3,
                "assists": 11,
                "net_worth": 21000,
                "hero_damage": 28000,
                "rank_tier": 62,
            },
            {
                "player_slot": 130,
                "hero_id": 5,
                "kills": 3,
                "deaths": 4,
                "assists": 16,
                "net_worth": 10500,
                "hero_damage": 12000,
                "rank_tier": 61,
            },
        ],
    }
    return [(win_troll, 10001), (loss_slark, 10001)]
