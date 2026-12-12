"""Clock-only #94 sensitivity probe. No captures, feature rows or predictions produced."""

import copy
import math
from bisect import bisect_right
from fractions import Fraction

import pytest

from dota_items.data.whole_wave_review import ANCHORS
from dota_items.workflow import lane_forecast_pilot as pilot


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _scalar(value):
    return type(value) in (float, int) and math.isfinite(value)


def _headers(records, *, heroes):
    """Replay ticks increase. Pauses may repeat packet raw time, never a hero sample."""
    previous = None
    for entry in records:
        tick, raw = entry["tick"], entry["raw"]
        _require(type(tick) is int and type(raw) is int and raw >= 0, "Invalid tick header")
        if previous is not None:
            prior_tick, prior_raw = previous
            _require(tick > prior_tick, "Duplicate or disordered replay tick")
            _require(raw > prior_raw if heroes else raw >= prior_raw, "Invalid unpaused time")
        previous = tick, raw
        # Supply dummy lane units for the historical iterator. No entities are inspected.
        yield {"tick": tick, "raw": raw} if heroes else {"tick": tick, "raw": raw, "units": {}}


def _original(clock):
    return {t: snap["tick"] for t, snap, _ in pilot._opening(clock)}


def _summary(selection):
    return {"seconds": len(selection), "includes_599": 599 in selection}


def _diagnose(source):
    start, interval = source["start_s"], source["interval_s"]
    _require(_scalar(start) and start >= 0, "Invalid game start")
    _require(
        _scalar(interval) and math.isclose(interval, 1 / 30, abs_tol=1e-6),
        "Invalid simulation interval",
    )
    step = max(interval, 1 / 30)
    # Preserve the serialized scalar when it is greater than 1/30, without rounding a cutoff.
    exact_step = max(Fraction(interval), Fraction(1, 30))
    anchor = Fraction(start)
    packets = list(_headers(source["packets"], heroes=False))
    heroes = list(_headers(source["heroes"], heroes=True))
    _require(packets and packets[0]["tick"] >= 0, "Missing pilot packets")
    packet_times = {p["tick"]: p["raw"] for p in packets}
    first, last = packets[0]["tick"], packets[-1]["tick"]
    end_tick = source.get("identity", {}).get("post_game_tick")
    end_raw = source.get("post_game_raw")
    if end_tick is not None:
        _require(type(end_tick) is int and end_tick > last, "Invalid terminal tick")
    if end_raw is not None:
        _require(
            type(end_raw) is int and end_raw >= packets[-1]["raw"], "Invalid terminal raw time"
        )

    aligned, tails, floating, raw_times = [], [], [], []
    for h in heroes:
        tick, raw = h["tick"], h["raw"]
        if tick < first:
            continue  # Native pregame hero prefix, as in #94.
        time = raw * step - start
        _require(math.isfinite(time), "Invalid sample time")
        if tick > last:
            # Only missing packets on a strictly post-window suffix are separable.
            _require(
                time > 599
                and raw * exact_step > anchor + 599
                and raw >= packets[-1]["raw"]
                and (end_tick is None or tick >= end_tick)
                and (end_raw is None or raw >= end_raw),
                "Unpaired hero is not a confirmed post-window suffix",
            )
            tails.append({"tick": tick, "raw": raw})
            continue
        _require(
            packet_times.get(tick) == raw and (not floating or time > floating[-1]),
            "Mismatched aligned observation",
        )
        aligned.append(h)
        floating.append(time)
        raw_times.append(raw)

    clock = {"start_s": start, "interval_s": interval, "packets": packets, "heroes": heroes}
    if tails:
        # A failed original control has no reported population. Never represent it as zero.
        trimmed = _original(dict(clock, heroes=aligned))
        try:
            _original(clock)
        except ValueError:
            legacy = None
        else:
            raise ValueError("Expected an unpaired post-window suffix")
    else:
        legacy = trimmed = _original(clock)

    sampled, changes = {}, []
    for t in range(600):
        limit = (anchor + t) / exact_step
        old_index = bisect_right(floating, t) - 1
        exact_index = bisect_right(raw_times, limit) - 1
        # A later packet never enters the diagnostic, even if float arithmetic hid the delay.
        i = min(old_index, exact_index)
        if i >= 0 and limit - raw_times[i] <= 6:
            sampled[t] = aligned[i]["tick"]
        if trimmed.get(t) == sampled.get(t):
            continue
        if old_index > exact_index:
            reason = "future_under_exact_clock"
        elif limit - raw_times[i] == 6:
            reason = "six_tick_cancellation"
        elif t in trimmed:
            reason = "older_than_six_ticks"
        else:
            reason = "within_six_ticks_roundoff"
        changes.append(
            {
                "t": t,
                "cause": reason,
                "trimmed_legacy_tick": trimmed.get(t),
                "diagnostic_tick": sampled.get(t),
            }
        )

    return {
        "legacy": None if legacy is None else _summary(legacy),
        "unpaired_hero_suffix": tails,
        "legacy_after_suffix_only": _summary(trimmed),
        "diagnostic": _summary(sampled),
        "changes_after_suffix_only": changes,
    }


