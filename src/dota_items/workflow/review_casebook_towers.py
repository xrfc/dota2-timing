"""Enemy tier-one geometry and the tower state knowable before the decision tick."""

import math
from pathlib import Path
from tempfile import TemporaryDirectory

from dota_items.contracts.review_study import partition_for
from dota_items.data.map_snapshot import verify_map_snapshot
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.sources.gem_replay import prepared_demo
from dota_items.storage import file_hash
from dota_items.workflow.review_player_map_terrain import MANIFEST_SHA256, SNAPSHOT
from dota_items.workflow.review_player_selection import REPO, REPORT_ROOT

LANES = ("top", "mid", "bot")
SIDES = {2: "goodguys", 3: "badguys"}
TOWERS = {
    f"npc_dota_{side}_tower1_{lane}": (team, lane) for team, side in SIDES.items() for lane in LANES
}


def load_tower_landmarks():
    snapshot = verify_map_snapshot(
        REPO / "data" / SNAPSHOT,
        expected_manifest_sha256=MANIFEST_SHA256,
        expected_patch_series="7.42",
        expected_client_version=6989,
    )
    geometry = {}
    for row in snapshot.read("mapdata.json")["data"]["npc_dota_tower"]:
        key = TOWERS.get("npc_" + row["name"])
        if key is None:
            continue
        if key in geometry or row["team"] != key[0]:
            raise ValueError("Duplicate or conflicting tier-one map landmark")
        geometry[key] = (row["x"], row["y"])
    if set(geometry) != set(TOWERS.values()):
        raise ValueError("Six registered tier-one tower positions required")
    return geometry


def _public_falls(source, raw_sha):
    """Read every public kill/deny chat message, independent of combat-log candidates."""
    from gem.binary.stream import DemoStream
    from gem.parser import _read_inner_messages
    from gem.proto.demo_pb2 import (
        CDemoFullPacket,
        CDemoPacket,
        DEM_FullPacket,
        DEM_Packet,
        DEM_SignonPacket,
    )
    from gem.proto.dota_usermessages_pb2 import (
        CHAT_MESSAGE_TOWER_DENY,
        CHAT_MESSAGE_TOWER_KILL,
        CDOTAUserMsg_ChatEvent,
        DOTA_UM_ChatEvent,
    )

    result = []
    scratch_root = REPO / "reports"
    scratch_root.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch_root) as tmp, prepared_demo(source, Path(tmp)) as path:
        if file_hash(path) != raw_sha:
            raise ValueError("Tower announcement stream differs from the registered native clock")
        with DemoStream(path) as stream:
            for tick, kind, payload in stream:
                if kind in (DEM_Packet, DEM_SignonPacket):
                    packet = CDemoPacket.FromString(payload)
                elif kind == DEM_FullPacket:
                    packet = CDemoFullPacket.FromString(payload).packet
                else:
                    continue
                for wire_id, message in _read_inner_messages(packet.data):
                    if wire_id != DOTA_UM_ChatEvent:
                        continue
                    chat = CDOTAUserMsg_ChatEvent.FromString(message)
                    if chat.type not in (CHAT_MESSAGE_TOWER_KILL, CHAT_MESSAGE_TOWER_DENY):
                        continue
                    if (
                        chat.value not in SIDES
                        or not chat.HasField("value3")
                        or chat.value3 not in (1, 2, 3, 4)
                    ):
                        raise ValueError("Unknown public tower announcement team or tier")
                    if chat.value3 == 1:
                        team = (
                            chat.value if chat.type == CHAT_MESSAGE_TOWER_DENY else 5 - chat.value
                        )
                        result.append((tick, team))
    return result


