"""Fact projection preserves observation limits instead of inventing events."""

import copy
import json

import pytest

from dota_items.data.replay_facts import project_facts


def streams(duration=3):
    state, extras = [], []
    for second in range(duration + 1):
        heroes = []
        for player in range(10):
            heroes.append(
                {
                    "player_id": player,
                    "hero": f"npc_dota_hero_fixture_{player}",
                    "team": 2 if player < 5 else 3,
                    "hp": 500,
                    "max_hp": 600,
                    "mana": 100.5,
                    "max_mana": 200,
                    "level": 1,
                    "life_state": 0,
                    "pos": [100 + player, 200],
                    "reliable_gold": 20,
                    "unreliable_gold": 35,
                    "items": {"0": {"name": "item_boots", "cd": 0, "purchase_time": 190}},
                }
            )
        state.append({"t": second, "heroes": heroes})
        extras.append({"t": second, "creeps": [], "watchers": [], "outposts": [], "scan": {}})
    return state, extras


def project(state, extras, **kwargs):
    return project_facts(
        state,
        extras,
        match_id=123,
        patch="7.42a",
        game_build=6999,
        duration=len(extras) - 1,
        **kwargs,
    )


def test_full_window_checkpoints_and_capabilities_are_explicit():
    state, extras = streams(125)
    before = copy.deepcopy((state, extras))
    seen = []

    def observed(rows, name):
        yield from rows
        seen.append(name)

    doc = project(observed(state, "state"), extras)
    assert doc["coverage"]["checkpoint_times"] == [0, 60, 120, 125]
    assert doc["coverage"]["state_rows"] == doc["coverage"]["extras_rows"] == 126
    assert doc["coverage"]["hero_observations"] == 1260
    assert [row["player_id"] for row in doc["heroes"]] == list(range(10))
    assert doc["heroes"][0]["checkpoints"][0]["cash_balance"] == 55
    assert seen == ["state"]
    assert (state, extras) == before
    assert doc["omniscient"] is True
    for key in ("observer_safe", "training_allowed", "action_advice_allowed", "scoring_allowed"):
        assert doc[key] is False
    assert doc["diagnostics"]["quality_summary"] == {"status": "unknown"}


def test_both_iterators_are_naturally_exhausted():
    state, extras = streams()
    ended = []

    def stream(rows, name):
        yield from rows
        ended.append(name)

    project_facts(
        stream(state, "state"),
        stream(extras, "extras"),
        match_id=123,
        patch="7.42a",
        game_build=6999,
        duration=3,
    )
    assert ended == ["state", "extras"]


def test_changes_between_checkpoints_keep_the_two_observation_references():
    state, extras = streams()
    for second in (1, 2, 3):
        state[second]["heroes"][0]["level"] = 2
    state[1]["heroes"][0]["life_state"] = 1
    state[2]["heroes"][0]["life_state"] = 2
    state[3]["heroes"][0]["life_state"] = 0
    hero = project(state, extras)["heroes"][0]
    assert [row["t"] for row in hero["checkpoints"]] == [0, 3]
    assert [(r["previous_t"], r["t"], r["from"], r["to"]) for r in hero["level_changes"]] == [
        (0, 1, 1, 2)
    ]
    assert [(r["from"], r["to"]) for r in hero["life_state_changes"]] == [(0, 1), (1, 2), (2, 0)]
    assert hero["level_changes"][0]["source_refs"] == [
        {"role": "state", "data_row_index": 0, "t": 0, "pointer": "/heroes/0/level"},
        {"role": "state", "data_row_index": 1, "t": 1, "pointer": "/heroes/0/level"},
    ]


def test_hero_order_can_change_without_changing_identity_or_pointer_meaning():
    state, extras = streams()
    state[1]["heroes"].reverse()
    state[1]["heroes"][-1]["level"] = 2
    doc = project(state, extras, checkpoint_seconds=1)
    hero = doc["heroes"][0]
    assert hero["checkpoints"][1]["source_ref"]["pointer"] == "/heroes/9"
    assert hero["level_changes"][0]["source_refs"][1]["pointer"] == "/heroes/9/level"


