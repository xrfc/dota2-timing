"""Synthetic geometry deliberately allows the same motion under different intentions."""

from dataclasses import replace
from itertools import product

import pytest

from dota_items.contracts.decision_case import Camp, DecisionPoint, Target, VisibleUnit
from dota_items.contracts.decision_trace import HORIZONS, Activity, Moment, Results, Signal, Trace
from dota_items.contracts.transition_player import PlayerSample
from dota_items.data.decision_events import activity_events, episodes, outcome_events
from dota_items.data.decision_windows import motion_step, player_window, window_summary
from dota_items.workflow.decision_demo import schedule

PLAYER = schedule()[0].player
CREEP = Target((300, 1), 3, "lane")
NEUTRAL = Target((400, 7), 4, "neutral")
ENEMY = Target((72, 6), 3, "hero")
ALLY = Target((73, 6), 2, "hero")
CAMP = Camp(9, (1000, 0), 125)


def point(
    i,
    x=0,
    *,
    wave=0,
    neutral=None,
    enemy=None,
    ally=None,
    serial=7,
    start=600,
    life="located",
    hits=18,
    hp=520,
):
    t = start + i
    tick, net = t * 30 + 1, t * 30 + 201
    if life == "missing_frame":
        return DecisionPoint(
            PlayerSample(PLAYER, t, None, None, life), (), None, camp=CAMP, unit_feed=False
        )
    living = life in ("located", "position_unknown")
    actor = PlayerSample(
        PLAYER,
        t,
        tick,
        net,
        life,
        (101, serial),
        (x, 0) if life == "located" else None,
        hp if living else None,
        110 if living else None,
        hits if living else None,
    )
    units = tuple(
        VisibleUnit(target, (distance, 0), 150)
        for target, distance in ((ENEMY, enemy), (ALLY, ally), (CREEP, wave), (NEUTRAL, neutral))
        if distance is not None
    )
    return DecisionPoint(
        actor,
        units,
        CREEP if wave is not None and actor.position else None,
        (CREEP,) if wave is not None else (),
        CAMP,
    )


def signal(frames, i, kind, target=None, *, amount=None, known=None, ordinal=0, site=None):
    sample = frames[i].actor
    return Signal(
        sample.player,
        sample.entity,
        Moment.at(sample),
        Moment.at(frames[i if known is None else known].actor),
        ordinal,
        kind,
        target,
        amount,
        site,
    )


def path(*positions, **options):
    return tuple(point(i, x, **options) for i, x in enumerate(positions))


def types(events):
    return [e["kind"] for e in events]


def phases(events):
    return [e["phase"] for e in episodes(events)]


def test_01_lane_attack_and_income_are_separate_sources():
    frames = tuple(point(i, hits=18 + (i >= 2)) for i in range(7))
    trace = Trace(
        frames,
        (signal(frames, 1, "attack", CREEP), signal(frames, 2, "lane_gold", CREEP, amount=45)),
    )
    assert "attack_lane_creep" in types(activity_events(trace))
    assert "lane_gold" not in types(activity_events(trace))
    assert "lane_gold" in types(outcome_events(trace))
    summary = window_summary(trace, 6)
    assert summary["last_hit_delta"] == 1
    assert summary["amounts"]["lane_gold"] == dict(value=45, complete=False)


def test_02_leaving_the_wave_then_entering_a_camp():
    frames = path(0, 300, 600, 900, 1000)
    events = activity_events(Trace(frames))
    names = types(events)
    assert names.index("leave_wave_area") < names.index("enter_camp_area")
    assert "inside_camp" in phases(events)
    assert "neutral_attack" not in phases(events)
    assert all(e["event_id"] and e["source"] and e["entity"] for e in events)
    assert len({e["event_id"] for e in events}) == len(events)


