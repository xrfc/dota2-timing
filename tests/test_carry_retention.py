"""Synthetic single-team traces. Only compare() may use a subsequent old proxy."""

from dataclasses import FrozenInstanceError

import pytest

from dota_items.data.carry_retention import Signal, compare, freeze

PICK_A = ("proxy", "a", True)
PICK_B = ("proxy", "b", True)
LONE_A = ("one_candidate", "a", True)
LONE_B = ("one_candidate", "b", True)
AWAY_A = ("one_candidate", "a", False)
NONE = ("no_candidate", None, None)
TIE = ("insufficient_lead", None, None)
GAP = ("missing_frame", None, None)
SHORT = ("incomplete_history", None, None)


def trace(*rows):
    return [Signal(t, *row) for t, row in enumerate(rows, 600)]


def test_no_pre_window_anchor_and_no_assumed_role_for_a_lone_candidate():
    rows = trace(SHORT, LONE_A, LONE_A, ("proxy", "a", False), LONE_A, PICK_B, LONE_A, LONE_B)
    assert list(freeze(rows)) == [0] * len(rows)
    assert compare(rows) == []
    with pytest.raises(FrozenInstanceError):
        rows[1].inside = False


def test_inclusive_caps_never_renew_and_comparison_uses_the_full_run():
    rows = trace(PICK_A, *([LONE_A] * 27), PICK_B, LONE_B)
    ages = list(freeze(rows))
    assert all(type(age) is int for age in ages)
    assert ages == [0, *range(1, 21), *([0] * 7), 0, 1]
    for cap in (5, 10, 20):
        assert [i for i, age in enumerate(ages) if 0 < age <= cap] == [*range(1, cap + 1), 29]
    assert compare(rows) == [
        {"length": 27, "outcome": "other_immediate"},
        {"length": 1, "outcome": "unknown_end"},
    ]


def test_gap_after_the_longest_cap_still_blocks_the_comparison():
    rows = trace(PICK_A, *([LONE_A] * 21), GAP, *([SHORT] * 29), PICK_B, LONE_B, PICK_B)
    assert list(freeze(rows))[20:23] == [20, 0, 0]
    assert compare(rows) == [
        {"length": 21, "outcome": "unknown_gap"},
        {"length": 1, "outcome": "same_immediate"},
    ]


@pytest.mark.parametrize("stop", [NONE, TIE, AWAY_A, LONE_B])
def test_breaks_require_a_new_proxy_even_if_the_previous_person_returns(stop):
    rows = trace(PICK_A, LONE_A, stop, LONE_A, PICK_A, LONE_A)
    assert list(freeze(rows)) == [0, 1, 0, 0, 0, 1]
    assert compare(rows) == [
        {"length": 1, "outcome": "same_later"},
        {"length": 1, "outcome": "unknown_end"},
    ]


def test_consecutive_proxies_refresh_and_a_comparison_can_start_the_next_run():
    rows = trace(PICK_A, PICK_A, LONE_A, PICK_A, LONE_A, LONE_A, PICK_B, LONE_B, PICK_A)
    assert list(freeze(rows)) == [0, 0, 1, 0, 1, 2, 0, 1, 0]
    assert compare(rows) == [
        {"length": 1, "outcome": "same_immediate"},
        {"length": 2, "outcome": "other_immediate"},
        {"length": 1, "outcome": "other_immediate"},
    ]


@pytest.mark.parametrize("person,identity", [("a", "same"), ("b", "other")])
@pytest.mark.parametrize("between,when", [((), "immediate"), ((NONE, TIE, LONE_A), "later")])
def test_first_recovered_proxy_can_be_outside_but_cannot_restart_retention(
    person, identity, between, when
):
    outside = ("proxy", person, False)
    lone = ("one_candidate", person, True)
    later = PICK_A if person == "b" else PICK_B
    rows = trace(PICK_A, LONE_A, *between, outside, lone, later)
    assert list(freeze(rows)) == [0, 1] + [0] * (len(rows) - 2)
    assert compare(rows) == [{"length": 1, "outcome": f"{identity}_{when}"}]


