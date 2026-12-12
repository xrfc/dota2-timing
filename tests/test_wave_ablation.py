"""Synthetic stage checks. No local match data required."""

from copy import deepcopy

import pytest
from test_wave_ablation_sides import sample

from dota_items.modeling.awareness import wave_ablation as model
from dota_items.storage import digest, read_json, write_json
from dota_items.workflow import wave_ablation as study


def fake_rows(plan):
    # Align each scoring row with the shuffled-independent training split.
    rows = []
    for mid in range(1, 11):
        for team in (2, 3):
            for j in range(4):
                label = None if j == 3 else (mid + team + j) % 3
                row = sample(
                    mid,
                    team,
                    label,
                    t=40 + 30 * j,
                    distance=(j - 1) * 450,
                    baseline=1,
                    probability=[0.2, 0.3, 0.5],
                )
                row["state"].update(
                    state_time=row["t"],
                    state_actor_distance=100 + mid,
                    state_static_distance=200 + team * j,
                    state_hp_gap=0.5 * j - 1,
                )
                rows.append(row)
    known = model._eligible(rows)
    for f in range(5):
        test = [r for r in known if r["fold"] == f]
        train = [r for r in known if r["fold"] != f]
        proba, _ = model._one_fold(train, test, plan["groups"]["A0"], 2000)
        for row, p in zip(test, proba, strict=True):
            row["scores"]["lr_state"] = p
    return rows


@pytest.fixture
def experiment():
    plan = study.protocol()
    plan["evaluation"]["draws"] = 30
    return fake_rows(plan), plan


def test_plan_covers_exact_single_deletions_and_dependent_distance_group():
    plan = study.protocol()
    groups = plan["groups"]
    base = set(groups["A0"])
    singles = [base - set(cols) for cols in groups.values() if len(cols) == 5]
    assert len(singles) == len(base) == 6
    assert set.union(*singles) == base
    assert base - set(groups["A7"]) == {"state_static_distance", "state_hp_gap"}
    assert base - set(groups["A5"]) == {"state_static_distance", "state_actor_distance"}
    assert plan["fit"]["budget"] == len(groups) * 5 == 60


def test_subsets_keep_holdout_labels_and_other_state_out_of_the_fit(experiment):
    rows, plan = experiment
    records = model._eligible(rows)
    test = [r for r in records if r["fold"] == 2]
    train = [r for r in records if r["fold"] != 2]
    new_train, new_test = deepcopy(train), deepcopy(test)
    for row in new_train + new_test:
        row["state"]["state_static_distance"] = 1e12
        row["state"]["state_hp_gap"] = -1e12
        del row["scores"]
    for row in new_test:
        del row["observed"]
    cols = plan["groups"]["A7"]
    assert model._one_fold(train, test, cols, 2000) == model._one_fold(
        new_train, new_test, cols, 2000
    )


def test_stop_after_five_reproduction_fits_on_drift(experiment, monkeypatch):
    rows, plan = experiment
    calls = []
    f = model._one_fold

    def observed(*a):
        calls.append(a[2])
        return f(*a)

    monkeypatch.setattr(model, "_one_fold", observed)
    rows[0]["scores"]["lr_state"] = [1.0, 0.0, 0.0]
    with pytest.raises(ValueError, match="A0"):
        model.cross_fit(rows, plan)
    assert calls == 5 * [plan["groups"]["A0"]]


def test_different_decision_set_or_group_invalid(experiment):
    rows, plan = experiment
    with pytest.raises(ValueError, match="Duplicate"):
        model.cross_fit([*rows, rows[0]], plan)
    with pytest.raises(ValueError, match="five"):
        model.cross_fit([r for r in rows if r["fold"] != 4], plan)
    with pytest.raises(ValueError, match="crosses folds"):
        model.cross_fit([{**rows[0], "fold": 3}, *rows[1:]], plan)
    plan["groups"]["A7"].append("state_static_distance")
    with pytest.raises(ValueError, match="subset"):
        model.cross_fit(rows, plan)


