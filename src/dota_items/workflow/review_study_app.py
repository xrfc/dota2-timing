"""Trusted study-to-report adapter; research predictions never grant product advice.

Model loading owns its locks and artifact authentication. Preparation validation
is delegated to the public study boundary while this adapter holds the study lock.
"""

import hashlib
from pathlib import Path

from dota_items.contracts.review_conclusion import ReviewEligibility, ReviewPrediction
from dota_items.contracts.review_study import ACTIONS, LIMITS, CaseKey, Example, task_spec
from dota_items.data.review_study_artifacts import (
    ACCOUNTING_RESERVE,
    source_closure,
    verified_reference,
    write_json_bounded,
)
from dota_items.data.review_study_registry import (
    canonical,
    digest,
    read_registry,
    storage_bytes,
    study_lock,
)
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.modeling.awareness import review_study as modeling
from dota_items.workflow import review_study_methods as trusted_methods
from dota_items.workflow import review_study_modeling as trusted_models
from dota_items.workflow import review_study_report as report

SCHEMA = "review-study-app-export/1"


def _destination(root, destination):
    path = Path(destination).absolute()
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise ValueError("Study report paths must not contain symlinks")
    path = path.resolve()
    reports = root / "reports"
    if path == reports or not path.is_relative_to(reports):
        raise ValueError("Study reports must be new children of the study root/reports directory")
    if "downloads" in path.relative_to(reports).parts:
        raise ValueError("Report paths must stay in derived storage accounting")
    if path.exists():
        raise FileExistsError("Study report destination already exists")
    return path


def _bound_json(reference, root):
    path = verified_reference(reference, root)
    raw = read_source_bytes(path)
    if hashlib.sha256(raw).hexdigest() != reference["sha256"]:
        raise ValueError("Study receipt changed while reading")
    return parse_source_json(raw)


def _finalization(root, registry, partition):
    """Check consumption before opening any evaluation projection or model payload."""
    state = registry["evaluation_state"]
    if state not in ("completed", "failed"):
        if partition == "evaluation":
            raise ValueError("Evaluation reports require completed or failed final evaluation")
        return None
    field = "evaluation_receipt" if state == "completed" else "evaluation_failure_receipt"
    reference = registry.get(field)
    if not reference or reference.get("sha256") != registry.get("evaluation_receipt_sha256"):
        raise ValueError("Evaluation report requires its finalized receipt reference")
    receipt = _bound_json(reference, root)
    expected = (
        "review-study-final-evaluation/1"
        if state == "completed"
        else "review-study-evaluation-failure/1"
    )
    if (
        receipt.get("schema") != expected
        or receipt.get("status") != state
        or receipt.get("evaluation_consumed") is not True
    ):
        raise ValueError("Evaluation finalization receipt is inconsistent")
    return reference


def _freeze_reference(registry):
    state = registry.get("modeling", {})
    if type(state) is not dict:
        raise ValueError("Registered modeling state is invalid")
    reference = state.get("active_freeze")
    if reference is not None and not isinstance(reference, dict):
        raise ValueError("Registered frozen model reference is invalid")
    return reference


