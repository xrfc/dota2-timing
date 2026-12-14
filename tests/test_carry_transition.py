"""Synthetic projected views only. The original opening proxy is a feasibility check."""

from copy import deepcopy

import pytest

from dota_items.data import carry_transition as transition


def unit(name, team, x, **kwargs):
    return {"id": name, "team": team, "x": x, "y": 0, "hp": 50, "max_hp": 100, **kwargs}


def frame(t, team=2):
    x = 5000 if team == 2 else -5000
    return {
        "t": t,
        "tick": t * 30,
        "heroes": [
            unit("first", team, x, lh=10),
            unit("second", team, x, lh=8),
            unit("opponent", 5 - team, x),
        ],
        "creeps": [
            unit("1-3", team, x),
            unit("2-2", 5 - team, x + 100, kind="siege"),
            unit("3-1", 5 - team, -x),
        ],
        "neutrals": [unit("4-1", 4, x)],
    }


def history(team=2):
    return [frame(t, team) for t in range(571, 601)]


def test_exact_time_boundaries_both_sides_and_future_payload_not_consumed():
    def stream(team):
        yield {"t": 570}
        for t in range(571, 900):
            yield frame(t, team)
        yield {"t": 900}  # Window has closed. No fields should be inspected.
        raise AssertionError("read beyond the 15:00 boundary")

    game = transition.score(1, {s: stream(s) for s in (2, 3)})
    rows = game["rows"]
    assert len(rows) == 600
    for offset, side in [(0, 2), (300, 3)]:
        subset = rows[offset : offset + 300]
        assert [r["t"] for r in subset] == list(range(600, 900))
        assert all(r["team"] == side and r["proxy_status"] == "proxy" for r in subset)
        assert all(r["front"] and r["balance"] for r in subset)
    for label in ("radiant", "dire"):
        data = game["summary"][label]
        assert data["history_complete"] == data["proxy_in_lane"] == data["balance"] == 300
        assert data["counts"]["own_group"]["unit_seconds"] == 300
        assert data["counts"]["enemy_creeps"]["unit_seconds"] == 600
        assert data["counts"]["enemy_lane_creeps"]["unit_seconds"] == 300
    assert game["summary"]["all"]["both_lane_creeps"] == 600


def test_gaps_distinguish_unknown_history_current_visibility_and_recovery_without_padding():
    frames = [frame(t) for t in range(570, 900) if t not in (599, 700)]
    data = transition.score(2, {2: frames, 3: []})
    rows = {r["t"]: r for r in data["rows"] if r["team"] == 2}
    assert rows[600]["candidates"] is None and rows[600]["own_lane_heroes"] == 2
    assert rows[628]["proxy_status"] == "incomplete_history"
    assert rows[629]["proxy_status"] == "proxy"
    assert rows[700]["proxy_status"] == "missing_frame"
    assert rows[700]["own_creeps"] is None
    assert rows[729]["proxy_status"] == "incomplete_history"
    assert rows[730]["proxy_status"] == "proxy"
    side = data["summary"]["radiant"]
    assert side["missing"] == 1 and side["history_incomplete"] == 58
    assert side["history_complete"] == side["proxy"] == 241
    assert side["counts"]["own_lane_heroes"]["unknown"] == 1
    assert side["counts"]["candidates"]["unknown"] == 59
    assert data["summary"]["dire"]["missing"] == 300


def test_proxy_reuses_eight_observations_and_last_hit_lead_without_future_or_current_lane_rule():
    frames = history()
    for f in frames:
        # Only eight prior observations. At t=600 both heroes have just moved out.
        if f["t"] < 592 or f["t"] == 600:
            for hero in f["heroes"][:2]:
                hero["x"] = 0
    prefix = transition.score(3, {2: frames, 3: []})["rows"][0]
    assert prefix["own_lane_heroes"] == 0 and prefix["enemy_lane_heroes"] == 1
    assert prefix["candidates"] == 2 and prefix["proxy_status"] == "proxy"
    assert prefix["proxy_in_lane"] is False and prefix["front"] is False
    assert prefix["own_lane_creeps"] == 1 and prefix["own_group"] is None
    later = frame(601)
    later["heroes"][1]["lh"] = 999
    assert transition.score(3, {2: [*frames, later], 3: []})["rows"][0] == prefix
    frames[-2]["heroes"][1]["x"] = 0
    assert transition.score(3, {2: frames, 3: []})["rows"][0]["proxy_status"] == "one_candidate"


