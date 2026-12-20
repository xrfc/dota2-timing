"""Schedule, one previous observer, and independent examples for the first wave."""

from dataclasses import replace
from hashlib import sha256

import pytest

from dota_items.contracts.decision_match import CHAPTERS, Start, clock
from dota_items.data.decision_match import forecast, windows
from dota_items.storage import json_bytes
from dota_items.workflow.decision_case import OutOfSequence
from dota_items.workflow.decision_match import MatchBook
from dota_items.workflow.decision_match import world as sources


def moment(match=401, index=0, plus=0):
    return next(
        s
        for s in sources.schedule()
        if (s.player.match_id, s.index, s.second - s.anchor) == (match, index, plus)
    )


def read(s, span=30, *, actions=None, results=None):
    state = sources.state(s)
    a = sources.activity(s) if actions is None else actions
    r = sources.results(s) if results is None else results
    return next(x for x in windows(s, state, a, r) if x["span"] == span)


def status(s, span=30, **changes):
    return {k: v["status"] for k, v in read(s, span, **changes)["goals"].items()}


def test_prescheduled_anonymous_observer_and_sparse_neighbors():
    book = MatchBook()
    assert len(book.catalog()["items"]) == 160
    assert len({s.selection_id for s in sources.schedule()}) == 160
    assert [t for _, t in CHAPTERS] == [18, 41, 46, 188, 715, 1140, 2140, 2290]
    for m in range(401, 411):
        timeline = [s for s in sources.schedule() if s.player.match_id == m]
        assert len({s.player for s in timeline}) == 1
        assert [s.second for s in timeline] == [t + off for _, t in CHAPTERS for off in (0, 1)]
        assert all(s.player.observer_team == (3 if m == 404 else 2) for s in timeline)
    with pytest.raises(ValueError):
        Start(moment().player, 1, 18)
    with pytest.raises(ValueError):
        Start(moment().player, False, 18)


def test_one_way_books_and_failed_answers_remain_retryable(monkeypatch):
    b = MatchBook()
    first = b.catalog()["items"][0]
    req = dict(tab="d" * 32, number=1, revision=1, selection_id=first["selection_id"])
    with monkeypatch.context() as m:
        for key in ("_read_action", "_read_results"):
            m.setattr(b, key, lambda *_: pytest.fail("Opened the future"))
        p, t = b.reveal("observation", req)
    shadow = json_bytes(p)
    req.update(case_id=p["case_id"], ticket=t)
    with pytest.raises(OutOfSequence):
        b.reveal("outcome", req)
    with pytest.raises(ValueError):
        b.reveal("action", dict(req, answer="hold"))
    p["state"]["life"] = 23
    with monkeypatch.context() as m:
        m.setattr(b, "_read_results", lambda *_: pytest.fail("Result leaked"))
        a, t = b.reveal("action", req)
    assert [e["kind"] for e in a["events"]] == ["move"]
    with pytest.raises(OutOfSequence):
        b.reveal("action", req)
    req["ticket"] = t
    with monkeypatch.context() as m:
        e = sources.results(moment())[0]
        m.setattr(b, "_read_results", lambda *_: (e, e))
        with pytest.raises(ValueError):
            b.reveal("outcome", req)
    o, n = b.reveal("outcome", req)
    assert n is None and o["windows"][-1]["goals"]["contact"]["status"] == "yes"
    with pytest.raises(OutOfSequence):
        b.reveal("outcome", req)
    assert sha256(shadow).digest() != sha256(json_bytes(p)).digest()


def test_opening_surface_only_uses_visible_records(monkeypatch):
    b = MatchBook()
    s = moment()
    with monkeypatch.context() as m:
        m.setattr(sources, "_chapter", lambda *args: pytest.fail("Queried a later episode"))
        p, o = b._before(s)
    assert p.state["seen"] == []
    assert {u["kind"] for u in p.state["units"]} == {"lane", "hero", "neutral"}
    assert o["forecast"] == dict(goal="contact", span=20, prediction="yes")
    assert forecast(moment(402), sources.state(moment(402)))["prediction"] == "no"
    for extra in (
        {"hidden": False},
        {"seen": [dict(entity=[210, 5], at=list(clock(19)), xy=[0, 0])]},
        {"units": [dict(p.state["units"][0], result=0)]},
        {"clock": list(clock(19))},
    ):
        with monkeypatch.context() as m:
            m.setattr(b, "_observe", lambda _, extra=extra: {**p.state, **extra})
            with pytest.raises(ValueError):
                b._before(s)


def test_opening_seen_contact_and_ally_must_be_separate():
    assert status(moment(), 6) == dict(sighting="yes", meeting="no", contact="no", departure="no")
    assert status(moment(), 8) == dict(sighting="yes", meeting="yes", contact="yes", departure="no")
    assert status(moment(406)) == dict(sighting="no", meeting="no", contact="no", departure="no")
    assert status(moment(407))["departure"] == "yes"
    assert status(moment(408))["meeting"] == "conflict"
    assert set(status(moment(403)).values()) == {"unknown"}
    s = moment()
    missing = [e for e in sources.results(s) if e.kind != "station"]
    assert status(s, results=tuple(missing))["contact"] == "unknown"
    no_contact = tuple(
        replace(e, xy=(700, -4290)) if e.kind == "station" else e for e in sources.results(s)
    )
    assert status(s, results=no_contact)["contact"] == "no"
    assert status(s, results=no_contact)["meeting"] == "yes"


