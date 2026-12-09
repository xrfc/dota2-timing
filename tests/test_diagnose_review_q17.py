"""Regression checks for the saved-development-only Q17 diagnostic."""

import hashlib
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/diagnose_review_q17.py"
spec = importlib.util.spec_from_file_location("diagnose_review_q17", SCRIPT)
diagnostic = importlib.util.module_from_spec(spec)
spec.loader.exec_module(diagnostic)


def test_positive_decomposition_and_zero_tail_are_distinct():
    def row(mid, y, p, m):
        return {
            "target": y,
            "p": p,
            "amount": m,
            "error": p * m - y,
            "key": {"match": mid},
            "action": "stay_lane",
        }

    result = diagnostic.summarize_income(
        [row(1, 100, 0.5, 60), row(1, 20, 0.5, 140), row(2, 0, 0.9, 100)], 70
    )
    assert sum(b["cases"] for b in result["occurrence_bins_all_known"]) == 3
    tail = result["p90_tail"]
    assert tail["overall"]["cases"] == 2  # inclusive cutoff
    assert tail["overall"]["population_weight"] == pytest.approx(0.75)
    assert tail["overall"]["mae"] == pytest.approx((0.25 * 70 + 0.5 * 90) / 0.75)
    factors = tail["positive"]["positive_decomposition"]
    assert factors["occurrence_gold"] == 40 and factors["amount_gold"] == 30
    assert "positive_decomposition" not in tail["zero"]
    assert tail["routes"]["move_to_jungle"]["overall"]["cases"] == 0
    over = result["all"]["positive_over"]["positive_decomposition"]
    assert over["occurrence_gold"] < 0 and over["amount_gold"] > 50


def test_risk_bins_retain_whole_match_weights_boundaries_and_empty_bins():
    def row(mid, t, p, y):
        return {
            "key": {"match": mid, "t": t, "hero": "hero"},
            "predictions": {"saved": p},
            "target": y,
        }

    rows = [row(1, 1, 0, 0), row(1, 2, 0.2, 0), row(2, 1, 0.2, 1), row(3, 1, 1, 1)]
    bins = diagnostic.risk_table(rows, "saved", (0.5 * abs(0.2 - 2 / 3)))["bins"]
    assert [(b["samples"], b["matches"]) for b in bins] == [(1, 1), (2, 2), (0, 0), (0, 0), (1, 1)]
    assert bins[1]["observed"] == pytest.approx(2 / 3)
    assert bins[2]["predicted"] is None and bins[2]["observed"] is None
    assert bins[-1]["predicted"] == 1


def test_changed_source_bytes_rejected(tmp_path):
    p = tmp_path / "fold.bin"
    p.write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest differs"):
        diagnostic.checked_bytes(p, hashlib.sha256(b"original").hexdigest(), tmp_path)
