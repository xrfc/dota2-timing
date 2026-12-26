"""Stage C offline replay timeline bridge for Position 1 checkups.

Supports both in-process parsing (default, using the pinned repository .venv)
and isolated subprocess parsing via an external Python interpreter
(``parser_python``) so newer Valve builds (e.g., 7045/7046/7049) can be parsed
without modifying the pinned build-6999 environment.

When invoked directly as ``python carry_replay_pilot.py <dem_path> <player_slot>``,
this module uses only the Python standard library plus ``gem`` and prints a
single JSON payload to stdout.
"""

from __future__ import annotations

import bisect
import json
import math
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

if __name__ != "__main__":
    from .gem_replay import prepared_demo
else:  # pragma: no cover - isolated subprocess worker does not import dota_items
    prepared_demo = None  # type: ignore[assignment]

KEY_PURCHASE_ITEMS = frozenset(
    {
        "power_treads",
        "phase_boots",
        "bfury",
        "maelstrom",
        "mjollnir",
        "radiance",
        "diffusal_blade",
        "echo_sabre",
        "harpoon",
        "manta",
        "sange_and_yasha",
        "black_king_bar",
        "ultimate_scepter",
        "aghanims_shard",
        "blink",
        "swift_blink",
        "skadi",
        "satanic",
        "abyssal_blade",
        "greater_crit",
        "butterfly",
        "nullifier",
        "sphere",
        "hurricane_pike",
        "silver_edge",
        "disperser",
    }
)

MILESTONE_MINUTES = (10, 15, 20, 25, 30, 35)
TICKS_PER_SECOND = 30
PRE_DEATH_VISION_LOOKBACK_TICKS = 5 * TICKS_PER_SECOND
MAP_CENTER_OFFSET = 16384.0
RIVER_HALF_BAND = 1500.0
BKB_RECENT_USE_WINDOW_S = 15.0
BKB_CONSERVATIVE_CD_S = 95.0
BKB_PURCHASE_TOLERANCE_S = 0.5
TP_RECENT_USE_WINDOW_S = 80.0
DIEBACK_WINDOW_S = 120.0
DUPLICATE_DEATH_DEDUP_S = 2.0
ENEMY_MIN_RESPAWN_S = 15.0

# Verified 7.42 (client 6989) static tower coordinates: npc_name -> (team_id, x, y).
# team_id: 2 = Radiant (goodguys), 3 = Dire (badguys).
STATIC_TOWER_COORDS_742: dict[str, tuple[int, float, float]] = {
    "npc_dota_goodguys_tower1_bot": (2, 4860.0, -6379.0),
    "npc_dota_goodguys_tower1_mid": (2, -1234.0, -1232.0),
    "npc_dota_goodguys_tower1_top": (2, -6336.0, 1856.0),
    "npc_dota_goodguys_tower2_bot": (2, -360.0, -6256.0),
    "npc_dota_goodguys_tower2_mid": (2, -3008.0, -2744.0),
    "npc_dota_goodguys_tower2_top": (2, -6501.0, -872.0),
    "npc_dota_goodguys_tower3_bot": (2, -3952.0, -6112.0),
    "npc_dota_goodguys_tower3_mid": (2, -4640.0, -4144.0),
    "npc_dota_goodguys_tower3_top": (2, -6592.0, -3408.0),
    "npc_dota_goodguys_tower4_bot": (2, -5392.0, -5192.0),
    "npc_dota_goodguys_tower4_top": (2, -5712.0, -4864.0),
    "npc_dota_badguys_tower1_bot": (3, 6269.0, -2240.0),
    "npc_dota_badguys_tower1_mid": (3, 832.0, 848.0),
    "npc_dota_badguys_tower1_top": (3, -5275.0, 6036.0),
    "npc_dota_badguys_tower2_bot": (3, 6400.0, 384.0),
    "npc_dota_badguys_tower2_mid": (3, 2704.0, 2272.0),
    "npc_dota_badguys_tower2_top": (3, -128.0, 6016.0),
    "npc_dota_badguys_tower3_bot": (3, 6336.0, 3032.0),
    "npc_dota_badguys_tower3_mid": (3, 4272.0, 3759.0),
    "npc_dota_badguys_tower3_top": (3, 3552.0, 5776.0),
    "npc_dota_badguys_tower4_bot": (3, 5280.0, 4432.0),
    "npc_dota_badguys_tower4_top": (3, 4944.0, 4776.0),
}

