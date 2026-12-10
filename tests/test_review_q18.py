"""Q18 engineering rehearsal. Generated matches, fit doubles, temporary journals only."""

from collections import Counter
from dataclasses import asdict, replace
from itertools import count, islice

import numpy as np
import pytest
from scipy.special import expit
from test_review_study_candidates import population
from test_review_study_inference import tree

from dota_items.contracts.review_study import ACTIONS, CaseKey, fold_for, partition_for, task_spec
from dota_items.contracts.review_study_versions import calibration_inner_fold, protocol_digest
from dota_items.data.review_study_registry import load
from dota_items.modeling.awareness.review_q18 import (
    ScoreBatch,
    calibration_inputs,
    check_outer_trees,
    inner_pools,
    occurrence_forward,
    paired_income,
    proposed_slots,
    score_inner_pool,
)
from dota_items.modeling.awareness.review_q18_evaluation import summarize
from dota_items.modeling.awareness.review_study_evaluation import compare, metrics
from dota_items.modeling.awareness.review_study_inference import make_state, predict
from dota_items.workflow import review_q18_rehearsal
from dota_items.workflow.review_q18_rehearsal import rehearse_budget


def examples():
    # Multiple known times and an unknown in every match, with both routes represented.
    templates = population(income=True)[:8]
    matches = islice((m for m in count(1) if partition_for(m) == "development"), 80)
    return tuple(
        replace(
            r,
            key=CaseKey(match, "synthetic", r.key.t),
            fold=fold_for(match),
            target=None if r.key.t == 3 else r.target,
        )
        for match in matches
        for r in templates
    )


def fake_inner_tree(training, seed):
    assert {r.target for r in training} == {0, 1}
    trained_matches = {r.key.match for r in training}

    def forward(scoring):
        assert trained_matches.isdisjoint(r.key.match for r in scoring)
        assert all(r.target is None for r in scoring)
        return [seed + r.key.match / 1000 + r.key.t / 10000 for r in scoring]

    return forward


def test_nested_scores_and_twenty_fit_slots(tmp_path):
    rows = examples()
    identity = {"fixture": "q18", "examples": protocol_digest([asdict(r) for r in rows])}
    calls, held_out = [], []
    ledger = tmp_path / "q18-rehearsal-ledger.json"

    def substitute(slot, earlier):
        k, seed = slot["outer"], slot["seed"]
        assert load(ledger)["steps"][-1] == {"slot": slot}
        calls.append((k, slot["role"], seed))
        train = [r for r in rows if r.fold != k]
        pools = inner_pools(train, k)
        if slot["role"] == "nonzero":
            assert not earlier
            j = seed - (196 + 3 * k)
            pool = pools[j]
            assert all(
                r.fold != k and calibration_inner_fold(r.key.match) != j for r in pool.training
            )
            assert {r.target for r in pool.training} == {0, 1}
            assert all(
                r.fold != k and calibration_inner_fold(r.key.match) == j and r.target is None
                for r in pool.scoring
            )
            return asdict(score_inner_pool(pool, fake_inner_tree))

        batches = [
            ScoreBatch(
                b["seed"],
                tuple(CaseKey(**key) for key in b["train_keys"]),
                tuple((CaseKey(**key), z) for key, z in b["keyed_scores"]),
            )
            for b in earlier
        ]
        inputs = calibration_inputs(
            train, k, [replace(b, keyed_scores=b.keyed_scores[::-1]) for b in batches]
        )
        known = {r.key: r for r in train if r.target is not None}
        assert Counter(key for key, _, _ in inputs) == Counter(known.keys())
        for key, z, target in inputs:
            expected_seed = 196 + 3 * k + calibration_inner_fold(key.match)
            assert z == expected_seed + key.match / 1000 + key.t / 10000 and target == (
                known[key].target > 0
            )
        held_out.extend(r.key for r in rows if r.fold == k and r.target is not None)
        return {"slope": 0.5}

    results = rehearse_budget(tmp_path, identity, substitute)
    assert Counter(role for _, role, _ in calls) == {"nonzero": 15, "calibration": 5}
    assert len(set(calls)) == len(calls) == len(results) == 20
    assert Counter(held_out) == Counter(r.key for r in rows if r.target is not None)
    before = ledger.read_bytes()
    assert rehearse_budget(tmp_path, identity, lambda *_: pytest.fail("double charge")) == results
    assert before == ledger.read_bytes()
    with pytest.raises(ValueError, match="identity"):
        rehearse_budget(tmp_path, {"changed": True}, substitute)
    (tmp_path / "q18-rehearsal-receipts/slot-18.json").write_text("{}")
    with pytest.raises(ValueError, match="SHA"):
        rehearse_budget(tmp_path, identity, lambda *_: pytest.fail("retry corrupt receipt"))
    with pytest.raises(ValueError, match="final"):
        proposed_slots(None)


