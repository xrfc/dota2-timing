"""Protocol-valid slot runs, with packet-internal resets retained as boundaries.

These are observation segments, not identified spells or physical sight sources.
Grid/radius values remain uninterpreted. Frozen membership reconstruction is reused.
"""

from collections import Counter, defaultdict
from copy import deepcopy
from itertools import groupby

from dota_items.data.viewer_membership import project_membership


def _stamp(row):
    return {key: row[key] for key in ("packet_ordinal", "tick", "game_time")}


def _barriers(rows, previous, members):
    """Retain resets even when the completed-packet snapshot is unchanged."""
    by_slot, container = defaultdict(set), set()
    length = previous["logical_length"] if previous else None
    version = previous["version_raw"] if previous else None
    team = previous["team_raw"] if previous else None
    types = {index: member["raw"].get("m_nViewerType") for index, member in members.items()}
    for row in rows:
        if row["left"] or row["deleted"] or not row["active_raw"]:
            container.add("container_interruption")
        if previous and row["version_raw"] != version:
            container.add("version_change")
        if previous and row["team_raw"] != team:
            container.add("team_change")
        version, team = row["version_raw"], row["team_raw"]
        for write in row["writes"]:
            names, value = write["names"], write["value"]
            if len(names) == 1:
                if length is not None and value < length:
                    for index in range(value, length):
                        by_slot[index].add("length_shrink")
                        types.pop(index, None)
                length = value
            else:
                index, field = names[1:]
                if field == "m_bValid" and value is False:
                    by_slot[index].add("valid_false_write")
                if field == "m_nViewerType":
                    if index in types and types[index] != value:
                        by_slot[index].add("type_change")
                    types[index] = value
    return by_slot, container


