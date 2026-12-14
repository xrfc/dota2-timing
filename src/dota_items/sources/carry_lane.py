"""One native replay pass for the opening lane. Unfiltered evidence stays local."""

import math
import tempfile
from pathlib import Path

from .carry_attacks import AttackTracker
from .carry_credit import CreditTracker
from .carry_heroes import HeroTracker
from .gem_camp_evidence import verify_compatibility
from .gem_capture_v3 import LANE_CREEPS
from .gem_replay import prepared_demo
from .projectile_flights import entity_ref, field, xy
from .review_study_clock import ClockCollector, _index, _raw_time, parser_identity


def _sides(teams, index):
    visible = []
    for team, data in teams.items():
        word = data.get(f"m_bNPCVisibleState.{index >> 6:04d}") if data else None
        if word is None:
            continue
        if type(word) is not int or not 0 <= word < 1 << 64:
            raise ValueError("Invalid visibility bitset")
        if word & (1 << (index & 63)):
            visible.append(team)
    return visible


class Creeps:
    def __init__(self, parser):
        self.parser = parser
        self.live = {}
        self.teams = {}
        parser._on_entity_filtered(self.track, class_names=LANE_CREEPS)

    def track(self, entity, op):
        if entity.active:
            self.live[entity.get_index()] = entity
        else:
            self.live.pop(entity.get_index(), None)

    def sample(self):
        manager = self.parser.entity_manager
        for side, name in ((2, "CDOTA_DataRadiant"), (3, "CDOTA_DataDire")):
            data = self.teams.get(side)
            if data is None or not data.active:
                self.teams[side] = manager.find_by_class_name(name)
        result = {}
        for index, entity in self.live.items():
            if not entity.active or manager.find(index) is not entity:
                continue
            hp, life = entity.get("m_iHealth"), entity.get("m_lifeState")
            item = {"hp": hp, "life": life}
            if life == 0 and hp is not None and hp > 0:
                item.update(
                    maximum=entity.get("m_iMaxHealth"),
                    xy=xy(entity),
                    armor=entity.get("m_flPhysicalArmorValue"),
                    team=entity.get("m_iTeamNum"),
                    visible_to=_sides(self.teams, index),
                )
            result[entity_ref(entity)] = item
        return result


def capture(archive, mid, scratch):
    import gem
    from gem.parser import ReplayParser
    from gem.proto import dota_usermessages_pb2 as dota
    from gem.proto import netmessages_pb2 as net

    compat = verify_compatibility(Path(gem.__file__).resolve().parent)
    intervals = set()
    packets = []

    class Parser(ReplayParser):
        capturing = False

        def _on_server_info(self, message):
            intervals.add(field(message, "tick_interval"))
            return super()._on_server_info(message)

        def _dispatch_inner(self, type_id, payload):
            if self.capturing and self.entity_manager is not None:
                kind, body = type_id, payload
                if type_id == net.svc_UserMessage:
                    msg = net.CSVCMsg_UserMessage.FromString(payload)
                    kind, body = msg.msg_type, msg.msg_data
                if kind == dota.DOTA_UM_OverheadEvent:
                    credit.on_overhead(dota.CDOTAUserMsg_OverheadEvent.FromString(body))
                attacks.message(kind, body)
            return super()._dispatch_inner(type_id, payload)

    def end(tick):
        current, network, state = clock.ends[-1]
        if current != tick:
            raise ValueError("Packet clock and entity callbacks disagree")
        if state is None or not state[3]:
            return
        raw = _raw_time(state, network)
        parser.capturing = -1 <= raw / 30 - state[3] <= 605
        if not parser.capturing or (packets and packets[-1]["tick"] == tick):
            return
        credit.sample(tick, raw)
        attacks.sample(tick, raw)
        heroes.sample(tick, raw)
        packets.append({"tick": tick, "raw": raw, "units": creeps.sample()})

    with tempfile.TemporaryDirectory(dir=scratch) as tmp, prepared_demo(archive, Path(tmp)) as demo:
        parser = Parser(str(demo))
        clock = ClockCollector(parser)
        creeps = Creeps(parser)
        credit = CreditTracker(parser)
        heroes = HeroTracker(parser)
        attacks = AttackTracker(parser)
        parser._on_packet_end(end)
        parser.parse()
        identity = parser_identity(parser)
        if identity["match_id"] != mid:
            raise ValueError("Unexpected match in replay")
        if len(intervals) != 1 or None in intervals:
            raise ValueError("Missing or changing server tick interval")
        interval = intervals.pop()
        if not math.isclose(interval, 1 / 30, abs_tol=1e-6):
            raise ValueError("Capture requires a 30 Hz simulation clock")
        mapping, _, summary = _index(clock.starts, clock.ends, identity)
        for packet in packets:
            if mapping[packet["tick"]][2] != packet["raw"]:
                raise ValueError("Native clock diverged during capture")
        first = identity["game_start_tick"]
        last = identity["post_game_tick"]
        return {
            "schema": "carry-lane-evidence/1",
            "identity": identity,
            "compat_sha256": compat,
            "interval_s": interval,
            "start_s": summary["game_start_time_s"],
            "post_game_raw": mapping[last][2],
            "packets": [p for p in packets if first <= p["tick"] < last],
            "heroes": heroes.finish(),
            "attacks": attacks.finish(),
            "credit": credit.finish(),
        }
