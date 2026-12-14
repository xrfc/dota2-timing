"""Synthetic protobufs only. Exercise the installed decoder and the existing exporters."""

from types import SimpleNamespace

import pytest
from test_carry_attacks import Entity, Manager
from test_gem_camp_evidence import world
from test_review_study_capture import runtime

from dota_items.sources import review_study_capture
from dota_items.sources.carry_attacks import AttackTracker
from dota_items.sources.carry_contact import NativeContact
from dota_items.sources.carry_credit import CreditTracker
from dota_items.workflow import attack_arrival_native as arrival

dota = pytest.importorskip("gem.proto.dota_usermessages_pb2")
shared = pytest.importorskip("gem.proto.dota_shared_enums_pb2")
combat = pytest.importorskip("gem.combat.log")
game_events = pytest.importorskip("gem.state.game_events")
game_messages = pytest.importorskip("gem.proto.gameevents_pb2")


def game_event(name, **fields):
    """Use the real event registry, message codec and callback type. All data is invented."""
    registry = game_events.GameEventManager()
    keys = []
    raw = game_messages.CMsgSource1LegacyGameEvent(eventid=1)
    for key, value in fields.items():
        if type(value) is float:
            raw.keys.add(type=2, val_float=value)
            keys.append({"name": key, "type": 2})
        else:
            raw.keys.add(type=3, val_long=value)
            keys.append({"name": key, "type": 3})
    registry.register_schema(dict(name=name, eventid=1, keys=keys))
    events = []
    registry.on_game_event(name, events.append)
    registry.dispatch(type(raw).FromString(raw.SerializeToString()))
    (event,) = events
    assert isinstance(event, game_events.GameEvent)
    return event


def scene():
    hero = Entity(5, "CDOTA_Unit_Hero_DrowRanger", 2, serial=8)
    neutral = Entity(6, "CDOTA_BaseNPC_Creep_Neutral", 4, serial=7)
    controller = Entity(9, "CDOTAPlayerController", 2, m_hAssignedHero=hero.handle)
    side = Entity(12, "CDOTADataRadiant", 2, **{"m_bNPCVisibleState.0000": 1 << 5 | 1 << 6})
    names = SimpleNamespace(
        items={
            1: ("npc_dota_hero_drow_ranger", b""),
            2: ("npc_dota_neutral_example", b""),
            3: ("npc_dota_synthetic_owner", b""),
        }
    )
    parser = SimpleNamespace(
        capturing=True,
        tick=31,
        entity_manager=Manager([hero, neutral, controller, side]),
        string_tables=SimpleNamespace(
            get_by_name=lambda n: names if n == "CombatLogNames" else None
        ),
        on_game_event=lambda name, callback: None,
        _on_entity_filtered=lambda callback, class_names: None,
    )
    return parser, hero, neutral


@pytest.mark.parametrize("kind", ["TE_Projectile", "TE_ProjectileLoc"])
def test_only_attack_launch_has_both_handles_and_a_generation(kind):
    parser, hero, neutral = scene()
    attacks, contact = AttackTracker(parser), NativeContact(parser)
    command = dota.CDOTAUserMsg_SpectatorPlayerUnitOrders(
        entindex=9, order_type=4, units=[5], target_index=6, sequence_number=123
    )
    attacks.message(dota.DOTA_UM_SpectatorPlayerUnitOrders, command.SerializeToString())
    animation = dota.CDOTAUserMsg_TE_UnitAnimation(entity=hero.handle, activity=1503)
    attacks.message(dota.DOTA_UM_TE_UnitAnimation, animation.SerializeToString())
    order, started = attacks.rows
    assert order["kind"] == "attack_order" and order["target_id"] == "6-7"
    assert order["own_hero_order"] is True and "sequence_number" not in order
    assert started["kind"] == "attack_animation" and started["target_id"] is None
    typ = getattr(dota, "DOTA_UM_" + kind)
    msg = getattr(dota, "CDOTAUserMsg_" + kind)(
        source=hero.handle, target=neutral.handle, is_attack=True, handle=76, launch_tick=26
    )
    for attempt in (1, 2):
        payload = msg.SerializeToString()
        attacks.message(typ, payload)
        shot = attacks.rows[-1]
        contact.message(typ, payload, shot["launch_id"])
        assert (shot["kind"], shot["source_id"], shot["target_id"]) == ("projectile", "5-8", "6-7")
        assert shot["visible_to"] == [2] and shot["wire_launch_tick"] == 26
        assert shot["launch_id"] != command.sequence_number
        if attempt == 1:
            first = shot["launch_id"]
        else:
            assert attacks.rows[-2]["kind"] == "projectile_reuse"
            assert shot["launch_id"] != first
    retired = dota.CDOTAUserMsg_TE_DestroyProjectile(handle=76).SerializeToString()
    attacks.message(dota.DOTA_UM_TE_DestroyProjectile, retired)
    contact.message(dota.DOTA_UM_TE_DestroyProjectile, retired)
    attacks.sample(31, 27)
    contact.sample(31, 27)
    assert attacks.rows[-1]["kind"] == "projectile_end"
    release, other, end = contact.finish()["events"]
    assert release["launch_id"] != other["launch_id"]
    assert release["target_handle"] == neutral.handle and release["source_handle"] == hero.handle
    assert end["projectile_handle"] == 76
    assert end["attack_record_id"] is None and "amount" not in end

    # A non-attack and a stale target handle must not bind the new entity at index 6.
    parser.entity_manager.units[6] = Entity(6, neutral.cls, 4, serial=8)
    n = len(attacks.rows)
    msg.is_attack = False
    attacks.message(typ, msg.SerializeToString())
    assert len(attacks.rows) == n
    msg.is_attack = True
    attacks.message(typ, msg.SerializeToString())
    assert attacks.rows[-1]["target_id"] is None and attacks.rows[-1]["visible_to"] == []


