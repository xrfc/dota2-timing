"""Evidence, concurrent tasks, continuity and deliberately misleading long routes."""

from copy import deepcopy

import pytest
from carry_pace_lab import first, gap, row, world, x

from dota_items.data.carry_pace_activity import activity, observe
from dota_items.data.carry_pace_decisions import Links, _returning
from dota_items.data.carry_pace_interruptions import examine, shortlist
from dota_items.data.carry_pace_intervals import split_totals
from dota_items.data.carry_relay_wave import group


@pytest.mark.parametrize(
    "cause", ["gone", "recycled", "hidden", "replaced", "walking", "no_action", "backwards"]
)
def test_waiting_for_a_wave_requires_the_same_approaching_wave(cause):
    h, f, e = x.example()
    if cause == "no_action":
        e = [r for r in e if r["t"] != 753 or r["log_type"] != "DAMAGE"]
    elif cause == "walking":
        f[752]["heroes"]["fake-0"]["x"] += 201
    else:
        units = f[752]["units"]
        creep = next(r for r in units if r["entity_index"] == 701)
        if cause == "gone":
            units.remove(creep)
        if cause == "hidden":
            creep["visibility"]["radiant"] = "hidden"
        if cause == "recycled":
            creep["entity_serial"] += 1
        if cause == "replaced":
            creep["entity_index"] += 100
        if cause == "backwards":
            creep["y"] -= 250
    t = observe(world((h, f, e)), Links())
    assert not any("wave_wait" in r["marks"] for r in t[146:154])


def test_local_work_and_personal_combat_can_coexist_without_a_double_charge():
    h, f, e = x.example()
    e.append(x._event(811, 0, 6))
    e.sort(key=lambda v: v["tick"])
    t = observe(world((h, f, e)), Links())
    both = t[211]
    assert both["outgoing"] == 1 and both["work"] == ["creep"]
    assert both["primary"] == "battle"
    assert activity(both) == "battle"
    assert len(t) == 900


def test_a_hit_on_a_distant_unit_does_not_mean_the_actor_stopped_moving_to_farm():
    h, f, e = x.example()
    e.append(x._event(733, 0, x.CAMP))
    e.sort(key=lambda v: v["tick"])
    during = observe(world((h, f, e)), Links())[133]
    assert during["actions"]["neutral"] == 1 and not during["work"]
    assert during["primary"] == "walk"


def test_a_new_local_hit_splits_the_spell_even_if_it_was_never_paid():
    s = gap(791, 811)
    data = deepcopy(first()["rows"][192:212])
    u = data[802 - 792]
    u.update(work=["creep"], primary="creep")
    a = examine(
        world().track, s, first()["ledger"], data, dict.fromkeys(range(791, 812), "balanced")
    )
    assert len(a["blocks"]) == 2
    assert a["blocks"][0]["resume"] == 802
    assert a["blocks"][0]["after"] == 9
    assert a["blocks"][1]["start"] == 803
    assert a["blocks"][1]["resume"] == 811
    assert sum(u["seconds"] for u in a["blocks"]) == 5
    assert a["blocks"][1]["pivot"]["at"] == 803


@pytest.mark.parametrize(
    "t,change", [(805, "gap"), (799, "identity"), (800, "jump"), (801, "life")]
)
def test_never_charge_a_decision_across_an_unresolved_break(t, change):
    s = gap(791, 811)
    data = deepcopy(first()["rows"][192:212])
    data[t - 792]["cut"] = change
    a = examine(
        world().track, s, first()["ledger"], data, dict.fromkeys(range(791, 812), "balanced")
    )
    assert not a["blocks"] and a["status"] == "broken"


def test_fresh_hit_after_the_cut_is_required_and_markers_are_insufficient():
    s = gap(791, 811)
    data = deepcopy(first()["rows"][192:212])
    for r in data:
        if r["primary"] == "battle":
            r.update(incoming=0, outgoing=0, primary="near_fight")
    a = examine(
        world().track, s, first()["ledger"], data, dict.fromkeys(range(791, 812), "balanced")
    )
    assert a["status"] == "unclear" and not a["blocks"]
    assert any(r["pauses"] for r in data)


def test_carry_did_not_depart_when_already_present():
    assert "onsite" in row(800)["marks"] and "joined" not in row(800)["marks"]
    assert gap(791, 811)["budget"].get("support", 0) == 0
    assert row(799)["primary"] == "near_fight"
    assert row(799)["incoming"] == 0 and row(799)["outgoing"] == 0