def _prediction_dtos(projections, protocol, bundle):
    """Build hypothetical route inputs from decision fields only, never actual actions."""
    decisions, source_cases = {}, {}
    for projection in projections:
        for case in projection["cases"]:
            decision = report.decision_for_case(projection, case, protocol_sha256=protocol)
            if decision.key in decisions:
                raise ValueError("Duplicate report decision identity")
            decisions[decision.key], source_cases[decision.key] = decision, case
    predictions, call_bindings = [], []
    artifacts = {}
    for name, state in sorted(bundle["models"].items()):
        task = task_spec(name)
        artifact = bundle["manifest"]["models"][name]["artifact"]
        artifacts[name] = artifact
        actions = ACTIONS if task.condition_on_action else (None,)
        for action in actions:
            examples = [
                Example(
                    key,
                    case["fold"],
                    tuple(case["static"]),
                    tuple(tuple(frame) for frame in case["sequence"]),
                    None,
                    action,
                )
                for key, case in source_cases.items()
            ]
            returned = modeling.predict(state, examples)
            seen, numerical_bindings, report_bindings = set(), [], []
            for row in returned:
                key = CaseKey(**row["key"])
                if (
                    key not in decisions
                    or key in seen
                    or row["task"] != name
                    or row["freeze_id"] != state["freeze_id"]
                    or type(row.get("support")) is not bool
                ):
                    raise ValueError("Model predictions differ from the requested report inputs")
                seen.add(key)
                decision = decisions[key]
                reason = None if row["support"] else ";".join(row["reasons"])
                predictions.append(
                    ReviewPrediction(
                        key=key,
                        task=name,
                        artifact_sha256=artifact["sha256"],
                        protocol_sha256=protocol,
                        input_sha256=decision.input_sha256,
                        patch=decision.patch,
                        build=decision.build,
                        value=row["candidate"] if row["support"] else None,
                        action=action,
                        missing_reason=reason,
                    )
                )
                numerical_bindings.append(dict(key=row["key"], sha256=row["input_sha256"]))
                report_bindings.append(dict(key=row["key"], sha256=decision.input_sha256))
            if seen != set(decisions):
                raise ValueError("Model predictions omitted report decisions")
            call_bindings.append(
                dict(
                    task=name,
                    action_condition=action,
                    decisions=len(seen),
                    numerical_inputs_sha256=digest(numerical_bindings),
                    report_inputs_sha256=digest(report_bindings),
                )
            )
    admitted = tuple((name, ref["sha256"]) for name, ref in sorted(artifacts.items()))
    eligibility = [
        ReviewEligibility(
            decision,
            "research-prediction",
            admitted_models=admitted,
            receipt_sha256=bundle["reference"]["sha256"],
        )
        for decision in decisions.values()
    ]
    return predictions, eligibility, artifacts, call_bindings


def _model_context(registry, bundle, match_ids, partition):
    if bundle is None:
        return dict(
            validation_status="no_frozen_model",
            training_sample_review=False,
            training_matches_in_report=[],
            model_artifacts={},
            freeze=None,
            task_validation={},
            interpretation="仅展示条件诊断；尚无可信冻结模型。",
        )
    models = bundle["models"]
    training = {mid for state in models.values() for mid in state["training_matches"]}
    overlap = sorted(set(match_ids) & training)
    evaluation = bundle["evaluation"]
    state = registry["evaluation_state"]
    status = (
        "independent_completed"
        if state == "completed"
        else "independent_failed"
        if state == "failed"
        else "development_qualified_only"
    )
    return dict(
        validation_status=status,
        training_sample_review=bool(overlap),
        training_matches_in_report=overlap,
        freeze=bundle["reference"],
        task_validation={
            name: (evaluation["tasks"][name]["eligible"] if evaluation is not None else None)
            for name in models
        },
        interpretation=(
            "训练比赛回看，不能作为独立泛化验证。"
            if overlap
            else "独立验证结束后的样本回看；模型通过状态见各任务验证回执。"
            if partition == "evaluation"
            else "开发集样本回看；不能作为独立验证结果。"
        ),
    )


