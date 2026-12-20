"""Review clocks, clipped evidence and receipts. All inputs are invented."""

from copy import deepcopy

import pytest

from dota_items.data import carry_routes as routes
from dota_items.data.carry_routes_trail import _legs, _money, _moved
from dota_items.workflow import carry_exit_examples as old
from dota_items.workflow import carry_routes_examples as x


@pytest.fixture(scope="module")
def parent():
    return routes.exit_review(*x.example())


def _compact(data):
    return routes.from_exit(data)["teams"][0]["cases"]


def _one(parent):
    first = deepcopy(parent["teams"][0])
    first["cases"] = first["cases"][:1]
    first["summary"]["signals"] = 1
    return dict(parent, teams=[first, parent["teams"][1]]), first["cases"][0]["study"]


def test_compact_view_has_no_travel_or_arrival_invented(parent):
    first = _compact(parent)[0]
    p = first["pauses"][0]
    assert p["view"]["rate"] is None
    assert p["view"]["options"]["tower"]["eta"] is None
    assert p["decision"]["costs"]["tower"]["block"] == ["no_wave"]
    assert all(c["ready"] is None for c in p["decision"]["costs"].values())
    a = first["actual"]
    assert a["opening"] == "hit_tower" and a["zone"]["wave"] is None
    assert a["money"]["rows"][0]["proof"] == "other"
    assert a["money"]["total"] == {"neutral": 63}
    assert a["money"]["first"]["first"] != a["money"]["first"]["struck"]


def test_time_deduplication_and_alert_cutoff():
    h, f, e = x.example()
    end = x.SOON + 25
    for t in (x.SOON - 38, end - 1):
        f[t]["heroes"]["fake-5"]["visibility"]["radiant"] = "visible"
    e.extend([x._event(x.SOON - 38, 5, 1), x._event(end - 1, 5, 2), x._pay(end, 54, 9)])
    e.sort(key=lambda p: p["tick"])
    data = routes.exit_review(h, f, e)
    out = routes.from_exit(data)["teams"][0]
    assert out["summary"]["bouts"] == {"ready": len(x.STOPS), "duplicate": 1}
    c = out["cases"][0]
    assert c["signal"] == x.SOON - 6 and c["actual"]["stop"] == "alert"
    assert c["actual"]["end"] == end and c["actual"]["cut"]["packets"] == 1
    assert c["actual"]["money"]["total"] == {"neutral": 63}
    # A new task is known by the time a quiet prompt would otherwise become available.
    data["teams"][0]["cases"][2]["entry"]["signal"] = x.SOON
    assert _compact(data)[0]["at"] == x.SLOW


def test_contact_exactly_at_the_pause_retains_a_blind_prompt():
    h, f, e = x.example()
    e.extend([x._event(x.SOON, 5, 0), x._pay(x.SOON, 54, 9)])
    e.sort(key=lambda p: p["tick"])
    first, second, *_ = routes.review(h, f, e)["teams"][0]["cases"]
    assert first["at"] == x.SOON
    (p,) = first["pauses"]
    assert p["decision"]["call"] == "tower"
    a = first["actual"]
    assert a["end"] == x.SOON and a["stop"] == "resumed"
    assert a["cut"] == dict(hits={"local": 1}, packets=1)
    assert not a["steps"] and not a["money"]["rows"]
    assert second["at"] == x.SOON + 6 and second["actual"]["opening"] == "continued"


def test_pre_update_view_cannot_read_future_credits_or_current_damage(parent):
    data, s = _one(parent)
    a = _compact(data)[0]
    for row in s["actions"]:
        if row["at"] >= x.SOON:
            row["hits"] = {"neutral": 1}
    data["teams"][0]["ledger"]["payments"] = []
    b = _compact(data)[0]
    assert b["pauses"][0] == a["pauses"][0]
    assert b["actual"]["opening"] == "wild"
    assert not b["actual"]["money"]["rows"]


def test_early_jump_invalidates_transition_later_jump_only_clips(parent):
    data, s = _one(parent)
    a = s["actions"]
    a[6]["jump"] = True
    assert not _compact(data)
    a[6]["jump"] = False
    a[18]["jump"] = True
    (c,) = _compact(data)
    assert c["actual"]["stop"] == "jump" and c["actual"]["money"]["total"] == {}
    assert c["pauses"][-1]["view"]["at"] == x.SOON + 11