TP_ITEM_NAMES = frozenset(
    {
        "item_tpscroll",
        "item_travel_boots",
        "item_travel_boots_2",
    }
)

ZONE_LABELS = {
    "ally_side": "我方半区",
    "river": "河道附近",
    "enemy_side": "敌方半区",
    "unknown": "位置未知",
}

BKB_LABELS = {
    "no_bkb": "尚未拥有 BKB",
    "bkb_used_recent": "死前 15s 内已开 BKB",
    "bkb_likely_cd": "BKB 可能处于冷却（死前 95s 内用过）",
    "bkb_unused_on_death": "已有 BKB 且死前 95s 无开启记录",
}

TP_LABELS = {
    "tp_recently_used_80s": "TP 可能处于冷却（死前 80s 内用过）",
    "no_recent_tp_use": "死前 80s 无 TP 施放记录（库存未核）",
}


def _fmt_time(seconds: float | int) -> str:
    sec = int(round(seconds))
    sign = "-" if sec < 0 else ""
    sec = abs(sec)
    return f"{sign}{sec // 60:02d}:{sec % 60:02d}"


def _phase_label(seconds: float | int) -> str:
    if seconds < 0:
        return "赛前抢符期 (<00:00)"
    if seconds < 600:
        return "0-10m 对线期"
    if seconds < 900:
        return "10-15m 过渡期"
    if seconds < 2100:
        return "15-35m 核心发力/防被抓窗口"
    return "35m+ 后期决胜"


def _resolve_event_time_s(entry: Any, parsed: Any) -> float | None:
    """Resolve event time in game seconds with game_clock fallback across gem schemas."""
    sec = getattr(entry, "game_time_s", None)
    if sec is None:
        sec = getattr(entry, "time", None)
    if isinstance(sec, (int, float)) and not isinstance(sec, bool) and math.isfinite(float(sec)):
        return float(sec)
    tick = getattr(entry, "tick", None)
    clock = getattr(parsed, "game_clock", None)
    if tick is not None and clock is not None and hasattr(clock, "game_seconds_at"):
        resolved = clock.game_seconds_at(tick)
        if (
            isinstance(resolved, (int, float))
            and not isinstance(resolved, bool)
            and math.isfinite(float(resolved))
        ):
            return float(resolved)
    return None


def _player_slot(player_id: int) -> int:
    return player_id if player_id < 5 else 128 + player_id - 5


def _gem_version() -> str:
    try:
        return version("gem-dota")
    except PackageNotFoundError:
        return "not_installed"


def _find_minute_index(target: Any, parsed: Any, minute: int) -> int | None:
    """Resolve index for a given game minute across gem 0.10..0.18+ schemas."""
    game_times = list(
        getattr(target, "game_times_min", None) or getattr(parsed, "game_times_min", None) or []
    )
    target_sec = minute * 60
    if target_sec in game_times:
        return game_times.index(target_sec)
    if minute in game_times:
        return game_times.index(minute)
    # Fallback for older/stub objects where times_min directly stores integer minutes.
    times_min = list(getattr(target, "times_min", []) or [])
    if minute in times_min:
        return times_min.index(minute)
    return None


def _extract_milestones(target: Any, parsed: Any) -> list[dict[str, Any]]:
    lh_t = list(getattr(target, "lh_t_min", []) or [])
    nw_t = list(getattr(target, "net_worth_t_min", []) or [])
    td_t = list(getattr(target, "tower_damage_t_min", []) or [])
    milestones: list[dict[str, Any]] = []
    for minute in MILESTONE_MINUTES:
        idx = _find_minute_index(target, parsed, minute)
        if idx is None:
            continue
        milestones.append(
            {
                "minute": minute,
                "lh": lh_t[idx] if idx < len(lh_t) else None,
                "net_worth": nw_t[idx] if idx < len(nw_t) else None,
                "tower_damage": td_t[idx] if idx < len(td_t) else None,
            }
        )
    return milestones


