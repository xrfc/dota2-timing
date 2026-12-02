"""Pinned B5 source preflight and payload verification on isolated miniature evidence."""

import copy
import gzip
import hashlib
import json
from pathlib import Path

import pytest

from dota_items.contracts.b5_experiment import fold_for
from dota_items.data import b5_experiment_io as source
from dota_items.data.awareness_split import is_holdout
from dota_items.storage import digest, json_bytes


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def put(root, name, value, *, raw=False):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value if raw else json_bytes(value))
    return {"path": name, "sha256": sha(path.read_bytes())}


def repin(root, registry, name, value):
    registry["refs"][name] = put(root, registry["refs"][name]["path"], value)


@pytest.fixture
def evidence(tmp_path, monkeypatch):
    mids = [i for i in range(1, 100) if not is_holdout(i)][:2]
    hero = "npc_dota_hero_sven"
    cases = [
        dict(match=mid, hero=hero, t=10, fold=fold_for(mid), action="stay_lane") for mid in mids
    ]
    source_rows = [
        {**row, "static": [10, 1, 2, 0.8, 500, 1, 0], "sequence": [[1] * 7] * 3} for row in cases
    ]
    refs = {}
    refs["source_rows"] = put(
        tmp_path,
        "rows.jsonl",
        b"".join(json_bytes(r).replace(b"\n", b"") + b"\n" for r in source_rows),
        raw=True,
    )
    refs["routes"] = put(tmp_path, "routes.json", cases)
    producers = {}
    for name in source.PRODUCERS:
        producers[name] = put(tmp_path, name, b"historical producer\n", raw=True)["sha256"]
    audit = put(tmp_path, "scripts/audit_b5_farm_income.py", b"historical audit\n", raw=True)
    closure_script = put(tmp_path, "reports/closure.py", b"historical closure\n", raw=True)
    matches, legacy_inputs, state_sources = [], {}, []
    for row in cases:
        mid = row["match"]
        meta = put(tmp_path, f"data/meta/{mid}.json", dict(match_id=mid, patch=60, duration=60))
        receipt = put(
            tmp_path, f"data/receipts/{mid}.json", dict(match_id=mid, demo_sha256="a" * 64)
        )
        frames = [
            dict(
                t=t,
                heroes=[dict(hero=hero, player_id=0, team=2, life_state=2 if 13 <= t <= 15 else 0)],
            )
            for t in range(61)
        ]
        header = dict(
            schema="gem-state-capture/3",
            match_id=mid,
            seconds=len(frames),
            coordinates="cell space (cell*128+vec), map centre 16384",
        )
        raw = b"".join(json.dumps(r).encode() + b"\n" for r in [header, *frames])
        state = put(tmp_path, f"data/state-v3/{mid}.jsonl.gz", gzip.compress(raw), raw=True)
        normalized = dict(
            schema_version="gem-adapter/3.1",
            match_id=mid,
            patch=None,
            duration=60,
            context={
                "schema_version": "coach-context/1",
                "channels": {
                    "combat_log": [
                        dict(
                            time=12,
                            payload=dict(
                                log_type="DEATH",
                                target_name=hero,
                                target_is_hero=True,
                                target_is_illusion=False,
                            ),
                        )
                    ]
                },
            },
        )
        norm = put(
            tmp_path,
            f"data/parsed/{mid}.normalized.json.gz",
            gzip.compress(json_bytes(normalized)),
            raw=True,
        )
        legacy_inputs[str(mid)] = {
            str(Path(r["path"]).relative_to("data")): r["sha256"]
            for r in (meta, receipt, state, norm)
        }
        state_sources.append(dict(match=mid, sha256=state["sha256"], status="read"))
        matches.append(
            dict(
                match=mid,
                duration=60,
                patch=60,
                demo_sha256="a" * 64,
                receipt_sha256=receipt["sha256"],
                meta_sha256=meta["sha256"],
                cases=[row],
            )
        )
    monkeypatch.setattr(source, "MATCH_COUNT", len(mids))
    monkeypatch.setattr(source, "CASE_COUNT", len(cases))
    monkeypatch.setattr(source, "POPULATION_SHA", digest(sorted(cases, key=source._key)))
    plan = dict(
        schema="b5-farm-plan/1",
        rows_sha256=refs["source_rows"]["sha256"],
        routes_sha256=refs["routes"]["sha256"],
        matches=matches,
    )
    refs["income_plan"] = put(tmp_path, "plan.json", plan)
    refs["legacy_manifest"] = put(
        tmp_path, "legacy.json", dict(rows_sha256="b" * 64, inputs_sha256=legacy_inputs)
    )
    refs["source_summary"] = put(
        tmp_path,
        "source-summary.json",
        dict(
            rows_sha256=refs["source_rows"]["sha256"],
            lane_manifest_sha256=refs["legacy_manifest"]["sha256"],
        ),
    )
    refs["route_summary"] = put(
        tmp_path,
        "route-summary.json",
        dict(rows_sha256=refs["source_rows"]["sha256"], state_sources=state_sources),
    )
    bound = dict(schema="b5-farm-run/1", plan_sha256=digest(plan), implementation_sha256=producers)
    refs["income_manifest"] = put(tmp_path, "batch/manifest.json", bound)
    records, closure_inputs = {}, {}
    for match in matches:
        row = match["cases"][0]
        recipients = {
            hero if i == 0 else f"hero_{i}": dict(
                team=2 if i < 5 else 3, slot=i % 5, resource_index=i
            )
            for i in range(10)
        }
        capture = dict(
            schema="gem-farm-income/2",
            match_id=match["match"],
            compat_manifest_sha256=source.COMPAT_SHA,
            sampling="first_tick_start_before_entity_updates",
            ownership="player_resource_selected_hero_and_team_slot",
            window_convention="integer game seconds [t,t+seconds)",
            recipients=recipients,
            boundaries=[
                dict(
                    hero=hero,
                    t=row["t"] + n,
                    creep=10 if n == 0 else 13,
                    neutral=0,
                    status="observed",
                    tick=100 + n,
                    net_tick=100 + n,
                )
                for n in (0, 20, 30)
            ],
            events=[dict(hero=hero, kind="creep", t=11, tick=111, value=3)],
            gold_event_counts={"13": 1, "14": 0},
        )
        windows = {
            str(n): {
                "status": "complete",
                "creep": {"counter": 3, "event": 3, "difference": 0},
                "neutral": {"counter": 0, "event": 0, "difference": 0},
            }
            for n in (20, 30)
        }
        record = dict(
            binding=bound, source=match, capture=capture, rows=[{**row, "windows": windows}]
        )
        record["payload_sha256"] = digest(record)
        ref = put(tmp_path, f"batch/{match['match']}.json", record)
        records[f"{match['match']}.json"] = ref["sha256"]
        closure_inputs[ref["path"]] = ref["sha256"]
    provenance = dict(
        audit_implementation_sha256={**producers, audit["path"]: audit["sha256"]},
        completed_matches=mids,
        pending_matches=[],
        manifest_sha256=refs["income_manifest"]["sha256"],
        plan_sha256=refs["income_plan"]["sha256"],
        producer_sha256=producers,
        records_sha256=records,
    )
    refs["income_provenance"] = put(tmp_path, "provenance.json", provenance)
    refs["income_closure"] = put(
        tmp_path,
        "closure.json",
        dict(
            schema="b5-farm-income-independent-closure/1",
            matches_complete=2,
            opportunities_complete=2,
            accounting_closed=True,
        ),
    )
    refs["closure_provenance"] = put(
        tmp_path,
        "closure-provenance.json",
        dict(
            inputs_sha256=closure_inputs,
            script_source_path=closure_script["path"],
            script_sha256=closure_script["sha256"],
        ),
    )
    return (
        tmp_path,
        dict(
            schema="b5-farm-risk-sources/1",
            refs=refs,
            directories=dict(data_root="data", income_batch="batch"),
        ),
        mids,
    )


