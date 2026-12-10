"""Measured build-6999 distance from the decision-second hero to static camp centres."""

import gzip
import hashlib
import io
import json
import math
import re
from collections import defaultdict
from pathlib import Path

from dota_items.data.review_study_projection import world_position
from dota_items.data.source_io import parse_source_json, read_source_bytes

REFERENCE_PATH = (
    Path(__file__).resolve().parents[3] / "data/workshop-map-742-build26825343/mapdata.json"
)
REFERENCE_SHA256 = "6a5b63be1305a7e284b5716ac26fdfdb6c0eeed3362a1668547624632a7c256d"
NATIVE_CENTRES_SHA256 = "826539fd5d91afed51c4b9552a52e5ae645737371a8a2ef11a7a1b4e7bce4793"
SECOND = re.compile(rb'^\s*\{\s*"t"\s*:\s*(\d+)\s*,')


def load_reference_map():
    """The 6989 workshop table establishes the roster, after a 6999 per-match cross-check."""
    raw = read_source_bytes(REFERENCE_PATH)
    if hashlib.sha256(raw).hexdigest() != REFERENCE_SHA256:
        raise ValueError("Workshop mapdata digest differs")
    camps = parse_source_json(raw)["data"]["npc_dota_neutral_spawner"]
    points = frozenset((camp["x"], camp["y"]) for camp in camps)
    if len(points) != 28 or len(camps) != 28:
        raise ValueError("Incomplete reference camp centre table")
    return points


def _native_centres(frame, reference):
    points = []
    for camp in frame["camps"]:
        if (
            camp.get("class_name") != "CDOTA_NeutralSpawner"
            or camp.get("source") != "replay_native_spawner"
            or camp.get("build") != 6999
            or camp.get("tick") != frame["tick"]
        ):
            raise ValueError("Camp geometry has a different build, source or tick")
        point = world_position(camp)
        if point is None:
            raise ValueError("Native camp coordinates missing")
        points.append(tuple(map(float, point)))
    points.sort()
    if len(points) != len(reference) or {(round(x), round(y)) for x, y in points} != reference:
        raise ValueError("Native camp roster differs from the static map")
    return points


def _distance(case, frame, centres):
    key, evidence = case["key"], case["evidence"]
    if (
        evidence["coordinate_space"] != "world"
        or evidence["camps_are_geometry_only"] is not True
        or evidence["t"] != key["t"]
        or key["t"] != frame["t"]
        or evidence["tick"] != frame["tick"]
        or len(case["sequence"]) != 3
        or [h["t"] for h in evidence["history"]] != [key["t"] - 10, key["t"] - 5, key["t"]]
        or len(case["sequence"][-1]) != 7
    ):
        raise ValueError("Decision-second coordinate identity differs")
    own = [row for row in frame["heroes"] if row["hero"] == key["hero"]]
    if len(own) > 1:
        raise ValueError("Multiple decision-frame heroes for one key")
    actual = world_position(own[0]) if own else None
    xy = case["sequence"][-1][4:6]
    if any(value is None for value in xy) or actual is None:
        return None
    if not all(type(v) in (int, float) and math.isfinite(v) for v in xy) or tuple(xy) != actual:
        raise ValueError("Projected hero position differs from decision-second native coordinates")
    return min(math.dist(actual, camp) for camp in centres)


def _frame_second(raw):
    # Skip other snapshots without decoding their large unit lists. The frozen
    # producer writes t first; also accept valid JSON in a different field order.
    prefix = SECOND.match(raw)
    return int(prefix[1]) if prefix else json.loads(raw)["t"]


def match_distances(projection, frames_path, reference):
    """Caller authenticates development manifest, projection and compressed frame bytes first.

    Consume frames in second order. Each result is computed immediately at its
    own tick from opening geometry and the contemporaneous position. Stop when
    the last requested second is reached.
    """
    if projection["patch"] != "7.42a" or projection["build"] != 6999:
        raise ValueError("Expected patch 7.42a build 6999")
    cases = defaultdict(list)
    for case in projection["cases"]:
        if case["key"]["match"] != projection["match_id"]:
            raise ValueError("Case belongs to a different match")
        cases[case["key"]["t"]].append(case)
    distances = {}
    with gzip.open(frames_path, "rb") as stream:
        opening = json.loads(next(stream))
        start = opening["t"]
        if type(start) is not int or start < 0 or (cases and start > min(cases)):
            raise ValueError("Opening geometry postdates the decision")
        centres = _native_centres(opening, reference)
        digest = hashlib.sha256(json.dumps(centres, separators=(",", ":")).encode()).hexdigest()
        if digest != NATIVE_CENTRES_SHA256:
            raise ValueError("Build-6999 full-precision native geometry differs")

        def record(frame):
            if _native_centres(frame, reference) != centres:
                raise ValueError("Decision-second static camp geometry differs from opening")
            for case in cases.pop(frame["t"]):
                key = (projection["match_id"], case["key"]["hero"], frame["t"])
                if key in distances:
                    raise ValueError("Duplicate decision key")
                distances[key] = _distance(case, frame, centres)

        if start in cases:
            record(opening)
        if cases:
            for raw in stream:
                if _frame_second(raw) in cases:
                    record(json.loads(raw))
                    if not cases:
                        break
    if cases:
        raise ValueError("Decision second missing from native capture")
    return distances, {
        "reference_mapdata_sha256": REFERENCE_SHA256,
        "native_centres_sha256": digest,
        "opening_second": start,
        "centres": len(centres),
        "checked_cases": len(distances),
        "missing_positions": sum(value is None for value in distances.values()),
    }


def check_prefix(projection, frames_path, reference, distances):
    """Physically remove all frames after the earliest decision, then replay its cases."""
    first = min(case["key"]["t"] for case in projection["cases"])
    selected = [case for case in projection["cases"] if case["key"]["t"] == first]
    with io.BytesIO() as prefix:
        with (
            gzip.open(frames_path, "rb") as source,
            gzip.GzipFile(fileobj=prefix, mode="wb", compresslevel=1, mtime=0) as writer,
        ):
            frames = 0
            for raw in source:
                second = _frame_second(raw)
                if second > first:
                    raise ValueError("Missing decision frame in truncated source")
                writer.write(raw)
                frames += 1
                if second == first:
                    break
            else:
                raise ValueError("Missing decision frame in truncated source")
        prefix.seek(0)
        replay, _ = match_distances({**projection, "cases": selected}, prefix, reference)
    expected = {(projection["match_id"], row["key"]["hero"], first) for row in selected}
    if replay.keys() != expected or not expected <= distances.keys():
        raise ValueError("Truncated replay has different case keys")
    if any(replay[key] != distances[key] for key in expected):
        raise ValueError("Distance changed after truncating the native stream")
    difference = max(
        (abs(replay[key] - distances[key]) for key in expected if replay[key] is not None),
        default=0.0,
    )
    return {
        "checked_cases": len(replay),
        "max_absolute_difference": difference,
        "frames": frames,
        "decision_second": first,
    }
