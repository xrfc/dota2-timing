"""Evidence for static arrival errors, kept separate from outcome prediction."""

import json
from copy import deepcopy
from dataclasses import replace

import pytest
from test_whole_wave_review import original

from dota_items.data import whole_wave_review as wave
from dota_items.data.wave import forecast as audit
from dota_items.workflow import lane_forecast_cases as cases
from dota_items.workflow import wave_geometry as run


def scene(*, x=4000, entry=60, missing=None, meeting=True):
    frames = original()
    for f in frames:
        hero = f["heroes"][0]
        for creep in f["creeps"]:
            creep["kind"] = "melee"
        hero["x"] = x if f["t"] <= 40 else 4560 if f["t"] >= entry else 4559
        if f["t"] == missing:
            f["heroes"] = []
    views = {2: frames, 3: frames if meeting else []}
    packets, _ = cases.blind_wave(1, views)
    packet = next(p for p in packets if p["t"] == 40)
    index = wave.prepare_followup(2, views[2], views[3])
    after = wave.grade_wave(packet["before"], (), index=index)
    label = cases._labels(packet, after, index, None)["access"]
    return packet, after, label


@pytest.mark.parametrize("t", [60, 61, 72])
def test_original_distance_and_registered_entry_bound_are_separate(t):
    args = scene(entry=t)
    saved = deepcopy(args)
    row = audit.measure(*args)
    assert args == saved
    assert row.delay == t - 60 and row.outcome == "reached" and row.expected == 0
    assert row.required == row.displacement == 560
    result = audit.summarize([row])
    assert result["missed"]["at_meeting"]["cases"] == int(t == 60)
    assert result["missed"]["later"]["cases"] == int(t > 60)
    assert result["paired_to_always_reached"]["static"]["lost_reached"] == 1


def test_arrival_can_be_observed_even_if_the_full_window_is_not():
    positive = audit.measure(*scene(entry=65, missing=64))
    assert positive.outcome == "reached" and not positive.complete
    unknown = audit.measure(*scene(entry=73, missing=64))
    assert unknown.outcome == "access_unknown" and not unknown.controls
    absent = audit.measure(*scene(meeting=False))
    assert absent.outcome == "meeting_unknown" and absent.complete is None
    result = audit.summarize([unknown])
    assert result["missed"]["all"]["mean_displacement"] is None
    assert result["paired_to_always_reached"]["static"]["accuracy_delta_match_mean"] is None
    negative = audit.measure(*scene(entry=73))
    assert negative.outcome == "outside" and negative.complete


def test_rounding_is_not_used_to_decide_at_950():
    near = audit.measure(*scene(x=4075))
    far = audit.measure(*scene(x=4074.75))
    assert near.boundary and far.boundary
    assert near.expected == 1 and near.required is None and far.expected == 0


def test_same_match_duplicates_and_match_equal_weight():
    lost = audit.measure(*scene())
    extra = replace(lost, key=(1, 2, 70))
    corrected = replace(audit.measure(*scene(entry=73)), key=(2, 2, 40))
    result = audit.summarize([lost, extra, corrected])
    assert result["paired_to_always_reached"]["static"] == {
        "accuracy_delta_match_mean": 0.0,
        "corrected_outside": 1,
        "lost_reached": 2,
        "better_tied_worse": [1, 0, 1],
    }
    assert result["observed"]["reached"] == {"cases": 2, "matches": 1}
    assert '"core"' not in json.dumps(result)
    with pytest.raises(ValueError):
        audit.summarize([lost, lost])


