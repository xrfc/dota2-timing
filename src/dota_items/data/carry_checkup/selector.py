"""Pure standard-library F2 high-cost mistake selector for Position 1 reviews.

Strictly separates two causal definitions:
1. Pre-decision risk signal (``extract_casebook_pre_signals`` and
   ``score_pre_decision_risk``): consumes ONLY decision-time observable facts
   (``observed_at <= t``). Never reads ``action`` or ``outcome``.
2. Post-match review locator (``select_casebook_mistakes`` and
   ``select_replay_decision_slices``): combines explicit pre-decision risk /
   opportunity signals with realized asymmetric post-decision consequences so
   hindsight-only surprises without observable warning signs are rejected.

Missing fields are explicitly marked ``"unknown"`` or ``None``. Zero model
fitting is performed.
"""

from __future__ import annotations

import math
import re
from typing import Any

# Minimal archetype labels & carry ID mapping kept self-contained here so
# rules.py can import selector.py without creating a circular import.
ARCHETYPE_LABELS: dict[str, str] = {
    "farm_push": "刷推站桩核",
    "tempo_skirmish": "节奏打架核",
    "positioning_ranged": "阵地远程核",
    "chrono_combo": "大招团控爆发核",
    "global_scaler": "全图参战后期核",
    "unknown": "未归类",
}

HERO_ID_TO_ARCHETYPE: dict[int, str] = {
    1: "farm_push",
    6: "positioning_ranged",
    8: "tempo_skirmish",
    10: "tempo_skirmish",
    12: "farm_push",
    18: "farm_push",
    32: "tempo_skirmish",
    41: "chrono_combo",
    42: "farm_push",
    44: "farm_push",
    48: "farm_push",
    54: "tempo_skirmish",
    56: "tempo_skirmish",
    67: "global_scaler",
    70: "tempo_skirmish",
    93: "tempo_skirmish",
    94: "farm_push",
    95: "farm_push",
    109: "farm_push",
    114: "tempo_skirmish",
    138: "positioning_ranged",
}

SELECTOR_SCHEMA = "carry-mistake-selector/1"
SLICE_SCHEMA = "carry-decision-slice/1"

# Pre-registered F2 thresholds (frozen before evaluating baselines on 140 dev matches).
DEFAULT_TOP_K = 3
DEFAULT_SENSITIVITY_K = 5
DEFAULT_MIN_GAP_S = 45
REPLAY_DEFAULT_TOP_K = 5
REPLAY_MIN_GAP_S = 60

CAT1_FOG_OVEREXTENSION = "fog_overextension_death"
CAT2_INEFFICIENT_FARM = "inefficient_jungle_or_lane_miss"
CAT3_EXPOSED_SKIRMISH = "exposed_skirmish_or_damaged_stay_death"

# Replay-specific category 3 label covers dieback / unused BKB / pre-BKB teamfight death.
CAT3_REPLAY_EXECUTION = "execution_or_bkb_dieback_death"

CATEGORY_LABELS: dict[str, str] = {
    CAT1_FOG_OVEREXTENSION: "迷雾深线/孤立暴露被抓",
    CAT2_INEFFICIENT_FARM: "低效转野/安全资源漏失空转",
    CAT3_EXPOSED_SKIRMISH: "受创/逼塔危险滞留或孤立接战",
    CAT3_REPLAY_EXECUTION: "买活死/BKB 未开或无 BKB 团战阵亡",
}

# Verified 7.42 (client 6989) outer tower landmark coordinates:
# team_id: 2 = radiant, 3 = dire; tier in (1, 2).
DEFAULT_OUTER_TOWER_LANDMARKS: dict[str, tuple[tuple[str, float, float], ...]] = {
    "radiant": (
        ("T1_top", -6336.0, 1856.0),
        ("T1_mid", -1234.0, -1232.0),
        ("T1_bot", 4860.0, -6379.0),
        ("T2_top", -6501.0, -872.0),
        ("T2_mid", -3008.0, -2744.0),
        ("T2_bot", -360.0, -6256.0),
    ),
    "dire": (
        ("T1_top", -5275.0, 6036.0),
        ("T1_mid", 832.0, 848.0),
        ("T1_bot", 6269.0, -2240.0),
        ("T2_top", -128.0, 6016.0),
        ("T2_mid", 2704.0, 2272.0),
        ("T2_bot", 6400.0, 384.0),
    ),
}

