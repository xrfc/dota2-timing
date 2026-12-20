"""A scroll is only one gate. Check departure, all landings, the last leg and timing."""

from copy import copy, deepcopy
from dataclasses import replace
from math import dist
from random import Random

import pytest
from carry_defense_lab import pause, sample, view

from dota_items.data.carry_defense_choice import decide
from dota_items.data.carry_defense_teleport import anchors, scroll, timing
from dota_items.data.carry_relay_wave import Tower, group
from dota_items.data.carry_response_mobility import DETOUR
from dota_items.data.whole_wave_review import ACCESS
from dota_items.workflow import carry_defense_examples as x


def _kit(
    change=None, *, state=0, unknown=False, mana=430, duplicate=False, missing=False, boots=False
):
    w = sample()[0]
    t = x.SAVE
    frame = deepcopy(w.frames[t])
    gear = frame["heroes"][w.track.name]["movement"]
    first = gear["moves"][0]
    first.update(change or {})
    gear["state"] = state
    if missing:
        gear["moves"] = []
    if unknown:
        gear["unknown_slots"] = [15]
    if duplicate:
        gear["moves"].append(first.copy())
    if boots:
        gear["moves"].append(dict(first, family="travel", slot=3))
    track = copy(w.track)
    track.views = {
        **track.views,
        t: replace(track.views[t], mana=(mana, 600) if mana is not None else None),
    }
    return scroll(replace(w, track=track, frames={**w.frames, t: frame}), t)


@pytest.mark.parametrize(
    ("care", "block"),
    [
        (dict(missing=True), "absent"),
        (dict(duplicate=True), "ambiguous"),
        (dict(unknown=True), "slot_unknown"),
        (dict(mana=74), "mana"),
        (dict(mana=None), "mana_unknown"),
        (dict(state=None), "control_unknown"),
        (dict(state=1), "rooted"),
        (dict(state=16), "muted"),
        (dict(state=32), "stunned"),
        (dict(state=64), "hexed"),
        (dict(change=dict(slot=0)), "special_slot"),
        (dict(change=dict(item=False)), "ambiguous"),
        (dict(change=dict(cost=None)), "mana_unknown"),
        (dict(change=dict(charges=0)), "empty"),
        (dict(change=dict(charges=True)), "count_unknown"),
        (dict(change=dict(charges=None)), "count_unknown"),
        (dict(change=dict(cooldown=-1)), "cooldown_unknown"),
        (dict(change=dict(cooldown=41)), "cooldown_positive"),
        (dict(change=dict(activated=False)), "activated"),
        (dict(change=dict(hidden=True)), "hidden"),
        (dict(change=dict(phase=True)), "phase"),
        (dict(change=dict(phase=None)), "phase_unknown"),
    ],
)
def test_scroll_evidence_required(care, block):
    kit = _kit(**care)
    assert not kit["ready"] and block in kit["blocks"]
    assert decide(dict(view(x.SAVE), kit=kit), 1)["reason"] == "scroll"


def test_boots_are_not_a_second_scroll_and_recent_use_is_not_a_destination():
    assert _kit(mana=75, boots=True)["ready"]
    assert not _kit(missing=True, boots=True)["ready"]
    assert view(x.COOLING)["kit"]["blocks"] == ["cooling"]
    assert view(x.COOLING)["kit"]["item"]["seconds"] == 17
    assert view(x.PENDING)["kit"]["recent"] is None
    for n in range(1, 11):
        assert view(x.PENDING, n)["kit"]["recent"] == x.PENDING
        assert pause(x.PENDING, n)["decision"]["reason"] == "pending"
    assert view(x.PENDING, 11)["kit"]["recent"] is None
    assert "empty" in view(x.PENDING, 11)["kit"]["blocks"]


def test_clock_changes_only_if_a_critical_assumption_changes():
    a = view(x.SAVE)
    assert a["direct"]["walk"] == 13.4 and a["gap"] == -3.4
    g = a["anchors"][0]
    assert g["distance"] == 550 and g["walk"] == 1.5 and g["slow"] == 1.8
    assert timing(g, 10, 5, 2, False) == dict(time=8.5, spare=1.5)
    assert timing(g, 10, 5, 4, True) == dict(time=10.8, spare=-0.8)
    assert decide(a, 1, delay=4)["reason"] == "late"
    short = view(x.SHORT)
    assert decide(short, 1, channel=3)["best"]["spare"] == 0.5
    assert decide(short, 1, channel=5)["best"]["spare"] == -1.5
    assert decide(short, 1, channel=3, delay=2)["call"] == "help"
    exact = dict(short, wave=dict(short["wave"], eta=6.5))
    assert decide(exact, 1)["call"] == "tp" and decide(exact, 1, detour=True)["call"] == "help"


