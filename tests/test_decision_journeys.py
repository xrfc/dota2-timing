"""The state machine must bind a trip, a camp visit, a target and the next wave."""

from dataclasses import replace

import pytest
from test_decision_highlights import evidence, run

from dota_items.contracts.decision_case import Camp
from dota_items.contracts.decision_trace import Activity, DecisionCase, Moment, Results, Trace
from dota_items.data.decision_case import action_view, outcome_view
from dota_items.data.decision_highlights import cues, legacy_shortlist, shortlist
from dota_items.data.decision_review import review_facts
from dota_items.workflow import decision_practice as practice


def two_trips():
    source = evidence(715)
    old = source.results.trace
    path = (0, -280, -555, -605, -330, -70, -310, -555, -635, -550, -300, 0)
    camp = Camp(9, (-610, -4300), 150)
    frames = []
    first = source.point.units[-1]
    other = replace(first, target=replace(first.target, entity=(412, 715)), position=(-620, -4270))
    for i, frame in enumerate(old.frames):
        actor = replace(
            frame.actor,
            position=(path[min(i, len(path) - 1)], -4300),
            last_hits=66 + (i >= 3) + (i >= 13),
        )
        units = [u for u in frame.units if u.target.kind != "neutral"]
        if i <= 3:
            units.append(replace(first, position=(-590, -4310)))
        if i <= 8:
            units.append(other)
        frames.append(replace(frame, actor=actor, units=tuple(units), camp=camp))
    frames = tuple(frames)
    act = practice._event
    activity = Activity(
        Trace(frames[:13], (act(frames, 2, "attack", 411), act(frames, 12, "attack", 361)))
    )
    results = Results(
        Trace(
            frames,
            (
                act(frames, 3, "neutral_gold", 411, 32),
                act(frames, 9, "camp_clear", site=camp.site),
                act(frames, 13, "lane_gold", 361, 41),
            ),
            old.complete_channels,
        )
    )
    return DecisionCase(frames[0], activity, results)


def test_return_from_another_excursion_cannot_supply_the_first_trips_missing_clear():
    case = two_trips()
    after = outcome_view(case)
    events = action_view(DecisionCase(case.point, case.action))["events"]
    assert [e["end"]["second"] for e in events if e["kind"] == "leave_wave_area"] == [716, 721]
    assert [e["end"]["second"] for e in events if e["kind"] == "return_to_wave"] == [720, 726]
    assert any(e["phase"] == "return_after_clear" for e in after["episodes"])
    assert "clear_and_catch" not in {c.kind for c in run(case)}


def pressure(*, path=None, change=None):
    source = evidence(610)
    a = source.point.actor
    frames = tuple(
        replace(
            source.point,
            actor=replace(
                a,
                second=a.second + i,
                tick=a.tick + i * 30,
                net_tick=a.net_tick + i * 30,
                position=(a.position[0] + (path[i] if path else i * 165), a.position[1]),
            ),
        )
        for i in range(len(path) if path else 6)
    )
    if change:
        frames = tuple(change(i, p) for i, p in enumerate(frames))
    setting = replace(practice.situation(source.point), tower=(1300, -4300))
    for i, point in enumerate(frames):
        before = replace(setting, case_id=point.case_id, recorded_second=point.actor.second)
        case = DecisionCase(point, Activity(Trace(frames[i:])), Results(Trace(frames[i:])))
        act = action_view(DecisionCase(point, case.action))
        outcome = outcome_view(case)
        facts = review_facts(case, before, act, outcome)
        yield point, before, act, outcome, facts, cues(point, before, act, outcome, facts)


def test_five_successive_tower_prompts_only_independent_under_legacy_policy():
    timeline = list(pressure())
    candidates = tuple(c for *_, signals in timeline for c in signals if c.kind == "tower")
    assert len(candidates) == 5
    player = timeline[0][0].actor.player
    picks, count = legacy_shortlist(player, candidates)
    assert (len(picks), count) == (5, 5)
    assert shortlist(player, candidates) == ((candidates[0],), 1)
    assert shortlist(player, tuple(reversed(candidates))) == ((candidates[0],), 1)


