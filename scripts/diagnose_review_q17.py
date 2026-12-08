"""Reproduce Q17 development diagnostics using only pinned, saved development artifacts."""

import hashlib
import json
import math
import pickle
import platform
from collections import Counter
from importlib.metadata import version
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from dota_items.contracts.review_study import (
    ACTIONS,
    CaseKey,
    Example,
    fold_for,
    partition_for,
    task_spec,
)
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.modeling.awareness.review_study_evaluation import metrics
from dota_items.modeling.awareness.review_study_inference import predict

REPO = Path(__file__).resolve().parents[1]
STUDY = REPO / "data/review-study-742a-20261202"
RUN = REPO / "reports/review-q17-20261208"
CLOSEOUT_SHA = "4596c83bc18d622d4cbc7f0c338a208d16cc6a8d868382b5cd719f162d39f1f9"
INCOME = "income_neutral_30"
RISK = "risk_death_30"


def checked_bytes(path, digest, root):
    path = root / path
    if not path.is_relative_to(root) or path.resolve(strict=True) != path:
        raise ValueError("Expected a canonical artifact inside the bound development source")
    data = read_source_bytes(path)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Artifact digest differs: {path.name}")
    return data


def document(ref, root=REPO):
    return parse_source_json(checked_bytes(ref["path"], ref["sha256"], root))


def row_key(r):
    return CaseKey(**r["key"])


def known_income(freeze, parent):
    bindings = freeze["training_prepared"]
    if protocol_digest(bindings) != parent["training_prepared_sha256"]:
        raise ValueError("Development preparation list differs")
    known, total = {}, 0
    for b in bindings:
        mid = b["match_id"]
        if (
            b["partition"] != "development"
            or partition_for(mid) != "development"
            or b["build"] != 6999
        ):
            raise ValueError("Outside the fixed 6999 development partition")
        projection = document(b["prepared"], STUDY / "prepared" / str(mid))
        for r in projection["cases"]:
            total += 1
            y = r["labels"][INCOME]
            if y is None:
                continue
            key = row_key(r)
            if key.match != mid or r["fold"] != fold_for(mid) or key in known:
                raise ValueError("Duplicate or misassigned prepared income case")
            known[key] = Example(
                key, r["fold"], tuple(r["static"]), tuple(map(tuple, r["sequence"])), y, r["action"]
            )
    return known, total


def income_components(fold, known):
    records = fold["records"]
    rows = [known[row_key(r)] for r in records]
    if any(
        (r.target, r.action, r.fold) != (s["target"], s["action"], fold["outer_fold"])
        for r, s in zip(rows, records, strict=True)
    ):
        raise ValueError("Prepared case differs from scored target, action or outer fold")
    state = fold["state"]
    outputs = {}

    def forward(backend_id, design, output):
        # Trust originates in the checked-in closeout, then its specific fold and backend bytes.
        digest = fold["backend_sha256"][backend_id]
        path = f"{INCOME}-{fold['outer_fold']}-{digest}.bin"
        model = pickle.loads(checked_bytes(path, digest, RUN))
        if output == "probability":
            if list(model.classes_) != [0, 1]:
                raise ValueError("Occurrence class order differs")
            values = model.predict_proba(design)[:, 1]
        else:
            values = model.predict(design)
        if output in outputs or not np.isfinite(values).all():
            raise ValueError("Duplicate or nonfinite component predictions")
        outputs[output] = values
        return values

    predictions = predict(state, rows, backend_predict=forward)
    expected = [r["predictions"]["two_stage_tree"] for r in records]
    if not np.array_equal(predictions, expected):
        raise ValueError("Component reconstruction differs from original OOF predictions")
    amounts = np.maximum(0, outputs["income"])
    return [
        {**r, "p": float(p), "amount": float(m), "error": float(v) - r["target"]}
        for r, p, m, v in zip(records, outputs["probability"], amounts, predictions, strict=True)
    ]


