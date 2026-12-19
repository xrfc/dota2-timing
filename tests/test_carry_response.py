"""The numbered team is a synthetic classroom observer. No replay data here."""

import json
from copy import deepcopy

import pytest

from dota_items.data.carry_journey_map import Track
from dota_items.data.carry_macro_evidence import Observations
from dota_items.data.carry_response import freeze, review
from dota_items.data.carry_response_choices import choose
from dota_items.data.carry_response_context import _visible_goals
from dota_items.data.carry_response_route import opportunity
from dota_items.workflow.carry_response_examples import (
    DIVIDED,
    PATIENT,
    SHIFT,
    STOPS,
    URGENT,
    _event,
    _tower,
    example,
)

ACTOR = "fake-0"
ALLY = "fake-1"


@pytest.fixture(scope="module")
def book():
    return review(*example())


def _track(frames, events):
    return Track(Observations(frames, events), frames, events, ACTOR)


def _pause(frames, events, t, at=None):
    track = _track(frames, events)
    return freeze(track, frames, next(r for r in track.alerts if r[0] == t), at or t)


def test_every_initial_alert_including_non_qualifying_side(book):
    good, abstain = book["teams"]
    assert good["role"]["gap"] == 25
    assert abstain["role"]["status"] == "small_gap" and not abstain["cases"]
    assert [s["alert"]["at"] for s in good["cases"]] == list(STOPS)
    assert good["summary"]["alerts"] == sum(good["summary"]["actions"].values()) == len(STOPS)
    raw = json.dumps(book, allow_nan=False)
    for token in (
        "fake-",
        "npc_",
        "player_slot",
        "tick",
        "entity_",
        "resource_index",
        "account",
        "handle",
        '"x":',
        '"y":',
    ):
        assert token not in raw


def test_equal_income_and_arrival_opposite_tactical_conclusions(book):
    calm, fast, urgent, other, shift = book["teams"][0]["cases"]
    for row in calm, urgent, shift:
        a = row["actual"]
        assert a["motion"]["fixed"] - row["alert"]["at"] == 14
        assert a["line"]["cohort"] == {"initial": 3, "seen_dead": 3}
        assert a["line"]["evidence"] == "struck"
        assert sum(p["gold"] for p in a["line"]["payments"]) == 102
        assert a["pattern"] == "farm_then_close"
        assert a["during"]["difference"] == 4
    assert calm["assessment"] == "fits_brief"
    assert urgent["assessment"] == shift["assessment"] == "review_farm"
    assert urgent["alert"]["choice"]["goals"] == ["defend"]
    assert fast["alert"]["travel"]["trip"]["via"] == "tower"
    assert fast["assessment"] == "early_cast"
    assert fast["actual"]["motion"]["fixed"] == URGENT + 4
    assert fast["actual"]["shared"]["first_hit"] == URGENT + 5
    assert other["alert"]["choice"]["goals"] == ["local_own"]
    assert other["contact"]["at"] == DIVIDED + 4
    assert other["assessment"] == "trade"
    assert shift["alert"]["choice"]["direction"] == "brief"
    assert shift["changes"][0]["at"] == SHIFT + 2 and shift["changes"][0]["later_hits"] == 1


def test_delay_is_not_credited_to_the_teammate_as_survival_time(book):
    calm, fast, urgent, other, _ = book["teams"][0]["cases"]
    choice = calm["alert"]["choice"]
    assert choice["waits"] == [
        {"clock": 6, "normal": None, "stress": None},
        {"clock": 12, "normal": 2, "stress": 0},
        {"clock": 20, "normal": 6, "stress": 6},
    ]
    assert other["contact"]["choice"]["remaining"] == 16
    assert fast["alert"]["travel"]["trip"]["scroll"]["times"] == [3, 5]
    assert urgent["alert"]["travel"]["trip"]["via"] == "walk"


def test_no_future_hit_income_or_role_proxy_in_a_pause(book):
    _, f, e = example()
    reference = book["teams"][0]["cases"][0]["alert"]
    for s in range(PATIENT + 1, PATIENT + 22):
        f[s]["heroes"][ALLY].update(health=1, x=17000)
        f[s]["heroes"][ACTOR]["movement"].update(speed=0, state=1)
    f[900]["heroes"][ACTOR]["counters"]["last_hits"] = 0
    e = [ev for ev in e if ev["t"] < PATIENT] + [_event(PATIENT, 6, 1)]
    assert _pause(f, e, PATIENT) == reference


def test_hidden_history_enemies_structures_and_units_cannot_change_choice(book):
    _, f, e = example()
    for s in range(PATIENT - 8, PATIENT + 1):
        f[s]["heroes"]["fake-7"].update(x=16384 + 2100, y=16384, health=1)
        hidden = _tower(911, 2100, 1 if s == PATIENT else 2000)
        hidden["visibility"]["radiant"] = "hidden"
        f[s]["objectives"].append(hidden)
    extra = deepcopy(f[PATIENT]["units"][0])
    extra.update(entity_index=880, visibility=dict(radiant="unknown", dire="visible"))
    f[PATIENT]["units"].append(extra)
    assert _pause(f, e, PATIENT) == book["teams"][0]["cases"][0]["alert"]


def test_missing_hp_is_not_no_loss_and_ally_cannot_be_replaced():
    _, f, e = example()
    f[PATIENT - 2]["heroes"][ALLY]["max_health"] = 1100
    v = _pause(f, e, PATIENT)
    assert v["ally"]["loss"] is None and v["ally"]["loss_status"] == "capacity"
    assert v["choice"]["direction"] == "recheck"
    f[PATIENT + 1]["heroes"][ALLY]["entity_serial"] = 7
    with pytest.raises(ValueError, match="original teammate"):
        _pause(f, e, PATIENT, PATIENT + 2)


