"""Synthetic regression tests for snapshot ownership and uncapped retention bounds."""

from copy import deepcopy
from itertools import product

import pytest
from test_carry_transition import frame, history

from dota_items.data import carry_retention as rt
from dota_items.data import carry_transition as tr


def test_anonymous_validation_matches_possible_identities_in_short_traces():
    # Enumerate all two-person explanations of the same four anonymous seconds.
    # A run needs one anchor and at least one single-candidate observation.
    patterns = (
        ("proxy", True),
        ("one_candidate", True),
        ("missing_frame", None),
        ("no_candidate", None),
        ("proxy", False),
        ("one_candidate", False),
    )
    runs = [(n, outcome) for n in range(1, 4) for outcome in rt._OUTCOMES]
    pairs = list(product([r for r in runs if r[0] == 1], repeat=2))
    options = [(), *((r,) for r in runs), *pairs]
    for pattern in product(patterns, repeat=4):
        rows = [
            dict(
                proxy_status=k,
                proxy_in_lane=b if k == "proxy" else None,
                single_in_lane=b if k == "one_candidate" else None,
            )
            for k, b in pattern
        ]
        possible = set()
        choices = [(None,) if b is None else ("A", "B") for _, b in pattern]
        for names in product(*choices):
            trace = [
                rt.Signal(600 + i, k, name, b)
                for i, ((k, b), name) in enumerate(zip(pattern, names, strict=True))
            ]
            possible.add(tuple((r["length"], r["outcome"]) for r in rt.compare(trace)))
        for option in options:
            segments = [dict(length=n, outcome=y) for n, y in option]
            assert rt._supported(rows, segments) == (option in possible), (pattern, option)


def test_a_reusable_projection_buffer_cannot_change_earlier_rows():
    def stream():
        actor = dict(frame(571)["heroes"][0], x=3001)
        for t in range(571, 603):
            if t == 602:
                actor["x"] = 3000
            f = frame(t)
            f["heroes"][0] = actor
            if t == 601:
                f["heroes"].pop(1)
            yield f

    snapshot = tr.score(1, {2: [deepcopy(f) for f in stream()], 3: []}, retention=True)
    live = tr.score(1, {2: stream(), 3: []}, retention=True)
    assert snapshot["retention"][2] == [dict(length=1, outcome="same_immediate")]
    assert [r["proxy_status"] for r in live["rows"][:2]] == ["proxy", "one_candidate"]
    assert live == snapshot


def test_unit_iterators_must_not_be_consumed_during_validation():
    snapshots = history()
    reference = tr.score(1, {2: snapshots, 3: []}, retention=True)
    channels = [dict(f, heroes=iter(f["heroes"]), creeps=iter(f["creeps"])) for f in snapshots]
    observed = tr.score(1, {2: channels, 3: []}, retention=True)
    assert observed["rows"][0]["proxy_status"] == "proxy"
    assert observed == reference


def test_oversized_uncapped_run_cannot_hide_behind_twenty_second_cap():
    frames = history()
    for t in range(601, 621):
        f = frame(t)
        f["heroes"].pop(1)
        frames.append(f)
    frames.append(frame(621))
    game = tr.score(1, {2: frames, 3: []}, retention=True)
    assert game["retention"][2] == [dict(length=20, outcome="same_immediate")]
    game["retention"][2][0].update(length=299, outcome="other_immediate")
    game["rows_sha256"] = tr._stamp(1, game["rows"], game["retention"])
    reports = {1: game}
    with pytest.raises(ValueError):
        coverage = tr.aggregate(reports, single_candidate=True)
        candidates = coverage.pop("single_candidate")
        rt.summarize(reports, coverage, candidates)


def test_side_and_match_cannot_borrow_another_games_unused_candidate_seconds():
    def report(mid, n):
        frames = history()
        for t in range(601, 601 + n):
            point = frame(t)
            point["heroes"].pop(1)
            frames.append(point)
        return tr.score(mid, {2: frames, 3: []}, retention=True)

    one = report(1, 1)
    other = report(2, 29)
    group = {1: one, 2: other}
    # Aggregate seconds and run count remain exactly unchanged.
    one["retention"][2][0]["length"] = 15
    other["retention"][2][0]["length"] = 15
    for g in group.values():
        g["rows_sha256"] = tr._stamp(g["match_id"], g["rows"], g["retention"])
    coverage = tr.aggregate(group, single_candidate=True)
    candidates = coverage.pop("single_candidate")
    with pytest.raises(ValueError, match="exceed"):
        rt.summarize(group, coverage, candidates)


def test_more_segments_than_on_lane_anchors_are_impossible():
    frames = history()
    for t in (601, 602):
        point = frame(t)
        point["heroes"].pop(1)
        frames.append(point)
    game = tr.score(1, {2: frames, 3: []}, retention=True)
    game["retention"][2] = [dict(length=1, outcome="unknown_gap") for _ in range(2)]
    game["rows_sha256"] = tr._stamp(1, game["rows"], game["retention"])
    coverage = tr.aggregate({1: game}, single_candidate=True)
    candidates = coverage.pop("single_candidate")
    with pytest.raises(ValueError, match="exceed"):
        rt.summarize({1: game}, coverage, candidates)


def test_short_summary_only_reports_still_validate_full_segment_lengths():
    reports = {1: {"retention": {2: [dict(length=21, outcome="unknown_end")], 3: []}}}
    coverage = {"matches": 1}
    candidates = {}
    for key, amount in (("all", 20), ("radiant", 20), ("dire", 0)):
        coverage[key] = dict(
            seconds=600, proxy=1, proxy_unknown=599, proxy_statuses={"one_candidate": amount}
        )
        candidates[key] = {"seconds": amount}
    with pytest.raises(ValueError, match="exceed"):
        rt.summarize(reports, coverage, candidates)


def test_reused_frames_and_absent_prefix_creeps_are_safe():
    def stream():
        shared = {}
        for t in range(571, 603):
            shared.update(frame(t))
            if t < 600:
                del shared["creeps"]
            if t == 601:
                shared["heroes"].pop(1)
            yield shared

    actual = tr.score(1, {2: stream(), 3: []}, retention=True)
    expected = tr.score(1, {2: [deepcopy(r) for r in stream()], 3: []}, retention=True)
    assert actual == expected
    assert actual["retention"][2] == [dict(length=1, outcome="same_immediate")]


@pytest.mark.parametrize("change", ["split", "order", "timing", "gap"])
def test_valid_totals_do_not_guarantee_continuous_run_or_followup(change):
    frames = history()
    for t in range(601, 607):
        f = frame(t)
        if t in (601, 603, 604, 605):
            f["heroes"].pop(1)
        frames.append(f)
    game = tr.score(1, {2: frames, 3: []}, retention=True)
    runs = game["retention"][2]
    assert [r["length"] for r in runs] == [1, 3]
    if change == "split":
        runs[0]["length"] = runs[1]["length"] = 2
    elif change == "order":
        runs.reverse()
    elif change == "timing":
        runs[0]["outcome"] = "same_later"
    elif change == "gap":
        runs[1]["outcome"] = "unknown_gap"
    game["rows_sha256"] = tr._stamp(1, game["rows"], game["retention"])
    coverage = tr.aggregate({1: game}, single_candidate=True)
    candidates = coverage.pop("single_candidate")
    with pytest.raises(ValueError, match="exceed"):
        rt.summarize({1: game}, coverage, candidates)