def income_group(rows, weights):
    """Condition original match weights on the group. Never reweight matches inside each group."""
    if not rows:
        return {"cases": 0, "matches": 0, "population_weight": 0.0}
    w = np.array([weights[r["key"]["match"]] for r in rows])
    p, m, y, err = (np.array([r[k] for r in rows]) for k in ("p", "amount", "target", "error"))

    def avg(x):
        return float(np.average(x, weights=w))

    result = {
        "cases": len(rows),
        "matches": len({r["key"]["match"] for r in rows}),
        "population_weight": float(w.sum()),
        "mean_occurrence_probability": avg(p),
        "observed_nonzero_rate": avg(y > 0),
        "mean_positive_head": avg(m),
        "mean_actual_gold": avg(y),
        "mean_signed_error": avg(err),
        "mae": avg(abs(err)),
    }
    if np.all(y > 0):
        # Two possible orders of moving from observed (1,y) to predicted (p,m).
        # Average the paths to split the product interaction symmetrically.
        sign = np.sign(err)
        occurrence_first = sign * (p - 1) * y
        occurrence_last = sign * (p - 1) * m
        occurrence = (occurrence_first + occurrence_last) / 2
        amount = sign * (1 + p) * (m - y) / 2
        if not np.allclose(occurrence + amount, abs(err), rtol=1e-12, atol=1e-10):
            raise ValueError("Positive-case attribution does not sum to absolute error")
        result["positive_decomposition"] = {
            "occurrence_gold": avg(occurrence),
            "amount_gold": avg(amount),
            "occurrence_first_gold": avg(occurrence_first),
            "amount_after_gold": avg(sign * p * (m - y)),
            "occurrence_last_gold": avg(occurrence_last),
            "amount_before_gold": avg(sign * (m - y)),
            "amount_head_mae_if_occurrence_known": avg(abs(m - y)),
        }
    return result


def summarize_income(rows, threshold):
    counts = Counter(r["key"]["match"] for r in rows)
    weights = {m: 1 / (len(counts) * n) for m, n in counts.items()}

    def split_outcomes(pool):
        return {
            "overall": income_group(pool, weights),
            "zero": income_group([r for r in pool if r["target"] == 0], weights),
            "positive": income_group([r for r in pool if r["target"] > 0], weights),
        }

    result = {}
    for label, pool in (
        ("all", rows),
        ("p90_tail", [r for r in rows if abs(r["error"]) >= threshold]),
    ):
        result[label] = {
            **split_outcomes(pool),
            "positive_under": income_group(
                [r for r in pool if r["target"] > 0 and r["error"] < 0], weights
            ),
            "positive_over": income_group(
                [r for r in pool if r["target"] > 0 and r["error"] > 0], weights
            ),
            "routes": {a: split_outcomes([r for r in pool if r["action"] == a]) for a in ACTIONS},
        }
    # Score occurrence on every known label before conditioning on actual zero or positive income.
    result["occurrence_bins_all_known"] = []
    for i in range(5):
        members = [r for r in rows if min(int(r["p"] * 5), 4) == i]
        group = income_group(members, weights)
        result["occurrence_bins_all_known"].append(
            {
                "lower": i / 5,
                "upper": (i + 1) / 5,
                "cases": group["cases"],
                "matches": group["matches"],
                "population_weight": group["population_weight"],
                "mean_probability": group.get("mean_occurrence_probability"),
                "observed_rate": group.get("observed_nonzero_rate"),
            }
        )
    return result


def risk_table(records, family, expected_ece):
    scored = metrics(records, task_spec(RISK), family)
    if not math.isclose(scored["ece"], expected_ece, abs_tol=1e-12, rel_tol=0):
        raise ValueError("Original five-bin ECE did not reproduce")
    bins = []
    for i, row in enumerate(scored["calibration"]):
        members = [r for r in records if min(int(r["predictions"][family] * 5), 4) == i]
        if len(members) != row["samples"]:
            raise ValueError("Five-bin membership differs from the original metric")
        contribution = (
            row["match_weight"] * abs(row["predicted"] - row["observed"]) if members else 0.0
        )
        bins.append(
            {
                **row,
                "matches": len({r["key"]["match"] for r in members}),
                "deaths": int(sum(r["target"] for r in members)),
                "ece_contribution": contribution,
            }
        )
    return {"ece": scored["ece"], "bins": bins}