def test_ally_can_close_on_actor_before_actor_moves():
    h, f, e = example()
    for s in range(PATIENT + 2, PATIENT + 22):
        f[s]["heroes"][ALLY]["x"] = 16384 - 1600
    row = review(h, f, e)["teams"][0]["cases"][0]
    a = row["actual"]
    assert a["motion"]["moving"] == PATIENT + 2 and a["motion"]["fixed"] == PATIENT + 14
    assert a["pattern"] == "met_during_farm"
    assert a["shared"]["ally"] == "ally_elsewhere"
    assert [p["at"] for p in a["line"]["payments"]] == [PATIENT]


def test_money_at_contact_without_same_class_damage_is_not_proof():
    h, f, e = example()
    e = [ev for ev in e if not (PATIENT <= ev["t"] < PATIENT + 5 and ev["log_type"] == "DAMAGE")]
    row = review(h, f, e)["teams"][0]["cases"][0]
    assert row["actual"]["line"]["evidence"] == "proximity"
    assert row["actual"]["pattern"] == "late_advance"
    assert row["assessment"] != "fits_brief"


def test_gone_is_not_dead_and_payment_after_alert_does_not_select_contact():
    h, f, e = example()
    for s in range(PATIENT + 1, PATIENT + 7):
        f[s]["units"] = [u for u in f[s]["units"] if u["life_state"] == 0]
    keep = [ev for ev in e if ev["log_type"] != "GOLD"]
    case = review(h, f, keep)["teams"][0]["cases"][0]
    assert case["contact"]["at"] == PATIENT
    assert case["actual"]["line"]["cohort"]["seen_dead"] == 0
    assert case["actual"]["line"]["payments"] == []
    assert case["actual"]["line"]["balance"]["status"] != "balanced"


def test_identifier_collision_and_hidden_goal_loss():
    _, f, e = example()
    f[URGENT - 1]["objectives"][1]["visibility"]["radiant"] = "hidden"
    v = _pause(f, e, URGENT)
    assert "defend" not in v["choice"]["goals"]
    assert "contact_own" in v["choice"]["goals"]
    f[URGENT]["objectives"].append(_tower(71, 800, 50))
    with pytest.raises(ValueError, match="Conflicting"):
        _visible_goals(f[URGENT], 2)


def test_far_goal_and_contested_boss_are_distinct():
    _, f, e = example()
    for s in range(PATIENT - 4, PATIENT + 1):
        boss = _tower(790, 2100, 150 if s == PATIENT else 170)
        boss.update(team=4, class_name="CDOTA_Unit_Roshan")
        f[s]["objectives"].extend((boss, _tower(800, -5400, 1550 if s == PATIENT else 1800)))
    v = _pause(f, e, PATIENT)
    assert v["choice"]["goals"] == ["boss", "other_own"]
    assert v["choice"]["direction"] == "support"
    with pytest.raises(ValueError, match="outside"):
        choose(v, PATIENT - 20)


def test_missing_actor_close_and_observation_end_are_preserved():
    h, f, e = example()
    f[PATIENT]["heroes"][ACTOR]["visibility"]["radiant"] = "unknown"
    f[URGENT]["heroes"][ACTOR]["x"] = 16384 + 950
    e.append(_event(1497, 5, 1))
    items = review(h, f, e)["teams"][0]["cases"]
    assert items[0]["alert"]["travel"] is None
    assert items[0]["actual"]["pattern"] == "unlocated"
    assert items[1]["actual"]["pattern"] == "on_site"
    assert items[-1]["actual"]["pattern"] == "truncated"
    assert items[-1]["assessment"] == "incomplete"


def test_opportunity_requires_unbroken_team_contact():
    _, f, e = example()
    t = DIVIDED
    f[t + 1]["heroes"][ALLY]["visibility"]["radiant"] = "unknown"
    track = _track(f, e)
    assert opportunity(track, track.alerts[3]) == (None, "interrupted")


def test_late_lane_cannot_explain_a_window_already_lost():
    h, f, e = example()
    units = f[DIVIDED + 4]["units"]
    for d in range(-4, 22):
        frame = f[DIVIDED + d]
        frame["objectives"] = frame["objectives"][:1]
        frame["heroes"][ACTOR]["x"] = 16384 - 2100
        frame["heroes"][ALLY]["health"] = 300
        frame["units"] = []
    f[DIVIDED + 17]["units"] = [dict(u, x=16384 - 2100) for u in units]
    case = review(h, f, e)["teams"][0]["cases"][3]
    assert case["alert"]["choice"]["direction"] == "support"
    assert case["contact"]["choice"]["remaining"] == 3
    assert case["assessment"] == "window_closed"


def test_money_after_the_turn_is_not_an_extra_hit():
    h, f, e = example()
    e = [ev for ev in e if not (ev["t"] == SHIFT + 4 and ev["log_type"] == "DAMAGE")]
    case = review(h, f, e)["teams"][0]["cases"][-1]
    (change,) = case["changes"]
    assert change["later_gold"] > 0 and change["later_hits"] == 0 and change["same_hits"] == 1
    assert case["actual"]["until_hit"]["end"] == SHIFT + 2
    assert case["actual"]["during"]["end"] == SHIFT + 4
    assert case["assessment"] == "recheck_release"