# Extended hero_npc -> archetype mapping covering the 7.42a dev cohort carry pool.
# Reuses HERO_ARCHETYPES labels; unlisted heroes remain "unknown".
HERO_NPC_TO_ARCHETYPE: dict[str, str] = {
    "npc_dota_hero_antimage": "farm_push",
    "npc_dota_hero_drow_ranger": "positioning_ranged",
    "npc_dota_hero_juggernaut": "tempo_skirmish",
    "npc_dota_hero_morphling": "tempo_skirmish",
    "npc_dota_hero_phantom_lancer": "farm_push",
    "npc_dota_hero_sven": "farm_push",
    "npc_dota_hero_riki": "tempo_skirmish",
    "npc_dota_hero_faceless_void": "chrono_combo",
    "npc_dota_hero_skeleton_king": "farm_push",
    "npc_dota_hero_phantom_assassin": "farm_push",
    "npc_dota_hero_luna": "farm_push",
    "npc_dota_hero_life_stealer": "tempo_skirmish",
    "npc_dota_hero_clinkz": "tempo_skirmish",
    "npc_dota_hero_spectre": "global_scaler",
    "npc_dota_hero_ursa": "tempo_skirmish",
    "npc_dota_hero_slark": "tempo_skirmish",
    "npc_dota_hero_medusa": "farm_push",
    "npc_dota_hero_troll_warlord": "farm_push",
    "npc_dota_hero_terrorblade": "farm_push",
    "npc_dota_hero_monkey_king": "tempo_skirmish",
    "npc_dota_hero_muerta": "positioning_ranged",
    "npc_dota_hero_gyrocopter": "farm_push",
    "npc_dota_hero_sniper": "positioning_ranged",
    "npc_dota_hero_weaver": "tempo_skirmish",
    "npc_dota_hero_bloodseeker": "tempo_skirmish",
    "npc_dota_hero_naga_siren": "farm_push",
    "npc_dota_hero_alchemist": "farm_push",
    "npc_dota_hero_razor": "tempo_skirmish",
    "npc_dota_hero_bristleback": "tempo_skirmish",
    "npc_dota_hero_templar_assassin": "tempo_skirmish",
    "npc_dota_hero_lina": "positioning_ranged",
    "npc_dota_hero_chaos_knight": "tempo_skirmish",
    "npc_dota_hero_marci": "tempo_skirmish",
    "npc_dota_hero_kez": "tempo_skirmish",
}

HIGH_THREAT_ENEMY_NPCS: frozenset[str] = frozenset(
    {
        "npc_dota_hero_axe",
        "npc_dota_hero_crystal_maiden",
        "npc_dota_hero_earthshaker",
        "npc_dota_hero_puck",
        "npc_dota_hero_pudge",
        "npc_dota_hero_sand_king",
        "npc_dota_hero_storm_spirit",
        "npc_dota_hero_zuus",
        "npc_dota_hero_lion",
        "npc_dota_hero_shadow_shaman",
        "npc_dota_hero_tidehunter",
        "npc_dota_hero_necrolyte",
        "npc_dota_hero_queenofpain",
        "npc_dota_hero_night_stalker",
        "npc_dota_hero_ancient_apparition",
        "npc_dota_hero_doom_bringer",
        "npc_dota_hero_spirit_breaker",
        "npc_dota_hero_invoker",
        "npc_dota_hero_obsidian_destroyer",
        "npc_dota_hero_disruptor",
        "npc_dota_hero_nyx_assassin",
        "npc_dota_hero_magnataur",
        "npc_dota_hero_legion_commander",
        "npc_dota_hero_ember_spirit",
        "npc_dota_hero_void_spirit",
        "npc_dota_hero_mars",
    }
)

# Pre-registered regex parsers for the frozen book-v2 reason texts.
_RE_VISIBLE_CREEPS = re.compile(r"眼前可见(\d+)个敌方兵线单位")
_RE_HP_PCT = re.compile(r"当前生命为最大生命的([0-9]+(?:\.[0-9]+)?)%")
_RE_RECENT_DMG = re.compile(r"记录标记([01])")

# Frozen thresholds dictionary recorded inside evaluation receipts.
FROZEN_CONFIG: dict[str, Any] = {
    "schema": SELECTOR_SCHEMA,
    "top_k": DEFAULT_TOP_K,
    "sensitivity_k": DEFAULT_SENSITIVITY_K,
    "min_gap_seconds": DEFAULT_MIN_GAP_S,
    "cat1_min_signed_depth": -500.0,
    "cat1_min_ally_landmark_dist": 2200.0,
    "cat1_min_missing_now": 3,
    "cat1_min_stale_15s": 2,
    "cat1_min_threat_missing_12s": 1,
    "cat1_deep_river_missing_now": 4,
    "cat1_ally_support_radius": 2000.0,
    "cat2_min_visible_creeps": 3,
    "cat2_max_signed_depth": 1200.0,
    "cat2_min_hp_pct": 60.0,
    "cat2_min_enemy_dist": 1400.0,
    "cat2_max_creep_income_30": 45.0,
    "cat2_max_total_income_30": 90.0,
    "cat3_max_hp_pct": 65.0,
    "cat3_max_enemy_t1_standing_dist": 1600.0,
    "cat3_max_isolated_enemy_dist": 1300.0,
    "replay_top_k": REPLAY_DEFAULT_TOP_K,
    "replay_min_gap_seconds": REPLAY_MIN_GAP_S,
    "replay_low_lh_per_5m": 25.0,
    "replay_low_nw_per_5m": 1600.0,
}


def _fmt_clock(seconds: float | int) -> str:
    sec = int(round(seconds))
    sign = "-" if sec < 0 else ""
    sec = abs(sec)
    return f"{sign}{sec // 60:02d}:{sec % 60:02d}"


def _signed_river_depth(xy: tuple[float, float] | None, observer_team: str) -> float | None:
    """Signed projection along Radiant-to-Dire diagonal (positive = deeper in enemy half)."""
    if xy is None:
        return None
    diag = (xy[0] + xy[1]) / math.sqrt(2.0)
    return diag if observer_team == "radiant" else -diag


