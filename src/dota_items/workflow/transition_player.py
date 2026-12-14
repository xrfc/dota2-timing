"""Selected-player observations and a separate, anonymous development coverage audit."""

import gzip
import re
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing, contextmanager

from dota_items.contracts.review_study import PATCH, experiment_spec, partition_for
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.contracts.transition_player import (
    SCHEMA,
    SLOTS,
    START,
    STOP,
    PlayerKey,
    PlayerSample,
)
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.review_study_projection import validate_hero_roster
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.data.transition_player import merge_counts, observe, slot_counts, summarize_counts
from dota_items.storage import digest, json_bytes

from .transition_coverage import (
    aligned_frames,
    development_bindings,
    registered_capture,
    transition_clock,
)
from .whole_wave_inputs import CLOSEOUT, ROOT

_FRAME_CLOCK = re.compile(rb'^\{"t":([0-9]+),"tick":([0-9]+),"net_tick":([0-9]+),')
_MAX_FRAME_BYTES = 16 * 1024**2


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


def _timelines(capture, manifest, hero_registry, frames, slots, stop_exclusive, *, audit=False):
    players = bound_players(capture, manifest, hero_registry, slots)
    clock = transition_clock(capture, manifest)
    samples = {slot: {} for slot in players}
    known_hits = dict.fromkeys(players, 0)
    for frame in aligned_frames(frames, clock, stop_exclusive=stop_exclusive):
        if frame["t"] < START:
            continue
        for slot, (player, index) in players.items():
            sample = observe(player, frame, resource_index=index, coverage_only=audit)
            # Last hits belong to the slot. Never assign gains across unobserved seconds.
            if sample.last_hits is not None:
                if sample.last_hits < known_hits[slot]:
                    raise ValueError("Decreasing cumulative last hits for the selected slot")
                known_hits[slot] = sample.last_hits
            samples[slot][sample.second] = sample
    return {
        slot: tuple(
            samples[slot].get(second) or PlayerSample(player, second, None, None, "missing_frame")
            for second in range(START, stop_exclusive)
        )
        for slot, (player, _) in players.items()
    }


def build_timeline(
    *, capture, frames, manifest, hero_registry, player_slot, stop_exclusive=STOP
) -> tuple[PlayerSample, ...]:
    """Project [600, stop_exclusive) without fetching any frame beyond that prefix.

    The caller authenticates cohort membership and file hashes before this in-memory call.
    Missing samples in the game clock remain gaps. A truncated or misaligned frame
    archive is a source error, not an invitation to reassign later frames by position.
    """
    return _timelines(
        capture,
        manifest,
        hero_registry,
        frames,
        (player_slot,),
        stop_exclusive,
    )[player_slot]


def _audit_frames(path):
    """Use only the compact capture/3 clock prefix outside the approved window."""
    with gzip.open(path, "rb") as stream:
        while raw := stream.readline(_MAX_FRAME_BYTES + 1):
            if len(raw) > _MAX_FRAME_BYTES:
                raise ValueError("Research frame exceeds bounded record size")
            match = _FRAME_CLOCK.match(raw)
            if match is None:
                raise ValueError("Expected the registered compact capture/3 clock prefix")
            second, tick, net_tick = map(int, match.groups())
            if START <= second < STOP:
                yield parse_source_json(raw)
            else:
                yield dict(t=second, tick=tick, net_tick=net_tick)


@contextmanager
def registered_window(binding):
    """Share authenticated input access, without extending the frame window."""
    base, manifest, capture = registered_capture(binding)
    registry = parse_source_json(
        read_source_bytes(verified_reference(manifest["hero_identity_source"], ROOT))
    )
    path = verified_reference(manifest["frames"], base)
    if manifest["match_id"] != binding["match_id"]:
        raise ValueError("Different registered development match")
    with closing(_audit_frames(path)) as frames:
        yield capture, manifest, registry, frames


def _measure_slots(binding):
    with registered_window(binding) as (capture, manifest, registry, frames):
        rows = _timelines(capture, manifest, registry, frames, SLOTS, STOP, audit=True)
    if rows.keys() != SLOTS:
        raise ValueError("Incomplete or mismatched development slot grid")
    return {
        side: merge_counts(
            slot_counts(samples)
            for samples in rows.values()
            if samples[0].player.observer_team == team
        )
        for team, side in ((2, "radiant"), (3, "dire"))
    }


def audit_player_slots(workers=1):
    """Read the pinned development cohort. Return totals only, with no per-match data."""
    sources = development_bindings(workers)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        games = list(pool.map(_measure_slots, sources))
    return player_report(games)


def player_report(games):
    """Rebuild all original cohort totals from anonymous side counts."""
    sides = {side: merge_counts(game[side] for game in games) for side in ("radiant", "dire")}
    return {
        "schema": "carry-transition-players/1",
        "observation_schema": SCHEMA,
        "development_only": True,
        "source_sha256": CLOSEOUT["sha256"],
        "protocol_sha256": protocol_digest(experiment_spec()),
        "patch": PATCH,
        "build": 6999,
        "start": START,
        "stop_exclusive": STOP,
        "matches": len(games),
        "real_fits": 0,
        "role_inference": False,
        "all": summarize_counts(merge_counts(sides.values()), expected_slots=len(games) * 10),
        "by_side": {
            side: summarize_counts(counts, expected_slots=len(games) * 5)
            for side, counts in sides.items()
        },
    }


def verify_player_slots(result):
    """Compare every anonymous count, minute, run duration and source reference."""
    published = ROOT / "docs/acceptance/carry-transition-players-001.json"
    if json_bytes(result) != read_source_bytes(published):
        raise ValueError("Player coverage differs from the published report")
    return {
        "sha256": digest(result),
        "matches": result["matches"],
        "player_seconds": result["all"]["player_seconds"],
        "real_fits": result["real_fits"],
    }
