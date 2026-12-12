"""Synthetic 006 registration, 005 pair pinning and capture recovery."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from test_carry_attribution_bindings import capture, source

from dota_items.storage import digest, file_hash, read_json, write_json
from dota_items.workflow import carry_clock as study
from scripts import capture_carry_clock as cli

DEV = [41, 42]
NEW = [101, 102]


def previous_release(registry, monkeypatch):
    previous = study.attribution
    old = registry.parent / "005"
    monkeypatch.setattr(previous, "ROOT", old)
    monkeypatch.setattr(previous, "protocol", lambda: {"plan": "005.json"})
    monkeypatch.setattr(previous, "version", lambda: "005-code")
    monkeypatch.setattr(study.calibration, "load", lambda _: {"frozen": "004"})
    first = {"matches": [{"match_id": 43}, {"match_id": 44}]}
    write_json(registry / "projectile-flight-plan-001.json", first)
    plan = {
        "previous_plan_sha256": [digest(first), "002", "003", "004"],
        "cloud_smoke_excluded": [49],
        "sources_sha256": "source",
        "matches": [{"match_id": 48}],
    }
    write_json(registry / "005.json", plan)
    monkeypatch.setattr(previous, "PLAN", digest(plan))
    binding = {
        "calibration_release_sha256": digest({"frozen": "004"}),
        "code_sha256": "005-code",
        "capabilities_sha256": "descriptor",
        "v6_release_sha256": "002",
        "prior_release_sha256": "003",
        "development": {str(m): digest(m) for m in DEV},
    }
    games = {}
    for mid in DEV:
        endpoint = {"match_id": mid, "binding": {"split": "development", "match_id": mid}}
        sha = study.prior.pack(study._endpoint_path(mid), endpoint)
        games[str(mid)] = {"endpoints_sha256": sha}
    report = {
        "schema": "carry-attribution-evaluation/1",
        "binding": binding,
        "receipts": binding["development"],
        "matches": games,
        "split": "development",
    }
    freeze = {
        "schema": "carry-attribution-freeze/1",
        "binding": binding,
        "report_sha256": digest(report),
    }
    folder = old / "experiment"
    write_json(folder / "development.json", report)
    write_json(folder / "frozen.json", freeze)
    write_json(folder / "freeze-receipt.json", {"sha256": digest(freeze)})
    return plan, digest(freeze)


@pytest.fixture
def root(tmp_path, monkeypatch):
    folder, registry = tmp_path / "006", tmp_path / "registry"
    monkeypatch.setattr(study.base, "REGISTRY", registry)
    monkeypatch.setattr(study.base, "matches", {"development": DEV, "validation": [45]}.__getitem__)
    monkeypatch.setattr(study.prior, "matches", {"validation": [46]}.__getitem__)
    monkeypatch.setattr(study.calibration, "matches", {"validation": [47]}.__getitem__)
    monkeypatch.setattr(study, "is_holdout", lambda mid: mid == 50)
    monkeypatch.setattr(study.base, "capture_version", lambda: "fixture-capture")
    monkeypatch.setattr(study.calibration, "source_version", lambda: "native-source")
    monkeypatch.setattr(study, "version", lambda: "fixture-code")
    monkeypatch.setattr(cli, "capture", capture)
    monkeypatch.setattr(cli, "ProcessPoolExecutor", ThreadPoolExecutor)
    old, stamp = previous_release(registry, monkeypatch)
    protocol = {"plan": "006.json", "attribution_release_sha256": stamp}
    write_json(registry / "carry-clock-protocol-006.json", protocol)
    monkeypatch.setattr(study, "PROTOCOL", digest(protocol))
    rows, checks, entries = zip(*(source(folder, m) for m in NEW), strict=True)
    plan = {
        **old,
        "schema": "carry-clock-plan/6",
        "previous_plan_sha256": [*old["previous_plan_sha256"], digest(old)],
        "matches": rows,
        "availability_checks": checks,
    }
    write_json(registry / protocol["plan"], plan)
    write_json(folder / "plan.json", plan)
    monkeypatch.setattr(study, "PLAN", digest(plan))
    summary = {
        "schema": "carry-clock-download-inventory/1",
        "plan_sha256": study.PLAN,
        "sources_sha256": plan["sources_sha256"],
        "matches": entries,
        "bytes_by_split": {"validation": sum(r["size_bytes"] for r in entries)},
    }
    write_json(folder / "download-summary.json", summary)
    return folder


def report(root):
    binding = study.binding(root)
    return {
        "schema": "carry-clock-evaluation/1",
        "split": "development",
        "frozen_sha256": None,
        "binding": binding,
        "receipts": binding["development"].copy(),
        "matches": {str(m): {} for m in DEV},
    }


def test_development_only_uses_fixed_assignments(root, monkeypatch):
    monkeypatch.setattr(study.calibration, "read_game", lambda *args: args)
    monkeypatch.setattr(study.calibration, "inventory", lambda *args: args)
    assert study.read_game(root, 41, None) == (study.calibration.ROOT, 41, None)
    assert study.inventory(root, "development") == (study.calibration.ROOT, "development")
    assert study.development_endpoints(41)["match_id"] == 41
    for mid in [48, 101, 41.0]:
        with pytest.raises(ValueError):
            study.development_endpoints(mid)
        with pytest.raises(ValueError):
            study.read_game(root, mid, None)
    study._endpoint_path(41).write_bytes(study._endpoint_path(42).read_bytes())
    with pytest.raises(ValueError, match="compressed"):
        study.development_endpoints(41)
    with pytest.raises(ValueError, match="endpoints"):
        study.binding(root)


@pytest.mark.parametrize("bad", [*range(41, 51), True, -1, 102, 100.5, "split", "limit", "source"])
def test_disjointness_even_if_a_changed_plan_is_resealed(root, bad, monkeypatch):
    path = study.base.REGISTRY / study.protocol()["plan"]
    plan = read_json(path)
    if bad == "split":
        plan["matches"][0]["split"] = "development"
    elif bad == "limit":
        plan["matches"] = [{"match_id": m, "split": "validation"} for m in range(101, 138)]
    elif bad == "source":
        plan["previous_plan_sha256"].pop()
    else:
        plan["matches"][0]["match_id"] = bad
    write_json(path, plan)
    with pytest.raises(ValueError, match="registration"):
        study.matches("validation")
    monkeypatch.setattr(study, "PLAN", file_hash(path))
    with pytest.raises(ValueError, match="independent"):
        study.matches("validation")


def test_no_capture_before_release_or_for_other_games(root, monkeypatch):
    monkeypatch.setattr(cli, "ProcessPoolExecutor", lambda **_: pytest.fail("unexpected dispatch"))
    with pytest.raises(FileNotFoundError):
        cli.collect(root, "validation", 2)
    for selection in ([41], [48], [101, 101], [], [101.0]):
        with pytest.raises(ValueError):
            cli.collect(root, "validation", 1, selection)
    with pytest.raises(ValueError):
        cli.collect(root, "development", 1)
    with pytest.raises(FileNotFoundError):
        cli.extract(101, root=root, freeze="not a freeze")
    assert not (root / "evidence").exists()


def test_empty_registered_cohort_has_no_synthetic_capture(root, monkeypatch):
    path = study.base.REGISTRY / study.protocol()["plan"]
    plan = {**read_json(path), "matches": [], "availability_checks": []}
    write_json(path, plan)
    write_json(root / "plan.json", plan)
    monkeypatch.setattr(study, "PLAN", digest(plan))
    summary = root / "download-summary.json"
    write_json(
        summary,
        {
            **read_json(summary),
            "plan_sha256": study.PLAN,
            "matches": [],
            "bytes_by_split": {"validation": 0},
        },
    )
    study.save(root, report(root))
    monkeypatch.setattr(cli, "ProcessPoolExecutor", lambda **_: pytest.fail("unexpected dispatch"))
    cli.collect(root, "validation", 1)
    assert study.inventory(root, "validation") == {}


@pytest.mark.parametrize("bad", ["matches", "receipts", "split", "binding", "frozen_sha256"])
def test_partial_or_cross_partition_reports_rejected(root, bad):
    data = report(root)
    if bad in ("matches", "receipts"):
        del data[bad]["41"]
    elif bad == "binding":
        data[bad]["development"]["41"] = "changed"
    else:
        data[bad] = "validation"
    with pytest.raises(ValueError, match="Incomplete"):
        study.save(root, data)
    assert not (root / "experiment").exists()


@pytest.mark.parametrize(
    "bad",
    [
        "code",
        "004",
        "005-code",
        "005-report",
        "005-pairs",
        "availability",
        "metadata",
        "downloads",
        "archive",
        "inventory",
        "plan",
        "receipt",
        "report",
    ],
)
def test_changed_inputs_block_recovery_before_any_decode(root, bad, monkeypatch):
    study.save(root, report(root))
    if bad == "code":
        monkeypatch.setattr(study, "version", lambda: "changed")
    elif bad == "004":
        monkeypatch.setattr(study.calibration, "load", lambda _: {})
    elif bad == "005-code":
        monkeypatch.setattr(study.attribution, "version", lambda: "changed")
    elif bad == "005-report":
        write_json(study.attribution.ROOT / "experiment/development.json", {})
    elif bad == "005-pairs":
        study._endpoint_path(41).write_bytes(b"changed")
    elif bad == "archive":
        (root / "demos/101.dem.bz2").write_bytes(b"BZh9 changed")
    elif bad in {"metadata", "availability", "downloads"}:
        path = root / bad / "101.json"
        write_json(path, {**read_json(path), "changed": True})
    elif bad == "inventory":
        path = root / "download-summary.json"
        summary = read_json(path)
        summary["matches"].reverse()
        write_json(path, summary)
    elif bad == "plan":
        write_json(root / "plan.json", {})
    elif bad == "report":
        write_json(root / "experiment/development.json", {})
    else:
        write_json(root / "experiment/freeze-receipt.json", {"sha256": "wrong"})
    monkeypatch.setattr(cli, "capture", lambda *_: pytest.fail("unexpected capture"))
    with pytest.raises(ValueError):
        cli.collect(root, "validation", 2)
    assert not (root / "evidence").exists()


def test_roundtrip_native_binding_partial_recovery_and_cross_release_rejection(root, monkeypatch):
    data = report(root)
    release = study.save(root, data)
    assert study.save(root, data) == study.load(root) == release
    stamp = digest(release)
    cli.collect(root, "validation", 1, [101])
    with pytest.raises(FileNotFoundError):
        study.inventory(root, "validation")
    lane, native = study.read_game(root, 101, stamp)
    assert lane["binding"] == native["binding"]
    assert lane["binding"]["frozen_model_sha256"] == stamp
    assert lane["binding"]["protocol_sha256"] == study.PROTOCOL
    with pytest.raises(ValueError, match="Incorrect"):
        study.read_game(root, 101, digest("different release"))
    cli.collect(root, "validation", 2)
    inventory = study.inventory(root, "validation")
    assert set(inventory) == {"101", "102"}
    monkeypatch.setattr(cli, "capture", lambda *_: pytest.fail("second decode"))
    cli.collect(root, "validation", 2)
    assert inventory == study.inventory(root, "validation")
    _, receipt = study.calibration.paths(root, "validation", 101)
    changed = read_json(receipt)
    changed["binding"]["protocol_sha256"] = "005"
    write_json(receipt, changed)
    with pytest.raises(ValueError, match="receipt"):
        study.inventory(root, "validation")


@pytest.mark.parametrize("bad", ["clock", "identity", "program", "archive"])
def test_capture_rechecks_clock_identity_and_source_before_writing(root, bad, monkeypatch):
    stamp = digest(study.save(root, report(root)))

    def changed(demo, m, scratch):
        lane, native = capture(demo, m, scratch)
        if bad == "clock":
            native["interval_s"] += 0.5
        elif bad == "identity":
            lane["identity"] = native["identity"] = {"match_id": 102}
        elif bad == "program":
            monkeypatch.setattr(study, "version", lambda: "other")
        else:
            demo.write_bytes(b"BZh9 changed")
        return lane, native

    monkeypatch.setattr(cli, "capture", changed)
    with pytest.raises(ValueError):
        cli.extract(101, root=root, freeze=stamp)
    assert all(not p.exists() for p in study.calibration.paths(root, "validation", 101))


@pytest.mark.parametrize("component", ["native", "lane"])
def test_corrupt_partial_or_complete_files_never_reused(root, component):
    stamp = digest(study.save(root, report(root)))
    cli.collect(root, "validation", 1)
    native, receipt = study.calibration.paths(root, "validation", 101)
    path = native if component == "native" else root / "evidence/validation/101.json.zst"
    path.write_bytes(path.read_bytes() + b"changed")
    with pytest.raises(ValueError):
        study.inventory(root, "validation")
    with pytest.raises(ValueError):
        study.read_game(root, 101, stamp)
    receipt.unlink()
    with pytest.raises(FileExistsError):
        cli.extract(101, root=root, freeze=stamp)
    assert not receipt.exists()
