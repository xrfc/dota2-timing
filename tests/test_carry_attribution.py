"""005 changes evidence coverage only. All attack and clock fixtures are synthetic."""

from copy import deepcopy

import pytest
from test_carry_arrival import START, TARGET, TICK_OFFSET, launch
from test_carry_contact_evidence import IMPACT, data, frozen

from dota_items.data import carry_attribution as study
from dota_items.data import carry_attribution_metrics as metrics
from dota_items.data import carry_contact as strict
from dota_items.data import carry_credit_gaps as credit
from dota_items.workflow import carry_attribution as registry


def example():
    lane, native = data()
    alert, log = native["events"]
    alert.update(
        amount=19,
        source_player_entindex=9,
        source_controller_id="9-50",
        source_controller_class="CDOTAPlayerController",
        source_controller_team=2,
        controller_hero_team=2,
        target_entindex=40,
        target_team=3,
    )
    log.update(tick=alert["tick"], raw=alert["raw"], attacker_team=2, target_team=3)
    native["events"].append(
        {
            "kind": "native_launch",
            "event_id": 3,
            "launch_id": 7,
            "source_handle": (3 << 14) + 200,
            "target_handle": (6 << 14) + 40,
            "tick": START + TICK_OFFSET,
            "raw": START,
            "wire_launch_tick": START + TICK_OFFSET,
            "projectile_handle": 107,
            "is_attack": True,
        }
    )
    return lane, native


def test_log_evidence_keeps_both_amounts_and_old_verdict_without_using_travel_time():
    lane, native = example()
    original = deepcopy((lane, native))
    seen = study.observe(lane, native)
    assert original == (lane, native)
    [shot] = seen["shots"]
    e = shot["endpoints"]
    strict_result = strict.observe(lane, native)
    for name in strict.ENDPOINTS:
        assert e[name] == strict_result["shots"][0]["endpoints"][name]
    assert e["damage_proxy"]["status"] == "target_hp_delta_disagrees"
    assert e["extended"] == e["added"] == e["isolated"]
    assert e["added"]["alert_amount"] == 19 and e["added"]["amount"] == 20
    assert e["added"]["witness_id"] == 1 and e["added"]["combat_id"] == 2
    assert e["added"]["observed_s"] == pytest.approx((IMPACT - START) / 30)
    assert e["explicit_hit"]["observed_s"] is None
    assert e["credited_death"]["observed_s"] is None
    prior = strict.summarize(strict_result, frozen())
    result = metrics.score(seen, frozen(), prior)
    assert result["one_point"]["low"]["matches_drop"] == 1
    assert result["one_point"]["low"]["matches_alert"] == 0
    assert result["one_point"]["high"]["witnesses"] == 0
    lane["attacks"][0].update(speed=None, distance=None, travel_s=None)
    other = study.observe(lane, native)
    assert other["shots"][0]["endpoints"] == e
    stats = metrics.score(other, frozen())["groups"]["all"]["endpoints"]["extended"]
    assert stats["paired"] == 1 and stats["scored"] == 0


@pytest.mark.parametrize(
    "side,key,value",
    [
        (0, "amount", 21),
        (0, "amount", 18),
        (0, "amount", 0),
        (0, "amount", None),
        (0, "source_controller_id", None),
        (0, "source_player_entindex", 10),
        (0, "source_controller_class", "tower"),
        (0, "controller_hero_team", 3),
        (0, "target_entindex", 41),
        (0, "target_team", 2),
        (0, "controller_hero_id", "200-9"),
        (0, "target_id", "40-7"),
        (0, "alert_type", 1),
        (1, "amount", 19),
        (1, "amount", None),
        (1, "health", None),
        (1, "health", 19),
        (1, "attacker_team", None),
        (1, "target_team", 2),
        (1, "has_inflictor", True),
        (1, "spell_generated_attack", True),
        (1, "attacker_is_illusion", True),
        (1, "tick", IMPACT + TICK_OFFSET + 1),
        (1, "raw", IMPACT + 1),
        (1, "wire_s", 0),
        (2, "is_attack", None),
        (2, "projectile_handle", None),
        (2, "launch_id", 8),
        (2, "wire_launch_tick", START),
        (2, "source_handle", 200),
        (2, "target_handle", 40),
        (2, "raw", START + 1),
        (2, "tick", START + TICK_OFFSET + 1),
    ],
)
def test_one_point_is_not_an_absolute_tolerance(side, key, value):
    lane, native = example()
    native["events"][side][key] = value
    [s] = study.observe(lane, native)["shots"]
    assert s["endpoints"]["added"]["observed_s"] is None
    assert s["endpoints"]["extended"] == s["endpoints"]["damage_proxy"]