def test_marks_do_not_create_an_extra_second_for_the_tp():
    assert row(660)["primary"] == "cast"
    assert all(row(t)["primary"] == "tp" for t in range(661, 666))
    assert row(665)["cut"] == "jump" and "landed" in row(665)["marks"]
    assert row(1086)["primary"] == "jump" and not row(1086)["step"]
    assert "landed" not in row(1086)["marks"]


@pytest.mark.parametrize("change", ["gain", "capacity", "home"])
def test_fountain_presence_without_verified_recovery_is_not_refill(change):
    h, f, e = x.example()
    for t in range(827, 847):
        hero = f[t]["heroes"]["fake-0"]
        if change == "gain":
            hero.update(health=680, mana=100)
        if change == "capacity" and t == 835:
            hero.update(max_health=1190, max_mana=660)
        if change == "home":
            f[t]["fountains"] = []
    t = observe(world((h, f, e)), Links())
    assert all(r["base"] != "refill" for r in t[227:247])
    assert t[234]["primary"] == ("unknown" if change == "home" else "fountain")


def test_different_navigation_costs_and_simultaneous_stages():
    assert not row(660)["view"]["foes"]
    assert row(660)["pauses"][-1]["margin"] == -3.4
    assert row(660)["pauses"][-1]["spare"] == 3.5
    assert {"eta", "loss", "lost", "late", "tp"} <= row(660)["pauses"][-1].keys()
    assert set(row(660)["marks"]) == {"cast", "failed"}
    assert row(660)["pauses"][-1]["origin"] == 660
    assert row(660)["pauses"][-2]["origin"] == 659
    assert row(660)["pauses"][-3]["origin"] == 650
    assert row(660)["pauses"][-4]["origin"] == 642


def test_incoming_hits_alone_are_never_an_active_switch():
    span = gap(791, 811)
    data = deepcopy(first()["rows"][192:212])
    for r in data:
        if r["outgoing"]:
            r.update(primary="unknown", outgoing=0, local=0)
    result = examine(
        world().track, span, first()["ledger"], data, dict.fromkeys(range(791, 812), "balanced")
    )
    assert result["status"] == "pressure"
    assert result["blocks"][0]["jobs"] == {"attacked": [800, 804]}
    assert result["blocks"][0]["pressure_only"]
    assert result["split"]["pressure"] == {"battle": 2} and "task" not in result["split"]
    ranked = shortlist([dict(span, audit=result)])
    assert ranked == dict(longest=0, review=[])


def test_life_record_at_left_edge_prevents_an_unearned_attribution():
    span = gap(791, 811)
    w = world()
    # A single ambiguous record may not change the sampled life at all.
    w.track.obs.deaths[w.track.name, 791].append(False)
    r = examine(
        w.track,
        span,
        first()["ledger"],
        first()["rows"][192:212],
        dict.fromkeys(range(791, 812), "balanced"),
    )
    assert r["reasons"] == ["life"]
    assert r["status"] == "broken" and not r["blocks"] and r["split"] is None


def test_partition_the_interruption_only_until_next_farm_hit_and_then_payment():
    assert split_totals(gap(638, 652)["audit"]["split"]) == dict(
        before=4, task=2, returning=7, work=1
    )
    assert split_totals(gap(791, 811)["audit"]["split"]) == dict(
        before=8, task=5, between=2, returning=4, work=1
    )
    assert split_totals(gap(822, 856)["audit"]["split"]) == dict(
        before=4, task=20, returning=8, work=1, tail=1
    )
    assert gap(822, 856)["audit"]["split"]["returning"] == {"walk": 8}
    assert split_totals(gap(880, 900)["audit"]["split"]) == {"work": 20}
    assert split_totals(gap(695, 703)["audit"]["split"]) == dict(before=5, work=1, tail=2)


def test_new_combat_between_qualified_damage_and_receipt_is_not_a_switch():
    # The 11:43 batch was linked to a hit at 11:41. An attack after that hit
    # must never be used to explain the time before it.
    span = gap(695, 703)
    data = deepcopy(first()["rows"][96:104])
    data[-2].update(outgoing=1, local=1, primary="battle")
    r = examine(
        world().track, span, first()["ledger"], data, dict.fromkeys(range(695, 704), "balanced")
    )
    assert r["hit"] == 701 and not r["blocks"]
    assert r["split"]["tail"]["battle"] == 1 and "task" not in r["split"]


