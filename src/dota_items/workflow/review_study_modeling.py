"""Bound development artifacts and one-use independent evaluation for 7.42a.

Only the registered study root is accepted. Local joblib bytes are authenticated
against the frozen manifest before deserialization. A begin token consumes the
holdout before processing; scoring has a second durable start marker so a crash
cannot silently re-run the same evaluation.
"""

import hashlib
import importlib.metadata
import io
import os
import platform
import uuid
from pathlib import Path

import joblib

from dota_items.contracts.review_study import (
    ACTIONS,
    LIMITS,
    PATCH,
    PRIMARY_TASKS,
    TASK_NAMES,
    CaseKey,
    Example,
    task_spec,
    validate_example,
)
from dota_items.data.review_study_artifacts import (
    ACCOUNTING_RESERVE,
    REPOSITORY,
    reference,
    source_closure,
    verified_reference,
    write_json_bounded,
)
from dota_items.data.review_study_registry import (
    begin_evaluation,
    digest,
    finish_evaluation,
    read_registry,
    record_event,
    save_registry,
    storage_bytes,
    study_lock,
)
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.modeling.awareness import review_study as modeling
from dota_items.storage import file_hash
from dota_items.workflow.review_study_processing import CAPTURE_PRODUCERS, PRODUCERS

PIPELINE_MODULES = (
    *PRODUCERS,
    "dota_items.workflow.review_study_modeling",
    "dota_items.workflow.review_study_report",
    "dota_items.workflow.review_study_app",
    "dota_items.data.review_study_conclusions",
    "dota_items.contracts.review_conclusion",
)
ASSET_DIRECTORY = "scripts/review_study_assets"
METHOD_QUALIFICATION_ASSET = "knowledge/mechanics/versions/7.42a/review-method-blink-6999-v1.json"


def _root(value):
    path = Path(value)
    if not path.is_absolute():
        raise ValueError("Study root must be absolute")
    return path.resolve()


def _bytes(reference_value, root=None):
    path = verified_reference(reference_value, root)
    contents = read_source_bytes(path)
    if hashlib.sha256(contents).hexdigest() != reference_value["sha256"]:
        raise ValueError("Artifact changed between verification and reading")
    return contents


def _json(reference_value, root=None):
    return parse_source_json(_bytes(reference_value, root))


def _write_bytes(root, path, contents):
    available = LIMITS["derived_bytes"] - storage_bytes(root)["derived_bytes"]
    if len(contents) + ACCOUNTING_RESERVE > available:
        raise ValueError("Research derived storage exhausted before artifact publication")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(contents)
        stream.flush()
        os.fsync(stream.fileno())
    return reference(path)


def producer_binding():
    """Freeze the complete current pipeline, presentation assets and package versions."""
    for module in PIPELINE_MODULES:
        path = REPOSITORY / "src" / (module.replace(".", "/") + ".py")
        if not path.is_file():
            raise ValueError(f"Pipeline producer is not implemented: {module}")
    directory = REPOSITORY / ASSET_DIRECTORY
    files = sorted(path for path in directory.rglob("*") if path.is_file())
    if not files:
        raise ValueError("Review template assets are missing")
    files.append(REPOSITORY / "scripts/review_study.py")
    # Method qualification is separate from model quality, but its presentation
    # rules must be frozen before the independent evaluation is opened.
    files.append(REPOSITORY / METHOD_QUALIFICATION_ASSET)
    if any(path.is_symlink() or not path.is_file() for path in files):
        raise ValueError("Review template assets must be explicit files")
    dependencies = {}
    for name in ("numpy", "scipy", "scikit-learn", "joblib", "threadpoolctl", "gem-dota"):
        try:
            dependencies[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            dependencies[name] = None
    return {
        "module_entries": list(PIPELINE_MODULES),
        "source_closure": source_closure(PIPELINE_MODULES),
        "template_assets": {
            path.relative_to(REPOSITORY).as_posix(): file_hash(path) for path in files
        },
        "runtime": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "packages": dependencies,
        },
    }


