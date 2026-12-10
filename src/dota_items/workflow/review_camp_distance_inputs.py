"""Join original development projections to the frozen Q18 out-of-fold products."""

from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from dota_items.contracts.review_study import CaseKey, fold_for, partition_for
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.review_camp_distance import check_prefix, load_reference_map, match_distances
from dota_items.data.review_q18_ledger import slot_result
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.review_study_registry import load

REPO = Path(__file__).resolve().parents[3]
STUDY = REPO / "data/review-study-742a-20261202"
CLOSEOUT = {
    "path": "docs/acceptance/review-q18-20261210.json",
    "sha256": "8a57d6f8fa64deb977559d4a3c44582806be4e619533ffe48f641d62473d0c5d",
}
TASK = "income_neutral_30"


def _development_root(study, binding):
    mid = binding["match_id"]
    if (
        binding["partition"] != "development"
        or partition_for(mid) != "development"
        or binding["build"] != 6999
    ):
        raise ValueError("Only the frozen build-6999 development partition may be opened")
    return study / "prepared" / str(mid)


def _join(projection, frozen, scores, distances):
    mid = projection["match_id"]
    outer = fold_for(mid)
    remaining = {CaseKey(**row["key"]): row for row in frozen}
    if len(remaining) != len(frozen):
        raise ValueError("Duplicate frozen development case")
    known = {k for k, row in remaining.items() if row["target"] is not None}
    if scores.keys() != known:
        raise ValueError("Q18 products must cover exactly the known development keys")
    if distances.keys() != {(k.match, k.hero, k.t) for k in remaining}:
        raise ValueError("Camp distances must cover every opportunity, including unknown routes")
    rows = []
    for case in projection["cases"]:
        key = CaseKey(**case["key"])
        if key not in remaining or key.match != mid:
            raise ValueError("Duplicate or unmatched projection key")
        original = remaining.pop(key)
        target = case["labels"][TASK]
        missing = case["missing_reasons"].get(TASK)
        route = case["action"]
        if (
            (target, missing) != (original["target"], original["missing_reason"])
            or any(case[k] != original[k] for k in ("action", "fold", "sequence", "static"))
            or case["observed"]["action"] != route
            or case["fold"] != outer
        ):
            raise ValueError("Fold, inputs, route, outcome or missing state differs from Q18")
        score = scores.get(key)
        if score is not None and (score["action"], score["fold"], score["target"]) != (
            route,
            outer,
            target,
        ):
            raise ValueError("Scored key has a different route, fold or target")
        rows.append(
            dict(
                match_id=mid,
                hero=key.hero,
                t=key.t,
                outer=outer,
                route=route,
                reason=case["observed"]["route_reason"],
                missing=missing,
                distance=distances[(mid, key.hero, key.t)],
                target=target,
                amount=None if score is None else score["amount"],
                old_product=None if score is None else score["predictions"]["q17"],
                new_product=None if score is None else score["predictions"]["tree"],
            )
        )
    if remaining:
        raise ValueError("Prepared projection lacks original Q18 opportunities")
    return rows


def _document(ref, root=REPO):
    return load(verified_reference(ref, root))