def test_complete_run_and_different_references(experiment):
    rows, plan = experiment
    run = model.cross_fit(rows[::-1], plan)
    report = model.summarize(rows, plan, run)
    assert report["replication"]["rows"] == 60
    assert report["replication"]["fits"] == 60
    assert report["replication"]["max_abs_probability_error"] <= 1e-10
    for arm in report["arms"].values():
        assert arm["radiant"]["rows"] == arm["dire"]["rows"] == 30
        assert arm["overall"]["rows"] == 60
        assert sum(arm["overall"]["vs_A0"]["paired"].values()) == 60
    for name in ("vs_A1", "vs_A2"):
        assert name in report["arms"]["A3"]["overall"]
    a0 = report["arms"]["A0"]["overall"]
    assert a0["vs_A0"]["accuracy"]["gain"] == 0
    assert a0["vs_simple"]["accuracy"]["gain"] == pytest.approx(a0["macro"]["accuracy"] - 1 / 3)
    mean_loss = 1 - 2 / 3 + (0.2**2 + 0.3**2 + 0.5**2)
    assert a0["vs_simple"]["brier"]["gain"] == pytest.approx(mean_loss - a0["macro"]["brier"])
    assert "synthetic" not in str(report)
    run["predictions"]["A3"].pop(rows[0]["id"])
    with pytest.raises(ValueError, match="Unmatched"):
        model.summarize(rows, plan, run)


def test_no_refitting_on_verify_and_no_overwrites(tmp_path, experiment, monkeypatch):
    rows, plan = experiment
    monkeypatch.setattr(study, "OUTPUT", tmp_path)
    monkeypatch.setattr(study, "_prepare", lambda: (plan, rows, {}))
    outcome = study.run("same")
    sha = outcome["summary_sha256"]
    monkeypatch.setattr(model, "cross_fit", lambda *args: pytest.fail("refit"))
    assert study.verify("same", sha)["executed_fits"] == 0
    with pytest.raises(FileExistsError):
        study.run("same")
    with pytest.raises(ValueError, match="Invalid ID"):
        study.run("../bad")
    with pytest.raises(ValueError, match="summary"):
        study.verify("same", "0" * 64)
    path = tmp_path / "same" / "predictions.json"
    run = read_json(path)
    run["fits"][0]["train"] += 1
    write_json(path, run)
    with pytest.raises(ValueError, match="Changed"):
        study.verify("same", sha)
    report = read_json(path.parent / "summary.json")
    report["predictions_sha256"] = digest(run)
    write_json(path.parent / "summary.json", report)
    with pytest.raises(ValueError, match="optimizer"):
        study.verify("same", digest(report))


def test_modified_registration_cannot_open_inputs(tmp_path, monkeypatch):
    path = tmp_path / "plan.json"
    plan = study.protocol()
    plan["fit"]["budget"] += 1
    write_json(path, plan)
    monkeypatch.setattr(study, "PROTOCOL", path)
    monkeypatch.setattr(study.inputs, "read", lambda: pytest.fail("Opened inputs"))
    with pytest.raises(ValueError, match="protocol"):
        study.preflight()


def test_published_aggregate_matches_the_registered_pairs_without_private_data():
    plan = study.protocol()
    report = read_json(study.ROOT / "docs/acceptance/wave-state-ablation-001.json")
    assert report["protocol_sha256"] == study.PLAN_SHA256
    assert report["source"] == plan["source"]
    assert (
        report["replication"]["max_abs_probability_error"] <= plan["fit"]["probability_tolerance"]
    )
    assert report["replication"]["fits"] == plan["fit"]["budget"]
    assert set(report["arms"]) == set(plan["groups"])
    assert report["development_only"] and report["diagnostics"]["paired"]["matches"] == 30
    for arm in report["arms"].values():
        combined = arm["overall"]
        assert [sum(row) for row in combined["confusion"]] == plan["population"]["counts"]
        assert arm["radiant"]["rows"] + arm["dire"]["rows"] == combined["rows"] == 455
        for scope, part in arm.items():
            ref = report["arms"]["A0"][scope]
            assert part["matches"] == 30
            delta = part["vs_A0"]
            assert sum(delta["paired"].values()) == part["rows"]
            assert delta["accuracy"]["gain"] == pytest.approx(
                part["macro"]["accuracy"] - ref["macro"]["accuracy"]
            )
            assert delta["brier"]["gain"] == pytest.approx(
                ref["macro"]["brier"] - part["macro"]["brier"]
            )
            assert (delta["paired"]["fixed"] - delta["paired"]["broken"]) / part[
                "rows"
            ] == pytest.approx(part["micro"]["accuracy"] - ref["micro"]["accuracy"])
            for key in ("accuracy", "brier"):
                assert len(delta[key]["folds"]) == 5
                assert delta[key]["wins"] == sum(x > 1e-12 for x in delta[key]["folds"])
