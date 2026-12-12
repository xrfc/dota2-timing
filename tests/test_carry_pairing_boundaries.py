"""Synthetic sensitivity checks for the unchanged 004-007 matchers. No replay input."""

from struct import pack, unpack

import pytest
from test_carry_arrival import START, TICK_OFFSET, launch
from test_carry_clock import game
from test_carry_contact_evidence import IMPACT

from dota_items.data import carry_attribution, carry_clock, carry_clock_metrics
from dota_items.workflow import carry_motion


def f32(n):
    return unpack("!f", pack("!f", n))[0]


def run(lane, native):
    obs = carry_attribution.observe(lane, native)
    rows = carry_clock.rows(lane, native, obs)
    metrics = carry_clock_metrics.score(rows, bias=0)
    record = {"match_id": lane["identity"]["match_id"], "rows": rows, "bias_s": 0}
    summary = carry_motion._game(record, lane, metrics)
    [out] = obs["shots"]
    [s] = rows
    assert s["launch_id"] == out["launch_id"]
    assert summary["groups"]["all"]["all"]["all"]["scored"] == metrics["all"]["scored"]
    return {
        "004": out["endpoints"]["damage_proxy"]["status"],
        "005": out["endpoints"]["extended"]["status"],
        "006": s["status"],
        "007": summary["groups"]["all"]["all"]["all"]["scored"],
    }


def repeated_source(strict, missing):
    lane, native = game(strict=strict)
    # A distinct projectile by the same hero against the same creep within 60 ticks.
    # Keep a valid lane tick and a distinct wire message. Only the raw stamp disappears.
    moment = START - 20
    attack = launch(moment, 6)
    # This other projectile never belongs in the eligible launch denominator.
    attack.update(raw=None if missing else moment, wire_launch_tick=moment, visible_to=[])
    lane["attacks"].insert(0, attack)
    wire = dict(
        native["events"][2],
        event_id=0,
        tick=attack["tick"],
        raw=attack["raw"],
        launch_id=6,
        projectile_handle=attack["handle"],
        wire_launch_tick=moment,
    )
    native["events"].insert(0, wire)
    exact = next(p["raw"] for p in lane["packets"] if p["tick"] == attack["tick"])
    assert IMPACT - 60 < exact < START and exact == moment
    assert len(carry_attribution.observe(lane, native)["shots"]) == 1
    return run(lane, native)


def edge_log(strict, shift, *, seconds_from_interval=True, named=True, lag=2):
    lane, native = game(strict=strict)
    # Translate both clock origins but no relative event times. Cast to binary32
    # as done on wire for the two seconds fields. All records are fabricated.
    for group in (lane["packets"], lane["heroes"], lane["attacks"], native["events"]):
        for row in group:
            for name in ("tick", "raw", "wire_launch_tick"):
                if row.get(name) is not None:
                    row[name] += shift
    lane["credit"] = {"deaths": [], "counter_changes": []}
    interval = lane["interval_s"] = native["interval_s"] = f32(1 / 30)
    t = IMPACT + shift
    alert, log, _ = native["events"]
    step = interval if seconds_from_interval else 1 / 30
    log["wire_s"] = f32((t - 1) * step)
    edge = dict(
        log,
        event_id=4,
        raw=t - lag,
        tick=t - lag + TICK_OFFSET,
        wire_s=f32((t - lag) * step),
        amount=12,
        health=55,
    )
    if not named:
        edge["target_name"] = "other_lane_creep"
    native["events"].append(edge)
    assert round(edge["wire_s"] / interval) == t - lag and round(log["wire_s"] / interval) == t - 1
    assert alert["raw"] == t
    return {"gap": t - edge["wire_s"] / interval, **run(lane, native)}


def check(row, strict, paired, rejection):
    # The extended path can rescue an otherwise isolated non-exact HP change.
    # Its failure reason is still the original rejection if not rescued.
    hp_gap = "target_hp_delta_disagrees"
    assert row["004"] == (("paired" if paired else rejection) if strict else hp_gap)
    assert row["005"] == ("paired" if paired else (rejection if strict else hp_gap))
    assert row["006"] == ("scored" if paired else "unpaired")
    assert row["007"] == int(paired)


@pytest.mark.parametrize("strict", [True, False])
def test_missing_launch_time_changes_uniqueness_even_outside_eligible_denominator(strict):
    for missing in (False, True):
        row = repeated_source(strict, missing)
        check(row, strict, missing, "ambiguous_same_source_launches")


@pytest.mark.parametrize("strict", [True, False])
@pytest.mark.parametrize("origin,from_interval", [(0, True), (15295, True), (15295, False)])
def test_float32_time_origin_can_change_a_two_tick_pair(strict, origin, from_interval):
    # Keep the original continuous comparison. Discrete matching would change the protocol.
    pair = [
        edge_log(strict, offset, seconds_from_interval=from_interval)
        for offset in (origin, origin + 3)
    ]
    assert pair[0]["gap"] < 2 < pair[1]["gap"]
    assert all(abs(row["gap"] - 2) < 0.01 for row in pair)
    for paired, row in enumerate(pair):
        check(row, strict, paired, "multiple_clock_matched_logs")


@pytest.mark.parametrize("strict", [True, False])
@pytest.mark.parametrize("lag,named,paired", [(1, True, False), (3, True, True), (2, False, True)])
def test_competing_log_outside_name_or_time_window_does_not_flip(strict, lag, named, paired):
    for offset in (0, 3, 15295, 15298):
        row = edge_log(strict, offset, named=named, lag=lag)
        check(row, strict, paired, "multiple_clock_matched_logs")
