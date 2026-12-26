"""Workflow orchestration for Position 1 post-match checkup and Stage C replay pilot."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from ..contracts.review_study import partition_for
from ..data.carry_checkup import (
    checkup_match,
    enrich_classified_record,
    evaluate_casebook_selector,
    extract_casebook_pre_signals,
    render_batch_html,
    render_checkup_html,
    summarize_checkups,
    synthetic_checkup_fixtures,
)
from ..data.source_io import parse_source_json, read_source_bytes
from ..sources.carry_replay_pilot import extract_carry_replay_evidence
from .review_casebook import PUBLICATION_SHA256, read_book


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


_F2_SOURCE_FILES = (
    "src/dota_items/data/carry_checkup/selector.py",
    "src/dota_items/data/carry_checkup/evaluation.py",
    "src/dota_items/workflow/carry_checkup.py",
    "scripts/carry_checkup.py",
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _source_fingerprints(repo_root: Path) -> dict[str, str]:
    return {rel: _sha256_bytes((repo_root / rel).read_bytes()) for rel in _F2_SOURCE_FILES}


def run_f2_evaluation(
    book_dir: Path,
    *,
    repo_root: Path | None = None,
    output_dir: Path | None = None,
    public_summary_path: Path | None = None,
    verify: bool = False,
) -> dict[str, Any]:
    """Run or verify the zero-fitting F2 evaluation on the 140 dev matches.

    Strictly verifies the book-v2 receipt hash and asserts that every single
    match belongs to the ``development`` partition (never touches evaluation).
    """
    root = repo_root or Path(__file__).resolve().parents[3]
    files, coverage = read_book(book_dir, publication_sha256=PUBLICATION_SHA256)
    catalog = parse_source_json(files["/catalog.json"])

    classified_records: list[dict[str, Any]] = []
    match_count = 0
    for match_entry in catalog["matches"]:
        mid = int(match_entry["match"])
        if partition_for(mid) != "development":
            raise ValueError(f"Refusing non-development match in F2 evaluation: {mid}")
        match_count += 1
        for clip_entry in match_entry["clips"]:
            cid = clip_entry["clip_id"]
            case_payload = parse_source_json(files[f"/case/{cid}.json"])
            action_payload = parse_source_json(files[f"/action/{cid}.json"])
            outcome_payload = parse_source_json(files[f"/outcome/{cid}.json"])
            pre = extract_casebook_pre_signals(case_payload)
            classified_records.append(
                enrich_classified_record(pre, action_payload, outcome_payload)
            )

    if match_count != coverage["matches"] or len(classified_records) != coverage["clips"]:
        raise ValueError("Classified record counts disagree with verified book-v2 coverage")

    evaluation = evaluate_casebook_selector(classified_records)
    sources_sha = _source_fingerprints(root)
    receipt = {
        **evaluation,
        "provenance": {
            "source_book_receipt_sha256": PUBLICATION_SHA256,
            "source_coverage": coverage,
            "source_files_sha256": sources_sha,
            "note": (
                "Aggregate metrics only; zero model fitting; zero evaluation matches accessed; "
                "no personal account or match IDs stored in public summary."
            ),
        },
    }
    receipt_bytes = (
        json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    receipt_sha = _sha256_bytes(receipt_bytes)

    if verify:
        target = public_summary_path or (
            (output_dir / "summary.json") if output_dir is not None else None
        )
        if target is None or not target.is_file():
            raise ValueError("Verify mode requires an existing --public-summary or --output")
        existing = target.read_bytes()
        if existing != receipt_bytes:
            raise ValueError(
                f"F2 verification mismatch: {target} differs from recomputed receipt "
                f"(expected sha256={receipt_sha})"
            )
        return {
            "status": "verified",
            "verified_path": str(target),
            "sha256": receipt_sha,
            "matches": match_count,
            "clips": len(classified_records),
            "real_fits": 0,
            "evaluation_matches_touched": 0,
        }

    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "summary.json").write_bytes(receipt_bytes)
        (output_dir / "classified_records.json").write_text(
            json.dumps(classified_records, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (output_dir / "receipt.json").write_text(
            json.dumps(
                {
                    "schema": "carry-mistake-selector-receipt/1",
                    "summary_sha256": receipt_sha,
                    "source_book_receipt_sha256": PUBLICATION_SHA256,
                    "source_files_sha256": sources_sha,
                    "matches": match_count,
                    "clips": len(classified_records),
                    "real_fits": 0,
                    "evaluation_matches_touched": 0,
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )

    if public_summary_path is not None:
        public_summary_path.parent.mkdir(parents=True, exist_ok=True)
        public_summary_path.write_bytes(receipt_bytes)

    return receipt