def _normalize_world_xy(x: float, y: float) -> tuple[float, float]:
    """Normalize cell-offset coordinates (~[8000, 25000]) to centered world coords."""
    if x >= 8000.0 and y >= 8000.0:
        return x - MAP_CENTER_OFFSET, y - MAP_CENTER_OFFSET
    return x, y


def _classify_zone(
    pos_ticks: list[int],
    pos_coords: list[tuple[float, float]],
    tick: int | None,
    *,
    is_radiant: bool,
) -> tuple[str, list[float] | None]:
    """Classify hero position into ally_side / river / enemy_side using diagonal x+y."""
    if tick is None or not pos_ticks:
        return "unknown", None
    idx = bisect.bisect_right(pos_ticks, tick) - 1
    if idx < 0:
        return "unknown", None
    # Reject stale samples more than 10s away from death tick.
    if tick - pos_ticks[idx] > 10 * TICKS_PER_SECOND:
        return "unknown", None
    wx, wy = _normalize_world_xy(*pos_coords[idx])
    diag = wx + wy
    if abs(diag) <= RIVER_HALF_BAND:
        zone = "river"
    elif is_radiant:
        zone = "ally_side" if diag < 0 else "enemy_side"
    else:
        zone = "ally_side" if diag > 0 else "enemy_side"
    return zone, [round(wx, 1), round(wy, 1)]


def _build_enemy_visibility_index(
    parsed: Any,
    *,
    is_radiant: bool,
) -> tuple[dict[int, tuple[list[int], list[bool]]], int | None, dict[str, int]]:
    """Index visibility transitions of the 5 enemy players as observed by our team.

    Returns ``(per_enemy_index, first_stream_tick, hero_npc_to_player_id)``.
    """
    events = getattr(parsed, "hero_visibility_events", None) or []
    enemy_ids = {5, 6, 7, 8, 9} if is_radiant else {0, 1, 2, 3, 4}
    state_attr = "radiant_state" if is_radiant else "dire_state"
    per_enemy: dict[int, tuple[list[int], list[bool]]] = {pid: ([], []) for pid in enemy_ids}
    hero_to_pid: dict[str, int] = {}
    for p in getattr(parsed, "players", None) or []:
        pid = getattr(p, "player_id", None)
        hname = getattr(p, "hero_name", "") or ""
        if pid in enemy_ids and hname:
            hero_to_pid[hname] = int(pid)

    rows: list[tuple[int, int, int, bool]] = []
    for order, ev in enumerate(events):
        pid = getattr(ev, "player_id", None)
        if pid not in enemy_ids:
            continue
        tick = getattr(ev, "tick", None)
        raw_state = getattr(ev, state_attr, None)
        if tick is None or raw_state is None:
            continue
        state_val = getattr(raw_state, "value", raw_state)
        is_vis = str(state_val).lower() == "visible"
        rows.append((int(tick), order, int(pid), is_vis))

    if not rows:
        return per_enemy, None, hero_to_pid

    rows.sort(key=lambda r: (r[0], r[1]))
    first_tick = rows[0][0]
    for tick_i, _order, pid, is_vis in rows:
        ticks, flags = per_enemy[pid]
        ticks.append(tick_i)
        flags.append(is_vis)
    return per_enemy, first_tick, hero_to_pid


