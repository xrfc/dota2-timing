"""Synthetic observer, source, clock, entity and anti-leakage regression for transition cases."""

from copy import deepcopy
from dataclasses import FrozenInstanceError, asdict, replace
from itertools import permutations

import pytest
from test_transition_player import inputs, list_frame_prefix

from dota_items.contracts.decision_case import Camp, EvidenceLink, Readiness, Target
from dota_items.contracts.review_conclusion import REQUIRED_CONDITIONS
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.decision_case import before_view, decision_at, link_evidence
from dota_items.data.decision_conditions import candidates, skill_state
from dota_items.data.transition_player import observe
from dota_items.storage import digest, hashes, json_bytes, verify_files
from dota_items.workflow import decision_demo as demo
from dota_items.workflow.transition_player import build_timeline


def point_from(selection, frame, **options):
    actor = observe(selection.player, frame, resource_index=0)
    return decision_at(actor, frame, resource_index=0, **options)


@pytest.fixture
def sight():
    selection = demo.schedule()[0]
    frame = demo.observation_frame(selection)
    for row in frame["units"]:
        if row["team"] == 3:
            row["observed_wave_member"] = True
    frame["heroes"][0]["readiness"] = {
        "equipped_slots": [0, 2],
        "attack_ready": False,
        "skill_slot": 1,
        "learned": True,
        "mana_cost": 100,
        "cooldown_s": 0.04,
    }
    return selection, frame


def test_pre_view_is_canonical_immutable_and_ignores_hidden_payloads(sight):
    selection, frame = sight
    frame["heroes"][1]["visibility"] = {"radiant": "hidden"}
    reference = point_from(selection, frame)
    assert reference.case_id == protocol_digest(asdict(reference))
    assert reference.focus.entity == (341, 5)
    assert len(reference.wave) == 3
    with pytest.raises(FrozenInstanceError):
        reference.actor.second = 899
    for hidden in ("hidden", "unknown"):
        frame["heroes"][1].update(
            x=object(),
            y=object(),
            health=object(),
            life_state=object(),
            entity_serial=object(),
            visibility={"radiant": hidden},
        )
        frame["units"].reverse()
        frame.update(winner=3, future={"death": True, "income": 10000})
        assert json_bytes(before_view(point_from(selection, frame))) == json_bytes(
            before_view(reference)
        )
    old = reference.case_id
    frame["heroes"][0]["readiness"]["equipped_slots"].append(3)
    assert reference.case_id == old
    assert point_from(selection, frame).case_id != old
    frame["heroes"][0]["readiness"]["equipped_slots"].pop()
    frame["units"][0]["health"] += 1
    assert point_from(selection, frame).case_id != old
    assert (
        replace(reference, actor=replace(reference.actor, tick=reference.actor.tick + 1)).case_id
        != old
    )


def test_156_prefix_and_full_archive_verification_have_different_jobs(tmp_path):
    settings = inputs()
    rows = list_frame_prefix(640)
    rows[620]["units"] = []

    def project(frames):
        samples = build_timeline(**settings, frames=frames, stop_exclusive=621)
        p = decision_at(samples[-1], rows[620], resource_index=8)
        return json_bytes(before_view(p))

    original = project(iter(rows))
    assert project(iter(rows[:621])) == original
    path = tmp_path / "synthetic.json"
    path.write_bytes(json_bytes(rows[620:]))
    original_hashes = hashes(tmp_path)
    verify_files(tmp_path, original_hashes)
    for row in rows[621:]:
        row["heroes"][0].update(
            health=0,
            life_state=2,
            x=999999,
            y=-999999,
            mana=0,
            counters={"last_hits": 9000, "creep": 99999},
        )
        row["heroes"].append({"hero": "future_opponent", "x": 0, "y": 0})
        row["events"] = ["cast", "purchase", "turn", "win"] * 17
    path.write_bytes(json_bytes(rows[620:]))
    with pytest.raises(ValueError, match="changed"):
        verify_files(tmp_path, original_hashes)
    assert project(iter(rows)) == original

    def guarded():
        yield from rows[:621]
        pytest.fail("Read beyond the selected instant")

    assert project(guarded()) == original


