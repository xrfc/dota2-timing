"""Synthetic integration cases for serial-bound launch/credit timing and split isolation."""

import json
from copy import deepcopy

import pytest

from dota_items.data.carry_arrival import evaluate, fit, macro, observe, summarize
from dota_items.sources.carry_credit import adjudicate

ACTOR = "200-3"
TARGET = "40-6"
START = 62
DEATH = 74
TICK_OFFSET = 300


def launch(raw=START, launch_id=7, source=ACTOR):
    return {
        "kind": "projectile",
        "tick": raw + TICK_OFFSET,
        "wire_launch_tick": raw + TICK_OFFSET,
        "raw": raw,
        "launch_id": launch_id,
        "source_id": source,
        "source_class": "CDOTA_Unit_Hero_Luna",
        "source_team": 2,
        "source_xy": [0, 0],
        "target_xy": [400, 0],
        "target_id": TARGET,
        "target_class": "CDOTA_BaseNPC_Creep_Lane",
        "target_team": 3,
        "handle": launch_id + 100,
        "speed": 1000,
        "distance": 400,
        "travel_s": 0.4,
        "visible_to": [2, 3],
    }


def evidence():
    end_tick = DEATH + TICK_OFFSET
    death = dict(
        target_id=TARGET,
        target_team=3,
        death_tick=end_tick,
        death_raw_tick=DEATH,
        previous_alive_tick=end_tick - 1,
    )
    credit = dict(
        tick=end_tick,
        previous_tick=end_tick - 1,
        team=2,
        slot=0,
        kind="last_hit",
        hero_id=ACTOR,
        before=10,
        after=11,
        delta=1,
    )
    alert = dict(
        tick=end_tick,
        signal="gold_alert",
        kind="last_hit",
        amount=35,
        target_id=TARGET,
        target_team=3,
        hero_id=ACTOR,
        hero_team=2,
    )
    deaths = adjudicate([death], [alert], [credit])
    assert deaths[0]["status"] == "confirmed"
    unit = dict(life=0, hp=40, maximum=550, visible_to=[2, 3], team=3, xy=[400, 0])
    hero = dict(
        id=ACTOR,
        hero="CDOTA_Unit_Hero_Luna",
        human=True,
        alive=True,
        carry=True,
        ranged=True,
        team=2,
        slot=0,
        player_slot=0,
        xy=[0, 0],
        visible_to=[2, 3],
        visibility_unknown_for=[],
    )
    packets, frames = [], []
    for raw in range(150):
        target = dict(unit) if raw < DEATH else {"life": 1, "hp": 0}
        packets.append({"raw": raw, "tick": raw + TICK_OFFSET, "units": {TARGET: target}})
        if raw % 6 == 0:
            frames.append({"raw": raw, "tick": raw + TICK_OFFSET, "heroes": [dict(hero)]})
    return {
        "identity": {"match_id": 41},
        "interval_s": 1 / 30,
        "start_s": 0,
        "packets": packets,
        "heroes": frames,
        "attacks": [launch()],
        "credit": {"deaths": deaths, "counter_changes": [credit]},
    }


def single(data):
    [shot] = observe(data)["shots"]
    return shot


def test_packet_bracket_does_not_depend_on_the_prediction():
    data = evidence()
    shot = single(data)
    assert shot["status"] == "paired" and shot["carry"] is True
    assert shot["observed_s"] == pytest.approx((DEATH - START) / 30)
    assert shot["lower_s"] == pytest.approx((DEATH - 1 - START) / 30)
    assert shot["predicted_s"] == pytest.approx(0.4)
    data["attacks"][0].update(speed=200, travel_s=2.0)
    changed = single(data)
    assert changed["predicted_s"] == pytest.approx(2)
    for key in ("launch_id", "status", "lower_s", "observed_s"):
        assert changed[key] == shot[key]


def test_repeated_same_hero_launch_is_ambiguous():
    data = evidence()
    data["attacks"].append(launch(START + 1, 8))
    shots = observe(data)["shots"]
    assert len(shots) == 2 and all(s["status"] != "paired" for s in shots)


def test_visibility_is_frozen_at_launch_but_later_label_uses_replay_evidence():
    data = evidence()
    baseline = single(data)
    data["packets"][START + 2]["units"][TARGET]["visible_to"] = [3]
    assert single(data) == baseline
    data["attacks"][0]["visible_to"] = [3]
    assert observe(data)["shots"] == []


@pytest.mark.parametrize("failure", ["prior_hp", "reused_id", "gap", "mid_launch_drop"])
def test_observation_chain_is_required(failure):
    data = evidence()
    if failure == "prior_hp":
        data["packets"][START + 2]["units"][TARGET]["hp"] = 22
    elif failure == "reused_id":
        for packet in data["packets"][START + 2 :]:
            packet["units"]["40-7"] = packet["units"].pop(TARGET)
    elif failure == "gap":
        del data["packets"][START + 2 : START + 5]
    else:
        data["packets"][START]["units"][TARGET]["hp"] = 32
    assert single(data)["status"] != "paired"


@pytest.mark.parametrize("field,value", [("delta", 2), ("hero_id", "200-4"), ("slot", 4)])
def test_confirmed_credit_summary_requires_matching_counter(field, value):
    data = evidence()
    data["credit"]["deaths"][0]["counter_evidence"][0][field] = value
    assert single(data)["status"] != "paired"


@pytest.mark.parametrize(
    "field,value", [("death_tick", 375), ("death_raw_tick", 73), ("target_team", 2)]
)
def test_receipt_is_bound_to_observed_death_packet(field, value):
    data = evidence()
    data["credit"]["deaths"][0][field] = value
    assert single(data)["status"] != "paired"