def _frozen_sources():
    close = _document(CLOSEOUT)
    protocol = _document(
        {"path": "configs/acceptance/review-q18.json", "sha256": close["protocol_sha256"]}
    )
    journal = _document({"path": protocol["ledger"], "sha256": close["cumulative_ledger_sha256"]})
    if (
        journal["status"] != "development_not_promoted"
        or journal["identity"] != close["run_identity"]
        or journal["preflight"] != close["preflight"]
        or [s["slot"] for s in journal["steps"]] != protocol["slots"]
    ):
        raise ValueError("Q18 ledger or run identity differs from its frozen closeout")
    output = REPO / protocol["output"]
    snapshot = _document(close["preflight"], output)
    scores = defaultdict(dict)
    for i, step in enumerate(journal["steps"]):
        slot = step["slot"]
        result = slot_result(output, i, slot, journal["identity"], step["receipt_sha256"])
        if slot["role"] == "calibration":
            for row in result["records"]:
                key = CaseKey(**row["key"])
                if key in scores[key.match] or slot["outer"] != row["fold"]:
                    raise ValueError("Duplicate or misassigned Q18 score")
                scores[key.match][key] = row
    registry_path = str((STUDY / "registry.json").relative_to(REPO))
    registry = _document({"path": registry_path, "sha256": snapshot["sources"][registry_path]})
    if registry["evaluation_state"] != "sealed":
        raise ValueError("Independent evaluation registration differs")
    freeze = _document(registry["modeling"]["active_freeze"], STUDY)
    bindings = freeze["training_prepared"]
    matches = [b["match_id"] for b in bindings]
    if (
        len(set(matches)) != 140
        or snapshot["matches"] != matches
        or protocol_digest(matches) != protocol["original_match_list_sha256"]
    ):
        raise ValueError("Development match manifest differs")
    cases = defaultdict(list)
    for row in snapshot["cases"]:
        cases[row["key"]["match"]].append(row)
    if set(matches) != cases.keys() or not scores.keys() <= cases.keys():
        raise ValueError("Unexpected match among development keys")
    for b in bindings:
        _development_root(STUDY, b)
        prepared = str(Path(b["prepared"]["path"]).relative_to(REPO))
        if snapshot["sources"].get(prepared) != b["prepared"]["sha256"]:
            raise ValueError("Projection missing from the frozen Q18 input manifest")
    identity = dict(
        q18_closeout_sha256=CLOSEOUT["sha256"],
        q18_ledger_sha256=close["cumulative_ledger_sha256"],
        q18_preflight_sha256=close["preflight"]["sha256"],
        development_bindings_sha256=protocol_digest(bindings),
        development_manifest_sha256=protocol["original_match_list_sha256"],
        original_fold_assignments_sha256=protocol_digest([fold_for(m) for m in matches]),
    )
    return bindings, cases, scores, identity


def _read_match(args):
    binding, frozen_cases, scores, reference, check_cutoff = args
    root = _development_root(STUDY, binding)
    manifest = load(verified_reference(binding["parsed"], root))
    projection = load(verified_reference(binding["prepared"], root))
    if (
        manifest["partition"] != "development"
        or manifest["match_id"] != binding["match_id"]
        or projection["match_id"] != binding["match_id"]
        or manifest["build"] != projection["build"]
        or manifest["patch"] != projection["patch"]
        or manifest["prepared"] != binding["prepared"]
        or manifest["capture"] != binding["capture"]
        or manifest["capture"]["sha256"] != projection["source_sha256"]
        or manifest["protocol_sha256"] != projection["protocol_sha256"]
    ):
        raise ValueError("Development frame manifest and prepared projection differ")
    frames = verified_reference(manifest["frames"], root)
    distances, geometry = match_distances(projection, frames, reference)
    return (
        _join(projection, frozen_cases, scores, distances),
        geometry,
        manifest["frames"]["sha256"],
        check_prefix(projection, frames, reference, distances) if check_cutoff else None,
    )


def development_inputs():
    """Read only bound development sources. Return private rows and a shareable source receipt."""
    bindings, cases, scores, identity = _frozen_sources()
    reference = load_reference_map()
    jobs, sampled_folds = [], set()
    for b in bindings:
        mid = b["match_id"]
        outer = fold_for(mid)
        jobs.append((b, cases[mid], scores[mid], reference, outer not in sampled_folds))
        sampled_folds.add(outer)
    if sampled_folds != set(range(5)):
        raise ValueError("Expected a prefix check in every original outer fold")
    prefix = {}
    rows, geometry, frames = [], [], []
    # Independent, read-only streams; result order follows the frozen match manifest.
    with ProcessPoolExecutor(max_workers=6) as pool:
        for batch, checked, frame_digest, cutoff in pool.map(_read_match, jobs):
            rows.extend(batch)
            geometry.append(checked)
            frames.append(frame_digest)
            if cutoff is not None:
                prefix[batch[0]["outer"]] = cutoff
    identity.update(
        prefix_check={
            "folds_checked": len(prefix),
            "cases_checked": sum(item["checked_cases"] for item in prefix.values()),
            "cases_by_fold": [prefix[f]["checked_cases"] for f in range(5)],
            "max_absolute_difference": max(
                item["max_absolute_difference"] for item in prefix.values()
            ),
        },
        frame_sources_sha256=protocol_digest(frames),
        geometry_checks_sha256=protocol_digest(geometry),
        reference_mapdata_sha256=geometry[0]["reference_mapdata_sha256"],
        native_centres_sha256=geometry[0]["native_centres_sha256"],
        centres=geometry[0]["centres"],
        development_matches=len(bindings),
        checked_cases=sum(g["checked_cases"] for g in geometry),
        missing_positions=sum(g["missing_positions"] for g in geometry),
        holdout_payloads_read=0,
    )
    return rows, identity
