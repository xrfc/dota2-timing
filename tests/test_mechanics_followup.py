"""Follow-up proposals preserve old facts and require exact evidence and complete coverage."""

import copy
import hashlib
import json

import pytest

from dota_items.data import mechanics_followup as module
from dota_items.data.patch_asset_evidence import EvidencePins


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(value).encode()
    path.write_bytes(raw)
    return {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()}


@pytest.fixture
def sample(tmp_path):
    original = []
    inputs = {}
    for i in range(1, 8):
        row = {
            "review_id": f"r{i}",
            "subject": f"hero{i}",
            "mechanism": "slow",
            "review_lane": "engineering_review_required",
            "blockers": ["version", "scope"],
            "baseline_user_approved_for_patch": i == 1,
            "baseline_row": {
                "condition": {"requires_shard": True},
                "quotes": ["old text"],
                "basis": "historical",
            },
        }
        original.append(row)
        evidence = {"review_id": row["review_id"], "original_continuity_row": copy.deepcopy(row)}
        inputs[f"batch{i}"] = {"rows": [evidence]} if i < 3 else {"evidence": {"rows": [evidence]}}
    inputs["followups"] = {"priority_gaps": [{"review_id": "r7", "subject": "hero7"}]}
    citation_ref = write(tmp_path / "source.json", {"nested": {"a/b~c": [1, 2]}, "flag": False})
    citation = {
        **citation_ref,
        "path": "source.json",
        "kind": "json_pointer",
        "pointer": "/nested/a~1b~0c/1",
        "value": 2,
    }
    closed = {k: False for k in module.CLOSED}
    inventory = [
        {
            "review_id": r["review_id"],
            "origin": "priority49" if i == 7 else "prior109",
            "original_continuity_row": copy.deepcopy(r),
            "followup_required": i in (1, 7),
            "reason_zh": "保留具体补证或原门禁",
            **closed,
        }
        for i, r in enumerate(original, 1)
        if i in (1, 2, 3, 4, 7)
    ]
    cases = [
        {
            "case_id": f"case{i}",
            "subject": f"hero{i}",
            "review_ids": [f"r{i}"],
            "new_evidence_zh": "新字段证据",
            "candidate_revision_zh": "只提议修订引文",
            "remaining_gap_zh": "运行结果未知",
            "citations": [copy.deepcopy(citation)],
            "test_cases": [
                {
                    "conditions": "有魔晶",
                    "control": "无魔晶",
                    "observations": "事件时点",
                    "limits": "不证明所有目标",
                    "execution_status": "not_run",
                }
            ],
            **closed,
        }
        for i in (1, 7)
    ]
    packet = {
        "schema": module.SCHEMA,
        "purpose": module.PURPOSE,
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "scope": {"priority_rows": 1, "prior_rows_screened": 4, "engineering_queue_unchanged": 7},
        "inventory": inventory,
        "cases": cases,
        **closed,
    }
    return tmp_path, packet, {"rows": original}, inputs


def validate(sample):
    root, packet, continuity, inputs = sample
    return module.validate_dossier(
        packet, continuity=continuity, inputs=inputs, root=root, pins=EvidencePins()
    )


def test_complete_inventory_preserves_historical_approval_without_granting_target(sample):
    result = validate(sample)
    assert result["followup_rows"] == 2
    assert result["prior_followup_rows"] == 1
    assert result["screened_without_additional_specific_gap"] == 3
    assert result["runtime_tests_executed"] == result["formal_admitted_rows"] == 0
    assert (
        sample[1]["inventory"][0]["original_continuity_row"]["baseline_user_approved_for_patch"]
        is True
    )


@pytest.mark.parametrize("capability", module.CLOSED)
@pytest.mark.parametrize("where", ["packet", "inventory", "case"])
def test_no_capability_can_be_opened(sample, capability, where):
    document = (
        sample[1]
        if where == "packet"
        else sample[1]["inventory" if where == "inventory" else "cases"][0]
    )
    document[capability] = True
    with pytest.raises(ValueError, match="grant capabilities"):
        validate(sample)


