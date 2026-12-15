"""Physics, clocks, visibility, target lifetime and cross-language checks on every second."""

import json
import os
import shutil
import subprocess
from collections import Counter
from dataclasses import replace
from itertools import pairwise, takewhile
from math import dist
from pathlib import Path

import pytest

from dota_items.contracts.decision_trace import DecisionCase
from dota_items.data.decision_options import guide
from dota_items.workflow import decision_stream as stream
from dota_items.workflow.decision_center import PracticeBook
from dota_items.workflow.decision_world import CAMP, HOME, LANE, MATCHES, SECOND, SELF, world


def layers(match, t):
    s = stream.selection(match, t)
    case = DecisionCase(stream.observation(s), stream.activity(s), stream.results(s))
    return PracticeBook(stream)._witnesses(s, case)


def test_observation_does_not_call_postdecision_readers_or_expose_their_data():
    book = PracticeBook(stream)
    book._read_action = book._read_results = lambda _: pytest.fail("Reading the future")
    items = book.catalog()["items"]
    assert len(items) == 900
    for i in (0, 60, 232, 898):
        item = items[i]
        p, _ = book.reveal(
            "observation",
            dict(tab="b" * 32, revision=i + 1, number=i + 1, selection_id=item["selection_id"]),
        )
        assert (
            not {"events", "trips", "cues", "evidence", "windows", "attack_income", "reference"}
            & p.keys()
        )
        assert set(p["practice"]) == {"schema", "case_id", "timeline", "options", "situation"}
        assert p["actor"]["second"] == item["second"]
    with pytest.raises(ValueError):
        stream.observation(
            replace(
                stream.selection(301, 610),
                player=replace(stream.selection(301, 610).player, hero_id=3),
            )
        )


@pytest.mark.parametrize("match", MATCHES)
def test_world_balances_entities_payments_death_and_step_lengths_before_scoring(match):
    w = world(match)
    points = [stream.observation(stream.selection(match, t)) for t in range(600, 900)]
    assert len({p.case_id for p in points}) == 300
    for a, b in pairwise(points):
        t = b.actor.second
        if b.actor.position and a.actor.position:
            assert dist(a.actor.position, b.actor.position) <= 300
        if a.actor.status == "dead" and b.actor.position:
            assert t == w.respawn and b.actor.position == HOME
        if t != w.respawn:
            assert dist(w.position(t - 1), w.position(t)) <= 300
    last = {}
    hp, hits = 1000, 52
    paid = set()
    balances = {}
    for p in points:
        t = p.actor.second
        if t == w.respawn:
            hp = 1000
        if t in w.blackout:
            assert p.actor.position is p.actor.entity is None and not p.units and not p.unit_feed
            assert not any(row.second == t for row in w.ledger)
            continue
        if hp:
            assert (p.actor.health, p.actor.last_hits) == (hp, hits)
        else:
            assert p.actor.status == "dead"
        assert all((s.second, s.position) == last[s.target] for s in p.last_seen)
        by_index = {u.target.entity[0]: u for u in p.units}
        for u in p.units:
            target = u.target
            if target in last:
                then, old = last[target]
                assert dist(old, u.position) <= 300 * (t - then)
            assert balances.setdefault(target, u.health) == u.health > 0
            last[target] = (t, u.position)
        events = [e for e in w.ledger if e.second == t]
        lethal = {}
        for e in events:
            victim = by_index.get(e.target)
            assert 0 < e.tick < 30 and 0 <= e.receipt and 0 <= e.confirmation
            if e.kind in ("release", "cancel", "impact"):
                assert balances[victim.target] > 0
                location = p.actor.position if e.source == SELF else by_index[e.source].position
                assert dist(location, victim.position) <= 650
            if e.kind == "impact":
                if e.source == SELF:
                    assert any(
                        r.kind == "release" and r.target == e.target and r.tick < e.tick
                        for r in events
                    )
                balances[victim.target] -= e.amount
                assert balances[victim.target] >= 0
                if balances[victim.target] == 0:
                    lethal[victim.target] = e.source
            if e.kind == "payment":
                assert lethal.pop(victim.target) == e.source and victim.target not in paid
                paid.add(victim.target)
                hits += e.source == SELF
            if e.kind == "hurt":
                assert victim.target.kind == "hero" and victim.target.team == 3
                assert dist(victim.position, p.actor.position) <= 650
                hp -= e.amount
                assert hp >= 0
            if e.kind == "death":
                assert hp == 0 and w.respawn > t
            if e.kind in ("empty", "clear"):
                area = next(c for c in (CAMP, SECOND) if c.site == e.site)
                assert dist(p.actor.position, area.center) <= area.radius
                assert not any(
                    u.target.kind == "neutral" and dist(u.position, area.center) <= area.radius
                    for u in p.units
                )
        assert not lethal
    assert Counter(r.target for r in w.ledger if r.kind == "payment").most_common(1)[0][1] == 1


