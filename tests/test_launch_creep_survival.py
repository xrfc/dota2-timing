import json

import pytest

from dota_items.data import launch_creep_survival as calibration


def records(offset=0):
    result = []
    for i in range(60):
        dead = i % 2 == 0
        result.append(
            dict(
                shot_id=i,
                anchor_hp=(10 if dead else 90),
                anchor_max_hp=100,
                anchor_life_state=0,
                label=("dead" if dead else "alive"),
                reason=("confirmed_death" if dead else "alive_at_or_just_after_horizon"),
                launch_tick=100,
                evidence_tick=115,
                anchor_clock_tick=100 + offset,
                evidence_clock_tick=115 + offset,
                evidence_hp=0 if dead else 88,
                previous_clock_tick=114 + offset,
                previous_packet_tick=114,
                previous_hp=50,
                previous_life_state=0,
                evidence_life_state=1 if dead else 0,
            )
        )
    return result


def match(rows, build=7000):
    item, pairs = calibration.summarize(rows, calibration.protocol())
    return item | {"build": build}, pairs


def test_hp_boundary_unknowns_evidence_and_missing_predictor():
    rows = records()[:4]
    rows[0].update(anchor_hp=1, anchor_max_hp=8)
    rows[1].update(anchor_hp=1, anchor_max_hp=4)
    rows[2]["anchor_max_hp"] = None
    rows[3].update(label="unknown", reason="clock_gap")
    summary, x = match(rows)
    assert x == [(0, 1), (1, 0)] and summary["usable_fraction"] == 0.5
    assert summary["unknown_labels"] == 1 and summary["negative"] == summary["positive"] == 1
    assert summary["excluded_reasons"] == {
        "clock_gap": 1,
        "invalid_or_missing_launch_hp_fraction": 1,
    }
    rows[0]["evidence_clock_tick"] = 116
    with pytest.raises(ValueError):
        match(rows)


def test_survival_can_span_horizon_only_with_previous_observation():
    shot = next(r for r in records() if r["label"] == "alive")
    shot.update(evidence_tick=116, evidence_clock_tick=116, previous_clock_tick=114)
    assert match([shot])[0]["usable"] == 1
    shot["previous_clock_tick"] = 112
    with pytest.raises(ValueError):
        match([shot])
    shot = next(r for r in records() if r["label"] == "dead")
    shot.update(evidence_tick=100, evidence_clock_tick=100)
    with pytest.raises(ValueError):
        match([shot])


def test_development_support_signal_and_out_of_match_baseline():
    spec = calibration.protocol()
    baseline = calibration.fit([match(records())], spec)
    assert baseline["constant_probability"] == 0.5
    assert baseline["probabilities"][0] == 31 / 32
    assert baseline["probabilities"][1] == 0.5
    assert calibration.evaluate([match(records()) for _ in range(3)], spec)["passed"]
    # One small match has neutral macro handling but fails the predeclared support gate.
    group = [match(records()), match(records()), match(records()[:6])]
    unsupported = calibration.evaluate(group, spec)
    assert not unsupported["passed"] and unsupported["macro_over_measurable_matches"] is None
    flat = records()
    for r in flat:
        r["anchor_hp"] = 30
    assert calibration.evaluate([match(flat)] * 3, spec)["brier_wins"] == 0
    # For a skewed third match, the comparator must still fit only the other two.
    skew = [r for r in records() if r["label"] == "dead" or r["shot_id"] < 20]
    report = calibration.evaluate([match(records()), match(records()), match(skew)], spec)
    assert report["matches"][2]["constant"]["brier"] == 0.25


def test_equal_match_metrics_and_ece():
    assert calibration.scores([(0, 0), (0.2, 1), (1, 1)])["ece"] == pytest.approx(0.8 / 3)
    spec = calibration.protocol()
    rows = [match(records()[:30]), match(records())]
    rows[0][1][0] = (3, 1)
    out = calibration.evaluate(rows, spec, calibration.fit([match(records())], spec))
    one, two = out["matches"]
    assert out["macro_over_measurable_matches"]["hp"]["brier"] == pytest.approx(
        (one["hp"]["brier"] + two["hp"]["brier"]) / 2
    )


def test_validation_cannot_read_without_reproduced_freeze(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="missing"):
        calibration.validate(tmp_path)
    (tmp_path / calibration.MODEL).parent.mkdir(parents=True)
    (tmp_path / calibration.MODEL).write_text(json.dumps({"forged": True}))
    monkeypatch.setattr(calibration, "registered_development", lambda _: (None, {"correct": True}))

    def forbidden(*args):
        pytest.fail("validation was accessed")

    monkeypatch.setattr(calibration, "read_group", forbidden)
    with pytest.raises(ValueError, match="differs"):
        calibration.validate(tmp_path)


def test_parser_identity_portable_only_for_installation_paths():
    engine = dict(
        parser={"manifest_sha256": "p", "compat_path": "/old"},
        dependencies={"gem-dota": "build"},
        python="3.12",
        sources_sha256={"capture": "1"},
    )
    original = calibration.producer_digest({"producer": engine})
    engine["parser"]["compat_path"] = "/copy"
    assert calibration.producer_digest({"producer": engine}) == original
    engine["sources_sha256"]["capture"] = "2"
    assert calibration.producer_digest({"producer": engine}) != original


def test_successful_freeze_and_single_model_for_every_validation_match(tmp_path, monkeypatch):
    spec = calibration.protocol()

    def group(_root, _spec, split, freeze_hash=None):
        out = []
        for mid in spec[split + "_ids"]:
            summary, pairs = match(records())
            summary.update(
                match_id=mid, observations_sha256=f"synthetic-{mid}", producer_sha256="engine"
            )
            out.append((summary, pairs))
        if split == "validation":
            assert freeze_hash == calibration.file_hash(tmp_path / calibration.MODEL)
        return out

    monkeypatch.setattr(calibration, "read_group", group)
    assert calibration.develop(tmp_path)["passed"]
    frozen = calibration.verify_freeze(tmp_path)
    assert frozen["development_ids"] == spec["development_ids"]
    result = calibration.validate(tmp_path)
    assert result["passed"] and result["brier_wins"] == 6
    # Resuming the same file is byte-preserving.
    assert calibration.validate(tmp_path) == result