@pytest.mark.parametrize(
    "mutation",
    [
        "omitted_prior",
        "omitted_priority",
        "duplicated_inventory",
        "wrong_origin",
        "skip_gap",
        "counter",
        "prior_binding",
        "historical_quote",
        "old_approval",
        "duplicate_case",
        "missing_case",
        "wrong_subject",
        "extra_row",
        "empty_evidence",
        "empty_citations",
        "runtime_pass",
        "missing_control",
        "batch_overlap",
        "queue_gap",
    ],
)
def test_missing_or_reinterpreted_evidence_is_rejected(sample, mutation):
    _, p, c, inputs = sample
    if mutation == "omitted_prior":
        p["inventory"].pop(1)
    elif mutation == "omitted_priority":
        p["inventory"].pop()
    elif mutation == "duplicated_inventory":
        p["inventory"].append(copy.deepcopy(p["inventory"][0]))
    elif mutation == "wrong_origin":
        p["inventory"][0]["origin"] = "priority49"
    elif mutation == "skip_gap":
        p["inventory"][-1]["followup_required"] = False
    elif mutation == "counter":
        p["scope"]["engineering_queue_unchanged"] = 0
    elif mutation == "prior_binding":
        inputs["batch1"]["rows"][0]["original_continuity_row"]["blockers"] = []
    elif mutation == "historical_quote":
        p["inventory"][0]["original_continuity_row"]["baseline_row"]["quotes"] = [
            "corrected silently"
        ]
    elif mutation == "old_approval":
        p["inventory"][0]["original_continuity_row"]["baseline_user_approved_for_patch"] = False
    elif mutation == "duplicate_case":
        p["cases"].append(copy.deepcopy(p["cases"][0]))
    elif mutation == "missing_case":
        p["cases"].pop()
    elif mutation == "wrong_subject":
        p["cases"][0]["subject"] = "hero7"
    elif mutation == "extra_row":
        p["cases"][0]["review_ids"].append("r2")
    elif mutation == "empty_evidence":
        p["cases"][0]["new_evidence_zh"] = " "
    elif mutation == "empty_citations":
        p["cases"][0]["citations"] = []
    elif mutation == "runtime_pass":
        p["cases"][0]["test_cases"][0]["execution_status"] = "passed"
    elif mutation == "missing_control":
        del p["cases"][0]["test_cases"][0]["control"]
    elif mutation == "batch_overlap":
        inputs["batch2"]["rows"] = copy.deepcopy(inputs["batch1"]["rows"])
    elif mutation == "queue_gap":
        c["rows"].append({"review_id": "uncovered", "review_lane": "engineering_review_required"})
    with pytest.raises(ValueError):
        validate(sample)


@pytest.mark.parametrize(
    "pointer",
    [
        "nested",
        "/nested/a~2b",
        "/nested/a~1b~0c/-1",
        "/nested/a~1b~0c/01",
        "/nested/a~1b~0c/2",
        "/absent",
    ],
)
def test_strict_pointer_failures(sample, pointer):
    sample[1]["cases"][0]["citations"][0]["pointer"] = pointer
    with pytest.raises(ValueError):
        validate(sample)


def test_bool_is_not_zero_in_cited_value(sample):
    citation = sample[1]["cases"][0]["citations"][0]
    citation.update(pointer="/flag", value=0)
    with pytest.raises(ValueError, match="value mismatch"):
        validate(sample)


def test_text_lines_preserve_duplicate_keys_and_positions(sample):
    root, p, _, _ = sample
    source = root / "script.txt"
    source.write_text('"bonus" "10"\n"bonus" "20"\n')
    p["cases"][0]["citations"] = [
        {
            "path": "script.txt",
            "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "kind": "text_lines",
            "start": 2,
            "end": 2,
            "lines": ['"bonus" "20"'],
        }
    ]
    validate(sample)
    p["cases"][0]["citations"][0]["start"] = 1
    with pytest.raises(ValueError, match="lines mismatch"):
        validate(sample)


