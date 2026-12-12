"""Tests of the retained observations. Do not open any replay files."""

from copy import deepcopy
from pathlib import Path

import pytest
from test_lane_assessment_evidence import _case
from test_lane_trade_waves import ACTOR, HIDDEN, PARTNER, damage

from dota_items.data import lane_event_audit as audit
from dota_items.data.source_io import parse_source_json, read_source_bytes


def source(**overrides):
    record = dict.fromkeys(audit._CROSS, 0)
    record.update(
        waves=1,
        target_visible_alive=1,
        damage_events_confirmed=1,
        damage_windows_with_events=1,
        last_hit_windows_known=1,
        cs_up_actor_positive_damage_seen=1,
    )
    record.update(overrides)
    return {"matches_with_opportunities": 1, "independent_source_audit": record}


def test_retained_rows_and_scored_evidence_are_distinct():
    events = [
        damage(3100),
        damage(3200),
        damage(3300, log_type="ABILITY", inflictor_name="sample_spell"),
    ]
    pair = _case(*events)
    old = deepcopy(pair)
    report = audit.summarize(iter([pair]), source(damage_events_confirmed=2))
    assert pair == old
    assert report["cases"] == 1
    assert report["retained_damage"]["actor_to_focal_positive"] == 2
    assert report["windows"]["actor_to_focal_positive"] == 1
    assert report["retained_casts"] == {"actor": 1, "partner": 0}
    assert report["pressure_verdicts"]["positive"]["contradicted"] == 1
    assert all(v is None for v in report["not_recoverable"].values())
    assert ACTOR not in repr(report)


def test_zero_damage_is_not_a_positive_hit():
    pair = _case(damage(3100, value=0))
    report = audit.summarize(
        [pair],
        source(cs_up_actor_positive_damage_seen=0, cs_up_actor_positive_damage_unconfirmed=1),
    )
    assert report["retained_damage"]["zero"] == 1
    assert report["windows"]["actor_positive"] == 0
    assert report["pressure_verdicts"]["no_positive_retained"]["supported"] == 1


def test_an_uncertain_damage_can_be_for_someone_else():
    other = damage(
        3100, attacker_name=PARTNER, target_name=HIDDEN, target_is_illusion_present=False
    )
    pair = _case(other)
    report = audit.summarize(
        [pair],
        source(
            damage_events_confirmed=0,
            damage_events_uncertain=1,
            damage_windows_without_confirmed_events=1,
            damage_windows_with_events=0,
            cs_up_actor_positive_damage_seen=0,
            cs_up_actor_positive_damage_unconfirmed=1,
        ),
    )
    assert report["windows"]["uncertain_damage"] == 1
    assert report["pressure_verdicts"]["no_positive_retained"]["unknown"] == 1


def test_half_open_windows_do_not_share_the_last_tick():
    result = audit._overlap(
        {1: [("a", 50, 70, 2), ("b", 60, 90, 3), ("c", 70, 110, 3)], 2: [("d", 55, 75, 2)]}
    )
    assert result == dict(
        matches_with_overlap=1,
        windows_in_overlap=3,
        window_pairs=2,
        same_side_pairs=1,
        opposing_side_pairs=1,
    )


def test_disagreement_or_repeated_window_is_not_accepted():
    pair = _case(damage(3100))
    with pytest.raises(ValueError, match="Different counts"):
        audit.summarize([pair], source(damage_events_confirmed=0))
    with pytest.raises(ValueError, match="Repeated case"):
        audit.summarize([pair, pair], source())
    with pytest.raises(ValueError, match="Different counts"):
        audit.summarize([], source())
    pair[1]["review"]["checks"][0]["verdict"] = "rewritten"
    with pytest.raises(ValueError, match="published lane review"):
        audit.summarize([pair], source())


def test_development_publications_have_same_counts_and_original_denominators():
    folder = Path(__file__).resolve().parents[1] / "docs/acceptance"
    original = parse_source_json(read_source_bytes(folder / "lane-trade-review-20261210.json"))
    report = parse_source_json(read_source_bytes(folder / "lane-assessment-events-001.json"))
    assert report["registered_matches"] == 140 and report["matches_with_cases"] == 137
    assert (
        report["build"] == 6999 and report["development_only"] is True and report["real_fits"] == 0
    )
    assert report["common_counts"] == {
        k: original["independent_source_audit"][k] for k in audit._CROSS
    }
    counts = report["retained_damage"]
    assert counts["zero"] == 0 and counts["positive"] == 9293
    assert counts["actor_to_focal_positive"] <= counts["actor_outgoing"]
    assert (
        sum(counts[r + "_" + a] for r in ("actor", "partner") for a in ("outgoing", "incoming"))
        == counts["positive"]
    )
    windows = report["windows"]
    verdicts = report["pressure_verdicts"]
    assert sum(verdicts["positive"].values()) == windows["actor_to_focal_positive"] == 273
    assert sum(sum(v.values()) for v in verdicts.values()) == 491
    assert all(value is None for value in report["not_recoverable"].values())
