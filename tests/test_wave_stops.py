"""Synthetic propagation stops and cross-checks against public, anonymous denominators."""

import json
import runpy
import sys
from copy import deepcopy
from pathlib import Path

import pytest
from test_whole_wave_review import first, original, unit

from dota_items.data import whole_wave_review as wave
from dota_items.data.wave import forecast as wave_forecast
from dota_items.data.wave import history as wave_history
from dota_items.workflow import wave_geometry as run

ROOT = Path(__file__).resolve().parents[1]
REASONS = ("earlier_contact", "contact_at_deadline", "deadline_without_contact")


def test_lost_distance_matches_original_steps_including_exact_deadlines():
    waits = [None, 0, 0.499, 0.5, 10.49, 10.5, 48.5, 49]
    points = [-650, 0, 479.99, 480, 642.5, 2450.25, 9681]
    for a in points:
        for b in points:
            for own in waits:
                for enemy in waits:
                    left, right = 71.5 - a, 71.5 + b
                    midpoint, t, expired = wave_forecast._propagate(left, right, 71.5, own, enemy)
                    actual = wave_history._endpoint(left, right, 71.5, (own, enemy), t, expired)
                    assert actual == pytest.approx(midpoint, rel=0, abs=1e-9)
                    if a + b > 480 and (b - a) / 2 <= 425 * 2**0.5:
                        assert actual - 71.5 <= 425 * 2**0.5


def scene(shift, hp):
    frames = original()
    for f in frames:
        for u in f["creeps"][:2] + f["heroes"]:
            u["x"] += shift
        if f["t"] >= 52:
            for u in f["creeps"][2:]:
                u["x"] += shift + 900
    for u in frames[40]["creeps"]:
        u["hp"] = hp
    frames[40]["creeps"].append(unit("a0", 2, -398, -6112))
    before = first(frames)
    prediction = wave_forecast.predict(before, frames[:41])
    after = wave.grade_wave(before, frames, frames)
    return before, after, prediction


@pytest.mark.parametrize(("shift", "band"), [(555, "near"), (1255, "ahead")])
def test_same_predicted_time_and_shift_do_not_identify_contact(shift, band):
    old = []
    for hp, reason in [(96, "contact_at_deadline"), (99, "deadline_without_contact")]:
        row = scene(shift, hp)
        control = row[2]["features"]["mechanism"]
        assert control["mechanism_blocked_eta"] == 49 and control["mechanism_shift"] == 0
        assert row[1]["meeting"]["shift"] > 425 and row[1]["meeting"]["t"] == 60
        old.append(wave_history.summarize([row]))
        copy = deepcopy(row)
        report = wave_history.summarize_stops(iter([row]))
        assert copy == row
        assert report["bands"][band] == report["bands"]["near_ahead"]
        selected = report["bands"][band]
        assert selected[reason] == selected["all"]
        assert selected[reason]["predicted_when_push"] == [1, 0, 0]
        assert (
            selected[reason]["mean_wait_effect_when_push"]
            == -selected[reason]["mean_initial_when_push"]
        )
        assert selected["earlier_contact"]["largest_shift_when_push"] is None
        assert selected[reason]["missed_push_matches"] == 1
    assert old[0] == old[1]


def test_original_unknown_stays_in_selection():
    frames = original()
    before = first(frames)
    pred = wave_forecast.predict(before, frames[:41])
    row = before, wave.grade_wave(before, frames, []), pred
    groups = wave_history.summarize_stops([row])["bands"]["all"]
    assert groups["earlier_contact"]["unknown"] == groups["all"]["selected"] == 1
    assert groups["all"]["mean_initial_when_push"] is None
    assert groups["all"]["predicted_when_push"] == [0, 0, 0]
    with pytest.raises(ValueError, match="duplicated"):
        wave_history.summarize_stops([row, row])


def test_projected_contact_uses_a_different_metric_than_frozen_label():
    a, b = unit("a", 2, 0, 0), unit("b", 3, 1000, -500)
    left, right = (wave_forecast._axis(u, 2) for u in (a, b))
    assert wave_forecast._propagate(left, right, 0, None, None) == (250, 0.5, 0)
    assert wave._d(a, b) - 2 * wave_forecast.MARCH * 0.5 > wave.CONTACT


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("censored", 0),
        ("censored", True),
        ("censored", 2),
        ("blocked_eta", 48.5),
        ("blocked_eta", 47.25),
        ("blocked_eta", 0),
        ("own_block_s", 50),
        ("enemy_block_s", -1),
        ("shift", 0.1),
        ("enemy_distance", float("inf")),
        ("enemy_distance", 2345),
        ("own_progress", 9999),
        ("own_distance", None),
        ("blocked_eta", float("nan")),
    ],
)
def test_modified_control_cannot_enter_a_stop_group(field, bad):
    row = scene(555, 99)
    row[2]["features"]["mechanism"]["mechanism_" + field] = bad
    with pytest.raises(ValueError):
        wave_history.summarize_stops([row])