@pytest.mark.parametrize("match", MATCHES)
def test_each_subwindow_agrees_with_the_next_including_delays_and_cutoffs(match):
    last = None
    for t in range(600, 900):
        s = stream.selection(match, t)
        case = DecisionCase(stream.observation(s), stream.activity(s), stream.results(s))
        if last is not None:
            for a, b in ((last.action, case.action), (last.results, case.results)):
                assert a.trace.frames[1:] == b.trace.frames[: len(a.trace.frames) - 1]
                assert [e for e in a.trace.signals if e.occurred.second >= t] == [
                    e for e in b.trace.signals if e.known.tick <= a.trace.frames[-1].actor.tick
                ]
        last = case
    assert len(last.action.trace.frames) == 1 and not last.results.trace.complete_channels


def _compare_with_map_and_ledger(case, projections):
    """Independent oracle for the fixed practice map. No trip detector or event replay."""
    p, a, o = projections
    timing = o["practice"]["facts"]["camp_timing"]
    events = {e["event_id"]: e for e in (*a["events"], *o["events"])}
    target = case.point.camp
    assert timing["site"] == p["camp"]["site"] == target.site
    # In these three scripts consecutive located samples move at most 300 units.
    # Do not continue searching the map beyond the first missing position or death.
    frames = case.action.trace.frames
    path = list(
        takewhile(
            lambda s: s.position is not None and s.entity == case.point.actor.entity,
            (frame.actor for frame in frames),
        )
    )

    def inside(i, camp):
        return dist(path[i].position, camp.center) <= camp.radius

    first = next((i for i in range(len(path)) if inside(i, target)), None)
    if first is None:
        assert timing["status"] == ("interrupted" if len(path) < len(frames) else "unobserved")
        assert all(timing[k] is None for k in ("trip", "visit", "entry", "clear", "back"))
        return
    assert timing["status"] == ("entered" if first else "inside")
    entry = events[timing["entry"]]
    assert (entry["site"], entry["end"]["tick"]) == (target.site, path[first].tick)
    end = next((i for i in range(first, len(path)) if not inside(i, target)), len(path))
    # All ledger entries happen strictly after the position tick within their second.
    clears = [
        row
        for row in world(case.point.actor.player.match_id).ledger
        if row.kind == "clear"
        and row.site == target.site
        and path[first].second <= row.second <= path[end - 1].second
        and row.second + row.receipt + row.confirmation < frames[-1].actor.second
    ]
    if not clears:
        assert timing["clear"] is timing["back"] is None
        return
    (row,) = clears
    clear = events[timing["clear"]]
    known = row.second + row.receipt + row.confirmation
    assert (clear["site"], clear["end"]["second"], clear["known"]["second"]) == (
        row.site,
        row.second,
        known,
    )
    for field, second in (("end", row.second), ("known", known)):
        assert clear[field]["tick"] == frames[second - p["actor"]["second"]].actor.tick + row.tick
    # A return needs an observed departure and no intervening visit, even at the same site.
    lane = [i for i, s in enumerate(path) if dist(s.position, LANE) <= 500]
    back = next((i for i in lane if i >= end), None)
    if (
        not lane
        or lane[0] >= first
        or back is None
        or path[back].second <= known
        or any(inside(i, c) for i in range(end, back) for c in (CAMP, SECOND))
    ):
        assert timing["back"] is None
    else:
        assert events[timing["back"]]["end"]["tick"] == path[back].tick


