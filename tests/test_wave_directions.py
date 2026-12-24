"""Synthetic comparisons of the original direction rules on a shared score mask."""

import json
from copy import deepcopy

import pytest
from test_wave_history import _case

from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.data.wave import history as wave_history
from dota_items.workflow import wave_geometry as flow


def test_hold_rate_and_paired_changes_use_matches_with_scored_cases():
    records = [
        _case(123456789, 2, 40, 0, 900, "hold", 1),
        _case(123456789, 3, 40, 0, 900, "retreat", 1),
        _case(123456789, 2, 70, 0, 900, "hold", 1),
        _case(2, 2, 40, 0, 0, "hold", 2),
        _case(3, 2, 40, 0, 0, "retreat", 0),
        _case(4, 2, 40, 0, None, "push", 1),
    ]
    saved = deepcopy(records)
    result = wave_history.summarize_directions(iter(records))
    assert records == saved
    assert result == wave_history.summarize_directions(reversed(records))
    assert "123456789" not in json.dumps(result, allow_nan=False)
    assert result["actual"] == [2, 3, 0]
    models = result["models"]
    hold = models["always_hold"]
    assert hold["micro_accuracy"] == 2 / 5
    assert hold["macro_accuracy"] == 2 / 3
    assert hold["fp"] == [3, 0, 0] and hold["fn"] == [0, 3, 0]
    assert models["legacy"]["vs_always_hold"] == {
        "fixed": 0,
        "broken": 1,
        "micro_accuracy_gain": -1 / 5,
        "macro_accuracy_gain": -1 / 3,
        "improved": 0,
        "tied": 2,
        "worse": 1,
    }
    assert models["mechanism"]["vs_always_hold"] == {
        "fixed": 3,
        "broken": 1,
        "micro_accuracy_gain": 2 / 5,
        "macro_accuracy_gain": 0,
        "improved": 1,
        "tied": 1,
        "worse": 1,
    }
    assert result["by_actual"]["retreat"]["legacy_by_mechanism"] == [[0] * 3] * 3
    original = wave_history.summarize(records)["overall"]
    for key in ("selected", "selected_matches", "scored", "scored_matches", "unknown", "actual"):
        assert result[key] == original[key]
    for name in ("legacy", "mechanism"):
        for key in ("correct", "micro_accuracy", "macro_accuracy"):
            assert models[name][key] == original["models"][name][key]
    for key in ("fixed", "broken", "both_correct", "both_wrong"):
        assert sum(g[key] for g in result["by_actual"].values()) == original["paired"][key]


def test_changed_wrong_direction_does_not_count_as_a_fix():
    records = [
        _case(1, 2, 40, 0, -900, "hold", 2),
        _case(1, 2, 70, 0, -900, "push", 0),
        _case(1, 2, 100, 0, -900, "retreat", 2),
        _case(1, 2, 130, 0, -900, "retreat", 0),
    ]
    report = wave_history.summarize_directions(records)
    assert report["classes"] == ["hold", "push", "retreat"]
    assert report["by_actual"]["retreat"] == {
        "legacy_by_mechanism": [[0, 0, 1], [1, 0, 0], [1, 0, 1]],
        "fixed": 1,
        "broken": 1,
        "both_wrong": 1,
        "both_correct": 1,
    }
    assert report["models"]["legacy"]["fp"] == [1, 1, 0]
    newer = report["models"]["mechanism"]
    assert newer["tp"] == [0, 0, 2] and newer["fp"] == [2, 0, 0]
    assert newer["fn"] == [0, 0, 2]


def test_missing_legacy_and_unknown_meeting_share_one_exclusion_mask():
    report = wave_history.summarize_directions(
        [
            _case(1, 2, 40, 0, 900, None, 1),
            _case(1, 2, 70, 0, None, "push", 2),
            _case(1, 2, 100, 0, None, None, 2),
        ]
    )
    assert report["unknown"] == 3
    assert report["missing_legacy"] == report["missing_meeting"] == 2
    assert report["scored"] == report["scored_matches"] == 0
    for m in report["models"].values():
        assert m["micro_accuracy"] is m["macro_accuracy"] is None
        assert m["tp"] == m["fn"] == m["fp"] == [0, 0, 0]
        assert sum(m["unscored_predictions"]) + m["unscored_abstentions"] == 3
    models = report["models"]
    assert models["legacy"]["unscored_predictions"] == [0, 1, 0]
    assert models["legacy"]["unscored_abstentions"] == 2
    assert models["mechanism"]["unscored_predictions"] == [0, 1, 2]
    assert models["mechanism"]["vs_always_hold"]["macro_accuracy_gain"] is None


