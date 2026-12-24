"""Departure exercises must first pass the existing transition reader independently."""

from dataclasses import replace
from itertools import pairwise
from math import dist
from types import SimpleNamespace

import pytest

from dota_items.contracts.decision_case import Camp
from dota_items.contracts.decision_match import MATCHES, clock, player, site
from dota_items.contracts.decision_trace import DecisionCase, Moment
from dota_items.workflow.decision_case import Selection
from dota_items.workflow.decision_center import PracticeBook
from dota_items.workflow.decision_match import world as source

EXIT_SOURCE = SimpleNamespace(
    schedule=lambda *a, **kw: source.exit_schedule(*a, **kw),
    observation=lambda *a, **kw: source.observation(*a, **kw),
    situation=lambda *a, **kw: source.situation(*a, **kw),
    activity=lambda *a, **kw: source.exit_activity(*a, **kw),
    results=lambda *a, **kw: source.exit_results(*a, **kw),
)


def _read(match, second=715):
    book = PracticeBook(EXIT_SOURCE)
    item = next(
        r for r in book.catalog()["items"] if (r["match_id"], r["second"]) == (match, second)
    )
    request = dict(
        tab="e" * 32, revision=1, number=item["number"], selection_id=item["selection_id"]
    )
    point, ticket = book.reveal("observation", request)
    request.update(ticket=ticket, case_id=point["case_id"])
    action, request["ticket"] = book.reveal("action", request)
    result, done = book.reveal("outcome", request)
    assert done is None and result["case_id"] == action["case_id"] == point["case_id"]
    return point, action, result


def test_preselected_times_and_observers_only():
    assert source.exit_schedule() == tuple(
        Selection(player(m), t) for t in (715, 716) for m in MATCHES
    )
    for other in (Selection(player(401), 717), Selection(replace(player(401), hero_id=8), 715)):
        for read in (source.observation, source.exit_activity, source.exit_results):
            with pytest.raises(ValueError):
                read(other)


@pytest.mark.parametrize("match", MATCHES)
def test_one_source_across_both_starts(match):
    first, later = (Selection(player(match), t) for t in (715, 716))
    starts = first, later
    observations = [source.observation(s) for s in starts]
    for p in observations:
        source.situation(p).bind(p)
    if match == 403:
        for s in starts:
            assert source.exit_activity(s) is source.exit_results(s) is None
        return
    a, b = (source.exit_activity(s) for s in starts)
    x, y = (source.exit_results(s) for s in starts)
    for left, right, span in ((a, b, 10), (x, y, 30)):
        assert len(left.trace.frames) == len(right.trace.frames) == span + 1
        assert left.trace.frames[1:] == right.trace.frames[:-1]
        assert left.trace.signals == right.trace.signals
        for signal in left.trace.signals:
            for stamp in (signal.occurred, signal.received, signal.known):
                assert stamp.net_tick - stamp.tick == 2984
                assert stamp.tick - 1 in range(stamp.second * 30, (stamp.second + 1) * 30)
    assert replace(a.order, case_id=b.order.case_id) == b.order
    assert a.order.tick != clock(a.order.second)[1]
    for p, action, outcome in zip(observations, (a, b), (x, y), strict=True):
        DecisionCase(p, action, outcome)
        assert action.trace.frames == outcome.trace.frames[:11]
        for frame in outcome.trace.frames:
            who = frame.actor
            if who.status == "missing_frame":
                assert (match, who.second, who.tick, who.net_tick) == (410, 723, None, None)
            else:
                assert (who.second, who.tick, who.net_tick) == clock(who.second)


