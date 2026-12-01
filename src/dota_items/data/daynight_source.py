"""Explicit signed HeroID projection; flags never certify a spell or sight radius."""

import json
import math
from collections import Counter
from copy import deepcopy

SOURCE = "m_pGameRules.m_nTemporaryDayNightSource"
FLAGS = (
    "m_pGameRules.m_bIsTemporaryDay",
    "m_pGameRules.m_bIsTemporaryNight",
    "m_pGameRules.m_bIsNightstalkerNight",
)
SOURCE_METADATA = {
    "var_type": "HeroID_t",
    "encoder": "",
    "encode_flags": None,
    "bit_count": None,
    "low_value": None,
    "high_value": None,
    "model": 0,
}


def decode_legacy_hero_id(value):
    """Decode an already-read uint32, not a draft ID or a signed parser result."""
    if value is None:
        return None
    if type(value) is not int or not 0 <= value < 2**32:
        raise ValueError("Expected legacy unsigned HeroID_t or explicit unknown")
    return (value >> 1) ^ -(value & 1)


def project_daynight_source(capture):
    """Pure projection. Caller must verify the registered legacy producer first."""
    if (
        capture.get("schema") != "map-vision-evidence/1"
        or capture.get("patch") != "7.42"
        or type(capture.get("game_build")) is not int
        or capture["game_build"] != 6993
        or type(capture.get("match_id")) is not int
        or capture["match_id"] <= 0
        or capture.get("omniscient") is not True
        or capture.get("training_allowed") is not False
        or capture.get("action_review_allowed") is not False
        or "parse_error" not in capture
        or capture["parse_error"] is not None
        or "truncated_at_tick" not in capture
        or capture["truncated_at_tick"] is not None
        or type(capture.get("post_game_tick")) is not int
        or capture["post_game_tick"] < 0
    ):
        raise ValueError("Expected complete unadmitted 7.42/build6993 vision evidence")
    metadata = (
        capture.get("field_schemas", {}).get("CDOTAGamerulesProxy", {}).get("relevant_fields", {})
    )
    if json.dumps(metadata.get(SOURCE), sort_keys=True) != json.dumps(
        SOURCE_METADATA, sort_keys=True
    ) or any(
        json.dumps(metadata.get(name), sort_keys=True)
        != json.dumps({**SOURCE_METADATA, "var_type": "bool"}, sort_keys=True)
        for name in FLAGS
    ):
        raise ValueError("Unregistered day/night field encoding")
    frames = capture.get("frames")
    if not isinstance(frames, list) or not frames:
        raise ValueError("Day/night frames are missing")
    rows, counts, values = [], Counter(), Counter()
    previous_tick, previous_time, previous_second = -1, -math.inf, -math.inf
    for index, frame in enumerate(frames):
        tick, time, second = frame.get("tick"), frame.get("game_time"), frame.get("t")
        if (
            type(tick) is not int
            or not previous_tick < tick <= capture["post_game_tick"]
            or type(time) not in (int, float)
            or not math.isfinite(time)
            or time <= previous_time
            or type(second) is not int
            or second != math.floor(time)
            or second <= previous_second
        ):
            raise ValueError("Invalid completed-frame clock/order")
        previous_tick, previous_time, previous_second = tick, time, second
        raw = frame.get("rules_raw")
        if not isinstance(raw, dict):
            raise ValueError("Missing raw rule snapshot")
        source = raw.get(SOURCE)
        decoded = decode_legacy_hero_id(source)
        flags = {name: raw.get(name) for name in FLAGS}
        if any(value is not None and type(value) is not bool for value in flags.values()):
            raise ValueError("Invalid temporary day/night flag")
        day, night, stalker = (flags[name] for name in FLAGS)
        if day is True and (night is True or stalker is True):
            context = "conflicting_flags"
        elif any(value is True for value in flags.values()):
            context = "some_flag_true"
        elif all(value is False for value in flags.values()):
            context = "all_flags_false"
        else:
            context = "unknown_flags"
        counts["frames"] += 1
        counts["source_unknown"] += source is None
        counts[context] += 1
        counts["nonzero_source_with_all_flags_false"] += (
            source is not None and source != 0 and context == "all_flags_false"
        )
        if decoded is not None:
            values[str(decoded)] += 1
        rows.append(
            {
                "source_frame_index": index,
                "tick": tick,
                "game_time": time,
                "t": second,
                "legacy_source_raw": source,
                "decoded_source_hero_id": decoded,
                "raw_fields": {name: raw.get(name) for name in (SOURCE, *FLAGS)},
                "field_presence": {name: name in raw for name in (SOURCE, *FLAGS)},
                "flag_context": context,
            }
        )
    return {
        "schema": "daynight-source-evidence/1",
        "match_id": capture["match_id"],
        "patch": "7.42",
        "game_build": 6993,
        "post_game_tick": capture["post_game_tick"],
        "source_field_metadata": deepcopy(metadata[SOURCE]),
        "frames": rows,
        "counts": dict(counts),
        "decoded_source_sample_counts": dict(sorted(values.items())),
        "omniscient": True,
        "training_allowed": False,
        "action_review_allowed": False,
        "effective_vision_certified": False,
        "spell_source_attribution_verified": False,
        "daynight_phase_verified": False,
        "limits": [
            "Derived from registered legacy uint32 values, not a fresh replay parse.",
            "A decoded source ID does not certify an active spell, caster entity or radius.",
            "Zero and negative IDs are retained without assigning sentinel meanings.",
            "Sample counts are repeated frames, not spell counts or exact durations.",
            "NetTimeOfDay normalization and the global parser/draft migration remain open.",
        ],
    }
