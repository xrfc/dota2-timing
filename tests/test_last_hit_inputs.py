from types import SimpleNamespace

import pytest

from dota_items.workflow import last_hit_inputs as inputs


def inventory(*names, unresolved=()):
    empty = 16777215
    rows = {str(i): {"name": n} for i, n in enumerate(names) if n}
    handles = {str(i): (i + 20 if str(i) in rows else empty) for i in range(9)}
    for i in unresolved:
        handles[str(i)] = 41
    return {"items": rows, "equipment_handles": {"items": handles}, "empty_handle": empty}


def test_quell_uses_only_resolved_active_main_slots_and_verified_item_values():
    assert inputs._quell(inventory("item_quelling_blade"), 1)["cleave_quell_bonus"] == 8
    assert inputs._quell(inventory("item_quelling_blade"), 2)["cleave_quell_bonus"] == 4
    assert inputs._quell(inventory("item_bfury"), 1)["cleave_quell_bonus"] == 10
    assert inputs._quell(inventory("item_bfury"), 2)["cleave_quell_bonus"] == 5
    assert inputs._quell(inventory(*([None] * 6 + ["item_quelling_blade"])), 1) == {
        "quelling": False,
        "cleave_quell_bonus": 0,
    }
    assert inputs._quell(inventory(unresolved=[3]), 1)["quelling"] is None
    both = inventory("item_quelling_blade", "item_bfury")
    assert inputs._quell(both, 2) == {"quelling": True, "cleave_quell_bonus": None}
    assert inputs._quell(inventory("item_bfury", unresolved=[5]), 2) == {
        "quelling": True,
        "cleave_quell_bonus": None,
    }


def unit(i, team, cls, xy, sight, *, name):
    return {
        "entity_index": i,
        "entity_serial": 4,
        "class_name": cls,
        "team": team,
        "x": 16384 + xy,
        "y": 16384,
        "health": 40,
        "max_health": 88,
        "life_state": 0,
        "unit_name": name,
        "visibility": sight,
    }


def manager(rows, **values):
    def entity(row):
        raw = {"m_iHealth": 40, "m_iTeamNum": row["team"], **values}
        return SimpleNamespace(
            active=True,
            get_class_name=lambda: row["class_name"],
            get_serial=lambda: 4,
            get=raw.get,
        )

    entities = {r["entity_index"]: entity(r) for r in rows}
    return SimpleNamespace(find=entities.get)


def test_native_damage_and_visible_armor_are_bound_to_same_live_entity():
    row = {**unit(3, 2, "hero", 10, {}, name="a"), **inventory()}
    em = manager([row], m_iDamageMin=60, m_iDamageMax=66, m_iDamageBonus=2, m_iAttackRange=150)
    attack = inputs._attack(row, em)
    assert [attack[k] for k in ("damage_min", "damage_max", "damage_bonus", "attack_range")] == [
        60,
        66,
        2,
        150,
    ]
    assert attack["last_attack_time"] is None
    for key, other in [("health", 39), ("entity_serial", 5), ("team", 3)]:
        with pytest.raises(ValueError, match="entity identity"):
            inputs._attack({**row, key: other}, em)


def test_team_projection_does_not_leak_hidden_motion_attack_or_creep_armor():
    both = {"radiant": "visible", "dire": "visible"}
    one = {"radiant": "hidden", "dire": "visible"}
    ally = {**unit(1, 2, "hero", 101, both, name="a"), **inventory(), "hero": "a", "player_slot": 0}
    enemy = {
        **unit(2, 3, "hero", 402, both, name="b"),
        **inventory(),
        "hero": "b",
        "player_slot": 128,
    }
    creep = unit(3, 3, "CDOTA_BaseNPC_Creep_Lane", 360, one, name="npc_dota_creep_badguys_melee")
    roster = {"a": (2, 0), "b": (3, 128)}
    sightings = {2: {}, 3: {}}
    em = manager([ally, enemy, creep], m_iAttackRange=550, m_flPhysicalArmorValue=2)
    frame = {"t": 80, "tick": 400, "heroes": [ally, enemy], "units": [creep]}
    first = inputs._frame_views(frame, roster, sightings, {2: [], 3: []}, em)
    assert first[2]["heroes"][0]["attack_range"] == 550
    assert "attack_range" not in first[2]["heroes"][1]
    assert first[2]["creeps"] == []
    assert first[3]["creeps"][0]["armor"] == 2
    frame.update(t=81, tick=430, heroes=[ally, {**enemy, "x": 18000, "visibility": one}])
    later = inputs._frame_views(frame, roster, sightings, {2: [], 3: []}, em)
    assert len(later[2]["heroes"]) == 1
    assert later[2]["enemies"] == [
        {"id": "b", "status": "hidden", "last": {"t": 80, "x": 402, "y": 0}}
    ]
    assert first[2]["enemies"][0]["status"] == "visible"