@pytest.mark.parametrize("match", [401, 402, 404, 405])
@pytest.mark.parametrize("second", [715, 716])
def test_trip_proof_requires_all_seven_references_and_the_actual_cutoff(match, second):
    point, action, result = _read(match, second)
    assert point["actor"]["position"] == site(player(match), "lane")
    assert point["camp"]["site"] == 9
    proofs = result["practice"]
    facts = proofs["facts"]
    assert "clear_and_catch" in proofs["cues"]
    assert facts["next_wave"]["first"] == 733
    assert facts["next_wave"]["close"] is facts["next_wave"]["credited"] is True
    events = {e["event_id"]: e for e in action["events"] + result["events"]}
    (trip,) = facts["trips"]
    refs = [events[r] for r in trip["catch"]]
    assert [(e["kind"], e["end"]["second"]) for e in refs] == [
        ("leave_wave_area", 719),
        ("enter_camp_area", 720),
        ("attack_neutral", 720),
        ("neutral_gold", 721),
        ("camp_clear", 722),
        ("return_to_wave", 724),
        ("lane_gold", 734),
    ]
    assert refs[2]["target"] == refs[3]["target"]
    assert refs[6]["end"]["tick"] < refs[6]["received"]["tick"] < refs[6]["known"]["tick"]
    assert refs[6]["known"]["tick"] > clock(735)[1]
    _, _, mid, final = result["windows"]
    lane = dict(value=29 if match == 405 else 41, complete=True)
    assert mid["amounts"]["lane_gold"] == (
        dict(value=None, complete=False) if second == 715 else lane
    )
    assert final["amounts"]["lane_gold"] == lane


def test_tower_only_setup_and_later_amount_only_controls():
    points = [source.observation(Selection(player(m), 715)) for m in (401, 402, 405)]
    base, tower, amount = (source.situation(p) for p in points)
    for p in points[1:]:
        assert replace(p, actor=replace(p.actor, player=player(401))) == points[0]
    assert base.tower == site(player(401), "tower")
    assert replace(base, tower=None, case_id=tower.case_id) == tower
    assert replace(base, case_id=amount.case_id) == amount


def test_other_side_reverses_players_roster_and_positions_together():
    a, b = (source.exit_results(Selection(player(m), 716)) for m in (401, 404))
    for left, right in zip(a.trace.frames, b.trace.frames, strict=True):
        assert left.actor.position == tuple(-v for v in right.actor.position)
        assert left.camp.center == tuple(-v for v in right.camp.center)
        for u, v in zip(left.units, right.units, strict=True):
            assert u.target.entity == v.target.entity
            assert u.target.team == (4 if v.target.team == 4 else 5 - v.target.team)
            assert u.position == tuple(-n for n in v.position)


@pytest.mark.parametrize("second", [715, 716])
def test_missing_observer_is_not_a_negative_label(second):
    p, a, o = _read(403, second)
    assert p["actor"]["entity"] is None and not p["units"]
    assert not a["source_present"] and not o["source_present"]
    assert not o["practice"]["cues"]
    assert set(o["practice"]["unknown"]) == {"no_activity", "no_outcome"}


@pytest.mark.parametrize("second", [715, 716])
def test_stationary_wave_change_and_walk_to_another_lane_are_distinct(second):
    _, a, o = _read(406, second)
    assert len({r["position"] for r in o["samples"]}) == 1
    kinds = {r["kind"] for r in a["events"]}
    assert "wave_moved_out" in kinds and "leave_wave_area" not in kinds
    assert not o["practice"]["facts"]["trips"]
    _, a, o = _read(407, second)
    assert "leave_wave_area" in {r["kind"] for r in a["events"]}
    assert o["windows"][-1]["continuous_positions"]
    assert o["practice"]["facts"]["other_area"] == 733
    assert o["practice"]["facts"]["next_wave"] is None


@pytest.mark.parametrize("second", [715, 716])
def test_death_reappearance_and_uninterrupted_fountain_recovery(second):
    _, _, lost = _read(408, second)
    facts = lost["practice"]["facts"]
    assert facts["fountain_after_death"] == 740
    assert lost["windows"][-1]["death_evidence"] == "confirmed"
    assert not any(t["catch"] for t in facts["trips"])
    _, _, walked = _read(409, second)
    facts = walked["practice"]["facts"]
    assert facts["fountain_after_death"] is None
    assert walked["windows"][-1]["continuous_positions"]
    assert walked["windows"][-1]["death_evidence"] == "none_recorded"
    samples = walked["samples"]
    at, after = samples[740 - second : 742 - second]
    assert at["position"] == after["position"] == site(player(409), "base")
    assert at["health"] < after["health"] and at["mana"] < after["mana"]
    assert all(dist(u["position"], v["position"]) <= 320 for u, v in pairwise(samples))