def _save_producers(root, destination, binding):
    result = {}
    for name, expected in {**binding["source_closure"], **binding["template_assets"]}.items():
        contents = read_source_bytes(REPOSITORY / name)
        if hashlib.sha256(contents).hexdigest() != expected:
            raise ValueError("Producer changed before source snapshot")
        result[name] = _write_bytes(root, destination / name, contents)
    return result


def _partition_items(registry, partition, required_status):
    # Failed attempts remain in the ledger; they cannot be silently promoted to cases.
    active = [
        (mid, item)
        for mid, item in registry["matches"].items()
        if item["partition"] == partition
        and item["status"] in ("downloaded", "processing", "prepared", "parse_failed")
    ]
    expected = LIMITS[f"{partition}_matches"]
    if len(active) != expected or any(item["status"] != required_status for _, item in active):
        raise ValueError(f"{partition} requires exactly {expected} {required_status} matches")
    return sorted(active, key=lambda pair: int(pair[0]))


def _source_reference(reference_value, root):
    path = Path(reference_value["path"])
    if not path.is_absolute():
        path = root / path
    resolved = path.resolve()
    if not (resolved.is_relative_to(root) or resolved.is_relative_to(REPOSITORY)):
        raise ValueError("Preparation source is outside the study and repository")
    return verified_reference(
        reference_value, root if resolved.is_relative_to(root) else REPOSITORY
    )


def _capture_lineage(root, manifest):
    """Authenticate historical captures without assigning them new producer identities."""
    expected = source_closure(CAPTURE_PRODUCERS)
    if manifest.get("capture_producer") != expected:
        raise ValueError("Capture producer differs from the registered current capture contract")
    cursor, seen = manifest, set()
    while cursor.get("capture_origin") is not None:
        origin_reference = cursor["capture_origin"]
        if origin_reference["sha256"] in seen:
            raise ValueError("Capture origin lineage contains a cycle")
        seen.add(origin_reference["sha256"])
        origin = _json(origin_reference, root)
        if origin.get("schema") != "review-study-preparation/1":
            raise ValueError("Capture origin is not a preparation receipt")
        for name in (
            "match_id",
            "partition",
            "patch",
            "build",
            "protocol_sha256",
            "demo",
            "metadata",
            "capture",
            "frames",
            "compat_manifest",
            "compat_manifest_sha256",
        ):
            if origin.get(name) != manifest.get(name):
                raise ValueError("Reprojection source differs from the original capture")
        if any(origin.get("producer", {}).get(name) != value for name, value in expected.items()):
            raise ValueError(
                "Original capture producer differs from the registered capture contract"
            )
        if origin.get("capture_producer", expected) != expected:
            raise ValueError("Historical capture contract is inconsistent")
        if set(origin.get("source_snapshots", {})) != set(origin["producer"]):
            raise ValueError("Historical producer snapshot closure is incomplete")
        for name, saved in origin["source_snapshots"].items():
            verified_reference(saved, root)
            if saved["sha256"] != origin["producer"][name]:
                raise ValueError("Historical producer snapshot digest mismatch")
        cursor = origin


