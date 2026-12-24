"""Parity, early-disclosure and conflicting-source probes for the departure ledger."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from dota_items.contracts.decision_case import Camp
from dota_items.contracts.decision_match import MATCHES, Start, clock, player, site
from dota_items.contracts.decision_trace import Moment
from dota_items.contracts.transition_player import PlayerSample
from dota_items.data.decision_match import checked, windows
from dota_items.data.decision_match.state import validate
from dota_items.workflow.decision_case import Selection
from dota_items.workflow.decision_center import PracticeBook
from dota_items.workflow.decision_match import world as original
from dota_items.workflow.decision_match import world as world
from dota_items.workflow.decision_match.world import departure_events, departure_state

EXIT_SOURCE = SimpleNamespace(
    schedule=lambda *a, **kw: original.exit_schedule(*a, **kw),
    observation=lambda *a, **kw: original.observation(*a, **kw),
    situation=lambda *a, **kw: original.situation(*a, **kw),
    activity=lambda *a, **kw: original.exit_activity(*a, **kw),
    results=lambda *a, **kw: original.exit_results(*a, **kw),
)


def _when(value):
    return value.second, value.tick, value.net_tick


@pytest.mark.parametrize("match", MATCHES)
def test_projection_agrees_on_every_shared_observation_and_original_clock(match):
    p = player(match)
    common = {}
    for t in (715, 716):
        start = Start(p, 4, t)
        point = original.observation(Selection(p, t))
        state = world.state(start)
        validate(start, state)
        assert state["clock"] == list(_when(point.actor))
        assert state["source"] == p.source_identity
        assert state["units"] == [
            dict(
                entity=list(u.target.entity),
                kind=u.target.kind,
                team=u.target.team,
                xy=list(u.position),
                hp=u.health,
                batch=100 if u.target.kind == "lane" else None,
            )
            for u in point.units
        ]
        commands = checked(start, world.activity(start), commands=True)
        facts = checked(start, world.results(start), commands=False)
        ids = [r.id for r in (*commands, *facts)]
        assert len(ids) == len(set(ids))
        for row in (*commands, *facts):
            assert row.player == p and row.index == 4
            key = row.id
            if t == 716 and row.known <= clock(725 if row in commands else 745):
                assert common[key] == row
            common[key] = row
        if match == 403:
            assert not commands and not facts and state["status"] == "missing"
            continue
        source = Selection(p, t)
        action = original.exit_activity(source)
        outcome = original.exit_results(source)
        assert commands[0].occurred == _when(action.order)
        assert commands[0].kind == action.order.kind
        assert commands[0].xy == action.order.destination
        for signal in (*action.trace.signals, *outcome.trace.signals):
            (row,) = [r for r in (*commands, *facts) if r.ordinal == signal.ordinal]
            stamps = map(_when, (signal.occurred, signal.received, signal.known))
            assert (row.occurred, row.received, row.known) == tuple(stamps)
            assert row.target == (signal.target.entity if signal.target else None)
            assert row.actor == signal.entity and row.value == signal.amount
        for frame in outcome.trace.frames[1:]:
            actor = frame.actor
            records = [r for r in facts if r.occurred == clock(actor.second)]
            positions = [r for r in records if r.kind == "position"]
            assert [(r.xy, r.value) for r in positions] == (
                [(actor.position, actor.health)] if actor.position else []
            )
            assert [(r.target, r.xy, r.value) for r in records if r.kind == "next"] == [
                (u.target.entity, u.position, u.health)
                for u in frame.units
                if u.target in frame.wave
            ]
            assert [(r.target, r.xy) for r in records if r.kind == "neutral"] == [
                (u.target.entity, u.position) for u in frame.units if u.target.kind == "neutral"
            ]


def test_tower_and_amount_pairs_are_isolated_in_each_layer():
    for t in (715, 716):
        starts = [Start(player(m), 4, t) for m in (401, 402, 405)]
        p, tower, money = map(world.state, starts)
        assert p["tower"] is True
        assert tower == dict(p, source=tower["source"], tower=False)
        assert money == dict(p, source=money["source"])
        for read in (world.activity, world.results):
            for base, other, later in zip(*map(read, starts), strict=True):
                assert replace(base, player=other.player) == other
                changed = base.kind == "payment" and base.site == "lane"
                assert (
                    replace(base, player=later.player, value=29 if changed else base.value) == later
                )


def test_before_and_action_do_not_consult_later_layers(monkeypatch):
    p = player(401)

    def forbidden(*_):
        pytest.fail("Revealed source too early")

    monkeypatch.setattr(original, "exit_results", forbidden)
    with monkeypatch.context() as blind:
        blind.setattr(original, "exit_activity", forbidden)
        assert world.state(Start(p, 4, 715))["target"] == [341, 100]
    assert [r.kind for r in departure_events(p, True)] == ["move", "attack"]


def test_cumulative_hits_are_separate_from_the_late_payment_and_its_seal():
    rows = departure_events(player(401), False)
    lane = next(r for r in rows if r.kind == "payment" and r.site == "lane")
    assert (lane.occurred, lane.received, lane.known) == (
        clock(734, 12),
        clock(735, 3),
        clock(735, 9),
    )
    assert lane.batch == 101 and lane.target == (361, 101)
    assert any(r.kind == "hits" and r.occurred == clock(735) and r.value == 74 for r in rows)
    assert {r.ordinal for r in rows if r.kind == "close"} == {
        9006,
        9007,
        9008,
        9009,
        9021,
        9030,
        9031,
    }


def test_confirmation_exactly_at_the_first_tick_permits_its_own_seal(monkeypatch):
    read = original._outcomes

    def earlier(p):
        for row in read(p):
            if row.kind == "lane_gold":
                row = replace(row, received=Moment(*clock(734, 29)), known=Moment(*clock(735)))
            yield row

    monkeypatch.setattr(original, "_outcomes", earlier)
    rows = departure_events(player(401), False)
    assert any(r.kind == "close" and r.occurred == clock(735) for r in rows)


def test_lost_channel_cannot_be_sealed_from_apparently_complete_frames(monkeypatch):
    read = original.exit_results

    def partial(s):
        layer = read(s)
        coverage = layer.trace.complete_channels - {(6, "death")}
        return replace(layer, trace=replace(layer.trace, complete_channels=coverage))

    monkeypatch.setattr(original, "exit_results", partial)
    rows = departure_events(player(401), False)
    assert {r.ordinal for r in rows if r.kind == "close"} == {9008, 9009, 9021, 9030, 9031}


def test_gap_has_a_scheduled_time_but_no_made_up_player_observation():
    rows = departure_events(player(410), False)
    (missing,) = [r for r in rows if r.occurred[0] == 723]
    assert (missing.kind, missing.value, missing.xy) == ("gap", 1, None)
    assert missing.received == missing.known == clock(724)
    assert {r.occurred[0] for r in rows if r.kind == "close"} == {721, 722}
    assert any(r.kind == "payment" and r.value == 41 for r in rows)


@pytest.mark.parametrize("missing", [(725,), (742, 743), (745,), (746,)])
def test_unobserved_cutoffs_or_consecutive_gaps_never_manufacture_a_clock(monkeypatch, missing):
    read = original._frame

    def sample(p, t):
        point = read(p, t)
        if t not in missing:
            return point
        absent = PlayerSample(p, t, None, None, "missing_frame")
        return type(point)(absent, (), None, camp=point.camp, unit_feed=False)

    monkeypatch.setattr(original, "_frame", sample)
    p = player(401)
    assert [r.kind for r in departure_events(p, True)] == ["move", "attack"]
    rows = departure_events(p, False)
    assert not any(r.kind == "close" and r.occurred[0] >= missing[0] for r in rows)
    gaps = [(r.occurred[0], r.known[0]) for r in rows if r.kind == "gap"]
    expected = [(t, missing[-1] + 1) for t in missing] if missing[-1] < 746 else []
    assert gaps == expected
    assert all(r.kind == "gap" or r.occurred[0] not in missing for r in rows)


def test_new_life_and_staying_alive_at_base_have_distinct_raw_evidence():
    for m, life in ((408, 2), (409, 1)):
        p = player(m)
        rows = departure_events(p, False)
        assert [r.occurred[0] for r in rows if r.kind == "spawn"] == ([740] if m == 408 else [])
        assert all(r.life == 1 for r in rows if r.kind == "close")
        base = [r for r in rows if r.site == "base" and r.kind in ("position", "resupply")]
        assert all(r.life == life and r.xy == site(p, "base") for r in base)
        assert [r.value for r in base[:4]] == (
            [1200, 485, 1200, 485] if m == 408 else [386, 85, 486, 135]
        )
        if m == 408:
            assert not any(r.kind == "position" and 722 <= r.occurred[0] < 740 for r in rows)
            assert [(r.kind, r.value) for r in rows if r.kind in ("taken", "death")] == [
                ("taken", 1200),
                ("death", None),
            ]


@pytest.mark.parametrize("field", ["source", "clock", "sites", "life"])
def test_no_foreign_projection_context(field):
    start = Start(player(401), 4, 715)
    state = world.state(start)
    state[field] = 2
    with pytest.raises(ValueError):
        departure_state(start, state)


def test_tower_requires_current_knowledge_and_consistent_geometry():
    up, fallen = (Start(player(n), 4, 715) for n in (401, 402))
    with pytest.raises(ValueError):
        departure_state(up, dict(world.state(up), tower=False))
    # A landmark absent from the old observation alone cannot prove destruction.
    assert departure_state(fallen, dict(world.state(fallen), tower=None))["tower"] is None


@pytest.mark.parametrize("change", ["extra_camp", "shifted_station", "shifted_camp"])
def test_cannot_erase_an_extra_visit_or_change_the_registered_map(monkeypatch, change):
    def remap(read):
        def layer(s):
            part = read(s)
            trace = part.trace
            if change == "extra_camp":
                trace = replace(trace, extra_camps=(Camp(11, (-560, -4080), 90),))
            if change == "shifted_station":
                trace = replace(trace, lane_center=(1, -4300))
            return replace(part, trace=trace)

        return layer

    read = original._frame

    def shifted(p, t):
        frame = read(p, t)
        return replace(frame, camp=replace(frame.camp, center=(-841, -3970)))

    if change == "shifted_camp":
        monkeypatch.setattr(original, "_frame", shifted)
    monkeypatch.setattr(original, "exit_activity", remap(original.exit_activity))
    monkeypatch.setattr(original, "exit_results", remap(original.exit_results))
    p = player(401)
    if change == "extra_camp":
        for _, _, _, _, facts, _ in PracticeBook(EXIT_SOURCE)._clips(p):
            (trip,) = facts["trips"]
            assert [v["site"] for v in trip["visits"]] == [11, 9, 11]
            assert not trip["catch"]
    for commands in (True, False):
        with pytest.raises(ValueError, match="geometry"):
            departure_events(p, commands)


def test_uncorroborated_death_does_not_become_a_ranking_event(monkeypatch):
    read = original._outcomes

    def ghost(p):
        hit, gold, clear, lane = read(p)
        yield from (hit, gold, clear)
        yield original._signal(p, 105, "death", (722, 7))
        yield lane

    monkeypatch.setattr(original, "_outcomes", ghost)
    with pytest.raises(ValueError, match="death"):
        departure_events(player(401), False)


@pytest.mark.parametrize("change", ["payment", "position", "coverage", "order"])
def test_overlapping_slices_must_agree_on_shared_evidence(monkeypatch, change):
    command = change == "order"
    layer = "activity" if command else "results"
    read = getattr(original, f"exit_{layer}")

    def mutate(s):
        part = read(s)
        if s.second == 715:
            return part
        if change == "coverage":
            return None
        if command:
            return replace(part, order=replace(part.order, destination=site(s.player, "other")))
        trace = part.trace
        if change == "payment":
            first, gold, *rest = trace.signals
            trace = replace(trace, signals=(first, replace(gold, amount=99), *rest))
        else:
            points = list(trace.frames)
            points[12] = replace(points[12], actor=replace(points[12].actor, position=(0, 0)))
            trace = replace(trace, frames=tuple(points))
        return replace(part, trace=trace)

    monkeypatch.setattr(
        original, f"exit_{layer}" if layer in ("activity", "results") else layer, mutate
    )
    with pytest.raises(ValueError, match="departure"):
        departure_events(player(401), command)


def _alter_observations(monkeypatch, change):
    read = original._frame

    def alter(p, t):
        frame = read(p, t)
        if change == "successor" and t == 719 or change == "predecessor" and t <= 719:
            neutral = frame.units[-1]
            new = replace(neutral, target=replace(neutral.target, entity=(411, 101)))
            return replace(frame, units=(*frame.units[:-1], new))
        if change == "unseen" and t == 719:
            return replace(frame, units=frame.units[:-1])
        if change == "after_payment" and t == 723:
            neutral = read(p, 721).units[-1]
            new = replace(neutral, target=replace(neutral.target, entity=(411, 101)))
            return replace(frame, units=(*frame.units, new))
        if (change, t) in (("early_wave", 721), ("wave_gap", 729)):
            early = read(p, 733)
            units = (*early.units, *(u for u in frame.units if u.target.kind == "neutral"))
            return replace(frame, units=units, wave=early.wave, focus=early.focus)
        if (change, t) in (("no_position", 719), ("later_gap", 736)):
            lost = replace(frame.actor, status="position_unknown", position=None)
            return replace(frame, actor=lost, focus=None)
        if change == "gap" and t == 718:
            lost = PlayerSample(p, t, None, None, "missing_frame")
            return type(frame)(lost, (), None, camp=frame.camp, unit_feed=False)
        changes = {
            ("too_far", 734): (-470, -4300),
            ("jump", 723): (0, -4300),
            # Depart after occurrence but before the late confirmation at 735+9.
            ("later_departure", 735): (-560, -4300),
            ("reentry", 724): (-690, -4030),
            ("reentry", 725): (-430, -4200),
            ("reentry", 726): (-150, -4220),
        }
        if (change, t) in changes:
            who = replace(frame.actor, position=changes[change, t])
            return replace(frame, actor=who)
        return frame

    monkeypatch.setattr(original, "_frame", alter)


def _alter_confirmations(monkeypatch, change):
    read = original._outcomes

    def alter(p):
        hit, paid, clear, lane = read(p)
        if change == "no_damage":
            return paid, clear, lane
        if change in ("late_clear", "tied_clear"):
            at = clock(725, 1) if change == "late_clear" else clock(724)
            clear = replace(clear, known=Moment(*at))
        if change in ("late_neutral", "tied_neutral", "after_payment"):
            at = clock(724, 1) if change == "late_neutral" else clock(724)
            paid = replace(paid, known=Moment(*at))
        if change == "reentry":
            paid = replace(paid, known=Moment(*clock(724, 10)))
        if change == "simultaneous":
            at = Moment(*clock(720, 7))
            hit = replace(hit, occurred=at, received=at, known=at)
            paid = replace(paid, occurred=at, received=at, known=at)
        return sorted((hit, paid, clear, lane), key=lambda e: e.known.tick)

    monkeypatch.setattr(original, "_outcomes", alter)


def _comparison():
    p = player(401)
    old = list(PracticeBook(EXIT_SOURCE)._clips(p))
    assert len(old) == 2
    for selection, _, _, _, facts, _ in old:
        start = Start(p, 4, selection.second)

        def slice_rows(commands, span, *, s=start):
            return tuple(
                r
                for r in departure_events(p, commands)
                if clock(s.second) < r.occurred and r.known <= clock(s.second + span)
            )

        commands = slice_rows(True, 10)
        results = slice_rows(False, 30)
        report = windows(start, world.state(start), commands, results)
        yield facts, report[-1], {e.id: e for e in (*commands, *results)}


@pytest.mark.parametrize(
    "change,expected",
    [
        ("successor", False),
        ("predecessor", True),
        ("unseen", True),
        ("no_damage", True),
        ("after_payment", True),
        ("late_clear", False),
        ("tied_clear", False),
        ("late_neutral", False),
        ("reentry", False),
        ("tied_neutral", True),
        ("simultaneous", False),
        ("early_wave", False),
        ("wave_gap", False),
        ("too_far", False),
        ("jump", False),
        ("no_position", False),
        ("gap", False),
        ("later_gap", True),
        ("later_departure", True),
    ],
)
def test_same_source_rejects_unwarranted_catches_at_both_starts(monkeypatch, change, expected):
    _alter_observations(monkeypatch, change)
    _alter_confirmations(monkeypatch, change)
    for facts, final, rows in _comparison():
        assert any(t["catch"] for t in facts["trips"]) is expected
        assert final["cash"] == 73
        if change in ("late_clear", "tied_clear"):
            assert facts["clear_confirmed"] in (724, 725)
            assert facts["return_after_clear"] is None
            assert final["goals"]["clear"]["status"] == "yes"
        if change == "no_damage":
            assert facts["neutral_damage"] is None
            assert not any(rows[k].kind == "damage" for k in final["goals"]["catch"]["refs"])
        if change == "reentry":
            (trip,) = facts["trips"]
            assert [v["site"] for v in trip["visits"]] == [9, 9]
        assert (final["goals"]["catch"]["status"] == "yes") is expected


def _alternate_victim(monkeypatch, place, valid_first):
    read_frame = original._frame
    read_action = original.exit_activity
    read_outcomes = original._outcomes
    victim = replace(original._NEUTRAL, entity=(412, 100))

    def frame(p, t):
        point = read_frame(p, t)
        if place == "camp" and t <= 721:
            second = replace(point.units[-1], target=victim)
            return replace(point, units=(*point.units, second))
        if place == "lane" and t >= 735 and point.wave:
            units = tuple(u for u in point.units if u.target not in point.wave)
            return replace(point, units=units, wave=(), focus=None)
        return point

    def action(s):
        layer = read_action(s)
        hit = original._signal(s.player, 3, "attack", (720, 10), target=victim)
        trace = replace(layer.trace, signals=(*layer.trace.signals, hit))
        return replace(layer, trace=trace)

    def outcomes(p):
        hit, paid, clear, lane = read_outcomes(p)
        if place == "lane":
            yield from (hit, paid, clear)
            target = replace(lane.target, entity=(362, 101))
            good = replace(lane, target=target, amount=33)
            bad = (lane, replace(lane, amount=12))
            for ordinal, row in enumerate((good, *bad) if valid_first else (*bad, good), 104):
                yield replace(row, ordinal=ordinal)
        else:
            yield hit
            yield replace(hit, ordinal=105, target=victim)
            yield paid
            yield replace(paid, ordinal=106, target=victim, amount=23)
            duplicate = victim if valid_first else paid.target
            yield replace(paid, ordinal=107, target=duplicate, amount=12)
            yield from (clear, lane)

    monkeypatch.setattr(original, "_frame", frame)
    monkeypatch.setattr(original, "_outcomes", outcomes)
    if place == "camp":
        monkeypatch.setattr(original, "exit_activity", action)


@pytest.mark.parametrize("place", ["lane", "camp"])
@pytest.mark.parametrize("valid_first", [False, True])
def test_independent_victim_survives_a_disputed_payment_in_either_order(
    monkeypatch, place, valid_first
):
    _alternate_victim(monkeypatch, place, valid_first)
    for facts, final, rows in _comparison():
        assert any(t["catch"] for t in facts["trips"])
        assert final["cash"] == (118 if place == "lane" else 108)
        proof = final["goals"]["catch"]
        assert proof["status"] == "yes"
        confirmed = [rows[k] for k in proof["refs"] if rows[k].kind == "payment"]
        assert [e.value for e in confirmed] == (
            [32, 33] if place == "lane" else [32 if valid_first else 23, 41]
        )
