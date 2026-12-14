"""End-to-end score equivalence and release guards on synthetic whole matches."""

from copy import deepcopy

import pytest

from dota_items.data import carry_comparison as comparison
from dota_items.data import carry_timing_models as models
from dota_items.workflow import carry_followup as study


def game(mid, n=100):
    return [
        {
            "match_id": mid,
            "tick": i * 15,
            "actor_id": "a",
            "target_id": "c",
            "ranged": (False, True, None)[i % 3],
            "features": {"hp_fraction": 0.3, "loss15": None},
            "labels": {
                "hp": 0.2,
                "death": i % 10 == 0,
                "lh9": None if i % 11 == 0 else i % 20 == 0,
                "lh15": i % 10 == 0,
                "lh30": i % 5 == 0,
            },
        }
        for i in range(n)
    ]


def shots(mid, n=12):
    record = {
        "carry": True,
        "competing_launches": 0,
        "status": "paired",
        "observed_s": 0.3,
        "predicted_s": 0.4,
    }
    return {"match_id": mid, "shots": [record] * n}


@pytest.fixture(scope="module")
def trained():
    games = {mid: game(mid, 120) for mid in range(1, 7)}
    observations = {mid: shots(mid) for mid in games}
    reference, base = models.develop(games)
    reports, frozen = comparison.develop(games, observations, base, reference)
    return reports, reference, base, frozen


def test_common_match_folds_reproduce_002_and_reject_reference_drift(trained):
    scores, reference, base, _ = trained
    assert {m: v["fold"] for m, v in scores.items()} == reference["folds"]
    for m, v in scores.items():
        comparison.check_reference(v, reference["matches"][m])
    changed = deepcopy(reference["matches"]["1"])
    changed["lh15"]["melee"]["models"]["v6"]["ece"] = 0.8
    with pytest.raises(ValueError, match="OOF V6"):
        comparison.check_reference(scores["1"], changed)
    changed["hp"]["all"]["scorable"] -= 1
    with pytest.raises(ValueError, match="OOF HP"):
        comparison.check_reference(scores["1"], changed)
    with pytest.raises(ValueError, match="split"):
        comparison.develop({}, {}, base, reference)


def test_no_future_inputs_no_leaks_and_no_validation_refit(trained, monkeypatch):
    _, _, base, frozen = trained
    monkeypatch.setattr(comparison, "fit", lambda *a: pytest.fail("Refit"))
    monkeypatch.setattr(models, "_fit_games", lambda *a: pytest.fail("Refit"))
    with pytest.raises(ValueError, match="disjoint"):
        comparison.score(game(1), shots(1), base, frozen)
    with pytest.raises(ValueError, match="disjoint"):
        comparison.score(game(7), shots(8), base, frozen)
    rows = game(7)
    _, decisions = comparison.score(rows, shots(7), base, frozen)
    for row in rows:
        row.pop("labels")
    assert comparison.predict(rows, base, frozen) == decisions
    assert all("labels" not in d and d["cumulative"] == sorted(d["cumulative"]) for d in decisions)
    assert decisions[0]["hp_change"] == pytest.approx(0.2)
    assert "predictions" not in rows[0]


def test_insufficient_matches_still_contribute_and_gates_are_independent(trained):
    scores, *_ = trained
    spec = study.protocol()
    metrics = comparison.aggregate(spec, "development", scores)
    assert {gate["status"] for gate in metrics["gates"].values()} == {"insufficient_support"}
    assert metrics["summary"]["arrival"]["groups"]["all"]["scored_matches"] == 6
    # The tree ties V5 here but beats current HP. Both comparators are mandatory.
    spec["evaluation"]["minimum_supported_matches"]["development"] = 6
    metrics = comparison.aggregate(spec, "development", scores)
    assert metrics["gates"]["hp_change"]["status"] == "not_passed"
    assert metrics["gates"]["arrival"]["status"] == "passed"
    assert metrics["gates"]["cumulative"]["status"] == "passed"
    summary = metrics["summary"]
    summary["cumulative"]["all"]["horizons"]["lh9"]["ece"]["gain"] = -0.002
    summary["arrival"]["groups"]["all"]["launches"] *= 30
    gates = comparison.gates(spec, "development", scores, summary)
    assert gates["cumulative"]["status"] == "not_passed"
    assert gates["cumulative"]["consistent"]
    assert gates["arrival"]["status"] == "insufficient_support"


def test_empty_game_never_qualifies(trained):
    _, _, base, frozen = trained
    score, decisions = comparison.score([], shots(10, 0), base, frozen)
    assert not decisions
    result = comparison.aggregate(study.protocol(), "validation", {"10": score})
    assert all(r["status"] == "insufficient_support" for r in result["gates"].values())
