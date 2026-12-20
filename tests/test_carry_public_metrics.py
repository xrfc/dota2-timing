"""Reconcile the pinned aggregates, then inject failures entirely in memory."""

import json
import socket
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path

import pytest

from dota_items.data.wave import history as wave_comparison
from dota_items.storage import json_bytes
from dota_items.workflow import carry_public_metrics as metrics
from scripts import verify_carry_public as cli

SCRIPT = metrics.ROOT / "scripts" / "verify_carry_public.py"
TABLES = {k: metrics.ROOT / "docs" / "acceptance" / f"{k}.json" for k in metrics.PINS}
PAGES = {k: metrics.ROOT / "docs" / f"{k}.md" for k in metrics.PAGES}
ALLOWED = {*TABLES.values(), *PAGES.values()}


@pytest.fixture
def guarded(monkeypatch):
    reads = Counter()
    original = Path.open

    def guard(path, mode="r", *args, **kwargs):
        assert path in ALLOWED and mode == "rb"
        reads[path] += 1
        return original(path, mode, *args, **kwargs)

    def fail(*args, **kwargs):
        pytest.fail("No archive, pilot, training, network or old pipeline needed")

    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--metrics"])
    monkeypatch.setattr(Path, "open", guard)
    monkeypatch.setattr(Path, "iterdir", fail)
    monkeypatch.setattr(Path, "glob", fail)
    monkeypatch.setattr(socket.socket, "connect", fail)
    monkeypatch.setattr(cli, "_checks", fail)
    return reads


@pytest.fixture
def report(guarded):
    return metrics.report(SCRIPT)


def test_immutable_registry_and_cli_are_reproducible(guarded, capsysbinary):
    cli.main()
    raw = capsysbinary.readouterr()
    assert raw.err == b"" and guarded == Counter(ALLOWED)
    report = json.loads(raw.out)
    assert raw.out == json_bytes(metrics.report(SCRIPT))
    assert report["schema"] == "carry-public-metrics/1"
    assert report["development_only"] and report["real_fits"] == 0
    assert len(report["artifacts"]) == 15
    assert set(report["checked_rows"]) == set(PAGES)
    assert sum(report["checked_rows"].values()) == 24
    assert len(report["metrics"]) == 32
    for key, row in report["metrics"].items():
        assert row["metric_id"] == key
        assert row["value"] == row["numerator"] / row["denominator"]
        assert row["missing_count"] == sum(row["exclusion_reasons"].values())
        assert row["interpretation"] and row["limitations"]
        assert row["unit"] == "fraction"
        assert row["source_artifact"][0].endswith("/" + row["experiment_id"] + ".json")
        for path in row["source_artifact"]:
            assert report["artifacts"][path]["sha256"] == metrics.PINS[Path(path).stem]
        if key.startswith("shots."):
            assert row["build"] == {"7011": 7, "7014": 9, "7015": 1, "7016": 13}
            assert row["patch"] is None and "30 场" in row["dataset_scope"]
        else:
            assert row["build"] == {"6999": 140} and row["patch"] == "7.42a"
            assert "140 场" in row["dataset_scope"]


def test_target_and_player_denominators_remain_separate(report):
    m = report["metrics"]
    assert m["last_hit.total"]["numerator"] == 466
    assert m["last_hit.increase"]["numerator"] == 471
    assert m["last_hit.increase"]["lower_bound_only"] == 5
    assert m["last_hit.increase"]["missing_count"] == 20
    assert m["self_preservation.precision"]["confusion"] == dict(tp=14, fp=39, fn=11, tn=427)
    assert m["self_preservation.precision"]["value"] == 14 / 53
    assert m["self_preservation.recall"]["value"] == 14 / 25
    for key, n in zip(
        (
            "window_target",
            "arrival_tick",
            "arrival_tick_in_cohort",
            "arrival_tick_contained_in_cohort",
        ),
        (45, 3, 2, 0),
        strict=True,
    ):
        assert m["links." + key]["value"] == n / 491
    assert m["role.proxy"]["value"] == 38418 / 84000
    assert m["role.front"]["value"] == 10316 / 84000
    assert m["player.located"]["value"] == 378793 / 420000
    assert m["player.located"]["match_slots"] == 1400
    assert m["player.located"]["located_runs"] == 2699
    assert m["player.located"]["fully_located_slots"] == 428
    assert m["player.located"]["samples_per_slot"] == 300
    assert m["player.located"]["exclusion_reasons"] == {"dead": 37578, "dying": 3629}
    for h, n in [(6, 362768), (8, 357494), (20, 326887), (30, 303036)]:
        w = m[f"player.continuous_{h}"]
        assert w["points"] == h + 1
        assert w["value"] == n / (1400 * (300 - h))
    assert m["shots.damage_scored"]["value"] == 1440 / 5184
    assert m["shots.credited_death"]["value"] == 429 / 5184
    assert m["shots.both_given_damage_scored"]["value"] == 10 / 1440
    assert m["shots.both_given_credited_death"]["value"] == 10 / 429


