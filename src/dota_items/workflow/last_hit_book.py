"""Publish decision-time observations and separate outcomes for a fixed parent cohort."""

import hashlib
import json
import os
import tempfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from dota_items.data import last_hit_window as windows
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.workflow import last_hit_inputs as inputs

ROOT = Path(__file__).resolve().parents[3]
DEFAULT = ROOT / "reports/last-hit-window-20261211"
PARENT = ROOT / "reports/whole-wave-20261211/published"
PARENT_SHA = "df3cd35f20cdd7169f634e4f64495ac45a9cd64e0c57da9419c1a3984eecb71b"
SCREENING = {"anchors": 2727, "arrived": 1977, "counted": 1896, "positive": 1380, "zero": 516}
TERRAIN_HASHES = {
    "terrain.png": "b4a352857247e09ae54b60ddfff863d8fe25c6ce21979f145e68aae285eed7cf",
    "terrain.json": "af5e4d824b95f133129cc5a01f2d23c04f778ba2a8a5b6937887ad487ad24d58",
}
UI = Path(__file__).with_name("last_hit_ui")
ASSETS = {"index.html", "app.js", "style.css"}
COHORT = 140
FROZEN = "last-hit-window-freeze/1"
RELEASE = "last-hit-window/1"


def encode(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, expected):
    data = read_source_bytes(path)
    if sha(data) != expected:
        raise ValueError("last-hit artifact fingerprint mismatch")
    return data


def producer():
    return {
        module: sha(read_source_bytes(Path(path)))
        for module, path in (
            (__name__, __file__),
            (inputs.__name__, inputs.__file__),
            (windows.__name__, windows.__file__),
        )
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
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".last-hit-") as scratch:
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


def parent_selection():
    """Reproduce the exact retrospective cohort, including its missing counter denominator."""
    receipt = parse_source_json(checked(PARENT / "receipt.json", PARENT_SHA))
    files = receipt["files"]
    catalog = parse_source_json(verified_file(PARENT, files, "catalog.json"))
    grouped = defaultdict(list)
    seen = set()
    counts = dict.fromkeys(SCREENING, 0)
    for anchor in catalog["cases"]:
        row = entry(anchor)
        key = row["id"]
        if key in seen or str(row["match"]) not in receipt["sources"]:
            raise ValueError("duplicate or unregistered parent anchor")
        seen.add(key)
        counts["anchors"] += 1
        after = parse_source_json(verified_file(PARENT, files, f"after/{key}.json"))
        if (after["id"], after["match"], after["team"], after["start"]) != (
            key,
            row["match"],
            row["team"],
            row["t"],
        ):
            raise ValueError("parent observation belongs to another wave")
        check = after["checks"][1]
        if check["key"] != "access":
            raise ValueError("parent access criterion changed")
        if check["observed"] != "接到兵线":
            continue
        counts["arrived"] += 1
        access = after["access"]
        delta = access["last_hits"]
        if delta is None:
            continue
        if type(delta) is not int or delta < 0:
            raise ValueError("invalid last-hit counter")
        counts["counted"] += 1
        if delta > 0:
            counts["positive"] += 1
            continue
        counts["zero"] += 1
        before = parse_source_json(verified_file(PARENT, files, f"before/{key}.json"))
        if (
            before["fingerprint"] != after["before_sha256"]
            or entry(before) != row
            or not row["t"] < access["start"] <= access["t"] <= access["end"] < 600
            or access["end"] - access["start"] > 12
            or access["enemy_id"] not in after["cohorts"]["enemy"]
        ):
            raise ValueError("invalid access observation in parent wave")
        grouped[row["match"]].append({**row, "access": access, "cohorts": after["cohorts"]})
    if counts != SCREENING or len(receipt["sources"]) != COHORT:
        raise ValueError("parent population differs from registered study")
    return grouped, receipt["sources"], catalog["hero_names"]


def catalog_entry(before):
    return {**entry(before), **{k: before[k] for k in ("start", "end", "entry")}}


