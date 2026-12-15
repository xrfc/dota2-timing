"""Negative controls for the full path, separate from wire digests and metrics."""

from dataclasses import replace

import pytest
from test_decision_match import moment, read
from test_decision_service import request, ticket

from dota_items.contracts.decision_match import clock
from dota_items.workflow import decision_match_world as world
from dota_items.workflow.decision_match import MatchBook


def edit(s, kind, changes, *, action=False, second=None):
    events = (world.activity if action else world.results)(s)
    rows = list(events)
    i = next(
        i
        for i, r in enumerate(rows)
        if r.index == s.index and r.kind == kind and (second is None or r.occurred[0] == second)
    )
    rows[i] = replace(rows[i], **changes)
    return tuple(rows)


@pytest.mark.parametrize(
    "index,kind,bad",
    [
        (0, "spot", dict(target=(200, 3))),
        (0, "join", dict(target=None)),
        (0, "station", dict(xy=None)),
        (0, "close", dict(value=0)),
        (0, "close", dict(known=clock(24, 1))),
        (1, "payment", dict(value=None)),
        (1, "payment", dict(value=0)),
        (1, "impact", dict(value=None)),
        (1, "launch", dict(value=0)),
        (1, "hits", dict(value=None)),
        (2, "engaged", dict(site=None)),
        (2, "position", dict(xy=None)),
        (4, "position", dict(occurred=clock(716, 1), known=clock(716, 1), received=clock(716, 1))),
        (4, "position", dict(site="base")),
        (4, "next", dict(target=(361, 101))),
        (5, "damage", dict(target=None)),
        (5, "channel", dict(kind="cast")),
        (7, "spend", dict(value=None)),
        (7, "contact", dict(site=None)),
        (7, "contact", dict(kind="lethal")),
    ],
)
def test_invalid_origin_never_becomes_a_negative_or_a_success(index, kind, bad):
    s = moment(index=index)
    with pytest.raises(ValueError):
        read(s, results=edit(s, kind, bad))


@pytest.mark.parametrize(
    "index,kind,bad",
    [
        (0, "move", dict(value=100)),
        (1, "attack", dict(kind="teleport")),
        (1, "cast", dict(target=None)),
        (1, "attack", dict(site=None)),
        (2, "hold", dict(kind="guard")),
        (4, "attack", dict(target=None)),
        (5, "teleport", dict(target=None)),
        (7, "push", dict(site=None)),
    ],
)
def test_wrong_command_fails_before_ticket_rotation(monkeypatch, index, kind, bad):
    book = MatchBook()
    s = moment(index=index)
    req = request(book, n=index * 2 + 1)
    p, one = book.reveal("observation", req)
    req = ticket(p, one, req)
    with monkeypatch.context() as m:
        m.setattr(book, "_read_action", lambda _: edit(s, kind, bad, action=True))
        with pytest.raises(ValueError):
            book.reveal("action", req)
    a, two = book.reveal("action", req)
    assert one != two and a["stage"] == "action"


def test_a_seal_cannot_be_complete_when_confirmation_is_pending():
    s = moment(index=1)
    moved = edit(s, "payment", dict(known=clock(49, 1)))
    with pytest.raises(ValueError):
        read(s, 8, results=moved)
    moved = tuple(
        r
        for r in moved
        if not (r.index == 1 and r.kind == "close" and clock(45, 6) <= r.occurred <= clock(49))
    )
    w = read(s, 8, results=moved)
    assert not w["complete"] and w["cash"] is None
    assert w["goals"]["credit"]["status"] == "unknown"
    assert read(s, 20, results=moved)["cash"] == 41


def test_registry_is_immutable_during_reveal():
    book = MatchBook()
    for change in ({"number": 11}, {"selection_id": "9" * 64}, {"stage": "outcome"}):
        frozen = book.freeze(401)[:1]
        frozen[0][1].update(change)
        with pytest.raises(ValueError):
            book.witnesses(frozen)


def test_a_sample_from_another_life_cannot_claim_to_be_the_same_player():
    s = moment(index=4)
    for bad in (dict(life=2), dict(batch=8), dict(xy=(100, 80))):
        with pytest.raises(ValueError):
            read(s, results=edit(s, "hits", bad, second=721))


def test_the_observer_cannot_be_the_opposing_target():
    s = moment(index=1)
    a = world.state(s)
    from dota_items.data.decision_match import windows

    with pytest.raises(ValueError):
        windows(s, dict(a, target=a["actor"]), world.activity(s), world.results(s))
