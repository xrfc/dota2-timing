"""Unit tests for native entity identity and chronological boundaries without private replays."""

from types import SimpleNamespace

import pytest

from dota_items.workflow import attack_arrival_native as native


class Entity:
    def __init__(self, index, serial, cls="CDOTA_BaseNPC_Creep_Lane", **fields):
        self.index, self.serial, self.cls, self.fields = index, serial, cls, fields
        self.active = True

    def get(self, key):
        return self.fields.get(key)

    def get_index(self):
        return self.index

    def get_serial(self):
        return self.serial

    def get_class_name(self):
        return self.cls


class Manager:
    def __init__(self, *entities):
        self.by_index = {e.index: e for e in entities}

    def find(self, index):
        return self.by_index.get(index)

    def find_by_handle(self, handle):
        e = self.find(handle & native.MASK)
        return e if e and e.serial == handle >> 14 else None


class Message:
    def __init__(self, **kwargs):
        self.DESCRIPTOR = SimpleNamespace(fields_by_name=kwargs)
        self.__dict__.update(kwargs)

    def HasField(self, key):
        return (
            key in self.DESCRIPTOR.fields_by_name
            and self.DESCRIPTOR.fields_by_name[key] is not None
        )


def fixture():
    actor = Entity(8, 3, "Hero")
    target = Entity(33, 4)
    player = Entity(2, 2, "CDOTAPlayerController", m_hAssignedHero=native._handle("8-3"))
    manager = Manager(actor, target, player)
    scenario = SimpleNamespace(actor_id="8-3", anchor={"target": "33-4"}, shots={})
    parser = SimpleNamespace(
        entity_manager=manager, string_tables=SimpleNamespace(get_by_name=lambda _: None)
    )
    return scenario, parser


def test_projectile_binds_serial_and_keeps_closure_separate():
    win, p = fixture()
    src = native._handle("8-3")
    msg = Message(
        source=src,
        target=native._handle("33-4"),
        is_attack=True,
        launch_tick=980,
        handle=5,
        move_speed=900,
    )
    (launch,) = native._events("TE_Projectile", msg, win, p)
    assert (launch["source_id"], launch["target_id"], launch["is_attack"]) == ("8-3", "33-4", True)
    (end,) = native._events("TE_DestroyProjectile", Message(handle=5), win, p)
    assert end["kind"] == "projectile_end"
    assert list(native._events("TE_DestroyProjectile", Message(handle=5), win, p)) == []
    wrong = Message(source=native._handle("24-5"), target=native._handle("33-5"), handle=6)
    assert list(native._events("TE_Projectile", wrong, win, p)) == []


def test_orders_hit_hints_and_controller_bindings_use_same_lifetime():
    win, p = fixture()
    order = Message(
        units=[8], target_index=33, entindex=2, order_type=4, sequence_number=42, queue=False
    )
    (r,) = native._events("SpectatorPlayerUnitOrders", order, win, p)
    assert (r["target_id"], r["actor_order"], r["sequence"]) == ("33-4", True, 42)
    hint = Message(
        target_entindex=33,
        target_player_entindex=2,
        source_player_entindex=2,
        message_type=18,
        value=42,
    )
    (r,) = native._events("OverheadEvent", hint, win, p)
    assert r["source_player_is_actor"] and r["player_is_actor"] and r["alert_type"] == 18
    p.entity_manager.by_index[33].serial += 1
    assert list(native._events("OverheadEvent", hint, win, p)) == []
    p.entity_manager.by_index[33].serial -= 1
    p.entity_manager.by_index[2].fields["m_hAssignedHero"] = native.MISSING_HANDLE
    (r,) = native._events("OverheadEvent", hint, win, p)
    assert not r["source_player_is_actor"] and r["source_player_hero_id"] is None


def test_null_and_mismatched_handles_never_resolve():
    assert native._from_handle(native.MISSING_HANDLE) is None
    assert native._from_handle(None) is None
    assert native._from_handle(native._handle("33-4")) == "33-4"
    with pytest.raises(ValueError):
        native._handle("16385-1")


