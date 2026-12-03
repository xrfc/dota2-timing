"""Native clock evidence rejects interpolation, ambiguous duplicates and drift."""

from copy import deepcopy

import pytest

from dota_items.sources import review_study_clock as clock


def identity(end=61):
    return dict(
        match_id=123,
        game_build=6999,
        game_start_tick=1,
        post_game_tick=end,
        duration_s=2,
        parse_error=None,
        truncated_at_tick=None,
    )


def seal(starts=None, ends=None, headers=None, parser=None):
    starts = [[tick, tick + 2984] for tick in (1, 31, 61)] if starts is None else starts
    ends = [[tick, net, [False, 0, 0, 100.0]] for tick, net in starts] if ends is None else ends
    return clock.seal_clock(
        starts,
        ends,
        identity() if parser is None else parser,
        [] if headers is None else headers,
        replay_sha256="a" * 64,
        compat_manifest_sha256="b" * 64,
    )


def test_native_clock_keeps_original_ticks_and_complete_first_samples():
    value = seal()
    mapping, selected = clock.validate_clock(value)
    assert mapping[31] == (1, 3015, 3015)
    assert selected == [[0, 1, 2985], [1, 31, 3015], [2, 61, 3045]]
    assert value["parser"]["post_game_seconds"] == 2
    assert value["summary"]["selected_frames"] == 3
    assert value["summary"]["first_observed_second"] == 0
    assert value["summary"]["initial_missing_seconds_count"] == 0
    assert value["summary"]["initial_missing_seconds_range"] is None


@pytest.mark.parametrize("first", [1, 1_000_000])
def test_initial_missing_seconds_are_bounded_evidence_not_inserted_samples(first):
    starts = [[tick, tick + 2984 + first * 30] for tick in (1, 31, 61)]
    value = seal(starts)
    mapping, selected = clock.validate_clock(value)
    assert selected == [[first + index, tick, net] for index, (tick, net) in enumerate(starts)]
    assert mapping[1][0] == first
    assert value["summary"]["first_observed_second"] == first
    assert value["summary"]["initial_missing_seconds_count"] == first
    assert value["summary"]["initial_missing_seconds_range"] == [0, first - 1]
    assert value["summary"]["selected_frames"] == 3
    value["summary"]["initial_missing_seconds_count"] = 0
    with pytest.raises(ValueError, match="binding changed"):
        clock.validate_clock(value)


def test_positive_initial_second_does_not_admit_a_later_internal_gap():
    with pytest.raises(ValueError, match="missing a sampled"):
        seal([[1, 3015], [61, 3075]])


def test_pregame_zero_is_not_backfilled_and_negative_game_sample_is_rejected():
    value = seal(parser={**identity(), "game_start_tick": 31})
    assert clock.validate_clock(value)[1] == [[1, 31, 3015], [2, 61, 3045]]
    assert value["summary"]["initial_missing_seconds_range"] == [0, 0]
    ends = [[tick, tick + 2984, [False, 0, 0, 101.0]] for tick in (1, 31, 61)]
    with pytest.raises(ValueError, match="negative after"):
        seal(ends=ends)


def test_pause_baseline_increment_is_read_natively_without_gem_interval_sums():
    starts = [[tick, tick + 2984] for tick in (1, 31, 32, 90, 121)]
    fields = [
        [False, 0, 0, 100.0],
        [False, 0, 0, 100.0],
        [True, 3016, 1, 100.0],
        [False, 0, 59, 100.0],
        [False, 0, 59, 100.0],
    ]
    ends = [[tick, net, field] for (tick, net), field in zip(starts, fields, strict=True)]
    value = seal(starts, ends, parser=identity(121))
    mapping, selected = clock.validate_clock(value)
    assert mapping[32] == (1, 3016, 3015)
    assert mapping[90][0] == 1
    assert selected == [[0, 1, 2985], [1, 31, 3015], [2, 121, 3105]]
    assert value["summary"]["native_total_paused_ticks"] == 59
    changed = deepcopy(ends)
    changed[2][2][2] = 2
    with pytest.raises(ValueError, match="unrounded"):
        seal(starts, changed, parser=identity(121))