def test_slot_movement_is_an_observed_change_and_cooldowns_are_not_item_events():
    state, extras = streams()
    state[1]["heroes"][0]["items"]["0"]["cd"] = 20
    state[1]["heroes"][0]["items"]["0"]["charges"] = 1
    for second in (2, 3):
        state[second]["heroes"][0]["items"] = {"1": {"name": "item_boots"}}
    hero = project(state, extras)["heroes"][0]
    assert len(hero["item_changes"]) == 1
    event = hero["item_changes"][0]
    assert (event["t"], event["from"], event["to"]) == (2, {"0": "item_boots"}, {"1": "item_boots"})
    assert "purchase_time" not in json.dumps(hero)
    assert "purchase" not in event and "income" not in event


def test_missing_values_remain_unknown_and_do_not_bridge_observation_gaps():
    state, extras = streams()
    unknown = state[1]["heroes"][0]
    for key in ("level", "life_state", "pos", "hp", "mana", "reliable_gold", "items"):
        unknown.pop(key)
    state[2]["heroes"][0].update(level=2, life_state=2, items={})
    state[3]["heroes"][0].update(level=3, life_state=0, items={})
    doc = project(state, extras, checkpoint_seconds=1)
    hero = doc["heroes"][0]
    checkpoint = hero["checkpoints"][1]
    for key in (
        "level",
        "life_state",
        "pos",
        "hp",
        "mana",
        "reliable_gold",
        "cash_balance",
        "items",
    ):
        assert checkpoint[key] is None
    assert hero["missing_fields"]["cash_balance"] == 1
    assert doc["diagnostics"]["missing_fields"]["hp"] == 1
    assert [(r["previous_t"], r["t"]) for r in hero["level_changes"]] == [(2, 3)]
    assert [(r["previous_t"], r["t"]) for r in hero["life_state_changes"]] == [(2, 3)]
    assert not hero["item_changes"]


def test_unknown_occupied_item_slot_is_not_empty_or_an_acquisition():
    state, extras = streams()
    state[1]["heroes"][0]["items"] = {"0": {"name": None}}
    state[2]["heroes"][0]["items"] = {"0": {"name": "item_blink"}}
    state[3]["heroes"][0]["items"] = {"0": {"name": "item_blink"}}
    hero = project(state, extras, checkpoint_seconds=1)["heroes"][0]
    assert hero["checkpoints"][1]["items"] == {"0": None}
    assert hero["missing_fields"]["item.name"] == 1
    assert not hero["item_changes"]


def test_negative_observed_balances_are_preserved_and_diagnosed():
    state, extras = streams()
    state[0]["heroes"][0].update(reliable_gold=-20, unreliable_gold=5)
    doc = project(state, extras)
    hero = doc["heroes"][0]
    assert hero["checkpoints"][0]["cash_balance"] == -15
    assert hero["negative_fields"] == {"reliable_gold": 1}
    assert doc["diagnostics"]["negative_fields"] == {"reliable_gold": 1}


def test_finite_components_whose_sum_overflows_do_not_emit_nonfinite_cash():
    state, extras = streams()
    state[0]["heroes"][0].update(reliable_gold=1e308, unreliable_gold=1e308)
    doc = project(state, extras)
    assert doc["heroes"][0]["checkpoints"][0]["cash_balance"] is None
    json.dumps(doc, allow_nan=False)


@pytest.mark.parametrize("channel", ["state", "extras"])
@pytest.mark.parametrize("damage", ["gap", "duplicate", "order", "truncated", "outside"])
def test_missing_or_reordered_seconds_are_rejected(channel, damage):
    state, extras = streams()
    target = state if channel == "state" else extras
    if damage == "gap":
        target.pop(1)
    elif damage == "duplicate":
        target[1]["t"] = 0
    elif damage == "order":
        target[1], target[2] = target[2], target[1]
    elif damage == "truncated":
        target.pop()
    else:
        target.append({**target[-1], "t": 4})
    with pytest.raises(ValueError, match="exactly 0..duration"):
        project_facts(state, extras, match_id=123, patch="7.42a", game_build=6999, duration=3)


