"""Nested splits, forward inference and independent acceptance decisions on synthetic matches."""

from copy import deepcopy

import pytest
from test_carry_comparison import game, shots

from dota_items.data import carry_calibration as run
from dota_items.data import carry_comparison as prior
from dota_items.workflow import carry_calibration as cohort


def contact(mid):
    return {
        "match_id": mid,
        "shots": [
            {
                "predicted_s": 0.4,
                "carry": True,
                "competition": "no_competition",
                "endpoints": {
                    "explicit_hit": {"status": "unobserved"},
                    "damage_proxy": {"status": "no_witness"},
                    "credited_death": {"status": "paired", "observed_s": 0.3},
                },
            }
            for _ in range(12)
        ],
        "native_event_counts": {},
        "excluded": {},
        "delta_mismatches": {},
    }


def test_neither_outer_nor_inner_holdout_contributes_labels_to_inner_predictions():
    games = {mid: game(mid, 110) for mid in range(1, 11)}
    folds = {mid: (mid - 1) % 5 for mid in games}
    original, nested = run.crossfit(games, folds)
    assert set(nested[0]) == set(games) - {1, 6}
    for row in games[1]:
        for key in run.HORIZONS:
            row["labels"][key] = 1
    outer, inner = run.crossfit(games, folds)
    assert outer[1] == original[1] and outer[6] == original[6]
    assert outer[2] != original[2]
    assert inner[0] == nested[0]
    assert inner[1][1] == nested[1][1]
    assert inner[2][7] != nested[2][7]
    with pytest.raises(ValueError, match="training partition"):
        run._training(games, outer, nested[0].keys())
    with pytest.raises(ValueError, match="folds"):
        run.crossfit(games, {mid: 1 for mid in games})


@pytest.fixture(scope="module")
def example():
    games = {mid: game(mid, 120) for mid in range(1, 6)}
    baseline, v6 = run.models.develop(games)
    reference, legacy = prior.develop(games, {m: shots(m) for m in games}, v6, baseline)
    scores, folds, fitted = run.develop(
        games, {m: contact(m) for m in games}, reference, legacy["arrival"]
    )
    return scores, folds, fitted, v6, reference, legacy["arrival"]


def test_reproduces_003_and_audits_baselines(example):
    scores, folds, fitted, _, reference, _ = example
    for mid, result in scores.items():
        fold = folds[str(result["fold"])]
        assert int(mid) not in fold["calibrator"]["development_ids"]
        assert fold["arrival"]["train_ids"] == fold["calibrator"]["development_ids"]
        run.check_prior(result, reference[mid])
    assert fitted["development_ids"] == list(range(1, 6))
    changed = deepcopy(reference["1"])
    changed["cumulative"]["all"]["horizons"]["lh30"]["projected"]["ece"] += 0.0001
    with pytest.raises(ValueError, match="probability"):
        run.check_prior(scores["1"], changed)
    changed = deepcopy(reference["1"])
    changed["arrival"]["groups"]["carry"]["n"] -= 1
    with pytest.raises(ValueError, match="death"):
        run.check_prior(scores["1"], changed)


def test_inference_is_label_free_with_no_validation_refit(example, monkeypatch):
    _, _, fitted, v6, _, flight = example
    rows = game(10)
    monkeypatch.setattr(run.calibration, "fit", lambda *_: pytest.fail("refitted"))
    monkeypatch.setattr(run.models, "_tree", lambda *_: pytest.fail("refitted"))
    before, after = run.predict(v6, fitted, rows)
    _, predictions = run.score(rows, before, contact(10), fitted, flight)
    assert predictions == after
    for row in rows:
        row.pop("labels")
        row["reasons"] = {"lh15": "unobserved"}
    assert run.predict(v6, fitted, rows) == (before, after)
    with pytest.raises(ValueError, match="split"):
        run.score(rows, before, contact(1), fitted, flight)
    with pytest.raises(ValueError, match="Mismatched"):
        run.predict(v6, {**fitted, "development_ids": []}, rows)


def test_no_inference_from_other_endpoint_support_or_low_probability_bins(example):
    scores = example[0]
    protocol = cohort.protocol()
    result = run.aggregate(protocol, "development", scores)
    assert result["gates"]["probability"]["status"] == "insufficient_support"
    protocol["minimum_supported_matches"]["development"] = 5
    report = run.aggregate(protocol, "development", scores)
    checks = report["gates"]
    assert checks["contact"]["credited_death"]["status"] == "supported"
    for name in ("explicit_hit", "damage_proxy"):
        assert checks["contact"][name]["status"] == "insufficient_support"
    assert checks["high"]["status"] == "insufficient_support"
    summary = report["summary"]
    whole = summary["probability"]["all"]
    main = whole["horizons"]["lh30"]["scores"]["ece"]
    main.update(gain=0.000299, wins=5)
    assert (
        run.gates(protocol, "development", scores, summary)["probability"]["status"] == "not_passed"
    )
    main.update(gain=0.0003, wins=3)
    for h in run.HORIZONS:
        whole["horizons"][h]["scores"]["brier"]["gain"] = 0
    assert run.gates(protocol, "development", scores, summary)["probability"]["status"] == "passed"
    whole["inversions_after"] = 1
    assert (
        run.gates(protocol, "development", scores, summary)["probability"]["status"] == "not_passed"
    )