def read_case(folder, files, row):
    value = parse_source_json(verified_file(folder, files, f"before/{row['id']}.json"))
    if catalog_entry(value) != row or value["fingerprint"] != sha(
        encode({k: v for k, v in value.items() if k != "fingerprint"})
    ):
        raise ValueError("frozen instant observations differ from catalog")
    return value


def read_receipt(folder, schema):
    raw = read_source_bytes(folder / "receipt.json")
    receipt = parse_source_json(raw)
    if (
        receipt["schema"] != schema
        or receipt["producer"] != producer()
        or receipt["parent_sha256"] != PARENT_SHA
    ):
        raise ValueError("last-hit source or rules changed")
    return receipt, sha(raw)


def load_jobs():
    grouped, old_sources, names = parent_selection()
    bindings = cohort()
    if set(old_sources) != {str(b["match_id"]) for b in bindings}:
        raise ValueError("development set differs from parent source roster")
    return [
        (b, grouped[b["match_id"]], old_sources[str(b["match_id"])])
        for b in bindings
        if grouped[b["match_id"]]
    ], names


def match_frames(binding, parent_source):
    views, source = inputs.read_match(binding)
    if any(source.get(k) != v for k, v in parent_source.items()):
        raise ValueError("opening frames differ from registered whole-wave source")
    return views, source


def frozen_batch(job):
    binding, contexts, parent_source = job
    views, source = match_frames(binding, parent_source)
    observations = []
    for case in contexts:
        a = case["access"]
        observation = windows.freeze_window(case, views[case["team"]])
        if catalog_entry(observation) != {
            **entry(case),
            "entry": a["t"],
            "start": a["start"],
            "end": a["end"],
        }:
            raise ValueError("decision window changed its identity")
        observations.append(observation)
    return binding["match_id"], source, observations


def freeze(destination, workers=3):
    code_identity = producer()
    jobs, hero_names = load_jobs()

    def build(stage):
        files, sources, rows = {}, {}, []
        for name, expected in TERRAIN_HASHES.items():
            put(stage, files, name, checked(PARENT / "public" / name, expected))
        for mid, source, observations in build_batches(frozen_batch, jobs, workers):
            sources[str(mid)] = source
            for observation in observations:
                row = catalog_entry(observation)
                put(stage, files, f"before/{row['id']}.json", encode(observation))
                read_case(stage, files, row)
                rows.append(row)
        rows.sort(key=lambda r: (r["match"], r["t"], r["team"]))
        catalog = {
            "cases": rows,
            "hero_names": hero_names,
            "processed_matches": COHORT,
            "matches_with_cases": len(sources),
            "screening": SCREENING,
        }
        put(stage, files, "catalog.json", encode(catalog))
        if code_identity != producer():
            raise ValueError("producer changed during freeze")
        receipt = {
            "schema": FROZEN,
            "parent_sha256": PARENT_SHA,
            "producer": code_identity,
            "sources": sources,
            "files": files,
        }
        raw = encode(receipt)
        (stage / "receipt.json").write_bytes(raw)
        checked_catalog(stage, receipt)
        return {"cases": len(rows), "matches": len(sources), "freeze_sha256": sha(raw)}

    return atomic_folder(destination, build)


def checked_catalog(folder, receipt):
    files = receipt["files"]
    catalog = parse_source_json(verified_file(folder, files, "catalog.json"))
    rows = catalog["cases"]
    if (
        catalog["screening"] != SCREENING
        or catalog["processed_matches"] != COHORT
        or len(rows) != SCREENING["zero"]
        or len({r["id"] for r in rows}) != len(rows)
        or {str(r["match"]) for r in rows} != set(receipt["sources"])
        or catalog["matches_with_cases"] != len(receipt["sources"])
        or any(
            catalog_entry(r) != r
            or not r["t"] < r["start"] <= r["entry"] <= r["end"] < 600
            or r["end"] - r["start"] > 12
            for r in rows
        )
    ):
        raise ValueError("inconsistent last-hit catalog")
    names = {"catalog.json", *TERRAIN_HASHES, *(f"before/{r['id']}.json" for r in rows)}
    if receipt["schema"] == RELEASE:
        names.update(ASSETS | {"summary.json"})
        names.update(f"after/{r['id']}.json" for r in rows)
    if set(files) != names or any(files[n] != v for n, v in TERRAIN_HASHES.items()):
        raise ValueError("unexpected last-hit inventory")
    return catalog