def _prepared_match(root, registry, mid, item, expected_producer):
    manifest = _json(item["parsed"], root)
    identity_check = manifest.get("identity_check", {})
    if (
        manifest.get("schema") != "review-study-preparation/1"
        or manifest.get("match_id") != int(mid)
        or manifest.get("patch") != PATCH
        or manifest.get("partition") != item["partition"]
        or manifest.get("protocol_sha256") != registry["protocol_sha256"]
        or manifest.get("producer") != expected_producer
        or manifest.get("admission") != "registered_742a_research_only"
        or identity_check.get("scope") != "hero_identity_only"
        or identity_check.get("mechanics_admitted") is not False
        or not isinstance(identity_check.get("players"), list)
        or len(identity_check["players"]) != 10
    ):
        raise ValueError("Preparation identity, producer or research admission mismatch")
    _capture_lineage(root, manifest)
    for name in ("metadata", "demo", "capture", "prepared"):
        if manifest.get(name) != item.get(name):
            raise ValueError(f"Preparation {name} differs from the registered source")
    if manifest.get("patch_snapshot") != registry.get("snapshot"):
        raise ValueError("Preparation patch snapshot differs from the registry")
    for name in (
        "metadata",
        "demo",
        "capture",
        "prepared",
        "frames",
        "patch_snapshot",
        "hero_identity_source",
        "compat_manifest",
    ):
        _source_reference(manifest[name], root)
    if manifest["compat_manifest"]["sha256"] != manifest["compat_manifest_sha256"]:
        raise ValueError("Compatibility manifest digest mismatch")
    snapshots = manifest["source_snapshots"]
    if set(snapshots) != set(expected_producer):
        raise ValueError("Preparation producer snapshot closure is incomplete")
    for name, saved in snapshots.items():
        verified_reference(saved, root)
        if saved["sha256"] != expected_producer[name]:
            raise ValueError("Preparation producer snapshot differs from its source")
    projection = _json(item["prepared"], root)
    if (
        projection.get("schema") != "review-study-cases/1"
        or projection.get("match_id") != int(mid)
        or projection.get("patch") != PATCH
        or projection.get("build") != manifest["build"]
        or type(projection.get("build")) is not int
        or projection["build"] <= 0
        or projection.get("protocol_sha256") != registry["protocol_sha256"]
        or projection.get("source_sha256") != item["capture"]["sha256"]
        or projection.get("coverage", {}).get("roster") != 10
    ):
        raise ValueError("Prepared projection binding mismatch")
    if projection["coverage"] != manifest["coverage"]:
        raise ValueError("Prepared coverage differs from its receipt")
    rows, seen = [], set()
    for case in projection["cases"]:
        key = CaseKey(**case["key"])
        identity = (key.match, key.hero, key.t)
        if key.match != int(mid) or identity in seen or set(case["labels"]) != set(TASK_NAMES):
            raise ValueError("Prepared case identity or closed task table mismatch")
        seen.add(identity)
        behavior = ACTIONS.index(case["action"]) if case["action"] in ACTIONS else None
        if case["labels"]["behavior_route"] != behavior:
            raise ValueError("Behavior label differs from the observed route")
        for name in TASK_NAMES:
            example = Example(
                key,
                case["fold"],
                tuple(case["static"]),
                tuple(tuple(frame) for frame in case["sequence"]),
                case["labels"][name],
                case["action"],
            )
            validate_example(example, task_spec(name))
        rows.append(case)
    counts = {
        name: {
            "known": sum(row["labels"][name] is not None for row in rows),
            "unknown": sum(row["labels"][name] is None for row in rows),
        }
        for name in TASK_NAMES
    }
    if projection["coverage"]["tasks"] != counts or projection["coverage"]["opportunities"] != len(
        rows
    ):
        raise ValueError("Prepared coverage does not match its full case population")
    binding = {
        "match_id": int(mid),
        "partition": item["partition"],
        "build": projection["build"],
        **{name: item[name] for name in ("metadata", "demo", "parsed", "capture", "prepared")},
    }
    return rows, binding


def _prepared_partition(root, registry, partition):
    expected_producer = source_closure(PRODUCERS)
    cases, bindings = [], []
    for mid, item in _partition_items(registry, partition, "prepared"):
        rows, binding = _prepared_match(root, registry, mid, item, expected_producer)
        cases.extend(rows)
        bindings.append(binding)
    return cases, bindings


def _examples(cases, name):
    task = task_spec(name)
    return [
        Example(
            CaseKey(**row["key"]),
            row["fold"],
            tuple(row["static"]),
            tuple(tuple(frame) for frame in row["sequence"]),
            row["labels"][name],
            row["action"] if task.condition_on_action else None,
        )
        for row in cases
    ]


def _matching_training_bindings(registry, bindings):
    current = _partition_items(registry, "development", "prepared")
    if [int(mid) for mid, _ in current] != [binding["match_id"] for binding in bindings]:
        raise ValueError("Development partition changed after freezing")
    for (_, item), binding in zip(current, bindings, strict=True):
        for name in ("metadata", "demo", "parsed", "capture", "prepared"):
            if item.get(name) != binding[name]:
                raise ValueError("Development source binding changed after freezing")


