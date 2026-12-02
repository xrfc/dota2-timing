"""Reviewable B5 experiment preparation and synthetic end-to-end comparisons.

This entry never fits real replay data. Promotion criteria and a new independent
evaluation source remain research decisions; legacy models are never loaded.
"""

import tempfile
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path

from dota_items.contracts.b5_experiment import (
    ACTIONS,
    TASK_NAMES,
    CaseKey,
    experiment_spec,
    fold_for,
    task_spec,
)
from dota_items.data.atomic_directory import publish_directory
from dota_items.data.awareness_split import is_holdout
from dota_items.data.b5_experiment import build_examples, death_windows
from dota_items.data.b5_experiment_io import inspect_sources, read_match
from dota_items.data.patch_asset_evidence import EvidencePins
from dota_items.modeling.awareness.b5_experiment import cross_validate
from dota_items.storage import digest, file_hash, json_bytes

ROOT = Path(__file__).resolve().parents[4]
PRODUCER = (
    "src/dota_items/contracts/b5_experiment.py",
    "src/dota_items/data/b5_experiment.py",
    "src/dota_items/data/b5_experiment_io.py",
    "src/dota_items/data/awareness_split.py",
    "src/dota_items/data/source_io.py",
    "src/dota_items/data/patch_asset_evidence.py",
    "src/dota_items/data/atomic_directory.py",
    "src/dota_items/modeling/awareness/b5_experiment.py",
    "src/dota_items/modeling/awareness/action_features.py",
    "src/dota_items/experiments/awareness/b5_experiment.py",
    "src/dota_items/storage.py",
    "scripts/b5_experiment.py",
)


def _read_pinned(path, pins):
    return pins.read(pins.track(Path(path).resolve()))


def _setup(spec_path):
    pins = EvidencePins()
    for name in PRODUCER:
        pins.track(ROOT / name)
    spec = _read_pinned(spec_path, pins)
    if spec != experiment_spec():
        raise ValueError("protocol differs from the registered B5 task version")
    return spec, pins


def check(spec_path):
    spec, pins = _setup(spec_path)
    pins.verify()
    return {
        "schema": "b5-experiment-protocol-check/1",
        "spec_sha256": digest(spec),
        "tasks": list(TASK_NAMES),
        "real_training_executed": False,
        "recommendation_available": False,
        "pending_research_decisions": [
            name for name, value in spec["promotion"].items() if value is None
        ],
    }


def _write(directory, name, value):
    path = directory / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json_bytes(value))


