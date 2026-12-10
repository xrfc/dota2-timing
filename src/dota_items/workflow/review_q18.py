"""Run or replay the Q18 development experiment at its single authorized location."""

from dataclasses import asdict

from threadpoolctl import threadpool_limits

from dota_items.contracts.review_study import CaseKey
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.review_q18_ledger import durable, execute_slots, slot_result
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.review_study_registry import load, study_lock
from dota_items.modeling.awareness.review_q18 import (
    ScoreBatch,
    calibration_inputs,
    inner_pools,
    paired_income,
)
from dota_items.modeling.awareness.review_q18_evaluation import summarize
from dota_items.modeling.awareness.review_q18_fit import fit_inner, fit_slope
from dota_items.workflow.review_q18_inputs import (
    PROTOCOL,
    REPO,
    Sources,
    environment,
    example,
    prepare,
    producer,
)

LEDGER = REPO / "data/review-studies/review-q18-20261210-ledger.json"
OUTPUT = REPO / "reports/review-q18-20261210"
HEADER = {
    "schema": "q18-development-ledger/1",
    "protocol": PROTOCOL,
    "ledger": str(LEDGER.relative_to(REPO)),
    "output": str(OUTPUT.relative_to(REPO)),
}


def save_artifact(name, value):
    durable(OUTPUT / name, value, immutable=True)
    return {"path": name, "sha256": protocol_digest(value)}


def read_artifact(ref):
    return load(verified_reference(ref, OUTPUT))


def preflight_summary(snapshot):
    return {
        "denominators": snapshot["denominators"],
        "folds": [
            {
                "outer": f["outer"],
                "known": len(f["rows"]),
                "known_matches": f["known_matches"],
                "exact_products": len(f["rows"]) - len(f["identity_mismatches"]),
                "different_products": len(f["identity_mismatches"]),
                "max_absolute_product_difference": max(
                    (abs(d["delta"]) for d in f["identity_mismatches"]), default=0.0
                ),
                "max_probability_difference": f["max_probability_difference"],
            }
            for f in snapshot["folds"]
        ],
    }


def inspect_snapshot(journal):
    snap = read_artifact(journal["preflight"])
    if journal["identity"] != protocol_digest(
        {"header": HEADER, "preflight": journal["preflight"]}
    ):
        raise ValueError("Q18 input identity differs")
    if snap["producer_sources"] != producer() or snap["runtime"] != environment(
        snap["runtime"]["packages"]
    ):
        raise ValueError("Q18 producer sources or numerical environment differ")
    for path, digest in snap["sources"].items():
        verified_reference({"path": path, "sha256": digest}, REPO)
    return snap


def establish(plan, sources, journal):
    snapshot = prepare(plan, sources)
    journal["preflight"] = save_artifact("preflight.json", snapshot)
    journal["identity"] = protocol_digest({"header": HEADER, "preflight": journal["preflight"]})
    summary = preflight_summary(snapshot)
    journal["status"] = (
        "preflight_failed" if any(f["different_products"] for f in summary["folds"]) else "ready"
    )
    if journal["status"] == "preflight_failed":
        journal["error"] = "Unit-slope income differs from the exact Q17 product"
    durable(LEDGER, journal)
    return summary


def load_batches(results):
    return [
        ScoreBatch(
            item["seed"],
            tuple(CaseKey(**k) for k in item["train_keys"]),
            tuple((CaseKey(**k), z) for k, z in item["keyed_scores"]),
        )
        for item in results
    ]


def outer_records(fold, scoring, slope):
    bound = {CaseKey(**r["key"]): r for r in fold["rows"]}
    pairs = paired_income(
        fold["outer"],
        [r.key for r in scoring],
        occurrence={k: (v["z"], v["old_probability"]) for k, v in bound.items()},
        amounts={k: v["amount"] for k, v in bound.items()},
        saved_products={k: v["q17"] for k, v in bound.items()},
        slope=slope,
    )
    records = []
    for r in scoring:
        pair = pairs[r.key]
        records.append(
            {
                "key": asdict(r.key),
                "action": r.action,
                "fold": r.fold,
                "target": r.target,
                "amount": pair.amount,
                "old_probability": pair.old_probability,
                "new_probability": pair.new_probability,
                "predictions": {
                    "mean": bound[r.key]["mean"],
                    "q17": pair.old_income,
                    "tree": pair.new_income,
                },
                "absolute_error_delta": abs(pair.new_income - r.target)
                - abs(pair.old_income - r.target),
            }
        )
    return records