def test_03_approach_then_return_does_not_establish_entry_or_clear():
    events = activity_events(Trace(path(0, 300, 620, 800, 420, 0)))
    assert "approach_camp" in types(events) and "return_to_wave" in types(events)
    assert "enter_camp_area" not in types(events)
    assert "return_after_clear" not in phases(events)


def test_04_crossing_without_an_attack():
    frames = path(0, 450, 900, 1200, 1450, neutral=990)
    events = activity_events(Trace(frames))
    assert {"enter_camp_area", "leave_camp_area", "neutral_observed"} <= set(types(events))
    assert "attack_neutral" not in types(events)
    assert not outcome_events(Trace(frames))


@pytest.mark.parametrize("scene", ["05_flee_toward_trees", "06_help_ally_in_jungle"])
def test_contact_and_motion_are_visible_but_motive_is_not(scene):
    kwargs = "enemy" if scene.startswith("05") else "ally"
    frames = tuple(
        point(i, x, **{kwargs: 1400 - i * 150}) for i, x in enumerate((0, 300, 600, 900))
    )
    events = activity_events(Trace(frames))
    assert kwargs + "_approaching" in types(events)
    assert "toward_camp" in phases(events)
    assert not {"support", "retreat", "combat_contact", "neutral_attack"} & set(phases(events))


def test_07_a_pause_cannot_establish_why_the_player_is_waiting():
    events = activity_events(Trace(path(0, 0, 0, 0, wave=None)))
    assert phases(events) == ["stationary"]
    assert not {"attack_lane_creep", "attack_neutral", "wait_for_wave"} & set(types(events))


def test_08_the_cohort_can_move_away_from_a_stationary_player():
    frames = tuple(point(i, wave=i * 300) for i in range(4))
    events = activity_events(Trace(frames))
    change = next(e["change"] for e in events if e["kind"] == "wave_moved_out")
    assert change == {"player": 0, "reference": 300}
    assert not {"leave_wave_area", "move_away_from_wave"} & set(types(events))
    missing = frames[:2] + (point(2, x=800, wave=None), point(3, x=300))
    events = activity_events(Trace(missing))
    assert "wave_no_longer_observable" in types(events)
    assert "return_to_wave" not in types(events)


def test_09_death_in_motion_and_later_respawn_are_not_displacement():
    frames = tuple(
        point(i, x=140 * i, life=life)
        for i, life in enumerate(
            ["located", "located", "dying", "dead", "dead", "located", "located"]
        )
    )
    observed = Trace(frames, (signal(frames, 2, "death", known=3),))
    after = outcome_events(observed)
    assert {"dying_observed", "dead_observed", "death", "respawn_observed"} <= set(types(after))
    assert "death" not in types(activity_events(observed))
    assert "death" not in types(outcome_events(Trace(frames)))
    summary = window_summary(observed, 6)
    assert summary["life_start"] == summary["life_end"] == "alive"
    assert summary["death_event_observed"] is True
    assert summary["first_confirmed_death"]["second"] == 602
    assert summary["first_confirmed_at"]["second"] == 603
    assert summary["observation_complete"] and not summary["continuous_positions"]
    assert motion_step(frames[4].actor, frames[5].actor) == ("gap", None)
    assert window_summary(Trace(frames), 6)["death_event_observed"] is None


def test_10_jump_and_exact_boundary_are_distinct_without_claiming_teleport():
    frames = path(0, 700, 1401)
    assert motion_step(frames[0].actor, frames[1].actor) == ("continuous", (700, 0))
    jump = next(e for e in activity_events(Trace(frames)) if e["kind"] == "displacement_jump")
    assert jump["missing_reason"] == "cause_unknown"
    assert "approach_camp" not in types(activity_events(Trace(frames)))


