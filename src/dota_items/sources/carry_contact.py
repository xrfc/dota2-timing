"""Capture packet observations for independent attack damage attribution.

An outgoing overhead value names a player's controller. A blood effect names an
entity. A combat damage entry names unit types, amount and resulting health.
None of those messages carries the ordinary projectile's handle.
"""

import math
import tempfile
from collections import Counter
from pathlib import Path

from dota_items.storage import file_hash

from .carry_attacks import AttackTracker, _unit
from .carry_credit import CreditTracker
from .carry_heroes import HeroTracker
from .carry_lane import Creeps
from .gem_camp_evidence import _entity_name, _table_name, verify_compatibility
from .gem_replay import prepared_demo
from .projectile_flights import entity_ref, field
from .review_study_clock import ClockCollector, _index, _raw_time, parser_identity

SCHEMA = "carry-native-contact/1"


class NativeContact:
    """Receive unwrapped messages, then stamp only packets with a known unpaused clock."""

    def __init__(self, parser):
        from gem.proto import dota_usermessages_pb2 as d
        from gem.proto.dota_shared_enums_pb2 import CMsgDOTACombatLogEntry

        self.parser = parser
        self.rows = []
        self.pending = []
        self.counts = Counter()
        self.decoders = {}
        for name in (
            "TE_Projectile",
            "TE_ProjectileLoc",
            "TE_DestroyProjectile",
            "DodgeTrackingProjectiles",
            "OverheadEvent",
            "TE_DotaBloodImpact",
            "UnitEvent",
            "CombatLogDataHLTV",
            "CombatLogData",
            "CombatLogBulkData",
        ):
            if name == "CombatLogDataHLTV":
                decoder = CMsgDOTACombatLogEntry
            elif name in ("CombatLogData", "CombatLogBulkData"):
                decoder = d.CDOTAUserMsg_CombatLogBulkData
            else:
                decoder = getattr(d, "CDOTAUserMsg_" + name)
            self.decoders[getattr(d, "DOTA_UM_" + name)] = (name, decoder)

    def add(self, kind, **data):
        row = {
            "kind": kind,
            "event_id": len(self.rows),
            "tick": self.parser.tick,
            "raw": None,
            "attack_record_id": None,
            "projectile_handle": None,
            **data,
        }
        self.rows.append(row)
        self.pending.append(row)

    def describe(self, ref, prefix, *, index):
        m = self.parser.entity_manager
        unit = _unit(m, ref, index=index) if m is not None else None
        name = None
        if unit is not None:
            tables = self.parser.string_tables
            name = _table_name(
                unit, "m_iUnitNameStringTableIndex", tables.get_by_name("UnitNames"), "UnitNames"
            )["value"]
            if name is None:
                name = _entity_name(unit, tables.get_by_name("EntityNames"))[0]
        return unit, {
            prefix + "_id": entity_ref(unit) if unit is not None else None,
            prefix + "_team": unit.get("m_iTeamNum") if unit is not None else None,
            prefix + "_class": unit.get_class_name() if unit is not None else None,
            prefix + "_name": name,
        }

    def combat(self, msg, encoding):
        if field(msg, "type") != 0:
            return
        table = self.parser.string_tables.get_by_name("CombatLogNames")
        row = {}
        for source_key, dest_key in (
            ("attacker_name", "source_name"),
            ("target_name", "target_name"),
            ("target_source_name", "target_source_name"),
            ("damage_source_name", "damage_source_name"),
            ("inflictor_name", "inflictor_name"),
        ):
            idx = field(msg, source_key)
            entry = table.items.get(idx) if table is not None and idx is not None else None
            name = entry[0] if isinstance(entry, tuple) and entry else entry
            row[dest_key + "_index"] = idx
            row[dest_key] = name if isinstance(name, str) and name else None
        for key in (
            "attacker_team",
            "target_team",
            "damage_type",
            "damage_category",
            "health",
            "spell_generated_attack",
            "is_visible_radiant",
            "is_visible_dire",
        ):
            row[key] = field(msg, key)
        for unit in ("attacker", "target"):
            for label in ("hero", "illusion"):
                row[f"{unit}_is_{label}"] = field(msg, f"is_{unit}_{label}")
        self.add(
            "combat_damage",
            encoding=encoding,
            has_inflictor=msg.HasField("inflictor_name"),
            wire_s=field(msg, "timestamp"),
            wire_raw_s=field(msg, "timestamp_raw"),
            amount=field(msg, "value"),
            **row,
        )

    def message(self, kind, body, launch_id=None):
        definition = self.decoders.get(kind)
        if definition is None:
            return
        name, decoder = definition
        self.counts[name] += 1
        msg = decoder.FromString(body)
        if name == "CombatLogDataHLTV":
            self.combat(msg, name)
        elif name in ("CombatLogData", "CombatLogBulkData"):
            for entry in msg.combat_entries:
                self.combat(entry, name)
        elif name in ("TE_Projectile", "TE_ProjectileLoc"):
            self.add(
                "native_launch",
                wire_kind=name,
                launch_id=launch_id,
                projectile_handle=field(msg, "handle"),
                is_attack=field(msg, "is_attack"),
                wire_launch_tick=field(msg, "launch_tick"),
                source_handle=field(msg, "source"),
                target_handle=field(msg, "target"),
                ability_handle=field(msg, "ability"),
                particle_system_handle=field(msg, "particle_system_handle"),
                target_projectile_handle=field(msg, "target_projectile_handle"),
            )
        elif name == "TE_DestroyProjectile":
            self.add("projectile_end", projectile_handle=field(msg, "handle"))
        elif name == "DodgeTrackingProjectiles":
            index = field(msg, "entindex")
            _, target = self.describe(index, "target", index=True)
            self.add(
                "projectile_dodge",
                target_index=index,
                attacks_only=field(msg, "attacks_only"),
                **target,
            )
        elif name == "OverheadEvent":
            src = field(msg, "source_player_entindex")
            target_index = field(msg, "target_entindex")
            _, target = self.describe(target_index, "target", index=True)
            controller, source = self.describe(src, "source_controller", index=True)
            assigned = (
                controller.get("m_hAssignedHero")
                if controller is not None and controller.get_class_name() == "CDOTAPlayerController"
                else None
            )
            hero, assigned_row = self.describe(assigned, "controller_hero", index=False)
            if hero is not None and (
                not hero.get_class_name().startswith("CDOTA_Unit_Hero_")
                or hero.get("m_iTeamNum") != controller.get("m_iTeamNum")
            ):
                _, assigned_row = self.describe(None, "controller_hero", index=False)
            self.add(
                "overhead",
                alert_type=field(msg, "message_type"),
                amount=field(msg, "value"),
                source_player_entindex=src,
                target_entindex=target_index,
                target_player_entindex=field(msg, "target_player_entindex"),
                **source,
                **assigned_row,
                **target,
            )
        elif name == "TE_DotaBloodImpact":
            ref = field(msg, "entity")
            _, target = self.describe(ref, "target", index=False)
            self.add("blood_impact", target_handle=ref, scale=field(msg, "scale"), **target)
        elif name == "UnitEvent" and msg.HasField("blood_impact"):
            ref = field(msg, "entity_index")
            _, target = self.describe(ref, "target", index=True)
            self.add(
                "unit_blood_impact",
                target_index=ref,
                scale=field(msg.blood_impact, "scale"),
                **target,
            )

    def hurt(self, event):
        """Legacy entity_hurt fields are indices, and have no projectile/attack record ID."""
        if not self.parser.capturing:
            return
        raw = {}
        for key in ("entindex_killed", "entindex_attacker", "entindex_inflictor", "damagebits"):
            value, error = event.get_int32(key)
            raw[key] = None if error else value
        amount, err = event.get_float("damage")
        raw["damage"] = None if err else amount
        _, src = self.describe(raw["entindex_attacker"], "source", index=True)
        _, target = self.describe(raw["entindex_killed"], "target", index=True)
        _, inflictor = self.describe(raw["entindex_inflictor"], "inflictor", index=True)
        self.counts["entity_hurt"] += 1
        self.add("entity_hurt", amount=raw["damage"], fields=raw, **src, **target, **inflictor)

    def sample(self, tick, raw):
        for row in self.pending:
            if row["tick"] == tick and type(raw) is int:
                row["raw"] = raw
        self.pending.clear()

    def finish(self):
        return {"events": self.rows, "counts": dict(self.counts)}