def diagnose(source):
    """Compare the #94 clock on an in-memory sample. Return timing differences only.

    The legacy control can fail solely on unpaired hero snapshots after 599.
    All other invalid clock inputs raise ValueError. A diagnostic change may
    add or remove one second, or replace a float-rounded future selection.
    This function does not supply a feature stream or approve a revised study.
    """
    try:
        return _diagnose(source)
    except (KeyError, AttributeError, TypeError, OverflowError) as exc:
        raise ValueError("Incomplete or invalid alignment clock") from exc


def scene(*raw):
    rows = [{"raw": r, "tick": 100 + i} for i, r in enumerate(raw)]
    return {"interval_s": 1 / 30, "start_s": 100, "packets": rows, "heroes": copy.deepcopy(rows)}


def tick(second):
    return (100 + second) * 30


def test_six_ticks_inclusive_and_seven_ticks_excluded_for_all_opening_seconds():
    sample = scene(*(tick(s) - 6 for s in range(600)))
    original = copy.deepcopy(sample)
    result = diagnose(sample)
    assert result["diagnostic"] == {"seconds": 600, "includes_599": True}
    assert result["legacy"] == {"seconds": 333, "includes_599": False}
    assert result["legacy"] == result["legacy_after_suffix_only"]
    affected = {d["t"] for d in result["changes_after_suffix_only"]}
    assert 430 in affected and 40 not in affected
    for delta in result["changes_after_suffix_only"]:
        assert delta["cause"] == "six_tick_cancellation"
        assert delta["trimmed_legacy_tick"] is None and delta["diagnostic_tick"] == 100 + delta["t"]
    assert sample == original
    old = diagnose(scene(*(tick(s) - 7 for s in range(600))))
    assert old["legacy"] == old["diagnostic"] == {"seconds": 0, "includes_599": False}
    assert not old["changes_after_suffix_only"]


def test_age_boundary_and_postgame_suffix_are_separated():
    sample = scene(tick(40), tick(430) - 6, tick(599), tick(602), tick(603), tick(604))
    sample["packets"] = sample["packets"][:4]
    sample.update(identity={"post_game_tick": 104}, post_game_raw=tick(603))
    result = diagnose(sample)
    assert result["legacy"] is None
    assert result["unpaired_hero_suffix"] == sample["heroes"][4:]
    assert result["legacy_after_suffix_only"] == {"seconds": 2, "includes_599": True}
    assert result["diagnostic"] == {"seconds": 3, "includes_599": True}
    assert result["changes_after_suffix_only"] == [
        {
            "t": 430,
            "cause": "six_tick_cancellation",
            "trimmed_legacy_tick": None,
            "diagnostic_tick": 101,
        }
    ]


def test_only_hero_suffix_invalidates_the_original():
    sample = scene(tick(40), tick(599), tick(602), tick(603))
    sample["packets"].pop()
    result = diagnose(sample)
    assert result["legacy"] is None
    assert (
        result["legacy_after_suffix_only"]
        == result["diagnostic"]
        == {"seconds": 2, "includes_599": True}
    )
    assert result["changes_after_suffix_only"] == []
    assert result["unpaired_hero_suffix"] == [{"tick": 103, "raw": tick(603)}]


def test_no_inference_of_complete_opening_without_second_599():
    sample = scene(tick(40), tick(599) + 1)
    sample["packets"].pop()
    result = diagnose(sample)
    assert result["legacy"] is None
    assert result["diagnostic"] == {"seconds": 1, "includes_599": False}


def test_pregame_prefix_and_paused_packet_clock():
    source = scene(2999, 3000, 3000, 3000, 3030)
    source["packets"] = source["packets"][1:]
    source["heroes"] = source["heroes"][:2] + source["heroes"][4:]
    out = diagnose(source)
    assert out["legacy"] == out["diagnostic"] == {"seconds": 2, "includes_599": False}
    assert not out["unpaired_hero_suffix"]


