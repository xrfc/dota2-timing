"""Selection can look back. A decision screen must never learn its outcome."""

from copy import deepcopy
from dataclasses import asdict

import pytest
from carry_focus_lab import SOURCES, choice, pair, result
from carry_recovery_lab import counters, world
from test_carry_defense_visibility import _reflect, prefix

from dota_items.data.carry_focus import _forks, review
from dota_items.data.carry_focus_choices import ordinary, returning
from dota_items.data.carry_pace_activity import snapshot
from dota_items.data.carry_recovery import with_pace
from dota_items.data.carry_recovery_options import freeze
from dota_items.storage import json_bytes
from dota_items.workflow.carry_focus_notes import project
from dota_items.workflow.carry_focus_questions import advice, question


@pytest.mark.parametrize("source", SOURCES)
def test_reconstruct_candidate_views_after_masking_current_actions_and_later_frames(source):
    w = world(SOURCES[source].example())
    pace, recovery = pair(source)
    rows = pace["teams"][0]["timeline"]["rows"]
    cases = recovery["teams"][0]["cases"]
    for f in _forks(rows, cases):
        visible = prefix(w, f.at)
        scene = snapshot(visible, f.at)
        assert scene == f.scene
        if f.stage == "recovery":
            view, _ = freeze(visible, f.origin, f.at)
            assert returning(f.origin, scene, view) == f
        elif f.stage != "nearby":
            # Reuse the previously frozen projection, without any retrospective marker.
            assert list(ordinary(f.at, scene, [f.prompt])) == [f]
        prompt = question(asdict(f))
        assert len(prompt["votes"]) >= 2
        assert not {
            "gold",
            "role",
            "last_hits",
            "cash",
            "receipt",
            "actual",
            "marks",
            "rank",
            "activity",
            "summary",
            "work",
            "death",
            "hit_at",
            "budget",
            "assessment",
            "tail",
            "balance",
            "reasons",
            "payment",
            "trace",
        } & set(json_bytes(asdict(f)).decode().split('"'))
        assert not any(
            word in str(prompt) for word in ("收款", "实收", "入选者", "本人打到英雄", "到账")
        )
        assert advice(f.stage, f.prompt)["change"]


def _select(args):
    return review(*with_pace(*args))["teams"][0]["report"]["picks"]


@pytest.mark.parametrize("scale", [0, 99])
def test_removing_all_gold_or_multiplying_it_does_not_change_selection_or_first_work(scale):
    args = SOURCES["recovery"].example()
    events = args[2]
    if scale:
        for e in events:
            if e["log_type"] == "GOLD":
                e["value"] *= scale
    else:
        events[:] = [e for e in events if e["log_type"] != "GOLD"]
    counters(args)
    changed = _select(args)
    original = result("recovery")["teams"][0]["report"]["picks"]
    for a, b in zip(original, changed, strict=True):
        assert (a["rank"], a["question"], a["actual"]) == (b["rank"], b["question"], b["actual"])
        assert a["money"] != b["money"]
        if not scale:
            assert b["actual"]["hit"] is not None
            assert b["money"]["batches"] == [] and b["money"]["link"] is None


def test_same_observation_with_a_new_action_at_the_decision_preserves_the_question():
    args = SOURCES["recovery"].example()
    _, frames, events = args
    before = choice(636, "recovery")["question"]
    events[:] = [e for e in events if e["t"] < 636]
    for t in range(637, 1500):
        frames[t]["units"] = []
        frames[t]["objectives"] = []
    a, b = with_pace(*args)
    after = b["teams"][0]["cases"][0]
    p = after["pauses"][5]
    assert after["actual"]["hit"] is None
    f = returning(630, a["teams"][0]["timeline"]["rows"][36]["view"], p["view"])
    assert asdict(f) == before
    assert question(asdict(f)) == question(before)


def test_changed_same_second_action_and_all_later_events_cannot_appear_in_tp_question():
    h, frames, events = SOURCES["pace"].example()
    before = choice(660)["question"]
    erased = [e for e in events if e["t"] < 660]
    for t in range(661, 1500):
        frames[t]["units"] = []
        frames[t]["objectives"] = []
    pace, _ = with_pace(h, frames, erased)
    row = pace["teams"][0]["timeline"]["rows"][60]
    after = next(f for f in ordinary(660, row["view"], row["pauses"]) if f.stage == "defense")
    assert asdict(after) == before
    assert advice(after.stage, after.prompt) == advice(before["stage"], before["prompt"])


def test_reveal_rank_ledger_and_recovery_length_are_not_part_of_the_scene_or_answer():
    src = deepcopy(result("recovery"))
    x, y = src["teams"][0]["report"]["picks"][:2]
    original = project({"review": src}, True)["teams"][0]["cards"][0]
    x["rank"] = 3
    x["money"]["batches"][0]["lines"][0]["gold"] = 7239
    x["recovery"] = y["recovery"]
    x["trace"][0]["step"] = 111
    altered = project({"review": src}, True)["teams"][0]["cards"][0]
    assert altered["result"] != original["result"]
    assert altered["pause"] == original["pause"] and altered["advice"] == original["advice"]


def test_side_swap_preserves_entire_selection_and_receipts():
    h, f, e = SOURCES["pace"].example()
    for tick in h.values():
        for row in tick.values():
            _reflect(row)
    for frame in f.values():
        for obj in [
            *frame["heroes"].values(),
            *frame["units"],
            *frame["objectives"],
            *frame["camps"],
            *frame["fountains"],
        ]:
            _reflect(obj)
    for item in e:
        item["visible_radiant"], item["visible_dire"] = (
            item["visible_dire"],
            item["visible_radiant"],
        )
        for role in ("attacker", "target"):
            if item[role + "_team"] in (2, 3):
                item[role + "_team"] = 5 - item[role + "_team"]
            item[role + "_name"] = item[role + "_name"].replace("badguys", "goodguys")
    flipped = review(*with_pace(h, f, e))
    assert flipped["teams"] == result()["teams"][::-1]


def test_no_evidence_leaves_an_identified_player_with_no_cards():
    h, f, e = SOURCES["pace"].example()
    f[900]["heroes"]["fake-5"]["counters"]["last_hits"] = 80
    both = review(*with_pace(h, f, e))
    assert both["teams"][0] == result()["teams"][0]
    second = both["teams"][1]
    assert second["role"]["status"] == "qualified"
    assert second["report"]["picks"] == [] and not second["report"]["sequence"]["batches"]
    assert second["report"]["counts"]["eligible"] == 0


def test_no_replacement_player_if_the_lane_proof_is_incomplete():
    h, f, e = SOURCES["pace"].example()
    h[277].pop("fake-1")
    data = review(*with_pace(h, f, e))
    assert [t["report"] for t in data["teams"]] == [None, None]
    assert data["teams"][0]["role"]["status"] == "incomplete_lane"