def test_directions_reuse_decision_and_verdict_validation():
    record = _case(1, 2, 40, 0, 900, "hold", 1)
    with pytest.raises(ValueError, match="duplicated"):
        wave_history.summarize_directions([record, record])
    record[1]["checks"][0]["verdict"] = "supported"
    with pytest.raises(ValueError, match="verdict"):
        wave_history.summarize_directions([record])


def test_public_paired_tables_reconstruct_original_history_and_stops():
    root = flow.ROOT / "docs" / "acceptance"

    def verified(mode, file):
        report = parse_source_json(read_source_bytes(root / file))
        assert flow.verify(mode, report)["matches"] == 140
        return report

    result = verified("directions", "wave-directions-003.json")
    history = verified("historical", "wave-history-003.json")
    stops = verified("stops", "wave-stops-003.json")
    assert result["historical_sha256"] == flow.verify("historical", history)["sha256"]
    assert result["stops_sha256"] == flow.verify("stops", stops)["sha256"]
    assert result["classes"] == history["classes"] == ["hold", "push", "retreat"]
    prior = history["overall"]
    for key in (
        "scored",
        "unknown",
        "selected",
        "selected_matches",
        "scored_matches",
        "actual",
        "missing_meeting",
        "missing_legacy",
    ):
        assert result[key] == prior[key]
    assert result["real_fits"] == 0 and result["development_only"] is True
    models = result["models"]
    by_actual = result["by_actual"]
    for key in ("fixed", "broken", "both_correct", "both_wrong"):
        assert sum(g[key] for g in by_actual.values()) == prior["paired"][key]
    for i, category in enumerate(result["classes"]):
        group = by_actual[category]
        pairs = group["legacy_by_mechanism"]
        old = list(map(sum, pairs))
        new = list(map(sum, zip(*pairs, strict=True)))
        assert old == prior["models"]["legacy"]["confusion"][i]
        assert new == prior["models"]["mechanism"]["confusion"][i]
        assert group["both_correct"] == pairs[i][i]
        assert group["fixed"] == new[i] - pairs[i][i]
        assert group["broken"] == old[i] - pairs[i][i]
    baseline = models["always_hold"]
    assert baseline["correct"] == result["actual"][0]
    assert baseline["tp"] == [result["actual"][0], 0, 0]
    for name in ("legacy", "mechanism"):
        current = models[name]
        reference = prior["models"][name]
        for key in ("micro_accuracy", "macro_accuracy", "correct"):
            assert current[key] == reference[key]
        for i, row in enumerate(reference["confusion"]):
            assert current["tp"][i] == row[i]
            assert current["fn"][i] == sum(row) - row[i]
            assert current["fp"][i] == sum(r[i] for r in reference["confusion"]) - row[i]
        change = current["vs_always_hold"]
        assert change["fixed"] - change["broken"] == current["correct"] - baseline["correct"]
        assert sum(change[k] for k in ("improved", "tied", "worse")) == result["scored_matches"]
        for metric in ("micro_accuracy", "macro_accuracy"):
            assert change[metric + "_gain"] == pytest.approx(current[metric] - baseline[metric])
    for entry in models.values():
        assert (
            sum(entry["unscored_predictions"]) + entry["unscored_abstentions"] == result["unknown"]
        )
    mech = models["mechanism"]
    predicted_push = stops["bands"]["all"]["all"]["predicted_push_at_selection"]
    assert mech["tp"][1] + mech["fp"][1] + mech["unscored_predictions"][1] == predicted_push


def test_directions_reject_mismatched_history_and_mutated_public_table(monkeypatch):
    monkeypatch.setattr(flow, "_replay", lambda workers: ({}, []))
    with pytest.raises(ValueError, match="historical wave analysis"):
        flow.directions()
    report = parse_source_json(
        read_source_bytes(flow.ROOT / "docs/acceptance/wave-directions-003.json")
    )
    report["models"]["always_hold"]["correct"] += 1
    with pytest.raises(ValueError, match="directions wave analysis"):
        flow.verify("directions", report)