def _archetype_for_npc(hero_npc: str) -> str:
    return HERO_NPC_TO_ARCHETYPE.get(hero_npc, "unknown")


def _archetype_for_id(hero_id: int) -> str:
    return HERO_ID_TO_ARCHETYPE.get(hero_id, "unknown")


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _is_standing_enemy_t1(tower: dict[str, Any]) -> bool:
    return tower.get("state") == "standing" and isinstance(tower.get("hero_distance"), (int, float))


def extract_casebook_pre_signals(
    case_payload: dict[str, Any],
    *,
    static_towers: dict[str, tuple[tuple[str, float, float], ...]] | None = None,
) -> dict[str, Any]:
    """Extract strictly pre-decision (``observed_at <= t``) signals from one book-v2 case.

    This function intentionally refuses to accept ``action`` or ``outcome`` payloads.
    Missing observations are kept as ``None`` or ``"unknown"`` (never coerced to zero).
    """
    towers_map = static_towers or DEFAULT_OUTER_TOWER_LANDMARKS
    key = case_payload.get("decision_key") or {}
    decision_t = key.get("t")
    match_id = (
        case_payload.get("match") if case_payload.get("match") is not None else key.get("match")
    )
    hero_npc = str(key.get("hero") or "")
    hero_label = str(case_payload.get("hero_label") or hero_npc)

    dmap = case_payload.get("decision_map") or {}
    observer_team = str(
        (case_payload.get("enemy_contacts") or {}).get("observer_team")
        or dmap.get("observer_team")
        or "unknown"
    )
    points = dmap.get("points") or []

    self_xy: tuple[float, float] | None = None
    ally_coords: list[tuple[float, float]] = []
    visible_enemy_map_coords: list[tuple[float, float]] = []
    for pt in points:
        kind = pt.get("kind")
        x, y = pt.get("x"), pt.get("y")
        if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
            continue
        coord = (float(x), float(y))
        if kind == "self":
            self_xy = coord
        elif kind == "ally":
            ally_coords.append(coord)
        elif kind == "enemy":
            visible_enemy_map_coords.append(coord)

    signed_depth = _signed_river_depth(self_xy, observer_team)
    if signed_depth is not None:
        signed_depth = round(signed_depth, 1)

    nearest_ally_dist: float | None = None
    allies_within_2000: int | None = None
    if self_xy is not None:
        if ally_coords:
            dists = [_dist(self_xy, c) for c in ally_coords]
            nearest_ally_dist = round(min(dists), 1)
            allies_within_2000 = sum(1 for d in dists if d <= 2000.0)
        else:
            allies_within_2000 = 0

    nearest_ally_landmark_dist: float | None = None
    nearest_ally_landmark_name: str | None = None
    if self_xy is not None and observer_team in towers_map:
        best = min(
            ((name, _dist(self_xy, (tx, ty))) for name, tx, ty in towers_map[observer_team]),
            key=lambda pair: pair[1],
        )
        nearest_ally_landmark_name = best[0]
        nearest_ally_landmark_dist = round(best[1], 1)

    tower_ctx = case_payload.get("tower_context") or {}
    enemy_t1_standing = [
        float(t["hero_distance"])
        for t in (tower_ctx.get("towers") or [])
        if _is_standing_enemy_t1(t)
    ]
    nearest_enemy_t1_standing_dist = round(min(enemy_t1_standing), 1) if enemy_t1_standing else None

    contacts = (case_payload.get("enemy_contacts") or {}).get("enemies") or []
    enemies_total = len(contacts)
    enemies_visible_now: int | None = None
    enemies_missing_now: int | None = None
    enemies_unseen_or_stale_15s: int | None = None
    threat_enemies_missing_12s: int | None = None
    closest_known_enemy_dist: float | None = None
    max_missing_age_s: int | None = None
    missing_threat_labels: list[str] = []

    if enemies_total == 5:
        vis_now = 0
        stale_15 = 0
        threat_miss_12 = 0
        ages: list[int] = []
        enemy_dists: list[float] = []
        for enemy in contacts:
            is_vis = enemy.get("visibility") == "visible"
            if is_vis:
                vis_now += 1
            last_seen = enemy.get("last_seen")
            if last_seen is None:
                if not is_vis:
                    stale_15 += 1
                    if enemy.get("hero") in HIGH_THREAT_ENEMY_NPCS:
                        threat_miss_12 += 1
                        missing_threat_labels.append(
                            str(enemy.get("hero_label") or enemy.get("hero"))
                        )
            else:
                age = last_seen.get("age_seconds")
                if isinstance(age, int) and age >= 0:
                    ages.append(age)
                    if not is_vis and age >= 15:
                        stale_15 += 1
                    if not is_vis and age >= 12 and enemy.get("hero") in HIGH_THREAT_ENEMY_NPCS:
                        threat_miss_12 += 1
                        missing_threat_labels.append(
                            str(enemy.get("hero_label") or enemy.get("hero"))
                        )
                ex, ey = last_seen.get("x"), last_seen.get("y")
                if (
                    is_vis
                    and self_xy is not None
                    and isinstance(ex, (int, float))
                    and isinstance(ey, (int, float))
                ):
                    enemy_dists.append(_dist(self_xy, (float(ex), float(ey))))
        for coord in visible_enemy_map_coords:
            if self_xy is not None:
                enemy_dists.append(_dist(self_xy, coord))
        enemies_visible_now = vis_now
        enemies_missing_now = 5 - vis_now
        enemies_unseen_or_stale_15s = stale_15
        threat_enemies_missing_12s = threat_miss_12
        if ages:
            max_missing_age_s = max(ages)
        if enemy_dists:
            closest_known_enemy_dist = round(min(enemy_dists), 1)

    visible_creeps: int | None = None
    hp_pct: float | None = None
    recent_dmg_4s: int | None = None
    for reason in case_payload.get("reasons") or []:
        # Guard causal boundary: reject any reason timestamped after the decision second.
        obs_at = reason.get("observed_at")
        if isinstance(decision_t, int) and isinstance(obs_at, int) and obs_at > decision_t:
            continue
        code = reason.get("code")
        text = str(reason.get("text") or "")
        if code == "visible_lane_resources":
            m = _RE_VISIBLE_CREEPS.search(text)
            if m:
                visible_creeps = int(m.group(1))
        elif code == "current_health_and_damage":
            m_hp = _RE_HP_PCT.search(text)
            if m_hp:
                hp_pct = float(m_hp.group(1))
            m_dmg = _RE_RECENT_DMG.search(text)
            if m_dmg:
                recent_dmg_4s = int(m_dmg.group(1))

    archetype = _archetype_for_npc(hero_npc)
    return {
        "match": match_id,
        "t": decision_t,
        "hero": hero_npc,
        "hero_label": hero_label,
        "archetype": archetype,
        "archetype_label": ARCHETYPE_LABELS.get(archetype, "未归类"),
        "observer_team": observer_team,
        "self_xy": [round(self_xy[0], 1), round(self_xy[1], 1)] if self_xy is not None else None,
        "signed_river_depth": signed_depth,
        "nearest_ally_t1_t2_landmark": nearest_ally_landmark_name,
        "nearest_ally_t1_t2_landmark_dist": nearest_ally_landmark_dist,
        "allied_outer_tower_alive": "unknown",
        "nearest_enemy_t1_standing_dist": nearest_enemy_t1_standing_dist,
        "allies_within_2000": allies_within_2000,
        "nearest_ally_dist": nearest_ally_dist,
        "enemies_visible_now": enemies_visible_now,
        "enemies_missing_now": enemies_missing_now,
        "enemies_unseen_or_stale_15s": enemies_unseen_or_stale_15s,
        "threat_enemies_missing_12s": threat_enemies_missing_12s,
        "missing_threat_labels": missing_threat_labels,
        "max_missing_age_s": max_missing_age_s,
        "closest_known_enemy_dist": closest_known_enemy_dist,
        "visible_enemy_creeps_near": visible_creeps,
        "hp_pct": hp_pct,
        "recent_hero_damage_flag_4s": recent_dmg_4s,
        "bkb_state": "unknown",
        "tp_state": "unknown",
    }


