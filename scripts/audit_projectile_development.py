"""Cross-check the development split against demo footer roster and combat-state clock."""

import argparse
import hashlib
import json
import math
import re
import tempfile
from pathlib import Path

from gem.binary.stream import DemoStream
from gem.catalog.heroes import hero_meta
from gem.parser import _read_inner_messages
from gem.proto import demo_pb2 as demo
from gem.proto import dota_usermessages_pb2 as dota
from gem.proto import netmessages_pb2 as net
from gem.proto.dota_gcmessages_common_pb2 import CMsgDOTAMatch
from gem.proto.dota_shared_enums_pb2 import CMsgDOTACombatLogEntry

from dota_items.data.awareness_split import is_holdout
from dota_items.data.projectile_flight_calibration import PROTOCOL_SHA
from dota_items.sources.gem_replay import prepared_demo
from dota_items.storage import file_hash
from dota_items.workflow.replay_collection import write_new


def wire_evidence(path):
    """Read packet envelopes only. No entity deltas, trajectory fits or model outputs."""
    footers, server_builds, intervals = [], set(), set()
    gc_details = []
    clocks = {5: set(), 6: set()}
    projectile_markers = {"launch": [], "explicit_destroy": []}

    def state(entry, tick):
        if entry.type == 9 and entry.value in clocks and entry.HasField("timestamp"):
            clocks[entry.value].add((tick, entry.timestamp))

    with DemoStream(str(path)) as stream:
        for tick, typ, payload in stream:
            if typ == demo.DEM_FileInfo:
                footers.append(demo.CDemoFileInfo.FromString(payload))
            if typ in (demo.DEM_Packet, demo.DEM_SignonPacket):
                packet = demo.CDemoPacket.FromString(payload)
            elif typ == demo.DEM_FullPacket:
                packet = demo.CDemoFullPacket.FromString(payload).packet
            else:
                continue
            for kind, data in _read_inner_messages(packet.data):
                if kind == net.svc_ServerInfo:
                    server = net.CSVCMsg_ServerInfo.FromString(data)
                    build = re.search(r"/dota_v(\d+)/", server.game_dir)
                    if build:
                        server_builds.add(int(build[1]))
                    intervals.add(server.tick_interval)
                elif kind == net.svc_UserMessage:
                    user = net.CSVCMsg_UserMessage.FromString(data)
                    kind, data = user.msg_type, user.msg_data
                if kind == dota.DOTA_UM_MatchDetails:
                    gc_details.append(CMsgDOTAMatch.FromString(data))
                if kind in (dota.DOTA_UM_TE_Projectile, dota.DOTA_UM_TE_ProjectileLoc):
                    projectile_markers["launch"].append(tick)
                elif kind == dota.DOTA_UM_TE_DestroyProjectile:
                    projectile_markers["explicit_destroy"].append(tick)
                if kind == dota.DOTA_UM_CombatLogDataHLTV:
                    state(CMsgDOTACombatLogEntry.FromString(data), tick)
                elif kind in (dota.DOTA_UM_CombatLogData, dota.DOTA_UM_CombatLogBulkData):
                    bulk = dota.CDOTAUserMsg_CombatLogBulkData.FromString(data)
                    for entry in bulk.combat_entries:
                        state(entry, tick)
    if len(footers) != 1:
        raise ValueError("Expected one demo footer")
    return (
        footers[0].game_info.dota,
        clocks,
        server_builds,
        intervals,
        projectile_markers,
        gc_details,
    )


def roster_slots(footer, meta):
    # Joining on the account avoids assuming a player ordering within each team.
    # Report only counts and slot numbers; account identifiers remain local.
    by_account = {p.get("account_id"): p for p in meta["players"] if p.get("account_id")}
    valid_slots = set(range(5)) | set(range(128, 133))
    matched = set()
    for row in footer.player_info:
        other = by_account.get(row.steamid - 76561197960265728)
        if other is None:
            continue
        slot = other["player_slot"]
        if (
            slot in valid_slots
            and row.game_team == (2 if slot < 5 else 3)
            and hero_meta(row.hero_name).get("id") == other["hero_id"]
        ):
            matched.add(slot)
    return sorted(matched)


