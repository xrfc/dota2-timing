"""Freeze the exact last-hit targets, decode each original match once, and publish a local map."""

import hashlib
import json
import os
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from dota_items.data.source_io import parse_source_json, read_source_bytes

ROOT = Path(__file__).resolve().parents[3]
DEFAULT = ROOT / "reports/attack-arrival-20261211"
PARENT = ROOT / "reports/last-hit-window-20261211/published"
PARENT_SHA = "2417fb35c064663e06271be0ec66bb34a706a2f73bbf45420bda6624a07b99ba"
PARENT_FROZEN_SHA = "8ddb267aea65f2ea69b7de76e2fb7d7e5ec2832fa8175d24e56dcee021c2ddf8"
POPULATION = (516, 71, 59, 88)
ASSETS = ("index.html", "app.js", "style.css")
TERRAIN = ("terrain.png", "terrain.json")
UI = Path(__file__).with_name("attack_arrival_ui")
SEALED, NATIVE, RELEASE = (
    "attack-arrival-freeze/1",
    "attack-arrival-native/1",
    "attack-arrival-map/1",
)


def encode(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, expected):
    raw = read_source_bytes(path)
    if sha(raw) != expected:
        raise ValueError("artifact fingerprint differs from registered source")
    return raw


def put(folder, files, name, data):
    dest = folder / "public" / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as f:
        f.write(data)
    files[name] = sha(data)


def verified_file(folder, files, name):
    return checked(folder / "public" / name, files[name])


def document(folder, files, name):
    return parse_source_json(verified_file(folder, files, name))


def atomic_folder(destination, builder):
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".arrival-") as tmp:
        stage = Path(tmp) / "stage"
        stage.mkdir()
        value = builder(stage)
        os.rename(stage, destination)
    return value


def seal(folder, schema, files, **fields):
    raw = encode(dict(schema=schema, files=files, **fields))
    (folder / "receipt.json").write_bytes(raw)
    return sha(raw)


def receipt(folder, schema, expected=None):
    raw = read_source_bytes(folder / "receipt.json")
    value = parse_source_json(raw)
    identity = sha(raw)
    if value["schema"] != schema or expected is not None and identity != expected:
        raise ValueError("wrong stage or receipt digest")
    return value, identity


def reference(row):
    return {k: row[k] for k in ("id", "match", "team", "t", "actor", "start", "entry", "end")}


def eligible(before):
    seconds = []
    for s in before["seconds"]:
        if s["t"] < before["entry"]:
            continue
        targets = [
            c
            for c in s["targets"]
            if c["status"] == "in_range" and c["hp_band"] in ("within_low", "within_roll")
        ]
        if targets:
            seconds.append({**s, "targets": targets})
    return seconds


def pairs(before):
    return [(s["t"], u["id"]) for s in before["seconds"] for u in s["targets"]]


def anchors(before):
    for s in before["seconds"]:
        for u in s["targets"]:
            yield dict(
                case_id=before["id"],
                match=before["match"],
                team=before["team"],
                actor=before["actor"],
                t=s["t"],
                target=u["id"],
                snapshot=s,
                creep=u,
            )


def choose_opening(rows, hero, second, case_id=None, target=None):
    choices = [
        dict(id=r["id"], second=t, target=c)
        for r in rows
        if r["actor"] == hero and (case_id is None or r["id"] == case_id)
        for t, c in r["targets"]
        if second == t and (target is None or target == c)
    ]
    if len(choices) != 1:
        raise ValueError("opening bookmark must select exactly one registered creep and second")
    return choices[0]