def _has_fog_overextension_pre_signal(pre: dict[str, Any]) -> bool:
    depth = pre.get("signed_river_depth")
    ally_dist = pre.get("nearest_ally_t1_t2_landmark_dist")
    miss_now = pre.get("enemies_missing_now")
    stale_15 = pre.get("enemies_unseen_or_stale_15s")
    threat_12 = pre.get("threat_enemies_missing_12s")
    allies_near = pre.get("allies_within_2000")

    if miss_now is None or stale_15 is None or threat_12 is None:
        return False
    pushed_out = (depth is not None and depth >= FROZEN_CONFIG["cat1_min_signed_depth"]) or (
        ally_dist is not None and ally_dist >= FROZEN_CONFIG["cat1_min_ally_landmark_dist"]
    )
    enemies_dark = miss_now >= FROZEN_CONFIG["cat1_min_missing_now"] and (
        stale_15 >= FROZEN_CONFIG["cat1_min_stale_15s"]
        or threat_12 >= FROZEN_CONFIG["cat1_min_threat_missing_12s"]
    )
    isolated_or_deep = (allies_near is not None and allies_near == 0) or (
        miss_now >= FROZEN_CONFIG["cat1_deep_river_missing_now"]
        and depth is not None
        and depth >= 0.0
    )
    return bool(pushed_out and enemies_dark and isolated_or_deep)


def _has_exposed_skirmish_pre_signal(pre: dict[str, Any]) -> bool:
    hp = pre.get("hp_pct")
    dmg = pre.get("recent_hero_damage_flag_4s")
    enemy_t1 = pre.get("nearest_enemy_t1_standing_dist")
    closest_enemy = pre.get("closest_known_enemy_dist")
    allies_near = pre.get("allies_within_2000")

    low_hp = hp is not None and hp < FROZEN_CONFIG["cat3_max_hp_pct"]
    under_fire = dmg == 1
    tower_dive = (
        enemy_t1 is not None and enemy_t1 <= FROZEN_CONFIG["cat3_max_enemy_t1_standing_dist"]
    )
    isolated_contact = (
        closest_enemy is not None
        and closest_enemy <= FROZEN_CONFIG["cat3_max_isolated_enemy_dist"]
        and allies_near == 0
    )
    return bool(low_hp or under_fire or tower_dive or isolated_contact)