@pytest.mark.parametrize("stop", [0, 3, 19])
def test_interrupt_after_charge_stops_schedule_even_on_reentry(tmp_path, stop):
    ledger = tmp_path / "q18-rehearsal-ledger.json"

    def crash(slot, earlier):
        if len(load(ledger)["steps"]) == stop + 1:
            raise InterruptedError()
        return {"fake": slot["seed"]}

    with pytest.raises(InterruptedError):
        rehearse_budget(tmp_path, "crash-fixture", crash)
    before = ledger.read_bytes()
    for _ in range(2):
        with pytest.raises(ValueError, match="Interrupted charged slot"):
            rehearse_budget(tmp_path, "crash-fixture", lambda *_: pytest.fail("extra fit"))
    assert before == ledger.read_bytes()
    assert len(load(ledger)["steps"]) == stop + 1


def test_restart_between_slots_reuses_completed_inner_results(tmp_path, monkeypatch):
    persisted = review_q18_rehearsal.atomic

    def stop_before_fourth_charge(path, value, **kwargs):
        if path.name.endswith("ledger.json") and len(value["steps"]) == 4:
            raise InterruptedError()
        return persisted(path, value, **kwargs)

    calls = []

    def fit(slot, earlier):
        calls.append(slot["seed"])
        if slot["role"] == "calibration":
            assert earlier == [196 + 3 * slot["outer"] + j for j in range(3)]
        return slot["seed"]

    with monkeypatch.context() as patch:
        patch.setattr(review_q18_rehearsal, "atomic", stop_before_fourth_charge)
        with pytest.raises(InterruptedError):
            rehearse_budget(tmp_path, "between-slots", fit)
    assert calls == [196, 197, 198]
    results = rehearse_budget(tmp_path, "between-slots", fit)
    assert calls == results and len(set(calls)) == 20


def test_outer_match_or_indirect_global_oof_leak_refused():
    rows = examples()
    train = [r for r in rows if r.fold != 0]
    scoring = next(r for r in rows if r.fold == 0)
    with pytest.raises(ValueError, match="Outside outer training"):
        inner_pools([*train, scoring], 0)
    with pytest.raises(ValueError, match="Match fold"):
        inner_pools([*train, replace(scoring, fold=1)], 0)
    batches = [score_inner_pool(pool, fake_inner_tree) for pool in inner_pools(train, 0)]
    # An old global OOF model excluded its own score's game, but trained on outer 0.
    other = fold_for(batches[0].keyed_scores[0][0].match)
    global_keys = tuple(r.key for r in rows if r.fold != other and r.target is not None)
    assert scoring.key in global_keys
    with pytest.raises(ValueError, match="Inner occurrence tree"):
        calibration_inputs(train, 0, [replace(batches[0], train_keys=global_keys), *batches[1:]])
    # Preserve row count, but supply one case twice instead of the omitted case.
    scores = batches[0].keyed_scores
    for wrong in (scores[:-1], scores[:-1] + scores[:1], ((scoring.key, 1.0),) + scores[1:]):
        with pytest.raises(ValueError, match="Inner scores"):
            calibration_inputs(train, 0, [replace(batches[0], keyed_scores=wrong), *batches[1:]])

    all_known = tuple(r.key for r in train if r.target is not None)
    positive = tuple(r.key for r in train if r.target and r.target > 0)
    check_outer_trees(train, 0, occurrence_keys=all_known, amount_keys=positive)
    for role, valid in (("occurrence_keys", all_known), ("amount_keys", positive)):
        sources = {"occurrence_keys": all_known, "amount_keys": positive}
        sources[role] = valid[:-1] + (scoring.key,)
        with pytest.raises(ValueError, match="tree case keys"):
            check_outer_trees(train, 0, **sources)