def test_longer_safe_anchor_is_preferred_to_contested_nearest_one():
    v = view(x.ALTERNATE)
    a, b = v["anchors"]
    assert a["goal"] and not b["goal"] and a["walk"] < b["walk"]
    assert a["near"] == 1 and a["risks"] == ["foe"] and not b["blocks"]
    assert decide(v, 1)["best"] == dict(via=2, time=7.8, spare=2.2, goal=False)
    assert decide(view(x.TRAP), 1)["reason"] == "unsafe"
    assert view(x.FOG, 1)["anchors"][0]["risks"] == ["fog"]
    assert view(x.FOG, 4)["anchors"][0]["risks"] == ["fog"]
    assert not view(x.FOG, 5)["anchors"][0]["risks"]


def test_walking_from_a_clear_tower_can_still_cross_a_threat():
    w = sample()[0]
    b = w.boards[x.SAVE]
    wave = group(w.boards, x.SAVE, x.road.FIRST)
    v = view(x.SAVE)
    danger = ((), [(4, wave.point)], ())
    a = anchors(b, wave, danger, v["kit"]["speed"], {})[0]
    # At 1200 exactly both points are exposed. Move the threat past that boundary.
    assert a["risks"] == ["fog"]
    concern = (wave.point[0], wave.point[1] + 100)
    for risk, why in [
        (((concern,), [], ()), "foe"),
        (((), [(3, concern)], ()), "fog"),
        (((), [], (replace(b.own[0], pos=wave.point),)), "tower"),
    ]:
        a = anchors(b, wave, risk, v["kit"]["speed"], {})[0]
        assert not a["risks"] and why in a["route"] and a["blocks"] == ["path"]
    a = anchors(b, wave, ((), [(5, concern)], ()), v["kit"]["speed"], {})[0]
    assert not a["blocks"]


def test_fragile_or_unobserved_anchor_is_not_an_insurance_policy():
    w = sample()[0]
    b = w.boards[x.ALTERNATE]
    wave = group(w.boards, x.ALTERNATE, x.road.FIRST)
    labels = {}
    v = view(x.ALTERNATE)
    a = anchors(b, wave, ((), [], ()), v["kit"]["speed"], labels)
    assert a[0]["label"] == 1 and a[1]["label"] == 2
    first = replace(b.own[0], hp=10, loss=10)
    new = replace(b.own[1], loss=None, key=(84, 2))
    b = replace(b, own=(new, first))
    a = anchors(b, wave, ((), [], ()), v["kit"]["speed"], labels)
    assert [r["label"] for r in a] == [1, 3]
    assert [r["blocks"] for r in a] == [["fragile"], ["history"]]
    a = anchors(b, wave, ((), [], ()), dict(field=None, reference=None), labels)
    assert all("speed" in r["blocks"] and r["walk"] is None for r in a)
    with pytest.raises(ValueError):
        anchors(replace(b, own=(new,)), wave, ((), [], ()), v["kit"]["speed"], labels)


def test_first_creep_and_possible_relief_are_different_clocks():
    v = view(x.RELIEF)
    a = decide(v, 1)
    assert v["wave"]["eta"] == 0 and v["pressure"]["inside"]
    assert a["tp"] == "relief" and a["best"]["spare"] == -6.5
    assert decide(v, 1, delay=2)["call"] == "help"
    for field, value in [("inside", 0), ("guards", 1), ("falling", False)]:
        assert decide(dict(v, pressure=dict(v["pressure"], **{field: value})), 1)["tp"] != "relief"
    assert decide(dict(v, direct=dict(v["direct"], walk=6.5)), 1)["tp"] == "late"


def test_random_geometry_total_never_rounds_down_and_includes_the_walk():
    w = sample()[0]
    b = w.boards[x.SAVE]
    wave = group(w.boards, x.SAVE, x.road.FIRST)
    rng = Random(81)
    for i in range(200):
        x0, y0 = (rng.randint(-7500, 7500) for _ in range(2))
        rate = rng.randint(155, 700)
        field = rng.randint(160, 600)
        g = Tower((88, i), (x0, y0), 74, 0, (1480, 2000))
        speed = dict(reference=rate, field=field)
        a = anchors(replace(b, own=(*b.own, g)), wave, ((), [], ()), speed, {})[-1]
        walk = max(0, dist(wave.point, g.pos) - ACCESS)
        for detour in (False, True):
            estimate = timing(a, wave.eta, 5, 2, detour)["time"]
            truth = 7 + walk * (DETOUR / min(rate, field) if detour else 1 / rate)
            assert truth - 1e-9 <= estimate < truth + 0.100001
