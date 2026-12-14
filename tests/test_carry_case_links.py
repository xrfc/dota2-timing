"""Entirely synthetic opening releases with distinct wave and decision clocks."""

import json
from copy import deepcopy

import pytest

from dota_items.data import carry_case_links

MID = 987654321
HERO = "test_observer"
CREEP = "42-7"


def _unit(uid, team):
    return dict(id=uid, team=team, x=5000 + (650 if team == 3 else 0), y=-4000, hp=110, max_hp=440)


def _knife(t=63, gain=0, uid=CREEP, hero=HERO):
    key = f"{MID}-2-{t}"
    frame = dict(t=t, heroes=[_unit(hero, 2)], creeps=[_unit(uid, 3)])
    before = dict(
        id=key,
        case=dict(
            id=key, team=2, t=t, actor=hero, target=uid, actor_lh=6, partner="p", frames=[frame]
        ),
        context=dict(id=key, t=t, tick=t * 30),
        assessment=dict(id=key, t=t, actor=hero, match=str(MID)),
    )
    outcome = dict(
        id=key, start=t, end=t + 8, start_tick=30 * t, end_tick=30 * (t + 8), last_hits=gain
    )
    return before, dict(id=key, observations=outcome)


def _chain(t=40, start=60, entry=63, sample=63, cohort=True, eligible=True):
    key = f"{MID}-2-{t}"
    end = min(t + 49, start + 12)
    meta = dict(id=key, match=MID, team=2, t=t, actor=HERO)
    frame = dict(t=t, heroes=[_unit(HERO, 2)], creeps=[_unit(CREEP, 3)])
    old = dict(**meta, frames=[frame], actor_lh=6, front={"enemy_id": "9-2"}, fingerprint="w")
    enemies = {"9-2": t - 7, "10-2": t - 6}
    if cohort:
        enemies[CREEP] = t - 6
    observed = dict(
        id=key,
        match=MID,
        team=2,
        start=t,
        end=t + 49,
        before_sha256="w",
        meeting={"t": start},
        cohorts={"enemy": enemies},
        checks=[{"key": "meeting"}, {"key": "access", "observed": "接到兵线"}],
        access=dict(start=start, t=entry, end=end, enemy_id="9-2", last_hits=0),
    )
    bounds = dict(start=start, entry=entry, end=end)
    seconds = []
    for sec in range(start, end + 1):
        targets = []
        if sec == sample:
            status = "in_range" if eligible else "step"
            targets.append(dict(**_unit(CREEP, 3), status=status, hp_band="within_roll"))
        seconds.append(
            dict(
                t=sec,
                observed=True,
                actor=_unit(HERO, 2),
                ally={"id": "p"},
                creeps=[_unit(CREEP, 3)] if targets else [],
                targets=targets,
            )
        )
    window = dict(**meta, **bounds, seconds=seconds, fingerprint="z")
    after = dict(
        id=key,
        match=MID,
        team=2,
        **bounds,
        before_sha256="z",
        last_hits=0,
        cohort_ids=sorted(enemies),
        seconds=[dict(t=s["t"], lh=6) for s in seconds],
    )
    arrivals = []
    if eligible and start <= sample <= end and entry <= sample:
        snap = deepcopy(seconds[sample - start])
        arrival = dict(**meta, **bounds, seconds=[snap], fingerprint="a")
        result = dict(
            case_id=key,
            match=MID,
            team=2,
            actor=HERO,
            t=sample,
            target=CREEP,
            anchor_tick=30 * sample,
            verdict="unknown",
        )
        arrivals.append(
            (arrival, dict(**meta, **bounds, before_sha256="a", opportunities=[result]))
        )
    return [(old, observed)], [(window, after)], arrivals


def test_three_implications_include_distance_hp_and_time_boundaries_and_emit_no_ids():
    inputs = ([_knife(t=64)], *_chain(entry=64, sample=64))
    saved = deepcopy(inputs)
    result = carry_case_links.summarize(*(iter(pairs) for pairs in inputs))
    assert inputs == saved
    assert not result["contradictions"]
    for name in ("access_target_cohort", "window_target_after_entry", "arrival_tick"):
        assert result["coverage"][name]["unique"] == 1
    assert result["facts"]["contained_counter_zero"] == 1
    assert result["facts"]["first_touch_by_decision"] == 1
    assert result["facts"]["first_touch_same_target"] == 0
    encoded = json.dumps(result)
    assert all(token not in encoded for token in (HERO, str(MID), CREEP))


def test_whole_wave_anchor_can_cover_another_creep_than_its_front():
    result = carry_case_links.summarize([_knife(t=40)], *_chain())
    assert result["coverage"]["wave_anchor_target"]["unique"] == 1
    assert result["facts"]["front_target"] == 0
    assert result["coverage"]["access_actor"]["none"] == 1
    assert not result["contradictions"]


