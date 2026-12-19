"""Exercise readouts and delayed evidence only in explicitly disclosed batches."""

from dataclasses import replace

import pytest
from test_decision_match_action_chain import _node
from test_decision_match_checks import consume

from dota_items.contracts.decision_match import clock
from dota_items.data.decision_match_ranking import rank
from dota_items.data.decision_match_scores import blind_metrics
from dota_items.workflow import decision_match_world as world
from dota_items.workflow.decision_match import MatchBook


def _sample(changes, match=401):
    def observe(s):
        original = world.state(s)
        if s.second in changes:
            original["hits"] = changes[s.second]
        return original

    book = MatchBook()
    book._observe = observe
    return book, book.freeze(match)


@pytest.mark.parametrize("changes", [{1141: 75}, {1141: None, 2140: 75}])
def test_no_decrease_even_when_the_last_confirmed_packet_only_recorded_74(changes):
    book, frozen = _sample(changes)
    # Each start can still be revealed on its own, without asking for any other start.
    rows = [book.witnesses([pair])[0] for pair in frozen]
    assert rows[10][0]["state"]["hits"] == 90
    with pytest.raises(ValueError, match="Last-hit count"):
        book.witnesses(frozen)
    with pytest.raises(ValueError, match="Last-hit count"):
        rank(rows)
    with pytest.raises(ValueError, match="Last-hit count"):
        blind_metrics([p for _, p in frozen], list(reversed(rows)))
    report = MatchBook().retrospective(
        dict(selection_id=rows[0][0]["selection_id"], purpose="post_game_summary")
    )
    report["evidence"] = rows
    consume(catalog=book.catalog(), inconsistent=[report])


@pytest.mark.parametrize(
    ("match", "changes"),
    [(401, {1141: None}), (401, {1141: 91}), (401, {1141: 90})],
)
def test_equal_growing_and_missing(match, changes):
    book, frozen = _sample(changes, match)
    report = book.retrospective(
        dict(selection_id=frozen[0][1]["selection_id"], purpose="post_game_summary")
    )
    rows = report["evidence"]
    assert blind_metrics([p for _, p in frozen], list(reversed(rows)))["scheduled"] == 16
    consume(catalog=book.catalog(), confirmed=[report])


def test_later_life_is_a_distinct_history_when_no_earlier_count_for_it_was_disclosed():
    book, frozen = _sample({1140: 2, 1141: 3}, 408)
    rows = book.witnesses(
        [pair for pair in frozen if pair[0].selection.topic in ("support", "opening")]
    )
    assert {(p["state"]["life"], p["state"]["hits"]) for p, _, _ in rows} >= {(1, 54), (2, 2)}
    assert _node({"other": rows})["other"] == rank(rows)["clips"]


@pytest.mark.parametrize(
    ("tick", "value", "accepted"),
    [
        (46, 1, True),
        (46, 0, False),
        (45, 2, False),
        (45, 0, True),
        (47, 0, False),
    ],
)
def test_batch_uses_occurrence_order_even_for_delayed_repeated_packets(tick, value, accepted):
    book, frozen = _sample({})
    packet = next(
        e
        for e in world.results(frozen[2][0].selection)
        if e.kind == "hits" and e.occurred == clock(46)
    )
    delayed = replace(
        packet, occurred=clock(tick), received=clock(47), known=clock(47, 1), value=value
    )

    def results(s):
        rows = tuple(e for e in world.results(s) if e.id != packet.id)
        if clock(s.second) < delayed.occurred and delayed.known <= clock(s.second + 30):
            return (*rows, delayed)
        return rows

    book._read_results = results
    if accepted:
        summary = book.retrospective(
            dict(selection_id=frozen[0][1]["selection_id"], purpose="post_game_summary")
        )
        consume(catalog=book.catalog(), confirmed=[summary])
    else:
        with pytest.raises(ValueError, match="Last-hit count"):
            book.witnesses(frozen)