def _count_visible_enemies_at(
    vis_index: dict[int, tuple[list[int], list[bool]]],
    first_stream_tick: int | None,
    tick: int | None,
    *,
    query_sec: float | None = None,
    enemy_death_times: dict[int, list[float]] | None = None,
) -> tuple[int | None, int | None, int | None, int | None]:
    """Return ``(visible, missing_all, dead_est, missing_alive_est)`` at ``tick``.

    Returns all ``None`` when ``tick`` precedes the start of visibility events
    so pre-stream gaps are never misrepresented as all 5 enemies missing.
    """
    if tick is None or first_stream_tick is None or tick < first_stream_tick:
        return None, None, None, None
    visible = 0
    dead_est = 0
    for pid, (ticks, flags) in vis_index.items():
        idx = bisect.bisect_right(ticks, tick) - 1
        if idx >= 0 and flags[idx]:
            visible += 1
            continue
        if query_sec is not None and enemy_death_times:
            deaths = enemy_death_times.get(pid) or []
            d_idx = bisect.bisect_right(deaths, query_sec) - 1
            if d_idx >= 0 and (query_sec - deaths[d_idx]) <= ENEMY_MIN_RESPAWN_S:
                # If the enemy became visible after death, they have already respawned.
                last_death_s = deaths[d_idx]
                reappeared = False
                if idx >= 0 and flags[idx]:
                    reappeared = True
                elif tick > 0 and last_death_s <= query_sec:
                    # Conservative check: keep dead_est only within min respawn bound.
                    reappeared = False
                if not reappeared:
                    dead_est += 1
    missing_all = 5 - visible
    missing_alive = max(0, missing_all - dead_est)
    return visible, missing_all, dead_est, missing_alive


def _nearest_tower_distances(
    world_xy: list[float] | None,
    *,
    is_radiant: bool,
    destroyed_towers: dict[str, float],
    at_sec: float,
) -> tuple[float | None, float | None]:
    """Compute distance to nearest standing ally/enemy tower using 7.42 static coords."""
    if world_xy is None or len(world_xy) != 2:
        return None, None
    hx, hy = world_xy
    ally_team = 2 if is_radiant else 3
    ally_dists: list[float] = []
    enemy_dists: list[float] = []
    for name, (team, tx, ty) in STATIC_TOWER_COORDS_742.items():
        fall_s = destroyed_towers.get(name)
        if fall_s is not None and fall_s <= at_sec:
            continue
        dist = math.hypot(hx - tx, hy - ty)
        if team == ally_team:
            ally_dists.append(dist)
        else:
            enemy_dists.append(dist)
    nearest_ally = round(min(ally_dists), 1) if ally_dists else None
    nearest_enemy = round(min(enemy_dists), 1) if enemy_dists else None
    return nearest_ally, nearest_enemy


def _extract_buyback_times(target: Any, parsed: Any) -> list[float]:
    times: list[float] = []
    for entry in getattr(target, "buyback_log", None) or []:
        sec = _resolve_event_time_s(entry, parsed)
        if sec is not None:
            times.append(sec)
    times.sort()
    return times


def _classify_bkb_state(
    death_sec: float,
    bkb_purchase_s: float | None,
    bkb_use_times: list[float],
) -> str:
    if bkb_purchase_s is None or death_sec < (bkb_purchase_s - BKB_PURCHASE_TOLERANCE_S):
        return "no_bkb"
    idx = bisect.bisect_right(bkb_use_times, death_sec) - 1
    if idx >= 0:
        delta = death_sec - bkb_use_times[idx]
        if delta <= BKB_RECENT_USE_WINDOW_S:
            return "bkb_used_recent"
        if delta <= BKB_CONSERVATIVE_CD_S:
            return "bkb_likely_cd"
    return "bkb_unused_on_death"


def _classify_tp_state(death_sec: float, tp_use_times: list[float]) -> str:
    idx = bisect.bisect_right(tp_use_times, death_sec) - 1
    if idx >= 0 and (death_sec - tp_use_times[idx]) <= TP_RECENT_USE_WINDOW_S:
        return "tp_recently_used_80s"
    return "no_recent_tp_use"


def _recent_buyback_delta(death_sec: float, buyback_times: list[float]) -> float | None:
    idx = bisect.bisect_right(buyback_times, death_sec) - 1
    if idx < 0:
        return None
    delta = death_sec - buyback_times[idx]
    if 0.0 <= delta <= DIEBACK_WINDOW_S:
        return round(delta, 1)
    return None


