"""Freeze a development fit, then assess it on the preregistered later matches."""

import argparse
import hashlib
import json
from pathlib import Path

from dota_items.data.projectile_flight_calibration import (
    PROTOCOL_SHA,
    errors_for_match,
    evaluate,
    fit_development,
    observed_match,
    proxy_pairs,
)
from dota_items.data.review_study_registry import atomic
from dota_items.storage import digest, file_hash
from dota_items.workflow.projectile_producer import producer

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "data/projectile-calibration-001"
PROTOCOL = ROOT / "configs/replay/projectile-flight-calibration-v1.json"
EXTRACTOR = ROOT / "src/dota_items/sources/projectile_flights.py"


def checked_json(path, expected=None):
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if expected is not None and digest != expected:
        raise ValueError(f"SHA-256 mismatch for {path.name}")
    return json.loads(data), digest


def checked_producer(saved, script, *, proxy=False):
    expected = producer(str(ROOT / "scripts" / script), proxy=proxy)
    if not isinstance(saved, dict):
        raise ValueError("Missing registered producer evidence")

    # Compare installation content across machines, preserving the original paths in the receipt.
    def portable(value):
        parser = {
            key: val
            for key, val in value.get("parser", {}).items()
            if key not in ("compat_path", "module_path", "parser_path")
        }
        return {**value, "parser": parser}

    if portable(saved) != portable(expected):
        raise ValueError("Replay producer differs from the registered source/decoder environment")


def read_match(root, match_id):
    data, observations_sha = checked_json(root / "observations" / f"{match_id}.json")
    download, _ = checked_json(root / "downloads" / f"{match_id}.json")
    stats, pairs = observed_match(data, match_id)
    archive = root / "demos" / f"{match_id}.dem.bz2"
    if (
        archive.stat().st_size != download["size_bytes"]
        or file_hash(archive) != stats["archive_sha256"]
    ):
        raise ValueError(f"Physical replay archive differs for {match_id}")
    if data.get("extractor_sha256") != file_hash(EXTRACTOR):
        raise ValueError(f"Observation extractor fingerprint mismatch for {match_id}")
    engine = data.get("producer")
    reproduction_sha = None
    if engine is None:
        reproduction, reproduction_sha = checked_json(root / "reproduction" / f"{match_id}.json")
        if (
            reproduction.get("schema") != "projectile-flight-reproduction/1"
            or reproduction["observation_sha256"] != observations_sha
            or reproduction["coverage"] != data["coverage"]
            or any(reproduction[k] != data[k] for k in ("match_id", "build", "archive_sha256"))
        ):
            raise ValueError(f"Unbound reproduction receipt for {match_id}")
        engine = reproduction["producer"]
    checked_producer(engine, "extract_projectile_flights.py")
    coverage = data["coverage"]
    if (
        download["match_id"] != match_id
        or download["sha256"] != stats["archive_sha256"]
        or coverage["eligible_launches"] != stats["launches"]
        or coverage["statuses"] != stats["status_counts"]
    ):
        raise ValueError(f"Observation and source receipts disagree for {match_id}")
    return {
        **stats,
        "observation_sha256": observations_sha,
        "reproduction_sha256": reproduction_sha,
        "producer_sha256": digest(engine),
        "extractor_sha256": data["extractor_sha256"],
    }, pairs


def ids(plan, split):
    return [row["match_id"] for row in plan["matches"] if row["split"] == split]