def test_gold_alert_player_field_is_not_the_contact_source_controller():
    parser, _, neutral = scene()
    credit, contact = CreditTracker(parser), NativeContact(parser)
    alert = dota.CDOTAUserMsg_OverheadEvent(
        message_type=dota.OVERHEAD_ALERT_GOLD,
        target_entindex=6,
        target_player_entindex=9,
        value=26,
    )
    credit.on_overhead(alert)
    contact.message(dota.DOTA_UM_OverheadEvent, alert.SerializeToString())
    (row,) = contact.rows
    credit.on_kill(game_event("entity_killed", entindex_killed=6, entindex_attacker=5))
    assert not credit.signals  # Legacy credit exporter is lane-only.
    assert row["target_id"] == "6-7" and row["target_player_entindex"] == 9
    assert row["controller_hero_id"] is None and row["attack_record_id"] is None
    parser.entity_manager.units[6] = Entity(6, "CDOTA_BaseNPC_Creep_Lane", 3, serial=8)
    credit.on_overhead(alert)
    assert credit.signals[0]["hero_id"] == "5-8" and credit.signals[0]["target_id"] == "6-8"
    assert neutral.handle != parser.entity_manager.units[6].handle


def test_distinct_native_attack_flags_can_be_identical_after_capture_three(monkeypatch):
    # A decoder or a model given only the old row cannot invert this projection.
    def project(generated):
        parser, _, _ = scene()
        msg = shared.CMsgDOTACombatLogEntry(
            type=shared.DOTA_COMBATLOG_DAMAGE,
            attacker_name=1,
            target_name=2,
            damage_source_name=1,
            value=32,
            health=0,
            spell_generated_attack=generated,
        )
        payload = msg.SerializeToString()
        raw = NativeContact(parser)
        raw.message(dota.DOTA_UM_CombatLogDataHLTV, payload)
        entries = []
        log = combat.CombatLogProcessor()
        log.on_combat_log_entry(entries.append)
        log.process_s2_entry(
            type(msg).FromString(payload),
            parser.string_tables.get_by_name("CombatLogNames"),
            tick=31,
            game_time_s=1,
        )
        runtime(monkeypatch, world(), events=entries)
        (row,) = review_study_capture.capture_review_study("synthetic.dem")["events"]
        return raw.rows[0], row

    direct, first = project(False)
    generated, second = project(True)
    absent, third = project(None)
    assert direct["spell_generated_attack"] is False
    assert generated["spell_generated_attack"] is True
    assert absent["spell_generated_attack"] is None
    assert first == second == third


def test_hurt_callback_can_resolve_a_generation_but_has_no_native_attack_link():
    parser, _, _ = scene()
    event = game_event(
        "entity_hurt", entindex_attacker=5, entindex_killed=6, damagebits=1, damage=32.0
    )
    raw = NativeContact(parser)
    raw.hurt(event)
    (row,) = raw.rows
    assert row["kind"] == "entity_hurt" and row["amount"] == 32
    assert (row["source_id"], row["target_id"]) == ("5-8", "6-7")
    assert row["attack_record_id"] is row["projectile_handle"] is None


