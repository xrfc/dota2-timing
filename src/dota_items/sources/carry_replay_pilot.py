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

MILESTONE_MINUTES = (10, 15, 20, 25)
TICKS_PER_SECOND = 30
PRE_DEATH_VISION_LOOKBACK_TICKS = 5 * TICKS_PER_SECOND
MAP_CENTER_OFFSET = 16384.0
RIVER_HALF_BAND = 1500.0
BKB_RECENT_USE_WINDOW_S = 15.0
BKB_CONSERVATIVE_CD_S = 95.0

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


def _fmt_time(seconds: float | int) -> str:
    sec = int(round(seconds))
    sign = "-" if sec < 0 else ""
    sec = abs(sec)
    return f"{sign}{sec // 60:02d}:{sec % 60:02d}"


def _phase_label(seconds: float | int) -> str:
    if seconds < 600:
        return "0-10m 对线期"
    if seconds < 900:
        return "10-15m 过渡期"
    if seconds < 2100:
        return "15-35m 核心发力/防被抓窗口"
    return "35m+ 后期决胜"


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
        getattr(target, "game_times_min", None)
        or getattr(parsed, "game_times_min", None)
        or []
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
    x, y = pos_coords[idx]
    # Normalize cell-offset coordinates (~[8000, 25000]) to centered world coords.
    wx = x - MAP_CENTER_OFFSET if x > 4000.0 or y > 4000.0 else x
    wy = y - MAP_CENTER_OFFSET if x > 4000.0 or y > 4000.0 else y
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
) -> dict[int, tuple[list[int], list[bool]]]:
    """Index visibility transitions of the 5 enemy players as observed by our team."""
    events = getattr(parsed, "hero_visibility_events", None) or []
    enemy_ids = {5, 6, 7, 8, 9} if is_radiant else {0, 1, 2, 3, 4}
    state_attr = "radiant_state" if is_radiant else "dire_state"
    per_enemy: dict[int, tuple[list[int], list[bool]]] = {pid: ([], []) for pid in enemy_ids}
    for ev in events:
        pid = getattr(ev, "player_id", None)
        if pid not in enemy_ids:
            continue
        tick = getattr(ev, "tick", None)
        raw_state = getattr(ev, state_attr, None)
        if tick is None or raw_state is None:
            continue
        state_val = getattr(raw_state, "value", raw_state)
        is_vis = str(state_val).lower() == "visible"
        ticks, flags = per_enemy[pid]
        ticks.append(int(tick))
        flags.append(is_vis)
    return per_enemy


def _count_visible_enemies_at(
    vis_index: dict[int, tuple[list[int], list[bool]]],
    tick: int | None,
) -> tuple[int | None, int | None]:
    """Return (visible_count, missing_count) for the 5 enemies at a given tick."""
    if tick is None or not any(ticks for ticks, _ in vis_index.values()):
        return None, None
    visible = 0
    for ticks, flags in vis_index.values():
        idx = bisect.bisect_right(ticks, tick) - 1
        if idx >= 0 and flags[idx]:
            visible += 1
    return visible, 5 - visible


def _classify_bkb_state(
    death_sec: float,
    bkb_purchase_s: float | None,
    bkb_use_times: list[float],
) -> str:
    if bkb_purchase_s is None or death_sec < bkb_purchase_s:
        return "no_bkb"
    # Check most recent BKB activation before death.
    idx = bisect.bisect_right(bkb_use_times, death_sec) - 1
    if idx >= 0:
        delta = death_sec - bkb_use_times[idx]
        if delta <= BKB_RECENT_USE_WINDOW_S:
            return "bkb_used_recent"
        if delta <= BKB_CONSERVATIVE_CD_S:
            return "bkb_likely_cd"
    return "bkb_unused_on_death"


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

    raw_pos = list(getattr(target, "position_log", []) or [])
    pos_ticks: list[int] = []
    pos_coords: list[tuple[float, float]] = []
    for item in raw_pos:
        if len(item) >= 3:
            pos_ticks.append(int(item[0]))
            pos_coords.append((float(item[1]), float(item[2])))

    vis_index = _build_enemy_visibility_index(parsed, is_radiant=is_radiant)

    bkb_use_times: list[float] = []
    combat_log = list(getattr(parsed, "combat_log", []) or [])
    for entry in combat_log:
        ltype = getattr(entry, "log_type", None)
        ltype_name = getattr(ltype, "value", ltype)
        if ltype_name != "ITEM":
            continue
        if hero_npc and getattr(entry, "attacker_name", "") != hero_npc:
            continue
        if (getattr(entry, "inflictor_name", "") or "") != "item_black_king_bar":
            continue
        sec = getattr(entry, "game_time_s", None)
        if sec is not None:
            bkb_use_times.append(float(sec))
    bkb_use_times.sort()

    death_windows: list[dict[str, Any]] = []
    mid_total = 0
    mid_enemy_side = 0
    mid_fog_deep = 0
    mid_no_bkb = 0
    mid_unused_bkb = 0

    for entry in combat_log:
        ltype = getattr(entry, "log_type", None)
        ltype_name = getattr(ltype, "value", ltype)
        if ltype_name != "DEATH":
            continue
        if hero_npc and getattr(entry, "target_name", "") != hero_npc:
            continue
        if getattr(entry, "target_is_illusion", False):
            continue
        if getattr(entry, "will_reincarnate", False):
            continue
        sec = getattr(entry, "game_time_s", None)
        if sec is None:
            continue
        sec_f = round(float(sec), 1)
        tick = getattr(entry, "tick", None)
        tick_i = int(tick) if tick is not None else None
        zone, world_xy = _classify_zone(pos_ticks, pos_coords, tick_i, is_radiant=is_radiant)
        lookback_tick = (
            max(0, tick_i - PRE_DEATH_VISION_LOOKBACK_TICKS) if tick_i is not None else None
        )
        vis_5s, miss_5s = _count_visible_enemies_at(vis_index, lookback_tick)
        bkb_state = _classify_bkb_state(sec_f, bkb_purchase_s, bkb_use_times)
        assists = getattr(entry, "assist_players", None) or ()
        assist_count = len(assists)

        risk_tags: list[str] = []
        in_midgame = 900.0 <= sec_f < 2100.0
        if in_midgame:
            mid_total += 1
            if zone == "enemy_side":
                mid_enemy_side += 1
            if zone in {"enemy_side", "river"} and miss_5s is not None and miss_5s >= 4:
                mid_fog_deep += 1
                risk_tags.append("敌方≥4人消失时深线/河道阵亡")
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
                "enemies_visible_5s_before": vis_5s,
                "enemies_missing_5s_before": miss_5s,
                "bkb_state": bkb_state,
                "bkb_label": BKB_LABELS[bkb_state],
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