def test_all_projections_validate_in_javascript(tmp_path, monkeypatch):
    if not shutil.which("node"):
        pytest.skip("JS consumer requires Node.js")
    book = PracticeBook(stream)
    dest = tmp_path / "stream.jsonl"
    with dest.open("w", encoding="utf8") as output:

        def write(value):
            output.write(json.dumps(value, separators=(",", ":")) + "\n")

        write(
            dict(
                catalog=book.catalog(),
                library=dict(
                    guide=guide(),
                    topics=book.topics(),
                    archives=dict(viewer="disabled", maps="disabled"),
                ),
            )
        )
        for status, joined in CONTEST_CASES.items():
            s, case = contest_case(status)
            write(dict(probe=status, joined=joined, layers=book._witnesses(s, case)))
        for offset in (0, 1):
            s, case = contest_at_cutoff(offset)
            write(
                dict(probe=f"cutoff-{offset}", joined=offset == 0, layers=book._witnesses(s, case))
            )
        for s in book._schedule:
            case = DecisionCase(stream.observation(s), stream.activity(s), stream.results(s))
            projections = book._witnesses(s, case)
            _compare_with_map_and_ledger(case, projections)
            write(projections)
    with dest.open("rb") as payload:
        subprocess.run(
            ["node", Path(__file__).with_name("decision_stream_contract.cjs")],
            stdin=payload,
            check=True,
            timeout=35,
        )
    if port := os.environ.get("DECISION_TEST_CDP_PORT"):
        from test_decision_center_service import cli, isolate, running_service

        isolate(monkeypatch)
        server = cli.make_center_server(0)
        script = Path(__file__).with_name("decision_links_browser.cjs")
        with running_service(server), dest.open("rb") as payload:
            subprocess.run(
                ["node", script, str(server.server_port), port],
                stdin=payload,
                check=True,
                timeout=180,
            )


def evidence(match, t):
    _, a, o = layers(match, t)
    f = o["practice"]["facts"]
    log = {e["event_id"]: e for e in [*a["events"], *o["events"]]}
    return a, o, f, log


def test_timing_and_eligibility_for_regular_and_late_wave_are_independent():
    a, o, f, log = evidence(301, 613)
    assert [r["second"] for r in a["positions"]] == list(range(613, 644))
    assert o["practice"]["cues"] == ["clear_and_catch"]
    trip = f["trips"][0]
    assert [log[k]["end"]["second"] for k in trip["catch"]] == [616, 617, 618, 621, 622, 626, 633]
    assert f["neutral_damage"] == 136 and f["next_wave"]["first"] == 630
    clear = log[trip["catch"][4]]
    assert [clear[k]["second"] for k in ["end", "received", "known"]] == [622, 623, 624]
    assert o["windows"][1]["amounts"]["neutral_gold"] == dict(complete=True, value=0)
    assert o["windows"][2]["amounts"]["neutral_gold"] == dict(complete=True, value=32)
    assert [e["source"] for e in a["events"] if e["kind"] == "leave_wave_area"] == ["lane"]
    assert any(e["kind"] == "attack_lane_creep" for e in a["events"])
    _, o, f, log = evidence(301, 673)
    assert o["practice"]["cues"] == ["late_wave"] and not f["next_wave"]["close"]
    assert [log[k]["end"]["second"] for k in f["trips"][0]["overlap"]] == [674, 675, 692]
    assert not f["trips"][0]["catch"]
    _, o, f, log = evidence(301, 704)
    assert any(e["kind"] == "camp_empty" for e in log.values())
    assert not f["neutral_damage"] and f["clear_confirmed"] is None


def test_ally_then_enemy_switch_cancel_and_return_are_three_visits():
    a, o, f, log = evidence(301, 734)
    (trip,) = f["trips"]
    assert [v["site"] for v in trip["visits"]] == [9, 10, 9]
    assert not trip["catch"]
    assert f["competition"] == [[412, 1], [414, 1]]
    assert [e["contributor"]["team"] for e in o["events"] if e["kind"] == "competing_damage"] == [
        2,
        3,
    ]
    assert [e["target"]["entity"][0] for e in a["events"] if e["kind"] == "attack_cancelled"] == [
        412,
        414,
    ]
    assert [e["target"]["entity"][0] for e in a["events"] if e["kind"] == "attack_neutral"] == [
        412,
        413,
        414,
    ]
    assert any(log[k]["kind"] == "damage_received" for k in trip["contact"])
    assert o["windows"][-1]["amounts"]["neutral_gold"] == dict(value=21, complete=True)
    assert not any(
        e["kind"] == "attack_neutral" and e["end"]["second"] == 746 for e in log.values()
    )


def test_delayed_receipt_is_not_a_second_visit_hit_and_a_gap_does_not_complete_it():
    a, o, f, log = evidence(301, 790)
    one, two = f["trips"]
    (paid,) = [e for e in log.values() if e["kind"] == "neutral_gold"]
    assert [paid[k]["second"] for k in ("end", "received", "known")] == [795, 800, 802]
    assert paid["event_id"] in one["visits"][0]["events"]
    assert [log[k]["kind"] for k in two["visits"][0]["events"]] == [
        "competing_damage",
        "camp_clear",
    ]
    assert not one["catch"] and not two["catch"] and "clear_and_catch" not in o["practice"]["cues"]
    assert all(
        o["windows"][i]["amounts"]["neutral_gold"] == dict(value=None, complete=False)
        for i in (0, 1)
    )
    _, o, f, log = evidence(302, 790)
    assert {"unknown_life", "entity_changed"} <= set(o["windows"][-1]["missing"])
    assert not any(t["catch"] for t in f["trips"])
    assert log[f["trips"][0]["stop"]]["kind"] == "position_lost"