@pytest.mark.parametrize("badpath", ["../source.json", "sub/../source.json", "/tmp/source.json"])
def test_citations_cannot_escape_canonical_root(sample, badpath):
    sample[1]["cases"][0]["citations"][0]["path"] = badpath
    with pytest.raises(ValueError):
        validate(sample)


def test_source_drift_is_rejected(sample):
    (sample[0] / "source.json").write_text("{}")
    with pytest.raises(ValueError, match="digest mismatch"):
        validate(sample)


def test_exact_lines_and_limits_required(sample):
    citation = sample[1]["cases"][0]["citations"][0]
    citation.update(kind="text_lines", start=True, end=1, lines=["x"])
    del citation["pointer"], citation["value"]
    with pytest.raises(ValueError, match="Invalid source lines"):
        validate(sample)


@pytest.mark.parametrize("drift_target", ["producer", "source"])
def test_reader_rebuilds_continuity_and_rejects_late_producer_drift(
    sample, monkeypatch, drift_target
):
    root, packet, continuity, inputs = sample
    for name in module.PRODUCER_FILES:
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(name)
    registered = {}
    for key, value in inputs.items():
        ref = write(root / f"{key}.json", value)
        registered[key] = (f"{key}.json", ref["sha256"])
    monkeypatch.setattr(module, "INPUTS", registered)
    packet["input_refs"] = {k: {"path": p, "sha256": h} for k, (p, h) in registered.items()}
    base = root / module.CONTINUITY_DIRECTORY
    cref = write(base / "continuity.json", continuity)
    rref = write(base / "receipt.json", {"used_files": {}})
    monkeypatch.setattr(module, "CONTINUITY_SHA256", cref["sha256"])
    monkeypatch.setattr(module, "RECEIPT_SHA256", rref["sha256"])
    calls = []

    def reader(*args, **kwargs):
        calls.append((args, kwargs))
        return continuity

    monkeypatch.setattr(module, "read_continuity", reader)
    attachment = {
        "subjects": copy.deepcopy(packet["cases"]),
        "screening": copy.deepcopy(packet["inventory"][:-1]),
    }
    aref = write(root / "attachment.json", attachment)
    packet["attachments"] = {"evidence": {**aref, "path": "attachment.json"}}
    packet["screening_inventory"] = {"attachment": "evidence", "pointer": "/screening"}
    for i, case in enumerate(packet["cases"]):
        case["source_case"] = {
            "attachment": "evidence",
            "pointer": f"/subjects/{i}",
            "sha256": module.canonical_sha256(attachment["subjects"][i]),
        }
    pref = write(root / "packet.json", packet)
    assert module.verify_followup(pref, repository_root=root)["status"] == "passed"
    assert calls[0][1]["target_patch"] == "7.42a"
    for key in ("new_evidence_zh", "candidate_revision_zh", "remaining_gap_zh"):
        value = packet["cases"][0][key]
        packet["cases"][0][key] = "changed but re-signed"
        changed = write(root / "changed.json", packet)
        with pytest.raises(ValueError, match="prose mismatch"):
            module.verify_followup(changed, repository_root=root)
        packet["cases"][0][key] = value
    original_validate = module.validate_dossier

    def mutate(*args, **kwargs):
        result = original_validate(*args, **kwargs)
        (
            root / (module.PRODUCER_FILES[0] if drift_target == "producer" else "source.json")
        ).write_text("changed")
        return result

    monkeypatch.setattr(module, "validate_dossier", mutate)
    with pytest.raises(ValueError, match="changed before publication"):
        module.verify_followup(pref, repository_root=root)


@pytest.mark.parametrize("kwargs", [{"target_patch": "7.42"}, {"purpose": "training"}])
def test_unsupported_use_fails_before_read(tmp_path, kwargs):
    with pytest.raises(ValueError, match="Unsupported"):
        module.verify_followup({}, repository_root=tmp_path, **kwargs)