def test_last_known_position_is_not_a_current_enemy_or_a_future_fix(sight):
    selection, frame = sight
    previous = point_from(selection, frame)
    frame.update(t=621, tick=previous.actor.tick + 30, net_tick=previous.actor.net_tick + 30)
    frame["heroes"][1].update(visibility={"radiant": "hidden"}, x=10**7)
    later = point_from(selection, frame, history=(previous,))
    assert len(later.last_seen) == 1
    seen = later.last_seen[0]
    assert seen.second == 620 and seen.target.entity == (200, 5)
    assert seen.position == next(u.position for u in previous.units if u.target == seen.target)
    assert all(u.target != seen.target for u in later.units)
    other = replace(seen, target=replace(seen.target, entity=(201, 1)))
    assert len(replace(later, last_seen=(seen, other)).last_seen) == 2
    with pytest.raises(ValueError, match="clock"):
        replace(later, last_seen=(seen, replace(other, net_tick=other.net_tick + 1)))
    with pytest.raises(ValueError, match="observer or clock"):
        point_from(selection, frame, history=(later,))
    with pytest.raises(ValueError, match="observer or clock"):
        point_from(selection, frame, history=(demo.observation(demo.schedule()[1]),))
    frame["heroes"][1].update(entity_serial=9, visibility={"radiant": "visible"})
    assert not point_from(selection, frame, history=(previous,)).last_seen


def test_resource_stock_access_and_clear_are_independent(sight):
    selection, frame = sight
    camp = Camp(44, (600, -4300), 220)
    neutral = dict(
        frame["units"][0],
        entity_index=410,
        team=4,
        x=16384 + 600,
        y=16384 - 4300,
        class_name="CDOTA_BaseNPC_Creep_Neutral",
        observed_wave_member=False,
    )
    neutral["visibility"] = {"radiant": "hidden"}
    frame["units"].append(neutral)
    view = point_from(selection, frame, camp=camp)
    lane, jungle = candidates(view)
    for c in (lane, jungle):
        assert c["feasibility_status"] == "unknown"
        assert [r["name"] for r in c["conditions"][:4]] == list(
            REQUIRED_CONDITIONS[c["action_type"]]
        )
        assert all(
            r["second"] == selection.second and r["tick"] == view.actor.tick
            for r in c["conditions"]
        )
    assert lane["conditions"][0]["status"] == "met"
    assert lane["conditions"][1]["status"] == "unknown"
    assert jungle["conditions"][0]["status"] == "unknown"
    assert jungle["nearest_resource_distance"] is None
    neutral["x"] = object()
    assert point_from(selection, frame, camp=camp) == view
    neutral.update(visibility={"radiant": "visible"}, x=16384 + 600)
    view = point_from(selection, frame, camp=camp)
    jungle = candidates(view)[1]
    assert view.focus.kind == "lane"
    assert jungle["nearest_resource_distance"] == 600
    assert [r["status"] for r in jungle["conditions"][:4]] == [
        "met",
        "unknown",
        "unknown",
        "unknown",
    ]
    frame["heroes"][0]["x"] += 590
    inside = point_from(selection, frame, camp=camp)
    assert [r["status"] for r in candidates(inside)[1]["conditions"][:4]] == [
        "met",
        "met",
        "unknown",
        "unknown",
    ]
    frame["heroes"][0]["life_state"] = 1
    down = point_from(selection, frame, camp=camp)
    assert down.readiness is None
    assert all(action["feasibility_status"] == "unmet" for action in candidates(down))
    frame["heroes"][0]["life_state"] = None
    del frame["units"]
    unknown = point_from(selection, frame, camp=camp)
    assert not unknown.unit_feed and unknown.actor.status == "life_unknown"
    assert all(action["feasibility_status"] == "unknown" for action in candidates(unknown))


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({}, "unmet"),
        ({"cooldown_s": 0}, "met"),
        ({"cooldown_s": None}, "unknown"),
        ({"cooldown_s": 0, "learned": False}, "unmet"),
        ({"cooldown_s": 0, "mana_cost": 90000}, "unmet"),
    ],
)
def test_readiness_is_one_prerequisite_only(sight, change, status):
    selection, frame = sight
    frame["heroes"][0]["readiness"].update(change)
    point = point_from(selection, frame)
    assert skill_state(point) == status
    assert all(c["feasibility_status"] == "unknown" for c in candidates(point))


