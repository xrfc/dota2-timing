"""Event evidence remains packet-local, identity-bound and free of future endpoints."""

from types import SimpleNamespace

import pytest

from dota_items.sources.carry_attacks import AttackTracker

dota = pytest.importorskip("gem.proto.dota_usermessages_pb2")


class Entity:
    def __init__(self, i, cls, team, *, serial=1, **fields):
        self.i = i
        self.serial = serial
        self.active = True
        self.cls = cls
        self.fields = {"m_iTeamNum": team, **fields}

    def get(self, key):
        return self.fields.get(key)

    def get_class_name(self):
        return self.cls

    def get_index(self):
        return self.i

    def get_serial(self):
        return self.serial

    @property
    def handle(self):
        return self.i + (self.serial << 14)


class Manager:
    def __init__(self, units):
        self.units = {e.i: e for e in units}

    def find(self, i):
        return self.units.get(i)

    def find_by_handle(self, h):
        e = self.find(h & 16383)
        return e if e and e.handle == h else None

    def find_by_class_name(self, cls):
        return next((e for e in self.units.values() if e.cls == cls), None)


@pytest.fixture
def setup():
    # A Radiant hero attacks a Dire ranged creep. Dire's bitset only shows the creep.
    xy = {f"CBodyComponent.m_{prefix}{axis}": 0 for prefix in ("cell", "vec") for axis in "XY"}
    hero = Entity(5, "CDOTA_Unit_Hero_Luna", 2, **xy)
    creep = Entity(6, "CDOTA_BaseNPC_Creep_Lane", 3, **{**xy, "CBodyComponent.m_vecX": 80})
    tower = Entity(8, "CDOTA_BaseNPC_Tower", 3)
    controller = Entity(9, "CDOTAPlayerController", 2, m_hAssignedHero=hero.handle)
    rad = Entity(
        10, "CDOTADataRadiant", 2, **{"m_bNPCVisibleState.0000": (1 << 5) | (1 << 6) | (1 << 8)}
    )
    dire = Entity(11, "CDOTADataDire", 3, **{"m_bNPCVisibleState.0000": 1 << 6})
    return (
        AttackTracker(
            SimpleNamespace(
                tick=60, entity_manager=Manager([hero, creep, tower, controller, rad, dire])
            )
        ),
        hero,
        creep,
        tower,
    )


def send(tracker, name, **fields):
    kind = getattr(dota, "DOTA_UM_" + name)
    payload = getattr(dota, "CDOTAUserMsg_" + name)(**fields).SerializeToString()
    tracker.message(kind, payload)


def shot(tracker, source, target, **extra):
    send(
        tracker,
        "TE_Projectile",
        source=source.handle,
        target=target.handle,
        handle=18,
        is_attack=True,
        move_speed=1000,
        **extra,
    )


def test_projectile_generation_clock_and_unknown_visibility(setup):
    t, hero, creep, tower = setup
    shot(t, hero, creep, launch_tick=48)
    t.sample(60, 50)
    t.parser.tick = 62
    shot(t, tower, creep)
    t.sample(62, 52)
    t.parser.tick = 64
    send(t, "TE_DestroyProjectile", handle=18)
    t.sample(64, 54)
    launch, reuse, next_shot, end = t.finish()
    assert [(r["kind"], r["raw"]) for r in t.rows] == [
        ("projectile", 50),
        ("projectile_reuse", 52),
        ("projectile", 52),
        ("projectile_end", 54),
    ]
    assert launch["source_id"] == "5-1" and launch["target_id"] == "6-1"
    assert launch["travel_s"] == 0.08 and launch["visible_to"] == [2]
    assert reuse["launch_id"] == launch["launch_id"] != next_shot["launch_id"] == end["launch_id"]
    assert next_shot["travel_s"] is None  # Missing tower coordinates.
    assert "destroy_tick" not in launch


def test_unbound_windup_even_after_exact_order_and_no_future_clock(setup):
    t, hero, creep, _ = setup
    send(t, "SpectatorPlayerUnitOrders", entindex=9, units=[5], target_index=6, order_type=4)
    send(t, "TE_UnitAnimation", entity=hero.handle, activity=1503, castpoint=0.25, playbackrate=1.5)
    send(t, "SpectatorPlayerUnitOrders", entindex=9, units=[5], order_type=21)
    send(t, "TE_UnitAnimationEnd", entity=hero.handle, snap=True)
    t.sample(62, 51)  # A subsequent packet's clock cannot stamp events at tick 60.
    order, windup, stop, end = t.finish()
    assert order["target_id"] == "6-1" and order["own_hero_order"] and order["visible_to"] == [2]
    assert windup["target_id"] is None and windup["castpoint_s"] == 0.25
    assert windup["playback_rate"] == 1.5 and windup["raw"] is None
    assert stop["kind"] == "stop_order" and end["kind"] == "animation_end"


def test_spell_reuses_handle_without_fabricated_destruction(setup):
    t, hero, creep, _ = setup
    shot(t, hero, creep)
    creep.active = False
    send(t, "TE_ProjectileLoc", source=hero.handle, target=creep.handle, handle=18, is_attack=False)
    send(t, "TE_DestroyProjectile", handle=18)
    launch, end = t.finish()
    assert end["kind"] == "projectile_reuse" and end["target_id"] == launch["target_id"]
    assert end["visible_to"] == []
