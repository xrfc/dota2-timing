"""Authenticated, team-visible observations for the first ten minutes of development replays."""

import math
from bisect import bisect_right
from copy import deepcopy
from functools import lru_cache
from itertools import islice
from pathlib import Path

from dota_items.contracts.review_study import LIMITS, PATCH, partition_for
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.review_study_projection import (
    CAPTURE_SCHEMA,
    COORDINATES,
    LANE_CLASSES,
    world_position,
)
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.sources.review_study_clock import (
    pass_receipt,
    validate_clock,
    validate_event_clocks,
)
from dota_items.workflow.review_study_processing import _frames

ROOT = Path(__file__).resolve().parents[3]
STUDY = ROOT / "data/review-study-742a-20261202"
CLOSEOUT = {
    "path": "docs/acceptance/review-study-development-20261203.json",
    "sha256": "002fb5ff31b062be2a2f33a9411948b0f0537e41a656534ac1841b2ea8b50e03",
}
RECEIPT = "data/review-study-742a-20261202/reports/development-models-v2-001/study-receipt.json"
SIDES = {2: "radiant", 3: "dire"}
NEUTRAL_CLASS = "CDOTA_BaseNPC_Creep_Neutral"
SLOTS = {*range(5), *range(128, 133)}
STOP = 600


def _read(ref, base, *, limit=64 * 1024**2):
    return parse_source_json(read_source_bytes(verified_reference(ref, base), max_bytes=limit))


@lru_cache(maxsize=1)
def _cohort():
    receipt_ref = _read(CLOSEOUT, ROOT)["report"]["study_receipt"]
    if receipt_ref["path"] != RECEIPT:
        raise ValueError("Unexpected original development receipt")
    receipt = _read(receipt_ref, ROOT)
    bindings = {row["match_id"]: row for row in receipt["prepared"]}
    count = LIMITS["development_matches"]
    if not (
        receipt["schema"] == "review-study-app-export/1"
        and receipt["sample_partition"] == "development"
        and receipt["evaluation_state"] == "sealed"
        and receipt["evaluation_receipt"] is None
        and len(bindings) == len(receipt["prepared"]) == receipt["matches"] == count
        and len(receipt["sample_matches"]) == count
        and set(bindings) == set(receipt["sample_matches"])
        and all(
            row["partition"] == partition_for(mid) == "development" and row["build"] == 6999
            for mid, row in bindings.items()
        )
    ):
        raise ValueError("Whole-wave review requires the original 140 development matches")
    return bindings, receipt["protocol_sha256"]


def load_development_sources():
    """Return fresh copies of the positively registered development bindings only."""
    bindings, _ = _cohort()
    return [deepcopy(bindings[mid]) for mid in sorted(bindings)]


def _registered(binding):
    mid = binding["match_id"]
    bindings, protocol = _cohort()
    if bindings.get(mid) != binding:
        raise ValueError("Unregistered development replay or changed source identity")
    base = STUDY / "prepared" / str(mid)
    manifest = _read(binding["parsed"], base)
    if not (
        manifest["schema"] == "review-study-preparation/1"
        and manifest["match_id"] == mid
        and manifest["protocol_sha256"] == protocol
        and manifest["patch"] == PATCH
        and manifest["build"] == 6999
        and manifest["partition"] == "development"
        and all(manifest[k] == binding[k] for k in ("capture", "demo", "prepared", "metadata"))
    ):
        raise ValueError("Preparation disagrees with its registered development replay")
    return base, manifest