def variant(case, signals, *, actions=None, frames=None, extra=(), exclude=()):
    old = case.results.trace
    frames = frames or old.frames
    operations = case.action.trace.signals if actions is None else actions
    activity = Activity(Trace(frames[:13], tuple(operations), extra_camps=extra))
    result = Results(
        Trace(
            frames,
            tuple(sorted(signals, key=lambda s: (s.known.tick, s.occurred.tick, s.ordinal))),
            old.complete_channels - frozenset(exclude),
            extra_camps=extra,
        )
    )
    return DecisionCase(frames[0], activity, result)


def itinerary(case):
    motion = action_view(DecisionCase(case.point, case.action))
    after = outcome_view(case)
    review = review_facts(case, practice.situation(case.point), motion, after)
    return review["trips"], {r["event_id"]: r for r in (*motion["events"], *after["events"])}


def test_normal_clear_has_seven_individually_resolvable_witnesses():
    case = evidence(715)
    trips, log = itinerary(case)
    assert len(trips) == 1 and not trips[0]["overlap"]
    assert [(log[key]["kind"], log[key]["end"]["second"]) for key in trips[0]["catch"]] == [
        ("leave_wave_area", 716),
        ("enter_camp_area", 718),
        ("attack_neutral", 719),
        ("neutral_gold", 721),
        ("camp_clear", 722),
        ("return_to_wave", 725),
        ("lane_gold", 728),
    ]
    assert {log[k]["site"] for k in trips[0]["visits"][0]["events"]} == {9}


def late_lane_credit(path):
    """Activity stops at +12. The independent result still records a path to +20."""
    case = evidence(715)
    frames = list(case.results.trace.frames)
    lane = frames[13]
    for i, position in enumerate(path, 13):
        actor = replace(
            frames[i].actor, position=position, last_hits=frames[12].actor.last_hits + int(i == 20)
        )
        frames[i] = replace(lane, actor=actor)
    signals = (
        *case.results.trace.signals[:-1],
        practice._event(frames, 20, "lane_gold", 361, 41),
    )
    return variant(case, signals, frames=tuple(frames))


HOLD_LANE = ((35, -4300),) * 8
ANOTHER_VISIT = (
    (-210, -4250),
    (-450, -4100),
    (-705, -4000),
    (-820, -3980),
    (-590, -4080),
    (-335, -4190),
    (-110, -4280),
    (35, -4300),
)


@pytest.mark.parametrize(
    ("path", "linked"),
    [
        (HOLD_LANE, True),
        (ANOTHER_VISIT, False),
        (((275, -4300), (500, -4300), (275, -4300), *HOLD_LANE[3:]), True),
        (((275, -4300), (501, -4300), (275, -4300), *HOLD_LANE[3:]), False),
    ],
)
def test_result_only_positions_can_break_a_catch_but_do_not_erase_the_payment(path, linked):
    case = late_lane_credit(path)
    trips, log = itinerary(case)
    assert len(trips) == 1
    assert [e["amount"] for e in log.values() if e["kind"] == "lane_gold"] == [41]
    assert bool(trips[0]["catch"]) is linked
    assert ("clear_and_catch" in {c.kind for c in run(case)}) is linked


def paid_before_detour():
    """The late confirmation arrives after a new outing, but the gain preceded it."""
    case = evidence(715)
    frames = list(case.results.trace.frames)
    for i, pos in enumerate(ANOTHER_VISIT, 14):
        frames[i] = replace(frames[i], actor=replace(frames[i].actor, position=pos))
    payment = practice._event(frames, 13, "lane_gold", 361, 41, known=20)
    return variant(case, (*case.results.trace.signals[:-1], payment), frames=tuple(frames))


def test_later_return_to_camp_does_not_invalidate_earlier_wave_income():
    trips, log = itinerary(paid_before_detour())
    paid = log[trips[0]["catch"][-1]]
    assert (paid["end"]["second"], paid["known"]["second"]) == (728, 735)