def freeze(
    destination,
    opening_hero="npc_dota_hero_juggernaut",
    opening_second=111,
    opening_case=None,
    opening_target=None,
):
    parent = parse_source_json(checked(PARENT / "receipt.json", PARENT_SHA))
    old = parent["files"]
    if parent["schema"] != "last-hit-window/1" or parent["frozen_sha256"] != PARENT_FROZEN_SHA:
        raise ValueError("unexpected parent release")
    original = document(PARENT, old, "catalog.json")
    totals = document(PARENT, old, "summary.json")

    def build(stage):
        files, rows, identities = {}, [], set()
        for name in TERRAIN:
            put(stage, files, name, verified_file(PARENT, old, name))
        for row in original["cases"]:
            key = row["id"]
            if key != f"{row['match']}-{row['team']}-{row['t']}" or key in identities:
                raise ValueError("duplicate or invalid parent case identity")
            identities.add(key)
            path = f"before/{key}.json"
            before = document(PARENT, old, path)
            if reference(before) != reference(row) or before["fingerprint"] != sha(
                encode({k: v for k, v in before.items() if k != "fingerprint"})
            ):
                raise ValueError("parent snapshot differs from its catalog or original decision")
            seconds = eligible(before)
            if not seconds:
                continue
            case = {**reference(row), "seconds": seconds, "parent_sha256": old[path]}
            keys = pairs(case)
            if len(set(keys)) != len(keys):
                raise ValueError("duplicate target at the same sample")
            rows.append({**reference(row), "targets": keys})
            put(stage, files, path, encode({**case, "fingerprint": sha(encode(case))}))
        counts = (
            len(identities),
            len(rows),
            len({r["match"] for r in rows}),
            sum(len(r["targets"]) for r in rows),
        )
        if (
            counts != POPULATION
            or totals["case_counts"]["in_range_within_reference"] != len(rows)
            or totals["cases"] != len(identities)
        ):
            raise ValueError("original last-hit population changed")
        opening = choose_opening(rows, opening_hero, opening_second, opening_case, opening_target)
        catalog = dict(
            cases=rows,
            hero_names=original["hero_names"],
            opening=opening,
            processed_matches=original["processed_matches"],
            matches=counts[2],
            opportunities=counts[3],
            parent_cases=counts[0],
        )
        put(stage, files, "catalog.json", encode(catalog))
        digest = seal(
            stage,
            SEALED,
            files,
            parent_sha256=PARENT_SHA,
            sources={str(r["match"]): parent["sources"][str(r["match"])] for r in rows},
        )
        return {
            "freeze_sha256": digest,
            "cases": len(rows),
            "matches": counts[2],
            "opportunities": counts[3],
        }

    return atomic_folder(destination, build)


def checked_catalog(folder, sealed):
    if sealed["parent_sha256"] != PARENT_SHA:
        raise ValueError("frozen source of targets changed")
    cat = document(folder, sealed["files"], "catalog.json")
    rows = cat["cases"]
    expected = {"catalog.json", *TERRAIN}
    for row in rows:
        if row["id"] != f"{row['match']}-{row['team']}-{row['t']}" or row["team"] not in (2, 3):
            raise ValueError("unexpected frozen anchor")
        path = f"before/{row['id']}.json"
        before = document(folder, sealed["files"], path)
        if (
            reference(before) != reference(row)
            or list(map(list, pairs(before))) != row["targets"]
            or before["fingerprint"]
            != sha(encode({k: v for k, v in before.items() if k != "fingerprint"}))
        ):
            raise ValueError("frozen case differs from target list")
        expected.add(path)
    if (
        len(rows) != POPULATION[1]
        or len(expected) != len(rows) + 3
        or set(sealed["files"]) != expected
        or {str(r["match"]) for r in rows} != set(sealed["sources"])
        or sum(len(r["targets"]) for r in rows) != POPULATION[3]
    ):
        raise ValueError("inconsistent frozen cohort or inventory")
    return cat


def decode_job(job):
    from dota_items.workflow.attack_arrival_native import read_native

    binding, items = job
    records = read_native(binding, items)
    if [(r["case_id"], r["t"], r["target"]) for r in records] != [
        (a["case_id"], a["t"], a["target"]) for a in items
    ]:
        raise ValueError("decoded records differ from ordered creep targets")
    return binding["match_id"], records