@pytest.mark.parametrize(
    "reason",
    [
        "duplicate_alert",
        "shared_log",
        "duplicate_log",
        "duplicate_launch",
        "unknown_source",
        "same_source",
        "dodge",
        "retired",
        "missing_target",
        "gap",
        "dead",
        "double_clock",
    ],
)
def test_ambiguity_is_retained(reason):
    lane, native = example()
    alert, log, wire = native["events"]
    if reason == "duplicate_alert":
        native["events"].append(dict(alert, event_id=7, controller_hero_name="different"))
    elif reason == "shared_log":
        native["events"].append(dict(alert, event_id=7, target_id="40-7"))
    elif reason == "duplicate_log":
        native["events"].append(dict(log, event_id=7))
    elif reason == "duplicate_launch":
        native["events"].append(dict(wire, event_id=7))
    elif reason in ("same_source", "unknown_source"):
        competitor = launch(START + 1, 8)
        if reason == "unknown_source":
            competitor["source_id"] = None
        lane["attacks"].append(competitor)
    elif reason == "dodge":
        lane["attacks"].append(
            {"kind": "projectile_dodge", "target_id": TARGET, "tick": alert["tick"]}
        )
    elif reason == "retired":
        lane["attacks"].append({"kind": "projectile_reuse", "launch_id": 7, "tick": alert["tick"]})
    elif reason == "missing_target":
        del lane["packets"][IMPACT - 2]["units"][TARGET]
    elif reason == "gap":
        del lane["packets"][IMPACT - 3 : IMPACT - 1]
    elif reason == "dead":
        lane["packets"][IMPACT]["units"][TARGET].update(hp=0, life=1)
        alert["amount"] = 39
        log.update(health=0, amount=40)
    elif reason == "double_clock":
        lane["packets"][IMPACT - 1]["raw"] = IMPACT
    seen = study.observe(lane, native)
    assert not any(s["endpoints"]["added"]["status"] == "paired" for s in seen["shots"])
    if reason == "same_source":
        stats = metrics.score(seen, frozen())["one_point"]["low"]
        assert (
            stats["witnesses"] == stats["repeated_witnesses"] == stats["same_source_ambiguous"] == 1
        )
        assert stats["references"] == 2


def test_competitor_is_reported_and_strict_pairs_are_preserved():
    lane, native = example()
    lane["attacks"].append(launch(START + 1, 8, "201-3"))
    result = study.observe(lane, native)
    [s] = result["shots"]
    assert s["endpoints"]["added"]["competing_launches_in_lookback"] == 1
    assert s["endpoints"]["isolated"]["observed_s"] is None
    native["events"][0]["amount"] = 20
    [s] = study.observe(lane, native)["shots"]
    e = s["endpoints"]
    assert e["added"]["status"] == "strict_endpoint_present"
    assert e["extended"] == e["damage_proxy"] and e["extended"]["status"] == "paired"


def test_conflicts_are_resolved_together_not_by_order():
    items = study.observe(*example())["shots"]
    first = items[0]
    pair = first["endpoints"]["added"]
    assert study._select(first, [pair, pair])["status"] == "multiple_admissible_witnesses"
    for key in ["tick", "witness_id", "combat_id"]:
        second = deepcopy(first)
        second["launch_id"] += 1
        other = dict(pair, tick=1000, witness_id=1001, combat_id=1002)
        other[key] = pair[key]
        study._resolve([first, second], [pair, other])
        assert all(
            s["endpoints"]["added"]["status"] == "reused_damage_evidence" for s in [first, second]
        )


def test_aggregates_keep_unscored_games_and_refuse_reused_evidence():
    seen = study.observe(*example())
    with pytest.raises(ValueError, match="reproduce"):
        metrics.score(seen, frozen(), {})
    scores = metrics.score(seen, frozen())
    spec = registry.protocol()
    gaps = credit.summarize([], {"match_id": 41, "unknown": {}}, [])
    item = {"contact": scores, "credit": gaps}
    for games in ({}, {"41": item}):
        summary = metrics.aggregate(spec, "validation", games)
        assert summary["gate"]["status"] == "insufficient_support"
        assert summary["contact"]["groups"]["all"]["coverage_gain"] == (1 if games else None)
    with pytest.raises(ValueError, match="another game"):
        metrics.aggregate(spec, "validation", {"42": item})
    more = deepcopy(seen["shots"][0])
    more["launch_id"] += 1
    seen["shots"].append(more)
    with pytest.raises(ValueError, match="Reused"):
        metrics.score(seen, frozen())
    scores["groups"]["all"]["endpoints"]["added"]["paired"] = 0
    with pytest.raises(ValueError, match="denominator"):
        metrics.aggregate(spec, "validation", {"41": item})


def test_coverage_gate_uses_all_registered_games_and_prespecified_thresholds():
    spec = registry.protocol()["support"]
    group = {
        "matches": 20,
        "improved_matches": 12,
        "coverage_gain": 0.03,
        "endpoints": {"extended": {"coverage": 0.05, "supported_matches": 12}},
    }

    def status():
        return metrics.gate(spec, "validation", group)["status"]

    assert status() == "passed"
    group["coverage_gain"] = 0.02999
    assert status() == "not_passed"
    group.update(coverage_gain=0.04, improved_matches=11)
    assert status() == "not_passed"
    group["endpoints"]["extended"]["supported_matches"] = 11
    assert status() == "insufficient_support"
    group["endpoints"]["extended"].update(coverage=0.04999, supported_matches=15)
    assert status() == "insufficient_support"