def test_another_camp_inside_the_lane_radius_still_breaks_the_chain():
    case = late_lane_credit(((300, -4300), *HOLD_LANE[1:]))
    assert itinerary(case)[0][0]["catch"]
    extra = Camp(10, (300, -4300), 50)
    changed = variant(case, case.results.trace.signals, extra=(extra,))
    assert not itinerary(changed)[0][0]["catch"]


def test_delay_across_outings_remains_attached_to_the_first_visit():
    case = two_trips()
    trace = case.results.trace
    pay, clear, lane = trace.signals
    late = replace(
        pay, received=Moment.at(trace.frames[7].actor), known=Moment.at(trace.frames[9].actor)
    )
    altered = variant(case, (late, clear, lane), exclude=((6, "neutral_gold"), (8, "neutral_gold")))
    trips, log = itinerary(altered)
    a, b = trips
    assert [log[k]["kind"] for k in b["visits"][0]["events"]] == ["camp_clear"]
    r = log[a["visits"][0]["events"][-1]]
    assert [r[k]["second"] for k in ("end", "received", "known")] == [718, 722, 724]
    assert not a["catch"] and not b["catch"]
    for receipt in (Moment.at(trace.frames[1].actor), Moment.at(trace.frames[10].actor)):
        with pytest.raises(ValueError, match="Receipt"):
            replace(late, received=receipt)


def two_visits(second_camp):
    case = two_trips()
    old = case.results.trace
    points = list(old.frames)
    # Stay outside the original wave between camps.
    points[5] = replace(points[5], actor=replace(points[5].actor, position=(-300, -4300)))
    extra = ()
    if second_camp:
        extra = (Camp(10, (-610, -3910), 150),)
        for i, p in enumerate(points):
            units = tuple(
                replace(u, position=(-612, -3920)) if u.target.entity[0] == 412 else u
                for u in p.units
            )
            y = {6: -4140, 7: -3950, 8: -3900, 9: -3990, 10: -4200}.get(i, -4300)
            points[i] = replace(
                p, units=units, actor=replace(p.actor, position=(p.actor.position[0], y))
            )
    pay, clear, lane = old.signals
    return variant(
        case,
        (pay, replace(clear, camp_site=10 if second_camp else 9), lane),
        frames=tuple(points),
        extra=extra,
    )


@pytest.mark.parametrize("second_camp", [False, True])
def test_partial_first_camp_and_independent_second_clear_do_not_make_a_positive(second_camp):
    case = two_visits(second_camp)
    trips, log = itinerary(case)
    assert len(trips) == 1
    first, second = trips[0]["visits"]
    assert first["site"] == 9 and second["site"] == (10 if second_camp else 9)
    assert [log[k]["kind"] for k in first["events"]] == ["attack_neutral", "neutral_gold"]
    assert [log[k]["kind"] for k in second["events"]] == ["camp_clear"]
    assert not trips[0]["catch"]
    assert "clear_and_catch" not in {c.kind for c in run(case)}


@pytest.mark.parametrize("what", ["early", "return", "after_return"])
def test_death_confirmed_after_the_income_also_blocks_a_posthumous_join(what):
    case = evidence(715)
    frames = case.results.trace.frames
    at = {"early": 5, "return": 10, "after_return": 11}[what]
    death = practice._event(frames, at, "death", known=15)
    altered = variant(
        case, (*case.results.trace.signals, death), exclude=((6, "death"), (8, "death"))
    )
    assert "clear_and_catch" not in {c.kind for c in run(altered)}
    assert all(not t["catch"] for t in itinerary(altered)[0])


