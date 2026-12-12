"""Record ranged hero attack projectiles aimed at lane creeps in complete Source 2 replays."""

import math
from collections import Counter, defaultdict
from pathlib import Path

from dota_items.sources.gem_camp_evidence import _position
from dota_items.sources.gem_capture_v3 import LANE_CREEPS
from dota_items.sources.gem_replay import prepared_demo
from dota_items.sources.review_study_clock import ClockCollector, _index, parser_identity
from dota_items.storage import file_hash


def field(message, name):
    if name in message.DESCRIPTOR.fields_by_name and message.HasField(name):
        return getattr(message, name)
    return None


def xy(entity):
    x, y = (_position(entity, axis) for axis in ("x", "y"))
    if x is None or y is None:
        return None
    return [x - 16384, y - 16384]


def entity_ref(entity):
    return f"{entity.get_index()}-{entity.get_serial()}"


class Tracker:
    def __init__(self):
        self.pending = {}
        self.shots = []
        self.rejections = Counter()
        self.damage = defaultdict(list)

    def retire(self, handle, tick, reason):
        shot = self.pending.pop(handle, None)
        if shot is None:
            return
        if reason == "destroy":
            shot["destroy_tick"] = tick
        shot["status"] = reason

    def launch(self, parser, msg):
        tick = parser.tick
        handle = field(msg, "handle")
        # A known handle becomes a different generation even when the replacement is a spell.
        self.retire(handle, tick, "handle_reuse")
        if field(msg, "is_attack") is not True:
            return "not_an_attack"
        entities = parser.entity_manager
        if entities is None:
            return "unresolved_entities"
        handles = (field(msg, "source"), field(msg, "target"))
        source, target = [entities.find_by_handle(h) if h is not None else None for h in handles]
        if source is None or target is None or not source.active or not target.active:
            return "unresolved_entities"
        if not source.get_class_name().startswith("CDOTA_Unit_Hero_"):
            return "nonhero_source"
        if target.get_class_name() not in LANE_CREEPS:
            return "not_lane_creep"
        if source.get("m_iAttackCapabilities") != 2:
            return "unconfirmed_ranged_form"
        a, b = xy(source), xy(target)
        speed = field(msg, "move_speed")
        distance = math.dist(a, b) if a is not None and b is not None else None
        shot = {
            "shot_id": len(self.shots),
            "source_id": entity_ref(source),
            "target_id": entity_ref(target),
            "source_class": source.get_class_name(),
            "target_class": target.get_class_name(),
            "source_xy": a,
            "target_xy": b,
            "source_team": source.get("m_iTeamNum"),
            "target_team": target.get("m_iTeamNum"),
            "handle": handle,
            "launch_tick": tick,
            "wire_launch_tick": field(msg, "launch_tick"),
            "distance": distance,
            "speed": speed,
            "predicted_elapsed_s": distance / speed
            if distance is not None and speed and speed > 0
            else None,
            "destroy_tick": None,
            "damage_event_tick": None,
            "damage_elapsed_s": None,
            "status": "missing_handle" if handle is None else "no_observed_destroy",
        }
        self.shots.append(shot)
        if handle is not None:
            self.pending[handle] = shot
        return "candidate"