def test_identical_full_packet_repetitions_are_counted_and_cannot_replace_first_tick():
    starts = [[1, 2985], [1, 2985], [31, 3015], [61, 3045]]
    value = seal(starts)
    assert value["summary"]["identical_tick_start_duplicates"] == 1
    assert value["summary"]["identical_packet_end_duplicates"] == 1
    assert clock.validate_clock(value)[1][0] == [0, 1, 2985]
    ends = deepcopy(value["packet_ends"])
    ends[1][2][3] = 100.01
    with pytest.raises(ValueError, match="Conflicting duplicate"):
        seal(starts, ends)


@pytest.mark.parametrize("field", ["tick_starts", "packet_ends"])
def test_missing_callback_tick_is_not_interpolated(field):
    value = seal()
    value[field].pop(1)
    with pytest.raises(ValueError, match="exact|mapping"):
        seal(value["tick_starts"], value["packet_ends"])


def test_missing_second_changed_anchor_absent_native_fields_and_unknown_event_tick_rejected():
    with pytest.raises(ValueError, match="missing a sampled"):
        seal([[1, 2985], [61, 3045]])
    value = seal()
    ends = deepcopy(value["packet_ends"])
    ends[1][2][3] = 101.0
    with pytest.raises(ValueError, match="anchor"):
        seal(ends=ends)
    ends[1][2] = None
    with pytest.raises(ValueError, match="disappeared"):
        seal(ends=ends)
    with pytest.raises(ValueError, match="event lacks"):
        seal(headers=[["GOLD", 32, 1, 101.0]])


@pytest.mark.parametrize("field", ["map_sha256", "packet_end_sha256", "tick_start_sha256"])
def test_serialized_clock_cannot_claim_different_callback_or_map_hash(field):
    value = seal()
    value[field] = "c" * 64
    with pytest.raises(ValueError, match="binding changed"):
        clock.validate_clock(value)


def test_wire_difference_is_preserved_without_replacing_event_reception_time():
    value = seal(headers=[["GOLD", 31, 0, 100.49]])
    mapping, _selected = clock.validate_clock(value)
    event = dict(
        log_type="GOLD",
        tick=31,
        t=1,
        wire_game_time_s=0,
        wire_timestamp_s=100.49,
        native_minus_wire_seconds=1,
    )
    clock.validate_event_clocks([event], value, mapping)
    event["t"] = 0
    with pytest.raises(ValueError, match="reception clock"):
        clock.validate_event_clocks([event], value, mapping)


def test_wire_unknown_is_explicit_and_event_inventory_must_match_first_pass():
    value = seal(headers=[["DAMAGE", 31, None, None]])
    mapping, _ = clock.validate_clock(value)
    event = dict(
        log_type="DAMAGE",
        tick=31,
        t=1,
        wire_game_time_s=None,
        wire_timestamp_s=None,
        native_minus_wire_seconds=None,
    )
    clock.validate_event_clocks([event], value, mapping)
    with pytest.raises(ValueError, match="callbacks"):
        clock.validate_event_clocks([], value, mapping)


@pytest.mark.parametrize("missing", ["tick_start", "packet_end"])
def test_valid_pregame_native_clock_requires_both_callback_sides(missing):
    starts = [[tick, tick + 2984] for tick in (1, 11, 31, 61)]
    ends = [[tick, net, [False, 0, 0, 101.0]] for tick, net in starts]
    if missing == "tick_start":
        starts.pop(0)
    else:
        ends.pop(1)
    parser = {**identity(), "game_start_tick": 31, "duration_s": 1}
    with pytest.raises(ValueError, match="exact"):
        seal(starts, ends, parser=parser)


def test_anchor_zero_after_game_start_is_not_backfilled_from_a_later_packet():
    value = seal()
    value["packet_ends"][1][2][3] = 0.0
    with pytest.raises(ValueError, match="anchor disappeared"):
        seal(value["tick_starts"], value["packet_ends"])