def diagnose():
    record = document({"path": "docs/acceptance/review-q17-20261208.json", "sha256": CLOSEOUT_SHA})
    inputs = document(record["inputs"])
    for module in ("review_study_inference", "review_study_evaluation"):
        path = f"src/dota_items/modeling/awareness/{module}.py"
        checked_bytes(path, inputs["producer_sources"][path], REPO)
    runtime = inputs["runtime"]
    if platform.python_version() != runtime["python"] or any(
        version(pkg) != v
        for pkg, v in runtime["packages"].items()
        if pkg in {"numpy", "scipy", "scikit-learn"}
    ):
        raise ValueError("Q17 numerical runtime differs")
    old = document(record["creep"]["old_result"])
    parent = record["parent"]
    freeze = document(old["freeze"])
    if old["freeze"]["sha256"] != parent["freeze_sha256"]:
        raise ValueError("Unexpected parent freeze")
    known, total = known_income(freeze, parent)
    oldrisk = document(old["tasks"][RISK]["development"])
    old_rows = {row_key(r): r for r in oldrisk["predictions"]}
    income, risk = [], []
    for task in (INCOME, RISK):
        spec = record["tasks"][task]
        for i, entry in enumerate(spec["folds"]):
            f = document(entry["receipt"])
            if (f["outer_fold"], f["status"], f["identity"], f["task"], f["candidate"]) != (
                i,
                "completed",
                record["run_identity"],
                task,
                spec["candidate"],
            ):
                raise ValueError("Fold identity differs")
            if any(
                fold_for(row_key(r).match) != i
                or partition_for(row_key(r).match) != "development"
                or r["fold"] != i
                for r in f["records"]
            ):
                raise ValueError("Invalid development validation record")
            if task == INCOME:
                income.extend(income_components(f, known))
            else:
                for r in f["records"]:
                    previous = old_rows[row_key(r)]
                    if (r["fold"], r["target"], r["predictions"]["mean"]) != (
                        previous["fold"],
                        previous["target"],
                        previous["predictions"]["mean"],
                    ):
                        raise ValueError("Risk row differs from original matched baseline")
                    risk.append(
                        {
                            **r,
                            "predictions": {
                                **r["predictions"],
                                "sequence": previous["predictions"]["sequence"],
                            },
                        }
                    )
    for rows, keys, name in [(income, known, INCOME), (risk, old_rows, RISK)]:
        if (
            {row_key(r) for r in rows} != keys.keys()
            or len(rows) != len(keys)
            or len(rows) != record["denominators"][name]["known"]
            or total != record["denominators"][name]["total"]
        ):
            raise ValueError("Development diagnostic denominator differs")
    q17 = record["tasks"]
    threshold = q17[INCOME]["candidate_metrics"]["p90_absolute_error"]
    recomputed = metrics(income, task_spec(INCOME), "two_stage_tree")
    if recomputed["p90_absolute_error"] != threshold:
        raise ValueError("Original tail cutoff did not reproduce")
    risk_sources = {
        "calibrated_sequence": q17[RISK]["candidate_metrics"],
        "mean": q17[RISK]["baseline_metrics"],
        "sequence": old["tasks"][RISK]["comparisons"]["sequence"]["candidate_metrics"],
    }
    return {
        "schema": "review-q17-saved-development-diagnostic/1",
        "run_identity": record["run_identity"],
        "source_closeout_sha256": CLOSEOUT_SHA,
        "denominators": record["denominators"],
        "new_fits": 0,
        "holdout_payloads_read": 0,
        "p90_cutoff": threshold,
        "exactly_reproduced_income_predictions": len(income),
        "income": summarize_income(income, threshold),
        "risk": {name: risk_table(risk, name, ref["ece"]) for name, ref in risk_sources.items()},
    }


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        print(json.dumps(diagnose(), ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2))