@pytest.mark.parametrize("between", [(), (NONE, TIE)])
def test_missing_frame_blocks_pending_comparison_even_after_the_run_ended(between):
    prefix = [PICK_A, LONE_A, LONE_A, *between, GAP]
    assert compare(trace(*prefix)) == [{"length": 2, "outcome": "unknown_gap"}]
    rows = trace(*prefix, *([SHORT] * 29), LONE_A, PICK_A, LONE_A, PICK_A)
    assert list(freeze(rows)) == [0, 1, 2] + [0] * (len(rows) - 5) + [1, 0]
    assert compare(rows) == [
        {"length": 2, "outcome": "unknown_gap"},
        {"length": 1, "outcome": "same_immediate"},
    ]


def test_future_identity_and_gaps_do_not_change_any_frozen_prefix():
    prefix = [PICK_A, LONE_A, LONE_A, LONE_A]
    for suffix in ((), (PICK_A,), (PICK_B,), (GAP,), (NONE, TIE, PICK_B)):
        rows = trace(*prefix, *suffix)
        ages = list(freeze(rows))
        assert ages[:4] == [0, 1, 2, 3]
        for stop in range(1, len(rows) + 1):
            assert list(freeze(rows[:stop])) == ages[:stop]
        assert compare(rows[:4]) == [{"length": 3, "outcome": "unknown_end"}]


def test_final_second_counts_and_no_recovery_is_imported_from_900():
    prefix = [NONE] * 296 + [PICK_A, LONE_A, LONE_A]
    rows = trace(*prefix, LONE_A)
    assert rows[-1].t == 899 and list(freeze(rows))[-4:] == [0, 1, 2, 3]
    assert compare(rows) == [{"length": 3, "outcome": "unknown_end"}]
    assert compare(trace(*prefix, PICK_A)) == [{"length": 2, "outcome": "same_immediate"}]
    assert compare(trace(*prefix, NONE)) == [{"length": 2, "outcome": "unknown_end"}]


@pytest.mark.parametrize("function", [freeze, compare])
@pytest.mark.parametrize(
    "times", [(599, 600), (600, 600), (600, 602), (600, 601, 600), (600.0,), range(600, 901)]
)
def test_invalid_timestamps_are_not_interpreted_as_gaps(function, times):
    with pytest.raises(ValueError):
        list(function([Signal(t, *NONE) for t in times]))


@pytest.mark.parametrize("function", [freeze, compare])
@pytest.mark.parametrize(
    "bad",
    [
        ("unknown", None, None),
        ("proxy", None, True),
        ("proxy", "", True),
        ("proxy", 1, True),
        ("one_candidate", "a", None),
        ("one_candidate", "a", 1),
        ("missing_frame", "a", None),
        ("incomplete_history", None, False),
        ("no_candidate", "a", True),
        ("insufficient_lead", "b", False),
    ],
)
def test_invalid_evidence_cannot_become_an_anchor_break_or_comparison(function, bad):
    with pytest.raises(ValueError):
        list(function(trace(PICK_A, LONE_A, bad)))


def test_current_decision_does_not_advance_iterator_to_recovery():
    def stream():
        yield from trace(PICK_A, LONE_A)
        pytest.fail("Read subsequent proxy before making the current decision")

    ages = freeze(stream())
    assert next(ages) == 0
    assert next(ages) == 1


