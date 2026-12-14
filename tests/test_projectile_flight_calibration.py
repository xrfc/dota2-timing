import copy
import hashlib
import json
from pathlib import Path

import pytest

from dota_items.data.projectile_flight_calibration import (
    PROTOCOL_SHA,
    errors_for_match,
    evaluate,
    fit_development,
    observed_match,
)

PROTOCOL_FILE = (
    Path(__file__).resolve().parents[1] / "configs/replay/projectile-flight-calibration-v1.json"
)
PROTOCOL = json.loads(PROTOCOL_FILE.read_text())


def match(i, pairs):
    shots = [
        {
            "status": "paired_destroy",
            "handle": j,
            "launch_tick": 10 + j,
            "destroy_tick": 20 + j,
            "shot_id": j,
            "speed": 100.0,
            "distance": raw * 100,
            "predicted_elapsed_s": raw,
            "destroy_elapsed_s": elapsed,
        }
        for j, (raw, elapsed) in enumerate(pairs)
    ]
    return {
        "schema": "projectile-flight-observations/1",
        "match_id": i,
        "build": 7024,
        "archive_sha256": f"{i:064x}",
        "shots": shots,
    }


def test_locked_protocol_and_fit_weights_matches_equally():
    assert hashlib.sha256(PROTOCOL_FILE.read_bytes()).hexdigest() == PROTOCOL_SHA
    dx = [
        observed_match(match(1, [(0.25, 0.50)] * 100), 1),
        observed_match(match(2, [(0.25, 0.25)]), 2),
    ]
    assert fit_development(dx) == {"bias_s": 0.125, "constant_s": 0.375}


def test_ambiguous_and_unpredictable_shots_remain_in_denominator():
    data = match(1, [(0.1, 0.2)] * 4)
    data["shots"][1]["status"] = "untraced"
    data["shots"][2]["speed"] = None
    data["shots"][3]["damage_elapsed_s"] = 0.12
    data["shots"][3]["status"] = "damage_only"
    row, pairs = observed_match(data, 1)
    assert row["usable_fraction"] == 0.25 and len(pairs) == 1
    assert row["status_counts"] == {"paired_destroy": 2, "untraced": 1, "damage_only": 1}
    with pytest.raises(ValueError, match="Repeated"):
        observed_match(dict(data, shots=[data["shots"][0]] * 2), 1)
    data["shots"][0]["predicted_elapsed_s"] = 9.0
    with pytest.raises(ValueError, match="disagrees"):
        observed_match(data, 1)


def test_no_validation_refit_no_pooling_and_gate_failures():
    pairs = [(0.2, 0.25), (0.5, 0.55)] * 10
    development = [observed_match(match(i, pairs), i) for i in range(1, 5)]
    validation = [observed_match(match(i, pairs), i) for i in range(5, 11)]
    model = fit_development(development)
    rows = [row for row, _ in development]
    assert (
        evaluate(PROTOCOL, model, rows, validation)["engineering_comparison"]
        == "meets_registered_gates"
    )
    different = [(0.2, 0.2)] * 20
    # Five good matches cannot conceal an independent sixth-match loss.
    scores = evaluate(
        PROTOCOL, model, rows, [*validation[:-1], observed_match(match(10, different), 10)]
    )
    assert "no_mae_win_vs_raw:10" in scores["reasons"]
    assert (
        evaluate(PROTOCOL, model, rows, validation[:-1])["engineering_comparison"]
        == "did_not_qualify"
    )
    with pytest.raises(ValueError, match="overlap"):
        evaluate(PROTOCOL, model, rows, development)
    altered = copy.deepcopy(validation)
    altered[-1][0]["archive_sha256"] = rows[0]["archive_sha256"]
    with pytest.raises(ValueError, match="reused"):
        evaluate(PROTOCOL, model, rows, altered)


def test_tail_and_missingness_gate():
    row, _ = observed_match(match(36, []), 36)
    assert (
        "insufficient_coverage:36"
        in evaluate(PROTOCOL, {"bias_s": None, "constant_s": None}, [], [(row, [])])["reasons"]
    )
    scores = errors_for_match([(0, 0.01)] * 8 + [(0, 0.9)] * 2, {"bias_s": 0.01, "constant_s": 0.5})
    assert scores["calibrated"]["p90_s"] == 0.89


