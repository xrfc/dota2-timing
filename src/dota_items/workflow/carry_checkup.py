"""Workflow orchestration for Position 1 post-match checkup and Stage C replay pilot."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..data.carry_checkup import (
    checkup_match,
    render_batch_html,
    render_checkup_html,
    summarize_checkups,
    synthetic_checkup_fixtures,
)
from ..data.source_io import parse_source_json, read_source_bytes
from ..sources.carry_replay_pilot import extract_carry_replay_evidence


def _read_json(path: Path) -> Any:
    return parse_source_json(read_source_bytes(path))


def load_item_key_map(items_json: Path | None) -> dict[int, str] | None:
    """Load OpenDota items.json constant into {item_id: item_key}."""
    if items_json is None or not items_json.is_file():
        return None
    raw = _read_json(items_json)
    if not isinstance(raw, dict):
        return None
    mapping: dict[int, str] = {}
    for key, payload in raw.items():
        if isinstance(payload, dict) and isinstance(payload.get("id"), int):
            mapping[payload["id"]] = key
    return mapping


def load_hero_name_map(heroes_json: Path | None) -> dict[int, str] | None:
    """Load OpenDota heroes.json constant into {hero_id: localized_name}."""
    if heroes_json is None or not heroes_json.is_file():
        return None
    raw = _read_json(heroes_json)
    if not isinstance(raw, dict):
        return None
    mapping: dict[int, str] = {}
    for payload in raw.values():
        if isinstance(payload, dict) and isinstance(payload.get("id"), int):
            mapping[payload["id"]] = str(payload.get("localized_name") or payload["id"])
    return mapping


def _resolve_player_slot(
    match: dict[str, Any],
    *,
    account_id: int | None,
    player_slot: int | None,
) -> int:
    if player_slot is not None:
        return player_slot
    for player in match.get("players") or []:
        if player.get("account_id") == account_id and isinstance(player.get("player_slot"), int):
            return player["player_slot"]
    raise ValueError(f"Unable to resolve player_slot for account_id={account_id}")


def run_single_checkup(
    match_json: Path,
    *,
    account_id: int | None = None,
    player_slot: int | None = None,
    replay_path: Path | None = None,
    parser_python: Path | None = None,
    items_json: Path | None = None,
    heroes_json: Path | None = None,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Run one match checkup with optional Stage C offline replay timeline evidence."""
    match = _read_json(match_json)
    slot = _resolve_player_slot(match, account_id=account_id, player_slot=player_slot)
    replay_evidence = None
    if replay_path is not None:
        scratch = (output_dir or match_json.parent) / ".replay-scratch"
        replay_evidence = extract_carry_replay_evidence(
            replay_path,
            scratch,
            player_slot=slot,
            parser_python=parser_python,
        )
    report = checkup_match(
        match,
        player_slot=slot,
        item_id_to_key=load_item_key_map(items_json),
        hero_id_to_name=load_hero_name_map(heroes_json),
        replay_evidence=replay_evidence,
    )
    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "checkup.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (output_dir / "checkup.html").write_text(render_checkup_html(report), encoding="utf-8")
    return report


def run_batch_checkup(
    match_files: list[Path],
    *,
    account_id: int,
    items_json: Path | None = None,
    heroes_json: Path | None = None,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Run checkups across a list of OpenDota match JSON files and render a summary."""
    item_map = load_item_key_map(items_json)
    hero_map = load_hero_name_map(heroes_json)
    reports = [
        checkup_match(
            _read_json(path),
            account_id=account_id,
            item_id_to_key=item_map,
            hero_id_to_name=hero_map,
        )
        for path in match_files
    ]
    summary = summarize_checkups(reports)
    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "batch_checkup.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (output_dir / "batch_checkup.html").write_text(render_batch_html(summary), encoding="utf-8")
    return summary


def run_synthetic_demo(output_dir: Path | None = None) -> dict[str, Any]:
    """Run offline synthetic demo without reading any real player data."""
    reports = [
        checkup_match(match, account_id=acct_id) for match, acct_id in synthetic_checkup_fixtures()
    ]
    summary = summarize_checkups(reports)
    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "demo_batch.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (output_dir / "demo_batch.html").write_text(render_batch_html(summary), encoding="utf-8")
    return summary