def test_life_disappearance_without_zero_is_distinct_from_death():
    actor = Entity(8, 3, "Hero", m_iHealth=99, m_lifeState=0, m_iAttackRange=150)
    target = Entity(33, 4, m_iHealth=12, m_lifeState=0)
    for u in (actor, target):
        u.fields.update(
            {
                "CBodyComponent.m_cellX": 128,
                "CBodyComponent.m_cellY": 128,
                "CBodyComponent.m_vecX": 0,
                "CBodyComponent.m_vecY": 0,
            }
        )
    p = SimpleNamespace(entity_manager=Manager(actor, target))
    anchor = dict(
        match=123,
        team=2,
        actor="H",
        t=111,
        case_id="case",
        target="33-4",
        snapshot={"actor": {"x": 0, "y": 0, "hp": 99, "range": 150}},
        creep={"x": 0, "y": 0, "hp": 12},
    )
    row = dict(entity_index=8, entity_serial=3, slot=1)
    for dead in (True, False):
        win = native._Window(anchor, row, 567, 10170, {})
        target.active = True
        target.fields["m_iHealth"] = 12
        target.fields["m_lifeState"] = 0
        win.tick(p, 567, 10170, 10170, None)
        if dead:
            target.fields.update(m_iHealth=0, m_lifeState=1)
        else:
            target.active = False
        win.tick(p, 569, 10172, 10172, None)
        win.tick(p, 629, 10232, 10232, None)
        assert win.closed and win.out["stop_reason"] == (
            "target_death_tail" if dead else "target_lost"
        )
        assert win.out["frames"][-1]["dt"] == 62 / 30


def test_empty_selection_rejected_before_any_private_read():
    with pytest.raises(ValueError, match="nonempty"):
        native.read_native({"match_id": 123}, [])


def test_wire_geometry_comes_from_exact_source_and_target_at_reception():
    win, p = fixture()
    win.raw_anchor = 30
    p.tick = 101
    for i in (8, 33):
        p.entity_manager.by_index[i].fields.update(
            {
                "CBodyComponent.m_cellX": 129,
                "CBodyComponent.m_cellY": 128,
                "CBodyComponent.m_vecX": i,
                "CBodyComponent.m_vecY": 0,
            }
        )
    projectile = native._wire_row(
        p, win, 32, {"kind": "projectile", "source_id": "8-3", "target_id": "33-4"}
    )
    assert projectile["source_xy"] == {"x": 136, "y": 0} and projectile["target_xy"] == {
        "x": 161,
        "y": 0,
    }
    hint = native._wire_row(
        p, win, 32, {"kind": "overhead", "source_player_hero_id": "8-3", "target_id": "33-4"}
    )
    assert hint["source_xy"] is None and hint["target_xy"] == projectile["target_xy"]


def test_legacy_candidate_event_needs_exact_target_lifetime():
    win, p = fixture()
    event = SimpleNamespace(
        schema=SimpleNamespace(name="entity_hurt"),
        get_float32=lambda k: (33.0, None),
        get_int32=lambda k: ({"entindex_killed": 33, "entindex_attacker": 8}[k], None),
    )
    assert native._entity_event(p.entity_manager, win, event) == {
        "kind": "entity_hurt",
        "source_id": "8-3",
        "target_id": "33-4",
        "value": 33.0,
    }
    p.entity_manager.by_index[33].serial = 5
    assert native._entity_event(p.entity_manager, win, event) is None


def test_order_unit_name_is_bound_to_commanded_entity_not_its_controller():
    win, p = fixture()
    # A player's assigned hero issued the command for a different controllable unit.
    unit = Entity(24, 5, "CDOTA_BaseNPC_Creep_Lane", m_iTeamNum=2, m_iUnitNameStringTableIndex=3)
    p.entity_manager.by_index[24] = unit
    p.string_tables.get_by_name = lambda name: (
        SimpleNamespace(items={3: ("npc_dota_creep_goodguys_melee", None)})
        if name == "UnitNames"
        else None
    )
    msg = Message(units=[24], target_index=33, entindex=2, order_type=4)
    (order,) = native._events("SpectatorPlayerUnitOrders", msg, win, p)
    assert order["controller_hero_id"] == "8-3"
    assert (
        order["source_id"],
        order["source_name"],
        order["source_class"],
        order["source_team"],
    ) == ("24-5", "npc_dota_creep_goodguys_melee", "CDOTA_BaseNPC_Creep_Lane", 2)
