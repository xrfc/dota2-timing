"""Adapt only the separate carry-timing-002 development captures to the wave study.

The 5 Hz primary hero and lane unit samples are post-update, on the same packet.
The packets have no creep subtypes, neutrals or combat-log events. Empty lists
cannot establish absence and must not be used to assess pulls or attack credit.
"""

import math
from bisect import bisect_right
from hashlib import sha256
from pathlib import Path

from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.storage import inside

ROOT = Path(__file__).resolve().parents[3] / "data/carry-timing-002"
FROZEN_SHA256 = "7f870a652f8e8f14a5898957ae8dd3215529435cf63cdaabfc25e6edffa89cc0"
SIDES = (2, 3)


def _verified(relative, expected):
    raw = read_source_bytes(inside(ROOT, relative))
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Changed pilot development evidence")
    return raw


def _registration():
    manifest = parse_source_json(_verified("experiment/frozen.json", FROZEN_SHA256))
    if len(manifest["development_evidence"]) != 30:
        raise ValueError("Expected the separate 30-match pilot")
    return manifest


def matches() -> list[int]:
    return sorted(map(int, _registration()["development_evidence"]))


def _opening(source):
    """Choose the last aligned observation no later than each decision second.

    No rounding to a later packet or forward filling across a missing sample.
    The pregame hero stream can start before the lane packets. Ignore that part.
    """
    interval = source["interval_s"]
    if not math.isclose(interval, 1 / 30, abs_tol=1e-6):
        raise ValueError("Unexpected pilot server interval")
    # Respect both the capture's 30 Hz clock and the serialized float interval.
    step = max(interval, 1 / 30)
    packets = {}
    previous = (-1, -1)
    for p in source["packets"]:
        tick, raw = p["tick"], p["raw"]
        if tick <= previous[0] or raw < previous[1]:
            raise ValueError("Disordered pilot packet clock")
        packets[tick] = p
        previous = tick, raw
    first = min(packets)
    times, pairs = [], []
    for h in source["heroes"]:
        tick, raw = h["tick"], h["raw"]
        if tick < first:
            continue
        packet = packets.get(tick)
        time = raw * step - source["start_s"]
        if (
            packet is None
            or packet["raw"] != raw
            or not math.isfinite(time)
            or (times and time <= times[-1])
        ):
            raise ValueError("Hero and lane samples disagree on the pilot clock")
        times.append(time)
        pairs.append((h, packet["units"]))
    for t in range(600):
        i = bisect_right(times, t) - 1
        if i >= 0 and t - times[i] <= 6 * step:
            yield t, *pairs[i]


def _positive(v):
    return type(v) in (int, float) and math.isfinite(v) and v > 0


def _point(row, maximum):
    xy = row.get("xy")
    if not (
        row.get("team") in SIDES
        and _positive(row.get("hp"))
        and isinstance(xy, list)
        and len(xy) == 2
        and all(type(v) in (int, float) and math.isfinite(v) for v in xy)
    ):
        return None
    hp = row.get(maximum)
    return {
        "x": xy[0],
        "y": xy[1],
        "team": row["team"],
        "hp": row["hp"],
        "max_hp": hp if _positive(hp) else None,
    }


def _project(source):
    views, seen, deaths = {2: [], 3: []}, {2: {}, 3: {}}, set()
    for t, snapshot, units in _opening(source):
        frames = {
            side: dict(
                t=t, tick=snapshot["tick"], heroes=[], creeps=[], neutrals=[], events=[], enemies=[]
            )
            for side in SIDES
        }
        humans = set()
        for hero in snapshot["heroes"]:
            team, key = hero["team"], hero["hero"]
            if team not in SIDES or hero["human"] is not True:
                continue
            if key in humans:
                raise ValueError("Ambiguous pilot hero identity")
            humans.add(key)
            if hero["alive"] is False and team in hero["visible_to"]:
                deaths.add((t, key))
            for side in SIDES:
                exposed = side in hero["visible_to"]
                if exposed and hero["alive"] is True and (p := _point(hero, "max_hp")):
                    lh = hero["lh"]
                    frames[side]["heroes"].append(
                        dict(
                            p,
                            id=key,
                            lh=lh if side == team and type(lh) is int and lh >= 0 else None,
                        )
                    )
                    if side != team:
                        seen[side][key] = dict(t=t, x=p["x"], y=p["y"])
                if side != team:
                    unknown = side in hero["visibility_unknown_for"]
                    status = "visible" if exposed else "unknown" if unknown else "hidden"
                    frames[side]["enemies"].append(
                        dict(id=key, status=status, last=seen[side].get(key))
                    )
        for key, row in units.items():
            if row["life"] != 0 or not (p := _point(row, "maximum")):
                continue
            for side in SIDES:
                if side in row["visible_to"]:
                    frames[side]["creeps"].append(dict(p, id=key, name=None, kind="lane"))
        for side in SIDES:
            views[side].append(frames[side])
    return views, deaths


def read(mid: int):
    """Verify the allowlist first. Never resolve another partition or enumerate files."""
    manifest = _registration()
    expected = manifest["development_evidence"].get(str(mid))
    if type(mid) is not int or not expected:
        raise ValueError("Expected a registered development pilot match")
    import zstandard

    version = manifest["capture_version"]
    blob = _verified(f"evidence/{version}/development/{mid}.json.zst", expected)
    limit = 256 * 1024**2
    with zstandard.ZstdDecompressor().stream_reader(blob) as stream:
        decoded = stream.read(limit + 1)
    if len(decoded) > limit:
        raise ValueError("Oversized pilot capture")
    source = parse_source_json(decoded)
    del decoded
    identity, binding = source["identity"], source["binding"]
    if (
        source["schema"] != "carry-lane-evidence/1"
        or binding["match_id"] != mid
        or identity["match_id"] != mid
        or binding["split"] != "development"
        or binding["capture_version"] != version
        or binding["protocol_sha256"] != manifest["protocol_sha256"]
        or binding["frozen_model_sha256"] is not None
        or identity["game_build"] == 6999
        or identity["parse_error"] is not None
        or identity["truncated_at_tick"] is not None
    ):
        raise ValueError("Invalid pilot development capture identity")
    views, deaths = _project(source)
    if not views[2] or views[2][-1]["t"] != 599:
        raise ValueError("Incomplete pilot opening")
    evidence = {
        "match_id": mid,
        "build": identity["game_build"],
        "frozen_sha256": FROZEN_SHA256,
        "capture_sha256": expected,
        "capture_version": version,
        "opening_frames": len(views[2]),
        "first_second": views[2][0]["t"],
        "last_second": views[2][-1]["t"],
    }
    return views, evidence, deaths