def _load_frozen(root, registry):
    frozen_reference = registry.get("modeling", {}).get("active_freeze")
    if not frozen_reference:
        raise ValueError("No frozen development-qualified candidate exists")
    manifest = _json(frozen_reference, root)
    if (
        manifest.get("schema") != "review-study-freeze-manifest/1"
        or manifest.get("protocol_sha256") != registry["protocol_sha256"]
        or manifest.get("producer_binding") != producer_binding()
        or not manifest.get("models")
    ):
        raise ValueError("Frozen producer, protocol, templates or environment changed")
    if set(manifest["models"]) - set(PRIMARY_TASKS):
        raise ValueError("Diagnostic task cannot be a frozen final candidate")
    verified_reference(manifest["protocol"], root)
    _matching_training_bindings(registry, manifest["training_prepared"])
    _, current_bindings = _prepared_partition(root, registry, "development")
    if current_bindings != manifest["training_prepared"]:
        raise ValueError("Training preparation changed after freezing")
    for ref in manifest["source_snapshots"].values():
        verified_reference(ref, root)
    if set(manifest["source_snapshots"]) != set(
        {
            **manifest["producer_binding"]["source_closure"],
            **manifest["producer_binding"]["template_assets"],
        }
    ):
        raise ValueError("Frozen source snapshot closure is incomplete")
    for name, expected in {
        **manifest["producer_binding"]["source_closure"],
        **manifest["producer_binding"]["template_assets"],
    }.items():
        if manifest["source_snapshots"][name]["sha256"] != expected:
            raise ValueError("Frozen source snapshot digest differs from the producer")
    result = {}
    for name, entry in manifest["models"].items():
        selection = _json(entry["selection"], root)
        development = _json(entry["development"], root)
        if modeling.select_candidate(development) != selection or not selection["eligible"]:
            raise ValueError("Frozen selection no longer matches the development evidence")
        # Verify the exact bytes that joblib will see, never hash then reopen for load.
        state = joblib.load(io.BytesIO(_bytes(entry["artifact"], root)))
        if (
            state["task"] != name
            or state["freeze_id"] != entry["freeze_id"]
            or state["selected_family"] != selection["selected_family"]
            or state["selection_sha256"] != selection["selection_sha256"]
            or state["development_sha256"] != development["development_sha256"]
        ):
            raise ValueError("Frozen model does not match its selected development task")
        modeling.predict(state, [])  # Public pure-inference validation, no labels read.
        result[name] = state
    return manifest, result, frozen_reference


def _final_receipt(root, registry, manifest, models, frozen_reference):
    if registry["evaluation_state"] != "completed":
        return None, None
    receipt_reference = registry["evaluation_receipt"]
    receipt = _json(receipt_reference, root)
    if (
        registry.get("evaluation_receipt_sha256") != receipt_reference["sha256"]
        or registry.get("evaluation_scoring_state") != "completed"
        or registry.get("evaluation_freeze_sha256") != frozen_reference["sha256"]
        or receipt.get("schema") != "review-study-final-evaluation/1"
        or receipt.get("status") != "completed"
        or receipt.get("freeze") != frozen_reference
        or receipt.get("protocol_sha256") != registry["protocol_sha256"]
        or receipt.get("producer_binding") != manifest["producer_binding"]
        or set(receipt.get("tasks", {})) != set(models)
    ):
        raise ValueError("Independent evaluation receipt differs from its consumed freeze")
    admitted = []
    for name, entry in receipt["tasks"].items():
        result = _json(entry["evaluation"], root)
        verified_reference(entry["predictions"], root)
        if (
            result.get("task") != name
            or result.get("freeze_id") != models[name]["freeze_id"]
            or result.get("protocol_sha256") != models[name]["protocol_sha256"]
            or type(entry.get("eligible")) is not bool
            or result.get("eligible") != entry["eligible"]
            or result.get("comparison", {}).get("eligible") != entry["eligible"]
            or result.get("reasons") != entry["reasons"]
        ):
            raise ValueError("Task admission differs from its frozen independent evaluation")
        if entry["eligible"]:
            admitted.append(name)
    if receipt.get("admitted_tasks") != sorted(admitted):
        raise ValueError("Admitted task list differs from independent task evidence")
    return receipt, receipt_reference