@pytest.mark.parametrize(
    "mutation",
    [
        "point",
        "identity",
        "nonfinite",
        "duplicate",
        "missing",
        "side",
        "outside",
        "clock",
        "label",
        "control",
        "actor",
        "hash",
    ],
)
def test_mismatch_cannot_silently_change_the_denominator(mutation):
    packet, after, label = scene()
    shots = after["frames"]
    sample = next(f for f in shots if f["t"] == label["touch_t"])
    enemy = next(c for c in sample["creeps"] if c["id"] == after["access"]["enemy_id"])
    if mutation == "point":
        packet["geometry"]["point"]["x"] = 4000
    if mutation == "identity":
        after["cohorts"]["enemy"] = {}
    if mutation == "nonfinite":
        enemy["x"] = float("nan")
    if mutation == "duplicate":
        sample["creeps"].append(enemy)
    if mutation == "missing":
        shots.remove(sample)
    if mutation == "side":
        enemy["team"] = 2
    if mutation == "outside":
        enemy["x"] += 1
    if mutation == "clock":
        label["touch_t"] += 1
    if mutation == "label":
        label["observed"] = 0
    if mutation == "control":
        packet["guesses"]["access"]["motion"] = True
    if mutation == "actor":
        sample["heroes"] = []
    if mutation == "hash":
        after["fingerprint"] = "bad"
    with pytest.raises(ValueError):
        audit.measure(packet, after, label)


@pytest.mark.parametrize("prediction_x", [4000, 4075])
@pytest.mark.parametrize("mutation", ["touch", "sample", "member", "start", "end", "seconds"])
def test_both_confirmed_and_missed_entries_need_the_same_evidence(prediction_x, mutation):
    packet, after, label = scene(x=prediction_x)
    row = audit.measure(packet, after, label)
    assert row.outcome == "reached"
    assert (row.delay is None) == (prediction_x == 4075)
    if mutation == "touch":
        label["touch_t"] = float(label["touch_t"])
    if mutation == "sample":
        sample = next(f for f in after["frames"] if f["t"] == label["touch_t"])
        sample["t"] = float(sample["t"])
    if mutation == "member":
        after["cohorts"]["enemy"] = []
    if mutation in {"start", "end"}:
        after["access"][mutation] += 1
    if mutation == "seconds":
        label["window_seconds"] -= 1
    with pytest.raises(ValueError):
        audit.measure(packet, after, label)


@pytest.mark.parametrize("missing", [None, 64])
def test_without_touch_the_original_window_still_has_to_match(missing):
    packet, after, label = scene(entry=73, missing=missing)
    assert label["touch_t"] is None
    after["access"]["end"] -= 1
    with pytest.raises(ValueError, match="interval"):
        audit.measure(packet, after, label)


def test_missing_original_baseline_cannot_be_bypassed(monkeypatch):
    monkeypatch.setattr(run, "_replay", lambda workers, access_rows: ({}, []))
    with pytest.raises(ValueError):
        run.access()


@pytest.mark.parametrize(
    "change",
    [
        {"complete": 0},
        {"reason": "different"},
        {"reason": "meeting_unverified"},
        {"reason": None},
        {"complete": True},
    ],
)
def test_unknown_observations_cannot_be_reassigned_or_renamed(change):
    packet, after, label = scene(entry=73, missing=64)
    with pytest.raises(ValueError):
        audit.measure(packet, after, {**label, **change})


def test_publication_retains_both_types_of_unscored_decisions():
    folder = run.ROOT / "docs/acceptance"
    report = json.loads((folder / "wave-access-003.json").read_bytes())
    assert run.verify("access", report)["matches"] == 140
    baseline = json.loads((folder / "wave-history-003.json").read_bytes())
    assert report["historical_sha256"] == run.verify("historical", baseline)["sha256"]
    assert report["real_fits"] == 0 and report["development_only"]
    assert sum(r["cases"] for r in report["observed"].values()) == 2727
    assert sum(report["unknown_reasons"].values()) == 599
    assert report["scored"] == {"cases": 2128, "matches": 140}
    for k, r in report["observed"].items():
        assert sum(m[k]["cases"] for m in report["predictions"].values()) == r["cases"]
    lost = report["missed"]
    assert lost["all"]["cases"] == 401 == lost["at_meeting"]["cases"] + lost["later"]["cases"]
    assert report["predictions"]["outside"]["outside"]["cases"] == 56
    assert lost["all"]["original_position_in_radius"] == 78
    assert lost["all"]["mean_required"] <= lost["all"]["mean_displacement"]
    with pytest.raises(ValueError):
        run.verify("access", baseline)