def test_missing_endpoints_freeze_no_model_and_never_open_validation(tmp_path, monkeypatch):
    import runpy

    root = PROTOCOL_FILE.parents[2]
    run = runpy.run_path(str(root / "scripts/calibrate_projectile_flights.py"))["run"]
    monkeypatch.setitem(
        run.__globals__, "producer", lambda *a, **kw: {"parser": {"schema": "fixture"}}
    )
    plan_bytes = (root / "configs/replay/projectile-flight-plan-001.json").read_bytes()
    (tmp_path / "plan.json").write_bytes(plan_bytes)
    for name in ("downloads", "observations", "demos"):
        (tmp_path / name).mkdir()
    for entry in json.loads(plan_bytes)["matches"]:
        mid = entry["match_id"]
        path = tmp_path / "observations" / f"{mid}.json"
        if entry["split"] == "validation":
            # Reading validation would raise a JSON decode error.
            path.write_text("unopened validation fixture")
            continue
        d = match(mid, [])
        archive_bytes = str(mid).encode()
        (tmp_path / "demos" / f"{mid}.dem.bz2").write_bytes(archive_bytes)
        d["archive_sha256"] = hashlib.sha256(archive_bytes).hexdigest()
        extractor = hashlib.sha256(
            (root / "src/dota_items/sources/projectile_flights.py").read_bytes()
        ).hexdigest()
        d.update(
            coverage={"eligible_launches": 0, "statuses": {}},
            extractor_sha256=extractor,
            producer={"parser": {"schema": "fixture"}},
        )
        path.write_text(json.dumps(d))
        (tmp_path / "downloads" / f"{mid}.json").write_text(
            json.dumps(
                {"match_id": mid, "sha256": d["archive_sha256"], "size_bytes": len(archive_bytes)}
            )
        )
    result = run("coverage", tmp_path)
    assert result["observed_development_matches"] == 4 and not result["fit_eligible"]
    with pytest.raises(ValueError, match="Development fit gate failed"):
        run("fit", tmp_path)
    with pytest.raises(ValueError, match="Development fit gate failed"):
        run("evaluate", tmp_path)
    assert not (tmp_path / "fit.json").exists()
    assert not (tmp_path / "validation.json").exists()
    (tmp_path / "demos" / f"{9133148857}.dem.bz2").write_bytes(b"corruption")
    with pytest.raises(ValueError, match="Physical replay archive differs"):
        run("coverage", tmp_path)


def test_proxy_join_preserves_unobserved_launches_and_uses_the_distinct_proxy_clock():
    from dota_items.data.projectile_flight_calibration import proxy_pairs

    launch = {
        "shot_id": 1,
        "source_id": "a",
        "target_id": "b",
        "launch_tick": 10,
        "distance": 25,
        "speed": 100,
        "predicted_elapsed_s": 0.25,
        "destroy_elapsed_s": None,
    }
    second = {**launch, "shot_id": 2}
    rows = [
        {**launch, "damage_proxy_tick": 21, "damage_proxy_elapsed_s": 11 / 30},
        {**second, "damage_proxy_tick": None, "damage_proxy_elapsed_s": None},
    ]
    report = {"coverage": {"eligible_launches": 2, "single_supported_proxy": 1}, "shots": rows}
    assert proxy_pairs([launch, second], report) == (1, [(0.25, 11 / 30)])
    rows[0]["target_id"] = "different creep"
    with pytest.raises(ValueError, match="different launch"):
        proxy_pairs([launch, second], report)


def test_frozen_fit_before_validation_and_corrupt_producer_rejected(tmp_path, monkeypatch):
    import runpy

    root = PROTOCOL_FILE.parents[2]
    cli = runpy.run_path(str(root / "scripts/calibrate_projectile_flights.py"))
    run = cli["run"]
    engine = {"parser": {"schema": "fixture"}, "sources_sha256": {"test": "a" * 64}}
    monkeypatch.setitem(run.__globals__, "producer", lambda *a, **kw: engine)
    plan_path = root / "configs/replay/projectile-flight-plan-001.json"
    (tmp_path / "plan.json").write_bytes(plan_path.read_bytes())
    for name in ("downloads", "observations", "demos"):
        (tmp_path / name).mkdir()
    entries = json.loads(plan_path.read_bytes())["matches"]

    def write_split(split):
        for entry in entries:
            if entry["split"] != split:
                continue
            mid = entry["match_id"]
            data = match(mid, [(0.2, 0.25), (0.5, 0.55)] * 10)
            archive = str(mid).encode()
            (tmp_path / "demos" / f"{mid}.dem.bz2").write_bytes(archive)
            sha = hashlib.sha256(archive).hexdigest()
            data.update(
                archive_sha256=sha,
                producer=engine,
                coverage={"eligible_launches": 20, "statuses": {"paired_destroy": 20}},
                extractor_sha256=hashlib.sha256(cli["EXTRACTOR"].read_bytes()).hexdigest(),
            )
            (tmp_path / "downloads" / f"{mid}.json").write_text(
                json.dumps({"match_id": mid, "sha256": sha, "size_bytes": len(archive)})
            )
            (tmp_path / "observations" / f"{mid}.json").write_text(json.dumps(data))

    write_split("development")
    fit = run("fit", tmp_path)
    write_split("validation")
    grade = run("evaluate", tmp_path)
    assert grade["status"] == "meets_registered_gates"
    report = json.loads(Path(grade["report"]).read_text())
    assert report["fit_sha256"] == fit["fit_sha256"]
    first = tmp_path / "observations" / f"{entries[0]['match_id']}.json"
    data = json.loads(first.read_bytes())
    data["producer"]["sources_sha256"]["test"] = "bogus"
    first.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="producer differs"):
        run("evaluate", tmp_path)
