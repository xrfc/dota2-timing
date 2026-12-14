"""Reproducible blind packet creation, reveal and strictly separate lane studies."""

import os
from collections import Counter, defaultdict
from importlib.metadata import version
from pathlib import Path
from tempfile import NamedTemporaryFile

from dota_items.data.lane_forecast_bounds import audit
from dota_items.storage import digest, file_hash, identifier, inside, json_bytes, read_json
from dota_items.workflow import lane_forecast_cases as cases
from dota_items.workflow import lane_forecast_inputs as archive
from dota_items.workflow import lane_forecast_pilot as pilot

ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / "reports/lane-forecast-001"
PLAN = "5a985550c3a6e1b0ce934e8f208a22d9ea030919617440d487d11c8026594080"
PILOT = "943f6382881708b9227452c788c1089803e7c2e7e617da5d0a863cede2972dc4"
SCOPES = ("wave", "knife", "pilot")
WAVE = ("meeting", "access")
KNIFE = ("farm", "pressure", "partner_alive", "self_alive", "separation")


def _plan(name, expected):
    path = ROOT / f"configs/replay/{name}-001.json"
    if file_hash(path) != expected:
        raise ValueError("Lane forecast protocol changed")
    return read_json(path)


def public():
    return {
        "protocol": PLAN,
        "basis": "published counts only",
        **audit(_plan("lane-forecast", PLAN)),
    }


def status():
    return {
        "historical_receipts": archive.status(),
        "separate_pilot_manifest": (pilot.ROOT / "experiment/frozen.json").is_file(),
    }


def _header(scope):
    if scope not in SCOPES:
        raise ValueError("Unknown lane study")
    _plan("lane-forecast", PLAN)
    if scope == "pilot":
        registration = _plan("lane-forecast-pilot", PILOT)
        if registration["protocol"] != PLAN or registration["sha256"] != pilot.FROZEN_SHA256:
            raise ValueError("Pilot scope mismatch")
        roster = pilot.matches()
    else:
        roster = archive.historical_matches()
    sources = (
        "data/whole_wave_review",
        "data/lane_decision_assessment",
        "data/wave_forecast",
        "data/lane_forecast",
        "data/wave_observation",
        "workflow/whole_wave_inputs",
        "workflow/lane_forecast_inputs",
        "workflow/lane_forecast_cases",
        "workflow/lane_forecast_pilot",
        "workflow/lane_forecast_study",
        "modeling/awareness/lane_forecast_evaluation",
        "modeling/awareness/lane_forecast_models",
        "modeling/awareness/lane_forecast_warnings",
        "modeling/awareness/lane_forecast_metrics",
    )
    return {
        "schema": "lane-forecast-freeze/1",
        "scope": scope,
        "protocol": PLAN,
        "pilot_protocol": PILOT if scope == "pilot" else None,
        "matches": roster,
        "versions": {
            name: version(name) for name in ("numpy", "scikit-learn", "scipy", "zstandard")
        },
        "code": {s: file_hash(ROOT / f"src/dota_items/{s}.py") for s in sources},
    }


def _wave(mid, scope, followup):
    if scope == "pilot":
        views, evidence, deaths = pilot.read(mid)
        return views, evidence, None, deaths if followup else None
    return archive.wave(mid, followup=followup)


def _screen(scope, summary):
    spec = _plan("lane-forecast", PLAN)
    if scope == "wave":
        old = spec["wave"]
        expected = dict(
            considered=old["candidates"],
            eligible=old["selected"],
            no_actor=old["no_actor"],
            no_front=old["no_front"],
        )
        if summary != expected:
            raise ValueError("Historical screening drift")
    elif scope == "knife" and summary["eligible"] != spec["knife"]["selected"]:
        raise ValueError("Historical decision inventory drift")


def _blind(scope):
    header = _header(scope)
    packets, sources, summary = [], {}, Counter()
    if scope == "knife":
        packets = [cases.blind_knife(before) for before, _ in archive.knife(followup=False)]
        summary["eligible"] = len(packets)
        sources["frozen"] = archive.KNIFE.frozen_sha256
    else:
        for mid in header["matches"]:
            views, evidence, book, _ = _wave(mid, scope, False)
            found, counts = cases.blind_wave(mid, views, book)
            packets.extend(found)
            sources[str(mid)] = evidence
            summary.update(counts)
    _screen(scope, summary)
    return {"header": header, "screening": dict(summary), "sources": sources, "packets": packets}