@pytest.mark.parametrize("list_name", ["heroes", "packets"])
@pytest.mark.parametrize("key", ["tick", "raw"])
@pytest.mark.parametrize("invalid", [None, True, float("inf"), float("nan"), 1.5])
def test_invalid_packet_metadata(list_name, key, invalid):
    source = scene(3000, 3030)
    source[list_name][1][key] = invalid
    with pytest.raises(ValueError):
        diagnose(source)


@pytest.mark.parametrize("key", ["interval_s", "start_s"])
@pytest.mark.parametrize("value", [False, float("inf"), float("-inf"), float("nan"), -1])
def test_invalid_scalar_clock(key, value):
    source = scene(3000)
    source[key] = value
    with pytest.raises(ValueError):
        diagnose(source)


@pytest.mark.parametrize(
    "kind",
    [
        "duplicate_packet",
        "duplicate_hero",
        "reversed_heroes",
        "reversed_packets",
        "raw_mismatch",
        "missing_packet",
        "pause_hero_duplicate",
        "no_packets",
        "unpaired_599",
        "unpaired_not_yet_postgame",
        "unpaired_interior_tail",
    ],
)
def test_other_misalignment_still_rejected(kind):
    source = scene(tick(40), tick(599), tick(602), tick(603))
    if kind == "duplicate_packet":
        source["packets"].append(source["packets"][-1])
    if kind == "duplicate_hero":
        source["heroes"].append(source["heroes"][-1])
    if kind == "reversed_heroes":
        source["heroes"].reverse()
    if kind == "reversed_packets":
        source["packets"].reverse()
    if kind == "raw_mismatch":
        source["heroes"][1]["raw"] -= 1
    if kind == "missing_packet":
        source["packets"].pop(1)
    if kind == "pause_hero_duplicate":
        source["heroes"][1]["raw"] = source["packets"][1]["raw"] = tick(40)
    if kind == "no_packets":
        source["packets"] = []
    if kind == "unpaired_599":
        source["packets"] = source["packets"][:1]
    if kind == "unpaired_not_yet_postgame":
        source["packets"].pop()
        source["identity"] = {"post_game_tick": 106}
    if kind == "unpaired_interior_tail":
        source["packets"].pop(2)
    with pytest.raises(ValueError):
        diagnose(source)


def test_no_tolerance_for_future_or_stale_edge():
    assert diagnose(scene(tick(40) + 1))["diagnostic"]["seconds"] == 0
    source = scene(tick(430))
    source["start_s"] = math.nextafter(100, -math.inf)
    report = diagnose(source)
    assert report["diagnostic"]["seconds"] == 0
    assert report["changes_after_suffix_only"] == [
        {
            "t": 430,
            "cause": "future_under_exact_clock",
            "trimmed_legacy_tick": 100,
            "diagnostic_tick": None,
        }
    ]
    source = scene(tick(160) - 6)
    source["start_s"] = math.nextafter(100, math.inf)
    report = diagnose(source)
    assert report["diagnostic"]["seconds"] == 0
    assert report["changes_after_suffix_only"][0]["cause"] == "older_than_six_ticks"


def test_keep_serialized_interval_when_longer_than_30_hz():
    source = scene(tick(40))
    source["interval_s"] = 0.03333333507180214
    assert diagnose(source)["diagnostic"]["seconds"] == 0
    source["interval_s"] = 0.033333331
    assert diagnose(source)["diagnostic"]["seconds"] == 1


def test_never_inspect_entities_or_return_identity_data():
    class Secret:
        def __iter__(self):
            pytest.fail("entity state inspected")

    sample = scene(tick(599), tick(605))
    for row in sample["heroes"]:
        row["heroes"] = Secret()
    for row in sample["packets"]:
        row["units"] = Secret()
    result = diagnose(sample)
    assert result["unpaired_hero_suffix"] == []
    assert result["legacy"] == result["diagnostic"] == {"seconds": 1, "includes_599": True}


def test_affected_anchors_in_edge_only_input():
    result = diagnose(scene(*(tick(t) - 6 for t in range(600))))
    lost = {c["t"] for c in result["changes_after_suffix_only"]}
    assert lost.intersection(ANCHORS) == {130, 430, 460, 490, 520, 550}
    assert result["diagnostic"]["seconds"] == result["legacy"]["seconds"] + len(lost)


def test_repeated_shift_preserves_exact_six_tick_edge_across_opening():
    for shift in (0, 1, 10, 100):
        data = scene(*((t + shift) * 30 - 6 for t in ANCHORS))
        data["start_s"] = shift
        assert diagnose(data)["diagnostic"]["seconds"] == len(ANCHORS)
