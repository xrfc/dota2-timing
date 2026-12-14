"""Credit context remains retrospective, serial-bound and separate from the PAVA group."""

import json
from copy import deepcopy

import pytest
from test_carry_comparison import game
from test_carry_timing import scenario

from dota_items.data import carry_credit_gaps as audit
from dota_items.data.carry_cumulative import project


def _lane(death=16, mid=1234):
    lane = scenario()
    lane["identity"]["match_id"] = mid
    lane["binding"] = {"match_id": mid, "split": "development"}
    lane["heroes"] = lane["heroes"][:1]
    for p in lane["packets"]:
        if p["raw"] >= death:
            p["units"]["21-6"].update(hp=0, life=1)
    receipt = {
        "target_id": "21-6",
        "target_team": 3,
        "death_tick": death + 300,
        "death_raw_tick": death,
        "previous_alive_tick": 300,  # Last entity change, not the previous packet.
        "status": "confirmed",
        "reason": "entity_alert_and_player_counter",
        "credit_type": "player",
        "hero_team": 2,
        "slot": 0,
        "hero_id": "12-42",
        "kind": "last_hit",
        "signals": [{"signal": "gold_alert"}],
        "counter_evidence": [{"delta": 1}],
    }
    lane["credit"] = {"deaths": [receipt], "counter_changes": []}
    return lane


def _score(lane, p=0.8):
    rows, context = audit.prepare(lane)
    return audit.summarize(rows, context, [p] * len(rows))


def test_direct_packet_bracket_never_turns_late_positive_credit_into_a_known_result():
    lane = _lane()
    # Pause two ticks before death. Use simulation time for the 15-tick horizon and
    # replay time for the context window. The previous receipt update stays unchanged.
    for p in lane["packets"][1:]:
        p["tick"] += 2
    lane["packets"].insert(1, dict(lane["packets"][0], tick=302))
    lane["credit"]["deaths"][0].update(death_tick=318)
    change = {"kind": "last_hit", "team": 2, "slot": 0, "delta": 1}
    lane["credit"]["counter_changes"] = [dict(change, tick=t) for t in (315, 316, 320, 321)]
    rows, context = audit.prepare(lane)
    assert len(rows) == 1
    assert rows[0]["labels"]["lh15"] is None and rows[0]["labels"]["lh30"] == 1
    before = deepcopy(rows)
    report = audit.summarize(rows, context, [0.8])
    assert rows == before
    assert report["unknown"]["rows"] == 1
    assert report["all_high"]["frequency_bounds"] == [0, 1]
    detail = report["by_reason"]["death_interval_crosses_horizon"]["diagnostics"]
    assert detail["interval"] == {"14..16": 1}
    assert detail["credited_actor"] == {"same_slot": 1}
    assert detail["own_counter_delta"] == {"1+1": 1}
    assert detail["nearby_counter_count"] == {"2": 1}


def test_ambiguous_counter_evidence_keeps_the_original_reason():
    lane = _lane(10)
    receipt = lane["credit"]["deaths"][0]
    receipt.update(
        status="unknown", reason="nonunique_counter_increment", counter_evidence=[{"delta": 2}]
    )
    lane["credit"]["counter_changes"] = [
        {"team": 2, "slot": 0, "kind": "last_hit", "delta": 2, "tick": 310},
        {"team": 2, "slot": 1, "kind": "last_hit", "delta": 1, "tick": 310},
        {"team": 3, "slot": 0, "kind": "deny", "delta": 1, "tick": 310},
    ]
    lane["credit"]["deaths"].append(dict(receipt, target_id="21-7"))
    result = _score(lane)
    hist = result["by_reason"]["credit_unknown:nonunique_counter_increment"]["diagnostics"]
    assert hist["counter_candidates"] == hist["own_counter_delta"] == {"2": 1}
    assert hist["nearby_counter_type"] == {"deny+other_lh+own_lh": 1}
    assert hist["same_tick_deaths_including_target"] == {"2": 1}
    assert result["all_high"]["known"] == result["all_high"]["positive"] == 0


def test_no_receipt_join_across_target_reuse_clock_conflict_or_gap():
    missing = _lane(10)
    missing["credit"]["deaths"][0]["target_id"] = "21-7"
    hist = _score(missing)["by_reason"]["no_credit_receipt"]["diagnostics"]
    assert hist["death_receipt"] == {"missing": 1}
    conflict = _lane(10)
    conflict["credit"]["deaths"][0]["death_raw_tick"] = 9
    hist = _score(conflict)["by_reason"]["credit_identity_conflict"]["diagnostics"]
    assert hist["death_receipt"] == {"clock_mismatch": 1}
    gap = _lane(10)
    del gap["packets"][3]
    hist = _score(gap)["by_reason"]["packet_clock_gap"]["diagnostics"]
    assert hist == {"form": {"melee": 1}}