def test_one_attack_arrival_and_same_second_same_target_cash():
    s = moment(index=1)
    assert set(status(s, 8).values()) == {"yes"}
    assert status(s, 6)["credit"] == "unknown"
    assert read(s, 6)["cash"] is None
    w = read(s, 8)
    assert w["cash"] == 41 and w["hit_delta"] == 1
    lookup = {e.id: e for e in sources.results(s)}
    assert [lookup[k].kind for k in w["goals"]["credit"]["refs"]] == [
        "launch",
        "impact",
        "lethal",
        "close",
        "payment",
    ]
    assert lookup[w["receipts"][0]].known == clock(47, 6)
    assert lookup[w["receipts"][0]].received == clock(46, 6)
    for m in (406, 407):
        res = status(moment(m, 1), 8)
        assert res["launch"] == "yes" and res["arrival"] == res["credit"] == "unknown"
    assert status(moment(408, 1), 8)["credit"] == "conflict"
    assert read(moment(408, 1), 8)["cash"] == 53
    assert read(moment(409, 1), 8)["hit_delta"] is None
    assert status(moment(409, 1), 8)["increase"] == "yes"
    assert status(moment(410, 1), 8)["credit"] == "no"
    assert status(moment(410, 1), 8)["increase"] == "yes"


@pytest.mark.parametrize(
    "mutation", ["target", "batch", "generation", "late", "foreign", "tied", "death"]
)
def test_a_receipt_cannot_repair_a_broken_shot(mutation):
    s = moment(index=1)
    rows = list(sources.results(s))
    i = next(i for i, e in enumerate(rows) if e.kind == "impact")
    hit = rows[i]
    if mutation == "target":
        rows[i] = replace(hit, target=(342, 1))
    if mutation == "generation":
        rows[i] = replace(hit, target=(341, 2))
    if mutation == "batch":
        rows[i] = replace(hit, batch=2)
    if mutation == "late":
        rows[i] = replace(hit, known=clock(50))
    if mutation == "foreign":
        rows[i] = replace(hit, life=2)
    if mutation == "tied":
        rows[i] = replace(hit, occurred=clock(44, 3))
    if mutation == "death":
        rows.append(replace(hit, ordinal=710, kind="death", occurred=clock(44, 8)))
    if mutation == "late":
        rows = [
            e for e in rows if not (e.index == 1 and e.kind == "close" and e.occurred < clock(50))
        ]
    if mutation == "generation":
        # Release and lethal still refer to serial 1. A return from serial 2
        # must fail at the source boundary, before the receipt is considered.
        with pytest.raises(ValueError, match="replaced entity"):
            status(s, 8, results=tuple(reversed(rows)))
        return
    actions = sources.activity(s)
    if mutation == "death":
        # The full clip would also contain commands for a later wave in a
        # finished life. Separately test the projectile already in flight.
        with pytest.raises(ValueError, match="player's life"):
            status(s, 8, results=tuple(reversed(rows)))
        actions = tuple(e for e in actions if e.index == s.index)
        rows = [e for e in rows if e.index == s.index]
    proof = status(s, 8, actions=actions, results=tuple(reversed(rows)))
    assert proof["credit"] != "yes" and proof["arrival"] != "yes"


def test_wave_identity_separates_movement_access_and_income():
    good = moment(index=2)
    assert set(status(good).values()) == {"yes"}
    assert status(good, 20)["reach"] == "yes" and status(good, 20)["credit"] == "unknown"
    assert status(moment(407, 2)) == dict(
        pull="yes", fight="yes", shift="yes", reach="no", credit="no"
    )
    assert status(moment(408, 2))["pull"] == "unknown"
    assert status(moment(409, 2))["reach"] == "unknown"
    assert status(moment(406, 2))["shift"] != "yes"
    removed = tuple(e for e in sources.results(good) if e.kind != "position")
    assert status(good, results=removed) == dict(
        pull="yes", fight="yes", shift="yes", reach="unknown", credit="yes"
    )
    assert forecast(moment(402, 2), sources.state(moment(402, 2)))["prediction"] == "no"


def test_no_members_from_nearby_lanes_or_mismatched_entities():
    s = moment(index=2)
    rows = sources.results(s)

    def modify(tag, **kw):
        return tuple(replace(e, **kw) if e.index == 2 and e.kind == tag else e for e in rows)

    assert status(s, results=modify("opposing", site="other"))["reach"] != "yes"
    assert status(s, results=modify("engaged", target=(345, 2)))["fight"] != "yes"
    assert status(s, results=modify("payment", target=(352, 200)))["credit"] != "yes"
    assert status(s, results=modify("position", batch=1))["reach"] != "yes"
    assert status(s, results=modify("neutral", target=(123, 9)))["fight"] != "yes"


def test_clock_and_cross_world_guards():
    s = moment()
    event = sources.results(s)[0]
    for at in ((21, None, 333), (21, clock(21)[1], 0), clock(19)):
        with pytest.raises(ValueError):
            replace(event, received=at)
    for other in (replace(event, player=moment(405).player), replace(event, actor=(100, 8))):
        with pytest.raises(ValueError):
            read(s, results=(other,))
    assert clock(1143)[2] - clock(1142)[2] == 120
    assert clock(1143)[1] - clock(1142)[1] == 30