def test_seconds_segments_and_distinct_games_have_different_denominators():
    from dota_items.data.carry_retention import summarize

    # Two sides in the same game overlap in time. Another game ends before recovery.
    reports = {
        "1": {
            "retention": {
                2: compare(trace(PICK_A, *([LONE_A] * 11), PICK_B)),
                3: compare(trace(PICK_A, LONE_A, PICK_A)),
            }
        },
        "2": {"retention": {2: [], 3: compare(trace(PICK_B, *([LONE_B] * 6)))}},
    }
    coverage = {"matches": 2}
    candidates = {}
    for label, count, denominator in (("radiant", 11, 600), ("dire", 7, 600), ("all", 18, 1200)):
        coverage[label] = dict(
            proxy_statuses={"one_candidate": count},
            seconds=denominator,
            proxy=2,
            proxy_unknown=denominator - 2,
        )
        candidates[label] = {"seconds": count}
    report = summarize(reports, coverage, candidates)
    both = report["all"]
    five = both["limits"]["5"]
    assert five["matches"] == 2 and five["matches_with_conflict"] == 1
    assert five["segments"]["total"] == 3
    assert five["segments"]["conflict_fraction_if_checked"] == 0.5
    assert five["seconds"]["conflict_fraction_if_checked"] == 5 / 6
    assert five["seconds"]["total"] == 11 and five["seconds"]["unknown"] == 5
    assert both["limits"]["10"]["seconds"]["total"] == 17
    assert both["limits"]["20"]["seconds"]["total"] == 18
    assert both["age_bands"]["11-20"]["seconds"]["other"] == 1
    assert report["dire"]["age_bands"]["6-10"]["seconds"]["conflict_fraction_if_checked"] is None
    assert report["dire"]["age_bands"]["11-20"]["segments"]["conflict_fraction_if_checked"] is None
    reports["1"]["retention"][2][0]["length"] += 1
    with pytest.raises(ValueError, match="exceed"):
        summarize(reports, coverage, candidates)


def test_role_identity_is_removed_and_existing_coverage_is_unchanged():
    from test_carry_transition import frame, history

    from dota_items.data import carry_transition

    frames = history()
    for t in range(601, 615):
        f = frame(t)
        if t < 614:
            f["heroes"].pop(1)
        frames.append(f)
    views = {2: frames, 3: []}
    original = carry_transition.score(12, views)
    comparison = carry_transition.score(12, views, retention=True)
    assert original["rows"] == comparison["rows"]
    assert comparison["retention"] == {2: [{"length": 13, "outcome": "same_immediate"}], 3: []}
    assert all("person" not in row for row in original["rows"] + comparison["rows"])
    assert carry_transition.aggregate({12: comparison}) == carry_transition.aggregate(
        {12: original}
    )
    comparison["retention"][2][0]["outcome"] = "other_immediate"
    with pytest.raises(ValueError, match="Changed"):
        carry_transition.aggregate({12: comparison})


def test_published_diagnostic_reconciles_nested_caps_and_disjoint_seconds():
    from dota_items.data.source_io import parse_source_json, read_source_bytes
    from dota_items.storage import digest
    from dota_items.workflow import transition_coverage as audit

    def load(topic):
        path = audit.native.ROOT / f"docs/acceptance/carry-transition-{topic}-001.json"
        return parse_source_json(read_source_bytes(path))

    result, baseline, candidates = map(load, ["retention", "coverage", "candidates"])
    assert result["coverage_sha256"] == digest(baseline)
    assert result["candidates_sha256"] == digest(candidates)
    assert result["changes_role_assignment"] is False
    assert result["real_fits"] == 0 and result["development_only"] is True
    assert audit.verify(result)["team_seconds"] == 84000
    assert result["matches"] == 140
    for label in ("all", "radiant", "dire"):
        data = result[label]
        assert data["proxy"] == baseline[label]["proxy"]
        assert data["single_candidate"] == candidates[label]["seconds"]
        previous = 0
        for cap in (5, 10, 20):
            stage = data["limits"][str(cap)]
            band = data["age_bands"][f"{previous + 1}-{cap}"]
            assert stage["covered_with_proxy"] + stage["remaining_unknown"] == data["team_seconds"]
            assert stage["covered_with_proxy"] == data["proxy"] + stage["seconds"]["total"]
            assert stage["segments"] == data["limits"]["5"]["segments"]
            assert stage["matches"] == data["limits"]["5"]["matches"]
            for group in ("same", "other", "unknown", "total"):
                start = data["limits"][str(previous)]["seconds"][group] if previous else 0
                assert stage["seconds"][group] == start + band["seconds"][group]
                if label == "all":
                    for unit in ("seconds", "segments"):
                        assert stage[unit][group] == sum(
                            result[side]["limits"][str(cap)][unit][group]
                            for side in ("radiant", "dire")
                        )
            previous = cap
    limits = result["all"]["limits"]
    assert [limits[k]["seconds"]["total"] for k in ("5", "10", "20")] == [1539, 2897, 5177]
    full = limits["20"]
    assert full["matches"] == 132
    assert [full["segments"][k] for k in ("same", "other", "unknown")] == [186, 49, 91]
