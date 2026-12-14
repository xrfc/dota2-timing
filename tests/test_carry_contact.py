"""Wire-presence, entity-generation and clock regressions using synthetic protobufs."""

from types import SimpleNamespace

import pytest

from dota_items.sources.carry_contact import NativeContact

dota = pytest.importorskip("gem.proto.dota_usermessages_pb2")
shared = pytest.importorskip("gem.proto.dota_shared_enums_pb2")


def entity(index, serial, cls, team, **fields):
    return SimpleNamespace(
        active=True,
        get={"m_iTeamNum": team, **fields}.get,
        get_class_name=lambda: cls,
        get_index=lambda: index,
        get_serial=lambda: serial,
        handle=index + (serial << 14),
    )


@pytest.fixture
def capture():
    hero = entity(3, 4, "CDOTA_Unit_Hero_Luna", 2)
    target = entity(40, 6, "CDOTA_BaseNPC_Creep_Lane", 3)
    owner = entity(19, 1, "CDOTAPlayerController", 2, m_hAssignedHero=hero.handle)
    other_hero = entity(4, 2, "CDOTA_Unit_Hero_Lina", 3)
    receiver = entity(20, 2, "CDOTAPlayerController", 3, m_hAssignedHero=other_hero.handle)
    units = [hero, target, owner, other_hero, receiver]
    names = SimpleNamespace(items={3: ("npc_dota_hero_luna", b""), 9: ("npc_dota_creep", b"")})
    parser = SimpleNamespace(
        capturing=True,
        tick=32,
        entity_manager=SimpleNamespace(
            find={e.get_index(): e for e in units}.get,
            find_by_handle={e.handle: e for e in units}.get,
            find_by_class_name=lambda cls: next(
                (e for e in units if e.get_class_name() == cls), None
            ),
        ),
        string_tables=SimpleNamespace(
            get_by_name=lambda n: names if n == "CombatLogNames" else None
        ),
        on_game_event=lambda name, callback: None,
    )
    return parser, NativeContact(parser), target


def send(tracker, name, *, launch_id=None, **fields):
    kind = getattr(dota, "DOTA_UM_" + name)
    proto_name = "CombatLogBulkData" if name == "CombatLogData" else name
    msg = getattr(dota, "CDOTAUserMsg_" + proto_name)(**fields)
    tracker.message(kind, msg.SerializeToString(), launch_id=launch_id)


def damage(tracker, *, launch_id=None, **fields):
    msg = shared.CMsgDOTACombatLogEntry(type=shared.DOTA_COMBATLOG_DAMAGE, **fields)
    tracker.message(dota.DOTA_UM_CombatLogDataHLTV, msg.SerializeToString(), launch_id=launch_id)


def test_blood_impact_handle_and_index_have_distinct_wire_identity(capture):
    parser, tracker, target = capture
    send(tracker, "TE_DotaBloodImpact", entity=target.handle)
    send(tracker, "UnitEvent", entity_index=target.get_index(), blood_impact={"scale": 1})
    # The next messages identify a previous generation and an unrelated gesture.
    # Neither may be rebound to the current occupant of entity index 40.
    send(tracker, "TE_DotaBloodImpact", entity=target.handle - (1 << 14))
    send(tracker, "UnitEvent", entity_index=target.get_index(), remove_gesture={"activity": 1503})
    tracker.sample(parser.tick, 300)
    events = tracker.finish()["events"]
    bound = [r for r in events if r.get("target_id") == "40-6"]
    assert len(bound) == 2
    assert len({r["kind"] for r in bound}) == 2
    for row in bound:
        assert (row["tick"], row["raw"]) == (32, 300)
        assert row["attack_record_id"] is None and row["projectile_handle"] is None


def test_packet_stamp_cannot_leak_into_a_neighboring_message(capture):
    parser, tracker, target = capture
    send(tracker, "TE_DotaBloodImpact", entity=target.handle)
    parser.tick += 1
    send(tracker, "TE_DotaBloodImpact", entity=target.handle)
    tracker.sample(parser.tick, 700)
    rows = tracker.finish()["events"]
    assert [(r["tick"], r["raw"]) for r in rows] == [(32, None), (33, 700)]
    assert len({r["event_id"] for r in rows}) == 2


def test_overhead_preserves_source_controller_binding_and_not_receiving_player(capture):
    parser, tracker, target = capture
    for source in (19, None, 3):
        refs = {} if source is None else {"source_player_entindex": source}
        send(
            tracker,
            "OverheadEvent",
            target_entindex=target.get_index(),
            target_player_entindex=20,
            message_type=18,
            value=40,
            **refs,
        )
    tracker.sample(parser.tick, 15)
    rows = tracker.finish()["events"]
    assert [r["controller_hero_id"] for r in rows] == ["3-4", None, None]
    assert all(r["target_id"] == "40-6" for r in rows)
    assert all(r["attack_record_id"] is None and r["projectile_handle"] is None for r in rows)


