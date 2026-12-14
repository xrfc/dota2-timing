from copy import deepcopy

from dota_items.data.lane_trade_waves import build_lane_trade_waves

ROSTER = {f"hero_{team}_{slot}": (team, slot) for team in (2, 3) for slot in range(5)}
ACTOR, PARTNER, OPPONENT, HIDDEN = "hero_2_0", "hero_2_1", "hero_3_0", "hero_3_1"


def unit(team, x, *, index, health=500):
    return {
        "x": 16384 + x,
        "y": 16384 - 4000,
        "team": team,
        "entity_index": index,
        "entity_serial": 1,
        "class_name": "CDOTA_BaseNPC_Creep_Lane",
        "unit_name": "npc_dota_creep_badguys_ranged",
        "health": health,
        "max_health": 500,
        "life_state": 0,
        "visibility": {"radiant": "visible", "dire": "visible"},
    }


def frame(t):
    heroes = []
    for index, (name, (team, _)) in enumerate(ROSTER.items()):
        x = {ACTOR: 200, PARTNER: 400, OPPONENT: 450}.get(name, -7000)
        row = unit(team, x, index=index)
        row.update(
            hero=name, mana=74, max_mana=200, counters={"last_hits": 3 if name == ACTOR else 0}
        )
        if name == HIDDEN:
            row["visibility"]["radiant"] = "visible" if t == 10 else "hidden"
            row["x"] = 16384 + t
        heroes.append(row)
    target = unit(3, 100, index=14, health=70 if t >= 30 else 350)
    return {
        "t": t,
        "tick": 100 * t,
        "net_tick": 100 * t + 2,
        "status": "observed",
        "heroes": heroes,
        "units": [unit(2, 150, index=13), target],
    }


def damage(tick, **changes):
    return {
        "log_type": "DAMAGE",
        "tick": tick,
        "t": tick // 100,
        "attacker_name": ACTOR,
        "target_name": OPPONENT,
        "attacker_team": 2,
        "target_team": 3,
        "visible_radiant": True,
        "value": 52,
        **{f"{side}_is_hero": True for side in ("target", "attacker")},
        **{f"{side}_is_illusion": False for side in ("target", "attacker")},
        **{
            f"{side}_is_{kind}_present": True
            for side in ("target", "attacker")
            for kind in ("hero", "illusion")
        },
        **changes,
    }


def test_case_uses_team_view_and_reveal_uses_half_open_tick_interval():
    frames = [frame(t) for t in range(39)]
    frames[38]["heroes"][0]["counters"]["last_hits"] += 2
    frames[36]["units"][1].update(life_state=1, health=0)
    events = [
        damage(2999),
        damage(3000),
        damage(3799),
        damage(3800),
        damage(3100, attacker_is_illusion=True),
        damage(3100, target_is_illusion_present=False),
        damage(3100, visible_radiant=None),
    ]
    ((case, result),) = build_lane_trade_waves(frames, ROSTER, events)
    assert (case["actor"], case["partner"], case["t"]) == (ACTOR, PARTNER, 30)
    assert (case["actor_lh"], case["partner_lh"]) == (3, 0)
    assert case["target"] == "14-1"
    assert case["frames"][0]["t"] == 0
    current = case["frames"][-1]
    assert current["t"] == 30
    assert len(current["enemies"]) == 5
    actor = next(row for row in current["heroes"] if row["id"] == ACTOR)
    assert (actor["mana"], actor["max_mana"]) == (74, 200)
    assert HIDDEN not in {hero["id"] for hero in current["heroes"]}
    hidden = next(row for row in current["enemies"] if row["id"] == HIDDEN)
    assert hidden == {"id": HIDDEN, "status": "hidden", "last": {"x": 10, "y": -4000, "t": 10}}
    earliest = next(row for row in case["frames"][0]["enemies"] if row["id"] == HIDDEN)
    assert earliest["last"] is None
    assert result["last_hits"] == 2
    assert [row["t"] for row in result["damage"]] == [30, 37]
    assert result["damage_uncertain"] == 2
    assert result["target_state"] == {"status": "dead", "t": 36, "hp": None}


def test_decision_is_identical_under_absent_exchange_and_missing_outcome():
    frames = [frame(t) for t in range(39)]
    (complete,) = build_lane_trade_waves(frames, ROSTER, [])
    (cut,) = build_lane_trade_waves(frames[:31], ROSTER, [damage(3000)])
    assert cut[0] == complete[0]
    assert complete[1]["last_hits"] == 0 and complete[1]["damage"] == []
    assert complete[1]["damage_window_known"] is True
    assert cut[1]["damage_window_known"] is False
    assert cut[1]["last_hits"] is None
    assert cut[1]["target_state"]["status"] == "unobserved"


def test_hidden_units_and_retrospective_farm_role_cannot_enable_case():
    frames = [frame(t) for t in range(39)]
    frames[30]["heroes"][0]["counters"]["last_hits"] = 0
    frames[30]["units"][1]["visibility"]["radiant"] = "hidden"
    for f in frames[31:]:
        f["heroes"][5]["visibility"]["radiant"] = "unknown"
    assert build_lane_trade_waves(frames, ROSTER, []) == []
    for f in frames:
        f["heroes"][0]["counters"]["last_hits"] = 0
        f["heroes"][5]["visibility"]["radiant"] = "visible"
    assert build_lane_trade_waves(frames, ROSTER, []) == []


def test_deduplicates_local_group_and_separates_reused_entity_indices():
    frames = [frame(t) for t in range(90)]
    for f in frames[65:]:
        for creep in f["units"]:
            creep["entity_serial"] += 1
    first, second = build_lane_trade_waves(frames, ROSTER, [])
    assert [(case["target"], case["t"]) for case, _ in (first, second)] == [
        ("14-1", 30),
        ("14-2", 65),
    ]
    changed = deepcopy(frames)
    for f in changed[65:]:
        f["units"][0]["entity_serial"] = 1
    assert len(build_lane_trade_waves(changed, ROSTER, [])) == 1


def test_seeing_different_entity_with_same_index_does_not_reveal_death():
    frames = [frame(t) for t in range(39)]
    for f in frames[31:]:
        f["units"][1].update(entity_serial=2, life_state=1, health=0)
    ((_, result),) = build_lane_trade_waves(frames, ROSTER, [])
    assert result["target_state"]["status"] == "unobserved"


def test_history_crop_stays_at_then_visible_heroes_and_flagbearer_identity():
    frames = [frame(t) for t in range(39)]
    for f in frames:
        f["units"][1]["unit_name"] = "npc_dota_creep_badguys_flagbearer"
    frames[0]["heroes"][0]["x"] = 16384 + 7000
    frames[0]["units"].append(unit(2, 7000, index=99))
    # Missing own position at -20 uses only the then visible partner, also absent here.
    for hero in frames[10]["heroes"][:2]:
        hero["visibility"]["radiant"] = "unknown"
    ((case, _),) = build_lane_trade_waves(frames, ROSTER, [])
    assert [row["id"] for row in case["frames"][0]["creeps"]] == ["99-1"]
    assert not case["frames"][1]["creeps"]
    assert (
        next(row for row in case["frames"][-1]["creeps"] if row["id"] == case["target"])["kind"]
        == "flagbearer"
    )