@pytest.mark.parametrize("hits", [8, 9])
def test_last_hits_incomplete_or_tied_and_zeros_are_not_missing_frames(hits):
    frames = history()
    frames[-1]["heroes"][0]["lh"] = hits
    frames.append(frame(601))
    frames[-1]["heroes"][0]["lh"] = None
    frames.append({**frame(602), "heroes": [], "creeps": []})
    rows = transition.score(4, {2: frames, 3: []})["rows"]
    assert rows[0]["proxy_status"] == "insufficient_lead"
    assert rows[0]["front"] is None and rows[0]["enemy_lane_creeps"] == 1
    assert rows[1]["proxy_status"] == "one_candidate" and rows[1]["eligible_without_lh"] == 1
    assert rows[2]["proxy_status"] == "no_candidate" and rows[2]["own_creeps"] == 0
    assert rows[3]["proxy_status"] == "missing_frame" and rows[3]["own_creeps"] is None


def test_counts_point_in_time_group_geometry_and_health_coverage_separately():
    frames = history()
    frames[-1]["creeps"][1]["max_hp"] = None
    frames.append(frame(601))
    frames[-1]["creeps"][1]["x"] = 5701
    original = deepcopy(frames)
    result = transition.score(5, {2: frames, 3: []})
    assert frames == original
    a, b = result["rows"][:2]
    assert a["front"] and a["balance"] is False and a["enemy_group"] == 1
    assert b["front"] is False and b["balance"] is None and b["enemy_group"] is None
    counts = result["summary"]["radiant"]
    assert counts["both_lane_creeps"] == counts["proxy"] == 2
    assert counts["front"] == 1 and counts["balance"] == 0
    assert counts["both_lane_creeps_proxy_no_front"] == 1
    assert counts["both_lane_creeps_without_proxy"] == 0
    assert counts["front_unassessed"] == 298 and counts["front_absent_in_view"] == 1
    assert counts["balance_without_front"] == 299 and counts["balance_missing_health"] == 1


def test_aggregate_keeps_all_team_seconds_and_rejects_duplicate_or_changed_reports():
    a = transition.score(1, {2: history(), 3: []})
    b = transition.score(2, {2: [], 3: history(3)})
    result = transition.aggregate({"1": a, "2": b})
    assert result["matches"] == 2 and result["all"]["seconds"] == 1200
    assert result["all"]["observed"] == 2 and result["all"]["proxy_unknown"] == 1198
    for entry in result["all"]["counts"].values():
        assert sum(entry[k] for k in ("unknown", "zero", "one", "multiple")) == 1200
    assert len(result["by_second"]) == 300
    first, last = result["by_second"][0], result["by_second"][-1]
    assert first["t"] == 600 and first["observed"] == 2 and first["missing"] == 2
    assert last["t"] == 899 and last["missing"] == 4
    for bad in ({"2": a}, {1: a, "1": a}, {1: a | {"rows": a["rows"][:-1]}}):
        with pytest.raises(ValueError):
            transition.aggregate(bad)


def test_invalid_ticks_teams_or_projected_units_never_enter_counts():
    sample = frame(600)
    for side in (
        [sample, sample],
        [sample, frame(599)],
        [sample, {**frame(601), "tick": sample["tick"]}],
        [{**sample, "heroes": sample["heroes"] * 2}],
        [{**sample, "creeps": [unit("bad", 2, 4000, hp=0)]}],
        [{**sample, "creeps": [unit("bad", 4, 4000)]}],
        [{**sample, "heroes": [unit("bad", 2, 4000, lh=True)]}],
    ):
        with pytest.raises(ValueError):
            transition.score(7, {2: side, 3: []})
    with pytest.raises(ValueError):
        transition.score(7, {2: [sample], 3: [{**frame(600, 3), "tick": 0}]})
    with pytest.raises(ValueError):
        transition.score(7, {2: [sample]})