def capture(archive, mid, scratch):
    """Read one demo and return (canonical lane evidence, independent native contact evidence)."""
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
                before = len(attacks.rows)
                attacks.message(kind, body)
                shot = attacks.rows[-1] if len(attacks.rows) > before else None
                launch_id = shot["launch_id"] if shot and shot["kind"] == "projectile" else None
                native.message(kind, body, launch_id)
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
        native.sample(tick, raw)
        heroes.sample(tick, raw)
        packets.append({"tick": tick, "raw": raw, "units": creeps.sample()})

    with tempfile.TemporaryDirectory(dir=scratch) as tmp, prepared_demo(archive, Path(tmp)) as demo:
        parser = Parser(str(demo))
        clock = ClockCollector(parser)
        creeps = Creeps(parser)
        credit = CreditTracker(parser)
        heroes = HeroTracker(parser)
        attacks = AttackTracker(parser)
        native = NativeContact(parser)
        parser.on_game_event("entity_hurt", native.hurt)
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
        lane = {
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

        contact = {
            "schema": SCHEMA,
            "identity": dict(identity),
            "archive_sha256": file_hash(archive),
            "extractor_sha256": file_hash(Path(__file__)),
            "interval_s": interval,
            "start_s": lane["start_s"],
            "compat_sha256": compat,
            **native.finish(),
        }
        return lane, contact
