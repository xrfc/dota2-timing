from copy import deepcopy

import pytest

from dota_items.workflow import lane_assessment_inputs as source


def _hero(name, team, slot, x, hp):
    return dict(
        hero=name,
        team=team,
        player_slot=slot,
        x=16384 + x,
        y=16384,
        health=hp,
        max_health=500,
        mana=90,
        max_mana=150,
        life_state=0,
        visibility={"radiant": "visible"},
        counters={"last_hits": 2},
        abilities=[{"name": name + "_spell", "level": 1, "cd": 0, "mana_cost": 55}],
    )


@pytest.fixture
def study(monkeypatch):
    mid, t, team = 10, 60, 2
    players = [dict(npc_name=f"hero_{s}", player_slot=s) for s in (*range(5), *range(128, 133))]
    roster = {p["npc_name"]: (2 if p["player_slot"] < 5 else 3, p["player_slot"]) for p in players}
    binding = dict(
        match_id=mid,
        patch=source.PATCH,
        build=6999,
        partition="development",
        parsed="manifest",
        demo="demo",
        capture="capture",
        prepared="prepared",
        metadata="metadata",
    )
    manifest = {
        **binding,
        "schema": "review-study-preparation/1",
        "protocol_sha256": "protocol",
        "frames": "frames",
        "identity_check": {"players": players},
    }
    monkeypatch.setattr(source, "_cohort", lambda: ({mid: binding}, "protocol"))

    def manifest_only(ref, root):
        assert ref == "manifest" and root == source.STUDY / "prepared/10"
        return manifest

    monkeypatch.setattr(source, "_read", manifest_only)
    monkeypatch.setattr(source, "verified_reference", lambda ref, root: ref)
    monkeypatch.setattr(source, "_hero_static", lambda hero: (600, None))
    monkeypatch.setattr(source, "_event_source", lambda *args: pytest.fail("Read combat log early"))
    raw_heroes = [
        _hero("hero_0", 2, 0, 0, 345),
        _hero("hero_1", 2, 1, 20, 123),
        _hero("hero_128", 3, 128, 30, 90),
    ]
    raw_creep = dict(
        entity_index=94,
        entity_serial=8,
        team=3,
        visibility={"radiant": "visible"},
        life_state=0,
        health=32,
        max_health=600,
        x=16377,
        y=16384,
    )
    frame = dict(
        t=t, tick=1200, net_tick=1100, status="observed", heroes=raw_heroes, units=[raw_creep]
    )
    points = [
        dict(
            id=h["hero"],
            team=h["team"],
            x=h["x"] - 16384,
            y=0,
            hp=h["health"],
            max_hp=500,
            mana=90,
            max_mana=150,
            role=r,
        )
        for h, r in zip(raw_heroes, ("actor", "partner", "enemy"), strict=True)
    ]
    view = dict(t=t, heroes=points, creeps=[dict(id="94-8", x=-7, y=0, hp=32, max_hp=600, team=3)])
    case = dict(
        id=f"{mid}-{team}-{t}",
        t=t,
        team=team,
        actor="hero_0",
        partner="hero_1",
        opponent="hero_128",
        frames=[view],
        actor_lh=2,
        partner_lh=2,
        target="94-8",
    )
    return binding, case, frame, roster


def _frame_at(base, second):
    frame = deepcopy(base)
    frame.update(
        t=second,
        tick=base["tick"] + 20 * (second - base["t"]),
        net_tick=base["net_tick"] + 20 * (second - base["t"]),
    )
    return frame


def test_predecision_does_not_open_log_or_advance_to_outcome(study, monkeypatch):
    binding, case, frame, _ = study

    def stream(path):
        assert path == "frames"
        yield frame
        pytest.fail("Blind reader requested a future frame")

    monkeypatch.setattr(source, "_frames", stream)
    context = source.read_decision_evidence(binding, [case])[case["id"]]
    assert (context["t"], context["tick"], context["gap"]) == (60, 1200, 10)
    assert context["actor_state"]["abilities"][0]["mana_cost"] == 55
    assert context["actor_state"]["attack_range_basis"] == "build_6999_hero_base"
    assert "abilities" not in context["opponent_state"]
    assert "casts" not in context and "damage" not in context


def test_an_unregistered_source_never_opens_files(monkeypatch):
    monkeypatch.setattr(source, "_cohort", lambda: ({}, "p"))
    monkeypatch.setattr(source, "_read", lambda *args: pytest.fail("read unregistered payload"))
    for read in (source.read_decision_evidence, source.read_followup_evidence):
        with pytest.raises(ValueError, match="Unregistered development binding"):
            read({"match_id": 999}, [])