def schedule(plan, snapshot, journal, *, replay):
    rows = [example(c) for c in snapshot["cases"]]
    training = [[r for r in rows if r.fold != k] for k in range(5)]
    scoring = [[r for r in rows if r.fold == k and r.target is not None] for k in range(5)]
    pools = [inner_pools(train, k) for k, train in enumerate(training)]

    def dispatch(slot, previous):
        k, seed = slot["outer"], slot["seed"]
        fold = snapshot["folds"][k]
        if slot["role"] == "nonzero":
            pool, spec = next(
                (pool, s)
                for pool, s in zip(pools[k], fold["inner"], strict=True)
                if pool.seed == seed
            )
            if (
                protocol_digest([asdict(r.key) for r in pool.training])
                != spec["training_keys_sha256"]
                or protocol_digest([asdict(r.key) for r in pool.scoring])
                != spec["scoring_keys_sha256"]
            ):
                raise ValueError("Inner keys differ from preflight")
            return fit_inner(pool, plan["tree_parameters"], spec["input_columns"])
        inputs = calibration_inputs(training[k], k, load_batches(previous))
        fit = fit_slope(inputs, plan["calibration"])
        return {
            "fit": fit,
            "train_keys": [asdict(key) for key, _, _ in inputs],
            "score_keys": [asdict(r.key) for r in scoring[k]],
            "inner_scores_and_labels_sha256": protocol_digest(
                [(asdict(key), z, y) for key, z, y in inputs]
            ),
            "records": outer_records(fold, scoring[k], fit["slope"]),
        }

    results = execute_slots(
        LEDGER, OUTPUT, journal["identity"], plan["slots"], None if replay else dispatch
    )
    records, fits = [], []
    for k, fold in enumerate(snapshot["folds"]):
        inner = results[4 * k : 4 * k + 3]
        inputs = calibration_inputs(training[k], k, load_batches(inner))
        fit = results[4 * k + 3]
        expected_records = outer_records(fold, scoring[k], fit["fit"]["slope"])
        if (
            fit["train_keys"] != [asdict(key) for key, _, _ in inputs]
            or fit["inner_scores_and_labels_sha256"]
            != protocol_digest([(asdict(key), z, y) for key, z, y in inputs])
            or fit["score_keys"] != [r["key"] for r in expected_records]
            or fit["records"] != expected_records
            or not fit["fit"]["converged"]
            or len(expected_records) != plan["population"]["scored_by_fold"][k]
        ):
            raise ValueError(f"Fold {k} paired records or calibration source differs on replay")
        records.extend(expected_records)
        fits.append(fit["fit"])
    result = summarize(records, fits)
    return {
        **result,
        "status": "development_passed"
        if result["income"]["passed"]
        else "development_not_promoted",
    }


def public_status(journal):
    steps = journal["steps"]
    return {
        "schema": "q18-development-result/1",
        "status": journal["status"],
        "protocol_sha256": PROTOCOL["sha256"],
        "run_identity": journal.get("identity"),
        "cumulative_ledger_sha256": protocol_digest(journal),
        "development_result": journal.get("result"),
        "preflight": journal.get("preflight"),
        "charged_development_fits": len(steps),
        "inner_tree_charges": sum(s["slot"]["role"] == "nonzero" for s in steps),
        "slope_charges": sum(s["slot"]["role"] == "calibration" for s in steps),
        "final_fits": 0,
        "sealed_matches": 60,
        "holdout_payloads_read": 0,
        **({"error": journal["error"]} if "error" in journal else {}),
    }


def terminal_failure(journal, phase, exc):
    journal["status"] = phase
    journal["error"] = f"{type(exc).__name__}: {exc}"
    durable(LEDGER, journal)


