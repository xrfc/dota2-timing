"""Check already supplied capture/3 clocks, frame prefixes and player bindings.

No source discovery, archive access or platform-specific locking. Callers must
authenticate the input before these checks, including any unread frame suffix.
"""

from itertools import islice, takewhile

from dota_items.contracts.review_study import PATCH, experiment_spec, partition_for
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.contracts.transition_player import SLOTS, START, STOP, PlayerKey
from dota_items.data.review_study_projection import (
    CAPTURE_SCHEMA,
    COORDINATES,
    validate_hero_roster,
)
from dota_items.sources.review_study_clock import (
    pass_receipt,
    validate_clock,
    validate_event_clocks,
)
from dota_items.sources.review_study_decoder import validate_decoder_evidence
from dota_items.storage import digest, json_bytes


def transition_clock(capture, manifest, *, verify_events=False):
    """Verify both passes and the full inventory, then exclude post-game callbacks."""
    parser, clock = capture["parser_evidence"], capture["clock"]
    decoder = validate_decoder_evidence(capture.get("decoder_evidence"))
    repeated = validate_decoder_evidence(capture.get("second_pass_decoder_evidence"))
    if not (
        capture["schema"] == CAPTURE_SCHEMA
        and capture.get("omniscient") is True
        and type(capture["match_id"]) is int
        and capture["match_id"] == parser["match_id"] == manifest["match_id"]
        and decoder == repeated
        and type(capture["game_build"]) is int
        and capture["game_build"] == parser["game_build"] == decoder["schema_game_build"] == 6999
        and capture["coordinates"] == COORDINATES
        and capture["sampling"] == "first_tick_start_before_entity_updates"
        and capture["event_time_basis"] == "reception_tick"
        and json_bytes(clock["parser"]) == json_bytes(parser)
        and clock["compat_manifest_sha256"]
        == capture["compat_manifest_sha256"]
        == manifest["compat_manifest_sha256"]
        and json_bytes(capture["second_pass"]) == json_bytes(pass_receipt(clock))
    ):
        raise ValueError("Different capture identity or native clock")
    mapping, selected = validate_clock(clock)
    if verify_events:
        validate_event_clocks(capture["events"], clock, mapping)
    # Check the full clock manifest, not just the playable prefix we project.
    if not (
        type(capture.get("frame_count")) is int
        and capture["frame_count"] == len(selected)
        and type(capture.get("last_observed_second")) is int
        and capture["last_observed_second"] == selected[-1][0]
    ):
        raise ValueError("Capture inventory differs from its native clock")
    return list(takewhile(lambda sample: sample[1] < parser["post_game_tick"], selected))


def aligned_frames(frames, selected, *, stop_exclusive):
    """Read only the clock-bound prefix. Callers authenticate entire archives separately."""
    if type(stop_exclusive) is not int or not START < stop_exclusive <= STOP:
        raise ValueError("Expected a transition prefix within [600, 900)")
    prefix = list(takewhile(lambda r: r[0] < stop_exclusive, selected))
    for point, frame in zip(prefix, islice(frames, len(prefix)), strict=True):
        if not isinstance(frame, dict):
            raise ValueError("Expected a native frame record")
        sample = [frame.get(k) for k in ("t", "tick", "net_tick")]
        if not all(type(v) is int for v in sample) or list(point) != sample:
            raise ValueError("Different native frame clock")
        yield frame


def bound_players(capture, manifest, hero_registry, slots):
    """Bind requested slots to the original protocol, roster, team and resource indices."""
    if not (
        manifest.get("schema") == "review-study-preparation/1"
        and manifest.get("partition") == "development" == partition_for(manifest["match_id"])
        and manifest.get("protocol_sha256") == protocol_digest(experiment_spec())
        and manifest.get("patch") == PATCH
        and type(manifest.get("build")) is int
        and manifest["build"] == capture["game_build"] == 6999
    ):
        raise ValueError("Expected the original 7.42a development protocol")
    identities = manifest["identity_check"]
    roster = validate_hero_roster(capture["roster"], identities["players"], hero_registry)
    if json_bytes(roster) != json_bytes(identities) or any(
        type(h["team"]) is not int
        or type(h.get("slot")) is not int
        or h["slot"] != h["player_slot"] % 128
        or type(h.get("resource_index")) is not int
        or not 0 <= h["resource_index"] < 30
        for h in capture["roster"]
    ):
        raise ValueError("Inconsistent registered hero identities")
    resources = {h["player_slot"]: h["resource_index"] for h in capture["roster"]}
    if len(set(resources.values())) != len(resources):
        raise ValueError("Repeated player resource index")
    if any(type(slot) is not int or slot not in SLOTS for slot in slots):
        raise ValueError("Expected a player slot in the original roster")
    # File, event and post-game hashes belong to provenance outside the observation.
    source = digest(
        {
            "capture_schema": capture["schema"],
            "protocol": manifest["protocol_sha256"],
            "partition": manifest["partition"],
            "compatibility": manifest["compat_manifest_sha256"],
            "roster": roster,
            "resource_indices": sorted(resources.items()),
        }
    )
    players = {}
    for actor in roster["players"]:
        slot = actor["player_slot"]
        if slot in slots:
            player = PlayerKey(
                manifest["match_id"],
                slot,
                actor["hero_id"],
                actor["npc_name"],
                2 if slot < 5 else 3,
                PATCH,
                manifest["build"],
                source,
            )
            players[slot] = (player, resources[slot])
    return players