def test_deduplication_is_per_game_and_does_not_drop_repeated_observations():
    lane = _lane(34)
    lane["heroes"] = scenario()["heroes"][:4]
    rows, context = audit.prepare(lane)
    assert [r["tick"] for r in rows] == [300, 318]
    report = audit.summarize(rows, context, [0.8, 0.9])
    assert report["all_high"]["targets_with_multiple_rows"] == 1
    assert report["unknown"]["targets_also_seen_among_known_high"] == 1
    second = _score(_lane(10, mid=1235))
    merged = audit.aggregate(json.loads(json.dumps({1234: report, 1235: second})))
    assert merged["all_high"]["frequency_bounds"] == [1 / 3, 2 / 3]
    assert merged["all_high"]["target_observation_multiplicity"] == {"1": 1, "2": 1}
    assert merged["all_high"]["targets"] == 2
    assert merged["all_high"]["matches"] == 2
    assert merged["unknown"]["matches"] == 1
    assert "1234" not in json.dumps(merged) and "21-6" not in json.dumps(merged)
    assert _score(lane, 0.799999)["all_high"]["rows"] == 0
    absent = _score(lane, None)
    assert absent["all_high"]["frequency_bounds"] is None
    assert absent["missing_probability"] == 2 and absent["unknown"]["rows"] == 0


def test_invalid_joins_and_reports_are_refused_even_when_a_label_is_missing():
    lane = _lane()
    rows, context = audit.prepare(lane)
    result = audit.summarize(rows, context, [0.9])
    with pytest.raises(ValueError, match="repeated"):
        audit.summarize(rows * 2, context, [0.8, 0.8])
    with pytest.raises(ValueError, match="disagree"):
        audit.summarize([dict(rows[0], target_id="21-5")], context, [0.8])
    with pytest.raises(ValueError):
        audit.summarize(rows, context, [])
    with pytest.raises(ValueError, match="mismatched"):
        audit.aggregate({"12": result})
    with pytest.raises(ValueError, match="Repeated"):
        audit.aggregate({"1234": result, 1234: result})
    with pytest.raises(ValueError, match="totals"):
        audit.aggregate({1234: dict(result, by_reason={})})
    lane["binding"]["match_id"] = 123
    with pytest.raises(ValueError, match="binding"):
        audit.prepare(lane)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -0.1, 1.1, True, "1"])
def test_invalid_probabilities(value):
    with pytest.raises(ValueError, match="probability"):
        _score(_lane(), value)


def test_oof_predictions_exclude_all_labels_of_the_current_fold():
    games = {mid: game(mid) for mid in range(10, 0, -1)}
    first = audit.development_probabilities(games)
    for row in games[1]:
        row["labels"].update(lh9=1, lh15=1, lh30=1)
    second = audit.development_probabilities(dict(sorted(games.items())))
    assert second[1] == first[1] and second[6] == first[6]
    assert second[2] != first[2]
    games[1][0]["split"] = "validation"
    with pytest.raises(ValueError, match="development"):
        audit.development_probabilities(games)


def test_validation_prediction_path_strips_future_context_and_does_not_fit(monkeypatch):
    _, model = audit.models.develop({i: game(i) for i in range(1, 6)})
    rows = game(10)
    reference = [
        project([pred[h]["v6"] for h in audit.HORIZONS])[1]
        for pred in audit.models.predict(model, rows)
    ]
    predict = audit.models.predict

    def inspect(model, inputs):
        assert all(
            set(row) == {"match_id", "tick", "actor_id", "target_id", "ranged", "features"}
            for row in inputs
        )
        return predict(model, inputs)

    monkeypatch.setattr(audit.models, "predict", inspect)
    monkeypatch.setattr(audit.models, "_tree", lambda *args: pytest.fail("Unexpected fit"))
    assert audit.validation_probabilities(model, rows) == reference
    for row in rows:
        row.pop("labels")
    assert audit.validation_probabilities(model, rows) == reference
    with pytest.raises(ValueError, match="disjoint"):
        audit.validation_probabilities(model, game(1))
    with pytest.raises(ValueError, match="disjoint"):
        audit.validation_probabilities(model, audit.prepare(_lane())[0])


def test_empty_matches_and_empty_partitions_have_no_measured_high_group():
    lane = _lane()
    lane["heroes"] = []
    score = _score(lane)
    assert score["all_high"]["matches"] == score["unknown"]["matches"] == 0
    assert audit.aggregate({"1234": score}) == audit.aggregate({})
