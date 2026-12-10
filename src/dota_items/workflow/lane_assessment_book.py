"""Freeze pre-decision assessments for the entire opening-lane book before grading."""

import hashlib
import json
import os
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from dota_items.data import lane_decision_assessment as rules
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.workflow import lane_assessment_inputs as inputs

ROOT = Path(__file__).resolve().parents[3]
BOOK = ROOT / "reports/lane-trade-20261210/published"
DEFAULT = ROOT / "reports/lane-assessment-20261211"
REGISTRY = ROOT / "knowledge/hero-capabilities/versions/7.42a/hero-registry.json"
UI = Path(__file__).with_name("lane_assessment_ui")
ORIGINAL_RECEIPT = "9068b1f528e5c86097794c1808ab1541099c9fa990bcc663fd2a8a54d9685afd"
SHARED = {"catalog.json", "terrain.json", "terrain.png"}
ASSETS = {"index.html", "app.js", "style.css"}
FROZEN = "opening-lane-frozen/1"
PUBLISHED = "opening-lane-graded/1"


def digest(content):
    return hashlib.sha256(content).hexdigest()


def encoded(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def checked(path, expected):
    content = read_source_bytes(path)
    if digest(content) != expected:
        raise ValueError("artifact fingerprint mismatch")
    return content


def producer():
    return {
        module.__name__: digest(read_source_bytes(Path(module.__file__)))
        for module in (rules, inputs)
    }


def source_book(book):
    receipt = parse_source_json(checked(book / "receipt.json", ORIGINAL_RECEIPT))
    sources = parse_source_json(checked(book / "sources.json", receipt["sources_sha256"]))
    catalog = parse_source_json(
        checked(book / "public/catalog.json", receipt["files"]["catalog.json"])
    )
    counts = Counter(row["match"] for row in catalog["cases"])
    ids = {row["id"] for row in catalog["cases"]}
    if (
        len(sources) != 140
        or len({src["match"] for src in sources}) != 140
        or len(ids) != 491
        or len(catalog["cases"]) != 491
        or len(counts) != 137
        or any(counts[src["match"]] != src["waves"] for src in sources)
    ):
        raise ValueError("unexpected original cohort")
    return receipt["files"], catalog, sources


def source_payload(book, files, name):
    return checked(book / "public" / name, files[name])


def stage_files(ids, published):
    names = SHARED | {f"before/{key}.json" for key in ids}
    if published:
        names |= ASSETS | {"summary.json"} | {f"after/{key}.json" for key in ids}
    return names


def write_entry(base, files, name, content):
    path = base / name
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("xb") as stream:
        stream.write(content)
    files[name] = digest(content)


def validate_stage(directory, schema):
    manifest = parse_source_json(read_source_bytes(directory / "receipt.json"))
    if (
        manifest["schema"] != schema
        or manifest["original"] != ORIGINAL_RECEIPT
        or manifest["producer"] != producer()
    ):
        raise ValueError("unexpected stage version or evaluator identity")
    files = manifest["files"]
    catalog = parse_source_json(verified_file(directory, files, "catalog.json"))
    ids = [row["id"] for row in catalog["cases"]]
    if (
        len(ids) != 491
        or len(set(ids)) != 491
        or any(
            type(row["match"]) is not int
            or row["side"] not in (2, 3)
            or type(row["t"]) is not int
            or not 0 <= row["t"] < 600
            or key != f"{row['match']}-{row['side']}-{row['t']}"
            for key, row in zip(ids, catalog["cases"], strict=True)
        )
        or set(files) != stage_files(ids, schema == PUBLISHED)
    ):
        raise ValueError("incomplete case inventory")
    for name in files:
        verified_file(directory, files, name)
    return manifest, catalog


def verified_file(directory, files, name):
    return checked(directory / "public" / name, files[name])


def tasks_for(sources, rows):
    bindings = inputs.source_bindings()
    if set(bindings) != {item["match"] for item in sources}:
        raise ValueError("native sources disagree with original cohort")
    grouped = defaultdict(list)
    for mid, row in rows:
        grouped[mid].append(row)
    return [(bindings[mid], group) for mid, group in grouped.items()]


def blind_batch(task):
    binding, cases = task
    contexts = inputs.read_decision_evidence(binding, cases)
    return [
        {
            "id": case["id"],
            "case": case,
            "context": contexts[case["id"]],
            "assessment": rules.freeze_decision(case, contexts[case["id"]]),
        }
        for case in cases
    ]


def followup_batch(task):
    binding, rows = task
    observations = inputs.read_followup_evidence(binding, [frozen["case"] for frozen, _ in rows])
    results = []
    for frozen, reveal in rows:
        key = frozen["id"]
        after = {**observations[key], "target_state": reveal["target_state"]}
        review = rules.grade_decision(frozen["assessment"], reveal, after)
        results.append({"id": key, "review": review, "observations": after})
    return results


def batches(worker, tasks, workers):
    if workers == 1:
        yield from map(worker, tasks)
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            yield from pool.map(worker, tasks)


def sealed_directory(destination, build):
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".assessment-") as tmp:
        stage = Path(tmp) / "stage"
        stage.mkdir()
        result = build(stage)
        os.rename(stage, destination)
    return result


