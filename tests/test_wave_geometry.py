"""The two opening cohorts cannot substitute for one another."""

from collections import Counter

import pytest

from dota_items.workflow import wave_geometry as run


def test_public_only_report_requires_no_replay_or_private_predictions(monkeypatch):
    def no_private(*args, **kwargs):
        pytest.fail("Public replay tried to open a private study")

    monkeypatch.setattr(run.archive, "historical_matches", no_private)
    monkeypatch.setattr(run.archive, "wave", no_private)
    report = run.public()
    assert report["matches"] == 30 and report["real_fits"] == 0
    assert [r["scored"] for r in report["phases"].values()] == [198, 185, 72]
    assert report["phases"]["2"]["unknown"] == 43
    assert run.verify("public", report)["matches"] == 30
    report["overall"]["scored"] -= 1
    with pytest.raises(ValueError, match="differs"):
        run.verify("public", report)


def test_metric_reconciliation_uses_only_public_summaries(monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail("No per-game or private data may enter this report")

    monkeypatch.setattr(run.archive, "historical_matches", refuse)
    monkeypatch.setattr(run.archive, "wave", refuse)
    result = run.metrics()
    assert result["real_fits"] == 0 and result["development_only"] is True
    assert result["sources"] == {"pilot": run.PILOT, "ablation": run.ABLATION}
    assert run.verify("metrics", result)["matches"] == 30
    result["calibrations"] += 1
    with pytest.raises(ValueError, match="differs"):
        run.verify("metrics", result)


def test_bad_public_source_fails_early(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    folder = tmp_path / "docs/acceptance"
    folder.mkdir(parents=True)
    (folder / "lane-forecast-pilot-001.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="changed"):
        run.public()
    with pytest.raises(ValueError, match="changed"):
        run.metrics()


def test_history_requires_the_whole_development_roster(monkeypatch):
    monkeypatch.setattr(run.archive, "historical_matches", lambda: list(range(139)))
    with pytest.raises(ValueError, match="140"):
        run.historical()
    for value in (True, 0, -1, 5):
        with pytest.raises(ValueError, match="workers"):
            run.historical(value)


def test_forecast_precedes_reveal_and_requires_identical_evidence(monkeypatch):
    calls = []

    def inputs(mid, *, followup):
        calls.append("followup" if followup else "before")
        return {}, {"source": followup}, {}, set()

    def forecast(mid, views, inventory):
        calls.append("predict")
        return [], Counter()

    monkeypatch.setattr(run.archive, "wave", inputs)
    monkeypatch.setattr(run.cases, "blind_wave", forecast)
    with pytest.raises(ValueError, match="between passes"):
        run._match(1)
    assert calls == ["before", "predict", "followup"]


def test_no_cross_cohort_verification():
    with pytest.raises(ValueError):
        run.verify("historical", run.public())
    with pytest.raises(ValueError):
        run.verify("both", {})
