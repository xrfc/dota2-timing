"""One observer's practice timeline, its preconditions, and deliberately missing sources."""

import json
from collections import defaultdict
from dataclasses import replace

import pytest
from test_decision_service import request, ticket

from dota_items.contracts.decision_context import CENTER
from dota_items.contracts.decision_trace import DecisionCase
from dota_items.data.decision_case import action_view, outcome_view
from dota_items.data.decision_options import OPTIONS, guide, options
from dota_items.data.decision_review import review_facts
from dota_items.storage import json_bytes
from dota_items.workflow import decision_practice as practice
from dota_items.workflow.decision_center import PracticeBook

SCHEDULE = {s.second: s for s in practice.schedule()}


def projected(t):
    s = SCHEDULE[t]
    case = DecisionCase(practice.observation(s), practice.activity(s), practice.results(s))
    return layers(case)


def layers(case):
    p = case.point
    act = action_view(DecisionCase(p, case.action))
    out = outcome_view(case)
    facts = review_facts(case, practice.situation(p), act, out)
    return p, act, out, facts


def test_schedule_and_topic_navigation_only_refer_to_prearranged_situations():
    assignments = practice.topics()
    assert {str(s.player.match_id) for s in SCHEDULE.values()} == assignments.keys()
    for match, items in assignments.items():
        assert set(items) == {"opening", "wave", "support", "objective"}
        for name, ref in items.items():
            s = next(s for s in SCHEDULE.values() if s.selection_id == ref)
            assert str(s.player.match_id) == match
            point = practice.observation(s)
            if name == "objective":
                assert practice.situation(point).objective_eta is not None
            elif name == "support":
                assert any(
                    u.target.kind == "hero" and u.target.team == s.player.observer_team
                    for u in point.units
                )
            else:
                assert point.wave and point.focus
    assert len(SCHEDULE) == 13 and len({s.player for s in SCHEDULE.values()}) == 2


def test_cross_case_registers_keep_clocks_inventory_site_and_sighting_identities():
    for player in {s.player for s in SCHEDULE.values()}:
        samples, towers, camps = {}, set(), defaultdict(set)
        for s in sorted(
            (s for s in SCHEDULE.values() if s.player == player), key=lambda s: s.second
        ):
            first = practice.observation(s)
            context = practice.situation(first)
            if context.tower is not None:
                towers.add(context.tower)
            camps[first.camp.site].add(first.camp)
            for seen in first.last_seen:
                assert seen.second < s.second and seen.tick < first.actor.tick
                if seen.second in samples:
                    source = samples[seen.second]
                    assert (source.actor.tick, source.actor.net_tick) == (seen.tick, seen.net_tick)
                    assert any(
                        u.target == seen.target and u.position == seen.position
                        for u in source.units
                    )
                assert not any(
                    seen.second < t < s.second and any(u.target == seen.target for u in frame.units)
                    for t, frame in samples.items()
                )
            result = practice.results(s)
            frames = result.trace.frames if result else (first,)
            assert frames[0] == first
            for frame in frames:
                assert frame.actor.second not in samples and frame.actor.player == player
                samples[frame.actor.second] = frame
        assert len(towers) == 1
        assert all(len(areas) == 1 for areas in camps.values())
        hits = [f.actor.last_hits for f in samples.values() if f.actor.last_hits is not None]
        assert hits == sorted(hits)
        assert max(samples) < 900 and min(samples) >= 600


@pytest.mark.parametrize("selection", practice.schedule(), ids=lambda s: str(s.second))
def test_each_step_uses_only_the_requested_reader(monkeypatch, selection):
    calls = []

    def track(reader):
        def call(current):
            assert current == selection
            calls.append(reader.__name__)
            return reader(current)

        return call

    for name in ("observation", "activity", "results"):
        monkeypatch.setattr(practice, name, track(getattr(practice, name)))
    book = PracticeBook()
    n = next(
        r["number"] for r in book.catalog()["items"] if r["selection_id"] == selection.selection_id
    )
    req = request(book, n=n)
    assert not calls
    before, token = book.reveal("observation", req)
    assert calls == ["observation"]
    assert before["practice"]["schema"] == CENTER
    assert before["actor"]["player"]["player_slot"] == selection.player.player_slot
    assert before["actor"]["tick"] == 30 * selection.second + 1
    assert before["role"] == "unknown"
    assert before["practice"]["situation"]["role"] == (
        "assigned_carry" if selection.player.match_id == 201 else "no_assignment"
    )
    assert set(before["practice"]) == {"schema", "case_id", "situation", "options"}
    payload = json.dumps(before)
    for field in (
        "death",
        "practice_key",
        "cues",
        "order",
        "episodes",
        "windows",
        "outcome",
        "answer",
        "recommendation",
    ):
        assert '"' + field + '"' not in payload
    act, token = book.reveal("action", ticket(before, token, req))
    assert "activity" in calls and "results" not in calls
    assert "practice" not in act and "windows" not in act and "attack_income" not in act
    assert not any({"health", "mana", "last_hits", "status"} & r.keys() for r in act["positions"])
    out, last = book.reveal("outcome", ticket(before, token, req))
    assert calls.count("results") == 1 and last is None
    assert (
        out["case_id"] == before["case_id"] == act["case_id"] == out["practice"]["facts"]["case_id"]
    )
    assert out["unchosen_outcome"] == "unknown"
    assert [w["span"] for w in out["windows"]] == [6, 8, 20, 30]
    assert out["practice"]["facts"]["exit_safe"] is None
    assert all(
        e["known"]["tick"] is None or e["known"]["tick"] >= e["end"]["tick"] for e in out["events"]
    )