def run_batches(jobs, workers):
    if workers == 1:
        yield from map(decode_job, jobs)
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            yield from pool.map(decode_job, jobs)


def module_digest(path):
    return sha(read_source_bytes(Path(path)))


def collect(frozen, dest, freeze_sha256, workers):
    from dota_items.workflow import attack_arrival_native

    if workers < 1:
        raise ValueError("workers must be positive")
    identity = module_digest(attack_arrival_native.__file__)
    sealed, _ = receipt(frozen, SEALED, freeze_sha256)
    cat = checked_catalog(frozen, sealed)
    bindings = {b["match_id"]: b for b in attack_arrival_native.load_development_sources()}
    grouped = defaultdict(list)
    for row in cat["cases"]:
        b = bindings[row["match"]]
        if (
            b["parsed"]["sha256"] != sealed["sources"][str(row["match"])]["manifest_sha256"]
            or b["capture"]["sha256"] != sealed["sources"][str(row["match"])]["capture_sha256"]
        ):
            raise ValueError("native binding does not match parent sources")
        grouped[row["match"]].extend(
            anchors(document(frozen, sealed["files"], f"before/{row['id']}.json"))
        )

    def build(stage):
        files = {}
        jobs = [(bindings[mid], items) for mid, items in grouped.items()]
        for mid, records in run_batches(jobs, workers):
            put(stage, files, f"matches/{mid}.json", encode(records))
        if identity != module_digest(attack_arrival_native.__file__):
            raise ValueError("decoder changed during extraction")
        digest = seal(stage, NATIVE, files, frozen_sha256=freeze_sha256, decoder_sha256=identity)
        return {
            "evidence_sha256": digest,
            "matches": len(jobs),
            "opportunities": cat["opportunities"],
        }

    return atomic_folder(dest, build)


def case_result(before, records, analyze):
    results = []
    for a in anchors(before):
        native = records.pop((a["case_id"], a["t"], a["target"]))
        if any(a[k] != native[k] for k in ("case_id", "match", "team", "actor", "t", "target")):
            raise ValueError("native target belongs to another observer or time")
        result = analyze(a, native)
        if any(a[k] != result[k] for k in ("case_id", "t", "target")):
            raise ValueError("arrival ruling changed target")
        results.append(result)
    return {**reference(before), "before_sha256": before["fingerprint"], "opportunities": results}


def aggregate(folder, files, catalog):
    counts, windows, coverage = Counter(), Counter(), Counter()
    samples = 0
    for row in catalog["cases"]:
        key = row["id"]
        b = document(folder, files, f"before/{key}.json")
        result = document(folder, files, f"after/{key}.json")
        if reference(b) != reference(result) or b["fingerprint"] != result["before_sha256"]:
            raise ValueError("revealed record differs from the frozen case")
        opportunities = result["opportunities"]
        if pairs(b) != [(r["t"], r["target"]) for r in opportunities] or any(
            r["case_id"] != key for r in opportunities
        ):
            raise ValueError("incomplete or unordered target sequence")
        labels = set()
        for r in opportunities:
            verdict = r["verdict"]
            if verdict not in ("conditional_before", "conditional_late", "unknown"):
                raise ValueError("unregistered timing verdict")
            labels.add(verdict)
            counts[verdict] += 1
            samples += 1
            for kind in {e["kind"] for e in r["timeline"] if e["status"] == "observed"}:
                coverage[kind] += 1
        windows.update(labels)
    if samples != catalog["opportunities"]:
        raise ValueError("target-second denominator mismatch")
    return dict(
        cases=len(catalog["cases"]),
        matches=catalog["matches"],
        opportunities=samples,
        parent_cases=catalog["parent_cases"],
        processed_matches=catalog["processed_matches"],
        verdict_counts=dict(counts),
        windows_by_verdict=dict(windows),
        coverage=dict(coverage),
    )