def _tower_history(events, announcements):
    by_observer = {team: [] for team in SIDES}
    deaths = {}
    for event in events:
        target = TOWERS.get(event["target_name"])
        attacker = TOWERS.get(event["attacker_name"])
        tick, t = event["tick"], event["t"]
        if target and event["log_type"] == "DEATH":
            key = tick, target[0]
            if key in deaths or event["target_team"] != target[0]:
                raise ValueError("Ambiguous native tier-one destruction")
            deaths[key] = event
        value = event["value"]
        if (
            event["log_type"] != "DAMAGE"
            or not (target or attacker)
            or type(value) not in (int, float)
            or not math.isfinite(value)
            or value <= 0
        ):
            continue
        team, lane = target or attacker
        observer = 5 - team
        if event["visible_radiant" if observer == 2 else "visible_dire"] is not True:
            continue
        if target and event["target_team"] == team:
            by_observer[observer].append((tick, t, "contact", lane, ""))
        elif (
            attacker
            and event["attacker_team"] == team
            and event["target_team"] == observer
            and event["target_is_hero_present"] is True
            and event["target_is_hero"] is True
            and event["target_is_illusion_present"] is True
            and event["target_is_illusion"] is False
        ):
            by_observer[observer].append((tick, t, "hit", lane, event["target_name"]))

    if len(announcements) != len(deaths) or set(announcements) != deaths.keys():
        raise ValueError("Public tier-one broadcasts disagree with the registered destruction log")
    for key in announcements:
        tick, team = key
        event = deaths[key]
        observer = 5 - team
        visible = event["visible_radiant" if observer == 2 else "visible_dire"] is True
        # The announcement names the side and tier. Its message does not identify the lane.
        lane = TOWERS[event["target_name"]][1] if visible else None
        by_observer[observer].append((tick, event["t"], "fall", lane, ""))
    return {
        team: sorted(rows, key=lambda r: (r[0], r[2] == "fall"))
        for team, rows in by_observer.items()
    }


def match_tower_events(capture, binding):
    mid = binding["match_id"]
    if (
        partition_for(mid) != "development"
        or binding["partition"] != "development"
        or capture["match_id"] != mid
        or capture["game_build"] != 6999
        or binding["build"] != 6999
    ):
        raise ValueError("Only build-6999 original development replays can supply tower events")
    source = verified_reference(binding["demo"], REPORT_ROOT.parents[1] / "downloads" / str(mid))
    falls = _public_falls(source, capture["clock"]["replay_sha256"])
    return _tower_history(capture["events"], falls)


def tower_context(case, geometry, events_by_observer):
    evidence, key = case["evidence"], case["key"]
    team = evidence["observer_team"]
    moment, tick = evidence["t"], evidence["tick"]
    hero_pos = case["sequence"][-1][4:6]
    wave = [r["pos"] for r in evidence["visible_creeps"]]
    possible = {(None, None, None)}
    contact, hit = {}, {}
    for event_tick, t, kind, lane, hero in events_by_observer[team]:
        if event_tick >= tick:
            break
        if t > moment:
            raise ValueError("Tower event time exceeds the observer's native clock")
        if kind == "hit":
            if hero == key["hero"]:
                hit[lane] = t
        elif kind == "contact":
            contact[lane] = t
            possible = {prior for prior in possible if prior[LANES.index(lane)] is None}
        elif kind == "fall":
            updates = set()
            for prior in possible:
                for i, candidate in enumerate(LANES):
                    if prior[i] is None and (lane is None or lane == candidate):
                        updates.add((*prior[:i], t, *prior[i + 1 :]))
            possible = updates
        if not possible:
            raise ValueError("Tower contact conflicts with observable public destruction history")

    towers = []
    for i, lane in enumerate(LANES):
        position = geometry[5 - team, lane]
        times = {candidate[i] for candidate in possible}
        if times == {None}:
            state, observed_at = "standing", moment
        elif None not in times:
            state, observed_at = "destroyed", next(iter(times)) if len(times) == 1 else None
        else:
            state, observed_at = "unknown", None
        towers.append(
            dict(
                lane=lane,
                x=position[0],
                y=position[1],
                hero_distance=math.dist(position, hero_pos),
                wave_distance=min((math.dist(position, p) for p in wave), default=None),
                state=state,
                state_observed_at=observed_at,
                last_contact_at=contact.get(lane),
                last_hit_hero_at=hit.get(lane),
            )
        )
    return {
        "towers": towers,
        "nearest_lane": min(towers, key=lambda x: x["hero_distance"])["lane"],
        "wave_lane": min(towers, key=lambda x: x["wave_distance"])["lane"] if wave else None,
    }
