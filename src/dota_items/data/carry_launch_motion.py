"""Radial target motion from the last two visible packet ends before a 002 launch.

The caller supplies the complete registered list of 006 development launch IDs.
No damage timing, pairing, credit, competition or forward target path is consumed.
"""

import math
import re

from .carry_arrival import CREEPS, TICK_RATE


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _xy(point):
    return isinstance(point, (list, tuple)) and len(point) == 2 and all(map(_number, point))


def _visible(record, team):
    sides = record.get("visible_to")
    return isinstance(sides, (list, tuple)) and any(type(s) is int and s == team for s in sides)


def _consecutive(a, b):
    # Match 006's adjacent replay and pause-adjusted simulation clock brackets.
    return all(1 <= b[key] - a[key] <= 2 for key in ("tick", "raw"))


def _measure(launch, packets, index):
    result = {
        "launch_id": launch["launch_id"],
        "direction": "unknown",
        "reason": None,
        "radial_speed": None,
        "elapsed_ticks": None,
        "distance_error": None,
        "position_error": None,
    }

    def unknown(reason):
        return {**result, "reason": reason}

    side, enemy = launch.get("source_team"), launch.get("target_team")
    target = launch.get("target_id")
    if (
        type(side) is not int
        or side not in (2, 3)
        or type(enemy) is not int
        or enemy != 5 - side
        or not isinstance(target, str)
        or not re.fullmatch(r"[0-9]+-[0-9]+", target)
        or launch.get("target_class") not in CREEPS
    ):
        return unknown("invalid_target_identity")
    if not _visible(launch, side):
        return unknown("launch_visibility_unconfirmed")

    # The launch message was captured before that packet's entity updates.
    source, dest = launch.get("source_xy"), launch.get("target_xy")
    distance = launch.get("distance")
    if not _xy(source) or not _xy(dest):
        return unknown("missing_launch_position")
    measured = math.dist(source, dest)
    if not _number(distance) or distance < 0 or not math.isfinite(measured):
        return unknown("invalid_launch_distance")
    result["distance_error"] = measured - distance
    if result["distance_error"] != 0:
        return unknown("launch_distance_mismatch")

    tick, raw, sent = launch.get("tick"), launch.get("raw"), launch.get("wire_launch_tick")
    if type(tick) is not int or tick not in index:
        return unknown("missing_launch_packet")
    i = index[tick]
    if type(raw) is not int or packets[i].get("raw") != raw or type(packets[i]["raw"]) is not int:
        return unknown("invalid_launch_clock")
    if i < 2:
        return unknown("insufficient_history")
    # Never access packets[i]["units"], even when the wire and receipt ticks agree.
    first, last = packets[i - 2], packets[i - 1]
    if type(last.get("raw")) is not int or not _consecutive(last, launch):
        return unknown("invalid_launch_bracket")
    if type(sent) is not int or not last["raw"] < sent <= raw:
        return unknown("invalid_wire_launch_tick")
    if type(first.get("raw")) is not int or not _consecutive(first, last):
        return unknown("nonconsecutive_history")

    points = []
    for packet in (first, last):
        unit = packet["units"].get(target)
        if unit is None:
            return unknown("missing_target_entity")
        if (
            type(unit.get("life")) is not int
            or unit["life"] != 0
            or not _number(unit.get("hp"))
            or unit["hp"] <= 0
        ):
            return unknown("target_life_unconfirmed")
        if type(unit.get("team")) is not int or unit["team"] != enemy:
            return unknown("target_team_mismatch")
        if not _visible(unit, side):
            return unknown("target_visibility_unconfirmed")
        if not _xy(unit.get("xy")):
            return unknown("missing_target_position")
        points.append(unit["xy"])

    start, finish = points
    offset = math.dist(finish, dest)
    if not math.isfinite(offset):
        return unknown("invalid_target_geometry")
    result["position_error"] = offset
    if offset != 0:
        return unknown("target_position_mismatch")

    # Fix the source at its launch coordinates. Hero travel must not be attributed
    # to the creep. Unchanged radius does not imply a stationary target.
    elapsed = last["raw"] - first["raw"]
    speed = (measured - math.dist(source, start)) * TICK_RATE / elapsed
    if not math.isfinite(speed):
        return unknown("invalid_target_geometry")
    direction = "approaching" if speed < 0 else "receding" if speed > 0 else "unchanged"
    return {**result, "direction": direction, "radial_speed": speed, "elapsed_ticks": elapsed}


def rows(lane, launch_ids):
    """Keep one row per requested local launch ID, in order, including missing history.

    radial_speed is signed world units per second. distance_error is recomputed
    minus recorded launch distance. position_error is the separation between
    the last pre-launch target position and the launch message's target position.
    These compare recorded geometry only. Neither measures the true flight path.
    The caller verifies the development cohort and archive hashes before decoding.
    """
    binding = lane["binding"]
    if (
        lane["schema"] != "carry-lane-evidence/1"
        or binding["split"] != "development"
        or not binding.get("archive_sha256")
        or type(binding["match_id"]) is not int
        or type(lane["identity"]["match_id"]) is not int
        or lane["identity"]["match_id"] != binding["match_id"]
        or not _number(lane["interval_s"])
        or not math.isclose(lane["interval_s"], 1 / TICK_RATE, abs_tol=1e-6)
    ):
        raise ValueError("Expected 002 development lane evidence on the 30 Hz clock")

    ids = list(launch_ids)
    if any(type(i) is not int or i < 0 for i in ids) or len(ids) != len(set(ids)):
        raise ValueError("Invalid or repeated requested launch ID")
    wanted = set(ids)
    launches = {}
    for attack in lane["attacks"]:
        lid = attack.get("launch_id")
        if attack["kind"] != "projectile" or lid not in wanted:
            continue
        if type(lid) is not int or lid in launches:
            raise ValueError("Invalid or repeated projectile launch ID")
        launches[lid] = attack
    if launches.keys() != wanted:
        raise ValueError("Selected launch absent from lane archive")

    packets = lane["packets"]
    index = {}
    for i, packet in enumerate(packets):
        tick = packet["tick"]
        if type(tick) is not int or (i and tick <= packets[i - 1]["tick"]):
            raise ValueError("Missing, repeated or unordered replay tick")
        index[tick] = i
    return [_measure(launches[lid], packets, index) for lid in ids]
