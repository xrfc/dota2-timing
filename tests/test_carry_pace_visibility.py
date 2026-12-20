"""Frozen evidence and independent observer checks on invented observations only."""

from copy import deepcopy

import pytest
from carry_pace_lab import exercise, first, world, x
from test_carry_defense_visibility import _reflect, prefix

from dota_items.data.carry_pace import _reconcile, review
from dota_items.data.carry_pace_activity import snapshot
from dota_items.storage import json_bytes


def test_rebuild_every_pre_action_sample_without_current_events_or_future_frames():
    w = world()
    for r in first()["rows"]:
        t = r["at"]
        limited = prefix(w, t)
        assert snapshot(limited, t) == r["view"]
        for p in r["pauses"]:
            assert p["origin"] <= t
            assert (
                not {"outcome", "work", "audit", "receipt", "hit_at", "gold", "last_hits"}
                & p.keys()
            )


def test_masked_data_is_unchanged_when_the_end_of_the_tp_story_is_rewritten():
    h, f, e = x.example()
    e = [a for a in e if a["t"] < 660]
    for t in range(661, 1500):
        for i, hero in f[t]["heroes"].items():
            if i == "fake-0":
                hero.update(x=16384 + x.road.FIRST[0], y=16384 + x.road.FIRST[1])
                hero["movement"] = deepcopy(f[660]["heroes"][i]["movement"])
            hero["counters"].update(creep=9000, neutral=7000)
        f[t]["units"] = []
        f[t]["objectives"] = []
    changed = first(review(h, f, e))
    assert "landed" not in changed["total"]["marks"]
    assert changed["total"]["farm"] != first()["total"]["farm"]
    for r, s in zip(first()["rows"][:61], changed["rows"][:61], strict=True):
        assert r["view"] == s["view"] and r["pauses"] == s["pauses"]
    assert changed["rows"][60]["pauses"][-1]["call"] == "tp"


def test_mirror_preserves_every_clock_and_selects_the_opposite_observer():
    h, f, e = x.example()
    for history in h.values():
        for item in history.values():
            _reflect(item)
    for frame in f.values():
        for item in [
            *frame["heroes"].values(),
            *frame["units"],
            *frame["objectives"],
            *frame["camps"],
            *frame["fountains"],
        ]:
            _reflect(item)
    for item in e:
        item["visible_radiant"], item["visible_dire"] = (
            item["visible_dire"],
            item["visible_radiant"],
        )
        for role in ("attacker", "target"):
            if item[role + "_team"] in (2, 3):
                item[role + "_team"] = 5 - item[role + "_team"]
            item[role + "_name"] = item[role + "_name"].replace("badguys", "goodguys")
    b, a = review(h, f, e)["teams"]
    assert b["timeline"] is None
    assert a["timeline"]["clocks"] == first()["clocks"]
    assert a["timeline"]["rows"] == first()["rows"]
    assert a["timeline"]["ledger"] == first()["ledger"]


def test_two_observers_have_distinct_books_and_no_identity_fields_in_result():
    h, f, e = x.example()
    f[900]["heroes"]["fake-5"]["counters"]["last_hits"] = 80
    both = review(h, f, e)
    a, b = both["teams"]
    assert a["timeline"] == first()
    assert b["role"]["status"] == "qualified"
    assert not b["timeline"]["ledger"]["payments"]
    assert b["timeline"]["clocks"]["farm"]["summary"]["edges"] == 900
    assert b["timeline"]["clocks"]["all"]["summary"]["review"] == []
    forbidden = [
        b"fake-",
        b"npc_dota",
        b"entity_index",
        b"resource_index",
        b"player_slot",
        b"entity_serial",
        b"position",
        b"attacker",
        b"hero_name",
        b'"tick"',
        b'"cell"',
        b'"x"',
    ]
    encoded = json_bytes(both)
    assert not [f for f in forbidden if f in encoded]


@pytest.mark.parametrize("mode", ["history", "short", "hits"])
def test_do_not_fill_a_missing_or_ambiguous_role(mode):
    h, f, e = x.example()
    if mode == "history":
        h[277].pop("fake-1")
    if mode == "short":
        f[900]["heroes"]["fake-0"]["counters"]["last_hits"] = 69
    if mode == "hits":
        f[900]["heroes"]["fake-0"]["counters"].pop("last_hits")
    a, b = review(h, f, e)["teams"]
    assert (
        a["role"]["status"]
        == dict(history="incomplete_lane", short="small_gap", hits="hits_missing")[mode]
    )
    assert a["timeline"] is None and b["timeline"] is None


def test_no_effect_from_invisible_enemy_placements_or_unseen_damage():
    h, f, e = x.example()
    for sample in f.values():
        for r in sample["heroes"].values():
            if r["visibility"]["radiant"] == "hidden" and r["team"] == 3:
                r.update(health=1, x=16384, y=16384)
    e.extend(
        dict(x._event(t, 5, 0), visible_radiant=False, visible_dire=False)
        for t in (620, 660, 700, 827)
    )
    e.sort(key=lambda p: p["tick"])
    assert review(h, f, e) == exercise()


def test_an_inconsistent_prior_output_rejects_instead_of_stitching(tmp_path):
    with pytest.raises(ValueError, match="Different defense"):
        review(*x.example(), require_defense={"teams": []})
    p = first()["ledger"]
    packet = dict(p["payments"][0], gold=999)
    empty = dict(cases=[])
    partial = dict(
        cases=[dict(study=dict(trail=dict(ids=[0], later=None)))],
        ledger=dict(payments=[p["payments"][0]], windows=p["windows"][:1]),
    )
    _reconcile(p, partial, empty, empty, empty)
    for rows in ([packet], [], p["payments"]):
        wrong = dict(partial, ledger=dict(partial["ledger"], payments=rows))
        with pytest.raises(ValueError, match="Different prior receipt"):
            _reconcile(p, wrong, empty, empty, empty)
    with pytest.raises(ValueError, match="Different prior receipt"):
        _reconcile(
            p, partial, dict(cases=[dict(actual=dict(money=dict(rows=[packet])))]), empty, empty
        )
    with pytest.raises(ValueError, match="Invalid prior receipt"):
        foreign = dict(cases=[dict(actual=dict(money=dict(rows=[dict(packet, id=-1)])))])
        _reconcile(p, partial, empty, foreign, empty)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("case", ["drop", "counter", "sort", "tick", "objective"])
def test_invalid_clock_inputs_are_rejected(case):
    h, f, e = x.example()
    if case == "objective":
        f[999].pop("objectives")
    if case == "drop":
        f.pop(1430)
    if case == "counter":
        f[950]["heroes"]["fake-0"]["counters"]["neutral"] = -1
    if case == "sort":
        e.reverse()
    if case == "tick":
        e[0]["tick"] = 30 * (e[0]["t"] + 1)
    with pytest.raises(ValueError):
        review(h, f, e)