def load_frozen_bundle(root):
    """Verified model/provenance/evaluation bundle; callers must not hold study_lock."""
    root = _root(root)
    with study_lock(root / "modeling"), study_lock(root):
        registry = read_registry(root)
        manifest, models, frozen_reference = _load_frozen(root, registry)
        receipt, receipt_reference = _final_receipt(
            root, registry, manifest, models, frozen_reference
        )
        return {
            "models": models,
            "manifest": manifest,
            "reference": frozen_reference,
            "evaluation": receipt,
            "evaluation_reference": receipt_reference,
            "evaluation_state": registry["evaluation_state"],
        }


def load_frozen_models(root):
    """Read only trusted, hash-verified local artifacts selected in development."""
    return load_frozen_bundle(root)["models"]


def validate_prepared_match(root, registry, mid, item):
    """Public read boundary for a caller holding study_lock; no population quota gate."""
    root = _root(root)
    current = read_registry(root)
    if current != registry or current["matches"].get(str(mid)) != item:
        raise ValueError("Prepared request differs from the current registered study")
    if item["status"] != "prepared":
        raise ValueError("Match has not completed preparation")
    if item["partition"] == "evaluation":
        state = registry["evaluation_state"]
        if state not in ("completed", "failed"):
            raise ValueError("Evaluation observations are unavailable before finalization")
        name = "evaluation_receipt" if state == "completed" else "evaluation_failure_receipt"
        receipt = registry.get(name)
        if not receipt or receipt["sha256"] != registry.get("evaluation_receipt_sha256"):
            raise ValueError("Evaluation observations require their finalized receipt")
        verified_reference(receipt, root)
    _, binding = _prepared_match(root, registry, str(mid), item, source_closure(PRODUCERS))
    return {"projection": _json(item["prepared"], root), "binding": binding}


def train_development(root):
    """Run the fixed seven comparisons on all 140 prepared development matches."""
    root = _root(root)
    with study_lock(root / "modeling"), study_lock(root):
        registry = read_registry(root)
        if registry["evaluation_state"] != "sealed":
            raise ValueError("Development fitting is closed after evaluation consumption")
        cases, bindings = _prepared_partition(root, registry, "development")
        producer = producer_binding()
        run_id = uuid.uuid4().hex
        destination = root / "modeling" / "development" / run_id
        history = registry.get("modeling", {}).get("history", [])
        registry["modeling"] = {
            "state": "running",
            "run_id": run_id,
            "active_freeze": None,
            "history": history,
        }
        save_registry(root, registry)
        try:
            saved_sources = _save_producers(root, destination / "producer", producer)
            tasks, models = {}, {}
            for name in TASK_NAMES:
                examples, task = _examples(cases, name), task_spec(name)
                development = modeling.cross_validate(examples, task)
                selection = modeling.select_candidate(development)
                task_directory = destination / name
                result_reference = write_json_bounded(
                    root, task_directory / "development.json", development
                )
                selection_reference = write_json_bounded(
                    root, task_directory / "selection.json", selection
                )
                tasks[name] = {
                    "development": result_reference,
                    "selection": selection_reference,
                    "selected_family": selection["selected_family"],
                    "frozen": False,
                    "reasons": selection["reasons"],
                }
                if not selection["eligible"]:
                    continue
                try:
                    state = modeling.fit_frozen(examples, task, selection)
                except modeling.TrainingError as error:
                    tasks[name].update(
                        reasons=["final_development_fit_failed"],
                        final_fit_diagnostics=error.diagnostics,
                    )
                    continue
                buffer = io.BytesIO()
                joblib.dump(state, buffer, compress=3)
                artifact = _write_bytes(root, task_directory / "frozen.joblib", buffer.getvalue())
                models[name] = {
                    "artifact": artifact,
                    "freeze_id": state["freeze_id"],
                    "selection": selection_reference,
                    "development": result_reference,
                }
                tasks[name].update(frozen=True, artifact=artifact, freeze_id=state["freeze_id"])
            if producer_binding() != producer:
                raise ValueError("Pipeline producer changed during development fitting")
            _, final_bindings = _prepared_partition(root, registry, "development")
            if final_bindings != bindings:
                raise ValueError("Prepared development data changed during fitting")
            manifest_reference = None
            if models:
                manifest = {
                    "schema": "review-study-freeze-manifest/1",
                    "run_id": run_id,
                    "protocol_sha256": registry["protocol_sha256"],
                    "protocol": reference(root / "protocol.json"),
                    "training_prepared": bindings,
                    "producer_binding": producer,
                    "source_snapshots": saved_sources,
                    "models": models,
                    "training_partition": "development",
                    "independent_evaluation_used": False,
                    "prediction_improvement_independently_verified": False,
                    "causal_effect_verified": False,
                }
                manifest_reference = write_json_bounded(root, destination / "freeze.json", manifest)
            receipt = {
                "schema": "review-study-development-receipt/1",
                "run_id": run_id,
                "protocol_sha256": registry["protocol_sha256"],
                "matches": len(bindings),
                "cases": len(cases),
                "training_prepared": bindings,
                "producer_binding": producer,
                "source_snapshots": saved_sources,
                "tasks": tasks,
                "freeze": manifest_reference,
                "status": "frozen" if models else "no_qualified_candidate",
                "independent_evaluation_used": False,
            }
            receipt_reference = write_json_bounded(root, destination / "receipt.json", receipt)
            registry["modeling"].update(
                state=receipt["status"],
                receipt=receipt_reference,
                active_freeze=manifest_reference,
                history=[*history, receipt_reference],
            )
            save_registry(root, registry)
            record_event(
                root,
                "development_completed",
                receipt_sha256=receipt_reference["sha256"],
                frozen_tasks=sorted(models),
            )
            return receipt
        except BaseException as error:
            registry["modeling"].update(
                state="failed", active_freeze=None, error_type=type(error).__name__
            )
            save_registry(root, registry)
            record_event(root, "development_failed", run_id=run_id, error_type=type(error).__name__)
            raise