def _has_farm_opportunity_pre_signal(pre: dict[str, Any]) -> bool:
    creeps = pre.get("visible_enemy_creeps_near")
    depth = pre.get("signed_river_depth")
    hp = pre.get("hp_pct")
    closest_enemy = pre.get("closest_known_enemy_dist")

    if creeps is None or creeps < FROZEN_CONFIG["cat2_min_visible_creeps"]:
        return False
    if depth is not None and depth >= FROZEN_CONFIG["cat2_max_signed_depth"]:
        return False
    if hp is not None and hp < FROZEN_CONFIG["cat2_min_hp_pct"]:
        return False
    if closest_enemy is not None and closest_enemy < FROZEN_CONFIG["cat2_min_enemy_dist"]:
        return False
    return True


def score_pre_decision_risk(pre: dict[str, Any]) -> dict[str, Any]:
    """Purely causal pre-decision risk score (ZERO action/outcome access).

    Returns a bounded deterministic score and explicit triggered pre-signals so
    callers can audit why a moment looks risky before revealing any outcome.
    """
    score = 0.0
    signals: list[str] = []

    depth = pre.get("signed_river_depth")
    if depth is not None:
        if depth >= 1000.0:
            score += 2.5
            signals.append(f"深入敌方半区（有向深度 +{depth:.0f}）")
        elif depth >= 0.0:
            score += 1.5
            signals.append(f"位于河道及前压线（有向深度 +{depth:.0f}）")
        elif depth >= -500.0:
            score += 0.7
            signals.append("接近河道压线区")

    ally_lm = pre.get("nearest_ally_t1_t2_landmark_dist")
    if ally_lm is not None and ally_lm >= FROZEN_CONFIG["cat1_min_ally_landmark_dist"]:
        score += 1.2
        signals.append(f"远离己方外塔地标（约 {ally_lm:.0f} 码，塔存状态未知）")

    miss_now = pre.get("enemies_missing_now")
    stale_15 = pre.get("enemies_unseen_or_stale_15s")
    threat_12 = pre.get("threat_enemies_missing_12s")
    if miss_now is not None and miss_now >= 4:
        score += 2.0
        signals.append(f"敌方 {miss_now}/5 人未露头")
    elif miss_now is not None and miss_now >= 3:
        score += 1.2
        signals.append(f"敌方 {miss_now}/5 人未露头")

    if stale_15 is not None and stale_15 >= 2:
        score += 1.2
        signals.append(f"{stale_15} 名敌人消失≥15s 或从未露头")

    if threat_12 is not None and threat_12 >= 1:
        score += 1.5
        labels = "、".join(pre.get("missing_threat_labels") or [])
        signals.append(f"高威胁先手消失≥12s（{labels}）")

    if pre.get("allies_within_2000") == 0:
        score += 1.0
        signals.append("2000 码内无存活队友接应")

    hp = pre.get("hp_pct")
    if hp is not None and hp < 65.0:
        score += 1.4
        signals.append(f"当前血量偏低（{hp:.1f}%）")
    if pre.get("recent_hero_damage_flag_4s") == 1:
        score += 1.8
        signals.append("近 4s 已受敌方英雄伤害")

    enemy_t1 = pre.get("nearest_enemy_t1_standing_dist")
    if enemy_t1 is not None and enemy_t1 <= FROZEN_CONFIG["cat3_max_enemy_t1_standing_dist"]:
        score += 1.0
        signals.append(f"逼近敌方存活一塔（约 {enemy_t1:.0f} 码）")

    closest_enemy = pre.get("closest_known_enemy_dist")
    if (
        closest_enemy is not None
        and closest_enemy <= FROZEN_CONFIG["cat3_max_isolated_enemy_dist"]
        and pre.get("allies_within_2000") == 0
    ):
        score += 1.3
        signals.append(f"孤立贴近可见敌方英雄（约 {closest_enemy:.0f} 码）")

    return {
        "pre_risk_score": round(score, 2),
        "has_fog_overextension_signal": _has_fog_overextension_pre_signal(pre),
        "has_exposed_skirmish_signal": _has_exposed_skirmish_pre_signal(pre),
        "has_farm_opportunity_signal": _has_farm_opportunity_pre_signal(pre),
        "pre_signals": signals,
    }


def _outcome_value(outcome_payload: dict[str, Any], task: str) -> float | int | None:
    for obs in outcome_payload.get("observations") or []:
        if obs.get("task") == task and obs.get("missing_reason") is None:
            return obs.get("value")
    return None