def project_lifecycle(capture):
    if (
        capture.get("patch") != "7.42"
        or type(capture.get("game_build")) is not int
        or capture["game_build"] != 6993
        or type(capture.get("match_id")) is not int
        or capture["match_id"] <= 0
        or "parse_error" not in capture
        or capture["parse_error"] is not None
        or "truncated_at_tick" not in capture
        or capture["truncated_at_tick"] is not None
        or type(capture.get("post_game_tick")) is not int
        or capture["post_game_tick"] < 0
        or type(capture.get("terminal_packet_ordinal")) is not int
        or capture["terminal_packet_ordinal"] <= 0
    ):
        raise ValueError("Complete 7.42/build6993 viewer capture required")
    deleted = set()
    for row in capture["events"]:
        if any(
            type(row.get(key)) is not bool
            for key in ("created", "entered", "left", "deleted", "active_raw")
        ) or any(
            row.get(key) is not None and type(row[key]) is not int
            for key in ("team_raw", "version_raw")
        ):
            raise ValueError("Invalid viewer lifecycle metadata")
        identity = row["entity_index"], row["entity_serial"]
        if identity in deleted:
            raise ValueError("Viewer update after identity deletion")
        if row["deleted"]:
            deleted.add(identity)
    # Validates order, clocks, complete writes, baseline and bounds before use.
    membership = project_membership(capture)
    frames = {
        (frame["packet_ordinal"], frame["entity_index"], frame["entity_serial"]): frame
        for frame in membership["frames"]
    }
    pool = membership["member_states"]
    previous, opened, segments, changes = {}, {}, [], []
    counts = Counter()

    def sample(frame, raw):
        return {**_stamp(frame), "raw": deepcopy(raw)}

    def close(key, stamp, reasons):
        segment = opened.pop(key)
        segment["end_observed"] = stamp
        segment["end_reasons"] = sorted(reasons)
        segment["right_censored"] = stamp is None
        segment["observed_span_seconds"] = (
            segment["last_observed"]["game_time"] - segment["start_observed"]["game_time"]
        )
        counts.update("end:" + reason for reason in reasons)

    for ordinal, group in groupby(capture["events"], key=lambda row: row["packet_ordinal"]):
        entities = defaultdict(list)
        for row in group:
            entities[(row["entity_index"], row["entity_serial"])].append(row)
        for identity, rows in sorted(entities.items()):
            old = previous.get(identity)
            old_members = (
                {}
                if old is None
                else {pool[sid]["storage_index"]: pool[sid] for sid in old["member_state_ids"]}
            )
            barriers, container = _barriers(rows, old, old_members)
            frame = frames.get((ordinal, *identity))
            if frame is None:
                if old is None:
                    raise ValueError("Missing initial membership frame")
                frame = {**old, **_stamp(rows[-1])}
            current = {pool[sid]["storage_index"]: pool[sid] for sid in frame["member_state_ids"]}
            active = {
                index: member
                for index, member in current.items()
                if member["protocol_active_candidate"]
            }
            live_keys = [key for key in opened if key[:2] == identity]
            for key in live_keys:
                index = key[2]
                reasons = barriers[index] | container
                if index not in active:
                    if index not in current:
                        reasons.add("outside_logical_length")
                    elif not frame["active"]:
                        reasons.add("container_inactive")
                    elif frame["team_raw"] not in (2, 3):
                        reasons.add("unsupported_team")
                    elif not current[index]["all_fields_observed"]:
                        reasons.add("incomplete_fields")
                    else:
                        reasons.add("not_protocol_valid")
                if reasons:
                    close(key, _stamp(frame), reasons)
                    if index in active:
                        counts["active_to_active_boundaries"] += 1
            for index, member in sorted(active.items()):
                key = (*identity, index)
                raw = member["raw"]
                if key not in opened:
                    first = old is None
                    reasons = sorted(barriers[index] | container)
                    segment = {
                        "segment_id": len(segments),
                        "entity_index": identity[0],
                        "entity_serial": identity[1],
                        "storage_index": index,
                        "team_raw": frame["team_raw"],
                        "version_raw": frame["version_raw"],
                        "viewer_type_raw": raw["m_nViewerType"],
                        "start_observed": _stamp(frame),
                        "start_reasons": reasons or ["first_observation" if first else "qualified"],
                        "left_censored": first,
                        "last_observed": _stamp(frame),
                        "observed_updates": 0,
                        "sample_ids": [],
                    }
                    segments.append(segment)
                    opened[key] = segment
                    counts["segments"] += 1
                segment = opened[key]
                segment["observed_updates"] += 1
                segment["last_observed"] = _stamp(frame)
                if not segment["sample_ids"] or changes[segment["sample_ids"][-1]]["raw"] != raw:
                    segment["sample_ids"].append(len(changes))
                    changes.append(sample(frame, raw))
                counts["active_slot_observations"] += 1
            counts["packet_entity_observations"] += 1
            previous[identity] = frame
    for key in sorted(opened):
        close(key, None, {"capture_end"})
    return {
        "schema": "viewer-protocol-lifecycle/1",
        "match_id": capture["match_id"],
        "patch": capture["patch"],
        "game_build": capture["game_build"],
        "capture_horizon": {
            "packet_ordinal": capture["terminal_packet_ordinal"],
            "tick": capture["post_game_tick"],
            "game_time": None,
        },
        "segments": segments,
        "samples": changes,
        "counts": dict(counts),
        "omniscient": True,
        "training_allowed": False,
        "action_review_allowed": False,
        "source_identity_verified": False,
        "coordinate_units_verified": False,
        "effective_vision_certified": False,
        "limits": [
            "Segments are protocol observations, not identified spells or physical sources.",
            "A slot may be reused without a detectable reset; continuity is not source identity.",
            "Packet-internal resets split runs; internal transients are not counted as spells.",
            "Last observation is not exact expiry; terminal game time is not extrapolated.",
            "Grid, radius and viewer-type values remain raw and uninterpreted.",
        ],
    }
