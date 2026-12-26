"""Zero-fitting F2 evaluation and paired match-level bootstrap comparison.

Evaluates the pre-registered F2 joint mistake selector against three baselines
on the same 140-match development denominator (all matches asserted in
``development`` partition by the caller):
- Baseline 1: Uniform random sampling (fixed seed, same Top-K & dedup gap).
- Baseline 2: Single-dimension naive rule (farthest from allied tower landmark).
- Baseline 3: Hindsight outcome-only (post-decision loss without pre-decision checks).

Also reports a separate purely causal pre-decision ranking comparison
(``F2_PreRisk_Only`` vs Uniform vs SingleDim_Distance) using zero future info.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from typing import Any

from .selector import (
    CAT1_FOG_OVEREXTENSION,
    CAT2_INEFFICIENT_FARM,
    CAT3_EXPOSED_SKIRMISH,
    DEFAULT_MIN_GAP_S,
    DEFAULT_SENSITIVITY_K,
    DEFAULT_TOP_K,
    FROZEN_CONFIG,
    _dedup_top_k,
    classify_casebook_mistake,
    score_pre_decision_risk,
    select_casebook_mistakes,
)

EVALUATION_SCHEMA = "carry-mistake-selector-eval/1"
BOOTSTRAP_SEED = 20261226
BOOTSTRAP_RESAMPLES = 5000
UNIFORM_SEED = 20261226


def _mean(values: list[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 6)


def _paired_bootstrap_ci(
    diffs: list[float],
    *,
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, float | None]:
    """Two-sided 95% paired bootstrap CI over match-level differences."""
    n = len(diffs)
    if n == 0:
        return {"mean": None, "ci95_low": None, "ci95_high": None, "n_matches": 0}
    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(n_resamples):
        total = 0.0
        for _ in range(n):
            total += diffs[rng.randrange(n)]
        means.append(total / n)
    means.sort()
    lo_idx = int(0.025 * (n_resamples - 1))
    hi_idx = int(0.975 * (n_resamples - 1))
    return {
        "mean": round(sum(diffs) / n, 6),
        "ci95_low": round(means[lo_idx], 6),
        "ci95_high": round(means[hi_idx], 6),
        "n_matches": n,
    }


def _select_uniform(
    records: list[dict[str, Any]],
    *,
    top_k: int,
    min_gap_seconds: int,
    rng: random.Random,
) -> list[dict[str, Any]]:
    shuffled = [dict(r, _rand=rng.random()) for r in records]
    return _dedup_top_k(
        shuffled,
        top_k=top_k,
        min_gap_seconds=min_gap_seconds,
        score_key="_rand",
    )


def _select_single_dim_distance(
    records: list[dict[str, Any]],
    *,
    top_k: int,
    min_gap_seconds: int,
) -> list[dict[str, Any]]:
    scored = []
    for r in records:
        dist = r.get("nearest_ally_t1_t2_landmark_dist")
        scored.append(dict(r, _dist=float(dist) if isinstance(dist, (int, float)) else -1.0))
    return _dedup_top_k(
        scored,
        top_k=top_k,
        min_gap_seconds=min_gap_seconds,
        score_key="_dist",
    )


def _select_hindsight_only(
    records: list[dict[str, Any]],
    *,
    top_k: int,
    min_gap_seconds: int,
) -> list[dict[str, Any]]:
    """Baseline 3: select purely by post-decision loss, ignoring pre-decision signals."""
    hits = [r for r in records if r.get("hindsight_high_cost")]
    scored = []
    for r in hits:
        # Prioritize deaths over low income, with NO pre-decision risk check.
        loss_score = 100.0 if r.get("death_30") == 1 else 50.0
        scored.append(dict(r, _loss=loss_score))
    return _dedup_top_k(
        scored,
        top_k=top_k,
        min_gap_seconds=min_gap_seconds,
        score_key="_loss",
    )


def _select_pre_risk_only(
    records: list[dict[str, Any]],
    *,
    top_k: int,
    min_gap_seconds: int,
) -> list[dict[str, Any]]:
    """Causal pre-decision only top-K ranking (uses zero action/outcome labels)."""
    return _dedup_top_k(
        records,
        top_k=top_k,
        min_gap_seconds=min_gap_seconds,
        score_key="pre_risk_score",
    )


def _match_metrics_review(
    selected: list[dict[str, Any]],
    all_records: list[dict[str, Any]],
    *,
    top_k: int,
    min_gap_seconds: int,
) -> dict[str, Any]:
    gold_pool = _dedup_top_k(
        [r for r in all_records if r.get("is_actionable_mistake")],
        top_k=len(all_records),
        min_gap_seconds=min_gap_seconds,
    )
    denom = min(top_k, len(gold_pool))
    k_sel = len(selected)
    n_actionable = sum(1 for r in selected if r.get("is_actionable_mistake"))
    n_pre_ev = sum(1 for r in selected if r.get("has_pre_evidence"))
    n_hindsight = sum(1 for r in selected if r.get("hindsight_high_cost"))
    # Recall against deduped actionable event set capped by Top-K slot budget.
    matched_events = 0
    for ev in gold_pool:
        if any(
            abs(float(s["t"]) - float(ev["t"])) < min_gap_seconds
            for s in selected
            if s.get("is_actionable_mistake")
        ):
            matched_events += 1
    return {
        "selected_count": k_sel,
        "abstained": k_sel == 0,
        "precision": (n_actionable / k_sel) if k_sel > 0 else None,
        "pre_evidence_completeness": (n_pre_ev / k_sel) if k_sel > 0 else None,
        "hindsight_hit_rate": (n_hindsight / k_sel) if k_sel > 0 else None,
        "event_recall_at_k": (matched_events / denom) if denom > 0 else None,
        "has_gold_event": denom > 0,
        "gold_event_count": len(gold_pool),
        "n_actionable": n_actionable,
        "n_pre_ev": n_pre_ev,
    }


def _match_metrics_pre_only(
    selected: list[dict[str, Any]], all_records: list[dict[str, Any]]
) -> dict[str, Any]:
    evaluable = [r for r in selected if r.get("death_30") in (0, 1)]
    deaths = sum(1 for r in evaluable if r.get("death_30") == 1)
    n_pre_ev = sum(1 for r in selected if r.get("has_pre_evidence"))
    total_deaths_match = sum(1 for r in all_records if r.get("death_30") == 1)
    return {
        "selected_count": len(selected),
        "death_precision": (deaths / len(evaluable)) if evaluable else None,
        "pre_evidence_completeness": (n_pre_ev / len(selected)) if selected else None,
        "has_death": total_deaths_match > 0,
        "death_hits": deaths,
        "evaluable_count": len(evaluable),
    }


def _aggregate_review_strategy(per_match: list[dict[str, Any]]) -> dict[str, Any]:
    counts = [m["selected_count"] for m in per_match]
    counts_sorted = sorted(counts)
    n = len(counts_sorted)
    median_cnt = (
        counts_sorted[n // 2]
        if n % 2 == 1
        else round((counts_sorted[n // 2 - 1] + counts_sorted[n // 2]) / 2.0, 2)
    )
    prec_vals = [float(m["precision"]) for m in per_match if m["precision"] is not None]
    ev_vals = [
        float(m["pre_evidence_completeness"])
        for m in per_match
        if m["pre_evidence_completeness"] is not None
    ]
    hind_vals = [
        float(m["hindsight_hit_rate"]) for m in per_match if m["hindsight_hit_rate"] is not None
    ]
    rec_vals = [
        float(m["event_recall_at_k"]) for m in per_match if m["event_recall_at_k"] is not None
    ]
    # Count-distribution buckets
    buckets = {"0": 0, "1": 0, "2": 0, "3": 0, "4+": 0}
    for c in counts:
        if c <= 3:
            buckets[str(c)] += 1
        else:
            buckets["4+"] += 1
    return {
        "matches_total": n,
        "matches_with_selection": sum(1 for c in counts if c > 0),
        "abstention_rate": round(sum(1 for m in per_match if m["abstained"]) / n, 6) if n else None,
        "mean_selected_per_match": _mean([float(c) for c in counts]),
        "median_selected_per_match": median_cnt,
        "selected_count_distribution": buckets,
        "match_equal_precision": _mean(prec_vals),
        "match_equal_precision_n": len(prec_vals),
        "match_equal_pre_evidence_completeness": _mean(ev_vals),
        "match_equal_hindsight_hit_rate": _mean(hind_vals),
        "match_equal_event_recall_at_k": _mean(rec_vals),
        "match_equal_event_recall_n": len(rec_vals),
        "total_selected_clips": sum(counts),
        "total_actionable_hits": sum(m["n_actionable"] for m in per_match),
        "total_pre_evidence_hits": sum(m["n_pre_ev"] for m in per_match),
    }


def _aggregate_pre_only_strategy(per_match: list[dict[str, Any]]) -> dict[str, Any]:
    prec_vals = [float(m["death_precision"]) for m in per_match if m["death_precision"] is not None]
    ev_vals = [
        float(m["pre_evidence_completeness"])
        for m in per_match
        if m["pre_evidence_completeness"] is not None
    ]
    total_eval = sum(m["evaluable_count"] for m in per_match)
    total_hits = sum(m["death_hits"] for m in per_match)
    return {
        "matches_total": len(per_match),
        "match_equal_death_precision": _mean(prec_vals),
        "match_equal_death_precision_n": len(prec_vals),
        "pooled_death_precision": round(total_hits / total_eval, 6) if total_eval else None,
        "total_death_hits": total_hits,
        "total_evaluable": total_eval,
        "match_equal_pre_evidence_completeness": _mean(ev_vals),
    }


def _paired_diffs(
    base_list: list[dict[str, Any]],
    alt_list: list[dict[str, Any]],
    key: str,
    *,
    fill_none_with_zero: bool = False,
) -> list[float]:
    diffs: list[float] = []
    for a, b in zip(base_list, alt_list, strict=True):
        va, vb = a.get(key), b.get(key)
        if fill_none_with_zero:
            va = 0.0 if va is None else float(va)
            vb = 0.0 if vb is None else float(vb)
            diffs.append(va - vb)
        elif isinstance(va, (int, float)) and isinstance(vb, (int, float)):
            diffs.append(float(va) - float(vb))
    return diffs


def evaluate_at_k(
    grouped_matches: dict[int, list[dict[str, Any]]],
    *,
    top_k: int,
    min_gap_seconds: int = DEFAULT_MIN_GAP_S,
) -> dict[str, Any]:
    """Evaluate F2 selector and all baselines at a fixed Top-K budget."""
    match_ids = sorted(grouped_matches)
    rng_review = random.Random(UNIFORM_SEED + top_k)
    rng_pre = random.Random(UNIFORM_SEED + 100 + top_k)

    review_rows: dict[str, list[dict[str, Any]]] = {
        "f2_joint": [],
        "baseline_uniform": [],
        "baseline_distance": [],
        "baseline_hindsight_only": [],
    }
    pre_rows: dict[str, list[dict[str, Any]]] = {
        "f2_pre_risk_only": [],
        "baseline_uniform": [],
        "baseline_distance": [],
    }
    category_counts: dict[str, int] = {
        CAT1_FOG_OVEREXTENSION: 0,
        CAT2_INEFFICIENT_FARM: 0,
        CAT3_EXPOSED_SKIRMISH: 0,
    }
    matches_with_cat: dict[str, int] = {k: 0 for k in category_counts}

    for mid in match_ids:
        recs = grouped_matches[mid]
        sel_f2 = select_casebook_mistakes(recs, top_k=top_k, min_gap_seconds=min_gap_seconds)
        sel_uni = _select_uniform(
            recs, top_k=top_k, min_gap_seconds=min_gap_seconds, rng=rng_review
        )
        sel_dist = _select_single_dim_distance(recs, top_k=top_k, min_gap_seconds=min_gap_seconds)
        sel_hind = _select_hindsight_only(recs, top_k=top_k, min_gap_seconds=min_gap_seconds)

        seen_cats: set[str] = set()
        for item in sel_f2:
            cat = item.get("category")
            if cat in category_counts:
                category_counts[cat] += 1
                seen_cats.add(cat)
        for cat in seen_cats:
            matches_with_cat[cat] += 1

        review_rows["f2_joint"].append(
            _match_metrics_review(sel_f2, recs, top_k=top_k, min_gap_seconds=min_gap_seconds)
        )
        review_rows["baseline_uniform"].append(
            _match_metrics_review(sel_uni, recs, top_k=top_k, min_gap_seconds=min_gap_seconds)
        )
        review_rows["baseline_distance"].append(
            _match_metrics_review(sel_dist, recs, top_k=top_k, min_gap_seconds=min_gap_seconds)
        )
        review_rows["baseline_hindsight_only"].append(
            _match_metrics_review(sel_hind, recs, top_k=top_k, min_gap_seconds=min_gap_seconds)
        )

        # Purely causal pre-decision ranking comparison (0 outcome access)
        pre_f2 = _select_pre_risk_only(recs, top_k=top_k, min_gap_seconds=min_gap_seconds)
        pre_uni = _select_uniform(recs, top_k=top_k, min_gap_seconds=min_gap_seconds, rng=rng_pre)
        pre_dist = _select_single_dim_distance(recs, top_k=top_k, min_gap_seconds=min_gap_seconds)

        pre_rows["f2_pre_risk_only"].append(_match_metrics_pre_only(pre_f2, recs))
        pre_rows["baseline_uniform"].append(_match_metrics_pre_only(pre_uni, recs))
        pre_rows["baseline_distance"].append(_match_metrics_pre_only(pre_dist, recs))

    review_summary = {name: _aggregate_review_strategy(rows) for name, rows in review_rows.items()}
    pre_summary = {name: _aggregate_pre_only_strategy(rows) for name, rows in pre_rows.items()}

    # Match-level paired bootstrap 95% CIs (F2 minus baseline).
    review_comparisons = {}
    for baseline in ("baseline_uniform", "baseline_distance", "baseline_hindsight_only"):
        review_comparisons[f"f2_joint_minus_{baseline}"] = {
            "precision_paired_common": _paired_bootstrap_ci(
                _paired_diffs(review_rows["f2_joint"], review_rows[baseline], "precision")
            ),
            "precision_all_matches_zero_on_empty": _paired_bootstrap_ci(
                _paired_diffs(
                    review_rows["f2_joint"],
                    review_rows[baseline],
                    "precision",
                    fill_none_with_zero=True,
                )
            ),
            "pre_evidence_completeness_common": _paired_bootstrap_ci(
                _paired_diffs(
                    review_rows["f2_joint"],
                    review_rows[baseline],
                    "pre_evidence_completeness",
                )
            ),
            "event_recall_at_k": _paired_bootstrap_ci(
                _paired_diffs(review_rows["f2_joint"], review_rows[baseline], "event_recall_at_k")
            ),
        }

    pre_comparisons = {}
    for baseline in ("baseline_uniform", "baseline_distance"):
        pre_comparisons[f"f2_pre_risk_only_minus_{baseline}"] = {
            "death_precision": _paired_bootstrap_ci(
                _paired_diffs(pre_rows["f2_pre_risk_only"], pre_rows[baseline], "death_precision")
            ),
            "pre_evidence_completeness": _paired_bootstrap_ci(
                _paired_diffs(
                    pre_rows["f2_pre_risk_only"],
                    pre_rows[baseline],
                    "pre_evidence_completeness",
                )
            ),
        }

    return {
        "top_k": top_k,
        "min_gap_seconds": min_gap_seconds,
        "category_counts": category_counts,
        "matches_with_category": matches_with_cat,
        "review_locator": {
            "strategies": review_summary,
            "paired_bootstrap_ci95": review_comparisons,
        },
        "pre_decision_only": {
            "strategies": pre_summary,
            "paired_bootstrap_ci95": pre_comparisons,
        },
    }


def evaluate_casebook_selector(
    classified_records: list[dict[str, Any]],
    *,
    top_k: int = DEFAULT_TOP_K,
    sensitivity_k: int = DEFAULT_SENSITIVITY_K,
    min_gap_seconds: int = DEFAULT_MIN_GAP_S,
) -> dict[str, Any]:
    """Run full zero-fitting evaluation across the 140 development matches."""
    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for rec in classified_records:
        grouped[int(rec["match"])].append(rec)

    all_deaths = sum(1 for r in classified_records if r.get("death_30") == 1)
    all_death_eval = sum(1 for r in classified_records if r.get("death_30") in (0, 1))
    all_actionable = sum(1 for r in classified_records if r.get("is_actionable_mistake"))
    all_hindsight = sum(1 for r in classified_records if r.get("hindsight_high_cost"))
    all_pre_ev = sum(1 for r in classified_records if r.get("has_pre_evidence"))

    death_with_pre = sum(
        1 for r in classified_records if r.get("death_30") == 1 and r.get("has_pre_evidence")
    )
    hindsight_with_pre = sum(
        1 for r in classified_records if r.get("hindsight_high_cost") and r.get("has_pre_evidence")
    )

    cat_totals = {
        CAT1_FOG_OVEREXTENSION: sum(
            1 for r in classified_records if r.get("category") == CAT1_FOG_OVEREXTENSION
        ),
        CAT2_INEFFICIENT_FARM: sum(
            1 for r in classified_records if r.get("category") == CAT2_INEFFICIENT_FARM
        ),
        CAT3_EXPOSED_SKIRMISH: sum(
            1 for r in classified_records if r.get("category") == CAT3_EXPOSED_SKIRMISH
        ),
    }

    # Check archetype breakdown of actionable hits
    by_archetype: dict[str, dict[str, int]] = defaultdict(
        lambda: {"clips": 0, "actionable": 0, "deaths": 0}
    )
    for r in classified_records:
        arch = str(r.get("archetype") or "unknown")
        by_archetype[arch]["clips"] += 1
        if r.get("is_actionable_mistake"):
            by_archetype[arch]["actionable"] += 1
        if r.get("death_30") == 1:
            by_archetype[arch]["deaths"] += 1

    # Also record pre-only score monotonicity check on death_30
    pre_eval_pairs = [
        (float(r["pre_risk_score"]), int(r["death_30"]))
        for r in classified_records
        if r.get("death_30") in (0, 1)
    ]
    death_rate_all = all_deaths / all_death_eval if all_death_eval else 0.0
    high_risk_pairs = [d for s, d in pre_eval_pairs if s >= 4.0]
    mid_risk_pairs = [d for s, d in pre_eval_pairs if 2.0 <= s < 4.0]
    low_risk_pairs = [d for s, d in pre_eval_pairs if s < 2.0]

    def _rate(vals: list[int]) -> dict[str, Any]:
        return {
            "n": len(vals),
            "deaths": sum(vals),
            "rate": round(sum(vals) / len(vals), 6) if vals else None,
        }

    # Guard against NaN/Inf in outputs
    primary = evaluate_at_k(grouped, top_k=top_k, min_gap_seconds=min_gap_seconds)
    sensitivity = evaluate_at_k(grouped, top_k=sensitivity_k, min_gap_seconds=min_gap_seconds)

    # Confirm base rate summary consistency
    assert math.isfinite(death_rate_all)

    return {
        "schema": EVALUATION_SCHEMA,
        "partition": "development_only",
        "real_fits": 0,
        "evaluation_matches_touched": 0,
        "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "uniform_seed": UNIFORM_SEED,
        "config": FROZEN_CONFIG,
        "corpus": {
            "matches": len(grouped),
            "total_clips": len(classified_records),
            "death_30_evaluable": all_death_eval,
            "death_30_positive": all_deaths,
            "death_30_base_rate": round(death_rate_all, 6),
            "clips_with_pre_evidence": all_pre_ev,
            "clips_hindsight_high_cost": all_hindsight,
            "clips_actionable_mistake": all_actionable,
            "death_with_pre_evidence_rate": (
                round(death_with_pre / all_deaths, 6) if all_deaths else None
            ),
            "hindsight_with_pre_evidence_rate": (
                round(hindsight_with_pre / all_hindsight, 6) if all_hindsight else None
            ),
            "category_clip_totals": cat_totals,
            "pre_risk_calibration_bins": {
                "low_lt_2": _rate(low_risk_pairs),
                "mid_2_to_4": _rate(mid_risk_pairs),
                "high_ge_4": _rate(high_risk_pairs),
            },
            "by_archetype": dict(sorted(by_archetype.items())),
        },
        "primary_k3": primary,
        "sensitivity_k5": sensitivity,
    }


def enrich_classified_record(
    pre: dict[str, Any],
    action_payload: dict[str, Any],
    outcome_payload: dict[str, Any],
) -> dict[str, Any]:
    """Combine pre-decision features with post-decision evaluation fields for audit."""
    classified = classify_casebook_mistake(pre, action_payload, outcome_payload)
    pre_eval = score_pre_decision_risk(pre)
    return {
        **classified,
        "match": pre.get("match"),
        "hero": pre.get("hero"),
        "hero_label": pre.get("hero_label"),
        "archetype": pre.get("archetype"),
        "signed_river_depth": pre.get("signed_river_depth"),
        "nearest_ally_t1_t2_landmark_dist": pre.get("nearest_ally_t1_t2_landmark_dist"),
        "has_fog_overextension_signal": pre_eval["has_fog_overextension_signal"],
        "has_exposed_skirmish_signal": pre_eval["has_exposed_skirmish_signal"],
        "has_farm_opportunity_signal": pre_eval["has_farm_opportunity_signal"],
        "bkb_state": pre.get("bkb_state"),
        "tp_state": pre.get("tp_state"),
        "allied_outer_tower_alive": pre.get("allied_outer_tower_alive"),
    }
