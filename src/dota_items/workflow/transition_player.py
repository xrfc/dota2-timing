"""Selected-player adapter for authenticated, in-memory development capture/3 inputs.

The caller verifies cohort membership and all file hashes before handing over a
preparation manifest, a capture header, hero identities and a frame iterator.
No discovery, account mapping, evaluation access, publication or role inference.
"""

from dota_items.contracts.review_study import PATCH, experiment_spec, partition_for
from dota_items.contracts.transition_player import START, STOP, PlayerKey, PlayerSample
from dota_items.data.review_study_projection import validate_hero_roster
from dota_items.data.transition_player import observe
from dota_items.storage import digest, json_bytes

from .transition_coverage import aligned_frames, transition_clock


def _player(capture, manifest, hero_registry, player_slot):
    if not (
        manifest.get("schema") == "review-study-preparation/1"
        and manifest.get("partition") == "development" == partition_for(manifest["match_id"])
        and manifest.get("protocol_sha256") == digest(experiment_spec())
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
    actor = next((p for p in roster["players"] if p["player_slot"] == player_slot), None)
    if type(player_slot) is not int or actor is None:
        raise ValueError("Expected a player slot in the original roster")
    # File, event and post-game hashes belong to provenance outside the observation.
    source = digest(
        {
            "capture_schema": capture["schema"],
            "protocol": manifest["protocol_sha256"],
            "partition": manifest["partition"],
            "compatibility": manifest["compat_manifest_sha256"],
            "roster": roster,
        }
    )
    player = PlayerKey(
        manifest["match_id"],
        player_slot,
        actor["hero_id"],
        actor["npc_name"],
        2 if player_slot < 5 else 3,
        PATCH,
        manifest["build"],
        source,
    )
    return player, resources[player_slot]


def build_timeline(
    *, capture, frames, manifest, hero_registry, player_slot, stop_exclusive=STOP
) -> tuple[PlayerSample, ...]:
    """Project [600, stop_exclusive) without fetching any frame beyond that prefix.

    Missing samples in the game clock remain gaps. A truncated or misaligned frame
    archive is a source error, not an invitation to reassign later frames by position.
    """
    player, resource_index = _player(capture, manifest, hero_registry, player_slot)
    clock = transition_clock(capture, manifest)
    samples = {}
    known_hits = 0
    for frame in aligned_frames(frames, clock, stop_exclusive=stop_exclusive):
        if frame["t"] >= START:
            sample = observe(player, frame, resource_index=resource_index)
            # Last hits belong to the slot. Check the counter across gaps without
            # imputing missing values or assigning a gain to any particular second.
            if sample.last_hits is not None:
                if sample.last_hits < known_hits:
                    raise ValueError("Decreasing cumulative last hits for the selected slot")
                known_hits = sample.last_hits
            samples[sample.second] = sample
    return tuple(
        samples.get(second) or PlayerSample(player, second, None, None, "missing_frame")
        for second in range(START, stop_exclusive)
    )