def _sealed_evaluation(root, registry):
    entries = []
    for item in registry["matches"].values():
        if item["partition"] == "evaluation" and any(
            name in item for name in ("parsed", "prepared", "capture", "processing_attempt")
        ):
            raise ValueError("Evaluation data was processed before independent consumption")
    for mid, item in _partition_items(registry, "evaluation", "downloaded"):
        for name in ("metadata", "demo"):
            verified_reference(item[name], root)
        entries.append({"match_id": int(mid), "metadata": item["metadata"], "demo": item["demo"]})
    return entries


def _mark_evaluation_failed(root, error, *, token=None):
    failure = {
        "schema": "review-study-evaluation-failure/1",
        "error_type": type(error).__name__,
        "token_id": token.get("token_id") if token else None,
        "status": "failed",
        "evaluation_consumed": True,
        "retry_allowed": False,
    }
    failure_reference = None
    try:
        failure_reference = write_json_bounded(
            root,
            root / "modeling" / "evaluation" / (uuid.uuid4().hex + "-failure.json"),
            failure,
        )
    finally:
        registry = read_registry(root)
        if registry["evaluation_state"] == "started":
            if failure_reference is not None:
                with study_lock(root):
                    registry = read_registry(root)
                    registry["evaluation_failure_receipt"] = failure_reference
                    save_registry(root, registry)
            finish_evaluation(
                root,
                success=False,
                receipt_sha256=failure_reference["sha256"]
                if failure_reference
                else digest(failure),
            )


def begin_final_evaluation(root):
    """Consume before preparation; returns a durable token, never held-out labels."""
    root = _root(root)
    with study_lock(root / "modeling"):
        with study_lock(root):
            registry = read_registry(root)
            if registry["evaluation_state"] != "sealed":
                raise ValueError("Independent evaluation has already been consumed")
            manifest, models, frozen_reference = _load_frozen(root, registry)
            if set(models) != set(PRIMARY_TASKS):
                raise ValueError(
                    "Independent evaluation requires all three development-qualified primary tasks"
                )
            entries = _sealed_evaluation(root, registry)
            token = {
                "schema": "review-study-evaluation-token/1",
                "token_id": uuid.uuid4().hex,
                "protocol_sha256": registry["protocol_sha256"],
                "freeze": frozen_reference,
                "producer_binding": manifest["producer_binding"],
                "tasks": sorted(models),
                "evaluation_sources": entries,
                "outcome_records_opened": False,
            }
        begin_evaluation(root, freeze_sha256=frozen_reference["sha256"])
        try:
            token_reference = write_json_bounded(
                root,
                root / "modeling" / "evaluation" / "begin.json",
                token,
            )
            with study_lock(root):
                registry = read_registry(root)
                registry["evaluation_token"] = token_reference
                registry["evaluation_scoring_state"] = "not_started"
                save_registry(root, registry)
            return token
        except BaseException as error:
            _mark_evaluation_failed(root, error, token=token)
            raise


