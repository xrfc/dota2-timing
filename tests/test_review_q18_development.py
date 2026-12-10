"""The formal Q18 entry point with generated examples and a temporary authority."""

from dataclasses import asdict

import numpy as np
import pytest
from scipy.special import expit
from test_review_q18 import examples, fake_inner_tree
from threadpoolctl import threadpool_limits

from dota_items.contracts.review_study_versions import candidate_spec, protocol_digest
from dota_items.data.review_q17_ledger import FitLedger
from dota_items.data.review_study_registry import atomic, load
from dota_items.modeling.awareness.review_q18 import inner_pools, score_inner_pool
from dota_items.modeling.awareness.review_q18_fit import TASK, fit_slope, selected_columns
from dota_items.workflow import review_q18 as formal
from dota_items.workflow import review_q18_inputs as inputs
from dota_items.workflow.review_q17 import run_step


@pytest.fixture
def synthetic_tree_spec():
    from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor

    fixed = {
        "max_iter": 100,
        "max_leaf_nodes": 15,
        "min_samples_leaf": 20,
        "learning_rate": 0.1,
        "early_stopping": False,
    }
    # Bind this generated fold to its own backend version on every supported test host.
    return {
        "nonzero_parameters": HistGradientBoostingClassifier(**fixed).get_params(),
        "positive_parameters": HistGradientBoostingRegressor(**fixed).get_params(),
    }


@pytest.fixture
def fixture_run(tmp_path, monkeypatch):
    plan = inputs.Sources().document(inputs.PROTOCOL)
    rows = examples()
    folds = []
    for k in range(5):
        train = [r for r in rows if r.fold != k]
        val = [r for r in rows if r.fold == k and r.target is not None]
        folds.append(
            {
                "outer": k,
                "known_matches": len({r.key.match for r in val}),
                "max_probability_difference": 0.0,
                "identity_mismatches": [],
                "rows": [
                    {
                        "key": asdict(r.key),
                        "z": -1.0,
                        "old_probability": float(expit(-1.0)),
                        "q17": float(expit(-1.0)) * 12,
                        "amount": 12.0,
                        "mean": 4.0,
                    }
                    for r in val
                ],
                "inner": [
                    {
                        "seed": p.seed,
                        "input_columns": selected_columns(p.training),
                        "training_keys_sha256": protocol_digest(
                            [asdict(r.key) for r in p.training]
                        ),
                        "scoring_keys_sha256": protocol_digest([asdict(r.key) for r in p.scoring]),
                    }
                    for p in inner_pools(train, k)
                ],
            }
        )
    plan["population"]["scored_by_fold"] = [len(f["rows"]) for f in folds]
    snap = {
        "cases": [asdict(r) for r in rows],
        "folds": folds,
        "denominators": plan["population"],
        "runtime": inputs.environment([]),
        "producer_sources": {},
        "sources": {},
    }
    monkeypatch.setattr(formal, "LEDGER", tmp_path / "ledger.json")
    monkeypatch.setattr(formal, "OUTPUT", tmp_path / "output")
    monkeypatch.setattr(formal.Sources, "document", lambda self, ref: plan)
    monkeypatch.setattr(formal, "producer", lambda: {})
    monkeypatch.setattr(formal, "prepare", lambda p, s: snap)
    calls = []

    def tree(pool, settings, cols):
        steps = load(formal.LEDGER)["steps"]
        assert steps[-1] == {"slot": plan["slots"][len(calls)]}
        calls.append(steps[-1]["slot"])
        return asdict(score_inner_pool(pool, fake_inner_tree))

    def slope(data, settings):
        steps = load(formal.LEDGER)["steps"]
        assert steps[-1] == {"slot": plan["slots"][len(calls)]}
        calls.append(steps[-1]["slot"])
        return {"slope": 0.5, "converged": True, "iterations": 1}

    monkeypatch.setattr(formal, "fit_inner", tree)
    monkeypatch.setattr(formal, "fit_slope", slope)
    return calls, snap


def test_formal_authority_and_no_charge_replay(fixture_run):
    calls, _ = fixture_run
    assert formal.run("preflight")["status"] == "ready" and not calls
    report = formal.run("develop")
    assert len(calls) == 20 and report["charged_development_fits"] == 20
    assert report["inner_tree_charges"] == 15 and report["slope_charges"] == 5
    assert report["probability"]["new_brier"] < report["probability"]["old_brier"]
    ledger = formal.LEDGER.read_bytes()
    assert formal.run("develop") == formal.run("verify") == report
    assert len(calls) == 20 and formal.LEDGER.read_bytes() == ledger
    (formal.OUTPUT / "slot-7.json").write_text("{}")
    with pytest.raises(ValueError, match="SHA"):
        formal.run("develop")
    formal.LEDGER.unlink()
    with pytest.raises(ValueError, match="reset budget"):
        formal.run("preflight")
    assert len(calls) == 20


