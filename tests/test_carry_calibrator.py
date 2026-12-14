import copy
import json

import pytest

from dota_items.data.carry_calibrator import fit, predict
from dota_items.data.carry_cumulative import HORIZONS


def game(mid, items):
    return (
        [
            {"match_id": mid, "labels": dict(zip(HORIZONS, outcomes, strict=True))}
            for _, outcomes in items
        ],
        [p for p, _ in items],
    )


def test_each_supported_match_has_equal_total_weight_at_each_horizon():
    # 1/2 is optimal at all horizons despite one match having 100 times as many scores.
    half = (0.5, 0.5, 0.5)
    frozen = fit(
        {
            12: game(12, [(half, (1, 1, 1))] * 100 + [(half, (None, None, None))]),
            4: game(4, [(half, (0, 0, 0))]),
        }
    )
    assert frozen["development_ids"] == [4, 12]
    for h in HORIZONS:
        s = frozen["horizons"][h]
        assert s["status"] == "fitted" and s["matches"] == 2 and s["known"] == 101
        assert s["positive"] == 100 and s["negative"] == 1
        assert s["by_match"]["12"]["complete"] == 101
        assert (s["a"], s["b"]) == pytest.approx((0, 1), abs=1e-10)
    assert predict(json.loads(json.dumps(frozen)), [half]) == [half]


def test_analytic_gradient_matches_finite_differences_and_inverse_fit_hits_bound(monkeypatch):
    import numpy as np
    import scipy.optimize as opt

    original = opt.minimize
    checked = []

    def wrapped(fun, *args, **kwargs):
        params = np.asarray([0.1, 0.75])
        _, gradient = fun(params)
        epsilon = 1e-5
        for j in range(2):
            step = np.eye(2)[j] * epsilon
            finite = (fun(params + step)[0] - fun(params - step)[0]) / (2 * epsilon)
            assert gradient[j] == pytest.approx(finite, abs=1e-6, rel=1e-6)
        checked.append(True)
        return original(fun, *args, **kwargs)

    monkeypatch.setattr(opt, "minimize", wrapped)
    g = game(9, [((0, 0, 0), (1, 1, 1)), ((1, 1, 1), (0, 0, 0))])
    frozen = fit({9: g})
    assert len(checked) == 3
    for h in HORIZONS:
        assert frozen["horizons"][h]["b"] == 0
    predictions = predict(frozen, g[1])
    assert predictions[0] == predictions[1] == pytest.approx((0.5, 0.5, 0.5), abs=1e-8)


def test_incomplete_probabilities_and_per_horizon_unknowns_do_not_enter_fit():
    half = (0.5, 0.5, 0.5)
    partial = (0.9, None, 0.2)
    frozen = fit(
        {
            9: game(
                9,
                [
                    (half, (0, None, 1)),
                    (half, (1, None, None)),
                    (partial, (0, 1, 0)),
                ],
            )
        }
    )
    a, b, c = [frozen["horizons"][h] for h in HORIZONS]
    assert [s["known"] for s in (a, b, c)] == [2, 0, 1]
    assert [s["status"] for s in (a, b, c)] == ["fitted", "no_labels", "single_class"]
    assert [s["matches"] for s in (a, b, c)] == [1, 0, 1]
    assert b["by_match"]["9"] == {
        "rows": 3,
        "complete": 2,
        "known": 0,
        "positive": 0,
        "negative": 0,
    }
    assert predict(frozen, [partial]) == [partial]
    # An exact 0/1 remains unchanged on unsupported horizons before the joint projection.
    assert predict(frozen, [(0, 0.25, 1)]) == [pytest.approx((1e-6, 0.25, 1))]
    all_single = fit({9: game(9, [(half, (1, 1, 1))])})
    assert predict(all_single, [(0, 0, 1), partial]) == [(0, 0, 1), partial]
    assert predict(all_single, []) == []


def test_separately_fitted_curves_that_cross_are_jointly_projected():
    p = (0.5, 0.5, 0.5)
    # Each observed label set is consistent with a cumulative outcome. Unequal outcome
    # availability nevertheless yields opposite empirical rates at these three horizons.
    inputs = [(p, (1, None, None))] * 9 + [(p, (0, None, None))]
    inputs += [(p, (None, 1, None))] * 5 + [(p, (None, 0, None))] * 5
    inputs += [(p, (None, None, 1))] + [(p, (None, None, 0))] * 9
    frozen = fit({1: game(1, inputs)})
    triple = predict(frozen, [p])[0]
    assert triple[0] == triple[1] == triple[2]
    assert triple == pytest.approx((0.5, 0.5, 0.5))
    assert frozen["horizons"]["lh9"]["a"] > 0 > frozen["horizons"]["lh30"]["a"]


def test_failures_mismatched_candidates_invalid_risks_and_tampering(monkeypatch):
    p = (0.5, 0.5, 0.5)
    g = game(3, [(p, (0, 0, 0)), (p, (1, 1, 1))])
    frozen = fit({3: g})
    with pytest.raises(ValueError, match="different match"):
        fit({4: g})
    with pytest.raises(ValueError):
        fit({3: (g[0], [p])})
    with pytest.raises(ValueError, match="003 cumulative projection"):
        predict(frozen, [(0.7, 0.5, 0.9)])
    with pytest.raises(ValueError, match="finite"):
        predict(frozen, [(None, float("nan"), None)])
    broken = copy.deepcopy(frozen)
    broken["horizons"]["lh9"]["a"] = 4
    with pytest.raises(ValueError, match="changed"):
        predict(broken, [p])

    from types import SimpleNamespace

    import scipy.optimize as opt

    result = SimpleNamespace(x=[0, 1], success=False, message="synthetic failure")
    monkeypatch.setattr(opt, "minimize", lambda *args, **kwargs: result)
    with pytest.raises(ValueError, match="failed to converge"):
        fit({3: g})
    result.x, result.success = [2, 1], True
    with pytest.raises(ValueError, match="projected-gradient"):
        fit({3: g})