def test_midgame_label_exclusion_and_gate_are_retained(report):
    m = report["metrics"]
    assert m["route.known"]["value"] == 937 / 2074
    assert m["outcomes.both.all"]["value"] == 2041 / 2074
    assert m["outcomes.both.unknown_route"]["value"] == 1116 / 1137
    assert m["income.observed"]["numerator"] == 2051
    for name, n, gain, passed in [
        ("income_creep_30", 927, 6.74, True),
        ("income_neutral_30", 927, 0.75, False),
        ("risk_death_30", 2046, 2.68, False),
    ]:
        row = m["support." + name]
        assert row["value"] == n / 2074 and row["missing_count"] == 2074 - n
        model = row["original_sequence"]
        assert round(model["relative_improvement"] * 100, 2) == gain
        assert model["eligible"] is passed
        assert bool(model["reasons"]) is not passed


def test_paired_binary_reference_and_mechanism_are_posthoc(report):
    w = report["wave_comparison"]
    r = w["overall"]["rules"]
    assert w["overall"]["unscored_rate"] == 459 / 2727
    a = w["position_only"]
    assert a["posthoc"] and a["by_side"] is None
    assert a["published_equal_match_binary_accuracy"] is None
    assert a["push_only"]["confusion"] == [[1612, 11], [521, 124]]
    assert r["mechanism"]["push_only"]["confusion"] == [[1618, 5], [560, 85]]
    c = w["change"]
    assert c["fixed"] == 6 and c["broken"] == 39
    assert c["both_correct"] == 1697 and c["both_wrong"] == 526
    assert c["dropped_by_actual_hold_or_retreat"] == {
        "hold": [3, 0],
        "push": [39, 0],
        "retreat": [3, 0],
    }
    assert c["unscored_retained"] == 23 and c["unscored_removed"] == 10
    assert c["precision_gain"] == pytest.approx(85 / 90 - 124 / 135)
    assert c["recall_gain"] == pytest.approx(-39 / 645)
    assert c["accuracy_gain"] == pytest.approx(-33 / 2268)
    assert c["balanced_accuracy_gain"] == pytest.approx((6 / 1623 - 39 / 645) / 2)
    assert c["behind_actual_push_matches"] == {"hit_only": 49, "hit_and_miss": 16, "miss_only": 20}
    assert w["missed"] == {"initially_blocked": 539, "all": 560, "other": 21}
    assert report["metrics"]["wave.blocked"]["value"] == 539 / 560
    assert report["metrics"]["wave.mechanism.precision"]["selected_alerts"] == 113
    assert report["metrics"]["wave.position.precision"]["selected_alerts"] == 168


def test_ternary_and_equal_match_weights_and_strata_stay_distinct(report):
    w = report["wave_comparison"]
    new = w["overall"]["rules"]["mechanism"]
    assert new["directions"]["accuracy"] == 1118 / 2268
    assert new["directions"]["balanced_accuracy"] == pytest.approx(
        (717 / 970 + 85 / 645 + 316 / 653) / 3
    )
    assert new["published_equal_match_direction_accuracy"] == pytest.approx(0.49177596857)
    assert w["published_equal_match_push_recall"]["mechanism"][
        "macro_push_recall"
    ] == pytest.approx(0.12973336)
    for group, tp, fp, fn in [("dire", 55, 3, 268), ("radiant", 30, 2, 292)]:
        r = w["sides"][group]["rules"]["mechanism"]["push_only"]["by_class"]["push"]
        assert (r["tp"], r["fp"], r["fn"]) == (tp, fp, fn)
    for group, blocked, missed in [("behind", 18, 21), ("near", 308, 0), ("ahead", 213, 0)]:
        g = w["bands"][group]
        assert g["initially_blocked_pushes"] == blocked
        assert g["other_missed_pushes"] == missed
        if group != "behind":
            p = g["rules"]["mechanism"]["push_only"]["by_class"]["push"]
            assert p["precision"] is None and p["recall"] == 0