def observed_batch(job):
    batch, frozen, hashes, expected = job
    binding, contexts, parent_source = batch
    views, source = match_frames(binding, parent_source)
    if source != expected:
        raise ValueError("source changed during grading")
    results = []
    for context in contexts:
        a = context["access"]
        row = {**entry(context), "start": a["start"], "end": a["end"], "entry": a["t"]}
        before = read_case(frozen, hashes, row)
        results.append(windows.grade_window(context, before, views[context["team"]]))
    return results


def aggregate(folder, files, catalog):
    def pairs():
        for row in catalog["cases"]:
            before = read_case(folder, files, row)
            after = parse_source_json(verified_file(folder, files, f"after/{row['id']}.json"))
            if (
                any(after[k] != row[k] for k in ("id", "match", "team", "start", "end", "entry"))
                or after["before_sha256"] != before["fingerprint"]
            ):
                raise ValueError("observed outcome differs from frozen window")
            yield before, after

    summary = windows.summarize_windows(pairs())
    if (summary["cases"], summary["matches"]) != (
        len(catalog["cases"]),
        catalog["matches_with_cases"],
    ):
        raise ValueError("aggregate denominator mismatch")
    return {**summary, "processed_matches": COHORT, "screening": SCREENING}


def grade(frozen, destination, freeze_sha256, workers=3):
    sealed, identity = read_receipt(frozen, FROZEN)
    if identity != freeze_sha256:
        raise ValueError("wrong frozen receipt supplied for grading")
    catalog = checked_catalog(frozen, sealed)
    batches, _ = load_jobs()

    def build(stage):
        files = {}
        for name in sealed["files"]:
            put(stage, files, name, verified_file(frozen, sealed["files"], name))
        jobs = []
        for batch in batches:
            binding, contexts, _ = batch
            keys = [f"before/{c['id']}.json" for c in contexts]
            jobs.append(
                (
                    batch,
                    stage,
                    {k: files[k] for k in keys},
                    sealed["sources"][str(binding["match_id"])],
                )
            )
        for results in build_batches(observed_batch, jobs, workers):
            for after in results:
                put(stage, files, f"after/{after['id']}.json", encode(after))
        summary = aggregate(stage, files, catalog)
        put(stage, files, "summary.json", encode(summary))
        for name in ASSETS:
            put(stage, files, name, read_source_bytes(UI / name))
        receipt = {**sealed, "schema": RELEASE, "files": files, "frozen_sha256": identity}
        (stage / "receipt.json").write_bytes(encode(receipt))
        verify(stage, frozen)
        return summary

    return atomic_folder(destination, build)


def verify(folder, frozen):
    release, _ = read_receipt(folder, RELEASE)
    sealed, identity = read_receipt(frozen, FROZEN)
    if (
        release["frozen_sha256"] != identity
        or release["sources"] != sealed["sources"]
        or any(release["files"].get(k) != v for k, v in sealed["files"].items())
    ):
        raise ValueError("release differs from its frozen evidence")
    catalog = checked_catalog(folder, release)
    if catalog != checked_catalog(frozen, sealed):
        raise ValueError("frozen catalog changed")
    for name in sealed["files"]:
        verified_file(frozen, sealed["files"], name)
    for name in (*TERRAIN_HASHES, *ASSETS):
        verified_file(folder, release["files"], name)
    summary = aggregate(folder, release["files"], catalog)
    if verified_file(folder, release["files"], "summary.json") != encode(summary):
        raise ValueError("published summary differs from case contents")
    return release["files"], summary
