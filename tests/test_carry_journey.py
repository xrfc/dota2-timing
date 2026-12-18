"""Independent exercise invariants, including the difference between evidence and intent."""

import json

import pytest

from dota_items.data.carry_journey import review
from dota_items.data.carry_journey_context import compare_farms, leg
from dota_items.data.carry_journey_map import Track, ratio
from dota_items.data.carry_journey_proof import homes, reconcile, responses
from dota_items.data.carry_macro_evidence import Observations
from dota_items.workflow.carry_journey_examples import _event, example

P = "fake-0"


def _track(frames, events):
    return Track(Observations(frames, events), frames, events, P)


@pytest.fixture(scope="module")
def journey():
    return review(*example())


def test_unqualified_side_cannot_fall_back_to_the_top_earner(journey):
    a, b = journey["teams"]
    assert a["role"]["status"] == "qualified"
    assert b["role"]["status"] == "small_gap" and b["route"] is None
    assert [x["role"]["gap"] for x in (a, b)] == [25, 24]
    raw = json.dumps(journey, allow_nan=False)
    for forbidden in (
        "fake-",
        "npc_",
        "player_slot",
        "entity_",
        "account",
        "resource_index",
        "tick",
    ):
        assert forbidden not in raw


def test_each_second_and_payment_is_used_once(journey):
    route = journey["teams"][0]["route"]
    spans = route["spans"]
    assert [t for s in spans for t in range(s["start"], s["end"])] == list(range(600, 1500))
    assert route["coverage"]["statuses"] == {"located": 872, "dead": 25, "unobserved": 3}
    windows = route["ledger"]["windows"]
    assert [t for w in windows for t in range(w["start"], w["end"])] == list(range(600, 1499))
    assert all(w["status"] == "balanced" for w in windows)
    receipts = route["ledger"]["receipts"]
    assert sum(s["linked"] for s in spans) == len(receipts) == 29
    assert sorted(i for s in route["stages"] for i in s["receipts"]) == list(range(29))
    assert all(p["contact"] == p["damage"] == p["paid"] for p in receipts)
    assert all(p["front"] for p in receipts if p["kind"] == "creep")
    assert route["stages"][-1]["after"]["status"] == "truncated"


def test_visit_switch_zone_support_and_respawn_have_distinct_proofs(journey):
    route = journey["teams"][0]["route"]
    stages = route["stages"]
    assert [s["kind"] for s in stages[:5]] == ["creep", "neutral", "neutral", "creep", "support"]
    assert (stages[0]["start"], stages[0]["last"]) == (604, 606)
    assert stages[1]["resource_change"]["relation"] == "near"
    assert stages[2]["resource_change"]["relation"] == "zone"
    assert stages[4]["snapshot"]["at"] == 660
    assert stages[4]["snapshot"]["alert_age"] == 0
    assert stages[4]["start"] == 666
    assert [x["kind"] for x in route["visits"]] == ["refill", "respawn"]
    assert route["visits"][0]["hp"] == 77 and route["visits"][0]["mana"] == 92
    assert stages[6]["leg"]["status"] == "jump"
    assert stages[6]["snapshot"]["at"] == 679
    assert stages[6]["snapshot"]["hp"] == 23
    assert stages[7]["resource_change"]["relation"] == "jump"
    assert stages[13]["leg"]["status"] == "life"
    assert stages[13]["pause_reason"] == "resumed"
    assert stages[14]["resource_change"]["relation"] == "life"
    assert stages[16]["leg"]["status"] == "gap"
    assert stages[16]["snapshot"]["at"] == 960
    assert route["bookmarks"] == {"switch": 2, "zone": 3, "support": 5, "refill": 7, "respawn": 14}


def test_signal_arrival_shared_damage_and_staying_are_distinct(journey):
    signals = journey["teams"][0]["route"]["signals"]
    a, b, c = signals
    assert a["status"] == "near_then_damage"
    assert a["shared"] == dict(ally="ally_present", actor_hit_enemy=True, ally_hit_again=False)
    assert a["before"]["amounts"] == {"creep": 36, "neutral": 0}
    assert a["after"]["amounts"] == {"creep": 0, "neutral": 0}
    assert b["status"] == "not_seen_near" and b["after"]["amounts"]["creep"] == 108
    assert c["status"] == "already_near" and c["entry"] is None


def test_displaced_ally_is_not_a_shared_fight():
    _, frames, events = example()
    frames[666]["heroes"]["fake-1"]["x"] += 3000
    resp = responses(_track(frames, events))[0]
    assert resp["status"] == "near_then_damage"
    assert resp["shared"]["ally"] == "ally_elsewhere"
    assert resp["shared"]["actor_hit_enemy"] is None
    frames[666]["heroes"]["fake-1"]["visibility"]["radiant"] = "unknown"
    assert responses(_track(frames, events))[0]["shared"]["ally"] == "ally_interrupted"


def test_hidden_and_later_events_cannot_change_the_pause():
    _, frames, events = example()
    before = _track(frames, events)
    # Move an unseen opponent, insert a hidden farm target and change the later support hit.
    frames[660]["heroes"]["fake-6"]["x"] = frames[660]["heroes"][P]["x"]
    frames[660]["heroes"]["fake-6"]["y"] = frames[660]["heroes"][P]["y"]
    target = frames[604]["units"][0].copy()
    target.update(visibility={"radiant": "hidden"}, team=3)
    frames[660]["units"].append(target)
    for e in events:
        if e["t"] == 668:
            e["visible_radiant"] = False
    frames[670]["heroes"][P]["health"] = 4
    events.append(_event(660, 5, 0))
    after = _track(frames, sorted(events, key=lambda e: e["tick"]))
    assert before.context(660) == after.context(660)
    assert before.context(661)["recent_hits"] == 0 < after.context(661)["recent_hits"]
    assert after.context(670)["hp"] == 0.4
    assert responses(after)[0]["status"] == "near_only"
    assert responses(before)[0]["status"] == "near_then_damage"


