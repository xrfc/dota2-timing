from copy import deepcopy

import pytest

from dota_items.workflow import whole_wave_inputs as inputs


def make_unit(
    *,
    index=7,
    serial=88,
    name=None,
    team=2,
    kind="CDOTA_BaseNPC_Creep_Lane",
    radiant="visible",
    dire="hidden",
    x=16384,
    y=16400,
):
    return dict(
        entity_index=index,
        entity_serial=serial,
        unit_name=name,
        class_name=kind,
        team=team,
        x=x,
        y=y,
        health=110,
        max_health=550,
        life_state=0,
        visibility={"radiant": radiant, "dire": dire},
    )


ROSTER = {"npc_dota_hero_a": (2, 0), "npc_dota_hero_b": (3, 128)}


def make_hero(name, **kwargs):
    team, slot = ROSTER[name]
    return {
        **make_unit(team=team, **kwargs),
        "hero": name,
        "player_slot": slot,
        "counters": {"last_hits": 5},
    }


def frame(t, heroes=(), units=()):
    return {
        "t": t,
        "tick": 100 + t * 30,
        "net_tick": 400 + t * 30,
        "status": "observed",
        "heroes": list(heroes),
        "units": list(units),
    }


def test_team_frames_mask_positions_counters_and_last_seen():
    ally = "npc_dota_hero_a"
    enemy = "npc_dota_hero_b"
    sightings = {2: {}, 3: {}}
    first = frame(1, [make_hero(ally), make_hero(enemy, dire="visible", x=16000)])
    later = frame(2, [make_hero(ally), make_hero(enemy, dire="visible", radiant="hidden", x=18000)])
    previous = inputs._frame_views(first, ROSTER, sightings, {2: [], 3: []})
    current = inputs._frame_views(later, ROSTER, sightings, {2: [], 3: []})
    assert previous[2]["heroes"][0]["lh"] == 5
    assert previous[2]["heroes"][1]["lh"] is None
    assert [h["id"] for h in current[2]["heroes"]] == [ally]
    assert current[2]["enemies"] == [
        {"id": enemy, "status": "hidden", "last": {"t": 1, "x": -384, "y": 16}}
    ]
    assert current[3]["heroes"][0]["x"] == 1616
    assert previous[2]["enemies"][0]["status"] == "visible"
    current = inputs._frame_views(frame(3), ROSTER, sightings, {2: [], 3: []})
    assert current[2]["enemies"][0]["status"] == "unknown"
    assert current[2]["enemies"][0]["last"]["t"] == 1


def test_only_visible_living_natural_lane_and_neutral_entities_have_map_points():
    lane = make_unit(name="npc_dota_creep_goodguys_melee")
    neutral = make_unit(
        index=19,
        team=4,
        kind=inputs.NEUTRAL_CLASS,
        radiant="hidden",
        dire="visible",
        name="npc_dota_neutral_wolf",
    )
    fake_neutral = {**neutral, "team": 3}
    dead = {**lane, "life_state": 2}
    missing = {**lane, "x": None}
    recycle = {**lane, "entity_serial": 89}
    both = inputs._frame_views(
        frame(2, units=[lane, neutral, fake_neutral, dead, missing, recycle]),
        {},
        {2: {}, 3: {}},
        {2: [], 3: []},
    )
    assert [r["id"] for r in both[2]["creeps"]] == ["7-88", "7-89"]
    assert both[2]["creeps"][0]["kind"] == "melee"
    assert both[2]["neutrals"] == [] and both[3]["creeps"] == []
    assert both[3]["neutrals"][0]["id"] == "19-88"
    assert both[3]["neutrals"][0]["kind"] == "neutral"
    assert both[3]["neutrals"][0]["name"] == "npc_dota_neutral_wolf"


def event(t, tick, **kw):
    row = {
        "t": t,
        "tick": tick,
        "log_type": "DAMAGE",
        "attacker_name": "npc_dota_hero_a",
        "attacker_team": 2,
        "target_name": "npc_dota_creep_badguys_melee",
        "target_team": 3,
        "attacker_is_hero": True,
        "attacker_is_hero_present": True,
        "attacker_is_illusion": False,
        "attacker_is_illusion_present": True,
        "target_is_hero": False,
        "target_is_hero_present": True,
        "target_is_illusion": False,
        "target_is_illusion_present": True,
        "visible_radiant": True,
        "visible_dire": False,
        "value": 21,
    }
    return {**row, **kw}