def compare(footer, clocks, builds, intervals, projectile_markers, gc_details, meta):
    checks = {
        "embedded_match_id": footer.match_id == meta["match_id"],
        "winner": footer.game_winner == (2 if meta["radiant_win"] else 3),
        "game_mode": footer.game_mode == meta["game_mode"],
        "league": footer.leagueid == meta["leagueid"],
        "one_observed_build": len(builds) == 1,
        "30_hz_wire_clock": len(intervals) == 1
        and math.isclose(next(iter(intervals)), 1 / 30, abs_tol=1e-6),
    }
    gc_match = None
    if gc_details:
        expected = {(p["player_slot"], p["hero_id"]) for p in meta["players"]}
        gc_match = all(
            record.match_id == meta["match_id"]
            and all(p.HasField("player_slot") and p.HasField("hero_id") for p in record.players)
            and {(p.player_slot, p.hero_id) for p in record.players} == expected
            and len(record.players) == len(expected) == 10
            for record in gc_details
        )
        checks["native_gc_slot_hero_matches"] = gc_match
    slots = roster_slots(footer, meta)
    checks["ten_slot_hero_team_account_matches"] = len(slots) == len(footer.player_info) == 10
    # Retransmitted combat entries can have the same timestamp and later delivery ticks.
    stamps = {k: {stamp for _, stamp in values} for k, values in clocks.items()}
    duration = None
    if all(len(v) == 1 for v in stamps.values()):
        start, end = (next(iter(stamps[k])) for k in (5, 6))
        if end > start:
            duration = math.floor(end + 0.5) - math.floor(start + 0.5)
    delta = None if duration is None else duration - meta["duration"]
    checks["end_within_existing_2s_tolerance"] = delta is not None and abs(delta) <= 2
    packet_counts = None
    if duration is not None:
        start_tick, end_tick = (min(t for t, _ in clocks[k]) for k in (5, 6))
        packet_counts = {
            key: sum(start_tick <= t < end_tick for t in ticks)
            for key, ticks in projectile_markers.items()
        }
    return {
        "wire_projectile_envelopes_in_game": packet_counts,
        "native_gc_slot_hero_matches": gc_match,
        "footer_roster_method": "team, hero and account join to OpenDota slots",
        "match_id": meta["match_id"],
        "status": "passed" if all(checks.values()) else "review",
        "checks": checks,
        "matched_slots": slots,
        "builds": sorted(builds),
        "wire_tick_intervals_s": sorted(intervals),
        "combat_state_markers": {str(k): sorted(v) for k, v in clocks.items()},
        "combat_duration_s": duration,
        "metadata_duration_s": meta["duration"],
        "difference_s": delta,
    }


def audit(root, mid, scratch):
    archive = root / "demos" / f"{mid}.dem.bz2"
    if not archive.exists():
        return {"match_id": mid, "status": "archive_unavailable"}
    meta_path = root / "metadata" / f"{mid}.json"
    receipt = json.loads((root / "downloads" / f"{mid}.json").read_bytes())
    digest = file_hash(archive)
    if receipt["sha256"] != digest or receipt["metadata_sha256"] != file_hash(meta_path):
        raise ValueError("Inputs differ from the download receipt")
    meta = json.loads(meta_path.read_bytes())
    if receipt["match_id"] != mid or meta["match_id"] != mid:
        raise ValueError("Input identity differs from plan")
    with prepared_demo(archive, scratch) as path:
        evidence = wire_evidence(path)
    return {
        **compare(*evidence, meta),
        "archive_sha256": digest,
        "metadata_sha256": receipt["metadata_sha256"],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    protocol_path = root / "configs/replay/projectile-flight-calibration-v1.json"
    protocol_bytes = protocol_path.read_bytes()
    if hashlib.sha256(protocol_bytes).hexdigest() != PROTOCOL_SHA:
        raise ValueError("Frozen projectile calibration protocol mismatch")
    plan_bytes = (args.root / "plan.json").read_bytes()
    plan_sha = hashlib.sha256(plan_bytes).hexdigest()
    if plan_sha != json.loads(protocol_bytes)["plan_sha256"]:
        raise ValueError("Development plan checksum differs from frozen protocol")
    plan = json.loads(plan_bytes)
    ids = [row["match_id"] for row in plan["matches"] if row["split"] == "development"]
    if not ids or len(set(ids)) != len(ids) or any(is_holdout(mid) for mid in ids):
        raise ValueError("Expected unique nonreserved development IDs")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as workspace:
        rows = [audit(args.root, mid, Path(workspace)) for mid in ids]
    result = {
        "schema": "projectile-development-identity/1",
        "protocol_sha256": PROTOCOL_SHA,
        "plan_sha256": plan_sha,
        "scope": "development only; game-state clock, demo roster and metadata; no impact labels",
        "matches": rows,
    }
    write_new(args.output, result)
    print([(row["match_id"], row["status"], row.get("difference_s")) for row in rows])
    return 2 if any(r["status"] == "review" for r in rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