def test_visible_lane_units_remain_countable_without_a_role():
    frames = history()
    frames[-1]["heroes"] = []
    result = transition.score(1, {2: frames, 3: []})["summary"]["all"]
    assert result["both_lane_creeps"] == result["both_lane_creeps_without_proxy"] == 1
    assert result["both_lane_creeps_proxy_no_front"] == result["front"] == 0


def test_aggregate_does_not_trust_a_matching_per_team_summary():
    game = transition.score(1, {2: history(), 3: []})
    for keys in (["proxy_status"], set(game["rows"][0]) - {"t"}):
        changed = deepcopy(game)
        first, second = changed["rows"][:2]
        for key in keys:
            first[key], second[key] = second[key], first[key]
        assert transition._summary(changed["rows"]) == game["summary"]
        with pytest.raises(ValueError, match="Changed"):
            transition.aggregate({"1": changed}, single_candidate=True)
    with pytest.raises(ValueError, match="Changed"):
        transition.aggregate({"2": {**game, "match_id": 2}})
    with pytest.raises(ValueError, match="at least one"):
        transition.aggregate({})


def test_distinct_team_seconds_must_also_have_a_common_clock():
    with pytest.raises(ValueError, match="combined"):
        transition.score(1, {2: [frame(600)], 3: [{**frame(601, 3), "tick": 1}]})


@pytest.mark.parametrize("side", (2, 3))
@pytest.mark.parametrize("inside", (True, False))
@pytest.mark.parametrize("allies", (0, 1, 2, 3))
def test_lone_candidate_not_assumed_to_be_in_lane_or_alone(side, inside, allies):
    frames = history(side)
    for f in frames:
        f["heroes"].pop(1)
    current = frames[-1]
    candidate = current["heroes"][0]
    # The other heroes have just appeared. Only the candidate has eight observations.
    for index in range(allies):
        current["heroes"].append({**candidate, "id": f"ally_{index}"})
    if not inside:
        candidate["x"] = 0
    if allies == 1:
        current["creeps"].pop(1)
    game = transition.score(1, {side: frames, 5 - side: []})
    row = next(r for r in game["rows"] if r["team"] == side and r["t"] == 600)
    assert row["proxy_status"] == "one_candidate"
    assert row["proxy_in_lane"] is row["front"] is row["balance"] is None
    assert row["single_in_lane"] is inside
    data = transition.aggregate({"1": game}, single_candidate=True)
    detail = data.pop("single_candidate")
    assert data == transition.aggregate({"1": game})
    assert detail["matches_with_either_side"] == 1 and detail["matches_with_both_sides"] == 0
    assert detail["all"]["seconds_per_team_match"] == {"min": 0, "median": 0.5, "max": 1}
    bucket = ("zero", "one", "multiple")[min(2, allies)]
    seen = "not_both_visible" if allies == 1 else "both_visible"
    pos = "inside" if inside else "outside"
    for group in ("all", transition.SIDES[side]):
        assert detail[group]["joint"][pos][bucket][seen] == 1
        assert detail[group]["by_minute"]["10"][pos][bucket][seen] == 1
        assert detail[group]["by_minute"]["11"][pos][bucket][seen] == 0
        assert detail[group]["seconds"] == 1
    assert detail[transition.SIDES[5 - side]]["with_one_candidate"] == 0


def test_one_candidate_keeps_missing_last_hits_and_zero_second_games():
    views = {team: [frame(t, team) for t in range(630, 661)] for team in (2, 3)}
    for frames in views.values():
        for f in frames[-2:]:
            f["heroes"][1]["lh"] = None
    game = transition.score(1, views)
    missing = transition.score(2, {2: [], 3: []})
    result = transition.aggregate({"1": game, "2": missing}, single_candidate=True)
    stats = result["single_candidate"]
    assert stats["matches_with_both_sides"] == stats["matches_with_either_side"] == 1
    assert stats["all"]["team_matches"] == 4
    assert stats["all"]["seconds_per_team_match"] == {"min": 0, "median": 1, "max": 2}
    assert result["all"]["counts"]["eligible_without_lh"]["one"] == 4
    for m in ("10", "11"):
        assert stats["all"]["by_minute"][m]["inside"]["one"]["both_visible"] == 2