def test_earlier_remnant_is_not_a_cohort_touch_or_post_entry_target():
    result = carry_case_links.summarize([_knife(t=60)], *_chain(sample=60, cohort=False))
    assert result["coverage"]["access_target_cohort"]["none"] == 1
    assert result["coverage"]["window_target"]["unique"] == 1
    assert result["coverage"]["window_target_after_entry"]["none"] == 1
    assert result["facts"]["target_outside_cohort"] == 1
    assert not result["contradictions"]


def test_overlap_is_not_containment_and_clock_is_exact():
    waves, windows, arrivals = _chain(sample=72)
    arrivals[0][1]["opportunities"][0]["anchor_tick"] += 1
    result = carry_case_links.summarize([_knife(t=72, gain=2)], waves, windows, arrivals)
    assert result["facts"]["counter_window_overrun"] == 1
    assert result["contradictions"] == {"arrival_tick": 1}
    assert result["coverage"]["arrival_target"]["unique"] == 1
    assert result["coverage"]["arrival_tick"]["none"] == 1


def test_overlapping_parents_are_counted_without_picking_one():
    parts = [
        _chain(t=40, start=78, entry=82, sample=82),
        _chain(t=70, start=80, entry=82, sample=82, cohort=False),
    ]
    combined = [a + b for a, b in zip(*parts, strict=True)]
    result = carry_case_links.summarize([_knife(t=82)], *combined)
    assert result["coverage"]["window_target"]["pairs"] == 2
    assert result["coverage"]["arrival_tick"]["multiple"] == 1
    assert result["coverage"]["access_target_cohort"]["unique"] == 1
    assert not result["contradictions"]


def test_unobserved_is_distinct_from_an_inconsistent_visible_sample():
    waves, windows, arrivals = _chain(eligible=False)
    s = windows[0][0]["seconds"][3]
    s["targets"].clear()
    assert carry_case_links.summarize([_knife()], waves, windows, arrivals)["contradictions"] == {
        "window_snapshot": 1
    }
    s.update(observed=False, actor=None, creeps=[])
    result = carry_case_links.summarize([_knife(gain=None)], waves, windows, arrivals)
    assert result["facts"]["snapshot_unobserved"] == 1
    assert "counter_unobserved" not in result["facts"]
    known = carry_case_links.summarize([_knife(gain=None)], *_chain())
    assert known["facts"]["counter_unobserved"] == 1
    assert not result["contradictions"]


def test_access_and_zero_counter_inconsistencies_are_independent():
    result = carry_case_links.summarize([_knife(t=61, gain=1)], *_chain(sample=61))
    assert result["contradictions"] == {"first_touch_missing_or_late": 1, "contained_counter": 1}
    waves, _, _ = _chain()
    waves[0][1]["access"].update(t=None, enemy_id=None)
    waves[0][1]["checks"][1]["observed"] = None
    result = carry_case_links.summarize([_knife()], waves, [], [])
    assert result["contradictions"] == {"first_touch_missing_or_late": 1}


def test_no_approximate_time_or_hero_or_serial_matching():
    result = carry_case_links.summarize([_knife(t=62)], *_chain())
    assert result["facts"]["arrival_same_target_other_second"] == 1
    assert result["coverage"]["arrival_tick"]["none"] == 1
    result = carry_case_links.summarize([_knife(uid="42-8")], *_chain())
    assert result["facts"]["arrival_same_second_other_target"] == 1
    assert result["coverage"]["arrival_tick"]["none"] == 1
    result = carry_case_links.summarize([_knife(hero="partner")], *_chain())
    assert result["coverage"]["window_actor"]["none"] == 1
    assert not result["contradictions"]


def test_bad_parent_inventory_and_duplicate_records_rejected():
    waves, windows, arrivals = _chain()
    for args in (
        ([_knife()] * 2, waves, windows, arrivals),
        ([_knife()], waves * 2, windows, arrivals),
        ([_knife()], waves, [], arrivals),
        ([_knife()], waves, windows, []),
        ([_knife()], waves, windows, arrivals * 2),
    ):
        with pytest.raises(ValueError):
            carry_case_links.summarize(*args)
    windows[0][0]["actor"] = "other"
    with pytest.raises(ValueError):
        carry_case_links.summarize([_knife()], waves, windows, arrivals)


def test_cutoff_does_not_extend_a_short_window_or_promote_missing_ticks():
    parts = _chain(t=550, start=591, entry=591, sample=591)
    parts[2][0][1]["opportunities"][0]["anchor_tick"] = None
    result = carry_case_links.summarize([_knife(t=591)], *parts)
    assert result["facts"]["contained_counter_zero"] == 1
    assert result["facts"]["arrival_tick_unobserved"] == 1
    assert result["coverage"]["arrival_target"]["unique"] == 1
    assert result["coverage"]["arrival_tick"]["none"] == 1
    assert not result["contradictions"]