def _reveal(frozen):
    header = frozen["header"]
    scope = header["scope"]
    labels, grouped = {}, defaultdict(list)
    for packet in frozen["packets"]:
        grouped[packet["match"]].append(packet)
    if not set(grouped).issubset(header["matches"]):
        raise ValueError("Unregistered frozen decisions")
    if scope == "knife":
        pairs = archive.knife(followup=True)
        rebuilt = [cases.blind_knife(before) for before, _ in pairs]
        if digest(rebuilt) != digest(frozen["packets"]) or frozen["sources"] != {
            "frozen": archive.KNIFE.frozen_sha256
        }:
            raise ValueError("Historical lane predictions changed")
        for before, after in pairs:
            labels[before["id"]] = cases.reveal_knife(before, after)
        summary = {"eligible": len(labels)}
    else:
        summary = Counter()
        for mid in header["matches"]:
            views, evidence, book, deaths = _wave(mid, scope, True)
            if evidence != frozen["sources"][str(mid)]:
                raise ValueError("Changed wave source")
            # Re-screen every anchor, including games with no selected decisions.
            _, counts = cases.blind_wave(mid, views, book)
            summary.update(counts)
            labels.update(cases.reveal_wave(mid, views, grouped[mid], deaths, book))
    if (
        len(labels) != len(frozen["packets"])
        or dict(summary) != frozen["screening"]
        or set(labels) != {p["id"] for p in frozen["packets"]}
    ):
        raise ValueError("Mismatched follow-up inventory")
    _screen(scope, summary)
    return labels


def _publish(path, data):
    # An exclusive link publishes the completed file without replacing a prior run.
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent) as tmp:
        tmp.write(json_bytes(data))
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, path)
    return {"path": str(path), "sha256": file_hash(path)}


def _path(scope, run, name):
    if scope not in SCOPES:
        raise ValueError("Unknown lane study")
    return inside(OUTPUT, f"{scope}/{identifier(run)}/{name}.json")


def freeze(scope, run):
    path = _path(scope, run, "frozen")
    if path.exists():
        raise FileExistsError(path)
    data = _blind(scope)
    return {**_publish(path, data), "screening": data["screening"]}


def _check_totals(task, result):
    scored = result["historical"]
    eligible = scored["rows"]
    hits = [
        sum(row[i] for i, row in enumerate(scored[k]["confusion"]))
        for k in ("candidate", "baseline")
    ]
    best = max(map(sum, scored["candidate"]["confusion"]))
    if [eligible, scored["matches"], *hits, best] != _plan("lane-forecast", PLAN)["totals"][task]:
        raise ValueError(f"Published count mismatch for {task}")


def evaluate(scope, run, sha256):
    from dota_items.modeling.awareness.lane_forecast_evaluation import evaluate_task

    path = _path(scope, run, "frozen")
    out = _path(scope, run, "results")
    if out.exists():
        raise FileExistsError(out)
    if file_hash(path) != sha256:
        raise ValueError("Frozen file SHA-256 mismatch")
    frozen = read_json(path)
    if digest(frozen) != sha256 or frozen["header"] != _header(scope):
        raise ValueError("Invalid freeze, roster, version or scope")
    labels = _reveal(frozen)
    tasks = KNIFE if scope == "knife" else WAVE
    results = {}
    for task in tasks:
        results[task] = evaluate_task(task, frozen["packets"], labels, frozen["header"]["matches"])
        if scope != "pilot":
            _check_totals(task, results[task])
    report = {
        "schema": "lane-forecast-results/1",
        "scope": scope,
        "development_only": True,
        "frozen_sha256": sha256,
        "screening": frozen["screening"],
        "builds": dict(Counter(str(v.get("build", 6999)) for v in frozen["sources"].values()))
        if scope != "knife"
        else {"6999": len(frozen["header"]["matches"])},
        "labels": labels,
        "tasks": results,
    }
    return {
        **_publish(out, report),
        "scored": {k: r["historical"]["rows"] for k, r in results.items()},
    }
