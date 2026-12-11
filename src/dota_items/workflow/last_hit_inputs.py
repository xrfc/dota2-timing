"""Team-visible frames and native attack evidence for opening lane last-hit review."""

import math
from bisect import bisect_right
from copy import deepcopy
from functools import lru_cache
from pathlib import Path

from dota_items.contracts.review_study import LIMITS, PATCH, partition_for
from dota_items.data.resource_identity import kv_scalar
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.review_study_projection import (
    CAPTURE_SCHEMA,
    COORDINATES,
    LANE_CLASSES,
    world_position,
)
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.sources.gem_camp_evidence import verify_compatibility
from dota_items.sources.gem_replay import prepared_demo
from dota_items.sources.review_study_capture import _runtime
from dota_items.sources.review_study_clock import (
    pass_receipt,
    validate_clock,
    validate_event_clocks,
)
from dota_items.sources.review_study_decoder import decoder_evidence
from dota_items.storage import file_hash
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
ITEMS = ROOT / "knowledge/game-files/snapshots/2026-12-01-items"
ITEMS_MANIFEST = {
    "path": "manifest.json",
    "sha256": "0f7ca3e43d23eef4dbdd3d4abf95de71038e87bbab890fa4eb7c455fdd5d626b",
}
QUELL_ITEMS = {
    "item_quelling_blade": ("damage_bonus", "damage_bonus_ranged"),
    "item_bfury": ("quelling_bonus", "quelling_bonus_ranged"),
}
ATTACK_FIELDS = {
    "attack_range": "m_iAttackRange",
    "damage_min": "m_iDamageMin",
    "damage_max": "m_iDamageMax",
    "damage_bonus": "m_iDamageBonus",
    "attack_capability": "m_iAttackCapabilities",
    "level": "m_iCurrentLevel",
    "last_attack_time": "m_flLastAttackTime",
}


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
        raise ValueError("Last-hit review requires the original 140 development matches")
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
    return (
        selected,
        roster,
        _closed_events(selected, capture["events"], roster),
        clock["replay_sha256"],
        capture["decoder_evidence"],
    )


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
        record.update(
            attacker=e["attacker_name"], target=e["target_name"], inflictor=e.get("inflictor_name")
        )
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


@lru_cache(maxsize=1)
def _quell_values():
    manifest = _read(ITEMS_MANIFEST, ITEMS)
    name = "sources/scripts/npc/items.txt"
    file = next(f for f in manifest["records"] if f["file"] == name)
    path = verified_reference({"path": name, "sha256": file["sha256"]}, ITEMS)
    text = read_source_bytes(path).decode("utf-8")
    return {
        item: {
            cap: int(kv_scalar(text, ("DOTAAbilities", item, "AbilityValues", field)))
            for cap, field in enumerate(fields, 1)
        }
        for item, fields in QUELL_ITEMS.items()
    }


def _quell(row, attack_capability):
    """Only resolved active main inventory slots can establish item-specific Quell."""
    items, handles = row["items"], row["equipment_handles"]["items"]
    active = set()
    incomplete = False
    for i in range(6):
        slot = str(i)
        if handles.get(slot) == row["empty_handle"]:
            continue
        name = items.get(slot, {}).get("name")
        if handles.get(slot) is None or not name:
            incomplete = True
        elif name in QUELL_ITEMS:
            active.add(name)
    # Unknown slots could contain a different Quell source. Stacking two
    # different sources is deliberately outside this reference calculation.
    if incomplete or len(active) > 1:
        return {"quelling": True if active else None, "cleave_quell_bonus": None}
    amount = _quell_values()[next(iter(active))].get(attack_capability) if active else 0
    return {"quelling": bool(active), "cleave_quell_bonus": amount}


def _entity(row, manager):
    entity = manager.find(row["entity_index"])
    if not (
        entity
        and entity.active
        and entity.get_serial() == row["entity_serial"]
        and entity.get_class_name() == row["class_name"]
        and entity.get("m_iHealth") == row["health"]
        and entity.get("m_iTeamNum") == row["team"]
    ):
        raise ValueError("Raw replay entity identity or health differs from its registered frame")
    return entity


def _attack(row, manager):
    entity = _entity(row, manager)
    native = {key: entity.get(field) for key, field in ATTACK_FIELDS.items()}
    # m_iDamageMin/Max already include current primary attributes (white
    # damage). Missing native fields stay unknown. Do not add attributes again.
    return {**native, **_quell(row, native["attack_capability"])}


def _frame_views(frame, roster, sightings, events, manager):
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
                        **(_attack(row, manager) if team == s else {}),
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
        if group == "creeps":
            point["armor"] = _entity(row, manager).get("m_flPhysicalArmorValue")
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
    selected, roster, events, raw_sha, decoder = _clock_evidence(base, manifest)
    archive = verified_reference(manifest["demo"], STUDY / "downloads")
    path = verified_reference(manifest["frames"], base)
    parser_type, runtime = _runtime()
    compatibility = verify_compatibility(runtime)
    if compatibility != manifest["compat_manifest_sha256"]:
        raise ValueError("Unexpected Gem compatibility profile")
    scratch = ROOT / "reports/last-hit-window-20261211/native-scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    views = {2: [], 3: []}
    sightings = {2: {}, 3: {}}
    ticks = {tick: (i, t, net) for i, (t, tick, net) in enumerate(selected)}
    frames = _frames(path)
    with prepared_demo(archive, scratch) as raw:
        if file_hash(raw) != raw_sha:
            raise ValueError("Decompressed replay differs from its registered native clock")
        parser = parser_type(str(raw))

        def sample(net_tick):
            # The capture sampled the first callback at each selected outer
            # tick. Repeated callbacks later in that tick can see entity updates.
            selected_sample = ticks.pop(parser.tick, None)
            if selected_sample is None:
                return
            i, t, net = selected_sample
            frame = next(frames)
            if (
                i != len(views[2])
                or net_tick != net
                or frame["status"] != "observed"
                or [t, parser.tick, net] != [frame[k] for k in ("t", "tick", "net_tick")]
            ):
                raise ValueError(
                    "Raw tick-start callback differs from the registered opening frame"
                )
            projected = _frame_views(
                frame, roster, sightings, {s: events[s][i] for s in SIDES}, parser.entity_manager
            )
            for side in SIDES:
                views[side].append(projected[side])

        try:
            parser.on_tick_start(sample)
            parser.stop_after_tick(selected[-1][1])
            parser.parse()
        finally:
            frames.close()
        if not (
            len(views[2]) == len(selected)
            and parser.match_id == manifest["match_id"]
            and decoder_evidence(parser) == decoder
        ):
            raise ValueError(
                f"Raw decoder, match or opening coverage changed for {binding['match_id']} "
                f"({len(views[2])}/{len(selected)} samples)"
            )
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