def failure_report(journal, *, verify=False):
    result = public_status(journal)
    if "preflight" in journal:
        result.update(preflight_summary(read_artifact(journal["preflight"])))
    if journal["steps"]:
        result["last_charged_slot"] = journal["steps"][-1]["slot"]
        result["complete_receipts"] = sum("receipt_sha256" in s for s in journal["steps"])
    if verify and journal["status"] == "technical_failure":
        for index, step in enumerate(journal["steps"]):
            if "receipt_sha256" in step:
                slot_result(
                    OUTPUT, index, step["slot"], journal["identity"], step["receipt_sha256"]
                )
    if verify and journal["status"] == "preflight_failed":
        if journal["steps"]:
            raise ValueError("Preflight failure cannot have fit charges")
        if journal["error"] != "ValueError: Interrupted preflight; zero fits":
            try:
                sources = Sources()
                repeat = prepare(sources.document(PROTOCOL), sources)
            except Exception as exc:
                if f"{type(exc).__name__}: {exc}" != journal["error"]:
                    raise ValueError("Zero-fit preflight error differs on replay") from exc
            else:
                if protocol_digest(repeat) != journal["preflight"]["sha256"]:
                    raise ValueError("Zero-fit preflight failure did not reproduce")
    return result


def run(mode):
    if mode not in ("preflight", "develop", "verify"):
        raise ValueError("Expected preflight, develop or verify")
    if any(path != path.resolve() for path in (LEDGER, OUTPUT)):
        raise ValueError("Q18 ledger/output must use the registered canonical paths")
    with study_lock(LEDGER.parent), threadpool_limits(limits=1):
        # The existing ledger is inspected before the inputs or any fit are opened.
        fresh = not LEDGER.exists()
        if fresh:
            if mode != "preflight" or OUTPUT.exists():
                raise ValueError("Missing original Q18 ledger; cannot start or reset budget")
            OUTPUT.mkdir()
            durable(
                LEDGER, {"header": HEADER, "status": "preflighting", "steps": []}, immutable=True
            )
        journal = load(LEDGER)
        if journal["header"] != HEADER or not OUTPUT.is_dir():
            raise ValueError("Q18 ledger authority or output differs")
        if fresh:
            try:
                sources = Sources()
                plan = sources.document(PROTOCOL)
                if (plan["output"], plan["ledger"]) != (HEADER["output"], HEADER["ledger"]):
                    raise ValueError("Protocol and ledger locations differ")
                summary = establish(plan, sources, journal)
            except Exception as exc:
                terminal_failure(journal, "preflight_failed", exc)
                summary = {}
            return {**public_status(journal), **summary}
        if journal["status"] == "preflighting":
            if mode == "verify":
                raise ValueError("Interrupted preflight has no committed receipt")
            terminal_failure(
                journal, "preflight_failed", ValueError("Interrupted preflight; zero fits")
            )
        if journal["status"] in ("preflight_failed", "technical_failure"):
            return failure_report(journal, verify=mode == "verify")
        try:
            snap = inspect_snapshot(journal)
            plan = Sources().document(PROTOCOL)
            completed = journal["status"] in ("development_passed", "development_not_promoted")
            if mode == "preflight" or mode == "verify" and not completed:
                if mode == "verify":
                    raise ValueError("No terminal Q18 result to verify")
                return {**public_status(journal), **preflight_summary(snap)}
            if not completed and journal["status"] != "ready":
                raise ValueError("Unexpected Q18 ledger state")
            result = schedule(plan, snap, journal, replay=completed)
            if completed:
                if (
                    read_artifact(journal["result"]) != result
                    or journal["status"] != result["status"]
                ):
                    raise ValueError("Recomputed Q18 development result differs")
            else:
                journal = load(LEDGER)
                journal["result"] = save_artifact("development.json", result)
                journal["status"] = result["status"]
                durable(LEDGER, journal)
            return {**public_status(journal), "denominators": snap["denominators"], **result}
        except Exception as exc:
            if mode != "develop" or journal["status"] != "ready":
                raise
            journal = load(LEDGER)  # Includes the durable charge of a failed/interrupted call.
            terminal_failure(journal, "technical_failure", exc)
            return failure_report(journal)
