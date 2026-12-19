"""A chapter's first order groups cards. It cannot prove every action in the clip."""

import json
import shutil
import subprocess
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest

from dota_items.contracts.decision_match import clock
from dota_items.data.decision_match_ranking import primary, rank
from dota_items.data.decision_match_scores import blind_metrics
from dota_items.workflow import decision_match_world as world
from dota_items.workflow.decision_match import MatchBook


@pytest.fixture(scope="module")
def source():
    book = MatchBook()
    return {
        (p["item"]["match_id"], p["item"]["second"]): [p, a, o]
        for p, a, o in book.witnesses(book.freeze())
    }


def _find(layer, kind):
    return next(e for e in layer["events"] if e["kind"] == kind)


def _retime(event, t, step=0):
    for key in ("occurred", "received", "known"):
        event[key] = list(clock(t, step))


def _variants(source):
    # Independent changes at the ranking boundary. All events still have the
    # registered observer and a clock inside the outer disclosure window.
    def sample(t, m=401):
        return deepcopy(source[m, t])

    for t in (18, 46, 2140):
        p, a, o = sample(t)
        for e in a["events"]:
            if e["index"] == p["item"]["index"]:
                e.update(site="home", xy=p["state"]["sites"]["home"])
        yield f"unrelated move {t}", [p, a, o], []

    for m in (401, 410):
        for change in ("absent", "wrong creep", "after launch", "late", "on time"):
            p, a, o = sample(41, m)
            order = _find(a, "attack")
            if change == "absent":
                a["events"].remove(order)
            elif change == "wrong creep":
                order["target"] = [342, 1]
            elif change == "after launch":
                _retime(order, 44, 4)
            else:
                order["known"] = list(clock(49, int(change == "late")))
            yield f"attack {m} {change}", [p, a, o], ["credit"] if change == "on time" else []

    for kind in ("payment", "lethal"):
        p, a, o = sample(41)
        _find(o, kind)["target"] = [342, 1]
        yield f"receipt chain changed {kind}", [p, a, o], []

    p, a, o = sample(41)
    proof = primary(p, o)[1]
    seals = {e["id"] for e in o["events"] if e["kind"] == "close"}
    proof["refs"] = [k for k in proof["refs"] if k not in seals]
    yield "no proof that the payment second is closed", [p, a, o], []
    for t in (41, 42):
        p, a, o = sample(t, 410)
        impact = _find(o, "impact")
        o["events"].append(dict(impact, id=impact["id"][:-4] + "0767"))
        yield f"disputed impact is not a closed miss {t}", [p, a, o], []

    for t, site in ((41, "front"), (715, "camp"), (715, "lane")):
        p, a, o = sample(t)
        extra = next(e for e in o["events"] if e["kind"] == "payment" and e["site"] == site)
        o["events"].append(dict(extra, id=extra["id"][:-4] + "0812", batch=77, value=12))
        yield f"relabelled duplicate {site}", [p, a, o], []

    for t in (188, 1140):
        for change in ("other landing", "no channel", "late channel", "different caster target"):
            p, a, o = sample(t, 405)
            if change == "other landing":
                _find(a, "teleport")["xy"] = p["state"]["sites"]["other"]
            elif change == "different caster target":
                _find(a, "teleport")["target"] = [250, 1]
            elif change == "no channel":
                o["events"].remove(_find(o, "channel"))
            else:
                _retime(_find(o, "channel"), t + 5)
            # Missing channel evidence cannot certify a cancellation. A real
            # support order and a closed negative primary remain independent.
            expected = ["participate"] if change in ("no channel", "late channel") else []
            yield f"cancel {t} {change}", [p, a, o], expected

        p, a, o = sample(t)
        _find(a, "teleport")["xy"] = p["state"]["sites"]["other"]
        yield f"wrong destination {t}", [p, a, o], []

        p, a, o = sample(t)
        _retime(_find(a, "teleport"), t + 2)
        yield f"channel before order {t}", [p, a, o], []

        p, a, o = sample(t)
        _find(o, "damage")["target"] = [250, 1]
        yield f"other fight {t}", [p, a, o], []

        p, a, o = sample(t)
        proof = primary(p, o)[1]
        seals = {e["id"] for e in o["events"] if e["kind"] == "close"}
        proof["refs"] = [k for k in proof["refs"] if k not in seals]
        yield f"participation without a seal {t}", [p, a, o], []

        # Both alternatives tie the walk to the ally's departure. Only
        # the first preserves enough time to walk to the recorded arrival.
        p, a, o = sample(t, 409)
        _retime(_find(o, "ally_left"), t + 2)
        yield f"ordered when ally left {t}", [p, a, o], ["participate"]

        p, a, o = sample(t, 409)
        _retime(_find(a, "walk"), t + 4)
        yield f"insufficient walk time {t}", [p, a, o], []

    p, a, o = sample(715)
    w, proof = primary(p, o)
    seal = next(e for e in o["events"] if e["kind"] == "close" and e["occurred"][0] == 745)
    w["goals"]["clear"].update(status="no", refs=[seal["id"]])
    proof.update(status="no", refs=[seal["id"]])
    yield "erased visit despite a complete trajectory", [p, a, o], []

    p, a, o = sample(715)
    o["events"].remove(_find(o, "position"))
    yield "missing position before entry", [p, a, o], []

    p, a, o = sample(715)
    _find(a, "attack")["target"] = [412, 100]
    yield "move cannot replace the credited attack", [p, a, o], []

    p, a, o = sample(2290)
    _find(a, "withdraw")["xy"] = p["state"]["sites"]["high"]
    yield "push cannot replace the withdrawal", [p, a, o], []

    p, a, o = sample(2290, 405)
    _find(a, "push")["target"] = [291, 160]
    yield "same instant withdrawal cannot explain buyback", [p, a, o], ["death"]

    p, a, o = sample(2290, 410)
    primary(p, o)[0]["complete"] = False
    yield "unclosed negative", [p, a, o], []

    for m, t, kind in (
        (401, 18, "contact"),
        (401, 41, "credit"),
        (401, 46, "reach"),
        (401, 715, "catch"),
        (401, 1140, "participate"),
        (401, 2290, "escape"),
        (405, 188, "cancel"),
        (405, 2290, "buyback"),
        (406, 715, "catch"),
        (407, 18, "ally_left"),
        (407, 715, "catch"),
        (408, 715, "death"),
        (409, 715, "catch"),
        (409, 1140, "ally_left"),
        (410, 2290, "escape"),
    ):
        yield f"unchanged {m}/{t}", sample(t, m), [kind]


