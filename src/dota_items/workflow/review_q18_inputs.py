"""Authenticate Q18's original development population and run the zero-fit forwards."""

import hashlib
import pickle
import platform
from collections import Counter
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path

import numpy as np
from scipy.special import expit

from dota_items.contracts.review_study import (
    ACTIONS,
    CaseKey,
    Example,
    fold_for,
    partition_for,
    validate_example,
)
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.review_study_artifacts import source_closure
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.modeling.awareness.review_q18 import (
    check_outer_trees,
    inner_pools,
    occurrence_forward,
    paired_income,
    proposed_slots,
)
from dota_items.modeling.awareness.review_q18_fit import TASK, check_tree, selected_columns
from dota_items.modeling.awareness.review_study_evaluation import support
from dota_items.modeling.awareness.review_study_inference import predict
from dota_items.storage import file_hash

REPO = Path(__file__).resolve().parents[3]
STUDY = REPO / "data/review-study-742a-20261202"
Q17 = REPO / "reports/review-q17-20261208"
PROTOCOL = {
    "path": "configs/acceptance/review-q18.json",
    "sha256": "0ec72ed83f769e9eb1188d190fad25f565d65247ac6e2e0a30200225910c5574",
}


class Sources:
    """Digest the exact consumed bytes, including each binary before deserialization."""

    def __init__(self):
        self.files = {}

    def read(self, ref, root=REPO):
        path = root / ref["path"]
        if not path.is_relative_to(root) or path.resolve(strict=True) != path:
            raise ValueError(f"Expected canonical source below {root}: {path}")
        data = read_source_bytes(path)
        digest = hashlib.sha256(data).hexdigest()
        if digest != ref["sha256"]:
            raise ValueError(f"{path.name}: expected {ref['sha256']}, observed {digest}")
        self.files[str(path.relative_to(REPO))] = digest
        return data

    def document(self, ref, root=REPO):
        return parse_source_json(self.read(ref, root))


