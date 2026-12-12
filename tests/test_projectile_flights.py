from types import SimpleNamespace

import pytest

from dota_items.sources.projectile_flights import Tracker, finish_shot


def test_replacement_retires_previous_candidate_even_for_non_attack():
    class Spell:
        handle = 0
        is_attack = False
        DESCRIPTOR = SimpleNamespace(fields_by_name={"handle": None, "is_attack": None})

        def HasField(self, _):
            return True

    t = Tracker()
    old = {"status": "no_observed_destroy", "destroy_tick": None}
    t.pending[0] = old
    assert t.launch(SimpleNamespace(tick=15), Spell()) == "not_an_attack"
    t.retire(0, 17, "destroy")
    assert old == {"status": "handle_reuse", "destroy_tick": None}


@pytest.mark.parametrize(
    "end,stop,expected,elapsed",
    [
        (13, 14, "paired_destroy", 2 / 30),
        (12, 14, "zero_elapsed", 0),
        (15, 20, "missing_endpoint_clock", None),
        (13, 13, "postgame_endpoint", None),
    ],
)
def test_destroy_clock_is_pause_adjusted_and_damage_separate(end, stop, expected, elapsed):
    m = {10: (0, 1000, 90), 12: (0, 1002, 90), 13: (0, 1004, 92)}
    shot = dict(launch_tick=10, destroy_tick=end, damage_event_tick=None, damage_elapsed_s=None)
    finish_shot(shot, m, stop, 1 / 30, 3, [])
    assert shot["launch_game_s"] == 0
    assert shot["status"] == expected and shot["destroy_elapsed_s"] == elapsed
    assert shot["damage_event_tick"] is None


def test_live_entity_pair_produces_a_prior_only_distance_and_reference():
    d = pytest.importorskip("gem.proto.dota_usermessages_pb2")

    class Unit:
        active = True

        def __init__(self, index, cls, x):
            self.index, self.cls, self.x = index, cls, x

        def get_index(self):
            return self.index

        def get_serial(self):
            return 9

        def get_class_name(self):
            return self.cls

        def get(self, name):
            return {
                "m_iAttackCapabilities": 2,
                "m_iTeamNum": 2,
                "CBodyComponent.m_cellX": 128,
                "CBodyComponent.m_cellY": 128,
                "CBodyComponent.m_vecX": self.x,
                "CBodyComponent.m_vecY": 0,
            }.get(name)

    actor = Unit(1, "CDOTA_Unit_Hero_Test", 50)
    creep = Unit(2, "CDOTA_BaseNPC_Creep_Lane", 110)
    entities = {147457: actor, 147458: creep}
    tracker = Tracker()
    parser = SimpleNamespace(tick=201, entity_manager=SimpleNamespace(find_by_handle=entities.get))
    msg = d.CDOTAUserMsg_TE_Projectile(
        source=147457, target=147458, move_speed=300, handle=85, launch_tick=55, is_attack=True
    )
    assert tracker.launch(parser, msg) == "candidate"
    row = tracker.shots[0]
    assert row["source_id"] == "1-9" and row["target_id"] == "2-9"
    assert row["distance"] == 60 and row["predicted_elapsed_s"] == 0.2
    assert row["launch_tick"] == 201 and row["wire_launch_tick"] == 55
    tracker.retire(85, 210, "destroy")
    assert row["destroy_tick"] == 210