def test_pairing_against_original_forward_with_key_reordering():
    rows = [r for r in examples() if r.fold == 0 and r.target is not None]
    keys = [r.key for r in rows]
    state = make_state(
        "income_neutral_30",
        "two_stage_tree",
        {
            "kind": "two_stage_tree",
            "occurrence": tree("occ", "probability"),
            "positive": tree("amt"),
        },
    )

    class Occurrence:
        classes_ = [0, 1]

        def decision_function(self, design):
            return design[:, 0] / 30 - 2 * design[:, -1]

        def predict_proba(self, design):
            p = expit(self.decision_function(design))
            return np.column_stack((1 - p, p))

    occurrence, amounts, calls = {}, {}, []

    def forward(identity, design, output):
        calls.append(identity)
        if identity == "occ":
            z, p = occurrence_forward(Occurrence(), design)
            occurrence.update(zip(keys, zip(z, p, strict=True), strict=True))
            return p
        values = np.arange(len(design)) - 2.0
        amounts.update(zip(keys, values, strict=True))
        return values

    saved = dict(zip(keys, predict(state, rows, backend_predict=forward), strict=True))
    args = dict(
        occurrence=occurrence, amounts=dict(reversed(amounts.items())), saved_products=saved
    )
    same = paired_income(0, reversed(keys), **args, slope=1)
    changed = paired_income(0, keys, **args, slope=0.5)
    assert calls == ["occ", "amt"] and amounts[keys[0]] < 0
    for key, a in same.items():
        b = changed[key]
        assert a.amount == b.amount == max(0.0, amounts[key])
        assert a.new_income == a.old_income == b.old_income == saved[key]
        assert b.new_income - b.old_income == pytest.approx(
            (b.new_probability - b.old_probability) * b.amount
        )
    assert any(p.old_income != p.new_income for p in changed.values())
    with pytest.raises(ValueError, match="frozen product"):
        paired_income(
            0,
            keys,
            **{**args, "amounts": dict(zip(keys, reversed(amounts.values()), strict=True))},
            slope=1,
        )
    model = Occurrence()
    model.classes_ = [1, 0]
    with pytest.raises(ValueError, match="class order"):
        occurrence_forward(model, [])


@pytest.mark.parametrize(
    ("candidate_errors", "failed"),
    [
        ([9.8] * 20, "relative_improvement_below_5_percent"),
        ([8.0] * 19 + [30.0], "bonferroni_upper_bound_not_below_zero"),
        ([5.0] * 16 + [11.0] * 4, "secondary_regression:p90_absolute_error"),
        ([8.0] * 20, None),
    ],
)
def test_better_brier_cannot_override_any_income_gate(candidate_errors, failed):
    # Two routes and 2 or 4 times per game; all represented games retain equal weight.
    matches = islice((m for m in count(1) if partition_for(m) == "development"), 20)
    income, binary = [], []
    by_fold = [[] for _ in range(5)]
    for index, (match, error) in enumerate(zip(matches, candidate_errors, strict=True)):
        for t in range(2 if index % 2 else 4):
            target = float(100 * (t % 2))
            z = -2.0 if target else 2.0
            amount = (target - error if target else error) / expit(0.5 * z)
            by_fold[fold_for(match)].append((CaseKey(match, "fixture", t), z, amount, target))
    for k, rows in enumerate(by_fold):
        pairs = paired_income(
            k,
            [key for key, *_ in rows],
            occurrence={key: (z, expit(z)) for key, z, _, _ in rows},
            amounts={key: m for key, _, m, _ in rows},
            saved_products={key: expit(z) * m for key, z, m, _ in rows},
            slope=0.5,
        )
        for key, _, _, y in rows:
            pair = pairs[key]
            base = {"key": asdict(key), "action": ACTIONS[key.t % 2]}
            income.append(
                {
                    **base,
                    "fold": k,
                    "amount": pair.amount,
                    "old_probability": pair.old_probability,
                    "new_probability": pair.new_probability,
                    "absolute_error_delta": abs(pair.new_income - y) - abs(pair.old_income - y),
                    "target": y,
                    "predictions": {
                        "mean": 90.0 if key.t % 2 else 10.0,
                        "tree": pair.new_income,
                        "q17": pair.old_income,
                    },
                }
            )
            binary.append(
                {
                    **base,
                    "target": int(y > 0),
                    "predictions": {"old": pair.old_probability, "new": pair.new_probability},
                }
            )
    # The binary scorer supplies match-weighted Brier on the occurrence indicators.
    task = task_spec("risk_death_30")
    assert metrics(binary, task, "new")["brier"] < metrics(binary, task, "old")["brier"]
    income_task = task_spec("income_neutral_30")
    original = metrics(income, income_task, "q17")
    result = compare(income, income_task, "tree", synthetic=True)
    deltas = [
        abs(r["target"] - r["predictions"]["tree"]) - abs(r["target"] - r["predictions"]["q17"])
        for r in income
    ]
    match_ids = [r["key"]["match"] for r in income]
    paired_mae = np.mean(
        [
            np.mean([d for m, d in zip(match_ids, deltas, strict=True) if m == match])
            for match in set(match_ids)
        ]
    )
    assert paired_mae == pytest.approx(result["candidate_metrics"]["mae"] - original["mae"])
    assert set(result["reasons"]) == ({"synthetic_only", failed} if failed else {"synthetic_only"})
    assert not result["eligible"]
    formal = summarize(
        income, [{"slope": 0.5, "iterations": 1, "converged": True} for _ in range(5)]
    )
    assert formal["income"]["passed"] is (failed is None)
    assert set(formal["income"]["reasons"]) == ({failed} if failed else set())
    assert formal["income"]["probability_only_mae_delta"] == pytest.approx(paired_mae)
    assert formal["probability"]["new_brier"] < formal["probability"]["old_brier"]
