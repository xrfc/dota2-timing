"""Checks for the through-going lane timeline and visible target transitions."""

from copy import deepcopy

import pytest

from dota_items.data.lane_transition import END, START, build_review

ACTOR = "npc_dota_hero_monkey_king"


def damage(second, *, kind="lane", visible=True, tick=None):
    tick = second * 30 if tick is None else tick
    return {
        "time": second,
        "source_tick": tick,
        "source_ref": f"combat@{tick}",
        "payload": {
            "log_type": "DAMAGE",
            "tick": tick,
            "attacker_name": ACTOR,
            "damage_source_name": ACTOR,
            "attacker_is_hero": True,
            "attacker_team": 2,
            "attacker_is_illusion": False,
            "attacker_is_illusion_present": True,
            "inflictor_name": "",
            "value": 20,
            "visible_radiant": visible,
            "target_name": "npc_dota_neutral_kobold"
            if kind == "neutral"
            else "npc_dota_creep_badguys_melee",
            "target_team": 4 if kind == "neutral" else 3,
        },
    }


def visible(second, pid, state):
    return {
        "time": second,
        "source_tick": second * 30,
        "source_ref": f"visible@{second}:{pid}",
        "payload": {
            "player_id": pid,
            "entity_index": pid + 100,
            "entity_serial": 3,
            "hero_name": ACTOR if pid == 0 else "npc_dota_hero_luna",
            "radiant_state": state,
            "dire_state": "visible",
        },
    }


def inputs():
    player = {
        "hero_id": 114,
        "player_slot": 0,
        "position_log": [
            dict(time=t, source_tick=30 * t, x=t, y=1, source_ref=f"pos@{t}")
            for t in range(START, END + 1)
        ],
        "economy_log": [
            dict(time=t, source_tick=30 * t, last_hits=60) for t in range(START, END + 1)
        ],
    }
    enemy = dict(deepcopy(player), player_slot=128, hero_id=48)
    return {
        "match_id": 9,
        "duration": END,
        "players": [player, enemy],
        "context": {
            "channels": {
                "hero_visibility_events": [
                    visible(START, 0, "visible"),
                    visible(START, 5, "visible"),
                    visible(601, 5, "hidden"),
                ],
                "combat_log": [
                    damage(598),
                    damage(600, kind="neutral", visible=None),
                    damage(640, kind="neutral"),
                    damage(902),
                ],
            }
        },
    }


def test_continuous_and_visibility_cutoff():
    review = build_review(inputs(), 0)
    assert [row["second"] for row in review["samples"]] == list(range(START, END + 1))
    assert review["omitted_damage_events"] == 1
    assert [(r["previous"]["second"], r["current"]["second"]) for r in review["transitions"]] == [
        (598, 640),
        (640, 902),
    ]
    enemy = next(c["enemies"][0] for c in review["perspectives"] if c["second"] == 660)
    assert enemy["visibility"] == "hidden" and enemy["last_seen"]["time"] == 600
    assert enemy["last_seen"]["x"] == 600


def test_ambiguous_order_and_wrong_attacker():
    data = inputs()
    events = data["context"]["channels"]["combat_log"]
    events.append(damage(640))
    events.append(damage(800, kind="neutral"))
    events[-1]["payload"]["attacker_is_illusion_present"] = False
    assert not build_review(data, 0)["transitions"]


@pytest.mark.parametrize("mode", ["gap", "duplicate", "misaligned", "wrong_hero"])
def test_ambiguous_samples_or_identity_fail(mode):
    data = inputs()
    econ = data["players"][0]["economy_log"]
    if mode == "gap":
        econ.pop(23)
    elif mode == "duplicate":
        econ.append(econ[2])
    elif mode == "misaligned":
        econ[99]["source_tick"] += 1
    else:
        data["context"]["channels"]["hero_visibility_events"][-1]["payload"]["hero_name"] = ACTOR
    with pytest.raises(ValueError):
        build_review(data, 0)
