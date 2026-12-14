"""Run or audit the #94 cloud02 wave-state comparison. No raw replay access."""

from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from dota_items.data.atomic_directory import publish_directory
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.modeling.awareness import wave_ablation as model
from dota_items.storage import digest, file_hash, identifier, inside, write_json
from dota_items.workflow import wave_ablation_inputs as inputs

ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / "reports/wave-ablation-001"
PROTOCOL = ROOT / "configs/replay/wave-state-ablation-001.json"
PLAN_SHA256 = "d67097f4f8389fea28e639a06a0c7d74efa223abe3fcb6fa7e76b5375b597a0c"
_MODULES = (
    "workflow/wave_ablation",
    "workflow/wave_ablation_inputs",
    "modeling/awareness/lane_forecast_metrics",
    "modeling/awareness/wave_ablation",
    "modeling/awareness/wave_ablation_sides",
)


def protocol():
    payload = read_source_bytes(PROTOCOL)
    if sha256(payload).hexdigest() != PLAN_SHA256:
        raise ValueError("Changed ablation protocol")
    plan = parse_source_json(payload)
    if (
        plan["source"]["folder"] != inputs.SOURCE
        or plan["source"]["frozen_sha256"] != inputs.FROZEN_SHA256
        or plan["source"]["results_sha256"] != inputs.RESULTS_SHA256
        or tuple(plan["groups"]["A0"]) != inputs.STATE
    ):
        raise ValueError("Input identity differs from registration")
    return plan


def _prepare():
    plan = protocol()
    header, rows = inputs.read()
    versions = {k: version(k) for k in ("numpy", "scikit-learn", "scipy")}
    if any(header["versions"][k] != v for k, v in versions.items()):
        raise ValueError("Reproduce the cloud02 numerical environment first")
    source = plan["source"]
    receipt = {
        "schema": "wave-state-ablation-report/1",
        "development_only": True,
        "protocol_sha256": PLAN_SHA256,
        "source": source,
        "versions": versions,
        "code": {s: file_hash(ROOT / f"src/dota_items/{s}.py") for s in _MODULES},
        "selected": len(rows),
        "scored": sum(r["observed"] is not None for r in rows),
        "matches": len(header["matches"]),
    }
    if any(receipt[k] != plan["population"][k] for k in ("matches", "selected", "scored")):
        raise ValueError("Changed development population")
    return plan, rows, receipt


def _summary(plan, rows, receipt, run):
    return {**receipt, "predictions_sha256": digest(run), **model.summarize(rows, plan, run)}


def _result(folder, report):
    return {
        "directory": str(folder),
        "summary_sha256": digest(report),
        "replication": report["replication"],
    }


def preflight():
    plan, _, receipt = _prepare()
    return {**receipt, "planned_fits": plan["fit"]["budget"], "executed_fits": 0}


def run(name):
    folder = inside(OUTPUT, identifier(name))
    if folder.exists():
        raise FileExistsError(folder)
    plan, rows, receipt = _prepare()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT) as temp:
        staging = Path(temp)
        predictions = model.cross_fit(rows, plan)
        report = _summary(plan, rows, receipt, predictions)
        write_json(staging / "predictions.json", predictions)
        write_json(staging / "summary.json", report)
        publish_directory(staging, folder)
    return _result(folder, report)


def verify(name, sha256):
    """Require an outside digest and re-score every arm without invoking a fit."""
    folder = inside(OUTPUT, identifier(name))
    path = inside(folder, "summary.json")
    if file_hash(path) != sha256:
        raise ValueError("Unexpected summary SHA-256")
    report = parse_source_json(read_source_bytes(path))
    predictions = inside(folder, "predictions.json")
    if digest(report) != sha256 or file_hash(predictions) != report["predictions_sha256"]:
        raise ValueError("Changed ablation results")
    plan, rows, receipt = _prepare()
    saved = parse_source_json(read_source_bytes(predictions))
    if digest(_summary(plan, rows, receipt, saved)) != sha256:
        raise ValueError("Recomputed report differs from published result")
    return {**_result(folder, report), "executed_fits": 0}
