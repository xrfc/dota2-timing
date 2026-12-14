"""Observation audits on synthetic waves with unchanged #90 labels."""

from copy import deepcopy

import pytest
from test_whole_wave_review import first, original

from dota_items.data import whole_wave_review as wave
from dota_items.data.wave_observation import diagnose


def grade(frames, opposing=None):
    before = first(frames)
    index = wave.prepare_followup(2, frames, frames if opposing is None else opposing)
    return before, wave.grade_wave(before, frames, index=index), index


def far(frames):
    for t in range(60, 90):
        if frames[t]["heroes"]:
            frames[t]["heroes"][0]["x"] -= 2500


@pytest.mark.parametrize("positive", [True, False])
def test_full_window_keeps_both_classes_without_modifying_inputs(positive):
    frames = original()
    if not positive:
        far(frames)
    args = grade(frames)
    before = deepcopy(args)
    result = diagnose(*args)
    assert before == args
    assert result == {
        "meeting": {"reason": None, "flags": []},
        "access": {
            "reason": None,
            "flags": [],
            "complete": True,
            "last_hits": 1,
            "touch_t": 60 if positive else None,
            "window_seconds": 12,
        },
    }
    assert args[1]["checks"][1]["observed"] == (wave.ACCESS_YES if positive else wave.ACCESS_NO)


@pytest.mark.parametrize(
    "gap,reason",
    [("hero", "actor_unobserved"), ("creeps", "enemy_unobserved"), ("clock", "missing_frame")],
)
@pytest.mark.parametrize("positive", [True, False])
def test_any_single_gap_even_at_last_snapshot_preserves_asymmetry(positive, gap, reason):
    frames = original()
    if not positive:
        far(frames)
    if gap == "hero":
        frames[72]["heroes"] = frames[72]["heroes"][1:]
    elif gap == "creeps":
        # Keep old enemy creep in view. It cannot supply the new wave's evidence.
        frames[72]["creeps"] = frames[72]["creeps"][:2]
    else:
        del frames[72]
    args = grade(frames)
    detail = diagnose(*args)["access"]
    assert args[1]["checks"][1]["observed"] == (wave.ACCESS_YES if positive else None)
    assert detail["flags"] == [reason] and detail["complete"] is False
    assert detail["reason"] == (None if positive else reason)
    assert detail["last_hits"] == (1 if gap == "creeps" else None)


def test_missing_counter_does_not_mean_zero_or_incomplete_tracking():
    frames = original()
    frames[72]["heroes"][0]["lh"] = None
    result = diagnose(*grade(frames))["access"]
    assert result["complete"] and result["reason"] is None
    assert result["last_hits"] is None
    frames[72]["heroes"][0]["lh"] = 11
    assert diagnose(*grade(frames))["access"]["last_hits"] == 0


def test_confirmed_death_never_converts_unknown_to_negative():
    frames = original()
    far(frames)
    frames[62]["heroes"] = []
    args = grade(frames)
    for other in (None, set(), {(73, "core")}, {(62, "support")}):
        assert diagnose(*args, deaths=other)["access"]["reason"] == "actor_unobserved"
    detail = diagnose(*args, deaths={(62, "core")})["access"]
    assert detail["reason"] == "actor_dead" and detail["touch_t"] is None
    assert args[1]["checks"][1]["observed"] is None
    with pytest.raises(ValueError, match="Dead and living"):
        diagnose(*args, deaths={(61, "core")})


def late_frames():
    frames = original()
    for t in range(60, 85):
        frames[t]["creeps"] = deepcopy(frames[59]["creeps"])
    return frames


