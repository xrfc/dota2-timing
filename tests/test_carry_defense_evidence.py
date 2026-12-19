"""Realized actions stay separate from plans, even across a qualified TP-like step."""

from copy import copy
from dataclasses import replace

import pytest
from carry_defense_lab import actual, sample

from dota_items.data import carry_defense as r
from dota_items.data.carry_defense_evidence import _bridge, window
from dota_items.data.carry_defense_teleport import _tower_key
from dota_items.data.carry_defense_trail import _ledger
from dota_items.data.carry_relay_trail import first
from dota_items.workflow import carry_defense_examples as x


def _world():
    w = sample()[0]
    tr = copy(w.track)
    tr.rows = tr.rows.copy()
    tr.breaks = tr.breaks.copy()
    tr.alerts = tr.alerts.copy()
    tr.obs = copy(tr.obs)
    tr.obs.damage = tr.obs.damage.copy()
    t = x.SAVE
    return replace(w, track=tr, boards={s: w.boards[s] for s in range(t, t + 30)})


def _labels(w):
    return {_tower_key(w.boards[x.SAVE].own[0]): 1}


def _jump(w):
    return _bridge(w, x.SAVE, x.SAVE + 5, _labels(w))


def test_caster_and_arrival_and_same_wave_and_payment_are_different_times():
    a = actual(x.SAVE)
    assert a["casts"] == [660] and a["landed"] == 665
    assert a["jump"]["anchor"] == 1 and a["jump"]["gap"] == 0
    s = a["later"][0]
    assert s["entry"] == s["lead"] == 670
    assert s["visits"][0] == dict(label=0, catch=667, near=668, hit=670, ambiguous=None)
    assert s["visits"][1] == dict(label=1, catch=660, near=None, hit=None, ambiguous=None)
    assert s["own"] == dict(first=661, through=688, hit=None, net=14)
    m = a["money"]
    assert m["first"] == [1] and m["rows"][0]["kind"] == "other"
    assert m["after_landing"] == m["earned"] == [2, 3] and m["total"] == dict(creep=75)
    assert a["later"][3]["first"] == [2, 3]
    assert actual(x.ALTERNATE)["jump"]["anchor"] == 2
    assert actual(x.PENDING)["casts"] == [x.PENDING]
    assert not actual(x.PENDING)["jump"] and not actual(x.PENDING)["landed"]


def test_ally_wave_income_is_not_the_carry_income():
    for t in (x.COVER, x.INCOMING):
        a = actual(t)
        assert a["later"][0]["visits"][2]["hit"] == t + 10
        assert a["later"][0]["farm"] == t + 3
        assert a["money"]["total"] == dict(neutral=63)
        assert a["later"][4]["earned"] == [a["money"]["rows"][1]["id"]]
        assert not a["later"][7]["earned"]
    p = actual(x.TRADE)["later"][0]
    assert p["enemy"]["hit"] == x.TRADE + 3 and p["enemy"]["net"] > 0
    assert p["own"]["net"] == 0 and not actual(x.TRADE)["money"]["rows"]


def test_every_packet_once_in_received_order_and_all_and_only_proven_income():
    events = x.example()[-1]
    seen = set()
    for c in sample()[-1].values():
        a = c["actual"]
        received = [
            (e["t"], e["value"])
            for e in events
            if e["log_type"] == "GOLD"
            and e["target_name"] == "fake-0"
            and c["at"] <= e["t"] < a["end"]
        ]
        rows = a["money"]["rows"]
        assert [(q["paid"], q["gold"]) for q in rows] == received
        for q in rows:
            assert q["id"] not in seen
            seen.add(q["id"])
            if q["proof"] == "new":
                assert c["at"] <= q["damage"] <= q["contact"] <= q["paid"] < a["end"]
                assert not a["landed"] or not q["damage"] < a["landed"] <= q["paid"]
                assert any(q["damage"] == t["at"] and q["kind"] in t["kinds"] for t in a["actions"])
        assert sum(a["money"]["total"].values()) == sum(
            q["gold"] for q in rows if q["proof"] == "new"
        )
        assert len(a["later"]) == len(c["pauses"])
        for z, step in zip(a["later"], c["pauses"], strict=True):
            assert step["view"]["at"] == z["at"]
            for k in ("earned", "first"):
                assert z[k] == first(rows, z["at"], strict=k == "earned")


