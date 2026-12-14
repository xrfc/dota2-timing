"""Freeze an entire opening-wave cohort, then grade the observed following waves."""

import hashlib
import json
import os
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from dota_items.data import whole_wave_review as waves
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.workflow import whole_wave_inputs as inputs

ROOT = Path(__file__).resolve().parents[3]
DEFAULT = ROOT / "reports/whole-wave-20261211"
TERRAIN = ROOT / "reports/lane-trade-20261210/published/public"
TERRAIN_HASHES = {
    "terrain.png": "b4a352857247e09ae54b60ddfff863d8fe25c6ce21979f145e68aae285eed7cf",
    "terrain.json": "af5e4d824b95f133129cc5a01f2d23c04f778ba2a8a5b6937887ad487ad24d58",
}
REGISTRY = ROOT / "knowledge/hero-capabilities/versions/7.42a/hero-registry.json"
REGISTRY_SHA = "97fc67cd1918d9520eee18dc1159893ce63fac42c80510792c061a1ab3540878"
UI = Path(__file__).with_name("whole_wave_ui")
ASSETS = {"index.html", "app.js", "style.css"}
COHORT = 140
FROZEN = "whole-wave-freeze/1"
RELEASE = "whole-wave-review/1"


def encode(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, expected):
    data = read_source_bytes(path)
    if sha(data) != expected:
        raise ValueError("wave artifact fingerprint mismatch")
    return data


def producer():
    return {
        module.__name__: sha(read_source_bytes(Path(module.__file__))) for module in (inputs, waves)
    }


def put(folder, inventory, name, data):
    target = folder / "public" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(data)
    inventory[name] = sha(data)


def verified_file(folder, inventory, name):
    return checked(folder / "public" / name, inventory[name])


def atomic_folder(destination, build):
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".wave-") as scratch:
        stage = Path(scratch) / "stage"
        stage.mkdir()
        result = build(stage)
        os.rename(stage, destination)
    return result


def cohort():
    bindings = inputs.load_development_sources()
    ids = [row["match_id"] for row in bindings]
    if len(set(ids)) != COHORT or len(ids) != COHORT:
        raise ValueError("original development cohort is incomplete")
    return sorted(bindings, key=lambda row: row["match_id"])


def build_batches(worker, jobs, workers):
    if workers < 1:
        raise ValueError("workers must be positive")
    if workers == 1:
        yield from map(worker, jobs)
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            yield from pool.map(worker, jobs)


def entry(case):
    row = {k: case[k] for k in ("id", "match", "team", "t", "actor")}
    if (
        type(row["match"]) is not int
        or row["team"] not in (2, 3)
        or type(row["t"]) is not int
        or not 0 <= row["t"] < 600
        or row["id"] != f"{row['match']}-{row['team']}-{row['t']}"
    ):
        raise ValueError("invalid whole-wave decision identity")
    return row


def blind_batch(binding):
    mid = binding["match_id"]
    views, source = inputs.read_match(binding, followup=False)
    cases = []
    counts = Counter()
    for team in (2, 3):
        screening = {}
        team_cases = waves.freeze_match(mid, team, views[team], screening=screening)
        if screening["eligible"] != len(team_cases) or screening["considered"] != sum(
            v for k, v in screening.items() if k != "considered"
        ):
            raise ValueError("inconsistent window screening denominator")
        counts.update(screening)
        for before in team_cases:
            row = entry(before)
            if (row["match"], row["team"]) != (mid, team):
                raise ValueError("wave anchor changed observer")
            if before["fingerprint"] != sha(
                encode({k: v for k, v in before.items() if k != "fingerprint"})
            ):
                raise ValueError("decision rule returned an invalid fingerprint")
            cases.append(before)
    return mid, source, cases, counts


def observed_batch(job):
    binding, rows, stage, hashes, expected_source = job
    cases = [read_case(stage, hashes, row) for row in rows]
    views, source = inputs.read_match(binding, followup=True)
    if source != expected_source:
        raise ValueError("opening source differs from frozen cohort")
    outputs = []
    indices = {
        team: waves.prepare_followup(team, views[team], views[5 - team])
        for team in {case["team"] for case in cases}
    }
    for before in cases:
        team = before["team"]
        after = waves.grade_wave(before, views[team], views[5 - team], index=indices[team])
        if after["id"] != before["id"]:
            raise ValueError("subsequent wave belongs to a different decision")
        outputs.append({**after, "before_sha256": before["fingerprint"]})
    return outputs


def read_receipt(folder, kind):
    raw = read_source_bytes(folder / "receipt.json")
    receipt = parse_source_json(raw)
    if receipt["schema"] != kind or receipt["producer"] != producer():
        raise ValueError("wave book version or rule identity mismatch")
    return receipt, sha(raw)


def read_case(folder, files, row):
    before = parse_source_json(verified_file(folder, files, f"before/{row['id']}.json"))
    if entry(before) != row or before["fingerprint"] != sha(
        encode({k: v for k, v in before.items() if k != "fingerprint"})
    ):
        raise ValueError("frozen forecast differs from its catalog")
    return before


def checked_catalog(folder, receipt):
    files = receipt["files"]
    catalog = parse_source_json(verified_file(folder, files, "catalog.json"))
    rows = catalog["cases"]
    if (
        len(receipt["sources"]) != COHORT
        or catalog["processed_matches"] != COHORT
        or len({r["id"] for r in rows}) != len(rows)
        or any(entry(r) != r or str(r["match"]) not in receipt["sources"] for r in rows)
    ):
        raise ValueError("wave catalog inconsistent with sources")
    names = {"catalog.json", *TERRAIN_HASHES, *(f"before/{r['id']}.json" for r in rows)}
    if receipt["schema"] == RELEASE:
        names.update(ASSETS | {"summary.json", "outcome-index.json"})
        names.update(f"after/{r['id']}.json" for r in rows)
    if set(files) != names or any(files[name] != v for name, v in TERRAIN_HASHES.items()):
        raise ValueError("unexpected wave book inventory")
    return catalog