def _clock_evidence(base, manifest):
    capture = _read(manifest["capture"], base, limit=256 * 1024**2)
    parser, clock = capture["parser_evidence"], capture["clock"]
    if not (
        capture["schema"] == CAPTURE_SCHEMA
        and capture["match_id"] == parser["match_id"] == manifest["match_id"]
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
        raise ValueError("Capture identity, sample order or native clock mismatch")
    mapping, selected = validate_clock(clock)
    validate_event_clocks(capture["events"], clock, mapping)
    selected = [s for s in selected if 0 <= s[0] < STOP]
    if not selected or selected[-1][0] != STOP - 1:
        raise ValueError("Opening samples do not cover the ten-minute window")
    roster = {r["hero"]: (r["team"], r["player_slot"]) for r in capture["roster"]}
    players = manifest["identity_check"]["players"]
    if not (
        len(roster) == len(capture["roster"]) == len(players) == 10
        and {r["player_slot"] for r in players} == SLOTS
        and all(
            roster.get(p["npc_name"]) == (2 if p["player_slot"] < 5 else 3, p["player_slot"])
            for p in players
        )
    ):
        raise ValueError("Native roster disagrees with registered slots")
    return selected, roster, _closed_events(selected, capture["events"], roster)


def _number(v):
    return type(v) in (int, float) and math.isfinite(v)


def _real_actor(event, who, roster):
    name = event[who + "_name"]
    if (
        not isinstance(name, str)
        or not name
        or event.get(who + "_is_illusion_present") is not True
        or event.get(who + "_is_illusion") is not False
    ):
        return False
    if event.get(who + "_is_hero_present") is not True:
        return False
    if event[who + "_is_hero"] is True:
        return name in roster and roster[name][0] == event.get(who + "_team")
    return (
        event[who + "_is_hero"] is False
        and name not in roster
        and event.get(who + "_team") in (2, 3, 4)
    )


def _closed_events(selected, native, roster):
    # Entity updates happen after the frame tick. An event at that very tick
    # first belongs to the *next* frame. No event is put on its left endpoint.
    ticks = [row[1] for row in selected]
    result = {side: [[] for _ in ticks] for side in SIDES}
    for e in native:
        if (
            e["log_type"] != "DAMAGE"
            or not ticks[0] <= e["tick"] < ticks[-1]
            or not _number(e.get("value"))
            or e["value"] <= 0
            or not all(_real_actor(e, who, roster) for who in ("attacker", "target"))
        ):
            continue
        interval = bisect_right(ticks, e["tick"])
        record = {k: e[k] for k in ("tick", "t", "attacker_team", "target_team", "value")}
        record.update(attacker=e["attacker_name"], target=e["target_name"])
        for side, label in SIDES.items():
            if e.get("visible_" + label) is True:
                result[side][interval].append(record)
    return result


def _visible(row, side):
    state = row.get("visibility", {}).get(SIDES[side])
    return state if state in ("visible", "hidden") else "unknown"


def _point(row):
    if row.get("life_state") != 0 or not _number(row.get("health")) or row["health"] <= 0:
        return None
    xy = world_position(row)
    if xy is None:
        return None
    max_hp = row.get("max_health")
    return {
        "team": row["team"],
        "x": xy[0],
        "y": xy[1],
        "hp": row["health"],
        "max_hp": max_hp if _number(max_hp) and max_hp > 0 else None,
    }


def _unit(row):
    kind, team = row["class_name"], row["team"]
    if not ((kind in LANE_CLASSES and team in SIDES) or (kind == NEUTRAL_CLASS and team == 4)):
        return None
    p = _point(row)
    if p is None:
        return None
    index, serial = row["entity_index"], row["entity_serial"]
    if not all(type(v) is int and v >= 0 for v in (index, serial)):
        raise ValueError("Visible creep lacks a native entity identity")
    name = row.get("unit_name")
    name = name if isinstance(name, str) and name else None
    if kind == NEUTRAL_CLASS:
        kind = "neutral"
    elif kind == "CDOTA_BaseNPC_Creep_Siege":
        kind = "siege"
    else:
        suffix = (name or "").rsplit("_", 1)[-1]
        kind = suffix if suffix in ("melee", "ranged", "flagbearer") else "lane"
    return {**p, "id": f"{index}-{serial}", "name": name, "kind": kind}


def _frame_views(frame, roster, sightings, events):
    t = frame["t"]
    views = {
        s: {
            "t": t,
            "tick": frame["tick"],
            "heroes": [],
            "creeps": [],
            "neutrals": [],
            "events": events[s],
        }
        for s in SIDES
    }
    hero_rows = {}
    for r in frame["heroes"]:
        hero = r["hero"]
        if hero in hero_rows or roster.get(hero) != (r["team"], r["player_slot"]):
            raise ValueError("Sample hero differs from native roster")
        hero_rows[hero] = r
    for s in SIDES:
        contacts = []
        for hero, (team, _) in roster.items():
            row = hero_rows.get(hero, {})
            status = _visible(row, s)
            if status == "visible" and (p := _point(row)) is not None:
                lh = row.get("counters", {}).get("last_hits")
                views[s]["heroes"].append(
                    {
                        **p,
                        "id": hero,
                        "lh": lh if team == s and type(lh) is int and lh >= 0 else None,
                    }
                )
                if team != s:
                    sightings[s][hero] = {"t": t, "x": p["x"], "y": p["y"]}
            if team != s:
                contacts.append({"id": hero, "status": status, "last": sightings[s].get(hero)})
        views[s]["enemies"] = contacts
    seen = set()
    for row in frame["units"]:
        observers = [side for side in SIDES if _visible(row, side) == "visible"]
        if not observers or (point := _unit(row)) is None:
            continue
        if point["id"] in seen:
            raise ValueError("Repeated native creep identity in the same frame")
        seen.add(point["id"])
        group = "neutrals" if point["kind"] == "neutral" else "creeps"
        for side in observers:
            views[side][group].append(point)
    return views


def read_match(binding, *, followup=False):
    """Read the same cutoff-safe observation contract for both freeze and subsequent grading.

    Both passes include only visible damage *received before* each frame tick.
    Names in the combat log do not identify a specific lane or neutral entity.
    A missing or hidden entity supplies no position, and an empty event list
    only means that no qualifying callback was recorded in the interval.
    """
    if type(followup) is not bool:
        raise ValueError("Expected a boolean follow-up phase")
    base, manifest = _registered(binding)
    selected, roster, events = _clock_evidence(base, manifest)
    path = verified_reference(manifest["frames"], base)
    sightings = {2: {}, 3: {}}
    views = {2: [], 3: []}
    for i, (sample, frame) in enumerate(
        zip(selected, islice(_frames(path), len(selected)), strict=True)
    ):
        if (
            list(sample) != [frame[k] for k in ("t", "tick", "net_tick")]
            or frame["status"] != "observed"
        ):
            raise ValueError(
                "Opening sample differs from its registered clock or observation status"
            )
        projected = _frame_views(frame, roster, sightings, {s: events[s][i] for s in SIDES})
        for s in SIDES:
            views[s].append(projected[s])
    return views, {
        "match_id": binding["match_id"],
        "manifest_sha256": binding["parsed"]["sha256"],
        "frames_sha256": manifest["frames"]["sha256"],
        "capture_sha256": manifest["capture"]["sha256"],
        "protocol_sha256": manifest["protocol_sha256"],
        "first_second": selected[0][0],
        "last_second": selected[-1][0],
        "opening_frames": len(selected),
    }
