"""Closed-loop response trials use the previous position; future damage is only a marker."""

from dota_items.data.carry_response import review
from dota_items.data.carry_response_follow import _follow
from dota_items.workflow.carry_response_examples import PATIENT, URGENT, _event, example


def test_no_anticipation_of_a_teammate_reversal():
    targets = {0: (0, 3000), 1: (3000, 0), 2: (3000, 0)}
    result = _follow((0, 0), targets, 300, 0, None, None, 1)
    assert result["gap"] == 3015
    assert result["first"] is None and result["inside"] is False
    targets[2] = (0, 0)
    revised = _follow((0, 0), targets, 300, 0, None, None, 1)
    assert revised["first"] == 2 and revised["gap"] == result["gap"]


def test_hindsight_changes_the_comparison_not_the_pause_or_the_judgment():
    h, f, e = example()
    old = review(h, f, e)["teams"][0]["cases"][0]
    e.append(_event(PATIENT + 11, 5, 1))
    edited = review(h, f, sorted(e, key=lambda x: x["tick"]))["teams"][0]["cases"][0]
    assert old["alert"] == edited["alert"] and old["contact"] == edited["contact"]
    assert old["assessment"] == edited["assessment"]
    assert old["pursuit"][0]["hit"] is None
    (comparison,) = edited["pursuit"]
    assert comparison["hit"] == PATIENT + 11 and comparison["inside"] is False
    now, later, *_ = comparison["rows"]
    assert now["normal"]["inside"] is True
    assert not now["slow"]["inside"] and not later["normal"]["inside"]
    assert now["normal"]["first"] == PATIENT + 10


def test_anchor_loss_is_checked_by_id_and_cannot_change_the_earlier_forecast():
    h, f, e = example()
    f[URGENT + 6]["objectives"][1]["entity_serial"] += 1
    case = review(h, f, e)["teams"][0]["cases"][1]
    assert case["alert"]["travel"]["trip"]["eta"] == 5
    first, later, *_ = case["pursuit"][0]["rows"]
    assert first["normal"]["first"] == URGENT + 5
    assert later["normal"]["first"] is None and later["normal"]["invalid"]


def test_no_projection_through_actor_gap():
    h, f, e = example()
    f[PATIENT + 6]["heroes"]["fake-0"]["visibility"]["radiant"] = "unknown"
    v = review(h, f, e)["teams"][0]["cases"][0]["pursuit"][0]
    assert v["end"] == PATIENT + 5 and all(r["normal"]["first"] is None for r in v["rows"])