def freeze(destination, workers=3):
    rules = producer()
    bindings = cohort()

    def build(stage):
        files, sources, rows = {}, {}, []
        registry = parse_source_json(checked(REGISTRY, REGISTRY_SHA))
        for name, value in TERRAIN_HASHES.items():
            put(stage, files, name, checked(TERRAIN / name, value))
        screening = Counter()
        for mid, source, cases, counts in build_batches(blind_batch, bindings, workers):
            screening.update(counts)
            sources[str(mid)] = source
            for before in cases:
                rows.append(entry(before))
                put(stage, files, f"before/{before['id']}.json", encode(before))
        rows.sort(key=lambda row: (row["match"], row["t"], row["team"]))
        catalog = {
            "cases": rows,
            "processed_matches": len(sources),
            "screening": dict(screening),
            "matches_with_cases": len({r["match"] for r in rows}),
            "hero_names": {h["npc_name"]: h["name_zh"] for h in registry["heroes"]},
        }
        put(stage, files, "catalog.json", encode(catalog))
        receipt = {"schema": FROZEN, "producer": rules, "sources": sources, "files": files}
        raw = encode(receipt)
        (stage / "receipt.json").write_bytes(raw)
        checked_catalog(stage, read_receipt(stage, FROZEN)[0])
        return {
            "cases": len(rows),
            "processed_matches": len(sources),
            "matches_with_cases": catalog["matches_with_cases"],
            "freeze_sha256": sha(raw),
        }

    return atomic_folder(destination, build)


def grade(frozen, destination, freeze_sha256, workers=3):
    sealed, identity = read_receipt(frozen, FROZEN)
    if identity != freeze_sha256:
        raise ValueError("wrong blind receipt supplied for grading")
    catalog = checked_catalog(frozen, sealed)
    bindings = cohort()
    if {str(b["match_id"]) for b in bindings} != set(sealed["sources"]):
        raise ValueError("cohort differs between stages")

    def build(stage):
        files = {}
        for name in sealed["files"]:
            put(stage, files, name, verified_file(frozen, sealed["files"], name))
        grouped = defaultdict(list)
        for row in catalog["cases"]:
            grouped[row["match"]].append(row)
        jobs = []
        for binding in bindings:
            mid = binding["match_id"]
            rows = grouped[mid]
            names = [f"before/{row['id']}.json" for row in rows]
            jobs.append(
                (binding, rows, stage, {n: files[n] for n in names}, sealed["sources"][str(mid)])
            )
        for batch in build_batches(observed_batch, jobs, workers):
            for after in batch:
                put(stage, files, f"after/{after['id']}.json", encode(after))
        summary, index = aggregate(stage, files, catalog)
        put(stage, files, "summary.json", encode(summary))
        put(stage, files, "outcome-index.json", encode(index))
        for name in ASSETS:
            put(stage, files, name, read_source_bytes(UI / name))
        receipt = {**sealed, "schema": RELEASE, "files": files, "frozen_sha256": identity}
        (stage / "receipt.json").write_bytes(encode(receipt))
        verify(stage, frozen)
        return summary

    return atomic_folder(destination, build)


def aggregate(folder, files, catalog):
    outcomes = []

    def pairs():
        for row in catalog["cases"]:
            before = read_case(folder, files, row)
            after = parse_source_json(verified_file(folder, files, f"after/{row['id']}.json"))
            if (
                (after["id"], after["match"], after["team"], after["start"])
                != (row["id"], row["match"], row["team"], row["t"])
                or after["before_sha256"] != before["fingerprint"]
                or after["fingerprint"] != before["fingerprint"]
                or not row["t"] < after["end"] < 600
                or any(not row["t"] <= f["t"] <= after["end"] for f in after["frames"])
            ):
                raise ValueError("follow-up does not match frozen forecast")
            outcomes.append({"id": row["id"], "keys": waves.outcome_keys(after)})
            yield before, after

    summary = waves.summarize_waves(pairs())
    if (
        summary["cases"] != len(catalog["cases"])
        or summary["matches"] != catalog["matches_with_cases"]
    ):
        raise ValueError("aggregate case or match denominator mismatch")
    return {
        **summary,
        "processed_matches": catalog["processed_matches"],
        "screening": catalog["screening"],
    }, {"cases": outcomes}


def verify(folder, frozen):
    release, _ = read_receipt(folder, RELEASE)
    sealed, identity = read_receipt(frozen, FROZEN)
    if (
        release["frozen_sha256"] != identity
        or release["sources"] != sealed["sources"]
        or any(release["files"].get(name) != value for name, value in sealed["files"].items())
    ):
        raise ValueError("release does not reproduce sealed inputs")
    catalog = checked_catalog(folder, release)
    if catalog != checked_catalog(frozen, sealed):
        raise ValueError("frozen inventory changed")
    for name in sealed["files"]:
        verified_file(frozen, sealed["files"], name)
    for name in (*TERRAIN_HASHES, *ASSETS):
        verified_file(folder, release["files"], name)
    summary, index = aggregate(folder, release["files"], catalog)
    for name, value in (("summary.json", summary), ("outcome-index.json", index)):
        if verified_file(folder, release["files"], name) != encode(value):
            raise ValueError("published summary differs from wave cases")
    return release["files"], summary