def test_absent_meeting_does_not_fabricate_a_window():
    waves, _, _ = _chain()
    waves[0][1].update(meeting=None, access={"t": None})
    waves[0][1]["checks"][1]["observed"] = None
    result = carry_case_links.summarize([_knife()], waves, [], [])
    assert result["coverage"]["access_actor"]["none"] == 1
    assert result["counts"]["windows"] == 0
    assert not result["contradictions"]


def test_exact_time_can_match_a_different_wave_or_an_unresolved_arrival():
    for cohort in (False, True):
        result = carry_case_links.summarize([_knife()], *_chain(cohort=cohort))
        assert result["coverage"]["arrival_tick"]["unique"] == 1
        assert result["facts"]["matched_unknown"] == 1
        for stage in ("window_target_in_cohort", "arrival_tick_in_cohort"):
            assert result["coverage"][stage]["unique"] == int(cohort)
        assert not result["contradictions"]


@pytest.mark.parametrize(("gain", "label"), [(None, "unknown"), (0, "zero"), (2, "positive")])
def test_followup_beyond_parent_preserves_the_actual_eight_second_result(gain, label):
    report = carry_case_links.summarize([_knife(t=71, gain=gain)], *_chain(sample=71))
    assert report["facts"][f"overrun_{label}_increment"] == 1
    assert report["coverage"]["arrival_tick_in_cohort"]["unique"] == 1
    assert report["coverage"]["arrival_tick_contained_in_cohort"]["unique"] == 0
    assert not report["contradictions"]


def test_do_not_combine_cohort_and_duration_from_two_different_parents():
    parts = [
        _chain(t=40, start=78, entry=82, sample=82),
        _chain(t=70, start=80, entry=82, sample=82, cohort=False),
    ]
    combined = [a + b for a, b in zip(*parts, strict=True)]
    report = carry_case_links.summarize([_knife(t=82)], *combined)
    assert report["coverage"]["arrival_tick_in_cohort"]["unique"] == 1
    assert report["coverage"]["arrival_tick_contained"]["unique"] == 1
    assert report["coverage"]["arrival_tick_contained_in_cohort"]["unique"] == 0
    assert not report["contradictions"]


def test_counter_proof_requires_all_nine_points_inclusive():
    waves, windows, arrivals = _chain(sample=64)
    rows = windows[0][1]["seconds"]
    for value in (None, 10, 6):
        rows[6]["lh"] = value
        result = carry_case_links.summarize([_knife(t=64)], waves, windows, arrivals)
        assert result["coverage"]["arrival_tick_contained_in_cohort"]["unique"] == 1
        assert result["facts"].get("counter_unobserved", 0) == int(value is None)
        assert result["contradictions"].get("contained_counter", 0) == int(value == 10)
        assert result["facts"].get("contained_counter_zero", 0) == int(value == 6)


def test_truncated_window_checks_shared_counter_without_extending_the_outcome():
    knife = _knife(t=72, gain=1)
    knife[0]["case"]["actor_lh"] = 5
    report = carry_case_links.summarize([knife], *_chain(sample=72))
    assert report["contradictions"] == {"overlap_counter": 1}
    assert report["facts"]["overrun_positive_increment"] == 1
    assert "contained_counter_zero" not in report["facts"]


def test_missing_counter_does_not_mask_a_visible_conflict_or_prove_an_unseen_endpoint():
    parts = _chain()
    counters = parts[1][0][1]["seconds"]
    counters[4]["lh"] = None  # Missing intermediate sample at 64.
    report = carry_case_links.summarize([_knife(gain=1)], *parts)
    assert report["contradictions"] == {"contained_counter": 1}
    counters[11]["lh"] = None  # No shared endpoint at 71.
    report = carry_case_links.summarize([_knife(gain=1)], *parts)
    assert report["facts"]["counter_unobserved"] == 1
    assert not report["contradictions"]
    counters[3]["lh"] = 7
    report = carry_case_links.summarize([_knife(gain=None)], *parts)
    assert report["contradictions"] == {"contained_counter": 1}


def _steps(knife, *changes):
    knife[1]["observations"]["last_hit_increases"] = [
        dict(from_t=a, to_t=b, increase=n, from_tick=30 * a, to_tick=30 * b) for a, b, n in changes
    ]
    return knife


