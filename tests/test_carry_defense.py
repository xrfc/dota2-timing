"""Establish an earlier plan, hold the objective fixed, then change a single fact."""

from copy import deepcopy
from itertools import product

import pytest
from carry_defense_lab import actual, pause, sample, view

from dota_items.data import carry_defense as r
from dota_items.data.carry_defense_choice import COVER, DEFAULT, decide, key
from dota_items.data.carry_response_mobility import CHANNELS, DELAYS
from dota_items.workflow import carry_defense_examples as x


def test_opening_denominator_and_support_route():
    _, _, projection, cases = sample()
    a, b = projection["teams"]
    assert b == dict(role="small_gap", summary=None, index=[], cases=[])
    assert a["role"] == "qualified"
    assert a["summary"]["sources"] == len(x.STOPS)
    assert a["summary"]["cases"] == 14 and a["summary"]["seconds"] == 187
    assert a["summary"]["calls"] == dict(tp=5, cover=2, trade=1, farm=2, help=4)
    assert tuple(cases) == (*x.STOPS[:-1], x.RECOVER + 1)
    assert {t for t, c in cases.items() if c["support"]} == set(x.RESPONSES)
    at = cases[x.SAVE]
    assert at["support"] == dict(signal=642, near=643, last=644)
    assert (at["route"], at["prior"]["at"], at["hit"], at["relay"]) == (650, 652, 658, 659)
    assert at["plan"] == dict(
        at=659,
        ally=1,
        state="stationed",
        gain=0,
        walk=13.4,
        eta=11,
        late=659,
        lost=660,
        cause="leaving",
        margin=-3.4,
    )


def test_lost_first_then_late_then_original_recovers():
    _, _, p, cases = sample()
    t = x.RECOVER
    s = cases[t + 1]
    assert s["plan"]["lost"] == t and s["plan"]["margin"] == 1.6
    assert s["plan"]["late"] == t + 1 and view(t + 1)["gap"] == -0.2
    assert [q["view"]["at"] for q in s["pauses"]] == list(range(t + 1, t + 4))
    step = p["teams"][0]["index"][-1]["attempts"]
    assert step[0]["reason"] == "restored" and step[0]["end"] == step[1]["at"] == t + 4
    assert step[1]["reason"] == "received"
    assert s["actual"]["later"][0]["visits"][1]["hit"] == t + 15


def test_no_reopening_after_teammate_has_already_hit_a_disappearing_leader():
    old = r.review(*x.road.example())["teams"][0]
    assert old["summary"]["sources"] == 14 and not old["cases"]
    assert old["summary"]["states"] == {"none": 9, "unmet": 5}
    plans = {p["at"]: p["attempts"][0] for p in old["index"] if p["attempts"]}
    assert plans[x.road.TURN]["margin"] == 0.9 and plans[x.road.TURN]["late"] is None
    assert plans[x.road.SPLIT]["reason"] == "received"
    assert not plans[x.road.SPLIT]["lost"]


def test_early_decision_cannot_depend_on_actual_cast_arrival_or_income():
    a, b = (pause(t) for t in (x.SAVE, x.PENDING))
    assert dict(a["view"], at=x.PENDING) == b["view"]
    assert a["decision"] == b["decision"]
    assert actual(x.SAVE)["landed"] and actual(x.PENDING)["landed"] is None
    assert actual(x.SAVE)["money"]["earned"] and not actual(x.PENDING)["money"]["earned"]


def test_distinct_teammate_takes_over_with_zero_gap():
    c = pause(x.COVER)
    assert c["decision"]["ally"] == 2 and c["decision"]["reason"] == "present"
    assert c["decision"]["call"] == "cover" and c["decision"]["local"] == "farm"
    assert [p["state"] for p in c["view"]["allies"][:2]] == ["stationed", "leaving"]
    assert decide(c["view"], 1, cover="none")["call"] == "tp"
    incoming = view(x.INCOMING)
    assert decide(incoming, 1)["reason"] == "moving"
    assert decide(incoming, 1, cover="present")["reason"] == "low"
    assert decide(incoming, 1, cover="none")["reason"] == "low"
    v = deepcopy(incoming)
    v["pressure"].update(falling=True, loss=5)
    assert decide(v, 1)["call"] == "tp" and decide(v, 1)["ally"] is None
    v = deepcopy(incoming)
    v["allies"][0]["walk"] = 9
    assert decide(v, 1)["call"] == "cover" and decide(v, 1, detour=True)["call"] == "tp"