def test_history_must_cover_competing_launch_lookback():
    data = evidence()
    data["packets"] = data["packets"][START - 10 :]
    assert single(data)["status"] != "paired"


def test_same_tick_hero_frame_cannot_bind_source():
    data = evidence()
    before = data["heroes"][START // 6]
    late = deepcopy(before)
    assert before["raw"] == 60
    before["heroes"][0]["id"] = "200-4"
    late.update(raw=START, tick=TICK_OFFSET + START)
    data["heroes"].insert(START // 6 + 1, late)
    assert all(s["status"] != "paired" for s in observe(data)["shots"])


def test_one_confirmed_death_cannot_have_two_receipts():
    data = evidence()
    receipt = data["credit"]["deaths"][0]
    data["credit"]["deaths"].append(deepcopy(receipt))
    with pytest.raises(ValueError):
        observe(data)


def test_duplicate_primary_hero_binding_excludes_launch():
    data = evidence()
    heroes = data["heroes"][START // 6]["heroes"]
    heroes.append(dict(heroes[0], slot=1))
    assert not observe(data)["shots"]


def test_engineering_evaluation_refuses_sealed_group():
    with pytest.raises(ValueError, match="development"):
        observe({"binding": {"split": "validation"}})


def test_distinct_competitor_is_recorded_separately_from_identity():
    data = evidence()
    other = launch(START + 1, 9, source="61-8")
    other["source_class"] = "CDOTA_BaseNPC_Creep_Lane"
    data["attacks"].append(other)
    shot = next(s for s in observe(data)["shots"] if s["launch_id"] == 7)
    assert shot["status"] == "paired" and shot["competing_launches"] == 1


def test_fold_calibration_excludes_the_whole_held_out_fold():
    original = observe(evidence())
    matches = [dict(deepcopy(original), match_id=i) for i in range(100, 110)]
    rows = evaluate(matches)["groups"]["all"]["matches"]
    assert {r["match_id"] for r in rows} == set(range(100, 110))
    for r in rows:
        assert set(r["train_ids"]) == {
            other["match_id"] for other in rows if other["fold"] != r["fold"]
        }
    target = rows[0]
    changed = deepcopy(matches)
    held_ids = {r["match_id"] for r in rows if r["fold"] == target["fold"]}
    for match in changed:
        if match["match_id"] in held_ids:
            match["shots"][0]["observed_s"] += 0.1
    revised = evaluate(changed)["groups"]["all"]["matches"]
    for a, b in zip(rows, revised, strict=True):
        if a["match_id"] in held_ids:
            assert (a["bias_s"], a["constant_s"]) == (b["bias_s"], b["constant_s"])


def test_frozen_model_roundtrip_and_match_equal_macro():
    # Single training shot biased by +0.1 s; test errors should use this same frozen correction.
    training = observe(evidence())
    training["shots"][0]["observed_s"] = 0.5
    frozen = fit({training["match_id"]: training})
    saved = json.dumps(frozen, sort_keys=True, allow_nan=False)
    restored = json.loads(saved)
    test_a = dict(deepcopy(training), match_id=71)
    test_b = dict(deepcopy(training), match_id=72)
    test_b["shots"][0].update(observed_s=0.2, competing_launches=1, carry=False)
    test_b["shots"].append(dict(test_b["shots"][0], launch_id=8, target_id="50-2"))
    first = summarize(test_a, restored)
    second = summarize(test_b, restored)
    assert first == summarize(test_a, frozen)
    assert json.dumps(restored, sort_keys=True, allow_nan=False) == saved
    assert first["groups"]["all"]["metrics"]["corrected"]["mae_s"] == pytest.approx(0)
    assert first["groups"]["competition"]["n"] == 0 and second["groups"]["carry"]["n"] == 0
    overall = macro({71: first, 72: second})["groups"]
    assert overall["all"]["scored_matches"] == 2
    assert overall["all"]["n"] == overall["all"]["launches"] == 3
    assert overall["all"]["metrics"]["corrected"]["mae_s"] == pytest.approx(0.15)
    assert overall["all"]["corrected_mae_wins_over_raw"] == 1
    assert overall["competition"]["scored_matches"] == 1
    assert overall["carry"]["scored_matches"] == 1


def test_frozen_application_rejects_training_reuse_and_mismatched_keys():
    game = observe(evidence())
    mid = game["match_id"]
    with pytest.raises(ValueError, match="identity"):
        fit({mid + 1: game})
    frozen = json.loads(json.dumps(fit({mid: game})))
    with pytest.raises(ValueError, match="training"):
        summarize(game, frozen)
    held = dict(game, match_id=mid + 1)
    score = summarize(held, frozen)
    with pytest.raises(ValueError, match="identity"):
        macro({mid: score})


def test_known_followup_binding_and_missing_speed_keep_endpoint_in_coverage():
    from dota_items.data.carry_arrival import VALIDATION_PROTOCOL

    game = evidence()
    game["binding"] = {"split": "validation", "protocol_sha256": VALIDATION_PROTOCOL}
    game["attacks"][0]["speed"] = None
    observed = observe(game)
    [shot] = observed["shots"]
    assert shot["status"] == "paired" and shot["predicted_s"] is None
    summary = summarize(observed, fit({}))
    group = macro({observed["match_id"]: summary})["groups"]["all"]
    assert (group["launches"], group["n"], group["statuses"]) == (1, 0, {"paired": 1})


def test_gap_earlier_than_launch_can_hide_a_conflicting_launch():
    game = evidence()
    del game["packets"][START - 12 : START - 9]
    assert single(game)["status"] == "incomplete_lookback"


def test_death_with_no_clock_advance_cannot_determine_endpoint():
    game = evidence()
    game["packets"][DEATH]["raw"] -= 1
    assert single(game)["status"] == "unresolved_pause_order"