def test_counter_detail_needs_complete_change_intervals():
    with pytest.raises(ValueError, match="intervals"):
        carry_case_links.summarize([_knife()], *_chain(), counters=True)
    case = _steps(_knife())
    plain = carry_case_links.summarize([case], *_chain())
    detailed = carry_case_links.summarize([case], *_chain(), counters=True)
    assert detailed["schema"] == "carry-case-links/2"
    assert plain["schema"] == "carry-case-links/1"
    totals = detailed.pop("counter_overlap")
    assert detailed | {"schema": plain["schema"]} == plain
    assert totals["pairs"] == 1
    assert totals["points"]["explicit_agreement"] == 2
    assert totals["points"]["bounded_agreement"] == 7
    assert sum(totals["intervals"].values()) == 0


def test_increase_interval_boundary_against_all_possible_window_endings():
    # All possible one-change intervals and all 1..9 sample intersections.
    for count in range(1, 10):
        t = 73 - count
        for left in range(t, t + 8):
            for right in range(left + 1, t + 9):
                case = _steps(_knife(t=t, gain=1), (left, right, 1))
                report = carry_case_links.summarize([case], *_chain(sample=t), counters=True)
                overlap = report["counter_overlap"]
                assert overlap["lengths"][str(count)] == 1
                assert sum(overlap["points"].values()) == count
                assert overlap["total_increase"] == 1
                assert bool(report["contradictions"]) is (right <= 72)
                boundary = (
                    "ends_in_window"
                    if right <= 72
                    else "crosses_end"
                    if left < 72
                    else "starts_at_end"
                    if left == 72
                    else "starts_after_end"
                )
                assert overlap["intervals"][boundary] == 1


def test_unknown_end_does_not_erase_midpoint_increase_or_prove_unchanged_counts():
    case = _steps(_knife(t=70, gain=None), (71, 72, 2))
    conflict = carry_case_links.summarize([case], *_chain(sample=70), counters=True)
    assert conflict["contradictions"] == {"overlap_counter": 1}
    assert conflict["facts"]["overrun_unknown_increment"] == 1
    assert conflict["counter_overlap"]["total_increase"] == 2
    parts = _chain(sample=70)
    parts[1][0][1]["seconds"][-1]["lh"] = None
    partial = carry_case_links.summarize([_steps(_knife(t=70, gain=None))], *parts, counters=True)
    assert not partial["contradictions"]
    checks = partial["counter_overlap"]["points"]
    assert checks["missing_later_bound"] == checks["missing_window_sample"] == 1
    assert checks["explicit_agreement"] == 1 and checks["bounded_agreement"] == 0


@pytest.mark.parametrize(
    "change",
    [
        lambda obs: obs.update(last_hits=0),
        lambda obs: obs.update(start=63.0),
        lambda obs: obs.update(end_tick=False),
        lambda obs: obs.update(last_hit_increases=None),
        lambda obs: obs["last_hit_increases"][0].update(increase=True),
        lambda obs: obs["last_hit_increases"][0].update(from_t=62),
        lambda obs: obs["last_hit_increases"][0].update(from_tick=1),
        lambda obs: obs["last_hit_increases"][0].update(to_tick=30 * 70 + 1),
        lambda obs: obs["last_hit_increases"][1].update(from_t=69),
        lambda obs: obs["last_hit_increases"][1].update(to_tick=30 * 71 + 1),
        lambda obs: obs.update(last_hits=None),
    ],
)
def test_reject_changed_interval_ticks_ranges_and_totals(change):
    case = _steps(_knife(gain=2), (69, 70, 1), (70, 71, 1))
    change(case[1]["observations"])
    with pytest.raises(ValueError):
        carry_case_links.summarize([case], *_chain(), counters=True)


def test_public_overlap_totals_partition_the_original_windows():
    from pathlib import Path

    folder = Path(__file__).resolve().parents[1] / "docs/acceptance"
    original = json.loads((folder / "carry-case-links-001.json").read_bytes())
    report = json.loads((folder / "carry-case-links-002.json").read_bytes())
    overlap = report.pop("counter_overlap")
    assert report.pop("schema") == "carry-case-links/2"
    assert {**report, "schema": "carry-case-links/1"} == original
    assert (
        overlap["pairs"]
        == sum(overlap["lengths"].values())
        == report["coverage"]["window_target"]["pairs"]
    )
    assert overlap["lengths"]["9"] == report["facts"]["contained_counter_zero"]
    assert (
        sum(int(n) * cases for n, cases in overlap["lengths"].items())
        == sum(overlap["points"].values())
        == 243
    )
    assert overlap["points"]["explicit_agreement"] == 56
    assert overlap["points"]["bounded_agreement"] == 185
    assert overlap["points"]["missing_later_bound"] == 2
    assert sum(overlap["intervals"].values()) == overlap["total_increase"] == 11
    assert overlap["intervals"]["starts_after_end"] == 10
    assert overlap["intervals"]["starts_at_end"] == 1
