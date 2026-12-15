"""End-to-end release gates and future isolation, using only in-memory simulations."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from http.client import HTTPConnection
from threading import Thread

import pytest
from test_review_casebook import cli

from dota_items.contracts.decision_case import Target, VisibleUnit
from dota_items.contracts.decision_trace import (
    Activity,
    DecisionCase,
    Moment,
    Results,
    Signal,
    Trace,
)
from dota_items.data.decision_case import action_view, before_view, outcome_view
from dota_items.storage import json_bytes
from dota_items.workflow import decision_demo as demo
from dota_items.workflow.decision_case import DecisionBook, OutOfSequence

CLASS_ONLY = next(s for s in demo.schedule() if s.second == 860)


def request(book, n=1, rev=1, tab="a" * 32):
    item = book.catalog()["items"][n - 1]
    return dict(number=n, tab=tab, revision=rev, selection_id=item["selection_id"])


def ticket(body, token, req):
    return dict(**req, case_id=body["case_id"], ticket=token)


def _forbidden(*args, **kwargs):
    pytest.fail("Read the wrong source or stage")


def test_explicit_schedule_before_observation_and_no_eager_read_even_for_failed_records():
    items = demo.schedule()
    book = DecisionBook(items, _forbidden, _forbidden, _forbidden)
    ref = book.catalog()
    assert ref == DecisionBook(items[::-1], _forbidden, _forbidden, _forbidden).catalog()
    assert all(
        set(row)
        == {"number", "second", "team", "hero_id", "match_id", "player_slot", "selection_id"}
        for row in ref["items"]
    )
    assert len({row["selection_id"] for row in ref["items"]}) == len(items)
    assert [row["second"] for row in ref["items"]] == sorted(s.second for s in items)
    with pytest.raises(ValueError):
        DecisionBook(items + items[:1], _forbidden, _forbidden, _forbidden)
    with pytest.raises(ValueError):
        DecisionBook((), _forbidden, _forbidden, _forbidden)
    with pytest.raises(ValueError):
        before_view(DecisionCase(demo.observation(items[0])))


@pytest.mark.parametrize("selection", demo.schedule(), ids=lambda s: str(s.second))
def test_independent_stages_expose_only_requested_observations(selection):
    calls = []

    def guard(f):
        def run(s):
            assert s == selection
            calls.append(f.__name__)
            return f(s)

        return run

    book = DecisionBook(
        (selection,), guard(demo.observation), guard(demo.activity), guard(demo.results)
    )
    req = request(book)
    before, first = book.reveal("observation", req)
    assert calls == ["observation"]
    assert before["role"] == "unknown" and before["stage"] == "observation"
    assert (
        not {"windows", "order", "events", "outcome", "episodes", "links", "next", "complete"}
        & before.keys()
    )
    next_req = ticket(before, first, req)
    with pytest.raises(OutOfSequence):
        book.reveal("outcome", next_req)
    assert calls == ["observation"]
    action, second = book.reveal("action", next_req)
    assert calls == ["observation", "activity"] and first != second
    assert not {"windows", "links", "samples", "income", "health", "death"} & action.keys()
    assert all(
        not {"health", "last_hits", "mana", "status"} & p.keys() for p in action["positions"]
    )
    assert all(
        e["amount"] is None and e["kind"] not in ("death", "respawn_observed")
        for e in action["events"]
    )
    with pytest.raises(OutOfSequence):
        book.reveal("action", next_req)
    with pytest.raises(OutOfSequence):
        book.reveal("outcome", next_req)
    final_req = ticket(action, second, req)
    end, last = book.reveal("outcome", final_req)
    assert calls == ["observation", "activity", "results"] and last is None
    with pytest.raises(OutOfSequence):
        book.reveal("outcome", final_req)
    assert before["case_id"] == action["case_id"] == end["case_id"]
    assert end["unchosen_outcome"] == "unknown"
    assert [w["span"] for w in end["windows"]] == [6, 8, 20, 30]
    if selection.second == 620:
        assert end["windows"][0]["last_hit_delta"] == 1
        assert len(end["links"]) == 5
        assert sum(link["module"] == "whole_wave" for link in end["links"]) == 2
    elif selection.second == 686:
        assert all("truncated" in w["missing"] for w in end["windows"])
        assert len(action["positions"]) == 5
    elif selection.second == 756:
        assert "inside_camp" in {p["phase"] for p in action["episodes"]}
        assert "neutral_attack" not in {p["phase"] for p in end["episodes"]}
    elif selection.second == 864:
        assert action["order"]["kind"] == "attack"
        assert [e["attack"]["sequence"] for e in action["events"] if "attack" in e] == [1, 2, 3]
        assert "attack_income" not in action and "neutral_evidence" not in action
        targets = end["attack_income"]["targets"]
        assert [t["lethal_sequence"] for t in targets] == [2, None]
        assert [t["credited_sequence"] for t in targets] == [2, None]
        assert [t["gold"] for t in targets] == [26, 18]
    elif selection.second == 860:
        assert action["order"]["kind"] == "move"
        assert end["neutral_evidence"]["schema"] == "synthetic-neutral/1"
    elif selection.second == 762:
        assert [w["life_end"] for w in end["windows"]] == ["dying", "dead", "alive", "alive"]
        assert [w["death_event_observed"] for w in end["windows"]] == [None, True, True, True]
    else:
        assert action["order"] is None and action["episodes"][0]["phase"] == "unknown"


def test_neutral_interval_is_a_separate_result_even_without_attack_or_target():
    selection = CLASS_ONLY
    assert selection.second == 860
    book = demo.synthetic_book()
    req = request(book, n=6)
    point, token = book.reveal("observation", req)
    action, token = book.reveal("action", ticket(point, token, req))
    end, _ = book.reveal("outcome", ticket(action, token, req))
    assert all("neutral_evidence" not in r for r in (book.catalog()["items"][5], point, action))
    assert not any(u["target"]["kind"] == "neutral" for u in point["units"])
    facts = [(e["kind"], e["end"]["second"]) for e in action["events"]]
    assert ("enter_camp_area", 865) in facts
    neutral_ids = [
        e["target"]["entity"] for e in action["events"] if e["kind"] == "neutral_observed"
    ]
    assert neutral_ids == [(401, 3), (402, 3)]
    assert facts.count(("neutral_observed", 867)) == 2
    assert action["positions"][0]["tick"] < action["order"]["tick"] < action["positions"][1]["tick"]
    assert not any(kind == "attack_neutral" for kind, _ in facts)
    evidence = end["neutral_evidence"]
    assert evidence["schema"] == "synthetic-neutral/1"
    damaged, paid, differing = evidence["intervals"]
    assert damaged["gold_before"] is None and damaged["receipts"][0]["damage"] == 74
    assert paid["receipts"][0]["damage"] is None
    assert paid["gold_after"] - paid["gold_before"] == paid["receipts"][0]["gold"] == 26
    assert differing["gold_after"] - differing["gold_before"] == 21
    assert sum(r["gold"] or 0 for r in differing["receipts"]) == 18
    assert not {"neutral_gold", "camp_clear"} & {e["kind"] for e in end["events"]}
    assert not {"neutral_attack", "neutral_credit"} & {e["phase"] for e in end["episodes"]}
    assert all(w["amounts"]["neutral_gold"]["value"] is None for w in end["windows"])
    assert [w["last_hit_delta"] for w in end["windows"]] == [0, None, None, None]
    assert "target" not in json.dumps(evidence)


def test_class_receipts_never_change_navigation_observation_action_or_attribution():
    selection = CLASS_ONLY
    result = demo.results(selection)
    first, paid, late = result.neutral_intervals
    altered = replace(first, receipts=(replace(first.receipts[0], damage=999),))
    changed = replace(result, neutral_intervals=(altered, paid, late))
    without = replace(result, neutral_intervals=())

    def reveal(results):
        book = DecisionBook((selection,), demo.observation, demo.activity, lambda _: results)
        req = request(book)
        point, token = book.reveal("observation", req)
        action, token = book.reveal("action", ticket(point, token, req))
        out, _ = book.reveal("outcome", ticket(action, token, req))
        return json_bytes((book.catalog(), point, action)), out

    blind, final = reveal(result)
    baseline = final.pop("neutral_evidence")
    for value in (None, changed, without):
        before, after = reveal(value)
        assert before == blind
        evidence = after.pop("neutral_evidence", None)
        if value is changed:
            assert evidence["intervals"][0]["receipts"][0]["damage"] == 999
            assert evidence != baseline
        else:
            assert evidence is None
        if value is not None:
            assert json_bytes(after) == json_bytes(final)
    for other in demo.schedule():
        case = DecisionCase(demo.observation(other), demo.activity(other), demo.results(other))
        body = outcome_view(case)
        assert ("neutral_evidence" in body) == (other.second in (860, 864))
        assert ("attack_income" in body) == (other.second == 864)


@pytest.mark.parametrize(
    "invalid",
    [
        lambda r: replace(r, player=demo.schedule()[0].player),
        lambda r: replace(r, player=replace(r.player, source_identity="b" * 64)),
        lambda r: replace(r, entity=(100, 9)),
        lambda r: replace(r, gold_after=True),
        lambda r: replace(r, end=replace(r.end, net_tick=r.end.net_tick + 1)),
        lambda r: replace(r, end=replace(r.end, tick=r.end.tick + 1)),
        lambda r: replace(r, end=replace(r.end, second=r.end.second + 1)),
        lambda r: replace(r, gold_before=-1),
        lambda r: replace(r, gold_after=300),
        lambda r: replace(r, gold_before=None),
        lambda r: replace(r, gold_before=329),
        lambda r: replace(r, receipts=r.receipts * 2),
    ],
)
def test_neutral_interval_identity_and_counter_validation(invalid):
    result = demo.results(CLASS_ONLY)
    a, b, c = result.neutral_intervals
    with pytest.raises(ValueError):
        replace(result, neutral_intervals=(a, invalid(b), c))


@pytest.mark.parametrize(
    "invalid",
    [
        lambda p, r: replace(p, received=r.end),
        lambda p, r: replace(p, received=replace(r.start, tick=r.start.tick - 1)),
        lambda p, r: replace(p, received=replace(r.start, net_tick=r.start.net_tick + 1)),
        lambda p, r: replace(p, gold=None),
        lambda p, r: replace(p, gold=1.5),
        lambda p, r: replace(p, gold=0),
        lambda p, r: replace(p, gold=True),
        lambda p, r: replace(p, damage=-1),
        lambda p, r: replace(p, gold=2**53),
    ],
)
def test_neutral_receipt_bounds_and_positive_amounts(invalid):
    row = demo.results(CLASS_ONLY).neutral_intervals[1]
    with pytest.raises(ValueError):
        replace(row, receipts=(invalid(row.receipts[0], row),))


def test_neutral_intervals_never_overlap_or_cross_a_gap_or_reused_entity():
    result = demo.results(CLASS_ONLY)
    frames = result.trace.frames
    a, b, c = result.neutral_intervals
    for rows in ((a, a), (b, a), (a, b, c, c)):
        with pytest.raises(ValueError, match="Overlapping"):
            replace(result, neutral_intervals=rows)
    with pytest.raises(ValueError, match="Decreasing"):
        replace(result, neutral_intervals=(a, replace(c, gold_before=300)))
    with pytest.raises(ValueError, match="outside"):
        Results(Trace(frames[:9]), neutral_intervals=(b,))
    changed = replace(frames[10], actor=replace(frames[10].actor, entity=(100, 9)))
    trace = Trace((*frames[:10], changed, *frames[11:]))
    with pytest.raises(ValueError, match="Unbound"):
        Results(trace, neutral_intervals=(c,))
    early, late = c.receipts
    with pytest.raises(ValueError, match="Unordered"):
        replace(c, receipts=(late, early))
    with pytest.raises(ValueError, match="Unordered"):
        at = replace(late.received, net_tick=early.received.net_tick - 1)
        replace(c, receipts=(early, replace(late, received=at)))
    with pytest.raises(ValueError, match="Inexact"):
        replace(c, receipts=(replace(early, gold=2**53 - 1), late))


def test_empty_ledger_and_split_payment_survive_without_assigning_a_kill():
    selection = CLASS_ONLY
    result = demo.results(selection)
    a, b, c = result.neutral_intervals
    first, second = c.receipts
    # Separate receive ticks can share a network tick. Both amounts matter.
    split = (
        replace(first, gold=3),
        replace(second, received=replace(second.received, net_tick=first.received.net_tick)),
    )
    intervals = (
        replace(a, gold_before=a.gold_after, receipts=()),
        replace(b, receipts=()),
        replace(c, receipts=split),
    )
    case = DecisionCase(
        demo.observation(selection),
        demo.activity(selection),
        replace(result, neutral_intervals=intervals),
    )
    view = outcome_view(case)
    unchanged, increase, paid = view["neutral_evidence"]["intervals"]
    assert unchanged["gold_after"] == unchanged["gold_before"]
    assert increase["gold_after"] > increase["gold_before"]
    assert not unchanged["receipts"] and not increase["receipts"]
    assert [r["gold"] for r in paid["receipts"]] == [3, 18]
    assert all(w["amounts"]["neutral_gold"]["value"] is None for w in view["windows"])


def test_anonymous_and_target_income_are_never_combined():
    result = demo.results(CLASS_ONLY)
    frames = result.trace.frames
    row = result.neutral_intervals[1]
    unit = next(u for u in frames[8].units if u.target.kind == "neutral")
    gold = Signal(row.player, row.entity, row.start, row.start, 0, "neutral_gold", unit.target, 26)
    with pytest.raises(ValueError, match="target"):
        replace(gold, target=None)
    for trace in (
        Trace(frames, (gold,)),
        Trace(frames, complete_channels=frozenset({(20, "neutral_gold")})),
    ):
        with pytest.raises(ValueError, match="Overlapping"):
            Results(trace, neutral_intervals=(row,))


def test_explicit_attack_signal_and_class_receipt_must_agree_on_clocks_but_stay_separate():
    selection = CLASS_ONLY
    source = demo.results(selection)
    frames = source.trace.frames[:13]
    subject = next(u for u in frames[7].units if u.target.kind == "neutral").target
    at = source.neutral_intervals[0].receipts[0].received

    def case(stamp):
        attack = Signal(
            selection.player, frames[7].actor.entity, stamp, stamp, 0, "attack", subject
        )
        return DecisionCase(frames[0], Activity(Trace(frames, (attack,))), source)

    ok = case(at)
    assert "neutral_attack" in {r["phase"] for r in outcome_view(ok)["episodes"]}
    assert not outcome_view(ok)["events"]
    with pytest.raises(ValueError, match="Conflicting"):
        case(replace(at, net_tick=at.net_tick + 1))


def test_omitted_motion_and_complete_results_or_the_reverse():
    selection = demo.schedule()[0]
    p = demo.observation(selection)
    a, r = demo.activity(selection), demo.results(selection)
    assert action_view(DecisionCase(p))["order"] is None
    assert action_view(DecisionCase(p))["source_present"] is False
    assert action_view(DecisionCase(p, a))["source_present"] is True
    assert outcome_view(DecisionCase(p, a, None))["source_present"] is False
    assert outcome_view(DecisionCase(p, None, r))["source_present"] is True
    assert outcome_view(DecisionCase(p, None, r))["windows"][0]["last_hit_delta"] == 1
    assert outcome_view(DecisionCase(p, a, None))["windows"][0]["last_hit_delta"] is None
    with pytest.raises(ValueError):
        action_view(DecisionCase(p, a, r))
    with pytest.raises(ValueError):
        DecisionCase(p, demo.activity(CLASS_ONLY))
    with pytest.raises(ValueError):
        DecisionCase(p, None, demo.results(CLASS_ONLY))
    altered = replace(r.trace.frames[1], actor=replace(r.trace.frames[1].actor, health=77))
    with pytest.raises(ValueError, match="Contradictory"):
        DecisionCase(p, a, Results(Trace((p, altered))))


def test_no_future_can_change_identity_order_eligibility_conditions_or_blind_payload():
    schedule = demo.schedule()
    reference = demo.synthetic_book()
    catalog = json_bytes(reference.catalog())
    original = [
        json_bytes(reference.reveal("observation", request(reference, n, n))[0])
        for n in range(1, len(schedule) + 1)
    ]
    for other in (
        _forbidden,
        lambda s: None,
        lambda s: object(),
        lambda s: {"win": True, "income": 99999},
    ):
        book = DecisionBook(schedule[::-1], demo.observation, other, other)
        assert json_bytes(book.catalog()) == catalog
        for n, payload in enumerate(original, 1):
            assert json_bytes(book.reveal("observation", request(book, n, n))[0]) == payload


def test_identical_action_payload_when_later_outcomes_change_or_are_gone():
    selection = demo.schedule()[0]
    a = demo.activity(selection)

    def run(activity, result):
        book = DecisionBook((selection,), demo.observation, lambda s: activity, lambda s: result)
        req = request(book)
        before, token = book.reveal("observation", req)
        return json_bytes(book.reveal("action", ticket(before, token, req))[0])

    original = run(a, demo.results(selection))
    future = (a.trace.frames[0],) + tuple(
        replace(p, actor=replace(p.actor, health=1, last_hits=9000)) for p in a.trace.frames[1:]
    )
    different = Activity(replace(a.trace, frames=future), a.order)
    assert run(different, None) == original == run(a, object())


@pytest.mark.parametrize(
    "field,value",
    [
        ("case_id", "0" * 64),
        ("ticket", "x"),
        ("tab", "b" * 32),
        ("revision", 2),
        ("selection_id", "9" * 64),
        ("number", 2),
    ],
)
def test_stage_ticket_cannot_move_between_people_tabs_or_revisions(field, value):
    book = demo.synthetic_book()
    req = request(book)
    body, token = book.reveal("observation", req)
    valid = ticket(body, token, req)
    with pytest.raises(OutOfSequence):
        book.reveal("action", {**valid, field: value})
    assert book.reveal("action", valid)[0]["stage"] == "action"


def test_failed_selection_stale_response_eviction_and_recovery():
    def broken(selection):
        if selection == demo.schedule()[1]:
            raise ValueError("private sample unavailable")
        return demo.observation(selection)

    b = DecisionBook(demo.schedule(), broken, demo.activity, demo.results)
    old = request(b)
    view, token = b.reveal("observation", old)
    with pytest.raises(ValueError):
        b.reveal("observation", request(b, 2, 2))
    with pytest.raises(OutOfSequence):
        b.reveal("action", ticket(view, token, old))
    with pytest.raises(OutOfSequence):
        b.reveal("observation", old)
    recent = request(b, 1, 3)
    view, token = b.reveal("observation", recent)
    for i in range(64):
        b.reveal("observation", request(b, tab=f"{i:032x}"))
    with pytest.raises(OutOfSequence):
        b.reveal("action", ticket(view, token, recent))


def test_only_one_concurrent_action_can_consume_the_same_ticket():
    b = demo.synthetic_book()
    req = request(b)
    body, token = b.reveal("observation", req)

    def consume(_):
        try:
            return b.reveal("action", ticket(body, token, req))[0]["stage"]
        except OutOfSequence:
            return "expired"

    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(consume, range(8)))
    assert responses.count("action") == 1 and responses.count("expired") == 7


def test_wrong_order_target_actor_and_clock_fail_but_valid_payload_can_be_retried():
    selection = demo.schedule()[0]
    a = demo.activity(selection)
    one = replace(a.order, case_id="f" * 64)
    for order in (
        replace(a.order, target=replace(a.order.target, entity=(341, 9))),
        replace(a.order, entity=(100, 19)),
        replace(a.order, tick=1),
    ):
        with pytest.raises(ValueError):
            Activity(a.trace, order)
    attempts = iter((Activity(a.trace, one), a))
    b = DecisionBook((selection,), demo.observation, lambda s: next(attempts), _forbidden)
    req = request(b)
    point, token = b.reveal("observation", req)
    payload = ticket(point, token, req)
    with pytest.raises(ValueError):
        b.reveal("action", payload)
    assert b.reveal("action", payload)[0]["order"] is not None


def _in_second(trace, offset, network, *, immediate=False):
    a = trace.frames[0].actor
    stamp = Moment(a.second, a.tick + offset, a.net_tick + network)
    event = trace.signals[0]
    event = replace(event, occurred=stamp, known=stamp if immediate else event.known)
    return replace(trace, signals=(event,))


def test_clock_check_only_combines_the_sources_revealed_so_far():
    selection = demo.schedule()[0]
    act, res = demo.activity(selection), demo.results(selection)
    # The order is six ticks after the snapshot. Both new clocks fit this second alone.
    first = replace(act, trace=_in_second(act.trace, 9, 9, immediate=True))
    wrong = replace(res, trace=_in_second(res.trace, 9, 11))
    correct = replace(res, trace=_in_second(res.trace, 9, 9))
    assert outcome_view(DecisionCase(demo.observation(selection), None, wrong))["events"]
    replies = iter((wrong, correct))
    calls = []

    def read(_):
        calls.append("outcome")
        return next(replies)

    book = DecisionBook((selection,), demo.observation, lambda _: first, read)
    req = request(book)
    before, key = book.reveal("observation", req)
    action, key = book.reveal("action", ticket(before, key, req))
    assert calls == []
    attempt = ticket(action, key, req)
    with pytest.raises(ValueError, match="clock"):
        book.reveal("outcome", attempt)
    assert calls == ["outcome"]
    result, expired = book.reveal("outcome", attempt)
    assert expired is None and calls == ["outcome", "outcome"]
    assert result["case_id"] == before["case_id"] == action["case_id"]
    assert result["windows"][0]["amounts"]["lane_gold"]["value"] == 42


@pytest.mark.parametrize("offset,network", [(6, 7), (7, 5), (5, 7)])
def test_order_and_attack_cannot_disagree_inside_one_sample_interval(offset, network):
    s = demo.schedule()[0]
    act = demo.activity(s)
    with pytest.raises(ValueError, match="clock"):
        trace = _in_second(act.trace, offset, network, immediate=True)
        DecisionCase(demo.observation(s), replace(act, trace=trace))


@pytest.mark.parametrize("offset,network", [(9, 10), (10, 8), (8, 10)])
def test_activity_and_results_share_one_native_and_network_clock(offset, network):
    s = demo.schedule()[0]
    act, res = demo.activity(s), demo.results(s)
    act = replace(act, trace=_in_second(act.trace, 9, 9, immediate=True))
    res = replace(res, trace=_in_second(res.trace, offset, network))
    # Each source is independently valid. Their union would reverse a clock.
    p = demo.observation(s)
    DecisionCase(p, act)
    DecisionCase(p, None, res)
    with pytest.raises(ValueError, match="clock"):
        DecisionCase(p, act, res)


@pytest.mark.parametrize("offset,network", [(6, 6), (9, 6), (10, 8)])
def test_shared_tick_and_paused_network_are_legal(offset, network):
    s = demo.schedule()[0]
    act, res = demo.activity(s), demo.results(s)
    act = replace(act, trace=_in_second(act.trace, offset, network, immediate=True))
    res = replace(res, trace=_in_second(res.trace, offset, network))
    case = DecisionCase(demo.observation(s), act, res)
    assert outcome_view(case)["windows"][0]["last_hit_delta"] == 1


@pytest.mark.parametrize(
    "second,offset,network",
    [(0, 6, 8), (0, 12, 5), (0, 31, 31), (0, 60, 60), (0, -1, -1), (1, 29, 29)],
)
def test_module_anchors_must_fit_order_and_sampled_seconds(second, offset, network):
    s = demo.schedule()[0]
    act, res = demo.activity(s), demo.results(s)
    point = demo.observation(s)
    a = point.actor
    bad = replace(
        res.links[-1], second=a.second + second, tick=a.tick + offset, net_tick=a.net_tick + network
    )
    with pytest.raises(ValueError, match="clock"):
        DecisionCase(point, act, replace(res, links=(bad,)))


def test_separately_known_clock_must_agree_with_other_layers_too():
    s = demo.schedule()[0]
    act, res = demo.activity(s), demo.results(s)
    a = act.trace.frames[0].actor
    # Attack observed later in the same second. Only its confirmation conflicts.
    trace = _in_second(act.trace, 8, 8, immediate=True)
    later = Moment(a.second, a.tick + 14, a.net_tick + 12)
    act = replace(act, trace=replace(trace, signals=(replace(trace.signals[0], known=later),)))
    res = replace(res, trace=_in_second(res.trace, 14, 14))
    with pytest.raises(ValueError, match="clock"):
        DecisionCase(demo.observation(s), act, res)


@pytest.fixture
def service(monkeypatch):
    # The synthetic entry must never discover or serve a local casebook.
    monkeypatch.setattr(cli, "_archive", _forbidden)
    with running_service(cli.make_synthetic_server(0)) as fetch:
        yield fetch


@contextmanager
def running_service(server):
    """Exercise either synthetic entry through an ephemeral loopback listener."""
    with server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        worker.start()

        def fetch(path, body=None, *, method=None, headers=None):
            client = HTTPConnection("127.0.0.1", server.server_port, timeout=4)
            try:
                h = {
                    "Origin": f"http://127.0.0.1:{server.server_port}",
                    "Content-Type": "application/json",
                }
                h.update(headers or {})
                if isinstance(body, dict):
                    body = json_bytes(body)
                client.request(
                    method or ("POST" if body is not None else "GET"),
                    path,
                    body=body,
                    headers={k: v for k, v in h.items() if v is not None},
                )
                resp = client.getresponse()
                return resp.status, resp.headers, resp.read()
            finally:
                client.close()

        try:
            yield fetch
        finally:
            server.shutdown()
            worker.join()


def test_http_bookmark_never_serves_an_observation_or_subsequent_stage(service):
    status, headers, data = service("/")
    assert status == 200 and headers["Cache-Control"] == "no-store"
    assert b"transition-player" not in data and b"last_hit_delta" not in data
    catalog = json.loads(service("/catalog.json")[2])
    key = catalog["items"][0]["selection_id"]
    assert b"case_id" not in json_bytes(catalog)
    assert service("/?case=" + key)[2] == data
    for invalid in (
        "/?case=" + key + "&case=" + key,
        "/?case=1",
        "/?case=" + key + "&stage=outcome",
        "/?clip=" + key,
        "/catalog.json?case=" + key,
        "/viewer.js",
        "/index.html",
        "/receipt.json",
        "/action",
        "/observation",
        "/outcome",
        "/outcome/" + key + ".json",
    ):
        for method in ("GET", "HEAD"):
            assert service(invalid, method=method)[0] == 404

    b = demo.synthetic_book()
    req = request(b)
    code, meta, data = service("/observation", req)
    assert (
        code == 200
        and meta["Cache-Control"] == "no-store"
        and meta["Referrer-Policy"] == "no-referrer"
    )
    before = json.loads(data)
    assert before["selection_id"] == key and b"death_event" not in data
    first = ticket(before, meta["X-Review-Ticket"], req)
    assert first["ticket"].encode() not in data
    assert service("/outcome", first)[0] == 409
    code, meta, data = service("/action", first)
    assert code == 200 and b"last_hits" not in data and b"death_event" not in data
    second = ticket(json.loads(data), meta["X-Review-Ticket"], req)
    assert service("/action", first)[0] == 409
    assert service("/outcome", first)[0] == 409
    code, meta, data = service("/outcome", second)
    assert code == 200 and "X-Review-Ticket" not in meta and json.loads(data)["windows"]
    assert service("/outcome", second)[0] == 409


@pytest.mark.parametrize("error", [BrokenPipeError, ConnectionResetError, OSError])
def test_cancelled_navigation_only_ignores_disconnected_error_writes(monkeypatch, error):
    def interrupted(_handler, code, *args):
        assert code == 409
        raise error("Synthetic response write")

    monkeypatch.setattr(cli.BaseHTTPRequestHandler, "send_error", interrupted)
    with cli.make_synthetic_server(0) as server:
        handler = object.__new__(server.RequestHandlerClass)
        handler.close_connection = False
        if error is OSError:
            with pytest.raises(OSError, match="response write"):
                handler.send_error(409)
        else:
            handler.send_error(409)
            assert handler.close_connection


def test_transport_errors_cannot_reflect_answers_or_pull_a_later_record(service):
    req = request(demo.synthetic_book())
    for h in (
        {"Origin": "https://example.invalid"},
        {"Host": "other.invalid"},
        {"Origin": None},
        {"Sec-Fetch-Site": "cross-site"},
        {"X-Forwarded-Host": "remote"},
    ):
        assert service("/observation", req, headers=h)[0] == 403
    for raw in (b"not json", b"\xff", b'{"number":1,"number":2}', b"x" * 1025):
        assert service("/observation", raw)[0] == 400
    assert service("/observation", req, headers={"Content-Type": "text/plain"})[0] == 400
    assert service("/outcome?case=1", req)[0] == 404
    for change in (
        {"answer": "private-choice"},
        {"revision": True},
        {"number": False},
        {"tab": "not-a-tab"},
        {"revision": 2**53},
        {"number": 0},
        {"revision": 0},
        {"number": 99},
    ):
        code, headers, data = service("/observation", {**req, **change})
        assert code == 422 and "X-Review-Ticket" not in headers
        assert b"private-choice" not in data
    assert service("/observation", req)[0] == 200


def test_synthetic_cli_refuses_any_input_directory(monkeypatch, tmp_path):
    monkeypatch.setattr(
        sys, "argv", ["review_casebook.py", "synthetic", "--directory", str(tmp_path)]
    )
    monkeypatch.setattr(cli, "make_synthetic_server", _forbidden)
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "edit", ["death", "windfall", "new_opponent", "jump", "turn", "early_end", "after_six"]
)
def test_valid_counterexamples_do_not_reselect_the_case_or_rewrite_before(edit):
    """Change genuine postdecision source objects, including the first unknown endpoint."""
    items = demo.schedule()
    selected = items[2]
    before = demo.observation(selected)
    frames = demo.results(selected).trace.frames
    changed = list(frames)
    signals = ()
    # A complete source and a changed/absent suffix use exactly the same scheduled identity.
    if edit == "early_end":
        changed = changed[:3]
    elif edit == "new_opponent":
        u = VisibleUnit(Target((200, 5), 3, "hero"), (40, -4300), 470)
        changed[1] = replace(frames[1], units=(u,) + frames[1].units)
    elif edit in ("jump", "turn"):
        changed[3] = replace(
            frames[3],
            actor=replace(frames[3].actor, position=(3600 if edit == "jump" else 175, -4300)),
        )
    elif edit in ("death", "after_six"):
        offset = 5 if edit == "death" else 7
        for i in range(offset, len(frames)):
            row = frames[i]
            actor = replace(
                row.actor, status="dead", health=None, mana=None, position=None, last_hits=None
            )
            changed[i] = replace(row, actor=actor, focus=None, readiness=None)
        stamp = Moment.at(changed[offset].actor)
        signals = (Signal(selected.player, before.actor.entity, stamp, stamp, 0, "death"),)
    else:
        for i in range(2, len(frames)):
            row = frames[i]
            changed[i] = replace(row, actor=replace(row.actor, last_hits=row.actor.last_hits + 2))
        stamp = Moment.at(changed[2].actor)
        signals = (
            Signal(
                selected.player,
                before.actor.entity,
                stamp,
                stamp,
                0,
                "lane_gold",
                before.focus,
                100000,
            ),
        )

    def read(sample_rows, log):
        activity = Activity(Trace(tuple(sample_rows[:13])))
        results = Results(Trace(tuple(sample_rows), log))
        book = DecisionBook(items[::-1], demo.observation, lambda s: activity, lambda s: results)
        req = request(book, n=3)
        point, token = book.reveal("observation", req)
        action, token = book.reveal("action", ticket(point, token, req))
        result, _ = book.reveal("outcome", ticket(point, token, req))
        return json_bytes(book.catalog()), json_bytes(point), action, result

    original = read(frames, ())
    altered = read(changed, signals)
    assert original[:2] == altered[:2]
    assert original[2:] != altered[2:]
    if edit == "after_six":
        assert original[3]["windows"][0] == altered[3]["windows"][0]
        assert altered[3]["windows"][1]["death_event_observed"] is True
    if edit == "windfall":
        assert original[2] == altered[2]
        assert altered[3]["windows"][0]["amounts"]["lane_gold"]["value"] == 100000