def _parse_dem_in_process(
    dem_path: Path,
    *,
    player_slot: int,
    parser_mode: str = "in_process",
) -> dict[str, Any]:
    """Parse an already-decompressed .dem file using the current interpreter's gem."""
    parser_ver = _gem_version()
    try:
        import gem
        from gem.parser import ReplayParser
    except ImportError as exc:
        return {
            "status": "parser_unavailable",
            "parser_mode": parser_mode,
            "parser_version": parser_ver,
            "error": str(exc),
        }

    probe = ReplayParser(str(dem_path))
    probe.parse()
    game_build = getattr(probe, "game_build", None)
    parse_error = getattr(probe, "parse_error", None)
    truncated_tick = getattr(probe, "truncated_at_tick", None)
    if parse_error is not None:
        return {
            "status": "decoder_incompatible",
            "parser_mode": parser_mode,
            "game_build": game_build,
            "parser_version": parser_ver,
            "truncated_at_tick": truncated_tick,
            "error": repr(parse_error),
        }

    parsed = gem.parse(str(dem_path))
    target = None
    for player in getattr(parsed, "players", []) or []:
        if _player_slot(player.player_id) == player_slot:
            target = player
            break
    if target is None:
        return {
            "status": "player_not_found",
            "parser_mode": parser_mode,
            "game_build": game_build,
            "parser_version": parser_ver,
            "error": f"player_slot {player_slot} not found in parsed replay",
        }

    milestones = _extract_milestones(target, parsed)
    minute_10: dict[str, Any] = {"lh": None, "net_worth": None}
    for row in milestones:
        if row["minute"] == 10:
            minute_10["lh"] = row["lh"]
            minute_10["net_worth"] = row["net_worth"]
            break

    key_purchases: list[dict[str, Any]] = []
    bkb_purchase_s: float | None = None
    for event in getattr(target, "purchase_log", []) or []:
        raw_name = getattr(event, "value_name", "") or ""
        key = raw_name.removeprefix("item_")
        if key not in KEY_PURCHASE_ITEMS:
            continue
        sec = getattr(event, "game_time_s", None)
        if sec is None and getattr(parsed, "game_clock", None) is not None:
            sec = parsed.game_clock.game_seconds_at(event.tick)
        if sec is None:
            continue
        sec_f = round(float(sec), 1)
        if key == "black_king_bar" and bkb_purchase_s is None:
            bkb_purchase_s = sec_f
        key_purchases.append(
            {
                "item_key": key,
                "time_s": sec_f,
                "time_str": _fmt_time(sec_f),
            }
        )

    hero_npc = getattr(target, "hero_name", "") or ""
    is_radiant = player_slot < 128

    raw_pos = list(getattr(target, "position_log", None) or [])
    pos_pairs = sorted(
        ((int(item[0]), (float(item[1]), float(item[2]))) for item in raw_pos if len(item) >= 3),
        key=lambda pair: pair[0],
    )
    pos_ticks = [p[0] for p in pos_pairs]
    pos_coords = [p[1] for p in pos_pairs]

    vis_index, first_vis_tick, enemy_hero_to_pid = _build_enemy_visibility_index(
        parsed, is_radiant=is_radiant
    )
    buyback_times = _extract_buyback_times(target, parsed)

    bkb_use_times: list[float] = []
    tp_use_times: list[float] = []
    destroyed_towers: dict[str, float] = {}
    enemy_death_times: dict[int, list[float]] = {pid: [] for pid in vis_index}

    combat_log = list(getattr(parsed, "combat_log", None) or [])
    for entry in combat_log:
        ltype = getattr(entry, "log_type", None)
        ltype_name = getattr(ltype, "value", ltype)
        sec_val = _resolve_event_time_s(entry, parsed)
        if sec_val is None:
            continue
        if ltype_name == "ITEM" and hero_npc:
            if getattr(entry, "attacker_name", "") != hero_npc:
                continue
            inflictor = getattr(entry, "inflictor_name", "") or ""
            if inflictor == "item_black_king_bar":
                bkb_use_times.append(sec_val)
            elif inflictor in TP_ITEM_NAMES:
                tp_use_times.append(sec_val)
        elif ltype_name == "DEATH":
            tname = getattr(entry, "target_name", "") or ""
            if tname in STATIC_TOWER_COORDS_742:
                prev_fall = destroyed_towers.get(tname)
                if prev_fall is None or sec_val < prev_fall:
                    destroyed_towers[tname] = sec_val
            elif (
                tname in enemy_hero_to_pid
                and not getattr(entry, "target_is_illusion", False)
                and not getattr(entry, "will_reincarnate", False)
                and getattr(entry, "target_is_hero", True) is not False
            ):
                enemy_death_times[enemy_hero_to_pid[tname]].append(sec_val)

    bkb_use_times.sort()
    tp_use_times.sort()
    for times in enemy_death_times.values():
        times.sort()

    raw_deaths: list[tuple[float, Any]] = []
    if hero_npc:
        for entry in combat_log:
            ltype = getattr(entry, "log_type", None)
            ltype_name = getattr(ltype, "value", ltype)
            if ltype_name != "DEATH":
                continue
            if getattr(entry, "target_name", "") != hero_npc:
                continue
            if getattr(entry, "target_is_hero", True) is False:
                continue
            if getattr(entry, "target_is_illusion", False):
                continue
            if getattr(entry, "will_reincarnate", False):
                continue
            sec_val = _resolve_event_time_s(entry, parsed)
            if sec_val is None:
                continue
            raw_deaths.append((sec_val, entry))
    raw_deaths.sort(key=lambda pair: pair[0])

    death_windows: list[dict[str, Any]] = []
    last_kept_death_s: float | None = None
    mid_total = 0
    mid_enemy_side = 0
    mid_fog_deep = 0
    mid_no_bkb = 0
    mid_unused_bkb = 0
    mid_dieback = 0

    for sec_val, entry in raw_deaths:
        # Deduplicate repeated DEATH log emissions within 2s when no buyback intervened.
        if (
            last_kept_death_s is not None
            and (sec_val - last_kept_death_s) < DUPLICATE_DEATH_DEDUP_S
        ):
            had_bb = any(last_kept_death_s <= bb <= sec_val for bb in buyback_times)
            if not had_bb:
                continue
        last_kept_death_s = sec_val
        sec_f = round(sec_val, 1)
        tick = getattr(entry, "tick", None)
        tick_i = int(tick) if tick is not None else None
        zone, world_xy = _classify_zone(pos_ticks, pos_coords, tick_i, is_radiant=is_radiant)
        lookback_tick = (
            max(0, tick_i - PRE_DEATH_VISION_LOOKBACK_TICKS) if tick_i is not None else None
        )
        lookback_sec = sec_val - 5.0
        vis_5s, miss_5s, dead_5s, miss_alive_5s = _count_visible_enemies_at(
            vis_index,
            first_vis_tick,
            lookback_tick,
            query_sec=lookback_sec,
            enemy_death_times=enemy_death_times,
        )
        nearest_ally_tower_dist, nearest_enemy_tower_dist = _nearest_tower_distances(
            world_xy,
            is_radiant=is_radiant,
            destroyed_towers=destroyed_towers,
            at_sec=sec_val,
        )
        bkb_state = _classify_bkb_state(sec_val, bkb_purchase_s, bkb_use_times)
        tp_state = _classify_tp_state(sec_val, tp_use_times)
        bb_delta_s = _recent_buyback_delta(sec_val, buyback_times)
        is_dieback = bb_delta_s is not None
        assists = getattr(entry, "assist_players", None) or ()
        assist_count = len(assists)

        risk_tags: list[str] = []
        in_midgame = 900.0 <= sec_f < 2100.0
        if is_dieback:
            risk_tags.append(f"买活死（买活后 {bb_delta_s:.0f}s 阵亡）")
        if in_midgame:
            mid_total += 1
            if is_dieback:
                mid_dieback += 1
            if zone == "enemy_side":
                mid_enemy_side += 1
            effective_missing = miss_alive_5s if miss_alive_5s is not None else miss_5s
            if (
                zone in {"enemy_side", "river"}
                and effective_missing is not None
                and effective_missing >= 4
            ):
                mid_fog_deep += 1
                risk_tags.append("敌方存活≥4人消失时深线/河道阵亡")
            if bkb_state == "no_bkb":
                mid_no_bkb += 1
                risk_tags.append("15-35m 尚未拥有 BKB 阵亡")
            elif bkb_state == "bkb_unused_on_death":
                mid_unused_bkb += 1
                risk_tags.append("已有 BKB 但死前 95s 无开启记录")
            if assist_count >= 2:
                risk_tags.append(f"多人围剿（击杀+{assist_count}助攻）")

        death_windows.append(
            {
                "time_s": sec_f,
                "time_str": _fmt_time(sec_f),
                "attacker": getattr(entry, "attacker_name", "unknown"),
                "phase": _phase_label(sec_f),
                "assist_count": assist_count,
                "zone": zone,
                "zone_label": ZONE_LABELS[zone],
                "world_xy": world_xy,
                "nearest_ally_tower_dist": nearest_ally_tower_dist,
                "nearest_enemy_tower_dist": nearest_enemy_tower_dist,
                "enemies_visible_5s_before": vis_5s,
                "enemies_missing_5s_before": miss_5s,
                "enemies_dead_5s_before": dead_5s,
                "enemies_missing_alive_5s_before": miss_alive_5s,
                "bkb_state": bkb_state,
                "bkb_label": BKB_LABELS[bkb_state],
                "tp_state": tp_state,
                "tp_label": TP_LABELS[tp_state],
                "recent_buyback_delta_s": bb_delta_s,
                "is_dieback": is_dieback,
                "high_cost_risk_tags": risk_tags,
            }
        )

    return {
        "status": "ok",
        "parser_mode": parser_mode,
        "game_build": game_build,
        "parser_version": parser_ver,
        "duration_s": getattr(parsed, "duration", None),
        "minute_10": minute_10,
        "milestones": milestones,
        "key_purchases": key_purchases,
        "death_windows": death_windows,
        "midgame_death_summary": {
            "window": "15-35m",
            "total_deaths": mid_total,
            "enemy_side_deaths": mid_enemy_side,
            "fog_deep_deaths": mid_fog_deep,
            "no_bkb_deaths": mid_no_bkb,
            "unused_bkb_deaths": mid_unused_bkb,
            "dieback_deaths": mid_dieback,
        },
    }


