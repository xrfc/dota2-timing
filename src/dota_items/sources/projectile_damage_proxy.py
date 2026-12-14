"""Conservative development-only correlation between launches and independently observed damage."""

from collections import Counter, defaultdict

from dota_items.sources.gem_camp_evidence import _entity_name, _table_name
from dota_items.sources.gem_capture_v3 import LANE_CREEPS
from dota_items.sources.gem_replay import prepared_demo
from dota_items.sources.projectile_flights import entity_ref, field
from dota_items.sources.review_study_clock import ClockCollector, _index, parser_identity

# Fixed observation bounds. Pairing never uses a shot's estimated travel time.
MAX_FLIGHT_TICKS = 60
CLOCK_MARGIN_TICKS = 2


def name_for(parser, entity):
    tables = parser.string_tables
    name = _table_name(
        entity, "m_iUnitNameStringTableIndex", tables.get_by_name("UnitNames"), "UnitNames"
    )["value"]
    return name or _entity_name(entity, tables.get_by_name("EntityNames"))[0]


def capture_proxy(archive, scratch, match_id):
    from gem.parser import ReplayParser
    from gem.proto import dota_usermessages_pb2 as dota
    from gem.proto import netmessages_pb2 as net

    alerts, combat, queued = [], defaultdict(list), []
    counts = Counter()

    class Parser(ReplayParser):
        def _dispatch_inner(self, type_id, payload):
            kind, body = type_id, payload
            if kind == net.svc_UserMessage:
                wrapper = net.CSVCMsg_UserMessage.FromString(body)
                kind, body = wrapper.msg_type, wrapper.msg_data
            if kind == dota.DOTA_UM_OverheadEvent:
                self.alert(dota.CDOTAUserMsg_OverheadEvent.FromString(body))
            return super()._dispatch_inner(type_id, payload)

        def alert(self, message):
            if field(message, "message_type") != 18:
                return
            counts["outgoing_alerts"] += 1
            index, controller = (
                field(message, "target_entindex"),
                field(message, "source_player_entindex"),
            )
            em = self.entity_manager
            if em is None or index is None or controller is None:
                return
            creep, player = em.find(index), em.find(controller)
            if (
                not creep
                or not creep.active
                or creep.get_class_name() not in LANE_CREEPS
                or not player
                or player.get_class_name() != "CDOTAPlayerController"
            ):
                return
            handle = player.get("m_hAssignedHero")
            hero = em.find_by_handle(handle) if handle is not None else None
            if not hero or not hero.active:
                return
            a = dict(
                tick=self.tick,
                source_id=entity_ref(hero),
                target_id=entity_ref(creep),
                attacker_name=name_for(self, hero),
                target_name=name_for(self, creep),
                before=creep.get("m_iHealth"),
                amount=field(message, "value"),
            )
            queued.append((a, index))
            counts["alerts_with_both_entities"] += 1

    def close(_):
        for alert, idx in queued:
            unit = parser.entity_manager.find(idx)
            alert["after"] = (
                unit.get("m_iHealth")
                if unit and unit.active and entity_ref(unit) == alert["target_id"]
                else None
            )
            alerts.append(alert)
        queued.clear()

    def combat_event(e):
        if e.log_type == "DAMAGE" and "creep" in e.target_name and e.timestamp_s is not None:
            combat[e.attacker_name, e.target_name].append(
                dict(
                    reception_tick=e.tick,
                    wire_s=e.timestamp_s,
                    amount=e.value,
                    physical_base_attack=(
                        e.damage_type == "physical"
                        and not e.inflictor_name
                        and e.attacker_is_hero
                        and e.attacker_is_illusion_present
                        and not e.attacker_is_illusion
                        and e.damage_source_name == e.attacker_name
                    ),
                )
            )

    with prepared_demo(archive, scratch) as replay:
        parser = Parser(str(replay))
        clock = ClockCollector(parser)
        parser.on_combat_log_entry(combat_event)
        parser._on_packet_end(close)
        parser.parse()
        identity = parser_identity(parser)
        if identity["match_id"] != match_id:
            raise ValueError("Wrong replay")
    mapping, _, _ = _index(clock.starts, clock.ends, identity)
    return alerts, combat, mapping, identity, counts


def associate(shots, alerts, combat, mapping, interval):
    candidates = defaultdict(list)
    for shot in shots:
        candidates[shot["source_id"], shot["target_id"]].append(shot)
    matches = defaultdict(list)
    counts = Counter()
    for a in alerts:
        tick = a["tick"]
        if tick not in mapping:
            counts["missing_clock"] += 1
            continue
        _, _, raw = mapping[tick]
        pair = candidates[a["source_id"], a["target_id"]]
        prior = [
            s
            for s in pair
            if s["launch_tick"] in mapping
            and 0 < raw - mapping[s["launch_tick"]][2] <= MAX_FLIGHT_TICKS
        ]
        if len(prior) != 1:
            counts["multiple_launches" if prior else "no_launch"] += 1
            continue
        if (
            type(a["before"]) is not int
            or type(a["after"]) is not int
            or type(a["amount"]) is not int
            or a["amount"] <= 0
            or a["before"] - a["after"] != a["amount"]
        ):
            counts["hp_delta_not_equal_to_alert"] += 1
            continue
        # Combat-wire timestamps use the unpaused engine clock. Comparing against the raw
        # network counter introduces an offset equal to all preceding paused ticks.
        contemporaneous = [
            c
            for c in combat[a["attacker_name"], a["target_name"]]
            if abs(c["wire_s"] / interval - raw) <= CLOCK_MARGIN_TICKS
        ]
        if len(contemporaneous) != 1:
            counts["several_combat_events" if contemporaneous else "no_clock_matched_combat"] += 1
            continue
        if not contemporaneous[0]["physical_base_attack"]:
            counts["combat_not_plain_physical_attack"] += 1
            continue
        if contemporaneous[0]["amount"] != a["amount"]:
            counts["combat_amount_disagrees"] += 1
            continue
        s = prior[0]
        matches[s["shot_id"]].append(
            {
                "damage_proxy_tick": tick,
                "damage_proxy_elapsed_s": (raw - mapping[s["launch_tick"]][2]) * interval,
                "target_hp_before": a["before"],
                "target_hp_after": a["after"],
                "alert_value": a["amount"],
                "combat_wire_time_s": contemporaneous[0]["wire_s"],
            }
        )
    rows = []
    for s in shots:
        found = matches[s["shot_id"]]
        row = dict(
            shot_id=s["shot_id"],
            source_id=s["source_id"],
            target_id=s["target_id"],
            launch_tick=s["launch_tick"],
            predicted_elapsed_s=s["predicted_elapsed_s"],
            damage_proxy_tick=None,
            damage_proxy_elapsed_s=None,
        )
        if len(found) == 1:
            row.update(found[0])
            counts["single_supported_proxy"] += 1
        elif found:
            counts["multiple_outcomes_for_launch"] += 1
        rows.append(row)
    return rows, dict(counts)