@pytest.mark.parametrize("missing", ["position_unknown", "missing_frame", "health_unconfirmed"])
def test_11_reappearance_after_a_gap_does_not_restore_prior_motion(missing):
    frames = (point(0), point(1, 600), point(2, life=missing), point(3), point(4))
    events = activity_events(Trace(frames))
    assert "position_lost" in types(events) and types(events).count("position_available") == 2
    assert "return_to_wave" not in types(events)
    assert motion_step(frames[1].actor, frames[2].actor) == ("gap", None)
    assert motion_step(frames[2].actor, frames[3].actor) == ("gap", None)


def test_12_same_index_with_changed_serial_cannot_join_samples_or_credit():
    frames = tuple(
        point(i, 100 * i, serial=7 if i < 2 else 8, hits=18 + (i >= 2)) for i in range(7)
    )
    assert motion_step(frames[1].actor, frames[2].actor) == ("entity_changed", None)
    events = activity_events(Trace(frames))
    assert "entity_changed" in types(events)
    summary = window_summary(Trace(frames), 6)
    assert summary["last_hit_delta"] is None and "entity_changed" in summary["missing"]
    with pytest.raises(ValueError):
        Trace(frames, (replace(signal(frames, 3, "attack", CREEP), entity=(101, 7)),))


def test_13_unseen_neutrals_do_not_prove_an_empty_or_cleared_camp():
    frames = path(0, 400, 800, 1000)
    assert "neutral_observed" not in types(activity_events(Trace(frames)))
    assert not outcome_events(Trace(frames))
    with pytest.raises(ValueError):
        Trace(frames, (signal(frames, 3, "attack", NEUTRAL),))


def test_14_neutral_contact_does_not_imply_gold_and_credit_does_not_prove_a_clear():
    frames = path(0, 400, 800, 1000, 1000, 705, 460, neutral=970)
    attack = signal(frames, 3, "attack", NEUTRAL)
    activity = Trace(frames, (attack,))
    assert "neutral_attack" in phases(activity_events(activity))
    assert window_summary(activity, 6)["amounts"]["neutral_gold"]["value"] is None
    gain = signal(frames, 4, "neutral_gold", NEUTRAL, amount=20)
    clear = signal(frames, 4, "camp_clear", site=9, ordinal=1)
    assert "camp_clear" not in types(outcome_events(Trace(frames, (gain,))))
    facts = activity_events(activity) + outcome_events(Trace(frames, (gain, clear)))
    phases_after = episodes(sorted(facts, key=lambda e: e["known"]["tick"]))
    after = next(p for p in phases_after if p["phase"] == "return_after_clear")
    assert len(after["evidence"]) == 2


def test_15_same_second_multiple_events_keep_targets_and_native_clocks():
    frames = path(0, 100, 200, enemy=400)
    stamp = Moment.at(frames[1].actor)
    clock = replace(stamp, tick=stamp.tick + 1, net_tick=stamp.net_tick + 1)
    signals = (
        signal(frames, 1, "cast"),
        signal(frames, 1, "attack", ENEMY, ordinal=1),
        replace(
            signal(frames, 1, "damage_received", ENEMY, amount=22), occurred=clock, known=clock
        ),
        signal(frames, 2, "damage_dealt", ENEMY, amount=11),
    )
    trace = Trace(frames, signals)
    assert {"attack_hero", "cast", "enemy_visible"} <= set(types(activity_events(trace)))
    assert types(outcome_events(trace)) == ["damage_received", "damage_dealt"]
    assert "combat_contact" in phases(outcome_events(trace))
    assert outcome_events(trace)[0]["end"]["tick"] == clock.tick


def test_16_completed_event_survives_truncated_tail_and_is_never_backdated():
    trace = Trace(path(0, 200, 400))
    assert "approach_camp" not in types(activity_events(Trace(trace.frames[:2])))
    event = next(e for e in activity_events(trace) if e["kind"] == "approach_camp")
    assert event["known"]["second"] == 602 and event["start"]["second"] == 600
    assert event in activity_events(Trace(trace.frames + (point(3, life="missing_frame"),)))
    assert window_summary(trace, 6)["sample_count"] == 3
    assert "truncated" in window_summary(trace, 6)["missing"]