def _run_subprocess_parser(
    parser_python: Path,
    dem_path: Path,
    *,
    player_slot: int,
    timeout_s: int = 180,
) -> dict[str, Any]:
    """Invoke this module as an isolated subprocess worker under ``parser_python``."""
    cmd = [str(parser_python), str(Path(__file__).resolve()), str(dem_path), str(player_slot)]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "status": "subprocess_timeout",
            "parser_mode": "subprocess",
            "error": f"External parser timed out after {timeout_s}s",
        }
    except OSError as exc:
        return {
            "status": "subprocess_failed",
            "parser_mode": "subprocess",
            "error": str(exc),
        }

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        return {
            "status": "subprocess_failed",
            "parser_mode": "subprocess",
            "error": err or f"exit_code={proc.returncode}",
        }

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return {
            "status": "subprocess_failed",
            "parser_mode": "subprocess",
            "error": f"Invalid JSON from external parser: {exc}",
        }
    if not isinstance(payload, dict):
        return {
            "status": "subprocess_failed",
            "parser_mode": "subprocess",
            "error": "External parser returned non-object JSON",
        }
    payload.setdefault("parser_mode", "subprocess")
    return payload


def extract_carry_replay_evidence(
    replay_path: Path,
    scratch_dir: Path,
    *,
    player_slot: int,
    parser_python: Path | None = None,
    timeout_s: int = 180,
) -> dict[str, Any]:
    """Parse one local .dem/.dem.bz2/.dem.zst replay and extract Position 1 timeline facts."""
    with prepared_demo(replay_path, scratch_dir) as dem_path:
        if parser_python is not None:
            return _run_subprocess_parser(
                parser_python,
                dem_path,
                player_slot=player_slot,
                timeout_s=timeout_s,
            )
        return _parse_dem_in_process(dem_path, player_slot=player_slot, parser_mode="in_process")


def _worker_main(argv: list[str]) -> int:
    if len(argv) != 3:
        sys.stderr.write("Usage: carry_replay_pilot.py <dem_path> <player_slot>\n")
        return 2
    dem_path = Path(argv[1])
    player_slot = int(argv[2])
    payload = _parse_dem_in_process(dem_path, player_slot=player_slot, parser_mode="subprocess")
    sys.stdout.write(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(_worker_main(sys.argv))
