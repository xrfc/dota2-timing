"""Authenticate the original development evidence without opening a holdout payload."""

from collections import Counter
from pathlib import Path

from dota_items.contracts.review_q17 import PROTOCOL_SHA256, approved_protocol
from dota_items.contracts.review_study import PRIMARY_TASKS, CaseKey, Example, task_spec
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.review_study_artifacts import require_pilot, source_closure, verified_reference
from dota_items.data.review_study_registry import AUTHORIZATION_ANCHOR, load
from dota_items.data.review_study_versions import read_versioned_study
from dota_items.data.source_io import read_source_bytes
from dota_items.storage import file_hash
from dota_items.workflow.review_study_modeling import producer_binding, validate_prepared_match

REPO = Path(__file__).resolve().parents[3]
ROOT = REPO / "data/review-study-742a-20261202"
OUTPUT = REPO / "reports/review-q17-20261208"
PROTOCOL = REPO / "configs/acceptance/review-q17.json"


def _examples(cases, name):
    task = task_spec(name)
    return [
        Example(
            CaseKey(**r["key"]),
            r["fold"],
            tuple(r["static"]),
            tuple(tuple(frame) for frame in r["sequence"]),
            r["labels"][name],
            r["action"] if task.condition_on_action else None,
        )
        for r in cases
    ]


def development_inputs():
    plan = approved_protocol(read_source_bytes(PROTOCOL))
    verified_reference(plan["decision"], REPO)
    parent = plan["parent"]
    snapshot = read_versioned_study(
        ROOT, authority_path=AUTHORIZATION_ANCHOR, authority_sha256=parent["authority_sha256"]
    )
    if (
        snapshot.registry_sha256 != parent["sealed_registry_sha256"]
        or snapshot.evaluation_state != "sealed"
    ):
        raise ValueError("Original sealed ledger checkpoint differs")
    registry = load(ROOT / "registry.json")
    model = registry["modeling"]
    if (
        model["run_id"] != parent["run"]
        or model["active_freeze"]["sha256"] != parent["freeze_sha256"]
        or model["receipt"]["sha256"] != parent["development_receipt_sha256"]
    ):
        raise ValueError("Parent development identity differs")
    freeze = load(verified_reference(model["active_freeze"], ROOT))
    original = load(verified_reference(model["receipt"], ROOT))
    preflight = load(
        verified_reference(
            {
                "path": "diagnostics/development-training-preflight-002/receipt.json",
                "sha256": parent["preflight_sha256"],
            },
            ROOT,
        )
    )
    bindings = freeze["training_prepared"]
    if (
        protocol_digest(bindings) != parent["training_prepared_sha256"]
        or bindings != original["training_prepared"]
    ):
        raise ValueError("Development preparations differ from the fixed list")
    ids = [b["match_id"] for b in bindings]
    if len(ids) != 140 or protocol_digest(ids) != parent["development_match_list_sha256"]:
        raise ValueError("Development matches differ from the fixed list")
    counts = Counter((it["partition"], it["status"]) for it in registry["matches"].values())
    if counts != {
        ("development", "prepared"): 140,
        ("development", "excluded"): 3,
        ("evaluation", "downloaded"): 60,
    }:
        raise ValueError("Unexpected registration status")
    require_pilot(ROOT, registry)
    production = producer_binding()
    if production != freeze["producer_binding"]:
        raise ValueError("Original producer sources or environment changed")
    creep = freeze["models"]["income_creep_30"]
    verified_reference(creep["artifact"], ROOT)
    cases = []
    for binding in bindings:
        mid = str(binding["match_id"])
        if binding["partition"] != "development" or binding["build"] != plan["build"]:
            raise ValueError("Refusing input outside the approved development population")
        data = validate_prepared_match(ROOT, registry, mid, registry["matches"][mid])
        if data["binding"] != binding:
            raise ValueError("Prepared match differs from the frozen development input")
        cases.extend(data["projection"]["cases"])
    cases.sort(key=lambda r: (r["key"]["match"], r["key"]["hero"], r["key"]["t"]))
    tasks, baselines, denominators = {}, {}, {}
    for name in PRIMARY_TASKS:
        rows = _examples(cases, name)
        known = {r.key: r for r in rows if r.target is not None}
        old = load(verified_reference(original["tasks"][name]["development"], ROOT))
        baseline = {}
        for record in old["predictions"]:
            key = CaseKey(**record["key"])
            row = known[key]
            if key in baseline or (record["fold"], record["target"], record.get("action")) != (
                row.fold,
                row.target,
                row.action,
            ):
                raise ValueError("Original baseline key, fold, action or target differs")
            baseline[key] = record["predictions"]["mean"]
        if (
            baseline.keys() != known.keys()
            or len(known) != preflight["tasks"][name]["known_labels"]
        ):
            raise ValueError("Original baseline or known label coverage differs")
        tasks[name], baselines[name] = rows, baseline
        denominators[name] = {
            "total": len(rows),
            "known": len(known),
            "unknown": len(rows) - len(known),
            "known_matches": len({k.match for k in known}),
            "missing_reasons": preflight["tasks"][name]["recorded_missing_reasons"],
        }
    sources = source_closure(("dota_items.workflow.review_q17",))
    sources["scripts/review_q17.py"] = file_hash(REPO / "scripts/review_q17.py")
    identity = {
        "protocol_sha256": PROTOCOL_SHA256,
        "decision_sha256": plan["decision"]["sha256"],
        "parent": parent,
        "budget_identity": snapshot.budget_identity,
        "evaluation_identity": snapshot.evaluation_identity,
        "evaluation_state": snapshot.evaluation_state,
        "parent_counters": dict(snapshot.counters),
        "excluded": 3,
        "sealed": 60,
        "development_matches": len(ids),
        # Original projection used neither external map_context nor save_means.
        "map_sha256": protocol_digest(
            {"map_context": None, "projection": preflight["preparation_producer"]}
        ),
        "mechanics_sha256": protocol_digest({"model_mechanics_features": [], "save_means": None}),
        "parser_sha256": protocol_digest(preflight["preparation_producer"]),
        "creep": creep["artifact"]["sha256"],
        "denominators": denominators,
        "producer_sources": sources,
        "runtime": production["runtime"],
    }
    return plan, identity, tasks, baselines