def development_coverage(root, plan, protocol):
    matches = []
    blocked = []
    total_valid = 0
    total_candidates = 0
    for mid in ids(plan, "development"):
        path = root / "observations" / f"{mid}.json"
        if not path.exists():
            failures = sorted((root / "failures").glob(f"{mid}-*.json"))
            row = {"match_id": mid, "state": "observations_missing"}
            if failures:
                receipt, fail_sha = checked_json(failures[-1])
                if receipt.get("match_id") != mid:
                    raise ValueError("Failure receipt refers to another match")
                row["last_download_failure"] = {"error": receipt["error"], "sha256": fail_sha}
            blocked.append(f"missing:{mid}")
        else:
            try:
                row, _ = read_match(root, mid)
            except FileNotFoundError as exc:
                missing = Path(exc.filename)
                row = {"match_id": mid, "state": "missing_evidence", "missing_file": missing.name}
                blocked.append(f"missing_evidence:{mid}")
                matches.append(row)
                continue
            row["state"] = "extracted"
            if (
                row["paired_and_usable"] < protocol["min_valid_per_match"]
                or row["usable_fraction"] < protocol["min_valid_fraction_per_match"]
            ):
                blocked.append(f"insufficient_coverage:{mid}")
            total_candidates += row["launches"]
            total_valid += row["paired_and_usable"]
        matches.append(row)
    observed = [row for row in matches if row["state"] == "extracted"]
    if len(observed) < protocol["min_development_matches"]:
        blocked.append("insufficient_development_matches")
    if len({row["build"] for row in observed}) > 1:
        blocked.append("mixed_development_builds")
    if len({row["extractor_sha256"] for row in observed}) > 1:
        blocked.append("mixed_development_extractors")
    if len({row["archive_sha256"] for row in observed}) != len(observed):
        raise ValueError("Development archive repeated")
    by_build = {}
    for row in observed:
        bucket = by_build.setdefault(
            str(row["build"]), {"matches": [], "recognized_launches": 0, "valid_endpoints": 0}
        )
        bucket["matches"].append(row["match_id"])
        bucket["recognized_launches"] += row["launches"]
        bucket["valid_endpoints"] += row["paired_and_usable"]
    return {
        "schema": "projectile-flight-development-coverage/1",
        "by_build": by_build,
        "plan_sha256": protocol["plan_sha256"],
        "protocol_sha256": PROTOCOL_SHA,
        "planned_development_matches": len(matches),
        "observed_development_matches": len(observed),
        "observed_candidates": total_candidates,
        "observed_valid_endpoints": total_valid,
        "fit_eligible": not blocked,
        "blocking_reasons": blocked,
        "validation_outcomes_accessed": False,
        "matches": matches,
    }


def proxy_coverage(root, plan_sha):
    spec, spec_sha = checked_json(
        PROTOCOL.with_name("projectile-damage-proxy-pilot-v1.json"),
        "6fce92bdb9e728536ff2554a1fd9e7e266c7aeab7f9524a4984d8bc9d49dfa22",
    )
    if spec["source_plan_sha256"] != plan_sha or spec["comparison_protocol_sha256"] != PROTOCOL_SHA:
        raise ValueError("Proxy pilot protocol refers to an unexpected reference")
    rows = []
    reasons = []
    for mid in spec["development_ids"]:
        path = root / "damage-proxies" / f"{mid}.json"
        if not path.is_file():
            rows.append({"match_id": mid, "state": "missing_proxy"})
            reasons.append(f"missing_proxy:{mid}")
            continue
        registered, _ = read_match(root, mid)
        proxy, proxy_sha = checked_json(path)
        if (
            proxy["schema"] != "projectile-damage-proxy/1"
            or proxy["plan_sha256"] != plan_sha
            or proxy["launch_observations_sha256"] != registered["observation_sha256"]
            or any(proxy[k] != registered[k] for k in ("match_id", "build", "archive_sha256"))
        ):
            raise ValueError(f"Proxy input identity mismatch for {mid}")
        checked_producer(proxy.get("producer"), "audit_projectile_damage_proxy.py", proxy=True)
        if proxy.get("extractor_sha256") != file_hash(
            EXTRACTOR.with_name("projectile_damage_proxy.py")
        ):
            raise ValueError("Proxy extractor fingerprint mismatch")
        obs, _ = checked_json(
            root / "observations" / f"{mid}.json", registered["observation_sha256"]
        )
        supported, pairs = proxy_pairs(obs["shots"], proxy)
        size = registered["launches"]
        fraction = len(pairs) / size if size else 0.0
        enough = (
            len(pairs) >= spec["min_usable_per_development_match"]
            and fraction >= spec["min_usable_fraction_per_development_match"]
        )
        if not enough:
            reasons.append(f"insufficient_proxy_coverage:{mid}")
        raw_errors = errors_for_match(pairs, {"bias_s": 0.0, "constant_s": 0.0}) if pairs else None
        rows.append(
            {
                "match_id": mid,
                "state": "extracted",
                "build": registered["build"],
                "observation_sha256": registered["observation_sha256"],
                "proxy_sha256": proxy_sha,
                "eligible_launches": size,
                "supported_proxies": supported,
                "usable_pairs": len(pairs),
                "usable_fraction": fraction,
                "development_only_raw_errors": raw_errors["raw"] if raw_errors else None,
            }
        )
    extracted = [row for row in rows if row["state"] == "extracted"]
    recognized = sum(r["eligible_launches"] for r in extracted)
    valid = sum(r["usable_pairs"] for r in extracted)
    result = {
        "schema": "projectile-damage-development-coverage/1",
        "protocol_sha256": spec_sha,
        "scope": spec["scope"],
        "development": rows,
        "observed_development_matches": len(extracted),
        "recognized_launches": recognized,
        "usable_proxies": valid,
        "usable_fraction": valid / recognized if recognized else None,
        "status": "ready_for_secondary_engineering_comparison"
        if not reasons
        else "insufficient_development_support",
        "reasons": reasons,
        "validation_outcomes_accessed": False,
    }
    path = root / f"damage-proxy-coverage-{digest(result)[:16]}.json"
    atomic(path, result, immutable=True)
    return {"coverage": str(path), **result}