def test_combat_evidence_uses_only_prior_received_visible_damage_to_real_entities():
    event = {
        "t": 10,
        "tick": 100,
        "log_type": "DAMAGE",
        "value": 62,
        "inflictor_name": "",
        "attacker_name": "a",
        "target_name": "creep",
        "attacker_team": 2,
        "target_team": 3,
        "attacker_is_hero": True,
        "target_is_hero": False,
        "visible_radiant": True,
        "visible_dire": False,
    }
    for who in ["attacker", "target"]:
        event.update(
            {
                who + "_is_hero_present": True,
                who + "_is_illusion_present": True,
                who + "_is_illusion": False,
            }
        )
    result = inputs._closed_events(
        [[10, 100, 90], [11, 130, 120]],
        [
            event,
            {**event, "tick": 99},
            {**event, "tick": 131},
            {**event, "attacker_is_illusion": True},
        ],
        {"a": (2, 0)},
    )
    assert result[2][0] == result[3][1] == []
    assert [(e["tick"], e["inflictor"]) for e in result[2][1]] == [(100, "")]


def test_unregistered_or_mutated_match_never_opens_a_replay(monkeypatch):
    binding = {"match_id": 1, "demo": {"path": "registered"}}
    monkeypatch.setattr(inputs, "_cohort", lambda: ({1: binding}, "protocol"))
    caller_copy = inputs.load_development_sources()[0]
    caller_copy["demo"]["path"] = "foreign"
    assert binding["demo"]["path"] == "registered"
    monkeypatch.setattr(inputs, "_read", lambda *_: pytest.fail("unregistered source opened"))
    with pytest.raises(ValueError, match="Unregistered"):
        inputs.read_match(caller_copy)


def test_repeated_native_callbacks_take_first_sample_only(tmp_path, monkeypatch):
    from contextlib import nullcontext

    manifest = {
        "demo": {},
        "frames": {"sha256": "frames"},
        "capture": {"sha256": "capture"},
        "compat_manifest_sha256": "profile",
        "match_id": 1,
        "protocol_sha256": "protocol",
    }
    binding = {"match_id": 1, "parsed": {"sha256": "manifest"}}
    selected = [[0, 100, 90], [1, 130, 120]]
    native_calls = [(100, 90), (100, 90), (130, 120)]

    class Parser:
        def __init__(self, path):
            self.match_id = 1
            self.entity_manager = None

        def on_tick_start(self, callback):
            self.callback = callback

        def stop_after_tick(self, tick):
            assert tick == 130

        def parse(self):
            for self.tick, net in native_calls:
                self.callback(net)

    def frames(_):
        for t, tick, net in selected:
            yield {
                "t": t,
                "tick": tick,
                "net_tick": net,
                "status": "observed",
                "heroes": [],
                "units": [],
            }

    monkeypatch.setattr(inputs, "ROOT", tmp_path)
    monkeypatch.setattr(inputs, "_registered", lambda b: (tmp_path, manifest))
    monkeypatch.setattr(
        inputs,
        "_clock_evidence",
        lambda *_: (selected, {}, {2: [[], []], 3: [[], []]}, "raw", "decoder"),
    )
    monkeypatch.setattr(inputs, "_runtime", lambda: (Parser, None))
    monkeypatch.setattr(inputs, "_frames", frames)
    monkeypatch.setattr(inputs, "prepared_demo", lambda *_: nullcontext(tmp_path))
    monkeypatch.setattr(inputs, "verified_reference", lambda *_: tmp_path)
    monkeypatch.setattr(inputs, "file_hash", lambda _: "raw")
    monkeypatch.setattr(inputs, "verify_compatibility", lambda _: "profile")
    monkeypatch.setattr(inputs, "decoder_evidence", lambda _: "decoder")
    views, provenance = inputs.read_match(binding)
    assert [f["tick"] for f in views[2]] == [100, 130]
    assert provenance["opening_frames"] == 2
    native_calls[0] = (100, 89)
    with pytest.raises(ValueError, match="registered opening frame"):
        inputs.read_match(binding)