def classify_casebook_mistake(
    pre: dict[str, Any],
    action_payload: dict[str, Any],
    outcome_payload: dict[str, Any],
) -> dict[str, Any]:
    """Post-match joint classification (pre-decision evidence x realized 30s consequence).

    Returns ``is_actionable_mistake=True`` ONLY when BOTH an observable
    pre-decision signal AND a high-cost post-decision outcome are present.
    """
    pre_eval = score_pre_decision_risk(pre)
    death_30 = _outcome_value(outcome_payload, "risk_death_30")
    creep_30 = _outcome_value(outcome_payload, "income_creep_30")
    neutral_30 = _outcome_value(outcome_payload, "income_neutral_30")
    action = action_payload.get("action")

    category: str | None = None
    priority = 0.0
    consequence = ""
    suggestion = ""

    is_death = death_30 == 1
    is_alive = death_30 == 0
    has_income = isinstance(creep_30, (int, float)) and isinstance(neutral_30, (int, float))
    total_income_30 = float(creep_30) + float(neutral_30) if has_income else None

    if is_death and pre_eval["has_fog_overextension_signal"]:
        category = CAT1_FOG_OVEREXTENSION
        priority = 100.0 + pre_eval["pre_risk_score"]
        consequence = "随后 30 秒内阵亡（高净值摆动 + 刷钱空窗 + 控图断档）"
        suggestion = "敌方多人消失且无队友保护时放弃深线，退回安全区刷野或等关键队友露头再带线。"
    elif (
        is_alive
        and pre_eval["has_farm_opportunity_signal"]
        and total_income_30 is not None
        and total_income_30 <= FROZEN_CONFIG["cat2_max_total_income_30"]
        and (
            action == "move_to_jungle"
            or float(creep_30) <= FROZEN_CONFIG["cat2_max_creep_income_30"]  # type: ignore[arg-type]
        )
    ):
        category = CAT2_INEFFICIENT_FARM
        missed_gold = FROZEN_CONFIG["cat2_max_total_income_30"] - total_income_30
        priority = (
            50.0 + missed_gold / 10.0 + float(pre.get("visible_enemy_creeps_near") or 0) * 0.5
        )
        consequence = (
            f"存活但随后 30 秒线兵实收仅 {float(creep_30):.0f} 金、"
            f"野怪 {float(neutral_30):.0f} 金（合计 {total_income_30:.0f} 金，漏失安全资源）"
        )
        suggestion = "眼前兵线可读且非逼死姿态时优先快速收完这波线再转野，避免空转错失安全线金。"
    elif is_death and pre_eval["has_exposed_skirmish_signal"]:
        category = CAT3_EXPOSED_SKIRMISH
        priority = 78.0 + pre_eval["pre_risk_score"]
        archetype = pre.get("archetype", "unknown")
        consequence = "随后 30 秒内阵亡（受创/逼塔或孤立接战导致高代价阵亡）"
        if archetype == "farm_push":
            suggestion = (
                f"{pre.get('hero_label')} 属刷推核：低血/塔下或孤立被切时"
                "优先拉开补状态或转推安全塔。"
            )
        elif archetype == "tempo_skirmish":
            suggestion = (
                f"{pre.get('hero_label')} 属节奏核：近 4s 受击或低血时"
                "确认队友接应与保命技能再续打。"
            )
        else:
            suggestion = (
                "低血、近 4s 受击或逼近敌方存活一塔时停止孤立滞留，先拉开等待队友或保命装。"
            )

    has_pre_evidence = bool(
        pre_eval["has_fog_overextension_signal"]
        or pre_eval["has_exposed_skirmish_signal"]
        or pre_eval["has_farm_opportunity_signal"]
    )
    hindsight_high_cost = bool(
        is_death
        or (
            is_alive
            and total_income_30 is not None
            and total_income_30 <= FROZEN_CONFIG["cat2_max_total_income_30"]
            and (
                action == "move_to_jungle"
                or float(creep_30) <= FROZEN_CONFIG["cat2_max_creep_income_30"]  # type: ignore[arg-type]
            )
        )
    )

    return {
        "clip_id": action_payload.get("clip_id"),
        "t": pre.get("t"),
        "category": category,
        "category_label": CATEGORY_LABELS[category] if category else None,
        "is_actionable_mistake": category is not None,
        "has_pre_evidence": has_pre_evidence,
        "hindsight_high_cost": hindsight_high_cost,
        "death_30": death_30,
        "income_creep_30": creep_30,
        "income_neutral_30": neutral_30,
        "action": action,
        "priority": round(priority, 3),
        "pre_risk_score": pre_eval["pre_risk_score"],
        "pre_signals": pre_eval["pre_signals"],
        "consequence": consequence,
        "suggestion": suggestion,
    }


def _dedup_top_k(
    candidates: list[dict[str, Any]],
    *,
    top_k: int,
    min_gap_seconds: int,
    time_key: str = "t",
    score_key: str = "priority",
) -> list[dict[str, Any]]:
    ordered = sorted(
        candidates,
        key=lambda r: (-float(r.get(score_key) or 0.0), float(r.get(time_key) or 0.0)),
    )
    selected: list[dict[str, Any]] = []
    for item in ordered:
        t_val = item.get(time_key)
        if not isinstance(t_val, (int, float)):
            continue
        if any(abs(float(t_val) - float(prev[time_key])) < min_gap_seconds for prev in selected):
            continue
        selected.append(item)
        if len(selected) >= top_k:
            break
    selected.sort(key=lambda r: float(r.get(time_key) or 0.0))
    return selected