def run(command, root):
    protocol, _ = checked_json(PROTOCOL, PROTOCOL_SHA)
    plan, plan_sha = checked_json(root / "plan.json", protocol["plan_sha256"])
    if command == "proxy-coverage":
        return proxy_coverage(root, plan_sha)
    coverage = development_coverage(root, plan, protocol)
    if command == "coverage":
        path = root / f"development-coverage-{digest(coverage)[:16]}.json"
        atomic(path, coverage, immutable=True)
        return {
            "coverage": str(path),
            **{
                k: coverage[k]
                for k in (
                    "observed_development_matches",
                    "observed_candidates",
                    "observed_valid_endpoints",
                    "fit_eligible",
                    "blocking_reasons",
                )
            },
        }
    if not coverage["fit_eligible"]:
        raise ValueError(f"Development fit gate failed: {coverage['blocking_reasons']}")
    development = [read_match(root, mid) for mid in ids(plan, "development")]
    stats = [row for row, _ in development]
    fit = {
        "schema": "projectile-flight-fit/1",
        "plan_sha256": plan_sha,
        "protocol_sha256": PROTOCOL_SHA,
        "development": stats,
        "model": fit_development(development),
    }
    fit_path = root / "fit.json"
    if command == "fit":
        atomic(fit_path, fit, immutable=True)
        return {"fit": str(fit_path), "fit_sha256": file_hash(fit_path), "model": fit["model"]}
    stored, fit_sha = checked_json(fit_path)
    if stored != fit:
        raise ValueError("Frozen fit does not reproduce from registered development inputs")
    validation = [read_match(root, mid) for mid in ids(plan, "validation")]
    if any(row["extractor_sha256"] != stats[0]["extractor_sha256"] for row, _ in validation):
        raise ValueError("Validation extractor differs from development")
    report = evaluate(protocol, fit["model"], stats, validation)
    report.update(
        schema="projectile-flight-validation/1",
        fit_sha256=fit_sha,
        protocol_sha256=PROTOCOL_SHA,
        plan_sha256=plan_sha,
    )
    path = root / "validation.json"
    atomic(path, report, immutable=True)
    return {
        "report": str(path),
        "status": report["engineering_comparison"],
        "match_equal_validation_errors": report["match_equal_validation_errors"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("coverage", "fit", "evaluate", "proxy-coverage"))
    parser.add_argument("--root", type=Path, default=DEFAULT)
    args = parser.parse_args()
    try:
        result = run(args.command, args.root)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"Calibration unavailable: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