@pytest.mark.parametrize(("h", "start"), list(product(HORIZONS, [600, 853, 899])))
def test_independent_closed_window_edges(h, start):
    requested = []

    def read(second):
        assert start <= second < 900 and second <= start + h
        requested.append(second)
        return point(second - start, start=start).actor

    rows = player_window(read, PLAYER, start, h)
    assert len(rows) == len(requested) == min(h + 1, 900 - start)
    trace = Trace(tuple(point(i, start=start) for i in range(len(rows))))
    summary = window_summary(trace, h)
    assert summary["sample_count"] == len(rows)
    assert summary["end"] - summary["start"] == h
    assert summary["observation_complete"] is (start + h < 900)
    if start + h >= 900:
        assert "outside_transition" in summary["missing"]
        assert summary["life_end"] == "unknown"
        assert summary["last_hit_delta"] is None
    else:
        assert summary["last_hit_delta"] == 0


def test_death_incomplete_counters_and_a_decrease_do_not_make_spurious_zeroes():
    frames = tuple(
        point(i, hits=18 + (i >= 2), life="dead" if i == 8 else "located", hp=520 - i * 10)
        for i in range(9)
    )
    trace = Trace(frames)
    end = window_summary(trace, 8)
    assert end["last_hit_delta"] is None and end["last_hit_lower_bound"] == 1
    assert end["minimum_observed_hp"] == 450
    assert end["life_end"] == "dead" and end["death_event_observed"] is None
    assert (
        window_summary(Trace(frames, complete_channels=frozenset({(8, "death")})), 8)[
            "death_evidence"
        ]
        == "conflict"
    )
    assert window_summary(trace, 6)["life_end"] == "alive"
    with pytest.raises(ValueError, match="Decreasing"):
        Trace(frames + (point(9, hits=0),))


def test_a_later_confirmation_or_a_more_complete_ledger_cannot_change_an_earlier_window():
    frames = path(*([0] * 31), neutral=950)
    delayed = signal(frames, 5, "neutral_gold", NEUTRAL, known=7, amount=17)
    trace = Trace(
        frames, (delayed,), frozenset({(8, "neutral_gold"), (30, "death"), (20, "lane_gold")})
    )
    assert window_summary(trace, 6) == window_summary(Trace(frames[:7]), 6)
    assert window_summary(trace, 6)["amounts"]["neutral_gold"]["value"] is None
    assert window_summary(trace, 8)["amounts"]["neutral_gold"] == {"value": 17, "complete": True}
    assert window_summary(trace, 20)["amounts"]["lane_gold"] == {"value": 0, "complete": True}
    assert window_summary(trace, 20)["death_event_observed"] is None
    assert window_summary(trace, 30)["death_event_observed"] is False
    with pytest.raises(ValueError, match="unconfirmed"):
        Trace(frames, (delayed,), frozenset({(6, "neutral_gold")}))
    boundary = signal(frames, 6, "neutral_gold", NEUTRAL, amount=19)
    later = replace(boundary.known, tick=boundary.known.tick + 1)
    exact = Trace(frames, (boundary,))
    after = Trace(frames, (replace(boundary, occurred=later, known=later),))
    assert window_summary(exact, 6)["amounts"]["neutral_gold"]["value"] == 19
    assert window_summary(after, 6)["amounts"]["neutral_gold"]["value"] is None
    assert window_summary(after, 8)["amounts"]["neutral_gold"]["value"] == 19