def test_stay_requires_actual_local_evidence_and_own_tower_pressure_matters():
    calm, urgent = (view(t) for t in (x.TRADE, x.CONFLICT))
    assert calm["push"] == urgent["push"]
    assert calm["push"]["available"] and calm["push"]["loss"] == 16
    assert calm["push"]["creeps"] and calm["push"]["allies"]
    assert decide(calm, 2)["call"] == "trade" and decide(urgent, 2)["reason"] == "protect"
    assert decide(urgent, 2, delay=4)["reason"] == "exchange"
    farm = view(x.FARM)
    assert farm["farm"]["active"] == [x.FARM - 2] and decide(farm, 1)["reason"] == "engaged"
    thin = deepcopy(farm)
    thin["pressure"].update(hp=30, low=True)
    assert decide(thin, 1)["call"] == "farm"
    thin["farm"]["active"] = []
    assert decide(thin, 1)["call"] == "tp"
    v = deepcopy(calm)
    v["push"]["available"] = False
    assert decide(v, 2)["call"] == "farm"
    v["farm"]["available"] = False
    assert decide(v, 2)["reason"] == "uncovered"


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("warnings", ["hit"], "leave"),
        ("warnings", ["low"], "leave"),
        ("warnings", ["control"], "hold"),
        ("warnings", ["life_unknown"], "hold"),
        ("risks", ["tower"], "leave"),
        ("risks", ["fog"], "leave"),
        ("risks", ["foe"], "leave"),
    ],
)
def test_safe_anchor_does_not_erase_departure_risk(field, value, expected):
    v = deepcopy(view(x.COVER))
    v["actor"][field] = value
    answer = decide(v, 1)
    assert answer["call"] == expected and answer["tp"] == "start"


def test_unknown_receiver_or_concurrent_defense_is_not_a_green_light():
    v = deepcopy(view(x.SAVE))
    assert decide(dict(v, failure="missing"), 1)["call"] == "hold"
    for prop, value, why in (
        ("other", 1, "multiple"),
        ("front", ["fog"], "contested"),
        ("loss", None, "history"),
    ):
        assert decide(dict(v, pressure=dict(v["pressure"], **{prop: value})), 1)["reason"] == why
    v["pressure"].update(other=1, local=1)
    assert decide(v, 1)["reason"] == "local"


def test_every_variant_rebuilds_and_never_exceeds_its_budget():
    n = 0
    for c in sample()[-1].values():
        old = c["plan"]["ally"]
        for row in c["pauses"]:
            v, d = row["view"], row["decision"]
            assert v["gap"] < 0 and v["wave"]["tower"]
            assert {k: d[k] for k in d if k not in ("trials", "choices")} == d["choices"][
                d["trials"][key(*DEFAULT)]
            ]
            assert len(d["trials"]) == 48
            for args in product(CHANNELS, DELAYS, (False, True), COVER):
                a = d["choices"][d["trials"][key(*args)]]
                assert a == decide(v, old, *args)
                n += 1
                if a["call"] == "tp":
                    assert (
                        v["kit"]["ready"] and not v["actor"]["warnings"] and not v["actor"]["risks"]
                    )
                    assert not next(g for g in v["anchors"] if g["label"] == a["best"]["via"])[
                        "blocks"
                    ]
                    if a["tp"] == "before":
                        assert a["best"]["spare"] >= 0
                    else:
                        assert a["tp"] == "relief" and v["pressure"]["inside"] and args[1] == 0
                if a["call"] == "cover":
                    assert a["ally"] and old != a["ally"] and args[3] != "none"
                if a["call"] in ("trade", "farm"):
                    assert a["call"] == a["local"] and v["across"]
    assert n == 187 * 48
    for bad in (dict(delay=1), dict(channel=6), dict(detour=1), dict(cover="random")):
        with pytest.raises(ValueError):
            decide(view(x.SAVE), 1, **bad)
