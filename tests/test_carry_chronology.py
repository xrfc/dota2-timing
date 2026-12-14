"""Synthetic original fixtures only. Never access live books or private inputs."""

import json

import pytest
import test_carry_case_links as sample

from dota_items.data import carry_case_links as original
from dota_items.workflow.carry_chronology import links_for


def knife(*args, **kwargs):
    pair = sample._knife(*args, **kwargs)
    pair[1]["observations"]["last_hit_increases"] = []
    return pair


def check(*inputs):
    report, edges = original.local_review(*map(iter, inputs))
    assert json.dumps(report) == json.dumps(original.summarize(*inputs, counters=True))
    for stage in ("wave_anchor_target", "access_actor", "window_target", "arrival_tick"):
        assert sum(stage in e[-1] for e in edges) == report["coverage"][stage]["pairs"]
    return edges


def test_exact_cross_layer_links_and_no_automatic_future_disclosure():
    wave, window, arrival = sample._chain(start=70, entry=71, sample=73)
    anchor, at = knife(40), knife(73)
    edges = check([anchor, at], wave, window, arrival)
    parent, other = anchor[0]["id"], at[0]["id"]
    assert parent == wave[0][0]["id"] and parent != other
    for layer, case in [
        ("knife", other),
        ("wave", parent),
        ("window", parent),
        ("arrival", parent),
    ]:
        for revealed in (False, None, 1, "1"):
            assert not links_for(
                edges, layer, case, revealed=revealed, second=73, target=sample.CREEP, access=True
            )
    links = links_for(edges, "wave", parent, revealed=True)
    assert links == [
        dict(case=parent, second=40, relation="same_anchor"),
        dict(case=other, second=73, relation="in_access_window", window_target=sample.CREEP),
    ]
    assert not links_for(edges, "knife", other, revealed=True)
    assert links_for(edges, "knife", other, revealed=True, access=True) == [
        dict(
            case=parent,
            second=40,
            relation="in_access_window",
            window_target=sample.CREEP,
            window_second=73,
        )
    ]
    assert links_for(edges, "knife", parent, revealed=True) == [links[0]]
    for layer in ("window", "arrival"):
        kw = dict(revealed=True, second=73, target=sample.CREEP)
        assert links_for(edges, layer, parent, **kw) == [
            dict(case=other, second=73, relation="same_target", tick_verified=True)
        ]
        for different in [
            dict(second=72),
            dict(second=73.0),
            dict(target="42-8"),
            dict(target=None),
        ]:
            assert not links_for(edges, layer, parent, **(kw | different))
        assert not links_for(edges, layer, other, **kw)


def test_matching_access_second_is_not_a_proof_of_touch_or_target():
    wave, _, _ = sample._chain(cohort=False)
    after = wave[0][1]
    after["checks"][1]["observed"] = None
    after["access"].update(t=None, enemy_id=None, last_hits=None)
    k = knife(60)
    edges = check([k], wave, [], [])
    assert links_for(edges, "wave", wave[0][0]["id"], revealed=True) == [
        dict(case=k[0]["id"], second=60, relation="in_access_window")
    ]


@pytest.mark.parametrize("t,expected", [(59, False), (60, True), (72, True), (73, False)])
def test_inclusive_access_range_without_nearest_frame_or_time_extrapolation(t, expected):
    wave, windows, arrivals = sample._chain(sample=t, cohort=False)
    edges = check([knife(t)], wave, windows, arrivals)
    rows = links_for(edges, "wave", wave[0][0]["id"], revealed=True)
    assert bool(rows) == expected
    if expected:
        assert rows[0]["second"] == t


@pytest.mark.parametrize("t", [40, 63])
def test_actor_change_does_not_rename_a_decision(t):
    assert not check([knife(t, hero="other_hero")], *sample._chain())


def test_same_second_is_an_anchor_for_one_wave_and_in_another_waves_window():
    parts = [
        sample._chain(t=40, start=70, entry=70, sample=70),
        sample._chain(t=70, start=90, entry=90, sample=90),
    ]
    k = knife(70)
    edges = check([k], *(a + b for a, b in zip(*parts, strict=True)))
    rows = links_for(edges, "knife", k[0]["id"], revealed=True)
    assert [r["relation"] for r in rows] == ["same_anchor"]
    rows = links_for(edges, "knife", k[0]["id"], revealed=True, access=True)
    assert len(rows) == len({r["case"] for r in rows}) == 2
    assert {r["relation"] for r in rows} == {"same_anchor", "in_access_window"}


