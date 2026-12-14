"""Read the registered development export and reconcile its post-decision evidence."""

import hashlib
import re

from dota_items.contracts.review_study import LIMITS, PATCH, TASK_NAMES, partition_for
from dota_items.data.review_route_coverage import validate_outcome
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.review_study_conclusions import clip_id
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.workflow.review_player_selection import CLOSEOUT, CLOSEOUT_SHA256, REPO, REPORT_ROOT
from dota_items.workflow.review_study_report import (
    ASSET_NAMES,
    EXPORT_SCHEMA,
    _after,
    _no_symlinks,
    _public_shape,
    _validate_after,
    decision_for_case,
)


def _bound_bytes(path, expected):
    contents = read_source_bytes(_no_symlinks(path))
    if hashlib.sha256(contents).hexdigest() != expected:
        raise ValueError(f"Registered development file differs: {path.name}")
    return contents


def _source_json(source, field, filename):
    path = REPORT_ROOT / filename
    reference = source[field]
    if reference["path"] != path.relative_to(REPO).as_posix():
        raise ValueError("Unexpected registered report path")
    return parse_source_json(_bound_bytes(path, reference["sha256"]))


def load_development_evidence():
    """Return the original public report, display names, manifest and development receipt."""
    source = parse_source_json(_bound_bytes(CLOSEOUT, CLOSEOUT_SHA256))["report"]
    if source["root"] != REPORT_ROOT.relative_to(REPO).as_posix():
        raise ValueError("Unexpected development export root")
    receipt = _source_json(source, "study_receipt", "study-receipt.json")
    manifest = _source_json(source, "export_manifest", "export-manifest.json")
    public = _source_json(source, "public", "review.json")
    clips = _public_shape(public)
    files = manifest["files"]
    export = receipt["export"]
    prepared = receipt["prepared"]
    samples = receipt["sample_matches"]
    matches = {c["decision_key"]["match"] for c in clips.values()}
    if not (
        receipt["schema"] == "review-study-app-export/1"
        and receipt["sample_partition"] == "development"
        and receipt["training_sample_review"] is True
        and receipt["evaluation_state"] == "sealed"
        and receipt["evaluation_receipt"] is None
        and receipt["product_advice_admitted"] is False
        and source["model_predictions_are_out_of_fold"] is False
        and len(clips) == export["clips"] == receipt["cases"] == source["cases"]
        and len(matches) == len(prepared) == len(samples) == LIMITS["development_matches"]
        and len(matches) == source["matches"] == receipt["matches"]
        and matches == set(samples) == {b["match_id"] for b in prepared}
        and all(partition_for(mid) == "development" for mid in matches)
        and all(b["partition"] == "development" and b["build"] == 6999 for b in prepared)
        and all(c["build"] == 6999 and c["patch"] == PATCH for c in clips.values())
        and public["protocol_sha256"] == receipt["protocol_sha256"] == manifest["protocol_sha256"]
        and manifest["schema"] == export["schema"] == EXPORT_SCHEMA
        and source["export_manifest"]["sha256"] == export["manifest_sha256"]
        and files["review.json"] == export["public_sha256"] == source["public"]["sha256"]
    ):
        raise ValueError("Development cohort or registered export binding differs")
    stage_names = {f"after-{kind}/{key}.json" for key in clips for kind in ("action", "outcome")}
    if set(files) != stage_names | set(ASSET_NAMES) | {"review.json"}:
        raise ValueError("Export does not cover the exact set of decision stages")
    assets = {name: _bound_bytes(REPORT_ROOT / name, files[name]) for name in ASSET_NAMES}
    names = re.search(rb"const heroNames = Object\.freeze\((\{.*?\})\);", assets["app.js"], re.S)
    if not names:
        raise ValueError("Missing original hero display names")
    labels = parse_source_json(re.sub(rb",\s*}", b"}", names[1]))
    if any(c["decision_key"]["hero"] not in labels for c in clips.values()):
        raise ValueError("Missing display name for a development decision")
    return public, labels, manifest, receipt


def read_case_evidence(clip, manifest):
    """Validate both original reveal stages, without substituting missing readings."""
    key = clip["clip_id"]
    if (
        not re.fullmatch(r"[a-f0-9]{64}", key)
        or manifest["protocol_sha256"] != clip["protocol_sha256"]
    ):
        raise ValueError("Invalid development decision identity")
    stages = []
    for kind in ("action", "outcome"):
        name = f"after-{kind}/{key}.json"
        if name not in manifest["files"]:
            raise ValueError("Decision stage is absent from the export manifest")
        data = parse_source_json(_bound_bytes(REPORT_ROOT / name, manifest["files"][name]))
        _validate_after(data, clip, kind)
        stages.append(data)
    action, outcome = stages
    if {r["task"] for r in outcome["observations"]} != set(TASK_NAMES) - {"behavior_route"}:
        raise ValueError("Outcome is missing a registered observation")
    return action, outcome


def read_match_evidence(binding, clips, manifest):
    """Reconcile one complete match. Only outcome rows gain their actual missing reason."""
    mid = binding["match_id"]
    protocol = manifest["protocol_sha256"]
    if (
        partition_for(mid) != "development"
        or binding["partition"] != "development"
        or binding["build"] != 6999
    ):
        raise ValueError("Only build-6999 development matches are admitted")
    root = _no_symlinks(REPORT_ROOT.parents[1] / "prepared" / str(mid))
    ref = binding["prepared"]
    path = verified_reference(ref, root)
    projection = parse_source_json(_bound_bytes(path, ref["sha256"]))
    if (
        projection["match_id"] != mid
        or projection["protocol_sha256"] != protocol
        or (projection["patch"], projection["build"]) != (PATCH, 6999)
        or projection["source_sha256"] != binding["capture"]["sha256"]
    ):
        raise ValueError("Prepared match differs from the registered source")
    by_id = {c["clip_id"]: c for c in clips}
    if len(by_id) != len(clips) or len(by_id) != len(projection["cases"]):
        raise ValueError("Match decision coverage differs")
    result = {}
    for case in projection["cases"]:
        decision = decision_for_case(projection, case, protocol_sha256=protocol)
        key = clip_id(decision)
        clip = by_id.get(key)
        if (
            clip is None
            or key in result
            or case["key"] != clip["decision_key"]
            or decision.input_sha256 != clip["input_sha256"]
            or (decision.patch, decision.build) != (clip["patch"], clip["build"])
        ):
            raise ValueError("Original decision and prepared evidence differ")
        action, outcome = read_case_evidence(clip, manifest)
        if (action, outcome) != _after(clip, case):
            raise ValueError("Exported action or observation differs from the prepared match")
        observed = case["observed"]
        for row in outcome["observations"]:
            domain, kind, horizon = row["task"].split("_")
            window = observed[domain][horizon]
            row["missing_reason"] = (window[kind] if domain == "income" else window)["reason"]
        validate_outcome(outcome)
        result[key] = action, outcome
    return result