def observations(archive, scratch, match_id):
    from gem.parser import ReplayParser
    from gem.proto import dota_usermessages_pb2 as dota
    from gem.proto import netmessages_pb2 as net

    tracker = Tracker()
    kinds = {
        dota.DOTA_UM_TE_Projectile: dota.CDOTAUserMsg_TE_Projectile,
        dota.DOTA_UM_TE_ProjectileLoc: dota.CDOTAUserMsg_TE_ProjectileLoc,
    }
    tick_intervals = set()
    launch_counts = []

    class Parser(ReplayParser):
        def _on_server_info(self, msg):
            tick_intervals.add(field(msg, "tick_interval"))
            return super()._on_server_info(msg)

        def _dispatch_inner(self, type_id, payload):
            kind, body = type_id, payload
            if kind == net.svc_UserMessage:
                message = net.CSVCMsg_UserMessage.FromString(body)
                kind, body = message.msg_type, message.msg_data
            if kind in kinds:
                reason = tracker.launch(self, kinds[kind].FromString(body))
                launch_counts.append((self.tick, reason))
            elif kind == dota.DOTA_UM_TE_DestroyProjectile:
                message = dota.CDOTAUserMsg_TE_DestroyProjectile.FromString(body)
                tracker.retire(field(message, "handle"), self.tick, "destroy")
            return super()._dispatch_inner(type_id, payload)

    def hurt(event):
        manager = parser.entity_manager
        victim, err = event.get_int32("entindex_killed")
        attacker, err2 = event.get_int32("entindex_attacker")
        if err or err2 or manager is None:
            return
        a, b = manager.find(attacker), manager.find(victim)
        if a is not None and b is not None and b.get_class_name() in LANE_CREEPS:
            tracker.damage[entity_ref(a), entity_ref(b)].append(parser.tick)

    with prepared_demo(archive, scratch) as replay:
        parser = Parser(str(replay))
        clock = ClockCollector(parser)
        parser.on_game_event("entity_hurt", hurt)
        parser.parse()
        identity = parser_identity(parser)
    if identity["match_id"] != match_id:
        raise ValueError("Embedded replay ID differs from requested match")
    if len(tick_intervals) != 1:
        raise ValueError("Inconsistent server tick interval")
    (interval,) = tick_intervals
    if interval is None or not math.isclose(interval, 1 / 30, abs_tol=1e-6):
        raise ValueError("Unverified native clock interval")
    mapping, _, summary = _index(clock.starts, clock.ends, identity)
    start, stop = identity["game_start_tick"], identity["post_game_tick"]
    counts = Counter(r for tick, r in launch_counts if start <= tick < stop)
    shots = [s for s in tracker.shots if start <= s["launch_tick"] < stop]
    if len(shots) != counts["candidate"]:
        raise ValueError("Launch denominator mismatch")
    for s in shots:
        finish_shot(
            s,
            mapping,
            stop,
            interval,
            summary["game_start_time_s"],
            tracker.damage[s["source_id"], s["target_id"]],
        )
    return {
        "schema": "projectile-flight-observations/1",
        "match_id": match_id,
        "build": identity["game_build"],
        "archive_sha256": file_hash(archive),
        "extractor_sha256": file_hash(Path(__file__)),
        "tick_interval_s": interval,
        "clock": "pause-adjusted network tick at message reception, 30 Hz",
        "population": "in-game ranged-form hero unit ordinary tracking shots to lane/siege creeps",
        "outcome": "Explicit handle destroy; entity damage messages carry no projectile handle.",
        "coverage": {
            "launches": sum(counts.values()),
            "launch_classes": dict(counts),
            "eligible_launches": len(shots),
            "statuses": dict(Counter(s["status"] for s in shots)),
        },
        "shots": shots,
    }


def finish_shot(shot, mapping, post_game_tick, interval, start_s, damage_ticks):
    launch, end = shot["launch_tick"], shot["destroy_tick"]
    shot["launch_game_s"] = mapping[launch][2] * interval - start_s if launch in mapping else None
    shot["destroy_elapsed_s"] = None
    if end is None:
        return
    if end >= post_game_tick:
        shot["status"] = "postgame_endpoint"
    elif launch not in mapping or end not in mapping:
        shot["status"] = "missing_endpoint_clock"
    else:
        ticks = mapping[end][2] - mapping[launch][2]
        if ticks < 0:
            raise ValueError("Nonmonotonic projectile clock")
        shot["destroy_elapsed_s"] = ticks * interval
        shot["status"] = "paired_destroy" if ticks else "zero_elapsed"
        # An entity event in the closing packet is additional observational support only.
        if end in damage_ticks:
            shot["damage_event_tick"] = end
            shot["damage_elapsed_s"] = shot["destroy_elapsed_s"]