def derived_cases(frozen, sealed, cat, evidence, observed, analyze):
    grouped = defaultdict(list)
    for row in cat["cases"]:
        grouped[row["match"]].append(row)
    for mid, rows in grouped.items():
        observations = document(evidence, observed["files"], f"matches/{mid}.json")
        records = {(r["case_id"], r["t"], r["target"]): r for r in observations}
        if len(records) != len(observations):
            raise ValueError("duplicate native observation")
        for row in rows:
            key = row["id"]
            b = document(frozen, sealed["files"], f"before/{key}.json")
            yield key, case_result(b, records, analyze)
        if records:
            raise ValueError("unexpected native records for this match")


def publish(frozen, evidence, destination, freeze_sha256, evidence_sha256):
    from dota_items.data import attack_arrival as rules
    from dota_items.workflow import attack_arrival_native as native

    sealed, _ = receipt(frozen, SEALED, freeze_sha256)
    observed, _ = receipt(evidence, NATIVE, evidence_sha256)
    cat = checked_catalog(frozen, sealed)
    if observed["frozen_sha256"] != freeze_sha256 or observed["decoder_sha256"] != module_digest(
        native.__file__
    ):
        raise ValueError("native receipt differs from selected targets or decoder")
    if set(observed["files"]) != {f"matches/{m}.json" for m in sealed["sources"]}:
        raise ValueError("inconsistent original match inventory")

    def build(stage):
        files = {}
        for k in sealed["files"]:
            put(stage, files, k, verified_file(frozen, sealed["files"], k))
        for key, result in derived_cases(frozen, sealed, cat, evidence, observed, rules.analyze):
            put(stage, files, f"after/{key}.json", encode(result))
        stats = aggregate(stage, files, cat)
        put(stage, files, "summary.json", encode(stats))
        for n in ASSETS:
            put(stage, files, n, read_source_bytes(UI / n))
        digest = seal(
            stage,
            RELEASE,
            files,
            frozen_sha256=freeze_sha256,
            evidence_sha256=evidence_sha256,
            rules_sha256=module_digest(rules.__file__),
        )
        verify(stage, frozen, evidence)
        return {"release_sha256": digest, **stats}

    return atomic_folder(destination, build)


def verify(folder, frozen, evidence):
    from dota_items.data import attack_arrival as rules
    from dota_items.workflow import attack_arrival_native as native

    rel, _ = receipt(folder, RELEASE)
    sealed, freeze_id = receipt(frozen, SEALED, rel["frozen_sha256"])
    observed, _ = receipt(evidence, NATIVE, rel["evidence_sha256"])
    if (
        observed["frozen_sha256"] != freeze_id
        or rel["rules_sha256"] != module_digest(rules.__file__)
        or observed["decoder_sha256"] != module_digest(native.__file__)
    ):
        raise ValueError("registered rule or decoder changed")
    cat = checked_catalog(frozen, sealed)
    files = rel["files"]
    if (
        set(files)
        != {
            *sealed["files"],
            *ASSETS,
            "summary.json",
            *(f"after/{r['id']}.json" for r in cat["cases"]),
        }
        or any(files[k] != v for k, v in sealed["files"].items())
        or set(observed["files"]) != {f"matches/{m}.json" for m in sealed["sources"]}
    ):
        raise ValueError("release inventory or frozen inputs changed")
    for k in files:
        verified_file(folder, files, k)
    for key, result in derived_cases(frozen, sealed, cat, evidence, observed, rules.analyze):
        if files[f"after/{key}.json"] != sha(encode(result)):
            raise ValueError("published result differs from native evidence")
    stats = aggregate(folder, files, cat)
    if document(folder, files, "summary.json") != stats:
        raise ValueError("summary does not reproduce released cases")
    return files, stats