def _node(cases):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the independent summary consumer")
    result = subprocess.run(
        [node, Path(__file__).with_name("decision_match_action_chain.cjs")],
        input=json.dumps(cases).encode(),
        stdout=subprocess.PIPE,
        check=True,
        timeout=30,
    )
    return json.loads(result.stdout)


@pytest.mark.parametrize("consumer", ["python", "javascript"])
def test_order_qualification_preserves_independent_results_and_alternatives(source, consumer):
    examples = list(_variants(source))
    cases = {name: [row] for name, row, _ in examples}
    expected = {name: kinds for name, _, kinds in examples}
    if consumer == "python":
        actual = {name: rank(rows)["clips"] for name, rows in cases.items()}
    else:
        actual = _node(cases)
    assert {name: [c["kind"] for c in clips] for name, clips in actual.items()} == expected
    for name, rows in cases.items():
        if name.startswith("unchanged"):
            assert actual[name][0]["command"] == rows[0][1]["events"][0]["id"]


def test_unrelated_order_cannot_group_a_valid_hit_with_another_target(source):
    p, a, o = deepcopy(source[401, 41])
    wrong = dict(_find(a, "attack"), id="401.0.1.1.0444", target=[342, 1])
    _retime(wrong, 42)
    a["events"].insert(0, wrong)
    rows = [[p, a, o]]
    expected = _find(a, "cast")["id"]
    assert rank(rows)["clips"][0]["command"] == expected
    assert _node({"hit": rows})["hit"][0]["command"] == expected


def test_walk_does_not_start_a_cancelled_teleport_on_either_adjacent_prompt():
    book = MatchBook()
    s = next(s for s in world.schedule() if s.player.match_id == 405 and s.second == 188)
    cancel = next(e for e in world.results(s) if e.kind == "cancel")

    def results(point):
        rows = world.results(point)
        if point.index == 3:
            return (*rows, replace(cancel, player=point.player, ordinal=777))
        return rows

    book._read_results = results
    frozen = book.freeze(406)
    rows = book.witnesses(frozen)
    assessment = blind_metrics([p for _, p in frozen], rows)
    assert assessment["scheduled"] == 16
    selection = rank(rows)
    cues = [r for r in selection["trace"] if r["kind"] == "cancel"]
    assert len(cues) == 2 and all(not c["eligible"] for c in cues)
    assert not any(c["kind"] == "cancel" for c in selection["clips"])
    assert _node({"walk": rows})["walk"] == selection["clips"]


def test_attack_confirmation_after_the_first_deadline_is_usable_at_the_next_one():
    book = MatchBook()

    def activity(point):
        return tuple(
            replace(e, known=clock(49, 1)) if e.index == 1 and e.kind == "attack" else e
            for e in world.activity(point)
        )

    book._read_action = activity
    frozen = book.freeze(401)
    rows = book.witnesses(frozen)
    metric = blind_metrics([p for _, p in frozen], rows)
    assert metric["by_topic"]["hit"]["outcomes"]["yes"] == 2
    selected = rank(rows)
    credits = [r for r in selected["trace"] if r["kind"] == "credit"]
    assert [(r["second"], r["eligible"]) for r in credits] == [(41, False), (42, True)]
    assert _node({"delayed": rows})["delayed"] == selected["clips"]


def test_complete_public_journeys_keep_the_first_relevant_command_and_show_the_same_cards(source):
    matches = {str(m): [r for (n, _), r in source.items() if m == n] for m in range(401, 411)}
    summaries = _node(matches)
    totals = {"eligible": 0, "representatives": 0, "shown": 0}
    for name, rows in matches.items():
        selected = rank(rows)
        assert summaries[name] == selected["clips"]
        for key in totals:
            totals[key] += selected["counts"][key]
        for cue in selected["trace"]:
            if cue["eligible"]:
                p, a, _ = source[int(name), cue["second"]]
                first = next(e for e in a["events"] if e["index"] == p["item"]["index"])
                assert cue["command"] == first["id"]
    assert totals == dict(eligible=134, representatives=61, shown=43)