def test_combat_wire_presence_is_distinct_from_explicit_false_or_zero(capture):
    parser, tracker, _ = capture
    damage(tracker, target_name=9, attacker_name=3, value=20)
    damage(
        tracker,
        target_name=0,
        attacker_name=3,
        value=0,
        health=0,
        spell_generated_attack=False,
        is_visible_radiant=False,
    )
    tracker.sample(parser.tick, 77)
    first, second = tracker.finish()["events"]
    assert first["kind"] == second["kind"] == "combat_damage"
    assert first["spell_generated_attack"] is None and second["spell_generated_attack"] is False
    assert first["is_visible_radiant"] is None and second["is_visible_radiant"] is False
    assert first["target_name"] == "npc_dota_creep" and second["target_name"] is None
    assert first["source_name"] == "npc_dota_hero_luna"
    assert first["damage_source_name_index"] is None
    assert first["health"] is None and second["health"] == 0
    assert first["target_name_index"] == 9 and second["target_name_index"] == 0
    assert first["source_name_index"] == second["source_name_index"] == 3
    assert all(
        r["attack_record_id"] is None and r["projectile_handle"] is None for r in (first, second)
    )


def test_duplicate_messages_are_distinct_observations_and_never_inherit_projectile_id(capture):
    parser, tracker, target = capture
    send(
        tracker,
        "TE_Projectile",
        launch_id=25,
        handle=17,
        source=3 + (4 << 14),
        target=target.handle,
        is_attack=True,
        move_speed=1000,
    )
    for _ in range(2):
        damage(tracker, launch_id=25, value=37, target_name=9)
    send(tracker, "TE_DestroyProjectile", handle=17)
    tracker.sample(parser.tick, 75)
    rows = tracker.finish()["events"]
    damage_rows = [r for r in rows if r["kind"] == "combat_damage"]
    assert len(damage_rows) == 2
    assert len({r["event_id"] for r in rows}) == len(rows)
    assert [r["event_id"] for r in rows] == sorted(r["event_id"] for r in rows)
    launch, end = rows[0], rows[-1]
    assert launch["launch_id"] == 25 and launch["projectile_handle"] == 17
    assert end["kind"] == "projectile_end" and end["projectile_handle"] == 17
    assert end.get("launch_id") is None
    for row in damage_rows:
        assert row["attack_record_id"] is None and row["projectile_handle"] is None
        assert row.get("launch_id") is None


@pytest.mark.parametrize("wire_name", ["CombatLogData", "CombatLogBulkData"])
def test_bulk_counts_messages_while_retaining_each_explicit_damage_entry(capture, wire_name):
    parser, tracker, _ = capture
    send(
        tracker,
        wire_name,
        combat_entries=[
            {"value": 9},  # type absent: a default enum number is insufficient
            {"type": shared.DOTA_COMBATLOG_HEAL, "value": 2},
            {"type": shared.DOTA_COMBATLOG_DAMAGE, "value": 7},
            {"type": shared.DOTA_COMBATLOG_DAMAGE, "value": 7},
        ],
    )
    tracker.sample(parser.tick, 0)
    result = tracker.finish()
    assert result["counts"] == {wire_name: 1}
    assert [r["amount"] for r in result["events"]] == [7, 7]
    assert [r["encoding"] for r in result["events"]] == [wire_name, wire_name]
    assert [r["raw"] for r in result["events"]] == [0, 0]


def test_legacy_hurt_uses_entity_indices_and_absent_damage_remains_unknown(capture):
    parser, tracker, _ = capture
    numbers = {"entindex_killed": 40, "entindex_attacker": 3}
    event = SimpleNamespace(
        get_int32=lambda key: (numbers.get(key, 0), key not in numbers),
        get_float=lambda key: (0.0, True),
    )
    tracker.hurt(event)
    tracker.sample(parser.tick, 55)
    result = tracker.finish()
    [row] = result["events"]
    assert result["counts"]["entity_hurt"] == 1
    assert row["target_id"] == "40-6" and row["source_id"] == "3-4"
    assert row["fields"]["damagebits"] is None and row["amount"] is None
    assert row["inflictor_id"] is None and row["projectile_handle"] is None


def test_missing_packet_clock_cannot_be_retroactively_filled(capture):
    parser, tracker, target = capture
    send(tracker, "TE_DotaBloodImpact", entity=target.handle)
    tracker.sample(parser.tick, None)
    tracker.sample(parser.tick, 99)
    assert tracker.finish()["events"][0]["raw"] is None