def _failure(capsys):
    with pytest.raises(SystemExit) as result:
        cli.main()
    io = capsys.readouterr()
    assert result.value.code == 2 and io.out == "" and "公开指标核对失败" in io.err
    assert str(metrics.ROOT) not in io.err
    return io.err


@pytest.mark.parametrize("name", list(TABLES))
def test_a_one_byte_change_never_keeps_a_public_metric(name, guarded, monkeypatch, capsys):
    read = metrics.read_source_bytes
    monkeypatch.setattr(
        metrics, "read_source_bytes", lambda p: read(p) + (b" " if p == TABLES[name] else b"")
    )
    assert name in _failure(capsys)


@pytest.mark.parametrize(
    ("name", "field"),
    [
        ("lane-decision-assessment", "438 | 53 | 0 | 491"),
        ("carry-case-links", "45 | 38"),
        ("carry-transition", "189610 | 378793"),
        ("review-q17", "230 | 2 | 5"),
        ("review-742a-study", "6.74%"),
        ("carry-motion", "10 | 1430"),
        ("wave-geometry", "94.44%"),
        ("current-status", "42.32%、42.46%、49.18%"),
    ],
)
def test_changed_document_rows_are_caught(name, field, guarded, monkeypatch, capsys):
    read = metrics.read_source_bytes

    def altered(path):
        data = read(path)
        return data.replace(field.encode(), b"changed") if path == PAGES[name] else data

    monkeypatch.setattr(metrics, "read_source_bytes", altered)
    assert name in _failure(capsys)


@pytest.mark.parametrize(
    "path",
    [
        SCRIPT,
        SCRIPT.parent,
        metrics.ROOT / "docs",
        metrics.ROOT / "docs/acceptance",
        *sorted(ALLOWED),
    ],
)
def test_no_aliased_paths_read_even_one_report(path, guarded, monkeypatch, capsys):
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda p: p == path or original(p))
    _failure(capsys)
    assert not guarded


def test_different_checkout_and_missing_input(guarded, monkeypatch, capsys):
    with pytest.raises(ValueError):
        metrics.report(metrics.ROOT / "copy" / SCRIPT.name)
    monkeypatch.setattr(Path, "is_file", lambda p: p != PAGES["current-status"])
    _failure(capsys)
    assert not guarded


def test_cross_table_conflicts_cannot_become_paired_improvements(guarded):
    inputs = [
        json.loads(p.read_bytes())
        for p in (
            TABLES[metrics.HISTORY],
            TABLES[metrics.DIRECTIONS],
            TABLES[metrics.STOPS],
            TABLES[metrics.THRESHOLDS],
        )
    ]
    cases = [
        (0, ("classes", 0), "push"),
        (1, ("matches",), 30),
        (1, ("build",), 7011),
        (2, ("development_only",), False),
        (3, ("real_fits",), 1),
        (0, ("sides", "radiant", "models", "mechanism", "confusion", 0, 2), 149),
        (1, ("by_actual", "hold", "fixed"), 100),
        (1, ("by_actual", "push", "legacy_by_mechanism", 1, 1), 18),
        (1, ("models", "mechanism", "unscored_predictions", 1), 22),
        (2, ("bands", "near", "all", "predicted_push_at_selection"), 1),
        (2, ("bands", "behind", "all", "projection_at_selection", "already_close"), 1),
        (0, ("bands", "near", "reinforcement", "enemy_observed"), 1),
        (3, ("by_front", "behind", "observed_push_above_required"), 84),
    ]
    for idx, keys, value in cases:
        changed = deepcopy(inputs)
        item = changed[idx]
        for key in keys[:-1]:
            item = item[key]
        item[keys[-1]] = value
        with pytest.raises(ValueError):
            wave_comparison.published(*changed)