def test_competing_hit_is_not_my_damage_or_my_payment():
    case = evidence(715)
    frames = case.results.trace.frames
    ally = next(u.target for u in frames[5].units if u.target.kind == "hero")
    rival = replace(
        practice._event(frames, 5, "neutral_damage", 411, 22),
        kind="competing_damage",
        contributor=ally,
    )
    altered = variant(case, (rival, *case.results.trace.signals[1:]))
    assert {c.kind for c in run(altered)} == {"contest"}
    trips, log = itinerary(altered)
    assert [log[k]["kind"] for k in trips[0]["visits"][0]["events"]] == [
        "attack_neutral",
        "competing_damage",
        "attack_neutral",
        "camp_clear",
    ]
    with pytest.raises(ValueError, match="damage source"):
        replace(rival, contributor=None)
    with pytest.raises(ValueError, match="camp areas"):
        replace(case.action.trace, extra_camps=(case.point.camp,))


@pytest.mark.parametrize("what", ["enemy", "ally", "reversal", "gap", "pause", "serial"])
def test_pressure_splits_at_real_changes_even_with_adjacent_four_second_lookaheads(what):
    def change(i, p):
        if i < 3:
            return p
        if what in ("enemy", "ally"):
            # A fresh contact, independent of the two heroes whose last positions are old.
            new = replace(
                p.units[0],
                target=replace(p.units[0].target, entity=(192, 1), team=2 if what == "ally" else 3),
            )
            return replace(p, units=(new, *p.units))
        if what == "gap" and i == 3:
            return replace(
                p, actor=replace(p.actor, status="position_unknown", position=None), focus=None
            )
        if what == "serial":
            return replace(p, actor=replace(p.actor, entity=(100, 18)))
        return p

    path = (0, 165, 330, 495, 660, 825, 990)
    if what == "reversal":
        path = (0, 165, 330, 165, 330, 495, 660)
    if what == "pause":
        path = (0, 165, 330, 330, 495, 660, 825)
    rows = list(pressure(path=path, change=change))
    candidates = tuple(c for *_, signals in rows for c in signals if c.kind == "tower")
    selected, count = shortlist(rows[0][0].actor.player, candidates)
    assert count == 2
    assert selected[0].second == 610
    assert selected[1].second >= 613


def test_simultaneous_death_and_departure_blocks_the_trip_and_no_empty_stock_inference():
    case = evidence(715)
    frames = case.results.trace.frames
    death = practice._event(frames, 1, "death")
    changed = variant(case, (*case.results.trace.signals, death))
    assert "clear_and_catch" not in {c.kind for c in run(changed)}
    with pytest.raises(ValueError, match="stock conflicts"):
        variant(case, (practice._event(frames, 3, "camp_empty", site=9),))


def test_clear_elsewhere_is_an_independent_record_not_a_return_from_that_camp():
    case = evidence(715)
    additional = Camp(10, (-1400, -3000), 100)
    unrelated = tuple(
        replace(s, camp_site=10) if s.kind == "camp_clear" else s
        for s in case.results.trace.signals
    )
    other = variant(case, unrelated, extra=(additional,))
    after = outcome_view(other)
    assert any(e["kind"] == "camp_clear" and e["site"] == 10 for e in after["events"])
    assert all(p["phase"] != "return_after_clear" for p in after["episodes"])
    assert "clear_and_catch" not in {c.kind for c in run(other)}


def test_one_step_between_adjacent_sites_closes_previous_before_next_entry():
    case = two_visits(True)
    old = case.results.trace
    frames = list(old.frames)
    for idx in (4, 5, 6):
        p = frames[idx]
        frames[idx] = replace(p, actor=replace(p.actor, position=(-610, -4300)))
    direct = variant(case, old.signals, frames=tuple(frames), extra=old.extra_camps)
    trips, log = itinerary(direct)
    first, second = trips[0]["visits"]
    assert log[first["exit"]]["end"] == log[second["enter"]]["end"]
    assert (log[first["exit"]]["site"], log[second["enter"]]["site"]) == (9, 10)
    assert not trips[0]["catch"]


def test_second_direct_amount_for_same_victim_is_not_another_route_witness():
    case = evidence(715)
    original = case.results.trace.signals
    payment = next(s for s in original if s.kind == "neutral_gold")
    changed = variant(case, (*original, replace(payment, amount=2, ordinal=payment.ordinal + 1)))
    trips, log = itinerary(changed)
    assert not any(t["catch"] for t in trips)
    assert sorted(e["amount"] for e in log.values() if e["kind"] == "neutral_gold") == [2, 32]
    assert "clear_and_catch" not in {c.kind for c in run(changed)}