def test_truncated_window_keeps_positive_and_all_gap_flags():
    frames = late_frames()
    args = grade(frames)
    result = diagnose(*args)["access"]
    assert result["touch_t"] == 85 and result["window_seconds"] == 4
    assert result["flags"] == ["window_truncated"] and not result["complete"]
    assert result["reason"] is None
    far(frames)
    frames[87]["heroes"] = []
    frames[88]["heroes"] = []
    frames[88]["creeps"] = []
    del frames[89]
    args = grade(frames)
    result = diagnose(*args, deaths={(87, "core")})["access"]
    assert result["touch_t"] is None and result["reason"] == "actor_dead"
    assert set(result["flags"]) == {
        "actor_dead",
        "window_truncated",
        "actor_unobserved",
        "enemy_unobserved",
        "missing_frame",
    }
    assert args[1]["checks"][1]["observed"] is None


@pytest.mark.parametrize("ours,theirs", [(False, True), (True, False), (False, False)])
def test_birth_proof_unavailable_is_separate_from_access_window(ours, theirs):
    frames = original()
    enemy = deepcopy(frames)
    if not ours:
        frames[30]["creeps"] = []
    result = diagnose(*grade(frames, enemy if theirs else []))
    expected = []
    if not ours:
        expected.append("own_cohort_unverified")
    if not theirs:
        expected.append("enemy_cohort_unverified")
    assert result["meeting"] == {"reason": expected[0], "flags": expected}
    assert result["access"]["reason"] == "meeting_unverified"
    assert result["access"]["complete"] is None
    assert result["access"]["window_seconds"] is None


@pytest.mark.parametrize(
    "scenario,reason",
    [
        ("early", "meeting_at_or_before_anchor"),
        ("boundary", "contact_without_prior_separation"),
        ("short", "contact_not_sustained"),
        ("far", "no_contact_observed"),
        ("no_pair", "no_joint_observation"),
    ],
)
def test_distinguish_unverified_meetings(scenario, reason):
    frames = original()
    opponent = deepcopy(frames)
    if scenario == "early":
        for t, source in zip((35, 36, 37), (59, 60, 61), strict=True):
            frames[t]["creeps"] = deepcopy(frames[source]["creeps"])
    elif scenario == "boundary":
        del frames[59]
    elif scenario == "short":
        for t in range(61, 90):
            frames[t]["creeps"] = deepcopy(frames[59]["creeps"])
    elif scenario == "far":
        for t in range(60, 90):
            frames[t]["creeps"] = deepcopy(frames[59]["creeps"])
    else:
        for frame in frames:
            frame["creeps"] = [c for c in frame["creeps"] if not c["id"].startswith("b")]
    result = diagnose(*grade(frames, opponent))
    assert result["meeting"]["reason"] == reason
    if scenario == "boundary":
        assert "missing_frame" in result["meeting"]["flags"]
    assert result["access"]["reason"] == "meeting_unverified"


def test_prediction_missing_is_not_unobserved_outcome():
    frames = original()
    frames[40]["creeps"][0]["max_hp"] = None
    frames[65]["heroes"] = []
    args = grade(frames)
    result = diagnose(*args)
    assert result["meeting"]["reason"] == result["access"]["reason"] == "missing_prediction"
    assert result["access"]["flags"] == ["actor_unobserved", "missing_prediction"]
    assert args[1]["checks"][1]["observed"] == wave.ACCESS_YES
    far(frames)
    result = diagnose(*grade(frames))
    assert result["access"]["reason"] == "actor_unobserved"


@pytest.mark.parametrize(
    "field",
    ["id", "actor", "team", "match", "time", "launch", "clock", "checks", "after", "cohort"],
)
def test_stale_or_unrelated_record_rejected(field):
    before, after, index = grade(original())
    if field == "team":
        index["team"] = 3
    elif field == "time":
        after["end"] -= 1
    elif field == "launch":
        before[field] += 1
    elif field == "checks":
        after["checks"][0]["verdict"] = "contradicted"
    elif field == "after":
        after["access"]["last_hits"] += 1
    elif field == "cohort":
        after["cohorts"]["enemy"] = {}
    elif field == "clock":
        index["frames"][65]["t"] = 64
    elif field == "match":
        after["match"] = 7
    else:
        before[field] = "different"
    with pytest.raises(ValueError):
        diagnose(before, after, index)