def test_backstage_sources_cannot_change_observation_action_or_bookmarks(monkeypatch):
    def observe(outcomes):
        book = PracticeBook()
        monkeypatch.setattr(book, "_read_results", outcomes)
        req = request(book, n=7)
        pre, token = book.reveal("observation", req)
        a, token = book.reveal("action", ticket(pre, token, req))
        end, _ = book.reveal("outcome", ticket(pre, token, req))
        return json_bytes((book.catalog(), book.topics(), pre, a)), end

    original, full = observe(practice.results)
    altered, missing = observe(lambda _: None)
    assert altered == original
    assert full["attack_income"]["windows"][-1]["confirmed_gold"] == 18
    assert not missing["source_present"] and "attack_income" not in missing


def test_post_game_readers_open_only_the_requested_match():
    book = PracticeBook()
    seen = []

    def read(s):
        seen.append(s.second)
        assert s.player.match_id == 202
        return practice.results(s)

    book._read_results = read
    book.retrospective(
        dict(selection_id=SCHEDULE[687].selection_id, purpose="post_game_highlights")
    )
    assert seen == [615, 687, 759, 831]
    with pytest.raises(ValueError):
        practice.observation(replace(SCHEDULE[610], player=SCHEDULE[615].player))
    first = practice.observation(SCHEDULE[610])
    changed = replace(first.actor, player=replace(first.actor.player, source_identity="c" * 64))
    with pytest.raises(ValueError):
        practice.situation(replace(first, actor=changed))


@pytest.mark.parametrize(
    "bad",
    [
        {"case_id": "x"},
        {"case_id": "b" * 64},
        {"recorded_second": 611},
        {"recorded_second": 900},
        {"role": "richer_than_support"},
        {"retreat": (False, 1)},
        {"tower": (1, float("nan"))},
        {"flank": [0, 1]},
        {"camp_seen": 612},
        {"camp_seen": 610},
        {"support_departed": 619},
        {"speed": False},
        {"speed": 0},
        {"speed": float("inf")},
        {"objective_eta": -1},
        {"next_wave_eta": 2**53},
        {"refresh_eta": 1.5},
        {"escape_slot": 3},
        {"items": ((0, "wand"), (0, "boots"))},
        {"items": ((1, "boots"),)},
        {"items": ((0, "boots"), (2, "ward"), (3, "band"))},
    ],
)
def test_context_cannot_invent_a_second_source_time_or_slot(bad):
    point = practice.observation(SCHEDULE[610])
    with pytest.raises(ValueError):
        options(point, replace(practice.situation(point), **bad))


def test_real_zero_unmet_and_unknown_do_not_collapse():
    def plans(t):
        point = practice.observation(SCHEDULE[t])
        info = options(point, practice.situation(point))
        assert len(info["options"]) == len(OPTIONS) == 13
        assert [row["code"] for row in guide()] == list(OPTIONS)
        for row in info["options"]:
            assert all(row[k] for k in ("needs", "timing", "benefit", "risk", "cost", "reconsider"))
        return {o["code"]: {n["code"]: n["status"] for n in o["needs"]} for o in info["options"]}

    assert plans(610)["retreat"]["escape"] == "unmet"
    assert plans(715)["retreat"]["escape"] == "met"
    assert plans(890)["retreat"]["escape"] == "unknown"
    assert plans(645)["last_hit"]["attack"] == "unmet"
    assert plans(759)["last_hit"]["wave"] == "unknown"
    assert plans(680)["enter"]["camp"] == "unknown"
    assert plans(820)["objective"]["objective"] == "met"
    assert plans(715)["clear"] == dict(
        camp="met", route="unknown", attack="met", camp_clear="unknown", exit="unknown"
    )
    point = practice.observation(SCHEDULE[715])
    point = replace(point, actor=replace(point.actor, position=point.camp.center))
    setup = practice.situation(point)
    card = next(o for o in options(point, setup)["options"] if o["code"] == "enter")
    assert card["walk_seconds"] == 0
    assert {n["code"]: n["status"] for n in card["needs"]}["route"] == "met"
    with pytest.raises(ValueError):
        replace(setup, camp_seen=None).bind(point)