@pytest.mark.parametrize(
    "damage", ["fewer", "duplicate_player", "hero_changed", "team_changed", "duplicate_hero"]
)
def test_ten_stable_hero_identities_are_required(damage):
    state, extras = streams()
    heroes = state[1]["heroes"]
    if damage == "fewer":
        heroes.pop()
    elif damage == "duplicate_player":
        heroes[1]["player_id"] = 0
    elif damage == "hero_changed":
        heroes[0]["hero"] = "different_hero"
    elif damage == "team_changed":
        heroes[0]["team"] = 3
    else:
        heroes[1]["hero"] = heroes[0]["hero"]
    with pytest.raises(ValueError, match="hero|identity"):
        project(state, extras)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("hp", float("nan")),
        ("mana", float("inf")),
        ("reliable_gold", True),
        ("level", True),
        ("life_state", 3),
        ("pos", [1, float("inf")]),
    ],
)
def test_invalid_known_fields_are_rejected(field, value):
    state, extras = streams()
    state[0]["heroes"][0][field] = value
    with pytest.raises(ValueError):
        project(state, extras)


def test_extras_are_counted_without_interpreting_unknown_world_fields():
    state, extras = streams()
    extras[1].pop("watchers")
    extras[2]["scan"] = None
    extras[0]["camp_claim"] = "all camps certified"
    doc = project(state, extras)
    assert doc["coverage"]["extras_missing_fields"] == {
        "creeps": 0,
        "watchers": 1,
        "outposts": 0,
        "scan": 1,
    }
    assert "camp_claim" not in json.dumps(doc)


def test_output_whitelist_excludes_accounts_player_names_and_unrequested_fields():
    state, extras = streams()
    state[0]["account_id"] = "TOP_LEVEL_SECRET"
    hero = state[0]["heroes"][0]
    hero.update(account_id="ACCOUNT_SECRET", player_name="PERSONA_SECRET", hero_id="UNVERIFIED_ID")
    hero["items"]["0"].update(owner_account_id="ITEM_SECRET", purchase_time=999999)
    extras[0]["player_name"] = "EXTRAS_SECRET"
    raw = json.dumps(project(state, extras))
    for word in ("SECRET", "account_id", "player_name", "hero_id", "purchase_time", "player_slot"):
        assert word not in raw


def test_only_the_explicit_quality_summary_is_copied():
    state, extras = streams()
    quality = {
        "status": "passed",
        "adapter_issue_count": 20,
        "state_excluded_rows": 90,
        "extras_excluded_rows": 90,
        "core_missing": {"hero.hp": 0},
        "errors": [],
    }
    doc = project(state, extras, quality_summary=quality)
    assert doc["diagnostics"]["quality_summary"] == quality
    quality["core_missing"]["hero.hp"] = 9
    assert doc["diagnostics"]["quality_summary"]["core_missing"]["hero.hp"] == 0


@pytest.mark.parametrize(
    "summary",
    [
        {"status": "passed", "account_id": 123},
        {"status": "passed", "core_missing": {"account_id": 123}},
        {"status": "passed", "adapter_issue_count": True},
        {"status": "certified"},
    ],
)
def test_quality_summary_cannot_smuggle_unrelated_fields_or_capabilities(summary):
    state, extras = streams()
    with pytest.raises(ValueError, match="quality|core missing"):
        project(state, extras, quality_summary=summary)


@pytest.mark.parametrize("value", [0, -1, True, 1.5])
def test_checkpoint_interval_requires_a_positive_integer(value):
    state, extras = streams()
    with pytest.raises(ValueError, match="checkpoint interval"):
        project(state, extras, checkpoint_seconds=value)


def test_terminal_checkpoint_is_not_duplicated_on_an_exact_minute():
    state, extras = streams(60)
    assert project(state, extras)["coverage"]["checkpoint_times"] == [0, 60]


@pytest.mark.parametrize(
    ("field", "value"),
    [("match_id", True), ("patch", "latest"), ("game_build", 0), ("duration", -1)],
)
def test_explicit_identity_and_window_parameters_are_required(field, value):
    state, extras = streams()
    args = {"match_id": 123, "patch": "7.42a", "game_build": 6999, "duration": 3}
    args[field] = value
    with pytest.raises(ValueError):
        project_facts(state, extras, **args)


@pytest.mark.parametrize("bad", [None, {}, True])
def test_nonstream_inputs_are_rejected(bad):
    _, extras = streams()
    with pytest.raises(ValueError, match="Invalid state stream"):
        project(bad, extras)


@pytest.mark.parametrize("slot", ["17", "-1", "00", 0])
def test_inventory_slot_keys_must_match_the_observed_channel_shape(slot):
    state, extras = streams()
    state[0]["heroes"][0]["items"] = {slot: {"name": "item_boots"}}
    with pytest.raises(ValueError, match="Invalid observed item slot"):
        project(state, extras)