def test_delayed_fatal_record_and_reappearance_are_not_a_path_between_areas():
    a, o, f, log = evidence(302, 707)
    short, _, later, long = o["windows"]
    assert short["death_event_observed"] is None and not short["death_log_complete"]
    assert later["first_confirmed_death"]["second"] == 710
    assert later["first_confirmed_at"]["second"] == 714
    assert long["death_evidence"] == "confirmed" and not long["continuous_positions"]
    assert f["fountain_after_death"] == 734 and not f["other_area"]
    (trip,) = f["trips"]
    assert trip["depart"] is f["camp_entered"] is None
    (visit,) = trip["visits"]
    assert log[visit["enter"]]["kind"] == "camp_at_start"
    assert any(log[k]["kind"] == "camp_clear" for k in visit["events"])
    assert log[trip["stop"]]["kind"] == "death"
    assert not trip["catch"] and not trip["overlap"]
    assert not [
        r for r in a["positions"] if 711 <= r["second"] <= 734 and r["connection"] == "continuous"
    ]
    assert stream.observation(stream.selection(302, 764)).actor.position == (0, -4300)
    assert not any(c == "withdraw" for c in o["practice"]["cues"])


def test_waiting_is_not_an_intent_label_and_compatible_actions_are_exposed_together():
    p, a, o = layers(301, 818)
    assert any(e["kind"] == "stationary" for e in a["events"])
    assert "intent" not in str(o) and "mistake" not in str(o)
    point, _, _ = layers(301, 613)
    assert all(x["resource_entities"] for x in point["candidate_actions"])
    options = {x["code"]: x for x in point["practice"]["options"]}
    assert len(options) == 13 and all(
        any(e["status"] == "met" for e in options[k]["needs"]) for k in ("push", "enter", "clear")
    )
    assert layers(303, 673)[2]["practice"]["cues"] == []


def contest_case(status="continuous"):
    s = stream.selection(301, 736)
    a, b = stream.activity(s).trace, stream.results(s).trace
    shot, rival = a.signals[0], b.signals[1]
    assert (shot.kind, shot.occurred.second, shot.target.entity) == ("attack", 738, (412, 1))
    assert (rival.kind, rival.occurred.second, rival.amount) == ("competing_damage", 739, 86)
    assert rival.target == shot.target and rival.contributor.team == s.player.observer_team
    frames = list(a.frames[:6])
    if status in ("missing_frame", "visibility_unknown"):
        orig = frames[2].actor
        clocks = (None, None) if status == "missing_frame" else (orig.tick, orig.net_tick)
        actor = stream.PlayerSample(s.player, 738, *clocks, status)
        frames[2] = stream.DecisionPoint(actor, (), None, camp=frames[0].camp, unit_feed=False)
    if status == "leave":
        # Walk out of the first circle without re-entering the lane.
        p = frames[2]
        frames[2] = replace(p, actor=replace(p.actor, position=(-690, -3660)))
    if status == "serial":
        for i in range(2, len(frames)):
            p = frames[i]
            frames[i] = replace(p, actor=replace(p.actor, entity=(100, 8)))
        rival = replace(rival, entity=(100, 8))
    if status == "new_target":
        target = replace(rival.target, entity=(412, 2))
        for i in range(2, len(frames)):
            p = frames[i]
            frames[i] = replace(
                p,
                units=tuple(
                    replace(u, target=target) if u.target == shot.target else u for u in p.units
                ),
            )
        rival = replace(rival, target=target)
    if status == "other":
        rival = replace(
            rival, target=next(u.target for u in frames[3].units if u.target.entity == (413, 1))
        )
    t = stream._clock(737, 3)
    if status in ("same", "reverse_same", "tie"):
        t = stream._clock(739, {"same": 1, "reverse_same": 18, "tie": 13}[status])
    if status == "reverse":
        t = stream._clock(739, 1)
        earlier = stream._clock(737, 4)
        rival = replace(rival, occurred=earlier, received=earlier, known=earlier)
    known = stream._clock(740, 8) if status in ("delayed", "leave_after") else t
    if status == "leave_after":
        p = frames[4]
        frames[4] = replace(p, actor=replace(p.actor, position=(-690, -3660)))
    shot = replace(
        shot,
        occurred=t,
        received=known,
        known=known,
        kind="attack_cancelled" if status == "cancel" else "attack",
    )
    context = dict(extra_camps=a.extra_camps, lane_center=a.lane_center)
    action = stream.Activity(stream.Trace(tuple(frames), (shot,), **context), span=30)
    result = stream.Results(stream.Trace(tuple(frames), (rival,), **context))
    return s, DecisionCase(frames[0], action, result)