def test_two_visible_waves_same_clock_or_geometry_do_not_imply_a_catch():
    p, a, o, review = projected(715)
    assert review["clear_confirmed"] == 722 and review["return_after_clear"] == 725
    assert review["next_wave"] == dict(
        first=727, last=728, observations=2, close=True, credited=True, targets=[[361, 715]]
    )
    assert [w["amounts"]["lane_gold"]["value"] for w in o["windows"]] == [0, 0, 41, 41]
    assert [w["amounts"]["neutral_gold"]["value"] for w in o["windows"]] == [32] * 4
    assert o["windows"][-1]["last_hit_delta"] == 2
    assert a["positions"][-1]["second"] == 727 < o["samples"][-1]["second"]
    assert {e["kind"] for e in a["events"]} >= {
        "leave_wave_area",
        "return_to_wave",
        "attack_neutral",
    }
    _, _, o, late = projected(785)
    assert late["clear_confirmed"] == 794 and late["return_after_clear"] is None
    assert late["next_wave"] == dict(
        first=791, last=796, observations=6, close=False, credited=False, targets=[[361, 785]]
    )
    assert o["windows"][2]["amounts"]["lane_gold"] == dict(value=0, complete=True)
    assert projected(831)[-1]["other_area"] == 836
    assert projected(831)[-1]["next_wave"] is None
    assert projected(680)[-1]["attack_observed"] is None
    assert projected(645)[-1]["next_wave"] is None
    assert practice.situation(p).next_wave_eta == 12


@pytest.mark.parametrize("mode", ["lost_target", "jump", "new_serial", "unknown_position"])
def test_uncertain_samples_cannot_prove_whole_passage_distance(mode):
    s = SCHEDULE[785]
    results = practice.results(s)
    frames = list(results.trace.frames)
    f = frames[10]
    if mode == "lost_target":
        updated = replace(f, wave=(), focus=None)
    else:
        changes = {
            "jump": dict(position=(5000, -4300)),
            "new_serial": dict(entity=(100, 8)),
            "unknown_position": dict(position=None, status="position_unknown"),
        }
        updated = replace(f, actor=replace(f.actor, **changes[mode]), focus=None)
    frames[10] = updated
    altered = replace(results, trace=replace(results.trace, frames=tuple(frames)))
    _, _, _, facts = layers(DecisionCase(frames[0], None, altered))
    assert facts["next_wave"]["close"] is None


def test_fountain_requires_the_same_entity_respawn_at_that_location():
    s = SCHEDULE[855]
    p, _, o, facts = projected(855)
    assert facts["fountain_after_death"] == 881 and facts["other_area"] is None
    assert o["samples"][26]["connection"] == "gap" and o["samples"][26]["displacement"] is None
    assert o["windows"][-1]["life_end"] == "alive"
    assert o["windows"][-1]["first_confirmed_death"]["second"] == 860
    result = practice.results(s)
    frames = result.trace.frames
    earlier = replace(frames[26], actor=replace(frames[26].actor, position=p.actor.position))
    alternate = (*frames[:26], earlier, *frames[27:])
    result = replace(result, trace=replace(result.trace, frames=alternate))
    # A later jump into the region cannot be assigned to that respawn.
    assert layers(DecisionCase(p, None, result))[-1]["fountain_after_death"] is None


def test_truncation_and_reappearance_do_not_imply_teleport_or_credit():
    _, a, o, f = projected(890)
    assert {"jump", "gap", "entity_changed"} <= {r["connection"] for r in a["positions"]}
    assert all(r["displacement"] is None for r in a["positions"] if r["connection"] != "continuous")
    assert o["samples"][-1]["second"] == 899 and a["positions"][-1]["second"] == 899
    assert "outside_transition" in o["windows"][2]["missing"]
    assert o["windows"][-1]["amounts"]["neutral_gold"] == dict(value=None, complete=False)
    assert f["other_area"] is f["return_after_clear"] is f["fountain_after_death"] is None
    assert b"teleport" not in json_bytes((a, o, f))
    _, a, o, _ = projected(820)
    assert a["positions"][-1]["second"] == 826 < o["samples"][-1]["second"]
    assert o["windows"][-1]["amounts"]["neutral_gold"] == dict(value=0, complete=True)
    _, a, o, _ = projected(687)
    assert a["positions"][-1]["second"] == 699 > o["samples"][-1]["second"]
    assert "truncated" in o["windows"][-1]["missing"]


def test_separate_target_receipt_does_not_prove_a_shot_or_fill_a_category():
    p, _, o, facts = projected(750)
    assert p.camp.site == 10
    assert facts["competition"] == [[411, 5]] and facts["neutral_damage"] == 89
    first, second = o["attack_income"]["targets"]
    assert first["balance"] == "other_player" and first["gold"] is None
    assert second["gold"] == 18 and second["credited_sequence"] is None
    assert o["attack_income"]["windows"][-1]["confirmed_gold"] == 18
    assert o["windows"][-1]["amounts"]["neutral_gold"] == dict(value=None, complete=False)


def test_retrospective_evidence_must_be_for_this_case_and_layer():
    s = SCHEDULE[610]
    case = DecisionCase(practice.observation(s), practice.activity(s), practice.results(s))
    _, a, o, _ = layers(case)
    _, b, r, _ = projected(855)
    context = practice.situation(case.point)
    for act, out in ((b, o), (a, r), (o, a), (a, dict(o, source_present=False))):
        with pytest.raises(ValueError):
            review_facts(case, context, act, out)