def shifted_membership(bridge):
    """The credited creep either leaves the observed group, or only joins via a bridge."""
    source = evidence(715)
    frames = list(source.results.trace.frames)
    a = next(u for u in frames[13].units if u.target == frames[13].focus)
    b = replace(a, target=replace(a.target, entity=(362, 715)), position=(270, -4330))
    if bridge:
        frames[13] = replace(
            frames[13],
            actor=replace(frames[13].actor, last_hits=frames[12].actor.last_hits),
            units=(a, b),
            wave=(a.target, b.target),
        )
        frames[14] = replace(frames[14], units=(b,), wave=(b.target,), focus=b.target)
        paid = 14
    else:
        frames[13] = replace(frames[13], units=(a, b), wave=(b.target,), focus=b.target)
        frames[12] = replace(
            frames[12],
            units=tuple(sorted((*frames[12].units, b), key=lambda u: u.target.entity)),
            wave=(a.target, b.target),
        )
        paid = 13
    signals = (
        *source.results.trace.signals[:-1],
        practice._event(frames, paid, "lane_gold", 362 if bridge else 361, 41),
    )
    return variant(source, signals, frames=tuple(frames))


@pytest.mark.parametrize("bridge", [False, True])
def test_gold_from_a_different_or_no_longer_registered_group_cannot_confirm_a_catch(bridge):
    case = shifted_membership(bridge)
    action = action_view(DecisionCase(case.point, case.action))
    outcome = outcome_view(case)
    facts = review_facts(case, practice.situation(case.point), action, outcome)
    assert facts["next_wave"]["last"] == 728
    assert facts["next_wave"]["credited"] is False
    assert not facts["trips"][0]["catch"]
    assert "clear_and_catch" not in {c.kind for c in run(case)}
    assert [e["amount"] for e in outcome["events"] if e["kind"] == "lane_gold"] == [41]


def missing_original_wave(end, distance=575, *, gap=None):
    case = late_lane_credit(((-300, -4300), (-40, -4300), *HOLD_LANE[2:]))
    frames = list(case.results.trace.frames)
    for i, x in [(11, -355), (12, -distance)]:
        old = frames[i]
        actor = replace(old.actor, position=(x, -4300))
        if i == 11 and gap == "position":
            actor = replace(actor, status="position_unknown", position=None)
        if i == 11 and gap == "serial":
            actor = replace(actor, entity=(100, 8))
        frames[i] = replace(
            old,
            actor=actor,
            units=tuple(u for u in old.units if u.target not in case.point.wave),
            wave=old.wave if i == 12 else (),
            focus=old.focus if i == 12 else None,
        )
    signals = tuple(s for s in case.action.trace.signals if s.occurred.second < 725)
    out = replace(case.results, trace=replace(case.results.trace, frames=tuple(frames)))
    return DecisionCase(frames[0], Activity(Trace(tuple(frames[: end + 1]), signals)), out)


@pytest.mark.parametrize("distance, linked", [(500, True), (501, False), (575, False)])
def test_catch_does_not_depend_on_activity_cutoff(distance, linked):
    verdicts = []
    for end in (10, 11, 12):
        case = missing_original_wave(end, distance)
        trips, log = itinerary(case)
        assert [e["amount"] for e in log.values() if e["kind"] == "lane_gold"] == [41]
        assert any(e["kind"] == "camp_clear" for e in log.values())
        caught = "clear_and_catch" in {c.kind for c in run(case)}
        assert caught == bool(trips[0]["catch"])
        verdicts.append(caught)
    assert verdicts == [linked] * 3


@pytest.mark.parametrize("gap", ["position", "serial"])
def test_no_catch_across_lost_player(gap):
    for end in (10, 11, 12):
        case = missing_original_wave(end, 400, gap=gap)
        assert "clear_and_catch" not in {c.kind for c in run(case)}