def test_require_original_historical_artifact_before_diagnosing(monkeypatch):
    monkeypatch.setattr(run, "_replay", lambda workers: ({}, []))
    monkeypatch.setattr(run, "verify", lambda cohort, report: {"sha256": "0" * 64})
    monkeypatch.setattr(wave_history, "summarize_stops", lambda _: pytest.fail("unverified"))
    with pytest.raises(ValueError, match="original"):
        run.stops(1)


@pytest.mark.parametrize("mode", ["stops", "historical", "public"])
def test_cli_rejects_changed_sources_without_leaking_paths(mode, monkeypatch, capsys):
    def problem(*args):
        raise ValueError("PRIVATE-FILENAME")

    tool = ROOT / "scripts/diagnose_wave_geometry.py"
    monkeypatch.setattr(run, mode, problem)
    monkeypatch.setattr(sys, "argv", [str(tool), mode])
    with pytest.raises(SystemExit) as stop:
        runpy.run_path(str(tool), run_name="__main__")
    result = capsys.readouterr()
    assert stop.value.code == 2 and not result.out and "PRIVATE" not in result.err
    assert ("30 场" if mode == "public" else "140 场") in result.err


def test_public_counts_do_not_need_private_games():
    folder = ROOT / "docs/acceptance"
    control = json.loads((folder / "wave-history-003.json").read_bytes())
    result = json.loads((folder / "wave-stops-003.json").read_bytes())
    assert run.verify("stops", result)["matches"] == 140
    assert result["historical_sha256"] == run.verify("historical", control)["sha256"]
    assert result["development_only"] and result["build"] == 6999 and result["real_fits"] == 0
    assert result["sources"] == control["sources"]
    assert result["classes"] == control["classes"] and result["deadline_s"] == 49
    merged = result["bands"]["near_ahead"]
    assert merged["all"]["projection_at_selection"]["initial_at_most_threshold"] == 2559
    assert merged["all"]["projection_when_push"]["initial_at_most_threshold"] == 521
    total = result["bands"]["all"]["all"]
    assert total["projection_when_push"] == {
        "already_close": 0,
        "initial_at_most_threshold": 539,
        "initial_above_threshold": 106,
    }
    assert total["predicted_when_push"] == [492, 85, 68]
    assert merged["all"]["actual_push_matches"] == 139
    assert merged["all"]["by_match"]["legacy"]["correct_matches"] == 113
    assert merged["all"]["by_match"]["legacy"]["macro_push_recall"] == pytest.approx(0.4954008222)
    assert merged["all"]["by_match"]["mechanism"]["macro_push_recall"] == 0
    assert merged["earlier_contact"]["actual_push"] == 516
    assert merged["deadline_without_contact"]["actual_push"] == 5
    assert merged["contact_at_deadline"]["by_match"]["mechanism"]["macro_push_recall"] is None
    for name, group in result["bands"].items():
        all_stops = group["all"]
        for key in (
            "selected",
            "scored",
            "unknown",
            "actual_push",
            "legacy_correct_push",
            "predicted_push_at_selection",
        ):
            assert sum(group[s][key] for s in REASONS) == all_stops[key]
        for part in group.values():
            for key, total in [
                ("projection_at_selection", "selected"),
                ("projection_when_push", "actual_push"),
            ]:
                counts = part[key]
                assert sum(counts.values()) == part[total]
                pushes = (
                    part["predicted_push_at_selection"]
                    if total == "selected"
                    else part["predicted_when_push"][1]
                )
                assert pushes <= counts["initial_above_threshold"] + counts["already_close"]
            assert part["selected"] == part["scored"] + part["unknown"]
            assert sum(part["predicted_when_push"]) == part["actual_push"]
            assert part["missed_push_matches"] <= part["actual_push_matches"] <= part["actual_push"]
            if part["actual_push"]:
                assert part["mean_initial_when_push"] + part[
                    "mean_wait_effect_when_push"
                ] == pytest.approx(part["mean_shift_when_push"])
        if name == "near_ahead":
            assert all_stops["actual_push"] == 521 and all_stops["legacy_correct_push"] == 271
            assert all_stops["predicted_when_push"] == [453, 0, 68]
            continue
        original_group = control["overall"] if name == "all" else control["bands"][name]
        for key in ("selected", "scored", "unknown"):
            assert all_stops[key] == original_group[key]
        models = original_group["models"]
        assert all_stops["legacy_correct_push"] == models["legacy"]["confusion"][1][1]
        assert all_stops["predicted_when_push"] == models["mechanism"]["confusion"][1]