def test_meeting_at_one_boundary_or_death_has_no_next_sample(parent):
    for reason in ("truncated", "death", "identity", "gap"):
        data, s = _one(parent)
        s.update(end=x.SOON, stop=reason, actions=s["actions"][:6], pauses=s["pauses"][:6])
        if reason != "truncated":
            s["bouts"][0]["quiet"] = None
        side = routes.from_exit(data)["teams"][0]
        assert not side["cases"]
        assert side["summary"]["bouts"] == {
            "boundary" if reason == "truncated" else "unfinished": 1
        }


def test_unreached_episodes_tower_fire_and_return_to_combat():
    data = routes.review(*old.example())
    team = data["teams"][0]
    assert len(team["index"]) == len(old.STOPS)
    assert any(i["state"] == "absent" for i in team["index"])
    assert any(c["direct"] is None for c in team["cases"])
    assert team["summary"]["bouts"]["unfinished"] > 0
    for case in team["cases"]:
        actual = case["actual"]
        end = actual["end"]
        assert case["at"] == case["last"] + 6
        assert case["pauses"][-1]["view"]["at"] == end - 1 + int(actual["stop"] == "resumed")
        assert all(case["at"] <= p["paid"] < end for p in actual["money"]["rows"])


def test_grid_boundary_is_not_a_change_of_area():
    p = [{"actor": {"cell": [i, i]}} for i in range(3)]
    assert not _moved(p, None, 0, 1)
    assert _moved(p, None, 0, 2)


def test_leaving_and_returning_cannot_merge_two_farming_stops():
    pauses = [{"actor": {"cell": [x, 0]}} for x in (0, 1, 2, 3, 2, 1, 0)]
    steps = [dict(at=t, kinds=["neutral"]) for t in (0, 6)]
    decisions = [{"decision": {"call": "neutral"}} for _ in pauses]
    result = _legs(steps, pauses, None, 0, len(pauses), dict(rows=[], total={}), decisions)
    assert [leg["left"] for leg in result] == [3, None]


def test_tied_and_delayed_receipts_do_not_turn_into_a_clear():
    base = dict(contact=42, damage=42, kind="creep", status="linked", paid=42, batch=1, gold=11)
    rows = [
        dict(base, id=0, damage=41),
        dict(base, id=1, damage=None),
        dict(base, id=2, status="unlocated", damage=None, contact=None),
        dict(base, id=3, status="mismatch", damage=None, contact=None),
        dict(base, id=4, batch=2),
        dict(base, id=5, batch=2),
        dict(base, id=6, kind="other", paid=43),
        dict(base, id=7, paid=44),
    ]
    result = _money(rows, {42: {"creep": 1}}, 42, 44)
    assert [r["proof"] for r in result["rows"]] == [
        "earlier",
        "near",
        "unlocated",
        "unchecked",
        "new",
        "new",
        "other",
    ]
    assert result["total"] == {"creep": 22}
    assert result["first"]["first"] == [0, 1, 2, 3]
    assert result["first"]["struck"] == [4, 5]
    with pytest.raises(ValueError, match="Payment"):
        _money(rows, {42: {}}, 42, 44)


def test_interleaving_is_not_forced_into_three_paths(parent):
    data, s = _one(parent)
    s["actions"][6]["hits"].update(creep=1, neutral=1)
    actual = _compact(data)[0]["actual"]
    assert actual["opening"] == "mixed" and actual["check"]["kind"] is None


def test_visibility_loss_or_another_tower_cannot_prove_wait():
    h, f, e = x.example()
    f[x.SOON + 1]["objectives"][0]["entity_serial"] = 19
    a = routes.review(h, f, e)["teams"][0]["cases"][0]["actual"]
    assert a["zone"]["wave"] is None and a["opening"] == "hit_tower"


def test_broken_clock_role_and_duplicate_payment_refused(parent):
    data, s = _one(parent)
    s["actions"][0]["at"] += 1
    with pytest.raises(ValueError, match="second"):
        _compact(data)
    data, s = _one(parent)
    s["bouts"][0]["quiet"] += 1
    with pytest.raises(ValueError, match="clock"):
        _compact(data)
    data, _ = _one(parent)
    data["teams"][0]["role"]["status"] = "small_gap"
    with pytest.raises(ValueError, match="position one"):
        _compact(data)
    data, _ = _one(parent)
    payments = data["teams"][0]["ledger"]["payments"]
    payments.insert(0, payments[0])
    with pytest.raises(ValueError, match="twice"):
        _compact(data)