@pytest.mark.parametrize(
    "kwargs",
    [
        {"equipped_slots": (1, 1)},
        {"equipped_slots": (True,)},
        {"skill_slot": -1},
        {"learned": True},
        {"attack_ready": 1},
        {"skill_slot": 1, "cooldown_s": float("nan")},
        {"skill_slot": 2, "mana_cost": -1},
    ],
)
def test_untrusted_skill_and_inventory_fields(kwargs):
    with pytest.raises(ValueError):
        Readiness(**kwargs)


def link(point, **changes):
    a = point.actor
    seed = EvidenceLink(
        digest("first"),
        "whole_wave",
        a.player,
        a.entity,
        a.second,
        a.tick,
        a.net_tick,
        a.second - 3,
        a.second + 8,
        point.focus,
        point.wave,
    )
    return replace(seed, **changes)


def test_two_waves_overlap_one_decision_without_forcing_one_parent(sight):
    p = point_from(*sight)
    a = p.actor
    first = link(p)
    other = link(
        p,
        reference=digest("second"),
        start=a.second,
        end=a.second + 3,
        tick=a.tick + 1,
        net_tick=a.net_tick + 1,
        members=p.wave[1:],
    )
    recycled = link(
        p,
        reference=digest("third"),
        module="arrival",
        start=a.second,
        target=replace(p.focus, entity=(p.focus.entity[0], p.focus.entity[1] + 1)),
        members=(),
    )
    expect = link_evidence(p, (first, other, recycled))
    assert all(
        link_evidence(p, order) == expect for order in permutations((first, other, recycled))
    )
    rows = {r["reference"]: r for r in expect}
    assert rows[first.reference]["covers"] and rows[first.reference]["in_wave"]
    assert not rows[first.reference]["same_window"]
    assert rows[other.reference]["same_second"] and not rows[other.reference]["exact_tick"]
    assert rows[other.reference]["overlap_samples"] == 4 and not rows[other.reference]["covers"]
    assert not rows[other.reference]["in_wave"]
    assert rows[recycled.reference]["same_window"] and not rows[recycled.reference]["same_target"]
    assert rows[recycled.reference]["in_wave"] is None
    assert link_evidence(p, ()) == []
    before = before_view(p)
    assert first.reference not in str(before)
    for bad in (
        replace(first, player=replace(a.player, match_id=a.player.match_id + 1)),
        replace(first, player=replace(a.player, source_identity=digest("wrong"))),
        replace(first, actor_entity=(a.entity[0], a.entity[1] + 1)),
        replace(first, net_tick=a.net_tick + 1),
        replace(first, second=first.second - 1),
    ):
        with pytest.raises(ValueError):
            link_evidence(p, (bad,))
    with pytest.raises(ValueError):
        link_evidence(p, (first, first))
    # Both are individually later than the observation, but disagree at a shared tick.
    conflict = replace(other, reference=digest("independent"), net_tick=other.net_tick + 1)
    assert link_evidence(p, (conflict,))
    with pytest.raises(ValueError, match="clock"):
        link_evidence(p, (other, conflict))


@pytest.mark.parametrize(
    "error", ["actor", "tick", "observer", "wrong_side", "duplicate", "invalid_hp", "protocol"]
)
def test_foreign_ambiguous_or_invalid_frames_do_not_publish(sight, error):
    selection, frame = sight
    point = point_from(selection, frame)
    other = deepcopy(frame)
    with pytest.raises(ValueError):
        if error == "actor":
            other["heroes"][0]["entity_serial"] += 1
        elif error == "tick":
            other["tick"] += 1
        elif error == "observer":
            replace(point.actor.player, observer_team=3)
        elif error == "wrong_side":
            Target((1, 2), 4, "lane")
        elif error == "duplicate":
            other["units"].append(deepcopy(other["units"][0]))
        elif error == "invalid_hp":
            other["units"][0]["health"] = float("nan")
        elif error == "protocol":
            replace(point.actor.player, build=6993)
        decision_at(point.actor, other, resource_index=0)
