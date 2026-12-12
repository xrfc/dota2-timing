"""Inspect clocks on fixed 005 damage pairs without rematching or filling missing times."""

import math

from . import carry_attribution as attribution
from . import carry_attribution_metrics as metrics
from . import carry_contact as contact
from .carry_arrival import TICK_RATE

LOG_TOLERANCE = 0.01


def _finite(value):
    return type(value) in (float, int) and math.isfinite(value)


def _check(lane, native, observation):
    binding = lane["binding"]
    if (
        lane["schema"] != "carry-lane-evidence/1"
        or native["schema"] != "carry-native-contact/1"
        or native["binding"] != binding
        or observation["binding"] != binding
        or not binding.get("archive_sha256")
        or native["archive_sha256"] != binding["archive_sha256"]
        or native["extractor_sha256"] != observation["extractor_sha256"]
        or lane["identity"] != native["identity"]
        or lane["identity"]["match_id"] != binding["match_id"]
        or observation["match_id"] != binding["match_id"]
        or lane["start_s"] != native["start_s"]
        or lane["interval_s"] != native["interval_s"]
        or not _finite(lane["interval_s"])
        or not math.isclose(lane["interval_s"], 1 / TICK_RATE, abs_tol=1e-6)
    ):
        raise ValueError("Inconsistent clock archive, observation or capture identity")
    contact._validate_events(native["events"])
    metrics._audit(observation["shots"])


def _previous(packets, point):
    tick, raw = point["tick"], point["raw"]
    i = packets.index.get(tick)
    if not i or type(tick) is not int or type(raw) is not int:
        return None
    prior = packets.rows[i - 1]
    if (
        packets.raw[i] != raw
        or type(packets.raw[i]) is not int
        or type(prior["raw"]) is not int
        or not 1 <= raw - prior["raw"] <= 2
        or not 1 <= tick - prior["tick"] <= 2
    ):
        return None
    return prior["raw"]


def _duration(shot, attack):
    distance, speed = attack.get("distance"), attack.get("speed")
    if (
        _finite(distance)
        and distance >= 0
        and _finite(speed)
        and speed > 0
        and distance == shot["distance"]
        and speed == shot["speed"]
        and _finite(shot["predicted_s"])
        and distance / speed == shot["predicted_s"]
    ):
        return distance / speed
    return None


def _clocks(shot, pair, evidence):
    lid = shot["launch_id"]
    launch = evidence.launches.get(lid)
    messages = evidence.messages[lid]
    if (
        not launch
        or any(launch[k] != shot[k] for k in ("source_id", "target_id", "tick", "raw"))
        or not attribution._same_launch(launch, messages)
        or messages[0]["event_id"] != pair.get("launch_event_id", messages[0]["event_id"])
    ):
        return {"status": "missing_or_conflicting_launch"}
    duration = _duration(shot, launch)
    if duration is None:
        return {"status": "invalid_distance_or_speed"}

    # Recheck the previously assigned IDs. Never substitute another candidate, even
    # when the stored log is absent and a different one is the only nearby entry.
    witness, logs = evidence.witnesses.get(pair["witness_id"], (None, []))
    if len(logs) != 1 or evidence.shared[pair["combat_id"]] != 1:
        return {"status": "missing_or_ambiguous_log"}
    [log] = logs
    source, name = contact._witness(witness)
    if (
        witness["kind"] != pair["witness_kind"]
        or source != shot["source_id"]
        or witness["target_id"] != shot["target_id"]
        or witness.get("amount") != pair.get("alert_amount", pair["amount"])
        or log["event_id"] != pair["combat_id"]
        or log.get("source_name") != name
        or not contact._plain(log)
        or log.get("amount") != pair["amount"]
        or (log.get("health") is not None and log["health"] != pair["hp_after"])
        or log["wire_s"] != pair["combat_wire_s"]
    ):
        return {"status": "conflicting_damage_evidence"}
    if any(
        type(event.get(k)) is not int or event[k] != pair[k]
        for event in (witness, log)
        for k in ("tick", "raw")
    ):
        return {"status": "different_damage_packets"}

    start = _previous(evidence.packets, shot)
    end = _previous(evidence.packets, pair)
    if (
        start is None
        or end is None
        or shot["raw"] > end
        or shot["tick"] >= pair["tick"]
        or pair["lower_s"] != (end - shot["raw"]) / TICK_RATE
        or pair["observed_s"] != (pair["raw"] - shot["raw"]) / TICK_RATE
    ):
        return {"status": "invalid_packet_brackets"}
    sent = messages[0].get("wire_launch_tick")
    if (
        type(sent) is not int
        or type(launch.get("wire_launch_tick")) is not int
        or not start < sent <= shot["raw"]
    ):
        return {"status": "invalid_launch_clock"}
    # Combat timestamps use the recorded interval, not an assumed exact 1/30.
    ticks = log["wire_s"] / evidence.interval
    dealt = round(ticks)
    residual = abs(ticks - dealt)
    if residual > LOG_TOLERANCE:
        return {"status": "off_grid_log_time"}
    if not end < dealt <= pair["raw"]:
        return {"status": "invalid_damage_clock"}
    return {
        "status": "scored",
        "predicted_s": duration,
        "launch_previous": start,
        "launch_raw": shot["raw"],
        "launch_wire": sent,
        "damage_previous": end,
        "damage_raw": pair["raw"],
        "damage_wire": dealt,
        "rounding_error_ticks": residual,
    }


def _other_hero(shot, point, evidence):
    """Presence of another hero-class source, possibly an illusion, in the 005 window."""
    if not shot["target_id"] or not shot["source_id"]:
        return False
    return any(
        a["source_id"]
        and a["source_id"] != shot["source_id"]
        and a["tick"] <= point["tick"]
        and 0 <= point["raw"] - a["raw"] <= contact.WINDOW
        and isinstance(a.get("source_class"), str)
        and a["source_class"].startswith("CDOTA_Unit_Hero_")
        for a in evidence.targets[shot["target_id"]]
    )


def _row(shot, evidence):
    endpoints = shot["endpoints"]
    pair = endpoints["extended"]
    row = {
        "launch_id": shot["launch_id"],
        "carry": shot["carry"],
        "competition": shot["competition"],
        "other_hero_launch": _other_hero(shot, shot, evidence),
        "direct": endpoints["explicit_hit"]["status"] == "paired",
    }
    if pair["status"] != "paired":
        return {**row, "group": "unpaired", "status": "unpaired"}
    group = "strict"
    if endpoints["added"]["status"] == "paired":
        group = "isolated" if endpoints["isolated"]["status"] == "paired" else "added"
    return {
        **row,
        "group": group,
        "damage_competition": pair["competing_launches_in_lookback"] > 0,
        "other_hero_damage": _other_hero(shot, pair, evidence),
        "witness_id": pair["witness_id"],
        "combat_id": pair["combat_id"],
        **_clocks(shot, pair, evidence),
    }


def rows(lane, native, observation):
    """Keep one record per eligible launch, including unpaired and unscored pairs.

    Clock coordinates use unpaused simulation ticks. Only the common scored
    population has a duration and both sets of clocks. Damage-time competition
    and the group labels are retrospective diagnostics, never predictor inputs.
    """
    _check(lane, native, observation)
    evidence = attribution._Evidence(lane, native)
    return [_row(shot, evidence) for shot in observation["shots"]]