def _publish(output, spec, documents, pins, *, purpose, context=None):
    output = Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("output must be a new directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".b5-experiment-", dir=output.parent) as temporary:
        staging = Path(temporary) / "result"
        staging.mkdir()
        _write(staging, "spec.json", spec)
        for name, value in documents.items():
            _write(staging, name, value)
        payloads = {
            str(path.relative_to(staging)): file_hash(path)
            for path in sorted(staging.rglob("*.json"))
        }
        receipt = {
            "schema": "b5-experiment-receipt/1",
            "purpose": purpose,
            "protocol_sha256": digest(spec),
            "outputs_sha256": payloads,
            "inputs_and_producer_sha256": pins.inventory,
            "source_inventory": context.inventory if context else {},
            "source_inspection": context.summary if context else {},
            "environment": {
                name: version(name) for name in ("numpy", "scipy", "scikit-learn", "threadpoolctl")
            },
            "real_training_executed": False,
            "runtime_verified": False,
            "model_admitted": False,
            "recommendation_available": False,
            "independent_evaluation_executed": False,
        }
        _write(staging, "receipt.json", receipt)
        pins.verify()
        if context:
            context.verify()
        publish_directory(staging, output)
    return receipt


def inspect(spec_path, registry_path, output):
    spec, pins = _setup(spec_path)
    registry = _read_pinned(registry_path, pins)
    context = inspect_sources(registry, root=ROOT)
    report = {
        "schema": "b5-experiment-source-inspection/1",
        "matches": len(context.matches),
        "opportunities": len(context.source_rows),
        "replay_bodies_read": 0,
        "payload_verification": "deferred_until_prepare_reads_each_match",
        "historical_closure_reference_only": True,
        "historical_closure_reexecuted": False,
        "exact_patch_reverified": False,
        "real_training_ready": False,
        "pending_research_decisions": spec["promotion"],
    }
    _publish(
        output, spec, {"inspection.json": report}, pins, purpose="source_preflight", context=context
    )
    return report


def prepare(spec_path, registry_path, output, *, smoke_matches=None):
    """New labels/coverage only. A smoke subset can never masquerade as the full population."""
    output = Path(output)
    if output.exists() or output.is_symlink():
        raise ValueError("output must be a new directory")
    if smoke_matches is not None and (type(smoke_matches) is not int or smoke_matches < 1):
        raise ValueError("smoke match count must be positive")
    spec, pins = _setup(spec_path)
    context = inspect_sources(_read_pinned(registry_path, pins), root=ROOT)
    selected = sorted(context.matches)
    if smoke_matches is not None:
        selected = selected[:smoke_matches]
    income, risk = [], []
    for mid in selected:
        match = context.matches[mid]
        rows, deaths, states = read_match(context, mid)
        income.extend(rows)
        for case in match["cases"]:
            key = CaseKey(mid, case["hero"], case["t"])
            risk.append(
                death_windows(
                    key, match["duration"], deaths.get(key.hero, []), states.get(key.hero, {})
                )
            )
    source = [row for row in context.source_rows if row["match"] in selected]
    routes = [row for row in context.route_rows if row["match"] in selected]
    examples, coverage = build_examples(source, routes, income, risk)
    coverage.update(
        data_kind="read_path_smoke" if smoke_matches is not None else "development_preparation",
        selected_matches=selected,
        full_population=smoke_matches is None,
        real_training_executed=False,
        recommendation_available=False,
    )
    documents = {
        "coverage.json": coverage,
        "risk-windows.json": risk,
        "examples.json": {name: [asdict(row) for row in rows] for name, rows in examples.items()},
    }
    _publish(output, spec, documents, pins, purpose=coverage["data_kind"], context=context)
    return coverage


def synthetic_inputs():
    """Internally generated cases; accepting an input path cannot relabel real data as synthetic."""
    matches = {fold: [] for fold in range(5)}
    mid = 1
    while any(len(values) < 8 for values in matches.values()):
        if not is_holdout(mid) and len(matches[fold_for(mid)]) < 8:
            matches[fold_for(mid)].append(mid)
        mid += 1
    source, routes, income, risk = [], [], [], []
    for index, mid in enumerate(sorted(mid for values in matches.values() for mid in values)):
        for offset in (0, 1):
            t = 900 + 60 * offset
            key = CaseKey(mid, "synthetic_hero", t)
            identity = {**asdict(key), "fold": fold_for(mid)}
            action = "unknown" if index % 7 == 0 else ACTIONS[(index + offset) % 2]
            static = [t, 300 + 30 * index, 3, 0.3 + index % 7 / 10, 200, 1, 0]
            sequence = [
                [
                    index % 4,
                    None if index % 3 == 0 else 1000 - index,
                    800,
                    2,
                    15000 + index * n,
                    16000,
                    300,
                ]
                for n in (-10, -5, 0)
            ]
            source.append(
                {
                    **identity,
                    "static": static,
                    "sequence": sequence,
                    "outcome_eligible": False,
                    "death": None,
                }
            )
            routes.append({**identity, "action": action})
            windows = {}
            for n in (30, 20):
                windows[str(n)] = {"status": "complete"}
                for kind in ("creep", "neutral"):
                    value = 0 if index % 11 == 0 else (index % 6 + offset) * n
                    windows[str(n)][kind] = {"counter": value, "event": value, "difference": 0}
            income.append({**identity, "action": action, "windows": windows})
            death = t + (3 if offset == 0 else 22) if index % 4 == 0 else None
            states = {
                s: int(2 if death is not None and s >= death else 0) for s in range(t, t + 31)
            }
            risk.append(death_windows(key, t + 60, [] if death is None else [death], states))
    return source, routes, income, risk


def synthetic(spec_path, output):
    output = Path(output)
    if output.exists() or output.is_symlink():
        raise ValueError("output must be a new directory")
    spec, pins = _setup(spec_path)
    examples, coverage = build_examples(*synthetic_inputs())
    results = {}
    for name in TASK_NAMES:
        result = cross_validate(
            examples[name], task_spec(name), seed=spec["seed"], max_iter=spec["max_iter"]
        )
        if not result["engineering_run_complete"]:
            raise ValueError(f"synthetic experiment has unavailable folds: {name}")
        results[f"results/{name}.json"] = result
    report = {
        "schema": "b5-synthetic-experiment/1",
        "data_kind": "synthetic",
        "coverage": coverage,
        "budget_stops": {
            name: results[f"results/{name}.json"]["budget_stops"] for name in TASK_NAMES
        },
        "engineering_run_complete": True,
        "real_training_executed": False,
        "model_admitted": False,
        "recommendation_available": False,
    }
    _publish(output, spec, {"summary.json": report, **results}, pins, purpose="synthetic_fits")
    return report