def freeze(book, destination, workers):
    files, catalog, sources = source_book(book)
    initial_producer = producer()

    def build(stage):
        inventory = {}
        registry = parse_source_json(read_source_bytes(REGISTRY))
        catalog["ability_names"] = {
            a["name"]: a["name_zh"]
            for h in registry["heroes"]
            for a in h["abilities"]
            if a.get("name_zh")
        }
        write_entry(stage / "public", inventory, "catalog.json", encoded(catalog))
        for name in ("terrain.png", "terrain.json"):
            write_entry(stage / "public", inventory, name, source_payload(book, files, name))
        rows = []
        for row in catalog["cases"]:
            key = row["id"]
            case = parse_source_json(source_payload(book, files, f"case/{key}.json"))
            if (case["id"], case["team"], case["t"], case["actor"]) != (
                key,
                row["side"],
                row["t"],
                row["hero"],
            ):
                raise ValueError("anchor mismatch in case")
            rows.append((row["match"], case))
        for batch in batches(blind_batch, tasks_for(sources, rows), workers):
            for item in batch:
                write_entry(stage / "public", inventory, f"before/{item['id']}.json", encoded(item))
        manifest = {
            "schema": FROZEN,
            "original": ORIGINAL_RECEIPT,
            "producer": initial_producer,
            "files": inventory,
        }
        (stage / "receipt.json").write_bytes(encoded(manifest))
        validate_stage(stage, FROZEN)
        return {"cases": len(rows), "frozen_sha256": digest(encoded(manifest))}

    return sealed_directory(destination, build)


def grade(book, frozen, destination, workers, freeze_sha256):
    checked(frozen / "receipt.json", freeze_sha256)
    before_receipt, frozen_catalog = validate_stage(frozen, FROZEN)
    if digest(encoded(before_receipt)) != freeze_sha256:
        raise ValueError("frozen receipt changed before grading")
    files, catalog, sources = source_book(book)
    if catalog["cases"] != frozen_catalog["cases"]:
        raise ValueError("frozen and source catalogs disagree")

    def build(stage):
        inventory = {}
        for name in before_receipt["files"]:
            write_entry(
                stage / "public",
                inventory,
                name,
                verified_file(frozen, before_receipt["files"], name),
            )
        rows = []
        for row in catalog["cases"]:
            key = row["id"]
            name = f"before/{key}.json"
            before = parse_source_json(verified_file(stage, inventory, name))
            case = parse_source_json(source_payload(book, files, f"case/{key}.json"))
            reveal = parse_source_json(source_payload(book, files, f"reveal/{key}.json"))
            if (
                case != before["case"]
                or before["id"] != key
                or (reveal["id"], reveal["start"], reveal["end"])
                != (key, row["t"], row["t"] + rules.WINDOW)
            ):
                raise ValueError("follow-up does not match the frozen anchor")
            rows.append((row["match"], (before, reveal)))
        reviews = []
        for batch in batches(followup_batch, tasks_for(sources, rows), workers):
            for item in batch:
                reviews.append(item["review"])
                write_entry(stage / "public", inventory, f"after/{item['id']}.json", encoded(item))
        summary = rules.summarize_reviews(reviews)
        write_entry(stage / "public", inventory, "summary.json", encoded(summary))
        for name in ASSETS:
            write_entry(stage / "public", inventory, name, read_source_bytes(UI / name))
        manifest = {
            "schema": PUBLISHED,
            "original": ORIGINAL_RECEIPT,
            "frozen_sha256": digest(encoded(before_receipt)),
            "producer": producer(),
            "files": inventory,
        }
        (stage / "receipt.json").write_bytes(encoded(manifest))
        verify(stage, frozen)
        return summary

    return sealed_directory(destination, build)


def verify(directory, frozen):
    release, catalog = validate_stage(directory, PUBLISHED)
    sealed, _ = validate_stage(frozen, FROZEN)
    if release["frozen_sha256"] != digest(encoded(sealed)) or any(
        release["files"][name] != value for name, value in sealed["files"].items()
    ):
        raise ValueError("release differs from the frozen decisions")
    reviews = []
    for row in catalog["cases"]:
        key = row["id"]
        before = parse_source_json(verified_file(directory, release["files"], f"before/{key}.json"))
        after = parse_source_json(verified_file(directory, release["files"], f"after/{key}.json"))
        review = after["review"]
        if (
            before["assessment"] != rules.freeze_decision(before["case"], before["context"])
            or after["id"] != key
            or review["id"] != key
            or review["fingerprint"] != before["assessment"]["fingerprint"]
        ):
            raise ValueError("review points to a different forecast")
        reviews.append(review)
    summary = parse_source_json(verified_file(directory, release["files"], "summary.json"))
    if rules.summarize_reviews(reviews) != summary:
        raise ValueError("aggregate disagrees with case reviews")
    return release["files"], summary