def contest_at_cutoff(offset):
    s, case = contest_case()
    a, b = case.action.trace, case.results.trace
    action = replace(case.action, trace=replace(a, frames=a.frames[:4]))
    rival = replace(b.signals[0], occurred=stream._clock(739, offset))
    results = replace(case.results, trace=replace(b, signals=(rival,)))
    return s, replace(case, action=action, results=results)


CONTEST_CASES = {
    "continuous": True,
    "visibility_unknown": False,
    "missing_frame": False,
    "same": True,
    "reverse_same": True,
    "tie": True,
    "reverse": True,
    "delayed": True,
    "leave": False,
    "leave_after": True,
    "serial": False,
    "cancel": False,
    "other": False,
    "new_target": False,
}


@pytest.mark.parametrize("status", CONTEST_CASES)
def test_contest_cannot_join_independent_hits_across_gaps(status):
    s, case = contest_case(status)
    _, a, o = PracticeBook(stream)._witnesses(s, case)
    kind = "attack_cancelled" if status == "cancel" else "attack_neutral"
    assert any(e["kind"] == kind for e in a["events"])
    assert any(e["kind"] == "competing_damage" and e["amount"] == 86 for e in o["events"])
    facts = o["practice"]["facts"]
    assert ("contest" in o["practice"]["cues"]) == CONTEST_CASES[status]
    assert bool(facts["contest_shots"]) == CONTEST_CASES[status]
    pairs = facts["contest_pairs"]
    if status in ("other", "cancel", "new_target"):
        assert pairs == []
    else:
        assert len(pairs) == 1 and pairs[0]["joined"] is CONTEST_CASES[status]
        assert pairs[0]["shot"] == next(e["event_id"] for e in a["events"] if e["kind"] == kind)
        assert pairs[0]["rival"] == next(
            e["event_id"] for e in o["events"] if e["kind"] == "competing_damage"
        )
        if CONTEST_CASES[status]:
            assert pairs[0]["boundary"] is None
        else:
            boundary = next(e for e in a["events"] if e["event_id"] == pairs[0]["boundary"])
            expected = {"serial": "entity_changed", "leave": "leave_camp_area"}
            assert boundary["kind"] == expected.get(status, "position_lost")
            assert boundary["end"]["second"] == 738


@pytest.mark.parametrize("t", range(745, 750))
def test_second_stop_is_the_observation_target_even_if_the_first_camp_clears(t):
    p, a, o = layers(301, t)
    f = o["practice"]["facts"]
    log = {e["event_id"]: e for e in (*a["events"], *o["events"])}
    first, second = f["trips"][0]["visits"]
    assert (first["site"], second["site"]) == (10, 9)
    assert log[first["enter"]]["kind"] == "camp_at_start"
    clear = next(log[k] for k in first["events"] if log[k]["kind"] == "camp_clear")
    assert clear["known"]["second"] == 749
    timing = f["camp_timing"]
    assert timing == dict(
        site=9, status="entered", trip=1, visit=2, entry=second["enter"], clear=None, back=None
    )
    assert log[timing["entry"]]["end"]["second"] == 751
    assert p["camp"]["site"] == 9
    if t == 746:
        assert [
            r["walk_seconds"] for r in p["practice"]["options"] if r["code"] in ("enter", "clear")
        ] == [1.1, 1.1]


def test_timing_is_left_censored_in_camp_and_never_chooses_a_later_clear():
    for t, status in [(751, "inside"), (790, "entered"), (899, "unobserved"), (861, "interrupted")]:
        _, _, f, _ = evidence(301, t)
        timing = f["camp_timing"]
        assert timing["status"] == status
        assert timing["back"] is timing["clear"] is None
    _, _, f, log = evidence(301, 734)
    timing = f["camp_timing"]
    assert (timing["trip"], timing["visit"]) == (1, 1)
    assert log[timing["clear"]]["site"] == 9 and timing["back"] is None
    _, _, f, log = evidence(301, 613)
    timing = f["camp_timing"]
    assert [log[timing["clear"]][k]["second"] for k in ("end", "received", "known")] == [
        622,
        623,
        624,
    ]
    assert log[timing["back"]]["end"]["second"] == 626