def test_inspection_never_opens_payloads_and_match_read_recomputes_income(evidence, monkeypatch):
    root, registry, mids = evidence
    opened = []
    original = source.read_source_bytes

    def read(path, **kwargs):
        opened.append(Path(path))
        return original(path, **kwargs)

    monkeypatch.setattr(source, "read_source_bytes", read)
    context = source.inspect_sources(registry, root=root)
    assert context.summary["payloads_opened"] == 0
    assert context.summary["closure_reexecuted"] is False
    assert all(
        p.suffix != ".gz"
        and p.name not in {f"{m}.json" for m in mids}
        or p.parent.name in {"meta", "receipts"}
        for p in opened
    )
    rows, deaths, lives = source.read_match(context, mids[0])
    assert rows[0]["windows"]["30"]["creep"]["counter"] == 3
    assert rows[0]["windows"]["20"]["neutral"]["counter"] == 0
    assert deaths[rows[0]["hero"]] == [12]
    assert lives[rows[0]["hero"]][13] == 2
    context.verify()


def test_mixed_holdout_rejected_before_any_payload_reader(evidence, monkeypatch):
    root, registry, _ = evidence
    plan = json.loads((root / registry["refs"]["income_plan"]["path"]).read_text())
    holdout = next(i for i in range(1, 100) if is_holdout(i))
    plan["matches"][-1]["match"] = holdout
    repin(root, registry, "income_plan", plan)
    opened = []
    original = source.read_source_bytes

    def read(path, **kwargs):
        opened.append(Path(path).name)
        return original(path, **kwargs)

    monkeypatch.setattr(source, "read_source_bytes", read)
    with pytest.raises(ValueError, match="holdout"):
        source.inspect_sources(registry, root=root)
    assert opened == ["plan.json"]