def select_casebook_mistakes(
    records: list[dict[str, Any]],
    *,
    top_k: int = DEFAULT_TOP_K,
    min_gap_seconds: int = DEFAULT_MIN_GAP_S,
) -> list[dict[str, Any]]:
    """Select Top-K actionable high-cost mistakes for one match (may return empty)."""
    hits = [r for r in records if r.get("is_actionable_mistake")]
    return _dedup_top_k(hits, top_k=top_k, min_gap_seconds=min_gap_seconds)


def _format_slice_card(
    *,
    time_s: float,
    category: str,
    priority: float,
    zone_label: str,
    known_signals: list[str],
    consequence: str,
    action: str,
    boundaries: list[str],
    unknown_fields: list[str],
) -> dict[str, Any]:
    return {
        "schema": SLICE_SCHEMA,
        "time_s": round(time_s, 1),
        "time_str": _fmt_clock(time_s),
        "category": category,
        "category_label": CATEGORY_LABELS[category],
        "priority": round(priority, 2),
        "moment_and_location": f"{_fmt_clock(time_s)} · {zone_label}",
        "known_signals": known_signals,
        "consequence": consequence,
        "action": action,
        "boundaries": boundaries,
        "unknown_fields": unknown_fields,
    }


def select_replay_decision_slices(
    *,
    hero_id: int,
    hero_cn: str,
    replay_evidence: dict[str, Any] | None,
    top_k: int = REPLAY_DEFAULT_TOP_K,
    min_gap_seconds: int = REPLAY_MIN_GAP_S,
) -> list[dict[str, Any]]:
    """Select Top 3-5 F1 four-column decision review slices from offline replay evidence.

    Gracefully returns ``[]`` when replay evidence is missing or incompatible.
    """
    if not isinstance(replay_evidence, dict) or replay_evidence.get("status") != "ok":
        return []

    archetype = _archetype_for_id(hero_id)
    candidates: list[dict[str, Any]] = []

    for dw in replay_evidence.get("death_windows") or []:
        t_s = dw.get("time_s")
        if not isinstance(t_s, (int, float)):
            continue
        zone = dw.get("zone") or "unknown"
        zone_label = str(dw.get("zone_label") or "位置未知")
        vis = dw.get("enemies_visible_5s_before")
        miss_all = dw.get("enemies_missing_5s_before")
        dead_est = dw.get("enemies_dead_5s_before")
        miss_alive = dw.get("enemies_missing_alive_5s_before")
        eff_miss = miss_alive if miss_alive is not None else miss_all
        ally_tower = dw.get("nearest_ally_tower_dist")
        bkb_state = str(dw.get("bkb_state") or "unknown")
        bkb_label = str(dw.get("bkb_label") or "未知")
        tp_state = str(dw.get("tp_state") or "unknown")
        tp_label = str(dw.get("tp_label") or "未知")
        assist_count = int(dw.get("assist_count") or 0)
        attacker = str(dw.get("attacker") or "unknown").removeprefix("npc_dota_hero_")
        is_dieback = bool(dw.get("is_dieback"))
        bb_delta = dw.get("recent_buyback_delta_s")

        known: list[str] = []
        unknowns: list[str] = []
        if vis is not None and miss_all is not None:
            if dead_est is not None and miss_alive is not None:
                known.append(
                    f"死前 5s 敌情：可见 {vis} / 存活消失 {miss_alive} / 读秒阵亡 {dead_est}"
                )
            else:
                known.append(f"死前 5s 敌情：可见 {vis} / 未露头 {miss_all}")
        else:
            unknowns.append("dead_window_pre_vision")
            known.append("死前 5s 敌情：未知（视野流未覆盖）")
        if isinstance(ally_tower, (int, float)):
            known.append(f"距最近存活己方塔约 {ally_tower:.0f} 码")
        else:
            unknowns.append("nearest_ally_tower_dist")
        known.append(f"BKB：{bkb_label}")
        if tp_state != "unknown":
            known.append(f"TP：{tp_label}")
        else:
            unknowns.append("tp_inventory_state")

        common_boundaries = [
            "半区由对角线近似划分；敌方存活人数按死后 15s 保守复活下界估测。",
            "BKB 冷却按 95s 保守窗口推估；未直读实时技能 CD，未选撤退路线后果不可观测。",
        ]

        in_mid_late = 900.0 <= float(t_s) < 2400.0
        far_from_tower = isinstance(ally_tower, (int, float)) and ally_tower >= 2200.0
        category: str | None = None
        priority = 0.0
        consequence = f"真身阵亡（击杀者 {attacker}" + (
            f"，+{assist_count} 助攻）" if assist_count > 0 else "）"
        )
        action = ""

        if is_dieback:
            category = CAT3_REPLAY_EXECUTION
            priority = 120.0 + (10.0 if in_mid_late else 0.0)
            consequence = (
                f"买活死：买活后 {bb_delta:.0f}s 再次阵亡（击杀者 {attacker}，"
                f"+{assist_count} 助攻），造成双倍真空期与推进失守"
            )
            action = "买活后优先守高地/等队友齐人再接战，避免 TP 冷却或无 BKB 单抓送出买活死。"
        elif (
            in_mid_late
            and (zone in {"enemy_side", "river"} or far_from_tower)
            and eff_miss is not None
            and eff_miss >= 3
        ):
            category = CAT1_FOG_OVEREXTENSION
            priority = (
                95.0
                + float(eff_miss) * 3.0
                + (5.0 if zone == "enemy_side" else 0.0)
                + (4.0 if bkb_state in {"no_bkb", "bkb_unused_on_death"} else 0.0)
            )
            if archetype == "farm_push":
                action = (
                    f"{hero_cn}（刷推核）在敌方 ≥{eff_miss} 名存活英雄消失时停止深线/河道暴露，"
                    "改刷己方三角区或等队友露头再带线。"
                )
            else:
                action = (
                    f"敌方 ≥{eff_miss} 名存活英雄消失且无安全塔保护时主动撤出深线，"
                    "若要抓人/接团先确认队友位置与 BKB/保命状态。"
                )
        elif in_mid_late and bkb_state == "bkb_unused_on_death":
            category = CAT3_REPLAY_EXECUTION
            priority = 92.0 + float(assist_count) * 1.5
            consequence = f"疑似带 BKB 未开阵亡（击杀者 {attacker}，+{assist_count} 助攻）"
            action = "面对高先手阵容时提前手放 BKB，或在进场前先确认敌方核心硬控位置。"
        elif in_mid_late and bkb_state == "no_bkb" and assist_count >= 2:
            category = CAT3_REPLAY_EXECUTION
            priority = 80.0 + float(assist_count) * 2.0
            consequence = f"15–40m 无 BKB 遭多人围剿阵亡（击杀者 {attacker}，+{assist_count} 助攻）"
            action = (
                "BKB 成型前减少正面先手接团与河道滞留；"
                "若敌方强控成型快，把 BKB 顺位提前至第 2–3 件。"
            )

        if category is not None:
            candidates.append(
                _format_slice_card(
                    time_s=float(t_s),
                    category=category,
                    priority=priority,
                    zone_label=zone_label,
                    known_signals=known,
                    consequence=consequence,
                    action=action,
                    boundaries=common_boundaries,
                    unknown_fields=unknowns,
                )
            )

    # Category 2: 5-minute milestone windows with stalled farm or zero tower conversion.
    milestones = sorted(
        (m for m in (replay_evidence.get("milestones") or []) if isinstance(m.get("minute"), int)),
        key=lambda m: m["minute"],
    )
    for prev, curr in zip(milestones, milestones[1:], strict=False):
        m0, m1 = prev["minute"], curr["minute"]
        if m1 - m0 != 5 or m0 < 10 or m1 > 35:
            continue
        lh0, lh1 = prev.get("lh"), curr.get("lh")
        nw0, nw1 = prev.get("net_worth"), curr.get("net_worth")
        td0, td1 = prev.get("tower_damage"), curr.get("tower_damage")
        if not (isinstance(lh0, (int, float)) and isinstance(lh1, (int, float))):
            continue
        if not (isinstance(nw0, (int, float)) and isinstance(nw1, (int, float))):
            continue
        d_lh = float(lh1) - float(lh0)
        d_nw = float(nw1) - float(nw0)
        d_td = (
            float(td1) - float(td0)
            if isinstance(td0, (int, float)) and isinstance(td1, (int, float))
            else None
        )
        stalled_farm = d_lh < FROZEN_CONFIG["replay_low_lh_per_5m"] or (
            d_nw < FROZEN_CONFIG["replay_low_nw_per_5m"]
        )
        zero_tower_after_farm = m0 >= 15 and d_lh >= 40.0 and d_td is not None and d_td <= 100.0
        if stalled_farm or zero_tower_after_farm:
            reason_txt = (
                f"{m0}–{m1}m 补刀增量仅 +{d_lh:.0f}、净值增量 {d_nw:+.0f}"
                if stalled_farm
                else f"{m0}–{m1}m 刷出 +{d_lh:.0f} 刀但塔伤增量仅 +{d_td:.0f}"
            )
            prio = (72.0 + max(0.0, 2000.0 - d_nw) / 150.0) if stalled_farm else 62.0
            candidates.append(
                _format_slice_card(
                    time_s=float(m1 * 60),
                    category=CAT2_INEFFICIENT_FARM,
                    priority=prio,
                    zone_label=f"{m0}–{m1} 分钟节点窗口",
                    known_signals=[
                        f"{m0}m 补刀 {lh0:.0f} / 净值 {nw0:.0f}",
                        f"{m1}m 补刀 {lh1:.0f} / 净值 {nw1:.0f}",
                        (f"期间塔伤增量 +{d_td:.0f}" if d_td is not None else "期间塔伤增量：未知"),
                    ],
                    consequence=reason_txt + "（疑似转野空转、反复跑图或未把刷钱转化为推塔压力）",
                    action=(
                        "回看该 5 分钟区间的刷野路线：优先收可安全到达的线上兵并借敌方露头压塔，"
                        "减少无产出的远距离转点。"
                    ),
                    boundaries=[
                        "节点窗口汇总自 5 分钟快照，不含逐秒野区库存与队友团战指挥信息。",
                    ],
                    unknown_fields=["camp_stock_by_second", "tp_inventory_state"],
                )
            )

    return _dedup_top_k(
        candidates,
        top_k=top_k,
        min_gap_seconds=min_gap_seconds,
        time_key="time_s",
        score_key="priority",
    )