def test_walking_towards_a_friend_is_not_an_interruption_without_personal_contact():
    span = gap(638, 652)
    data = deepcopy(first()["rows"][39:53])
    data[644 - 639].update(outgoing=0, primary="near_fight")
    r = examine(
        world().track, span, first()["ledger"], data, dict.fromkeys(range(638, 653), "balanced")
    )
    assert not r["blocks"]
    assert r["split"]["before"]["support"] == 1 and "task" not in r["split"]


def test_passive_first_contact_cannot_steal_priority_from_subsequent_active_block():
    span = gap(791, 811)
    data = deepcopy(first()["rows"][192:212])
    data[801 - 792].update(outgoing=0, incoming=1)
    data[802 - 792].update(work=["creep"], primary="creep")
    for t in (804, 806):
        data[t - 792].update(primary="unknown", local=0, incoming=0, outgoing=0)
    r = examine(
        world().track, span, first()["ledger"], data, dict.fromkeys(range(791, 812), "balanced")
    )
    assert [b["seconds"] for b in r["blocks"]] == [2, 1]
    assert r["status"] == "task" and r["blocks"][0]["pressure_only"]
    ranked = shortlist([dict(span, audit=r)])
    assert ranked["review"] == [dict(index=0, block=1, at=803, seconds=1)]


def test_recheck_only_the_unbroken_end_of_an_supported_return():
    items = first()["clocks"]["farm"]["summary"]
    assert items["reentry"] == [dict(index=5, block=0, at=649, seconds=3)]
    assert items["nearby"] == dict(recheck=3, moving=9, different=1, pressure=4)
    assert gap(638, 652)["audit"]["blocks"][0]["resource"] == dict(
        kind="creep",
        since=649,
        states=["recheck"] * 3,
        recheck=3,
        scales={"50": 3, "100": 3, "200": 3},
    )
    assert gap(791, 811)["audit"]["blocks"][0]["resource"]["states"] == ["pressure"] * 4
    assert gap(822, 856)["audit"]["blocks"][0]["resource"]["states"] == ["moving"] * 4


@pytest.mark.parametrize(
    "reason", ["fog", "threat", "control", "other", "action", "unknown", "step"]
)
def test_reentry_does_not_assume_a_safe_action(reason):
    s = gap(638, 652)
    data = deepcopy(first()["rows"][39:53])
    u = data[650 - 639]
    if reason == "fog":
        u["view"]["fog"] = True
    if reason == "threat":
        u["view"]["foes"] = 1
    if reason == "other":
        u["pauses"].append(dict(stage="relay", call="watch"))
    if reason == "control":
        u["pauses"][0]["call"] = "hold"
    if reason == "action":
        u["actions"]["travel_cast"] = 1
    if reason == "unknown":
        u["pauses"] = []
    if reason == "step":
        u["step"] = 145
    result = examine(
        world().track, s, first()["ledger"], data, dict.fromkeys(range(638, 653), "balanced")
    )
    p = result["blocks"][0]["resource"]
    assert p["recheck"] == 1 and p["since"] == 649
    assert p["states"][0] == p["states"][2] == "recheck"
    assert p["states"][1] != "recheck"
    assert p["scales"] == {"50": 1, "100": 1, "200": 3 if reason == "step" else 1}


@pytest.mark.parametrize("when,expected", [(650, 651), (651, None)])
def test_identity_reuse_before_hit_never_extends_nearby_resource(when, expected):
    w = world()
    seen = w.track.views[when].resources["creep"]
    assert seen
    seen[:] = [("different", 99)]
    s = gap(638, 652)
    info = examine(
        w.track,
        s,
        first()["ledger"],
        first()["rows"][39:53],
        dict.fromkeys(range(638, 653), "balanced"),
    )
    leg = info["blocks"][0]["resource"]
    if expected is None:
        assert leg is None
    else:
        assert leg["since"] == expected and leg["recheck"] == 1


def test_walk_away_after_tp_is_not_imputed_as_return_progress():
    args = x.example()
    f = args[1]
    # A lateral step increases the distance, even though the original intercept
    # is reached on the next second.
    f[666]["heroes"]["fake-0"].update(x=16384 - 2200, y=16384 + 850)
    f[667]["heroes"]["fake-0"].update(x=16384 - 2450, y=16384 + 1420)
    w = world(args)
    point = w.track.point(660)
    wave = group(w.boards, 660, point)
    v = dict(wave=dict(**wave.view(point), number=1))
    case = dict(at=660, pauses=[dict(view=v)])
    assert list(_returning(w, case, 665, 667)) == [667]
    v["wave"]["catch"] += 10
    with pytest.raises(ValueError, match="interception point"):
        list(_returning(w, case, 665, 667))
