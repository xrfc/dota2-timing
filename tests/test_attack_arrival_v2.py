"""Synthetic inner packets exercise the pinned Gem codecs, callbacks and entity table."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_review_study_clock import seal

from dota_items.sources import attack_arrival_v2 as adapter
from dota_items.sources.review_study_clock import NATIVE_FIELDS
from dota_items.workflow import attack_arrival_native as frozen

parser = pytest.importorskip("gem.parser")
entities = pytest.importorskip("gem.state.entities")
events = pytest.importorskip("gem.state.game_events")
proto = pytest.importorskip("gem.proto.gameevents_pb2")
dota = pytest.importorskip("gem.proto.dota_usermessages_pb2")
net = pytest.importorskip("gem.proto.netmessages_pb2")


def scene():
    em = entities.EntityManager({}, parser.StringTables())
    em.on_server_info(net.CSVCMsg_ServerInfo(max_classes=1, game_dir="/dota_v6999/"))
    em.classes_by_id[1] = unit = entities.ClassInfo(1, "CDOTA_BaseNPC_Creep_Lane", None)
    em.class_baselines[1] = b""
    em.entities[5] = entities.Entity(5, 8, entities.ClassInfo(2, "CDOTA_Unit_Hero_Luna", None))
    em.entities[6] = entities.Entity(6, 7, unit)
    em.entities[7] = entities.Entity(7, 7, unit)
    em.entities[10] = entities.Entity(10, 1, entities.ClassInfo(3, "CDOTAGamerulesProxy", None))
    set_clock(em, [False, 0, 0, 100.0])
    return em


def set_clock(em, fields):
    for name, value in zip(NATIVE_FIELDS, fields, strict=True):
        em.entities[10]._state[f"m_pGameRules.{name}"] = value


def event_schema(kind="entity_hurt", damage_type=2):
    raw = proto.CMsgSource1LegacyGameEventList()
    spec = raw.descriptors.add(eventid=1, name=kind)
    if kind == "last_hit":
        spec.keys.add(name="EntKilled", type=3)
        spec.keys.add(name="PlayerID", type=3)
    else:
        spec.keys.add(name="entindex_killed", type=3)
        spec.keys.add(name="entindex_attacker", type=3)
        if kind == "entity_hurt" and damage_type is not None:
            spec.keys.add(name="damage", type=damage_type)
    return raw


def message(target=6, source=5, damage=32.0, server_tick=None):
    raw = proto.CMsgSource1LegacyGameEvent(eventid=1, server_tick=server_tick)
    raw.keys.add(type=3, val_long=target)
    raw.keys.add(type=3, val_long=source)
    if damage is not None:
        raw.keys.add(type=2, val_float=damage)
    return raw


def callback(raw, schema):
    engine = parser.ReplayParser(b"")
    received = []
    engine._dispatch_inner(205, schema.SerializeToString())
    engine.on_game_event(schema.descriptors[0].name, received.append)
    engine._dispatch_inner(207, raw.SerializeToString())
    (event,) = received
    assert isinstance(event, events.GameEvent)
    return event


def test_frozen_decoder_is_untouched_and_new_interface_is_opt_in():
    assert adapter.version("gem-dota") == "0.10.0"
    assert hashlib.sha256(Path(frozen.__file__).read_bytes()).hexdigest() == (
        "010938d93c1f70c1fc0ebb715348459131daa27379d2100558d34d43e0acba4f"
    )
    em = scene()
    raw = message()
    event = callback(raw, event_schema())
    assert event.get_float("damage") == (32.0, None)
    window = SimpleNamespace(anchor={"target": "6-7"})
    with pytest.raises(AttributeError, match="get_float32"):
        frozen._entity_event(em, window, event)
    assert adapter.entity_event(em, "6-7", event) == dict(
        kind="entity_hurt", unmatched="missing_wire_header"
    )
    assert adapter.entity_event(em, "6-7", event, raw_event=raw) == dict(
        kind="entity_hurt",
        source_id="5-8",
        source_unknown=None,
        target_id="6-7",
        identity_basis="active_at_reception",
        event_target_id=None,
        event_source_id=None,
        value=32.0,
        damage_unknown=None,
    )
    assert not hasattr(event, "get_float32")


@pytest.mark.parametrize(
    ("declared", "key", "unknown"),
    [
        (None, None, "missing_field"),
        (2, None, "missing_key"),
        (2, dict(type=2), "missing_value"),
        (2, dict(type=3, val_long=32), "wrong_type"),
        (3, dict(type=3, val_long=32), "wrong_type"),
        (2, dict(type=2, val_long=42, val_float=32.0), "conflicting_values"),
        (2, dict(type=2, val_long=42), "conflicting_values"),
        (2, dict(type=2, val_float=float("nan")), "invalid_value"),
        (2, dict(type=2, val_float=float("inf")), "invalid_value"),
        (2, dict(type=2, val_float=-1), "invalid_value"),
        (2, dict(type=2, val_float=0), None),
    ],
)
def test_float_presence_in_the_message_matters_even_with_a_float_schema(declared, key, unknown):
    raw = message(damage=None)
    if key:
        raw.keys.add(**key)
    event = callback(raw, event_schema(damage_type=declared))
    if declared == 2 and key and "val_float" not in key:
        # Gem alone cannot distinguish the default from an explicitly transmitted zero.
        assert event.get_float("damage") == (0.0, None)
    row = adapter.entity_event(scene(), "6-7", event, raw_event=raw)
    assert row["damage_unknown"] == unknown
    assert row["value"] == (None if unknown else 0.0)
    json.dumps(row, allow_nan=False)


def test_lifetime_and_source_are_independent_and_id_zero_is_retained():
    em = scene()
    raw = message(damage=None)
    event = callback(raw, event_schema("entity_killed"))
    for wrong in ("6-8", "7-7"):
        assert (
            adapter.entity_event(em, wrong, event, raw_event=raw)["unmatched"] == "different_target"
        )
    em.entities[5].active = False
    death = adapter.entity_event(em, "6-7", event, raw_event=raw)
    assert death["source_id"] is None and death["source_unknown"] == "inactive_or_missing"
    assert "value" not in death and death["target_id"] == "6-7"
    for pid in (0, None):
        original = message(source=pid, damage=None)
        hint = callback(original, event_schema("last_hit"))
        row = adapter.entity_event(em, "6-7", hint, raw_event=original)
        assert row["player_id"] == pid and "source_id" not in row
        assert row["player_unknown"] == (None if pid == 0 else "missing_value")
    em.entities[6].active = False
    assert (
        adapter.entity_event(em, "6-7", event, raw_event=raw)["unmatched"] == "inactive_or_missing"
    )


def packet(*messages):
    """Pack short synthetic UBitVar identifiers and one-byte sizes, LSB first."""
    data = bits = 0
    for code, message in messages:
        payload = message.SerializeToString()
        assert code < 4096 and len(payload) < 128
        extension = 0 if code < 16 else 1 if code < 256 else 2
        data |= ((code & 15) | (extension << 4) | ((code >> 4) << 6)) << bits
        bits += 6 + 4 * extension
        data |= len(payload) << bits
        bits += 8
        data |= int.from_bytes(payload, "little") << bits
        bits += len(payload) * 8
    blob = data.to_bytes((bits + 7) // 8, "little")
    assert parser._read_inner_messages(blob) == [(k, m.SerializeToString()) for k, m in messages]
    return blob


def update(index, *, command=0, serial=None):
    # One entity at a small index. Synthetic class 1 has no serialized fields.
    bits = index | (command << 6)
    if serial is not None:
        bits |= (1 << 8) | (serial << 9)
    return 55, net.CSVCMsg_PacketEntities(
        legacy_is_delta=True,
        updated_entries=1,
        entity_data=bits.to_bytes(1 if serial is None else 5, "little"),
    )


def tick(net_tick=2985):
    return 4, parser.CNETMsg_Tick(tick=net_tick)


def test_wire_dispatch_and_entity_order_are_different_even_with_identical_rows():
    hurt = (207, message())
    shot = (518, dota.CDOTAUserMsg_TE_Projectile(source=5 | 8 << 14, target=6 | 7 << 14))
    body = packet(
        hurt,
        update(6),
        (554, parser.CMsgDOTACombatLogEntry(type=0)),
        shot,
        tick(),
        (72, net.CSVCMsg_UserMessage(msg_type=518, msg_data=shot[1].SerializeToString())),
        (205, event_schema()),
        hurt,
    )
    output = adapter.packet_reader(seal(), "6-7", scene()).read_packet(1, body)
    assert output["schema"] == "attack-arrival-packet/2"
    assert output["wire_types"] == [207, 55, 554, 518, 4, 72, 205, 207]
    assert output["dispatch_order"] == [4, 3, 5, 6, 1, 0, 2, 7]
    assert output["entity_updates"] == [
        dict(wire_index=1, dispatch_index=4, entity_id="6-7", op="UPDATED")
    ]
    assert [(e["wire_index"], e["dispatch_index"]) for e in output["events"]] == [(0, 5), (7, 7)]
    assert all(e["occurrence_order"] is e["server_tick"] is None for e in output["events"])
    assert output["unmatched"] == [] and output["packet_sha256"] == hashlib.sha256(body).hexdigest()


@pytest.mark.parametrize("target", ["6-7", "6-8"])
def test_same_packet_replacement_makes_index_only_target_ambiguous(target):
    em = scene()
    body = packet(
        (207, message()),
        update(6, command=3),
        update(6, command=2, serial=8),
        tick(),
        (205, event_schema()),
    )
    row = adapter.packet_reader(seal(), target, em).read_packet(1, body)
    assert em.find(6).get_serial() == 8
    assert [e["entity_id"] for e in row["entity_updates"]] == ["6-7", "6-8"]
    assert row["events"] == [] and row["unmatched"][0]["unmatched"] == "lifetime_changed"


def test_source_change_does_not_erase_a_stable_victim():
    body = packet(
        tick(),
        (205, event_schema()),
        update(5, command=3),
        update(5, command=2, serial=9),
        (207, message()),
    )
    (row,) = adapter.packet_reader(seal(), "6-7", scene()).read_packet(1, body)["events"]
    assert row["target_id"] == "6-7" and row["value"] == 32
    assert row["source_id"] is None and row["source_unknown"] == "lifetime_changed"


def test_delayed_index_after_slot_reuse_does_not_identify_the_victim_at_event_time():
    reader = adapter.packet_reader(seal(), "6-8", scene())
    reader.read_packet(1, packet(tick(), (205, event_schema())))
    reader.read_packet(31, packet(tick(3015), update(6, command=3), update(6, command=2, serial=8)))
    receipt = reader.read_packet(61, packet(tick(3045), (207, message(server_tick=2985))))
    (row,) = receipt["events"]
    assert row["target_id"] == "6-8" and row["identity_basis"] == "active_at_reception"
    assert row["event_target_id"] is row["event_source_id"] is None
    assert row["server_tick"] == 2985 and receipt["confirmable_at"]["replay_tick"] == 61


def test_pause_duplicate_tick_and_delayed_receipt_cannot_rewrite_the_earlier_packet():
    em = scene()
    starts = [[1, 2985], [31, 3015], [31, 3015], [32, 3016], [61, 3045]]
    ends = [[t, n, [False, 0, 0, 100.0]] for t, n in starts]
    ends[3][2] = [True, 3015, 0, 100.0]
    ends[4][2] = [False, 0, 1, 100.0]
    reader = adapter.packet_reader(seal(starts, ends), "6-7", em)
    first = reader.read_packet(1, packet(tick(), (205, event_schema())))
    before = reader.read_packet(31, packet(tick(3015)))
    received = reader.read_packet(31, packet(tick(3015), (207, message(server_tick=2985))))
    set_clock(em, ends[3][2])
    paused = reader.read_packet(32, packet(tick(3016)))
    set_clock(em, ends[4][2])
    resumed = reader.read_packet(61, packet(tick(3045)))
    assert before["events"] == first["events"] == []
    assert before["confirmable_at"]["packet_index"] == 1
    assert received["events"][0]["server_tick"] == 2985
    assert received["confirmable_at"] == dict(packet_index=2, replay_tick=31, phase="packet_end")
    assert received["simulation_tick"] == paused["simulation_tick"] == 3015
    assert received["net_tick"] == 3015 and paused["net_tick"] == 3016
    assert resumed["simulation_tick"] == 3044 and resumed["net_tick"] == 3045


def test_clock_and_version_fail_closed(monkeypatch):
    clock = seal()
    reader = adapter.packet_reader(clock, "6-7", scene())
    with pytest.raises(ValueError, match="network tick-start"):
        reader.read_packet(1, packet(tick(2986), tick()))
    with pytest.raises(ValueError, match="Discard"):
        reader.read_packet(1, packet(tick()))
    em = scene()
    set_clock(em, [0, 0, 0, 100.0])
    with pytest.raises(ValueError, match="network or pause"):
        adapter.packet_reader(clock, "6-7", em).read_packet(1, packet(tick()))
    em.game_build = 6998
    with pytest.raises(ValueError, match="build differ"):
        adapter.packet_reader(clock, "6-7", em)
    clock["packet_end_sha256"] = "c" * 64
    with pytest.raises(ValueError, match="binding changed"):
        adapter.packet_reader(clock, "6-7", scene())
    monkeypatch.setattr(adapter, "version", lambda _: "0.10.1")
    with pytest.raises(ValueError, match="gem-dota"):
        adapter.packet_reader(seal(), "6-7", scene())


def test_truncated_message_and_missing_tick_cannot_emit_a_partial_packet():
    from gem.binary.reader import BufferReadError

    with pytest.raises(BufferReadError):
        adapter.packet_reader(seal(), "6-7", scene()).read_packet(1, packet(tick())[:-1])
    with pytest.raises(ValueError, match="Missing network"):
        adapter.packet_reader(seal(), "6-7", scene()).read_packet(1, packet((205, event_schema())))


def test_iterator_changes_cover_both_identities_and_an_actual_event_is_required():
    raw = message()
    event = callback(raw, event_schema())
    result = adapter.entity_event(scene(), "6-7", event, changed_indices=iter([5]), raw_event=raw)
    assert result["source_unknown"] == "lifetime_changed" and result["value"] == 32
    with pytest.raises(ValueError, match="changed entity index"):
        adapter.entity_event(scene(), "6-7", event, changed_indices=(True,))
    with pytest.raises(ValueError, match="GameEvent"):
        adapter.entity_event(scene(), "6-7", SimpleNamespace(schema=event.schema))


@pytest.mark.parametrize(
    "target", ["0-4", "06-1", "5--1", "6-131072", "16384-1", "16383-1023", None]
)
def test_native_target_and_null_handle_bounds(target):
    with pytest.raises(ValueError):
        adapter.packet_reader(seal(), target, scene())


def test_one_packet_definitions_must_not_silently_replace_victim_or_damage():
    duplicate = event_schema()
    duplicate.descriptors[0].keys.add(name="damage", type=2)
    for conflict in (duplicate, event_schema("entity_killed"), event_schema(damage_type=4)):
        reader = adapter.packet_reader(seal(), "6-7", scene())
        with pytest.raises(ValueError, match="definition"):
            reader.read_packet(
                1, packet(tick(), (205, event_schema()), (207, message()), (205, conflict))
            )
        with pytest.raises(ValueError, match="Incomplete"):
            reader.finish()


def test_missing_definition_is_reported_and_finished_coverage_binds_packet_bytes():
    def read(value):
        ledger = seal()
        reader = adapter.packet_reader(ledger, "6-7", scene())
        missing = reader.read_packet(1, packet(tick(), (207, message(damage=value))))
        assert missing["events"] == missing["unmatched"] == []
        assert missing["unresolved_definitions"] == [
            dict(wire_index=1, dispatch_index=1, server_tick=None, event_id=1)
        ]
        with pytest.raises(ValueError, match="Incomplete"):
            reader.finish()
        present = reader.read_packet(
            31, packet(tick(3015), (205, event_schema()), (207, message()))
        )
        assert present["events"][0]["value"] == 32
        assert present["unresolved_definitions"] == []
        reader.read_packet(61, packet(tick(3045), (205, event_schema())))
        result = reader.finish()
        assert result["unresolved_definitions"] == 1 and result["packet_count"] == 3
        assert result["map_sha256"] == ledger["map_sha256"]
        return result["transcript_sha256"]

    assert read(2) == read(2) != read(3)


def test_stable_event_dispatched_after_a_later_definition_keeps_both_orders():
    reader = adapter.packet_reader(seal(), "6-7", scene())
    row = reader.read_packet(1, packet((207, message()), (205, event_schema()), tick()))
    assert row["dispatch_order"] == [2, 1, 0]
    assert row["events"][0]["wire_index"] == 0 and row["events"][0]["dispatch_index"] == 2
    assert row["events"][0]["occurrence_order"] is None
    with pytest.raises(ValueError, match="immutable"):
        reader.read_packet(31, bytearray(packet(tick(3015))))
    with pytest.raises(ValueError, match="Discard"):
        reader.read_packet(31, packet(tick(3015)))


@pytest.mark.parametrize("explicit", ["entity_killed", "", "Entity_Hurt", "last_hit"])
def test_explicit_event_cannot_disagree_with_dispatch_id(explicit):
    bad = message()
    bad.event_name = explicit
    actual = callback(bad, event_schema())
    # Gem doesn't retain the raw header, so this callback actually happened.
    assert actual.get_float("damage") == (32, None)
    assert adapter.entity_event(scene(), "6-7", actual) == dict(
        kind="entity_hurt", unmatched="missing_wire_header"
    )
    assert (
        adapter.entity_event(scene(), "6-7", actual, raw_event=bad)["unmatched"]
        == "event_name_conflict"
    )
    good = message(damage=0)
    good.event_name = "entity_hurt"
    row = adapter.packet_reader(seal(), "6-7", scene()).read_packet(
        1, packet((207, bad), tick(), (205, event_schema()), (207, good))
    )
    assert [e["value"] for e in row["events"]] == [0]
    assert row["unresolved_definitions"] == [
        dict(
            wire_index=0,
            dispatch_index=2,
            server_tick=None,
            event_id=1,
            declared="entity_hurt",
            explicit=explicit,
            reason="event_name_conflict",
        )
    ]
    assert row["dispatch_order"] == [1, 2, 0, 3]


def test_missing_or_different_id_and_disagreeing_callback_are_not_certified():
    raw = message()
    event = callback(raw, event_schema())
    for change, reason in (
        ("id", "event_id_conflict"),
        ("credit", "event_payload_conflict"),
        ("key", "unregistered_key"),
        ("missing", "event_id_conflict"),
    ):
        bad = message()
        if change == "id":
            bad.eventid = 2
        if change == "credit":
            bad.keys[-1].val_float = 72
        if change == "key":
            bad.keys.add(type=2, val_float=3)
        if change == "missing":
            bad.ClearField("eventid")
        assert adapter.entity_event(scene(), "6-7", event, raw_event=bad)["unmatched"] == reason
    with pytest.raises(ValueError, match="raw legacy"):
        adapter.entity_event(scene(), "6-7", event, raw_event=object())


@pytest.mark.parametrize("same_packet", [True, False])
def test_gem_suppresses_a_second_non_delta_even_if_it_would_delete_the_target(same_packet):
    first = update(5)
    second = update(6, command=3)
    first[1].legacy_is_delta = second[1].legacy_is_delta = False
    gem = scene()
    assert len(gem.on_packet_entities(first[1])) == 1
    assert gem.on_packet_entities(second[1]) == [] and gem.find(6).active
    reader = adapter.packet_reader(seal(), "6-7", scene())
    if same_packet:
        t, base = 1, (tick(), first)
    else:
        reader.read_packet(1, packet(tick(), first))
        t, base = 31, (tick(3015),)
    with pytest.raises(ValueError, match="skip an entity"):
        reader.read_packet(t, packet(*base, second, (205, event_schema()), (207, message())))
    with pytest.raises(ValueError, match="Discard"):
        reader.read_packet(t, packet((207, message())))
    with pytest.raises(ValueError, match="Incomplete"):
        reader.finish()


def test_unapplied_updates_do_not_let_a_stale_manager_match_damage(monkeypatch):
    manager = scene()
    reader = adapter.packet_reader(seal(), "6-7", manager)
    monkeypatch.setattr(manager, "_on_packet_entities", lambda msg: None)
    with pytest.raises(ValueError, match="Incomplete entity"):
        reader.read_packet(1, packet(tick(), update(6), (205, event_schema()), (207, message())))
    manager = scene()
    manager.class_id_size = 0
    with pytest.raises(ValueError, match="skip an entity"):
        adapter.packet_reader(seal(), "6-7", manager).read_packet(1, packet(tick(), update(6)))


@pytest.mark.parametrize(
    "declared,attribute,invalid", [(4, "val_short", 32768), (5, "val_byte", 256)]
)
def test_proto_int32_carrier_cannot_exceed_declared_field(declared, attribute, invalid):
    schema = event_schema("last_hit")
    schema.descriptors[0].keys[1].type = declared
    for value in (0, -1, invalid):
        raw = message(damage=None)
        raw.keys[1].Clear()
        raw.keys[1].type = declared
        setattr(raw.keys[1], attribute, value)
        event = callback(raw, schema)
        assert event.get_int32("PlayerID") == (value, None)
        row = adapter.entity_event(scene(), "6-7", event, raw_event=raw)
        assert row["player_id"] == (0 if value == 0 else None)
        assert row["player_unknown"] == (None if value == 0 else "invalid_value")


def test_name_registered_under_two_ids_and_missing_update_counts_fail_closed():
    duplicate = event_schema()
    duplicate.descriptors[0].eventid = 2
    with pytest.raises(ValueError, match="definition"):
        adapter.packet_reader(seal(), "6-7", scene()).read_packet(
            1, packet(tick(), (205, event_schema()), (205, duplicate), (207, message()))
        )
    for count in (None, 0):
        change = update(6, command=3)
        if count is None:
            change[1].ClearField("updated_entries")
        else:
            change[1].updated_entries = count
        with pytest.raises(ValueError, match="entity update count"):
            adapter.packet_reader(seal(), "6-7", scene()).read_packet(
                1, packet(tick(), change, (205, event_schema()), (207, message()))
            )
    empty = net.CSVCMsg_PacketEntities(legacy_is_delta=True, updated_entries=0)
    row = adapter.packet_reader(seal(), "6-7", scene()).read_packet(
        1, packet(tick(), (55, empty), (205, event_schema()), (207, message()))
    )
    assert row["events"][0]["value"] == 32 and row["entity_updates"] == []