def test_separate_log_and_state_and_known_clock():
    frames = path(*([0] * 10))
    incident = signal(frames, 6, "death")
    early = window_summary(Trace(frames, (incident,)), 6)
    assert early["death_evidence"] == "uncorroborated"
    assert early["death_event_observed"] is True
    assert early["first_confirmed_death"] is None
    assert window_summary(Trace(frames, (incident,)), 8)["death_evidence"] == "conflict"
    fixed = frames[:7] + (point(7, life="dying"), point(8, life="dead"))
    assert window_summary(Trace(fixed, (incident,)), 6) == early
    assert window_summary(Trace(fixed, (incident,)), 8)["death_evidence"] == "confirmed"
    assert window_summary(Trace(fixed, (incident,)), 8)["first_confirmed_at"]["second"] == 607
    assert early["first_confirmed_at"] is None


def test_loss_of_observer_and_reused_serial_are_independent():
    frames = (point(0, enemy=800), point(1, life="missing_frame"), point(2, serial=8))
    events = activity_events(Trace(frames))
    assert {"entity_changed", "enemy_visibility_lost", "position_lost"} <= set(types(events))
    assert "respawn_observed" not in types(outcome_events(Trace(frames)))
    assert not window_summary(Trace(frames), 6)["continuous_positions"]


@pytest.mark.parametrize("h", [0, -1, True, 1.0, 7, 29, None, "20"])
def test_unsupported_windows_are_not_coerced(h):
    with pytest.raises(ValueError):
        player_window(lambda _: None, PLAYER, 600, h)
    with pytest.raises(ValueError):
        window_summary(Trace((point(0),)), h)


def test_malformed_traces_including_unordered_clocks_over_a_gap():
    a, gap, b = point(0), point(1, life="missing_frame"), point(2)
    wrong = replace(b, actor=replace(b.actor, tick=a.actor.tick - 1))
    for frames in (
        (),
        (a, b),
        (a, gap, wrong),
        (a, gap, replace(b, camp=None)),
        (a, gap, replace(b, actor=replace(b.actor, player=replace(PLAYER, match_id=5)))),
    ):
        with pytest.raises(ValueError):
            Trace(frames)
    for second in (599, 900, False):
        with pytest.raises(ValueError):
            player_window(lambda _: None, PLAYER, second, 6)
    with pytest.raises(ValueError):
        player_window(lambda _: b.actor, PLAYER, 600, 6)


def test_corrupt_events_must_not_be_used_even_as_a_partial_result():
    frames = path(0, 100, 200, 300)
    event = signal(frames, 2, "attack", CREEP)
    other = signal(frames, 1, "cast")
    gain = signal(frames, 2, "lane_gold", CREEP, amount=30)
    for signals in (
        (event, event),
        (event, other),
        (replace(event, entity=(100, 0)),),
        (replace(event, player=replace(PLAYER, match_id=3)),),
        (replace(event, target=replace(CREEP, entity=(300, 2))),),
        (replace(event, known=Moment(605, 20000, 30000)),),
    ):
        with pytest.raises(ValueError):
            Trace(frames, signals)
    with pytest.raises(ValueError):
        replace(event, known=other.known)
    with pytest.raises(ValueError):
        replace(event, amount=4)
    with pytest.raises(ValueError):
        replace(gain, amount=float("nan"))
    with pytest.raises(ValueError):
        replace(gain, target=NEUTRAL)
    with pytest.raises(ValueError):
        Activity(Trace(frames, (gain,)))
    with pytest.raises(ValueError):
        Results(Trace(frames, (event,)))
    with pytest.raises(ValueError):
        Trace(frames, complete_channels=frozenset({(8, "lane_gold")}))