@pytest.mark.parametrize("kind", ["producer", "missing", "extra", "route_fold", "summary_link"])
def test_preflight_rejects_incomplete_or_conflicting_inputs(evidence, kind):
    root, registry, mids = evidence
    if kind == "producer":
        (root / next(iter(source.PRODUCERS))).write_bytes(b"changed")
    elif kind == "missing":
        (root / f"batch/{mids[0]}.json").unlink()
    elif kind == "extra":
        (root / "batch/extra.json").write_text("{}")
    elif kind == "route_fold":
        routes = json.loads((root / "routes.json").read_text())
        routes[0]["fold"] = (routes[0]["fold"] + 1) % 5
        repin(root, registry, "routes", routes)
    else:
        summary = json.loads((root / "source-summary.json").read_text())
        summary["lane_manifest_sha256"] = "f" * 64
        repin(root, registry, "source_summary", summary)
    with pytest.raises(ValueError):
        source.inspect_sources(registry, root=root)


def test_payload_drift_and_post_read_drift_are_detected(evidence):
    root, registry, mids = evidence
    context = source.inspect_sources(registry, root=root)
    path = root / f"batch/{mids[0]}.json"
    original = path.read_bytes()
    path.write_bytes(original + b" ")
    with pytest.raises(ValueError, match="fingerprint"):
        source.read_match(context, mids[0])
    path.write_bytes(original)
    source.read_match(context, mids[0])
    path.write_bytes(original + b" ")
    with pytest.raises(ValueError, match="drift"):
        context.verify()


def test_registered_historical_symlink_is_rechecked_before_publication(evidence):
    root, registry, _ = evidence
    alias = root / "historical-rows.jsonl"
    alias.symlink_to(root / "rows.jsonl")
    registry["refs"]["source_rows"]["path"] = alias.name
    context = source.inspect_sources(registry, root=root)
    context.verify()
    changed = root / "changed-rows.jsonl"
    changed.write_bytes((root / "rows.jsonl").read_bytes() + b" ")
    alias.unlink()
    alias.symlink_to(changed)
    with pytest.raises(ValueError, match="drift"):
        context.verify()


def test_income_preserves_counter_event_disagreement(evidence):
    root, registry, mids = evidence
    context = source.inspect_sources(registry, root=root)
    match = context.matches[mids[0]]
    record = json.loads((root / f"batch/{mids[0]}.json").read_text())
    record["capture"]["events"][0]["value"] = 4
    for window in record["rows"][0]["windows"].values():
        window["creep"].update(event=4, difference=-1)
    record["payload_sha256"] = digest({k: v for k, v in record.items() if k != "payload_sha256"})
    rows = source._income(record, match, context.binding)
    assert rows[0]["windows"]["30"]["creep"] == dict(counter=3, event=4, difference=-1)


def test_income_recalculation_rejects_self_consistent_payload_with_changed_target(evidence):
    root, registry, mids = evidence
    context = source.inspect_sources(registry, root=root)
    match = context.matches[mids[0]]
    record = json.loads((root / f"batch/{mids[0]}.json").read_text())
    record["rows"][0]["windows"]["30"]["creep"]["counter"] += 1
    record["payload_sha256"] = digest({k: v for k, v in record.items() if k != "payload_sha256"})
    with pytest.raises(ValueError, match="captured endpoints"):
        source._income(record, match, context.binding)


def test_death_identity_and_state_time_or_ownership_contradictions_fail(evidence):
    root, registry, mids = evidence
    context = source.inspect_sources(registry, root=root)
    match = context.matches[mids[0]]
    hero = match["cases"][0]["hero"]
    raw = gzip.decompress((root / f"data/parsed/{mids[0]}.normalized.json.gz").read_bytes())
    value = json.loads(raw)
    value["context"]["channels"]["combat_log"][0]["payload"]["target_is_illusion"] = None
    with pytest.raises(ValueError, match="ambiguous"):
        source._normalized(gzip.compress(json_bytes(value)), match, {hero})
    raw = gzip.decompress((root / f"data/state-v3/{mids[0]}.jsonl.gz").read_bytes())
    frames = [json.loads(line) for line in raw.splitlines()]
    bad = copy.deepcopy(frames)
    bad[12]["t"] = bad[11]["t"]
    with pytest.raises(ValueError, match="increasing"):
        source._states(
            gzip.compress(b"\n".join(json_bytes(r).replace(b"\n", b"") for r in bad)), match
        )
    bad = copy.deepcopy(frames)
    bad[14]["heroes"][0]["player_id"] = 8
    with pytest.raises(ValueError, match="ownership"):
        source._states(
            gzip.compress(b"\n".join(json_bytes(r).replace(b"\n", b"") for r in bad)), match
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [("schema_version", "gem-adapter/99"), ("patch", 61), ("match_id", -1), ("duration", 59)],
)
def test_normalized_missing_patch_does_not_override_existing_contradictions(evidence, field, value):
    root, registry, mids = evidence
    context = source.inspect_sources(registry, root=root)
    match = context.matches[mids[0]]
    hero = match["cases"][0]["hero"]
    raw = (root / f"data/parsed/{mids[0]}.normalized.json.gz").read_bytes()
    assert source._normalized(raw, match, {hero}) == {hero: [12]}
    normalized = json.loads(gzip.decompress(raw))
    normalized[field] = value
    with pytest.raises(ValueError, match="contradicts plan"):
        source._normalized(gzip.compress(json_bytes(normalized)), match, {hero})