def second_departure(end):
    """Still inside the starting circle, already beyond the visible original wave."""
    c = late_lane_credit(HOLD_LANE)
    frames = list(c.results.trace.frames)
    frames[11] = replace(frames[11], actor=replace(frames[11].actor, position=(-220, -4300)))
    signals = tuple(s for s in c.action.trace.signals if s.occurred.second < 725)
    return DecisionCase(
        frames[0],
        Activity(Trace(tuple(frames[: end + 1]), signals)),
        replace(c.results, trace=replace(c.results.trace, frames=tuple(frames))),
    )


@pytest.mark.parametrize("end", (10, 11, 12))
def test_second_departure_from_visible_wave_is_not_lost_when_actions_stop(end):
    case = second_departure(end)
    assert "clear_and_catch" not in {c.kind for c in run(case)}


def test_a_gap_after_the_credit_cannot_erase_the_earlier_confirmed_catch():
    case = paid_before_detour()
    frames = list(case.results.trace.frames)
    frames[14] = replace(
        frames[13],
        actor=replace(frames[14].actor, status="position_unknown", position=None),
        focus=None,
    )
    changed = variant(case, case.results.trace.signals, frames=tuple(frames))
    assert "clear_and_catch" in {c.kind for c in run(changed)}


@pytest.mark.parametrize("another_site", [False, True])
def test_first_target_visit_without_a_clear_never_borrows_the_second(another_site):
    case = two_visits(another_site)
    action = action_view(DecisionCase(case.point, case.action))
    facts = review_facts(case, practice.situation(case.point), action, outcome_view(case))
    timing = facts["camp_timing"]
    assert timing["site"] == 9 and timing["visit"] == 1
    assert timing["clear"] is timing["back"] is None
    assert facts["clear_confirmed"] is not None


def test_truncated_activity_cannot_attach_a_clear_to_an_open_visit():
    case = evidence(715)
    early = replace(
        case.action, trace=Trace(case.action.trace.frames[:6], case.action.trace.signals[:1])
    )
    changed = replace(case, action=early)
    motion = action_view(DecisionCase(case.point, early))
    out = outcome_view(changed)
    facts = review_facts(changed, practice.situation(case.point), motion, out)
    assert facts["camp_timing"]["entry"] and not facts["camp_timing"]["clear"]
    assert facts["clear_confirmed"] == 722
    assert not any(row["catch"] for row in facts["trips"])


def clear_at_cutoff(offset):
    case = evidence(715)
    early = replace(
        case.action, trace=Trace(case.action.trace.frames[:8], case.action.trace.signals[:2])
    )
    paid, clear, lane = case.results.trace.signals
    assert clear.kind == "camp_clear" and clear.occurred == Moment.at(early.trace.frames[-1].actor)
    t = clear.occurred
    changed = replace(
        clear,
        occurred=replace(t, tick=t.tick + offset, net_tick=t.net_tick + offset),
        known=replace(t, tick=t.tick + 29, net_tick=t.net_tick + 29),
    )
    trace = replace(case.results.trace, signals=(paid, changed, lane))
    return replace(case, action=early, results=replace(case.results, trace=trace))


@pytest.mark.parametrize("offset", [0, 1, 29])
def test_visit_ends_at_last_action_tick_even_if_clear_is_confirmed_later(offset):
    case = clear_at_cutoff(offset)
    motion = action_view(DecisionCase(case.point, case.action))
    out = outcome_view(case)
    facts = review_facts(case, practice.situation(case.point), motion, out)
    clear = next(e for e in out["events"] if e["kind"] == "camp_clear")
    assert facts["clear_confirmed"] == 722
    assert clear["known"]["tick"] == 21690 and clear["end"]["tick"] == 21661 + offset
    assert (clear["event_id"] in facts["trips"][0]["visits"][0]["events"]) == (offset == 0)
    assert facts["camp_timing"]["clear"] == (clear["event_id"] if offset == 0 else None)
