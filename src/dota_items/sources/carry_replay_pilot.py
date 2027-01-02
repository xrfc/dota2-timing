"""Stage C offline replay timeline bridge for Position 1 checkups.

Explicitly surfaces decoder/build incompatibility (e.g., build 7046/7049 parsed
by pinned gem-dota 0.10.0) instead of emitting silent partial zeros.
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from .gem_replay import prepared_demo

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


def extract_carry_replay_evidence(
    replay_path: Path,
    scratch_dir: Path,
    *,
    player_slot: int,
) -> dict[str, Any]:
    """Parse one local .dem/.dem.bz2/.dem.zst replay and extract Position 1 timeline facts."""
    parser_ver = _gem_version()
    try:
        import gem
        from gem.parser import ReplayParser
    except ImportError as exc:
        return {
            "status": "parser_unavailable",
            "parser_version": parser_ver,
            "error": str(exc),
        }

    with prepared_demo(replay_path, scratch_dir) as dem_path:
        probe = ReplayParser(str(dem_path))
        probe.parse()
        game_build = getattr(probe, "game_build", None)
        parse_error = getattr(probe, "parse_error", None)
        truncated_tick = getattr(probe, "truncated_at_tick", None)
        if parse_error is not None:
            return {
                "status": "decoder_incompatible",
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
            "game_build": game_build,
            "parser_version": parser_ver,
            "error": f"player_slot {player_slot} not found in parsed replay",
        }

    times = list(getattr(target, "times_min", []) or [])
    lh_t = list(getattr(target, "lh_t_min", []) or [])
    nw_t = list(getattr(target, "net_worth_t_min", []) or [])
    minute_10: dict[str, Any] = {"lh": None, "net_worth": None}
    if 10 in times:
        idx = times.index(10)
        minute_10["lh"] = lh_t[idx] if idx < len(lh_t) else None
        minute_10["net_worth"] = nw_t[idx] if idx < len(nw_t) else None

    key_purchases: list[dict[str, Any]] = []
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
        key_purchases.append(
            {
                "item_key": key,
                "time_s": round(float(sec), 1),
                "time_str": _fmt_time(sec),
            }
        )

    hero_npc = getattr(target, "hero_name", "") or ""
    death_windows: list[dict[str, Any]] = []
    for entry in getattr(parsed, "combat_log", []) or []:
        if getattr(entry, "log_type", None) != "DEATH":
            continue
        if hero_npc and getattr(entry, "target_name", "") != hero_npc:
            continue
        sec = getattr(entry, "game_time_s", None)
        if sec is None:
            continue
        death_windows.append(
            {
                "time_s": round(float(sec), 1),
                "time_str": _fmt_time(sec),
                "attacker": getattr(entry, "attacker_name", "unknown"),
                "phase": _phase_label(sec),
            }
        )

    return {
        "status": "ok",
        "game_build": game_build,
        "parser_version": parser_ver,
        "duration_s": getattr(parsed, "duration", None),
        "minute_10": minute_10,
        "key_purchases": key_purchases,
        "death_windows": death_windows,
    }
