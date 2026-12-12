"""Regression checks for blindness, wave membership and the two visible outcomes."""

from copy import deepcopy

import pytest

from dota_items.data import whole_wave_review as w


def unit(name, team, x, y, hp=100, **extra):
    return dict(
        id=name, name=extra.pop("npc", name), team=team, x=x, y=y, hp=hp, max_hp=100, **extra
    )


def frame(t, heroes=(), creeps=(), neutrals=(), events=()):
    return dict(
        t=t,
        tick=t * 30,
        heroes=list(heroes),
        creeps=list(creeps),
        neutrals=list(neutrals),
        events=list(events),
        enemies=[],
    )


def original():
    frames = []
    for t in range(90):
        heroes = [
            unit("core", 2, 5000, -5500, lh=11 + int(t >= 67)),
            unit("support", 2, 5100, -5300, lh=3),
        ]
        old = [unit("old_ally", 2, 4900, -5500), unit("old_enemy", 3, 5150, -5500)]
        new = []
        if t == 30:
            for i in range(2):
                new += [
                    unit("a" + str(i), 2, -3648 + i, -6112),
                    unit("b" + str(i), 3, 6272 + i, 3648),
                ]
        elif 31 <= t < 40:
            for i in range(2):
                new += [
                    unit("a" + str(i), 2, -2550 + i, -6112),
                    unit("b" + str(i), 3, 6272 + i, 2500),
                ]
        elif t >= 52:
            dx = 360 if t >= 60 else 870
            for i in range(2):
                new += [
                    unit("a" + str(i), 2, 4850 - i * 100, -5500),
                    unit("b" + str(i), 3, 4850 + dx + i * 100, -5500),
                ]
        frames.append(frame(t, heroes, old + new))
    return frames


def first(frames):
    return next(c for c in w.freeze_match(1, 2, frames) if c["t"] == 40)


def test_forecast_uses_only_past_and_has_replayable_identity():
    frames = original()
    case = first(frames)
    assert first(frames[:41]) == case
    assert case["actor"] == "core" and case["launch"] == 30
    assert [r["expected"] for r in case["claims"]] == [w.MOVE["hold"], w.ACCESS_YES]
    assert max(f["t"] for f in case["frames"]) == case["t"]
    assert [o["key"] for o in case["options"]] == ["hold", "push", "pull"]
    later = deepcopy(frames)
    later[60]["heroes"] = []
    assert first(later) == case
    case["actor"] = "other"
    with pytest.raises(ValueError, match="fingerprint"):
        w.grade_wave(case, frames, frames)


def test_rejects_ambiguous_role_and_no_visible_front():
    frames = original()
    for f in frames:
        f["heroes"][1]["lh"] = f["heroes"][0]["lh"] - 1
    counts = {}
    assert not w.freeze_match(1, 2, frames, screening=counts)
    assert counts == {"considered": 18, "eligible": 0, "no_actor": 18, "no_front": 0}
    frames = original()
    frames[40]["creeps"] = [c for c in frames[40]["creeps"] if c["team"] == 2]
    assert all(c["t"] != 40 for c in w.freeze_match(1, 2, frames, screening=counts))
    assert counts["no_front"] >= 1


def test_only_new_wave_counts_and_access_is_not_a_last_hit_label():
    frames = original()
    case = first(frames)
    result = w.grade_wave(case, frames, frames)
    assert result["meeting"]["t"] == 60
    assert result["meeting"]["own_id"] == "a0" and result["meeting"]["enemy_id"] == "b0"
    assert set(result["cohorts"]["enemy"]) == {"b0", "b1"}
    assert result["access"]["t"] == 60 and result["access"]["last_hits"] == 1
    assert result["access"]["enemy_id"] == "b0"
    assert [c["verdict"] for c in result["checks"]] == ["supported", "supported"]
    assert w.outcome_keys(result) == ["hold"]
    assert 60 in {f["t"] for f in result["frames"]}
    result = w.grade_wave(case, frames, [])
    assert result["meeting"] is None and result["access"]["t"] is None
    assert w.outcome_keys(result) == ["unknown"]


def test_birth_and_departure_mandatory_and_returned_creeps_excluded():
    frames = original()
    frames[12]["creeps"].append(unit("a0", 2, -2000, -6100))
    assert 30 not in w._cohorts(w._timeline(frames), 2, "bot")
    other = original()
    for t in range(31, 40):
        other[t]["creeps"] = [c for c in other[t]["creeps"] if c["id"] != "a0"]
    assert 30 not in w._cohorts(w._timeline(other), 2, "bot")