def test_formal_interrupted_charge_closes_without_retry(fixture_run, monkeypatch):
    calls, _ = fixture_run
    formal.run("preflight")

    def crash(*args):
        assert len(load(formal.LEDGER)["steps"]) == 4
        raise KeyboardInterrupt()

    monkeypatch.setattr(formal, "fit_slope", crash)
    with pytest.raises(KeyboardInterrupt):
        formal.run("develop")
    stopped = formal.run("develop")
    assert stopped["status"] == "technical_failure"
    assert stopped["last_charged_slot"] == {"outer": 0, "role": "calibration", "seed": 191}
    assert stopped["charged_development_fits"] == 4 and stopped["complete_receipts"] == 3
    assert formal.run("verify")["charged_development_fits"] == 4 and len(calls) == 3


def test_formal_duplicate_charge_is_rejected(fixture_run):
    formal.run("preflight")
    journal = load(formal.LEDGER)
    slot = {"outer": 0, "role": "nonzero", "seed": 196}
    journal["steps"] = [{"slot": slot}, {"slot": slot}]
    atomic(formal.LEDGER, journal)
    assert "charged slots differ" in formal.run("develop")["error"]
    assert not fixture_run[0]


def test_formal_identity_failure_costs_zero(fixture_run):
    calls, snap = fixture_run
    snap["folds"][0]["identity_mismatches"].append({"delta": 1e-15})
    first = formal.run("preflight")
    assert first["status"] == "preflight_failed" and first["folds"][0]["different_products"] == 1
    assert first == formal.run("develop") == formal.run("verify")
    assert first["charged_development_fits"] == len(calls) == 0


def test_synthetic_q17_fold_through_formal_preflight(tmp_path, monkeypatch, synthetic_tree_spec):
    rows = examples()
    baseline = {r.key: 12.0 for r in rows if r.target is not None}
    ledger = FitLedger(tmp_path / "q17.json", tmp_path / "q17", {"synthetic": True})
    monkeypatch.setattr(inputs, "Q17", ledger.output)

    # Source readers above the production entry point remain pinned to the repository.
    class FixtureSources:
        def read(self, ref, root):
            from dota_items.data.review_study_artifacts import verified_reference

            return verified_reference(ref, root).read_bytes()

    with threadpool_limits(limits=1):
        f = run_step(candidate_spec("two_stage_tree", TASK.name), rows, baseline, 0, ledger, {})
        assert f["status"] == "completed"
        args = (
            0,
            rows,
            [r for r in rows if r.fold != 0],
            baseline,
            f,
            synthetic_tree_spec,
            FixtureSources(),
        )
        before = inputs.outer_forward(*args)
        # Both the unmodified and deliberately damaged records get an exact per-key audit.
        assert len(before["rows"]) == len(f["records"])
        f["records"][0]["predictions"]["two_stage_tree"] += 10.0
        after = inputs.outer_forward(*args)
    assert any(
        d["key"] == f["records"][0]["key"] and abs(d["delta"]) > 9
        for d in after["identity_mismatches"]
    )


def test_slope_uses_one_bounded_parameter_and_analytic_loss():
    settings = inputs.Sources().document(inputs.PROTOCOL)["calibration"]
    points = [
        (i, s, y) for i, (s, y) in enumerate([(-1, 0)] * 3 + [(-1, 1), (1, 0)] + [(1, 1)] * 3)
    ]
    fit = fit_slope(points, settings)
    assert fit["converged"] and fit["slope"] == pytest.approx(np.log(3), abs=1e-4)
    assert fit_slope([(k, -s, y) for k, s, y in points], settings)["at_lower_bound"]


def test_registered_inner_tree_uses_only_its_training_columns(synthetic_tree_spec):
    from dataclasses import replace

    from dota_items.modeling.awareness.review_q18_fit import fit_inner

    pool = inner_pools([r for r in examples() if r.fold != 2], 2)[1]
    scoring = tuple(replace(r, static=(r.static[0], 23.0, *r.static[2:])) for r in pool.scoring)
    assert all(r.static[1] is None for r in pool.training)
    cols = selected_columns(pool.training)
    assert 1 not in cols
    with threadpool_limits(limits=1):
        fit = fit_inner(
            replace(pool, scoring=scoring), synthetic_tree_spec["nonzero_parameters"], cols
        )
    assert fit["diagnostics"]["input_columns"] == cols
    assert fit["train_keys"] == tuple(asdict(r.key) for r in pool.training)
    assert [key for key, _ in fit["keyed_scores"]] == [asdict(r.key) for r in scoring]
