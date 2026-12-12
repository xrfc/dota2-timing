"""Bound inputs for opening-wave review, exclusively from the frozen development receipt."""

from itertools import islice
from pathlib import Path

from dota_items.contracts.review_study import LIMITS, PATCH, partition_for
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.review_study_projection import CAPTURE_SCHEMA, COORDINATES, LANE_CLASSES
from dota_items.data.review_study_projection import UNIT_FIELDS as POSITION_FIELDS
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.sources.review_study_clock import (
    pass_receipt,
    validate_clock,
    validate_event_clocks,
)
from dota_items.workflow.review_study_processing import _frames

REPO = Path(__file__).resolve().parents[3]
STUDY = REPO / "data/review-study-742a-20261202"
REPORT = STUDY / "reports/development-models-v2-001/study-receipt.json"
CLOSEOUT = "docs/acceptance/review-study-development-20261203.json"
CLOSEOUT_SHA256 = "002fb5ff31b062be2a2f33a9411948b0f0537e41a656534ac1841b2ea8b50e03"
END_SECOND = 600  # 00:00 up to, and excluding, 10:00 for both observations and reveals.
UNIT_FIELDS = (*POSITION_FIELDS, "unit_name", "max_health")
HERO_FIELDS = (*UNIT_FIELDS, "hero", "player_slot", "mana", "max_mana", "counters")


def _cohort():
    closeout = parse_source_json(
        read_source_bytes(verified_reference({"path": CLOSEOUT, "sha256": CLOSEOUT_SHA256}, REPO))
    )
    ref = closeout["report"]["study_receipt"]
    if ref["path"] != REPORT.relative_to(REPO).as_posix():
        raise ValueError("Unexpected registered development receipt path")
    receipt = parse_source_json(read_source_bytes(verified_reference(ref, REPO)))
    bindings = receipt["prepared"]
    by_match = {row["match_id"]: row for row in bindings}
    count = LIMITS["development_matches"]
    if not (
        receipt["schema"] == "review-study-app-export/1"
        and receipt["sample_partition"] == "development"
        and receipt["evaluation_state"] == "sealed"
        and receipt["evaluation_receipt"] is None
        and receipt["matches"] == len(by_match) == len(bindings) == count
        and len(receipt["sample_matches"]) == count
        and set(by_match) == set(receipt["sample_matches"])
        and all(
            row["partition"] == partition_for(mid) == "development" and row["build"] == 6999
            for mid, row in by_match.items()
        )
    ):
        raise ValueError("Opening-wave review requires the original 140 development matches")
    return by_match, receipt["protocol_sha256"]


def load_development_sources():
    """List only original development match bindings, in reproducible order."""
    by_match, _ = _cohort()
    return [by_match[mid] for mid in sorted(by_match)]


def _opening_frames(path, selected, roster):
    """Stream exactly the observed opening ticks, without fabricating second zero."""
    for expected, frame in zip(selected, islice(_frames(path), len(selected)), strict=True):
        if [frame["t"], frame["tick"], frame["net_tick"]] != expected:
            raise ValueError("Opening sample differs from its native clock")
        names = set()
        heroes = []
        for row in frame["heroes"]:
            hero = row["hero"]
            if hero in names or roster.get(hero) != (row["team"], row["player_slot"]):
                raise ValueError("Opening sample identity differs from its native roster")
            names.add(hero)
            heroes.append({key: row[key] for key in HERO_FIELDS})
        # Only lane units and the limited hero fields are needed for the two options.
        # Views are filtered by the downstream decision projector, never here by hindsight.
        yield {
            **{k: frame[k] for k in ("t", "tick", "net_tick", "status")},
            "heroes": heroes,
            "units": [
                {key: row[key] for key in UNIT_FIELDS}
                for row in frame["units"]
                if row["class_name"] in LANE_CLASSES
            ],
        }


def read_opening(binding):
    """Return (single-pass frames, opening events, native roster, source provenance)."""
    mid = binding["match_id"]
    by_match, protocol = _cohort()
    if by_match.get(mid) != binding:
        raise ValueError("Unregistered opening-wave match or source binding")
    root = STUDY / "prepared" / str(mid)
    manifest = parse_source_json(read_source_bytes(verified_reference(binding["parsed"], root)))
    if not (
        manifest["schema"] == "review-study-preparation/1"
        and manifest["match_id"] == mid
        and manifest["protocol_sha256"] == protocol
        and manifest["patch"] == PATCH
        and manifest["build"] == 6999
        and manifest["partition"] == "development"
        and all(manifest[k] == binding[k] for k in ("capture", "demo", "prepared", "metadata"))
    ):
        raise ValueError("Opening-wave preparation differs from the development receipt")
    capture = parse_source_json(
        read_source_bytes(verified_reference(manifest["capture"], root), max_bytes=256 * 1024**2)
    )
    clock = capture["clock"]
    parser = capture["parser_evidence"]
    if not (
        capture["schema"] == CAPTURE_SCHEMA
        and capture["match_id"] == parser["match_id"] == mid
        and capture["game_build"] == parser["game_build"] == 6999
        and capture["coordinates"] == COORDINATES
        and capture["sampling"] == "first_tick_start_before_entity_updates"
        and capture["event_time_basis"] == "reception_tick"
        and clock["parser"] == parser
        and clock["compat_manifest_sha256"]
        == capture["compat_manifest_sha256"]
        == manifest["compat_manifest_sha256"]
        and capture["second_pass"] == pass_receipt(clock)
    ):
        raise ValueError("Opening-wave capture identity, time or coordinates differ")
    mapping, selected = validate_clock(clock)
    validate_event_clocks(capture["events"], clock, mapping)
    selected = [row for row in selected if 0 <= row[0] < END_SECOND]
    if not selected or selected[-1][0] != END_SECOND - 1:
        raise ValueError("The bound replay does not cover the end of the opening window")
    events = [event for event in capture["events"] if 0 <= event["t"] < END_SECOND]
    roster = {row["hero"]: (row["team"], row["player_slot"]) for row in capture["roster"]}
    identities = manifest["identity_check"]["players"]
    expected_slots = {*range(5), *range(128, 133)}
    if not (
        len(roster) == len(capture["roster"]) == len(identities) == 10
        and {slot for _, slot in roster.values()} == expected_slots
        and {p["player_slot"] for p in identities} == expected_slots
        and all(
            roster.get(p["npc_name"]) == (2 if p["player_slot"] < 5 else 3, p["player_slot"])
            for p in identities
        )
    ):
        raise ValueError("Opening-wave roster differs from the registered slot identities")
    # Authenticate the entire compressed artifact, then decode only its opening prefix.
    frame_path = verified_reference(manifest["frames"], root)
    provenance = {
        "match_id": mid,
        "manifest_sha256": binding["parsed"]["sha256"],
        "capture_sha256": manifest["capture"]["sha256"],
        "frames_sha256": manifest["frames"]["sha256"],
        "protocol_sha256": protocol,
        "first_second": selected[0][0],
        "last_second": selected[-1][0],
        "opening_frames": len(selected),
    }
    return _opening_frames(frame_path, selected, roster), events, roster, provenance