@pytest.mark.parametrize("second", [715, 716])
def test_visibility_gap_before_return_does_not_borrow_a_later_payment(second):
    _, _, result = _read(410, second)
    facts = result["practice"]["facts"]
    assert facts["clear_confirmed"] == 722
    assert facts["return_after_clear"] is None
    assert facts["next_wave"]["credited"] and facts["next_wave"]["close"] is None
    assert result["windows"][-1]["amounts"]["lane_gold"]["value"] == 41
    assert "missing_frame" in result["windows"][-1]["missing"]
    assert not any(t["catch"] for t in facts["trips"])
    assert "clear_and_catch" not in result["practice"]["cues"]


def test_no_payment_read_for_observation_or_orders(monkeypatch):
    def forbidden(*_):
        pytest.fail("Future packet consulted before outcome")

    monkeypatch.setattr(source, "_outcomes", forbidden)
    book = PracticeBook(EXIT_SOURCE)
    item = book.catalog()["items"][0]
    req = dict(tab="0" * 32, revision=1, number=1, selection_id=item["selection_id"])
    p, ticket = book.reveal("observation", req)
    a, _ = book.reveal("action", dict(req, case_id=p["case_id"], ticket=ticket))
    assert all(r["amount"] is None for r in a["events"])
    assert all(not {"health", "mana", "last_hits"} & r.keys() for r in a["positions"])


@pytest.mark.parametrize("kind", ["lane_gold", "neutral_gold"])
def test_duplicate_victim_preserves_total_but_withholds_trip_success(monkeypatch, kind):
    original = source._outcomes

    def duplicated(p):
        for row in original(p):
            yield row
            if row.kind == kind:
                yield replace(row, ordinal=105, amount=12)

    monkeypatch.setattr(source, "_outcomes", duplicated)
    _, _, result = _read(401)
    payment = result["windows"][-1]["amounts"][kind]
    assert payment == dict(value=53 if kind == "lane_gold" else 44, complete=True)
    (trip,) = result["practice"]["facts"]["trips"]
    assert not trip["catch"] and "clear_and_catch" not in result["practice"]["cues"]


def test_intervening_generation_cannot_supply_valid_neutral_payment(monkeypatch):
    original = source._frame

    def changed(p, t):
        frame = original(p, t)
        if t != 719:
            return frame
        neutral = frame.units[-1]
        new = replace(neutral, target=replace(neutral.target, entity=(411, 101)))
        return replace(frame, units=(*frame.units[:-1], new))

    monkeypatch.setattr(source, "_frame", changed)
    _, _, result = _read(401)
    (trip,) = result["practice"]["facts"]["trips"]
    assert not trip["catch"]
    assert result["windows"][-1]["amounts"]["neutral_gold"]["value"] == 32


def test_late_receipt_on_reentry_belongs_to_the_original_camp(monkeypatch):
    # An extra camp lies on the path in both directions. The middle visit
    # contains the payment, known only after entering the other camp again.
    original = source._outcomes

    def delayed(p):
        hit, gold, clear, lane = original(p)
        yield hit
        yield clear
        yield replace(gold, received=Moment(*clock(723, 4)), known=Moment(*clock(723, 8)))
        yield lane

    def introduce(read):
        def altered(s):
            layer = read(s)
            extra = (Camp(11, (-560, -4080), 90),)
            return replace(layer, trace=replace(layer.trace, extra_camps=extra))

        return altered

    monkeypatch.setattr(source, "_outcomes", delayed)
    monkeypatch.setattr(source, "exit_activity", introduce(source.exit_activity))
    monkeypatch.setattr(source, "exit_results", introduce(source.exit_results))
    _, _, result = _read(401)
    (trip,) = result["practice"]["facts"]["trips"]
    assert [row["site"] for row in trip["visits"]] == [11, 9, 11]
    paid = next(e for e in result["events"] if e["kind"] == "neutral_gold")
    assert [paid["event_id"] in row["events"] for row in trip["visits"]] == [False, True, False]
    assert not trip["catch"] and "clear_and_catch" not in result["practice"]["cues"]
