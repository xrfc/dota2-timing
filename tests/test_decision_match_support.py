"""A later instruction cannot rewrite a completed journey in a longer prefix."""

from dataclasses import replace

import pytest
from test_decision_match_checks import consume

from dota_items.contracts.decision_match import clock
from dota_items.data.decision_match_ranking import rank
from dota_items.data.decision_match_scores import blind_metrics
from dota_items.workflow import decision_match_world as world
from dota_items.workflow.decision_match import MatchBook


def _report(*extras, reverse=False):
    def extend(s, commands):
        current = world.activity(s) if commands else world.results(s)
        if s.index not in (3, 5):
            return current
        template = world.activity(s)[0]
        changed = list(current)
        for ordinal, (kind, offset) in enumerate(extras, 8000):
            if (kind in ("walk", "teleport", "unrelated")) != commands:
                continue
            at = clock(s.anchor + offset)
            changed.append(
                replace(
                    template,
                    ordinal=ordinal,
                    occurred=at,
                    received=at,
                    known=at,
                    kind="walk" if kind == "unrelated" else kind,
                    target=(251, template.batch) if kind == "unrelated" else template.target,
                )
            )
        return tuple(reversed(changed)) if reverse else tuple(changed)

    book = MatchBook()
    book._read_action = lambda s: extend(s, True)
    book._read_results = lambda s: extend(s, False)
    frozen = book.freeze(401)
    report = book.retrospective(
        dict(selection_id=frozen[0][1]["selection_id"], purpose="post_game_summary")
    )
    rows = report["evidence"]
    assert blind_metrics([p for _, p in frozen], rows)["scheduled"] == 16
    consume(catalog=book.catalog(), confirmed=[report])
    return rows


def _support(rows):
    selected = [r for r in rows if r[0]["item"]["topic"] == "support"]
    assert [p["item"]["second"] for p, _, _ in selected] == [188, 189, 1140, 1141]
    for _, a, o in selected:
        events = {r["id"]: r for r in a["events"] + o["events"]}
        windows = {w["span"]: w["goals"] for w in o["windows"]}
        yield events, windows


@pytest.mark.parametrize(
    ("change", "reverse"),
    [
        (("walk", 9), False),
        (("walk", 9), True),
        (("walk", 3), False),
        (("teleport", 9), False),
        (("unrelated", 9), False),
        (("cancel", 9), False),
    ],
)
def test_completed_arrival_survives_later_or_impossible_alternative(change, reverse):
    rows = _report(change, reverse=reverse)
    for events, windows in _support(rows):
        for span, goals in windows.items():
            assert goals["arrive"]["status"] == "yes"
            assert [events[r]["kind"] for r in goals["arrive"]["refs"]] == ["channel", "arrive"]
            if span >= 20:
                assert goals["participate"]["status"] == "yes"
                assert goals["credit"]["status"] == "yes"
    assert not any(t["kind"] == "cancel" and t["eligible"] for t in rank(rows)["trace"])


@pytest.mark.parametrize("extras", [(), (("walk", 9),), (("channel", 7), ("arrive", 11))])
def test_cancel_between_channel_and_arrival_cannot_be_evaded(extras):
    rows = _report(("cancel", 5), *extras)
    for _, windows in _support(rows):
        for span, goals in windows.items():
            assert goals["arrive"]["status"] == goals["participate"]["status"] == "conflict"
            if span >= 20:
                assert goals["credit"]["status"] == "yes"


def test_second_cast_after_cancel_can_only_explain_the_later_arrival():
    rows = _report(("cancel", 5), ("teleport", 6), ("channel", 7), ("arrive", 11), reverse=True)
    for events, windows in _support(rows):
        for span, goals in windows.items():
            if span <= 8:
                assert goals["arrive"]["status"] == "conflict"
                continue
            assert goals["arrive"]["status"] == "yes"
            assert [events[r]["id"].split(".")[-1] for r in goals["arrive"]["refs"]] == [
                "8002",
                "8003",
            ]
            assert goals["participate"]["status"] == "no"
            assert goals["credit"]["status"] == "yes"
    assert any(t["kind"] == "cancel" and t["eligible"] for t in rank(rows)["trace"])


def test_cancel_on_the_same_tick_as_arrival_is_still_ambiguous():
    for _, windows in _support(_report(("cancel", 6))):
        assert {g["arrive"]["status"] for g in windows.values()} == {"conflict"}


def test_new_cancel_has_its_own_channel_after_an_earlier_success():
    rows = _report(("teleport", 7), ("channel", 8), ("cancel", 9))
    for _, windows in _support(rows):
        assert {g["arrive"]["status"] for g in windows.values()} == {"yes"}
        assert windows[20]["participate"]["status"] == "yes"
    assert any(t["kind"] == "cancel" and t["eligible"] for t in rank(rows)["trace"])