def test_sightings_expire_and_the_nearest_choice_requires_current_vision():
    _, frames, events = example()
    for t in (604, 605):
        frames[t]["heroes"]["fake-5"].update(x=16384 + 3400, y=16384 - 4100)
    frames[604]["heroes"]["fake-5"]["visibility"]["radiant"] = "visible"
    for row in frames[605]["units"]:
        if row["team"] == 4:
            row["visibility"]["radiant"] = "hidden"
    actor = _track(frames, events)
    assert actor.context(604)["threats"] == 1
    at = actor.context(605)
    assert at["last_seen_age"] == 1 and at["threats"] == 0
    assert at["nearest"]["neutral"] is None
    assert actor.context(630)["last_seen_age"] is None
    assert "hero" not in json.dumps(at)


def test_only_real_recovery_after_arrival_counts():
    _, frames, events = example()
    for t in range(683, 698):
        frames[t]["heroes"][P]["mana"] = 1
        frames[t]["heroes"][P]["health"] = 500
    frames[697]["heroes"][P]["health"] = 549
    assert homes(_track(frames, events))[0]["kind"] == "fountain"
    frames[697]["heroes"][P]["health"] = 550
    assert homes(_track(frames, events))[0]["kind"] == "refill"
    frames[692]["heroes"][P]["max_health"] = 1300
    visit = homes(_track(frames, events))[0]
    assert visit["kind"] == "fountain" and visit["hp"] is None
    assert ratio((1, 3000)) > 0 and ratio(None) is None


def test_no_home_inference_from_base_coordinates_or_a_missing_sample():
    _, frames, events = example()
    frames[682]["fountains"] = []
    assert homes(_track(frames, events))[0]["arrival"] == "unknown"
    for f in frames.values():
        f["fountains"] = []
    assert homes(_track(frames, events)) == []


def test_a_cast_needs_one_continuous_preceding_record():
    _, frames, events = example()
    jumps = _track(frames, events).jumps()
    assert len(jumps) == 1 and jumps[0]["cast"] == 679
    tp = next(e for e in events if e["log_type"] == "ITEM")
    events.append(tp.copy())
    assert _track(frames, sorted(events, key=lambda e: e["tick"])).jumps()[0]["cast"] is None
    events.pop()
    tp["attacker_is_illusion_present"] = False
    assert _track(frames, events).jumps()[0]["cast"] is None


def test_unbalanced_ledger_with_a_valid_second_channel_is_conservative():
    _, frames, events = example()
    for t in range(614, 1500):
        frames[t]["heroes"][P]["counters"]["neutral"] += 1
    ledger = reconcile(_track(frames, events), events)
    first = ledger["windows"][0]
    assert first["creep"]["status"] == "matched"
    assert first["neutral"] == dict(status="amount_differs", delta=57, packets=56)
    assert {r["status"] for r in ledger["receipts"] if r["paid"] < 630} == {"amount_differs"}
    assert all(r["status"] == "linked" for r in ledger["receipts"] if r["paid"] >= 630)


@pytest.mark.parametrize("age,expected", [(6, "linked"), (7, "unlocated")])
def test_contact_ceiling_is_inclusive_and_cannot_cross_gaps(age, expected):
    _, frames, events = example()
    last = frames[629 - age]
    unit = next(u for u in last["units"] if u["team"] == 4)
    unit.update(x=last["heroes"][P]["x"] + 650, y=last["heroes"][P]["y"])
    for t in range(629 - age + 1, 630):
        frames[t]["units"] = []
    receipt = reconcile(_track(frames, events), events)["receipts"][3]
    assert receipt["paid"] == 629 and receipt["status"] == expected
    frames[628]["heroes"][P]["visibility"]["radiant"] = "unknown"
    assert reconcile(_track(frames, events), events)["receipts"][3]["status"] == "unlocated"


def test_later_damage_cannot_strengthen_a_payment_and_last_second_is_open():
    _, frames, events = example()
    events[0]["tick"] = 604 * 30 + 3
    events.append(dict(_event(1499, 0, 0, "GOLD"), value=50, gold_reason=13))
    events.sort(key=lambda e: e["tick"])
    ledger = reconcile(_track(frames, events), events)
    assert ledger["receipts"][0]["damage"] is None
    assert ledger["receipts"][-1]["status"] == "truncated"


def test_same_target_and_teleport_are_not_continuous_zone_changes():
    _, frames, events = example()
    actor = _track(frames, events)
    a = dict(last=613, farm=["neutral"], number=2)
    b = dict(start=629, farm=["neutral"])
    assert compare_farms(actor, a, b)["relation"] == "zone"
    old = actor.views[613].resources["neutral"]
    actor.views[629].resources["neutral"][:] = old
    assert compare_farms(actor, a, b)["relation"] == "overlap"
    assert leg(actor, 670, 716)["status"] == "jump"
    assert leg(actor, 860, 900)["status"] == "life"
    assert leg(actor, 950, 960)["status"] == "gap"


def test_a_path_loop_is_not_a_change_of_area():
    _, frames, events = example()
    actor = _track(frames, events)
    a = dict(last=736, farm=["neutral"], number=8)
    b = dict(start=765, farm=["neutral"])
    assert compare_farms(actor, a, b)["relation"] == "return"