def test_overlapping_parents_do_not_exchange_tick_proof():
    parts = [
        sample._chain(t=40, start=78, entry=82, sample=82),
        sample._chain(t=70, start=80, entry=82, sample=82, cohort=False, eligible=False),
    ]
    k = knife(82)
    edges = check([k], *(a + b for a, b in zip(*parts, strict=True)))
    assert len(links_for(edges, "knife", k[0]["id"], revealed=True, access=True)) == 2
    for i, (wave, _, _) in enumerate(parts):
        meta = dict(revealed=True, second=82, target=sample.CREEP)
        parent = wave[0][0]["id"]
        assert links_for(edges, "window", parent, **meta)[0]["tick_verified"] == (i == 0)
        assert bool(links_for(edges, "arrival", parent, **meta)) == (i == 0)


def test_last_allowed_second_without_tick_ends_at_window():
    wave, windows, arrivals = sample._chain(t=550, start=591, entry=591, sample=591)
    arrivals[0][1]["opportunities"][0]["anchor_tick"] = None
    edges = check([knife(591)], wave, windows, arrivals)
    kw = dict(revealed=True, second=591, target=sample.CREEP)
    parent = wave[0][0]["id"]
    assert not links_for(edges, "window", parent, **kw)[0]["tick_verified"]
    assert not links_for(edges, "arrival", parent, **kw)


def test_no_partial_links_when_a_later_record_is_conflicting_or_incomplete():
    wave, windows, arrivals = sample._chain()
    arrivals[0][1]["opportunities"][0]["anchor_tick"] += 1
    with pytest.raises(ValueError, match="conflicts"):
        original.local_review([knife()], wave, windows, arrivals)
    with pytest.raises(ValueError, match="Incomplete"):
        original.local_review([knife()], wave, windows, [])
    bad = sample._knife()
    with pytest.raises(ValueError, match="intervals"):
        original.local_review([bad], *sample._chain())


def test_first_verified_example_uses_original_order_and_exact_reverse_links():
    from dota_items.workflow.carry_chronology import example

    parent = "42-2-40"
    ids = ["42-2-50", "42-2-40", "42-2-55", "42-2-79", "42-2-62"]
    catalog = {k: {"t": int(k.rsplit("-", 1)[-1]), "score": i} for i, k in enumerate(ids)}
    books = {
        "single": catalog,
        "wave": {parent: {}},
        "window": {parent: {}},
        "arrival": {parent: {}},
    }
    links = {parent: {"targets": [[62, "12-4"], [79, "12-4"]]}}

    def lookup(layer, case, access=False, second=None, target=None):
        if layer == "single":
            assert access
            if case == ids[0]:
                return []
            if case == ids[1]:
                return [dict(relation="same_anchor", case=parent, second=40)]
            return [
                dict(
                    relation="in_access_window",
                    case=parent,
                    window_second=catalog[case]["t"],
                    window_target="12-4",
                )
            ]
        assert layer in {"arrival", "window"} and case == parent and target == "12-4"
        return [
            dict(case=f"42-2-{second}", second=second, relation="same_target", tick_verified=True)
        ]

    assert example(books, links, lookup) == ids[3]
    for key in ids:
        catalog[key]["score"] = -catalog[key]["score"]
    assert example(books, links, lookup) == ids[3]
    assert example({**books, "single": dict(reversed(catalog.items()))}, links, lookup) == ids[4]
    for missing in ("window", "arrival"):
        with pytest.raises(ValueError, match="No verified"):
            example(
                books,
                links,
                lambda layer, *a, omit=missing, **kw: (
                    [] if layer == omit else lookup(layer, *a, **kw)
                ),
            )


def test_example_uses_first_eligible_catalog_entry_and_both_return_paths():
    from dota_items.workflow.carry_chronology import example

    first = "9001-2-63"
    other = "9001-2-61"
    parent = "9001-2-40"
    unit = "42-7"
    cases = {
        "single": {first: {"t": 63}, other: {"t": 61}},
        "wave": {parent: {}},
        "window": {parent: {}},
        "arrival": {parent: {}},
    }
    links = {parent: {"targets": [[61, unit], [63, unit]]}}
    miss = set()

    def lookup(layer, case, *, access=False, second=None, target=None):
        if layer == "single":
            assert access is True
            return [
                dict(
                    case=parent,
                    second=40,
                    relation="in_access_window",
                    window_second=cases["single"][case]["t"],
                    window_target=unit,
                )
            ]
        assert target == unit and case == parent
        key = first if second == 63 else other
        return [
            dict(
                case=key,
                second=second,
                relation="same_target",
                tick_verified=(layer, key) not in miss,
            )
        ]

    assert example(cases, links, lookup) == first
    miss.add(("arrival", first))
    assert example(cases, links, lookup) == other
    miss.add(("window", other))
    with pytest.raises(ValueError):
        example(cases, links, lookup)
    cases["single"][first]["t"] = 62
    with pytest.raises(ValueError):
        example(cases, links, lookup)