def finish_final_evaluation(root, token=None):
    """Score frozen candidates once after preparation; exceptions cannot reset access."""
    root = _root(root)
    with study_lock(root / "modeling"):
        registry = read_registry(root)
        if registry["evaluation_state"] != "started":
            raise ValueError("Final evaluation requires its unused started token")
        saved_token = None
        try:
            saved_token = _json(registry["evaluation_token"], root)
            if token is not None and token != saved_token:
                raise ValueError("Evaluation token does not match the consumed attempt")
            if registry.get("evaluation_scoring_state") != "not_started":
                raise ValueError("Final scoring was already started; it cannot be retried")
            with study_lock(root):
                registry = read_registry(root)
                registry["evaluation_scoring_state"] = "started"
                save_registry(root, registry)
            manifest, models, frozen_reference = _load_frozen(root, registry)
            if (
                saved_token["freeze"] != frozen_reference
                or registry["evaluation_freeze_sha256"] != frozen_reference["sha256"]
                or saved_token["producer_binding"] != manifest["producer_binding"]
                or saved_token["tasks"] != sorted(models)
                or saved_token["protocol_sha256"] != registry["protocol_sha256"]
            ):
                raise ValueError("Final evaluation no longer matches its consumed freeze")
            expected = {str(item["match_id"]): item for item in saved_token["evaluation_sources"]}
            actual = _partition_items(registry, "evaluation", "prepared")
            if set(expected) != {mid for mid, _ in actual}:
                raise ValueError("Evaluation partition changed after consumption")
            for mid, item in actual:
                if any(item[name] != expected[mid][name] for name in ("metadata", "demo")):
                    raise ValueError("Evaluation source changed after consumption")
            cases, bindings = _prepared_partition(root, registry, "evaluation")
            directory = root / "modeling" / "evaluation" / saved_token["token_id"]
            results = {}
            for name, state in models.items():
                examples = _examples(cases, name)
                predictions = modeling.predict(state, examples)
                result = modeling.evaluate_frozen(state, predictions, examples)
                prediction_reference = write_json_bounded(
                    root, directory / f"{name}-predictions.json", predictions
                )
                result_reference = write_json_bounded(
                    root, directory / f"{name}-evaluation.json", result
                )
                results[name] = {
                    "eligible": result["eligible"],
                    "reasons": result["reasons"],
                    "predictions": prediction_reference,
                    "evaluation": result_reference,
                }
            if producer_binding() != manifest["producer_binding"]:
                raise ValueError("Pipeline changed during final evaluation")
            _, checked = _prepared_partition(root, registry, "evaluation")
            if checked != bindings:
                raise ValueError("Evaluation preparation changed during scoring")
            receipt = {
                "schema": "review-study-final-evaluation/1",
                "token_id": saved_token["token_id"],
                "freeze": frozen_reference,
                "protocol_sha256": registry["protocol_sha256"],
                "producer_binding": manifest["producer_binding"],
                "evaluation_prepared": bindings,
                "matches": len(bindings),
                "cases": len(cases),
                "tasks": results,
                "admitted_tasks": sorted(
                    name for name, result in results.items() if result["eligible"]
                ),
                "evaluation_consumed": True,
                "status": "completed",
                "retry_allowed": False,
                "causal_effect_verified": False,
                "action_recommendation_verified": False,
            }
            receipt_reference = write_json_bounded(root, directory / "receipt.json", receipt)
            with study_lock(root):
                registry = read_registry(root)
                registry["evaluation_scoring_state"] = "completed"
                registry["evaluation_receipt"] = receipt_reference
                save_registry(root, registry)
            finish_evaluation(root, success=True, receipt_sha256=receipt_reference["sha256"])
            return receipt
        except BaseException as error:
            _mark_evaluation_failed(root, error, token=saved_token)
            raise