def test_event_at_sample_tick_is_known_only_at_the_next_sample():
    samples = [[10, 100, 9], [11, 130, 39], [12, 160, 69]]
    candidates = [event(9, 99), event(10, 100), event(10, 129), event(11, 130), event(12, 160)]
    data = inputs._closed_events(samples, candidates, ROSTER)
    assert [[e["tick"] for e in f] for f in data[2]] == [[], [100, 129], [130]]
    assert data[3] == [[], [], []]
    assert "entity_index" not in data[2][1][0]


def test_damage_requires_visible_event_and_resolved_unambiguous_actor_flags():
    events = [
        event(0, 102, attacker_is_illusion=True),
        event(0, 103, target_is_illusion_present=False),
        event(0, 104, attacker_team=3),
        event(0, 105, attacker_is_hero=False),
        event(0, 106, target_is_hero_present=False),
        event(0, 107, value=0),
        event(0, 108, visible_radiant=None),
        event(
            0,
            109,
            target_name="npc_dota_neutral_wolf",
            target_team=4,
            attacker_name="npc_dota_creep_goodguys_ranged",
            attacker_is_hero=False,
        ),
    ]
    result = inputs._closed_events([[0, 100, 10], [1, 130, 40]], events, ROSTER)
    assert [e["tick"] for e in result[2][1]] == [109]
    assert result[2][1][0]["target_team"] == 4


def test_duplicate_native_identity_or_mismatched_roster_rejected():
    unit = make_unit()
    with pytest.raises(ValueError, match="Repeated native creep"):
        inputs._frame_views(frame(3, units=[unit, unit]), ROSTER, {2: {}, 3: {}}, {2: [], 3: []})
    bad = {**make_hero("npc_dota_hero_a"), "player_slot": 128}
    with pytest.raises(ValueError, match="roster"):
        inputs._frame_views(frame(3, [bad]), ROSTER, {2: {}, 3: {}}, {2: [], 3: []})


def test_bound_sources_are_copied_and_foreign_identity_never_opens_replay(monkeypatch):
    record = {"match_id": 55, "parsed": {"path": "native", "sha256": "x"}}
    monkeypatch.setattr(inputs, "_cohort", lambda: ({55: record}, "p"))
    external = inputs.load_development_sources()[0]
    external["parsed"]["path"] = "foreign"
    assert record["parsed"]["path"] == "native"
    monkeypatch.setattr(
        inputs, "_read", lambda *args, **kwargs: pytest.fail("foreign source opened")
    )
    with pytest.raises(ValueError, match="Unregistered"):
        inputs.read_match(external)


def test_independent_passes_preserve_identical_evidence_and_provenance(monkeypatch):
    b = {"match_id": 7, "parsed": {"sha256": "manifest"}}
    m = {
        "frames": {"sha256": "frames"},
        "capture": {"sha256": "capture"},
        "protocol_sha256": "protocol",
    }
    frames = [frame(i, [make_hero("npc_dota_hero_a")], [make_unit()]) for i in (0, 1)]
    selected = [[f[k] for k in ("t", "tick", "net_tick")] for f in frames]
    events = inputs._closed_events(selected, [event(0, 100)], ROSTER)
    monkeypatch.setattr(inputs, "_registered", lambda _: ("dir", m))
    monkeypatch.setattr(inputs, "_clock_evidence", lambda *_: (selected, ROSTER, events))
    monkeypatch.setattr(inputs, "verified_reference", lambda *_: "path")
    monkeypatch.setattr(inputs, "_frames", lambda _: iter(deepcopy(frames)))
    views, provenance = inputs.read_match(b)
    assert (views, provenance) == inputs.read_match(b, followup=True)
    assert [len(f["events"]) for f in views[2]] == [0, 1]
    assert provenance["opening_frames"] == 2 and provenance["match_id"] == 7
    frames[1]["tick"] += 1
    with pytest.raises(ValueError, match="clock"):
        inputs.read_match(b, followup=True)