def environment(packages):
    return {
        "implementation": platform.python_implementation(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "packages": {name: version(name) for name in packages},
    }


def producer():
    paths = source_closure(("dota_items.workflow.review_q18",))
    paths["scripts/review_q18.py"] = file_hash(REPO / "scripts/review_q18.py")
    return paths


def example(case):
    return Example(
        CaseKey(**case["key"]),
        case["fold"],
        tuple(case["static"]),
        tuple(map(tuple, case["sequence"])),
        case["target"],
        case["action"],
    )


def population(plan, close, sources):
    parent = close["parent"]
    sources.read(
        {
            "path": "data/review-studies/review-study-742a-v1.json",
            "sha256": parent["authority_sha256"],
        }
    )
    sources.read({"path": "protocol.json", "sha256": parent["protocol_sha256"]}, STUDY)
    registry = sources.document(
        {"path": "registry.json", "sha256": parent["sealed_registry_sha256"]}, STUDY
    )
    if registry["evaluation_state"] != "sealed":
        raise ValueError("Original evaluation registry is not sealed")
    model = registry["modeling"]
    if (
        model["active_freeze"]["sha256"] != parent["freeze_sha256"]
        or model["receipt"]["sha256"] != parent["development_receipt_sha256"]
    ):
        raise ValueError("Original freeze or development receipt differs")
    freeze = sources.document(model["active_freeze"], STUDY)
    original = sources.document(model["receipt"], STUDY)
    bindings = freeze["training_prepared"]
    matches = [b["match_id"] for b in bindings]
    if (
        protocol_digest(bindings) != parent["training_prepared_sha256"]
        or bindings != original["training_prepared"]
        or len(set(matches)) != plan["population"]["development_matches"]
        or protocol_digest(matches) != plan["original_match_list_sha256"]
    ):
        raise ValueError("Original 140-match development manifest differs")
    cases = {}
    for b in bindings:
        mid = b["match_id"]
        if (b["partition"], partition_for(mid), b["build"]) != (
            "development",
            "development",
            plan["build"],
        ):
            raise ValueError("Reference outside the registered development population")
        projection = sources.document(b["prepared"], STUDY / "prepared" / str(mid))
        if (projection["match_id"], projection["build"], projection["patch"]) != (
            mid,
            plan["build"],
            plan["patch"],
        ):
            raise ValueError("Prepared development match, build or patch differs")
        for r in projection["cases"]:
            key = CaseKey(**r["key"])
            y = r["labels"][TASK.name]
            reason = r["missing_reasons"].get(TASK.name)
            if (
                key in cases
                or key.match != mid
                or r["fold"] != fold_for(mid)
                or (y is None) != (reason is not None)
            ):
                raise ValueError(f"Duplicate/misassigned case or inconsistent missing state: {key}")
            item = {k: r[k] for k in ("key", "fold", "static", "sequence", "action")}
            cases[key] = {**item, "target": y, "missing_reason": reason}
            validate_example(example(cases[key]), TASK)
    original_task = sources.document(original["tasks"][TASK.name]["development"], STUDY)
    baseline = {}
    for row in original_task["predictions"]:
        key = CaseKey(**row["key"])
        if key in baseline or any(row[c] != cases[key][c] for c in ("target", "action", "fold")):
            raise ValueError(f"Frozen route mean key, label or fold differs: {key}")
        baseline[key] = row["predictions"]["mean"]
    if baseline.keys() != {k for k, c in cases.items() if c["target"] is not None}:
        raise ValueError("Frozen route mean does not cover exactly the known keys")
    return (
        matches,
        sorted(cases.values(), key=lambda c: tuple(c["key"][s] for s in ("match", "hero", "t"))),
        baseline,
    )


def outer_forward(k, rows, train, baseline, receipt, tree_spec, sources):
    seed = proposed_slots(k)[-1][1]
    validation = [r for r in rows if r.fold == k and r.target is not None]
    keys = [r.key for r in validation]
    if receipt["attempts"] != [["nonzero", seed], ["positive", seed]] or receipt[
        "validation_known_keys"
    ] != [asdict(key) for key in keys]:
        raise ValueError("Outer seeds or held-out keys differ")
    traces = {}
    models = {}
    for trace, component, role, leaf in zip(
        receipt["trace"],
        receipt["components"],
        ("nonzero", "positive"),
        ("occurrence", "positive"),
        strict=True,
    ):
        training = [
            r for r in train if r.target is not None and (role == "nonzero" or r.target > 0)
        ]
        target_counts = Counter(
            float(r.target > 0 if role == "nonzero" else r.target) for r in training
        )
        if (
            role == "nonzero"
            and target_counts.keys() != {0, 1}
            or role == "positive"
            and (len(training) < 40 or {r.action for r in training} != set(ACTIONS))
            or target_counts != {float(y): n for y, n in trace["target_counts"].items()}
        ):
            raise ValueError(f"Outer {k} {role} class/route support or training labels differ")
        state = receipt["state"]["model"][leaf]
        columns = selected_columns(training)
        if (
            component != {"role": role, "seed": seed, "state": state}
            or (trace["role"], trace["outer_fold"], trace["seed"], trace["inner_fold"])
            != (role, k, seed, None)
            or state["input_columns"] != columns
            or trace["diagnostics"]["input_columns"] != columns
            or trace["train_matches"] != sorted({r.key.match for r in training})
            or protocol_digest(state) != trace["model_sha256"]
        ):
            raise ValueError(f"Outer {k} {role} trace, training columns or seed differs")
        traces[role] = [CaseKey(*t) for t in trace["train_case_keys"]]
        backend_id = state["backend_id"]
        digest = receipt["backend_sha256"][backend_id]
        blob = sources.read({"path": f"{TASK.name}-{k}-{digest}.bin", "sha256": digest}, Q17)
        backend = pickle.loads(blob)
        check_tree(backend, tree_spec[role + "_parameters"], columns, seed)
        models[backend_id] = backend
    check_outer_trees(train, k, occurrence_keys=traces["nonzero"], amount_keys=traces["positive"])
    saved = {}
    for record in receipt["records"]:
        key = CaseKey(**record["key"])
        if key in saved or record["predictions"]["mean"] != baseline[key]:
            raise ValueError(f"Outer {k} duplicated key or different original mean at {key}")
        saved[key] = record
    if saved.keys() != set(keys) or any(
        (saved[r.key]["target"], saved[r.key]["action"], saved[r.key]["fold"])
        != (r.target, r.action, k)
        for r in validation
    ):
        raise ValueError("Outer scoring target, action or key set differs")
    outputs = {}

    def forward(backend_id, design, output):
        if output in outputs:
            raise ValueError(f"Repeated {output} forward in fold {k}")
        if output == "probability":
            outputs[output] = occurrence_forward(models[backend_id], design)
            return outputs[output][1]
        outputs[output] = models[backend_id].predict(design)
        return outputs[output]

    product = predict(receipt["state"], validation, backend_predict=forward)
    z, p = outputs["probability"]
    clipped = np.maximum(0, outputs["income"])
    occurrence = dict(zip(keys, zip(z, p, strict=True), strict=True))
    amounts = dict(zip(keys, clipped, strict=True))
    frozen = {key: saved[key]["predictions"]["two_stage_tree"] for key in keys}
    failures, forwards = [], []
    for index, key in enumerate(keys):
        unit = float(expit(z[index])) * float(clipped[index])
        native = float(product[index])
        row = {
            "key": asdict(key),
            "z": float(z[index]),
            "old_probability": float(p[index]),
            "amount": float(clipped[index]),
            "q17": frozen[key],
            "mean": baseline[key],
        }
        forwards.append(row)
        if native != frozen[key] or unit != frozen[key]:
            failures.append(
                {**row, "unit_product": unit, "q17_forward": native, "delta": unit - frozen[key]}
            )
    if not failures:
        paired_income(
            k, keys, occurrence=occurrence, amounts=amounts, saved_products=frozen, slope=1
        )
    return {
        "outer": k,
        "rows": forwards,
        "identity_mismatches": failures,
        "max_probability_difference": float(np.max(np.abs(expit(z) - p))),
        "components": receipt["components"],
        "backend_sha256": receipt["backend_sha256"],
        "known_matches": len({r.key.match for r in validation}),
    }


def prepare(plan, sources):
    sources.read(plan["decision"])
    close = sources.document(plan["q17_closeout"])
    sources.read(plan["q17_diagnostic"])
    ledger = sources.document(close["cumulative_fit_ledger"])
    original_inputs = sources.document(close["inputs"])
    old_plan = sources.document(close["protocol"])
    actual_runtime = environment(original_inputs["runtime"]["packages"])
    if (
        actual_runtime != original_inputs["runtime"]
        or ledger["header"]["identity"] != close["run_identity"]
    ):
        raise ValueError(f"Q17 runtime or ledger identity differs: {actual_runtime}")
    for path, digest in original_inputs["producer_sources"].items():
        sources.read({"path": path, "sha256": digest})
    tree_spec = old_plan["execution"]["two_stage_tree"]
    schedule = [
        {"outer": k, "role": role, "seed": seed}
        for k in range(5)
        for role, seed in proposed_slots(k)
    ]
    if tree_spec["nonzero_parameters"] != plan["tree_parameters"] or schedule != plan["slots"]:
        raise ValueError("Q18 tree parameters or 20 slots differ from registration")
    matches, cases, baseline = population(plan, close, sources)
    rows = [example(c) for c in cases]
    known = [c for c in cases if c["target"] is not None]
    counts = {
        "development_matches": len(matches),
        "known_matches": len({r["key"]["match"] for r in known}),
        "known": len(known),
        "unknown": len(cases) - len(known),
        "positive": sum(c["target"] > 0 for c in known),
        "zero": sum(c["target"] == 0 for c in known),
        "total": len(cases),
        "scored_by_fold": [sum(c["fold"] == k for c in known) for k in range(5)],
        "missing_reasons": dict(Counter(c["missing_reason"] for c in cases if c["target"] is None)),
    }
    if counts != plan["population"] or not support(known, TASK)["eligible"]:
        raise ValueError(f"Development denominator/support differs: {counts}")
    folds = []
    for k, entry in zip(range(5), close["tasks"][TASK.name]["folds"], strict=True):
        ref = entry["receipt"]
        charge_ref = ledger["steps"][f"{TASK.name}-{k}"]["receipt"]
        if (REPO / ref["path"], ref["sha256"]) != (Path(charge_ref["path"]), charge_ref["sha256"]):
            raise ValueError(f"Q17 ledger and closeout differ at outer {k}")
        receipt = sources.document(ref)
        if (
            receipt["outer_fold"],
            receipt["status"],
            receipt["identity"],
            receipt["task"],
            receipt["candidate"],
        ) != (k, "completed", close["run_identity"], TASK.name, "two_stage_tree"):
            raise ValueError(f"Q17 receipt identity differs at outer {k}")
        train = [r for r in rows if r.fold != k]
        try:
            bound = outer_forward(k, rows, train, baseline, receipt, tree_spec, sources)
            bound["inner"] = [
                {
                    "seed": pool.seed,
                    "input_columns": selected_columns(pool.training),
                    "training_keys_sha256": protocol_digest([asdict(r.key) for r in pool.training]),
                    "scoring_keys_sha256": protocol_digest([asdict(r.key) for r in pool.scoring]),
                    "training_cases": len(pool.training),
                    "scoring_cases": len(pool.scoring),
                }
                for pool in inner_pools(train, k)
            ]
        except (ValueError, KeyError) as exc:
            raise ValueError(f"Outer {k}: {exc}") from exc
        folds.append(bound)
    return {
        "cases": cases,
        "matches": matches,
        "folds": folds,
        "runtime": actual_runtime,
        "denominators": counts,
        "sources": sources.files,
        "producer_sources": producer(),
    }