def export_study_report(root, destination, partition="development", max_matches=None):
    """Export SHA-bound prepared data inside the study budget; never fit or admit advice."""
    root = Path(root).resolve()
    destination = _destination(root, destination)
    if partition not in ("development", "evaluation"):
        raise ValueError("Unknown report sample partition")
    if max_matches is not None and (type(max_matches) is not int or max_matches <= 0):
        raise ValueError("max_matches must be a positive integer or None")
    with study_lock(root):
        initial = read_registry(root)
        _finalization(root, initial, partition)
        frozen_reference = _freeze_reference(initial)
        if initial["evaluation_state"] != "sealed" and frozen_reference is None:
            raise ValueError("Finalized evaluation lacks its registered frozen model")
        if (
            initial["evaluation_state"] != "sealed"
            and initial.get("evaluation_freeze_sha256") != frozen_reference["sha256"]
        ):
            raise ValueError("Evaluation freeze differs from its registered frozen model")
    # This public loader acquires modeling and root locks itself. Never nest it.
    bundle = trusted_models.load_frozen_bundle(root) if frozen_reference is not None else None
    with study_lock(root):
        registry = read_registry(root)
        if registry != initial:
            raise ValueError("Study changed while acquiring the trusted model bundle")
        final_reference = _finalization(root, registry, partition)
        if bundle is not None and (
            bundle["reference"] != frozen_reference
            or bundle["evaluation_state"] != registry["evaluation_state"]
        ):
            raise ValueError("Frozen model or evaluation state changed before export")
        items = sorted(
            (
                (mid, item)
                for mid, item in registry["matches"].items()
                if item["partition"] == partition and item["status"] == "prepared"
            ),
            key=lambda pair: (pair[1].get("ordinal", 0), int(pair[0])),
        )
        if max_matches is not None:
            items = items[:max_matches]
        if not items:
            raise ValueError("No prepared matches exist in the requested report partition")
        projections, bindings, method_pairs, method_audits = [], [], [], []
        method_qualification = trusted_methods.load_method_qualification(root)
        for mid, item in items:
            method_result = trusted_methods.read_prepared_methods(
                root, registry, mid, item, qualification=method_qualification
            )
            checked = method_result["prepared"]
            projections.append(checked["projection"])
            bindings.append(checked["binding"])
            method_pairs.extend(method_result["pairs"])
            method_audits.append(method_result["audit"])
        predictions, eligibility, artifacts, call_bindings = (), (), {}, []
        if bundle is not None:
            predictions, eligibility, artifacts, call_bindings = _prediction_dtos(
                projections, registry["protocol_sha256"], bundle
            )
        context = _model_context(registry, bundle, [int(mid) for mid, _ in items], partition)
        plan_producers = source_closure(("dota_items.data.review_study_plans",))
        rendered = report.build_report(
            projections,
            protocol_sha256=registry["protocol_sha256"],
            predictions=predictions,
            eligibilities=eligibility,
            methods=method_pairs,
            model_context={
                name: context[name]
                for name in ("validation_status", "training_matches_in_report", "task_validation")
            },
        )
        if bundle is not None:
            if trusted_models.producer_binding() != bundle["manifest"]["producer_binding"]:
                raise ValueError("Frozen pipeline changed during report inference")
            verified_reference(bundle["reference"], root)
            for reference in artifacts.values():
                verified_reference(reference, root)
        for _mid, item in items:
            verified_reference(item["parsed"], root)
            verified_reference(item["prepared"], root)
        trusted_methods.revalidate_method_qualification(method_qualification)
        if source_closure(("dota_items.data.review_study_plans",)) != plan_producers:
            raise ValueError("Conditional plan rules changed during report generation")
        plan_rows = [clip["conditional_plans"] for clip in rendered.public["clips"]]
        receipt = dict(
            schema=SCHEMA,
            protocol_sha256=registry["protocol_sha256"],
            sample_partition=partition,
            sample_matches=[int(mid) for mid, _ in items],
            matches=len(items),
            cases=sum(len(p["cases"]) for p in projections),
            prepared=bindings,
            method_evidence=method_audits,
            method_constraint_scope="current_snapshot_direct_new_cast_not_route_preference",
            evaluation_state=registry["evaluation_state"],
            evaluation_receipt=final_reference,
            product_advice_admitted=False,
            conditional_plan_scope="explicit_premises_not_current_feasibility",
            conditional_plan_rule=dict(
                name="visible_lane_choice/1", producer=plan_producers, training_allowed=False
            ),
            conditional_plan_coverage=dict(
                total_cases=len(plan_rows),
                anchored_cases=sum(row["status"] == "available" for row in plan_rows),
                insufficient_anchor_cases=sum(
                    row["status"] == "insufficient_anchors" for row in plan_rows
                ),
                plans_by_action={
                    action: sum(
                        plan["action"] == action for row in plan_rows for plan in row["plans"]
                    )
                    for action in ACTIONS
                },
            ),
            prediction_support_meaning="callability_only_not_local_comparability",
            prediction_input_bindings=call_bindings,
            **context,
        )
        receipt["model_artifacts"] = artifacts
        # Reserve publication's temporary JSON copy and its audit receipt too.
        reserve = 2 * (len(canonical(receipt)) + 4096) + ACCOUNTING_RESERVE
        available = LIMITS["derived_bytes"] - storage_bytes(root)["derived_bytes"] - reserve
        if available < 0:
            raise ValueError("Research report exceeds the remaining derived storage budget")
        receipt["export"] = report.export_report(rendered, destination, max_bytes=available)
        if source_closure(("dota_items.data.review_study_plans",)) != plan_producers:
            raise ValueError("Conditional plan rules changed during report publication")
        reference = write_json_bounded(root, destination / "study-receipt.json", receipt)
        return {**receipt, "receipt": reference}