def test_complete_death_log_matches_the_episode_and_never_backfills_an_earlier_window():
    frames = tuple(
        point(i, life=state)
        for i, state in enumerate(["located"] * 4 + ["dying"] * 3 + ["dead"] * 2)
    )
    recorded = signal(frames, 4, "death")
    trace = Trace(frames, (recorded,), frozenset({(8, "death")}))
    assert window_summary(trace, 8)["death_evidence"] == "confirmed"
    assert window_summary(trace, 6)["life_end"] == "dying"
    assert (
        window_summary(Trace(frames, (), trace.complete_channels), 8)["death_evidence"]
        == "conflict"
    )
    # A pre-existing state cannot confirm a second event or prove a missing log entry.
    before = tuple(point(i, life="dying" if i == 0 else "dead") for i in range(9))
    assert (
        window_summary(Trace(before, (), trace.complete_channels), 8)["death_evidence"]
        == "none_recorded"
    )
    duplicate = signal(before, 3, "death")
    result = window_summary(Trace(before, (duplicate,), trace.complete_channels), 8)
    assert result["death_event_observed"] is True
    assert result["first_confirmed_death"] is None
    assert result["death_evidence"] == "uncorroborated"


def test_trend_separates_player_and_wave_contributions_over_both_steps():
    frames = (point(0, 0, wave=0), point(1, 120, wave=20), point(2, 270, wave=40))
    assert "move_away_from_wave" not in types(activity_events(Trace(frames[:2])))
    event = next(e for e in activity_events(Trace(frames)) if e["kind"] == "move_away_from_wave")
    assert event["start"]["second"] == 600
    assert event["known"]["second"] == event["end"]["second"] == 602
    assert event["change"] == {"player": 270, "reference": -40}
    assert sum(event["change"].values()) == 230


@pytest.mark.parametrize(
    "scenario",
    [
        "recorded",
        "known_while_away",
        "before_leaving",
        "late",
        "next_outing",
        "gap",
        "jump",
        "serial",
    ],
)
def test_clear_must_belong_to_the_same_observed_excursion(scenario):
    positions = (0, 400, 800, 1000, 1000, 705, 460)
    at, known = 4, 4
    if scenario in ("next_outing", "gap", "jump", "serial"):
        positions = (0, 400, 800, 1000, 1000, 700, 250, 600, 770, 350)
        known = 8
    elif scenario == "before_leaving":
        at = 1
    elif scenario == "known_while_away":
        known = 5
    elif scenario == "late":
        known = 6
    samples = list(path(*positions))
    if scenario == "gap":
        samples[5] = point(5, life="missing_frame")
    elif scenario == "jump":
        samples[5] = point(5, -800)
    elif scenario == "serial":
        for i in range(5, len(samples)):
            samples[i] = point(i, positions[i], serial=8)
    frames = tuple(samples)
    clear = signal(frames, at, "camp_clear", site=9, known=known)
    trace = Trace(frames, (clear,))
    events = activity_events(trace) + outcome_events(trace)
    events.sort(key=lambda event: (event["known"]["second"], event["known"]["tick"] or 0))
    assert types(events).count("camp_clear") == 1
    assert "return_to_wave" in types(events)
    after = phases(events)
    if scenario in ("recorded", "known_while_away"):
        assert "return_after_clear" in after
    else:
        assert "return_after_clear" not in after
        assert "back_to_wave" in after


def test_dead_at_origin_cannot_corroborate_a_later_record_in_the_same_second():
    frames = tuple(point(i, life="dead") for i in range(9))
    entry = signal(frames, 0, "death")
    late = replace(entry.occurred, tick=entry.occurred.tick + 1)
    trace = Trace(frames, (replace(entry, occurred=late, known=late),))
    result = window_summary(trace, 8)
    assert result["death_event_observed"] is True
    assert result["first_confirmed_death"] is result["first_confirmed_at"] is None
    assert result["death_evidence"] == "uncorroborated"


def test_no_frame_or_manager_cannot_certify_an_empty_unit_feed():
    missing = point(0, life="missing_frame")
    with pytest.raises(ValueError, match="frame"):
        replace(missing, unit_feed=True)
    actor = replace(missing.actor, status="missing_entity_manager", tick=101, net_tick=601)
    assert not replace(missing, actor=actor).unit_feed
    with pytest.raises(ValueError, match="frame"):
        replace(missing, actor=actor, unit_feed=True)