@pytest.mark.parametrize(
    "key,value",
    [("runtime_verified", True), ("formal_use_allowed", True), ("observed_result", "passed")],
)
def test_extra_runtime_claims_rejected(sample, key, value):
    sample[1]["cases"][0]["test_cases"][0][key] = value
    with pytest.raises(ValueError, match="Unexpected test claim"):
        validate(sample)


def test_supporting_scan_inventory_is_not_ignored(tmp_path):
    p = tmp_path / "uncited_scan.json"
    ref = write(p, {"id": 7})
    document = {"used_files": {"uncited_scan.json": ref["sha256"]}}
    pins = EvidencePins()
    module.verify_supporting_document(document, root=tmp_path, pins=pins)
    assert str(p) in pins.inventory
    p.write_text("{}")
    with pytest.raises(ValueError, match="changed before publication"):
        pins.verify()


def test_nested_supporting_citation_is_rechecked(sample):
    root, packet, _, _ = sample
    citation = copy.deepcopy(packet["cases"][0]["citations"][0])
    citation["value"] = 3
    with pytest.raises(ValueError, match="value mismatch"):
        module.verify_supporting_document(
            {"errata": [{"citation": citation}]}, root=root, pins=EvidencePins()
        )


@pytest.mark.parametrize("key", ["source_inventory", "source_files_read", "scanned_files"])
@pytest.mark.parametrize("bad", ["omitted", [], [{"path": "missing.json"}], [{"sha256": "0" * 64}]])
def test_incomplete_declared_lists_cannot_silently_skip(sample, key, bad):
    with pytest.raises(ValueError):
        module.verify_supporting_document({key: bad}, root=sample[0], pins=EvidencePins())


def test_normalize_test_keeps_steps_and_runtime_prerequisite():
    source = {
        "conditions_zh": ["condition"],
        "control_zh": ["control"],
        "steps_zh": ["step"],
        "runtime_prerequisite_zh": "exact build",
        "record_fields": ["event"],
        "inference_limit_zh": ["limit"],
        "execution_status": "planned_not_executed",
    }
    result = module.normalize_test(source)
    assert result["conditions"] == "condition\nstep\nexact build"
    assert result["execution_status"] == "not_run"


@pytest.mark.parametrize("mutation", [None, "omit", "found", "hero"])
def test_identity_scan_reconstructs_complete_manifest(tmp_path, mutation):
    base = tmp_path / "knowledge/hero-capabilities/snapshots/2026-12-01"
    refs, records = [], []
    for language in ("english", "schinese"):
        file = f"sources/hero-1-{language}.json"
        ability = {"name": "ordinary", "id": 1888 if mutation == "found" else 1}
        reference = write(
            base / file,
            {
                "result": {
                    "data": {
                        "heroes": [
                            {"id": 1961 if mutation == "hero" else 1, "abilities": [ability]}
                        ]
                    }
                }
            },
        )
        refs.append({**reference, "path": str((base / file).relative_to(tmp_path))})
        records.append({"file": file, "sha256": reference["sha256"]})
    manifest = write(base / "manifest.json", {"heroes": 1, "records": records})
    refs.append({**manifest, "path": str((base / "manifest.json").relative_to(tmp_path))})
    doc = {
        "source_inventory": refs,
        "identity_search_audit": {
            "api_files_scanned": 2,
            "searched_ability_names": [
                "abyssal_underlord_portal_warp",
                "lone_druid_spirit_bear_summon_druid",
            ],
            "searched_numeric_ids": [1888, 1961],
            "matching_numeric_or_named_subability_records": [],
            "numeric_identity_resolved": False,
        },
    }
    if mutation == "omit":
        refs.pop(0)
    if mutation:
        with pytest.raises(ValueError):
            module.verify_identity_scan(doc, root=tmp_path, pins=EvidencePins())
    else:
        pins = EvidencePins()
        module.verify_identity_scan(doc, root=tmp_path, pins=pins)
        assert len(pins.inventory) == 3
