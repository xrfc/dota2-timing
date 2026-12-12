"""Published meeting tables and synthetic calibration examples only."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from dota_items.modeling.awareness import wave_metric_audit as audit


@pytest.fixture
def public():
    folder = Path("docs/acceptance")
    return tuple(
        json.loads((folder / f"{name}-001.json").read_text(encoding="utf-8"))
        for name in ("lane-forecast-pilot", "wave-state-ablation")
    )


def test_public_meeting_calibrations_and_frequency(public):
    original = deepcopy(public)
    report = audit.summarize(*public)
    assert public == original
    assert json.loads(json.dumps(report, allow_nan=False)) == report
    assert report["classes"] == ["hold", "push", "retreat"]
    first, second = report["pilot"], report["ablation"]
    assert (report["calibrations"], first["calibrations"], second["calibrations"]) == (41, 5, 36)
    assert (first["methods"], first["controls"]) == (16, 10)
    assert first["descriptive_passes"]["accuracy"] == ["lr_state"]
    high = first["primary_highest_bin"]
    assert high["rows"] == 122 and high["match_weight"] == pytest.approx(0.28166562167)
    assert high["match_weight"] != high["rows"] / 455
    assert (high["observed"], high["predicted"]) == pytest.approx((0.60923534, 0.90850459))
    freq = report["frequency"]
    assert freq["shared_by_sides"] is True
    assert list(map(sum, freq["heldout_support"])) == [90, 99, 94, 94, 78]
    assert freq["micro_brier"] == pytest.approx(0.654132308696423)
    assert freq["micro_ece"] == pytest.approx(0.00008369747279862)
    assert {"general_micro_ece", "general_brier", "paired_game_bootstrap"} <= set(
        report["not_reconstructed"]
    )


def test_public_pairing_scopes_and_descriptive_gates(public):
    report = audit.summarize(*public)
    scopes = report["scopes"]
    assert [(s["selected"], s["scored"], s["unknown"], s["actual"]) for s in scopes.values()] == [
        (567, 455, 112, [200, 131, 124]),
        (290, 235, 55, [102, 68, 65]),
        (277, 220, 57, [98, 63, 59]),
    ]
    a2 = scopes["overall"]["A2"]
    assert a2["predicted"] == [449, 4, 2] and a2["correct"] == [196, 1, 0]
    assert a2["match_ece"] == pytest.approx(0.006647087618)
    a = report["ablation"]
    assert a["by_reference"] == dict(vs_A0=36, vs_simple=36, vs_A1=3, vs_A2=3)
    assert (a["comparisons"], a["intervals"], a["self_comparisons"]) == (78, 156, 3)
    assert a["separate_side_intervals"] == 2
    net = a["accuracy_net_correct"]
    assert [net[f"vs_simple_{s}"]["A0"] for s in ("overall", "radiant", "dire")] == [28, 6, 22]
    radiant = public[1]["arms"]["A0"]["radiant"]["vs_simple"]
    assert radiant["accuracy"]["gain"] < 0 < radiant["accuracy"]["micro_gain"]
    assert net["vs_A0_overall"]["A3"] == 29 - 32
    assert net["vs_A1_overall"]["A3"] == 52 - 25
    passed = a["descriptive_passes"]
    assert passed["vs_A0_overall"] == {"accuracy": [], "brier": []}
    assert passed["vs_A1_overall"] == {"accuracy": ["A3"], "brier": ["A3"]}
    assert passed["vs_simple_radiant"]["accuracy"] == []
    assert "A3" in passed["vs_simple_dire"]["accuracy"]


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("0 development_only", False),
        ("1 source results_sha256", "unbound"),
        ("0 tasks meeting choices 1 train_counts 0", 164),
        ("0 tasks meeting choices 0 brier", "shrunk"),
        ("0 tasks meeting references brier calibration micro_ece", 0),
        ("0 tasks meeting primary_calibration bins 0 predicted", 0),
        ("0 tasks meeting primary_calibration bins 4 match_weight", 122 / 455),
        ("0 tasks meeting methods lr_state accuracy passed", False),
        ("0 tasks meeting methods lr_mechanism accuracy paired broken", True),
        ("1 diagnostics classes", ["hold", "retreat", "push"]),
        ("1 diagnostics sides radiant actual 1", 67),
        ("1 diagnostics sides dire models lr_state recall 2", 0),
        ("1 diagnostics paired brier dire_minus_radiant", 0),
        ("1 arms A2 overall calibration bins 2 observed", 0.4),
        ("1 arms A3 dire vs_A2 brier threshold_met", False),
        ("1 arms A3 radiant vs_A0 accuracy wins", 1),
        ("1 arms A3 overall vs_A1 accuracy interval", [0.5, 0.1]),
        ("1 arms A0 radiant vs_A0 brier interval", [-0.01, 0.01]),
        ("1 arms A4 overall vs_simple brier folds 0", float("nan")),
        ("1 arms D_actor overall rows", 456),
    ],
)
def test_public_inconsistencies_are_rejected(public, path, value):
    row = public
    *parents, key = [int(k) if k.isdigit() else k for k in path.split()]
    for part in parents:
        row = row[part]
    row[key] = value
    with pytest.raises(ValueError):
        audit.summarize(*public)


def test_missing_extra_comparison_and_invalid_side_partition(public):
    _, ablation = public
    row = ablation["arms"]["A3"]["overall"]
    extra = row.pop("vs_A2")
    with pytest.raises(ValueError, match="inventory"):
        audit.summarize(*public)
    row["vs_A2"] = extra
    # Preserve global counts, hits and net improvement while breaking the side partition.
    pair = extra["paired"]
    pair["both_correct"] += 1
    pair["both_wrong"] += 1
    pair["fixed"] -= 1
    pair["broken"] -= 1
    with pytest.raises(ValueError, match="side paired"):
        audit.summarize(*public)


def test_aggregate_hit_totals_cannot_override_true_classes():
    old = dict(confusion=[[1, 0, 0], [1, 0, 0], [1, 0, 0]])
    new = dict(confusion=[[0, 1, 0], [0, 1, 0], [0, 1, 0]])
    pair = dict(both_correct=1, both_wrong=2, fixed=0, broken=0)
    with pytest.raises(ValueError, match="paired counts"):
        audit._paired(pair, old, new)


def test_equal_match_bins_scores_and_counts_do_not_determine_micro_ece():
    # Game one has one hold. Game two has two pushes. Only probabilities differ.
    def score(first, second):
        scores = (first, second, second)
        assert all(sum(p) == 100 and 60 <= p[0] < 80 for p in scores)
        # Both versions always predict hold. Each per-row Brier is unchanged.
        losses = [
            sum((v - 100 * (k == y)) ** 2 for k, v in enumerate(p))
            for y, p in zip((0, 1, 1), scores, strict=True)
        ]
        confidence = (first[0] + second[0]) / 200
        micro_ece = abs(sum(p[0] for p in scores) - 100) / 300
        bins = [
            dict(
                lower=i / 5,
                upper=(i + 1) / 5,
                rows=0,
                match_weight=0,
                predicted=None,
                observed=None,
            )
            for i in range(5)
        ]
        bins[3].update(rows=3, match_weight=1, predicted=confidence, observed=0.5)
        data = dict(target="top_label", bins=bins, ece=abs(confidence - 0.5))
        audit._calibration(dict(data, micro_ece=micro_ece), 3, 0.5)
        return (data, losses), micro_ece

    a, x = score((62, 16, 22), (65, 6, 29))
    b, y = score((66, 2, 32), (61, 5, 34))
    assert a == b
    assert (x, y) == pytest.approx((92 / 300, 88 / 300))