@pytest.mark.parametrize(
    "why", ["cast", "step", "moved", "competing", "distant", "overlap", "changed", "unlisted"]
)
def test_single_compatible_anchor_or_no_extension(why):
    w = _world()
    t = x.SAVE
    j = t + 5
    tr = w.track
    b = w.boards[j]
    g = b.own[0]
    labels = _labels(w)
    if why == "cast":
        tr.casts = [t, t + 1]
    elif why == "step":
        tr.casts = [j - 2]
    elif why == "moved":
        tr.rows[t + 2] = replace(tr.rows[t + 2], position=(2700, -1500))
    elif why == "competing":
        hits = {**w.hits[tr.name], t + 2: dict(travel_cast=1)}
        w = replace(w, hits={**w.hits, tr.name: hits})
    elif why == "distant":
        tr.rows[j] = replace(tr.rows[j], position=(-4400, 0))
    elif why == "overlap":
        w.boards[j] = replace(b, own=(*b.own, replace(g, key=(84, 4))))
    elif why == "changed":
        w.boards[j - 1] = replace(b, own=(replace(g, key=(81, 2)),))
    elif why == "unlisted":
        labels = {}
    end, reason, z = window(w, dict(at=t - 1), t, 1500, labels)
    assert end == j and reason == "jump"
    assert not z["linked"] and z["reason"] == why


def test_too_small_or_too_early_or_unrelated_cast_cannot_bridge():
    w = _world()
    t = x.SAVE
    tr = w.track
    tr.rows[t + 5] = replace(tr.rows[t + 5], position=(3000, -1500))
    assert _jump(w)["reason"] == "step"
    tr.casts = [t - 1]
    assert _jump(w)["reason"] == "cast"
    tr.casts = []
    assert _jump(w)["reason"] == "cast"
    tr.breaks[t + 5] = "identity"
    with pytest.raises(ValueError):
        _jump(w)


@pytest.mark.parametrize("reason", ["identity", "life", "gap", "jump", "alert", "battle", "next"])
def test_one_step_never_opens_the_next_task_or_crosses_a_second_break(reason):
    w = _world()
    tr = w.track
    t = x.SAVE
    s = t + 9
    if reason == "alert":
        tr.alerts.append((s, tr.team, "fake-1", "fake-5", x.road.OWN))
    elif reason == "battle":
        tr.obs.damage[tr.team, s] = [("fake-5", "fake-0")]
    elif reason != "next":
        tr.breaks[s] = reason
    end, cut, jump = window(w, dict(at=t - 1), t, s if reason == "next" else 1500, _labels(w))
    assert end == s and cut == reason and jump["linked"]
    assert window(w, dict(at=t - 1), t, t + 3, _labels(w)) == (t + 3, "next", None)


def test_money_cannot_borrow_damage_from_before_a_jump_or_beyond_the_cut():
    t = x.SAVE

    def paid(s):
        return dict(
            kind="neutral", paid=s, batch=1, id=s, status="linked", damage=t - 2, contact=s, gold=51
        )

    ledger = [paid(t + 5), paid(t + 8)]
    m = _ledger(_world(), ledger, t, t + 8, t + 5)
    assert m["first"] == [t + 5] and not m["total"] and not m["earned"] and not m["after_landing"]
    assert len(m["rows"]) == 1 and m["rows"][0]["proof"] == "earlier"
    ledger[0]["damage"] = t + 3
    assert not _ledger(_world(), ledger, t, t + 8, t + 5)["total"]
    with pytest.raises(ValueError, match="action clock"):
        _ledger(_world(), ledger, t, t + 8, None)


def test_incompatible_upstream_roles_or_pauses_cannot_recreate_a_case():
    h, f, e = x.example()
    _, prior, _, _ = sample()
    with pytest.raises(ValueError, match="registered"):
        r.from_relay(dict(version=1), h, f, e)
    old, b = prior["teams"]
    for overrides, word in [
        ({"role": "small_gap"}, "Position one"),
        ({"index": []}, "Rotation"),
        ({"cases": [dict(old["cases"][0], pauses=[]), *old["cases"][1:]]}, "Handoff"),
    ]:
        with pytest.raises(ValueError, match=word):
            r.from_relay(dict(prior, teams=[dict(old, **overrides), b]), h, f, e)
