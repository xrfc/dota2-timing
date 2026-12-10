"""In-memory fold provenance and paired forwards for neutral-income calibration."""

from dataclasses import dataclass, replace
from math import isclose, isfinite

import numpy as np
from scipy.special import expit

from dota_items.contracts.review_study import (
    ACTIONS,
    fold_for,
    partition_for,
    task_spec,
    validate_example,
)
from dota_items.contracts.review_study_versions import calibration_inner_fold, fit_seed
from dota_items.modeling.awareness.review_study_evaluation import support


def proposed_slots(outer):
    """Three occurrence fits followed by one slope. No final-fit slot."""
    if outer is None:
        raise ValueError("Q18 has no final slot")
    base = fit_seed(outer_fold=outer)
    return tuple(("nonzero", fit_seed(outer_fold=outer, inner_fold=j)) for j in range(3)) + (
        ("calibration", base),
    )


def _known_training(rows, outer):
    proposed_slots(outer)
    seen, known = set(), []
    task = task_spec("income_neutral_30")
    for row in rows:
        validate_example(row, task)
        if partition_for(row.key.match) != "development" or row.fold == outer:
            raise ValueError("Outside outer training matches")
        if row.key in seen:
            raise ValueError("Duplicate training case")
        seen.add(row.key)
        if row.target is not None:
            known.append(row)
    return known


def _require_keys(actual, expected, source):
    keys = tuple(actual)
    if len(keys) != len(expected) or set(keys) != expected:
        raise ValueError(f"{source} case keys differ from the registered pool")


def check_outer_trees(rows, outer, *, occurrence_keys, amount_keys):
    """Check the training traces of both authenticated Q17 fold components."""
    known = _known_training(rows, outer)
    _require_keys(occurrence_keys, {r.key for r in known}, "Occurrence tree")
    _require_keys(amount_keys, {r.key for r in known if r.target > 0}, "Amount tree")


@dataclass(frozen=True)
class InnerPool:
    seed: int
    training: tuple
    scoring: tuple


def inner_pools(rows, outer):
    """Select both learner inputs and label-free scoring rows by match."""
    known = _known_training(rows, outer)
    pools = []
    for j in range(3):
        training = tuple(
            replace(r, target=int(r.target > 0))
            for r in known
            if calibration_inner_fold(r.key.match) != j
        )
        scoring = tuple(
            replace(r, target=None) for r in known if calibration_inner_fold(r.key.match) == j
        )
        positive = [r for r in training if r.target]
        coverage = support(
            [{"key": {"match": r.key.match}, "action": r.action} for r in training],
            task_spec("income_neutral_30"),
        )
        if (
            not coverage["eligible"]
            or not scoring
            or len(positive) < 40
            or len(positive) == len(training)
            or {r.action for r in positive} != set(ACTIONS)
        ):
            raise ValueError("Insufficient inner training or scoring support")
        pools.append(InnerPool(fit_seed(outer_fold=outer, inner_fold=j), training, scoring))
    return pools


def occurrence_forward(tree, design):
    """Read binary raw scores from the same selected columns as the probability forward."""
    if list(tree.classes_) != [0, 1]:
        raise ValueError(f"Wrong occurrence class order: {list(tree.classes_)}; expected [0, 1]")
    z = np.asarray(tree.decision_function(design))
    probabilities = np.asarray(tree.predict_proba(design))
    if z.shape != (len(design),) or probabilities.shape != (len(design), 2):
        raise ValueError("Wrong occurrence output shape")
    p = probabilities[:, 1]
    agreement = np.isfinite(z) & (0 <= p) & (p <= 1) & np.isclose(expit(z), p, rtol=0, atol=1e-12)
    if not agreement.all():
        i = np.flatnonzero(~agreement)[0]
        raise ValueError(
            f"Raw score differs from the positive-class probability at row {i}: "
            f"z={z[i]!r}, sigmoid(z)={expit(z[i])!r}, p={p[i]!r}"
        )
    return z, p


@dataclass(frozen=True)
class ScoreBatch:
    seed: int
    train_keys: tuple
    keyed_scores: tuple


def score_inner_pool(pool, fit_tree):
    """Fit on inner training rows only, then score held-out decision inputs by key."""
    forward = fit_tree(pool.training, pool.seed)
    scores = forward(pool.scoring)
    return ScoreBatch(
        pool.seed,
        tuple(r.key for r in pool.training),
        tuple((r.key, float(z)) for r, z in zip(pool.scoring, scores, strict=True)),
    )


def calibration_inputs(rows, outer, batches):
    """Check each producer's actual fit trace and join its held-out scores by case key."""
    rows = tuple(rows)
    scores = {}
    for pool, batch in zip(inner_pools(rows, outer), batches, strict=True):
        if batch.seed != pool.seed:
            raise ValueError("Wrong inner occurrence tree seed")
        _require_keys(batch.train_keys, {r.key for r in pool.training}, "Inner occurrence tree")
        _require_keys(
            (key for key, _ in batch.keyed_scores), {r.key for r in pool.scoring}, "Inner scores"
        )
        for key, z in batch.keyed_scores:
            if not isfinite(z):
                raise ValueError("Nonfinite inner score")
            scores[key] = z
    return [(r.key, scores[r.key], int(r.target > 0)) for r in rows if r.target is not None]


@dataclass(frozen=True)
class IncomePair:
    amount: float
    old_probability: float
    new_probability: float
    old_income: float
    new_income: float


def paired_income(outer, case_keys, *, occurrence, amounts, saved_products, slope):
    """Join one outer fold's keyed forwards. Clip the shared amount once for both arms."""
    proposed_slots(outer)
    keys = tuple(case_keys)
    expected = set(keys)
    if (
        not keys
        or len(keys) != len(expected)
        or any(partition_for(k.match) != "development" or fold_for(k.match) != outer for k in keys)
    ):
        raise ValueError("Invalid outer scoring keys")
    if not isfinite(slope) or slope < 0:
        raise ValueError("Invalid calibration slope")
    for values in (occurrence, amounts, saved_products):
        _require_keys(values, expected, "Outer forward")
    pairs = {}
    for key in keys:
        z, p = map(float, occurrence[key])
        m = float(amounts[key])
        if not all(map(isfinite, (z, p, m, slope * z))) or not 0 <= p <= 1:
            raise ValueError("Invalid outer forward")
        if not isclose(expit(z), p, rel_tol=0, abs_tol=1e-12):
            raise ValueError("Raw score differs from the positive-class probability")
        amount = max(0.0, m)
        original = p * amount
        if original != saved_products[key] or float(expit(z)) * amount != original:
            raise ValueError("Identity calibration differs from the frozen product")
        calibrated = float(expit(slope * z))
        pairs[key] = IncomePair(amount, p, calibrated, original, calibrated * amount)
    return pairs
