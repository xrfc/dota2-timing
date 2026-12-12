"""Synthetic cloud02 shape only. No real game data are needed to check the reader."""

from collections import Counter

import pytest

from dota_items.storage import file_hash, write_json
from dota_items.workflow import wave_ablation_inputs as inputs


@pytest.fixture
def records():
    roster = list(range(1, 31))
    builds = [7011] * 7 + [7014] * 9 + [7015] + [7016] * 13
    screen = dict(considered=1080, eligible=567, no_front=275, no_actor=238)
    frozen = {
        "header": {"schema": "lane-forecast-freeze/1", "scope": "pilot", "matches": roster},
        "sources": {
            str(i): {"match_id": i, "build": build} for i, build in zip(roster, builds, strict=True)
        },
        "packets": [],
        "screening": screen,
    }
    predictions = []
    result = {
        "schema": "lane-forecast-results/1",
        "scope": "pilot",
        "development_only": True,
        "builds": dict(Counter(map(str, builds))),
        "frozen_sha256": inputs.FROZEN_SHA256,
        "screening": dict(screen),
        "tasks": {"meeting": {"oof": predictions}},
        "labels": {},
    }
    for i, y in enumerate([0] * 200 + [1] * 131 + [2] * 124 + [None] * 112):
        mid, team, t = roster[i % 30], 2 + (i // 30) % 2, 40 + (i // 60) * 30
        key = f"{mid}-{team}-{t}"
        anchor = {"id": key, "match": mid, "team": team, "t": t}
        hero = {"id": "core", "team": team, "x": 0, "y": 0}
        before = {
            **anchor,
            "lane": "bot" if team == 2 else "top",
            "actor": "core",
            "launch": t - 10,
            "frames": [{"t": t, "heroes": [hero]}],
            "front": {"x": 0, "y": 0},
            "balance": {"own": {"hp_units": 2}, "enemy": {"hp_units": 1}},
        }
        state = dict(
            state_actor_distance=0,
            state_front_progress=0,
            state_hp_gap=1,
            state_side=team,
            state_static_distance=650,
            state_time=t,
        )
        frozen["packets"].append(
            {
                **anchor,
                "before": before,
                "features": {"state": state, "mechanism": {"not_a_state_input": 1}},
                "guesses": {"meeting": {"mechanism": 2}},
            }
        )
        result["labels"][key] = {
            "meeting": {
                "expected": 1,
                "observed": y,
                "reason": "no_contact_observed" if y is None else None,
            },
            "access": {"oracle": {"forbidden": True}},
        }
        if y is None:
            continue
        scores = dict(
            lr_state=[0.1, 0.6, 0.3],
            fixed=[1, 0, 0],
            legacy=[0, 1, 0],
            mechanism=[0, 0, 1],
            simple_accuracy=[0, 0, 1],
            other=[1, 0, 0],
        )
        predictions.append({**anchor, "fold": (mid - 1) % 5, "observed": y, "scores": scores})
    for fold in range(5):
        counts = Counter(r["observed"] for r in predictions if r["fold"] != fold)
        for r in predictions:
            if r["fold"] == fold:
                r["scores"]["simple_brier"] = [counts[i] / counts.total() for i in range(3)]
    predictions.reverse()  # IDs, never row positions, join the two artifacts.
    return frozen, result


def test_read_only_bound_pair_preserves_missing_rows_and_whitelists_columns(
    records, tmp_path, monkeypatch
):
    frozen, result = records
    monkeypatch.setattr(inputs, "ROOT", tmp_path)
    paths = tmp_path / inputs.SOURCE
    write_json(paths / "frozen.json", frozen)
    result["frozen_sha256"] = file_hash(paths / "frozen.json")
    monkeypatch.setattr(inputs, "FROZEN_SHA256", result["frozen_sha256"])
    write_json(paths / "results.json", result)
    monkeypatch.setattr(inputs, "RESULTS_SHA256", file_hash(paths / "results.json"))
    header, rows = inputs.read()
    assert header == frozen["header"]
    assert len(rows) == 567
    assert sum(r["scores"] is None for r in rows) == 112
    assert rows[-1]["reason"] == "no_contact_observed" and rows[-1]["observed"] is None
    assert rows[0].keys() == {
        "id",
        "team",
        "match",
        "t",
        "fold",
        "state",
        "observed",
        "reason",
        "scores",
    }
    assert set(rows[0]["scores"]) == {
        "fixed",
        "lr_state",
        "legacy",
        "simple_accuracy",
        "simple_brier",
        "mechanism",
    }
    assert tuple(rows[0]["state"]) == inputs.STATE
    assert all(r["fold"] == (r["match"] - 1) % 5 for r in rows)
    (paths / "results.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="results.json SHA-256"):
        inputs.read()
    (paths / "frozen.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="frozen.json SHA-256"):
        inputs.read()


@pytest.mark.parametrize(
    "change",
    [
        lambda f, r: r.update(scope="wave"),
        lambda f, r: r.update(development_only=False),
        lambda f, r: r.update(frozen_sha256="wrong"),
        lambda f, r: f["header"]["matches"].reverse(),
        lambda f, r: f["sources"]["1"].update(match_id=2),
        lambda f, r: f["sources"]["1"].update(build=6999),
        lambda f, r: f["screening"].update(eligible=566),
        lambda f, r: f["packets"].pop(),
        lambda f, r: f["packets"][0].update(id="2-2-40"),
        lambda f, r: f["packets"][0]["before"].update(team=3),
        lambda f, r: f["packets"][0]["before"]["frames"][0].update(t=41),
        lambda f, r: f["packets"][0]["before"]["frames"][0]["heroes"].clear(),
        lambda f, r: f["packets"][0]["features"]["state"].update(state_future=1),
        lambda f, r: f["packets"][0]["features"]["state"].update(state_time=41),
        lambda f, r: f["packets"][0]["features"]["state"].update(state_actor_distance=False),
        lambda f, r: f["packets"][0]["features"]["state"].update(state_static_distance=0),
        lambda f, r: r["labels"]["1-2-40"]["meeting"].update(expected=0),
        lambda f, r: r["labels"]["1-2-40"]["meeting"].update(observed=False),
        lambda f, r: r["labels"]["1-2-40"]["meeting"].update(observed=None, reason="missing"),
        lambda f, r: r["tasks"]["meeting"]["oof"].pop(),
        lambda f, r: r["tasks"]["meeting"]["oof"].append(r["tasks"]["meeting"]["oof"][0]),
        lambda f, r: r["tasks"]["meeting"]["oof"][-1].update(fold=1),
        lambda f, r: r["tasks"]["meeting"]["oof"][-1].update(observed=2),
        lambda f, r: r["tasks"]["meeting"]["oof"][-1]["scores"].update(lr_state=[1, 0, 1]),
        lambda f, r: r["tasks"]["meeting"]["oof"][-1]["scores"].update(simple_accuracy=[1, 0, 0]),
        lambda f, r: r["tasks"]["meeting"]["oof"][-1]["scores"].update(simple_brier=[1, 0, 0]),
        lambda f, r: r["tasks"]["meeting"]["oof"][-1]["scores"].update(legacy=[1, 0, 0]),
    ],
)
def test_rejects_changed_decisions_folds_labels_and_controls(records, change):
    change(*records)
    with pytest.raises(ValueError):
        inputs._rows(*records)