@pytest.mark.parametrize(
    ("fields", "amount"), [({"damage": 32.0}, 32.0), ({}, None), ({"damage": 32}, None)]
)
def test_frozen_arrival_requires_an_explicit_event_adapter(fields, amount):
    # A matching *lane* target exercises the old arrival consumer in its own domain.
    parser, _, _ = scene()
    parser.entity_manager.units[6] = Entity(6, "CDOTA_BaseNPC_Creep_Lane", 3, serial=7)
    window = SimpleNamespace(anchor={"target": "6-7"})
    event = game_event("entity_hurt", entindex_attacker=5, entindex_killed=6, **fields)
    raw = NativeContact(parser)
    raw.hurt(event)
    assert raw.rows[0]["amount"] == amount
    with pytest.raises(AttributeError, match="get_float32"):
        arrival._entity_event(parser.entity_manager, window, event)
    # Prototype only. No mutation of gem classes or the hash-bound producer.
    # Delegate to the actual getter, including its error for missing / non-float damage.
    adapted = SimpleNamespace(
        schema=event.schema, get_int32=event.get_int32, get_float32=event.get_float
    )
    assert arrival._entity_event(parser.entity_manager, window, adapted) == dict(
        kind="entity_hurt", source_id="5-8", target_id="6-7", value=amount
    )
    assert not hasattr(event, "get_float32")
    parser.entity_manager.units[6] = Entity(6, "CDOTA_BaseNPC_Creep_Lane", 3, serial=8)
    assert arrival._entity_event(parser.entity_manager, window, adapted) is None


def test_legacy_last_hit_ignores_player_id_and_kill_effect_cannot_prove_a_payment():
    parser, _, neutral = scene()
    window = SimpleNamespace(anchor={"target": "6-7"})
    for pid in (0, 1):
        event = game_event("last_hit", EntKilled=6, PlayerID=pid)
        assert event.get_int32("PlayerID") == (pid, None)
        assert arrival._entity_event(parser.entity_manager, window, event) == dict(
            kind="last_hit", target_id="6-7"
        )
    # Field presence on a synthetic message does not mean neutral kills emit it.
    kind = dota.DOTA_UM_KillEffect
    hint = dota.CDOTAUserMsg_KillEffect(victim_ent_index=6, killer_player_id=0)
    assert set(hint.DESCRIPTOR.fields_by_name) == {"victim_ent_index", "killer_player_id"}
    assert hint.HasField("killer_player_id")
    assert not dota.CDOTAUserMsg_KillEffect(victim_ent_index=6).HasField("killer_player_id")
    assert kind not in arrival._messages()
    for reader in (AttackTracker(parser), NativeContact(parser)):
        reader.message(kind, hint.SerializeToString())
        assert not reader.rows
    other = Entity(6, neutral.cls, 4, serial=8)
    assert other.handle != neutral.handle
    assert (
        hint.SerializeToString()
        == dota.CDOTAUserMsg_KillEffect(
            victim_ent_index=other.get_index(), killer_player_id=0
        ).SerializeToString()
    )


def test_same_packet_does_not_add_a_shot_key_to_damage_death_or_gold(monkeypatch):
    parser, _, _ = scene()
    log = combat.CombatLogProcessor()
    entries = []
    log.on_combat_log_entry(entries.append)
    contact = NativeContact(parser)
    for kind, fields in [
        (
            "DAMAGE",
            dict(
                attacker_name=1,
                damage_source_name=3,
                target_name=2,
                value=32,
                health=0,
                spell_generated_attack=True,
            ),
        ),
        ("DEATH", dict(attacker_name=1, target_name=2)),
        ("GOLD", dict(target_name=1, gold_reason=14, value=26)),
    ]:
        msg = shared.CMsgDOTACombatLogEntry(
            type=getattr(shared, "DOTA_COMBATLOG_" + kind), **fields
        )
        payload = msg.SerializeToString()
        log.process_s2_entry(
            type(msg).FromString(payload),
            parser.string_tables.get_by_name("CombatLogNames"),
            tick=31,
            game_time_s=1,
        )
        contact.message(dota.DOTA_UM_CombatLogDataHLTV, payload, launch_id=123)
    assert entries[0].damage_source_name == "npc_dota_synthetic_owner"
    (raw,) = contact.rows
    assert (
        raw["spell_generated_attack"] is True
        and raw["damage_source_name"] == entries[0].damage_source_name
    )
    assert "launch_id" not in raw and raw["attack_record_id"] is raw["projectile_handle"] is None
    assert "target_handle" not in raw
    # Use the two-pass, entirely in-memory parser double. It never opens a demo.
    runtime(monkeypatch, world(), events=entries)
    capture = review_study_capture.capture_review_study("synthetic.dem")
    assert [r["log_type"] for r in capture["events"]] == ["DAMAGE", "DEATH", "GOLD"]
    damage, death, gold = capture["events"]
    assert damage["target_name"] == death["target_name"] == "npc_dota_neutral_example"
    assert (gold["target_name"], gold["gold_reason"], gold["value"]) == (
        "npc_dota_hero_drow_ranger",
        14,
        26,
    )
    for event in capture["events"]:
        assert event["tick"] == 31 and not set(event) & {
            "damage_source_name",
            "target_handle",
            "spell_generated_attack",
            "attack_record_id",
            "launch_id",
        }
    assert capture["training_allowed"] is False