@pytest.mark.parametrize(
    "change", ["other_match", "other_side", "other_time", "other_hero", "other_creep"]
)
def test_cases_cannot_swap_time_side_match_or_entity(study, monkeypatch, change):
    binding, case, frame, _ = study
    monkeypatch.setattr(source, "_frames", lambda path: iter([frame]))
    if change == "other_match":
        case["id"] = "11-2-60"
    elif change == "other_side":
        case.update(id="10-3-60", team=3)
    elif change == "other_time":
        case["frames"][-1]["t"] = 61
    elif change == "other_hero":
        case["actor"], case["partner"] = case["partner"], case["actor"]
    else:
        frame["units"][0]["entity_serial"] += 1
    with pytest.raises(ValueError, match="differs"):
        source.read_decision_evidence(binding, [case])


def test_visibility_or_missing_life_does_not_make_an_enemy_alive_or_dead(study):
    _, _, frame, _ = study
    enemy = frame["heroes"][2]
    frame["heroes"] = {enemy["hero"]: enemy}
    enemy["visibility"]["radiant"] = "hidden"
    hidden = source._state(frame, enemy["hero"], 2)
    assert all(hidden[key] is None for key in ("x", "y", "hp", "mana", "alive"))
    enemy["visibility"]["radiant"] = "visible"
    enemy.update(health=0, life_state=0)
    assert source._state(frame, enemy["hero"], 2)["alive"] is None
    enemy["life_state"] = 2
    assert source._state(frame, enemy["hero"], 2)["alive"] is False


def _event(case, kind, tick):
    return dict(
        t=case["t"] + (tick - 1200) // 20,
        tick=tick,
        log_type=kind,
        attacker_name=case["actor"],
        target_name=case["opponent"],
        inflictor_name=case["actor"] + "_spell",
        attacker_is_hero_present=True,
        attacker_is_hero=True,
        attacker_is_illusion_present=True,
        attacker_is_illusion=False,
        target_is_hero_present=True,
        target_is_hero=True,
        target_is_illusion_present=True,
        target_is_illusion=False,
        attacker_team=case["team"],
        target_team=3,
        visible_radiant=True,
        value=97,
    )


def test_followup_uses_visible_rostered_events_and_cumulative_intervals(study, monkeypatch):
    binding, case, frame, _ = study
    frames = [_frame_at(frame, s) for s in range(60, 69)]
    for second in range(2, 8):
        frames[second]["heroes"][0]["counters"]["last_hits"] = None if second < 4 else 3
    frames[-1]["heroes"][0]["counters"]["last_hits"] = 3
    frames[-1]["heroes"][2]["visibility"]["radiant"] = "hidden"
    frames[-1]["heroes"][1].update(life_state=2, health=0)
    monkeypatch.setattr(source, "_frames", lambda path: iter(frames))
    cast = {**_event(case, "ABILITY", 1200), "attacker_team": None}
    hit = _event(case, "DAMAGE", 1220)
    events = [
        cast,
        hit,
        {**hit, "visible_radiant": False},
        {**hit, "target_is_illusion": True},
        {**cast, "inflictor_name": "unbound_spell"},
        {**cast, "attacker_team": 3},
        _event(case, "DAMAGE", 1360),
    ]
    native = {f["t"]: (f["tick"], f["net_tick"]) for f in frames}
    monkeypatch.setattr(source, "_event_source", lambda *args: (native, events))
    data = source.read_followup_evidence(binding, [case])[case["id"]]
    assert data["last_hit_increases"] == [
        dict(from_t=61, to_t=64, from_tick=1220, to_tick=1280, increase=1)
    ]
    assert data["last_hits"] == 1 and data["target_last_hit_by"] is None
    assert data["casts"] == [dict(t=60, tick=1200, actor="hero_0", ability="hero_0_spell")]
    assert data["casts_window_known"] and data["casts_uncertain"] == 2
    assert data["damage"] == [dict(t=61, tick=1220, attacker="hero_0", target="hero_128", value=97)]
    assert data["damage_uncertain"] == 1
    assert data["partner_state"]["alive"] is False and data["actor_state"]["alive"] is True
    assert data["opponent_state"]["hp"] is None and data["gap_end"] is None
    native[65] = native[64]
    with pytest.raises(ValueError, match="event clock"):
        source.read_followup_evidence(binding, [case])


def test_registered_build_base_range_and_ability_range():
    assert source._hero_static("npc_dota_hero_medusa") == (600, 625)
    assert source._hero_static("not_in_the_source") == (None, None)


@pytest.mark.parametrize(
    "life,hp,visible,expected",
    [
        (0, 310, True, True),
        (0, 0, True, None),
        (0, None, True, None),
        (None, 0, True, None),
        (1, 0, True, False),
        (2, 0, True, False),
        (2, 0, False, None),
    ],
)
def test_archived_flag_is_a_lossy_endpoint_not_a_death_event(life, hp, visible, expected):
    row = _hero("carry", 2, 0, 20, hp)
    row.update(life_state=life, visibility={"radiant": "visible" if visible else "hidden"})
    frame = {"heroes": {"carry": row}}
    state = source._state(frame, "carry", 2)
    assert state["alive"] is expected
    assert "death_event" not in state and "life_state" not in state
    observed = source._last_hits(frame, {"actor": "carry", "team": 2}, "actor")
    assert observed == (2 if expected is True else None)