@pytest.mark.parametrize("removed", [59, 61])
def test_fog_cannot_be_a_first_meeting_or_a_later_rematch(removed):
    frames = original()
    case = first(frames)
    frames[removed]["creeps"] = [c for c in frames[removed]["creeps"] if c["team"] == 2]
    assert w.grade_wave(case, frames, frames)["meeting"] is None


def test_access_missing_hero_is_unknown_observed_at_distance_is_no():
    frames = original()
    case = first(frames)
    for t in range(60, 73):
        frames[t]["heroes"][0]["x"] -= 2500
    after = w.grade_wave(case, frames, frames)
    assert after["checks"][1]["observed"] == w.ACCESS_NO
    assert after["checks"][1]["verdict"] == "contradicted"
    frames[68]["heroes"] = []
    assert w.grade_wave(case, frames, frames)["checks"][1]["observed"] is None


def test_shift_is_oriented_from_each_side_and_has_a_neutral_band():
    p = dict(x=1000, y=1000)
    assert w._direction(w._progress(p, 2)) == "push"
    assert w._direction(w._progress(p, 3)) == "retreat"
    assert w._direction(w.SHIFT) == "hold"


def test_changed_source_anchor_fails_closed():
    frames = original()
    case = deepcopy(first(frames))
    frames[40]["heroes"][0]["x"] += 4
    with pytest.raises(ValueError, match="anchor"):
        w.grade_wave(case, frames, frames)


def camp_frames():
    records = {}
    for t in range(42):
        hero = unit("support", 2, 550, 650, lh=1)
        old = [unit("old", 2, (t % 8) * 140, 0)]
        if t < 30:
            records[t] = frame(t, [hero], old)
        else:
            angle = max(0, min(6, t - 33)) * 110
            creep = unit("c", 2, 550, angle, 100 if t < 37 else 80, npc="lane")
            neutral = unit("n", 4, 560, 270 + angle / 2, 100 if t < 37 else 90, npc="camp")
            events = []
            if t == 34:
                events = [dict(attacker="support", target="camp", attacker_team=2, target_team=4)]
            records[t] = frame(t, [hero], old + [creep], [neutral], events)
    return records


def test_pull_candidate_requires_departing_creep_path_camp_motion_and_hero_damage():
    records = camp_frames()
    args = (2, 30, {"c"}, {"old"}, dict(x=550, y=0), 35, 41)
    pull = w._pull(records, *args)
    assert pull["key"] == "pull_candidate" and pull["creep_id"] == "c"
    assert pull["route_t"] < pull["t"] and pull["contact_t"] <= pull["t"] - 2
    assert pull["camp_hit_t"] == 34
    records[34]["events"] = []
    assert w._pull(records, *args) is None


def test_confirmed_visible_type_pair_beats_candidate_and_rejects_other_nearby_copies():
    records = camp_frames()
    records[40]["events"] = [dict(attacker="lane", target="camp", attacker_team=2, target_team=4)]
    args = (2, 30, {"c"}, {"old"}, dict(x=550, y=0), 35, 41)
    assert w._pull(records, *args)["key"] == "pull"
    records[40]["creeps"].append(unit("copy", 2, 565, 530, npc="lane"))
    assert w._pull(records, *args)["key"] == "pull_candidate"


def test_summary_has_paired_baseline_unknowns_and_rejects_duplicate_case():
    frames = original()
    case = first(frames)
    result = w.grade_wave(case, frames, frames)
    summary = w.summarize_waves(iter([(case, result)]))
    assert summary["cases"] == summary["matches"] == 1 and summary["outcomes"]["hold"] == 1
    assert [m["baseline_correct"] for m in summary["metrics"]] == [1, 1]
    with pytest.raises(ValueError, match="duplicate"):
        w.summarize_waves([(case, result), (case, result)])
    unknown = w.summarize_waves([(case, w.grade_wave(case, frames, []))])
    assert unknown["metrics"][0]["unknown"] == 1 and unknown["metrics"][0]["baseline_scored"] == 0


def test_hero_hits_use_adjacent_native_enemy_soldier_names_including_a_dead_siege_creep():
    actor = "core"
    names = {
        "siege": "npc_dota_badguys_siege",
        "melee": "npc_dota_creep_badguys_melee",
        "other": "npc_dota_hero_creep_mimic",
        "ally": "npc_dota_goodguys_siege",
    }

    def event(k, side=3, attacker=actor, attacker_team=2):
        return dict(
            attacker=attacker, attacker_team=attacker_team, target=names[k], target_team=side
        )

    frames = {
        40: frame(40, creeps=[unit("old", 3, 0, 0, npc=names["siege"])]),
        41: frame(
            41,
            creeps=[
                unit("new", 3, 0, 0, npc=names["melee"]),
                unit("ally", 2, 0, 0, npc=names["ally"]),
            ],
            events=[
                event("siege"),
                event("melee"),
                event("other"),
                event("ally", 2),
                event("siege", attacker="support"),
                event("melee", attacker_team=3),
            ],
        ),
        42: frame(42, events=[event("siege")]),
    }
    assert w._visible_creep_hits(frames, 40, 42, actor, 2) == 2


def endpoint_case(kind):
    """Use the original synthetic wave. Decision 40, last observation 89."""
    frames = original()
    for f in frames:
        t = f["t"]
        for creep in f["creeps"]:
            creep["kind"] = "melee"
            if kind.startswith("short") and 60 <= t < 88 and creep["id"].startswith("b"):
                creep["x"] += 510
        hero = f["heroes"][0]
        if t >= 60:
            # The nearest registered enemy is at 5210 once the cohorts meet.
            entry = {"delayed": 62, "missing": 60, "short_entry": 89}.get(kind, 90)
            hero["x"] = 4560 if t >= entry else 4559
        if kind in ("delayed", "no_meeting"):
            hero["lh"] = 11 + sum(t >= endpoint for endpoint in (41, 60, 73, 89))
            if t in (40, 41, 60, 61, 62, 63, 72, 73):
                f["events"] = [
                    dict(
                        t=t - 1,
                        tick=t * 30 - 1,
                        attacker="core",
                        attacker_team=2,
                        target="old_enemy",
                        target_team=3,
                        value=22,
                    )
                ]
    if kind == "gap":
        frames[64]["heroes"] = []
    if kind == "missing":
        frames[60]["heroes"][0]["lh"] = None
    b = first(frames)
    a = w.grade_wave(b, frames, [] if kind == "no_meeting" else frames)
    return frames, b, a


def test_meeting_separates_farm_from_zero_delta_window_even_when_entry_is_later():
    from dota_items.data.last_hit_window import freeze_window, grade_window

    frames, before, after = endpoint_case("delayed")
    x = after["access"]
    assert (after["start"], after["meeting"]["t"], x["t"], x["end"], after["end"]) == (
        40,
        60,
        62,
        72,
        89,
    )
    assert (after["farm"], x["last_hits"], after["hero_creep_hits"]) == (2, 0, 2)
    case = {**before, "access": x, "cohorts": after["cohorts"]}
    review = grade_window(case, freeze_window(case, frames), frames)
    assert (review["last_hits"], review["damage_events"], review["damage_events_after_entry"]) == (
        0,
        4,
        2,
    )
    assert review["seconds"][0]["damage"] == []
    assert "old_enemy" not in review["cohort_ids"]


def test_unverified_meeting_uses_wave_end_without_an_access_counter():
    _, _, after = endpoint_case("no_meeting")
    assert after["meeting"] is None and "last_hits" not in after["access"]
    assert (after["farm"], after["hero_creep_hits"]) == (4, 7)


@pytest.mark.parametrize(
    "kind,observed,entry,span,farm,delta",
    [
        ("outside", w.ACCESS_NO, None, 12, 0, 1),
        ("gap", None, None, 12, 0, 1),
        ("missing", w.ACCESS_YES, 60, 12, None, None),
        ("short", None, None, 1, 1, 0),
        ("short_entry", w.ACCESS_YES, 89, 1, 1, 0),
    ],
)
def test_access_evidence_and_counter_availability_vary_independently(
    kind, observed, entry, span, farm, delta
):
    _, _, after = endpoint_case(kind)
    x = after["access"]
    assert (after["checks"][1]["observed"], x["t"], x["end"] - x["start"]) == (
        observed,
        entry,
        span,
    )
    assert (after["farm"], x["last_hits"]) == (farm, delta)
