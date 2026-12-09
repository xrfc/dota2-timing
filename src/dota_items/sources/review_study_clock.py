"""Native packet-end clock ledger; no entity features or research admission.

Packet reception ticks remain the event join key. Combat-wire time is retained
separately: a timestamp inside an event need not equal its delivery packet time.
Identical full-packet callbacks are retained; conflicting duplicates are errors.
"""

import hashlib
import json
import math
import re
from collections import Counter

from .gem_capture import require_complete_parse

SCHEMA = "review-study-native-clock/1"
PASS_SCHEMA = "review-study-clock-pass/1"
STRATEGY = "native_packet_end_clock_with_first_tick_start_entities/1"
EVENT_TYPES = frozenset(("GOLD", "DEATH", "DAMAGE", "ABILITY", "ITEM", "BUYBACK"))
HASH = re.compile(r"[a-f0-9]{64}\Z")
NATIVE_FIELDS = (
    "m_bGamePaused",
    "m_nPauseStartTick",
    "m_nTotalPausedTicks",
    "m_flGameStartTime",
)
IDENTITY_FIELDS = (
    "match_id",
    "game_build",
    "game_start_tick",
    "post_game_tick",
    "duration_s",
    "truncated_at_tick",
    "parse_error",
)


def clock_digest(value):
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _pair(tick, net_tick):
    _require(
        type(tick) is int and type(net_tick) is int and net_tick >= 0,
        "Native clock requires integer replay/network ticks",
    )
    return [tick, net_tick]


def parser_identity(parser):
    """duration_s is the independent combat-wire GAME_STATE 6 minus 5 clock."""
    require_complete_parse(parser)
    result = {name: getattr(parser, name, None) for name in IDENTITY_FIELDS}
    _identity(result)
    return result


def _identity(value):
    _require(
        type(value) is dict and set(IDENTITY_FIELDS) <= set(value),
        "Native clock lacks parser identity",
    )
    _require(
        all(type(value[k]) is int and value[k] > 0 for k in ("match_id", "game_build"))
        and type(value["game_start_tick"]) is int
        and value["game_start_tick"] >= 0
        and type(value["post_game_tick"]) is int
        and value["post_game_tick"] > value["game_start_tick"]
        and _finite(value["duration_s"])
        and value["duration_s"] > 0
        and value["parse_error"] is None
        and value["truncated_at_tick"] is None,
        "Native clock requires complete parser match/build/end evidence",
    )


def native_fields(parser):
    """Read only game-rule clock scalars after the whole packet has been applied."""
    if parser.entity_manager is None or not getattr(parser, "_net_tick_seen", False):
        return None
    entity = parser.entity_manager.find_by_class_name("CDOTAGamerulesProxy")
    if entity is None:
        return None
    _require(
        entity.get("m_pGameRules.m_fGameTime") is None,
        "Legacy game-time field is outside the native pause-clock strategy",
    )
    return [entity.get("m_pGameRules." + name) for name in NATIVE_FIELDS]


def _raw_time(fields, net_tick):
    _require(type(fields) is list and len(fields) == 4, "Native clock fields are incomplete")
    paused, pause_start, total, start_time = fields
    _require(
        type(paused) is bool
        and type(pause_start) is int
        and pause_start >= 0
        and type(total) is int
        and total >= 0
        and _finite(start_time)
        and start_time >= 0,
        "Native clock has invalid or absent pause fields",
    )
    _require(
        not paused or 0 < pause_start <= net_tick,
        "Native clock pause starts after the receiving packet",
    )
    raw = (pause_start if paused else net_tick) - total
    _require(raw >= 0, "Native clock has negative unpaused engine ticks")
    return raw


def _index(tick_starts, packet_ends, identity):
    """Validate native evidence and derive a map without interpolation or clamping."""
    _identity(identity)
    _require(
        type(tick_starts) is list and type(packet_ends) is list and tick_starts and packet_ends,
        "Native clock callbacks are missing",
    )
    starts, duplicate_starts = {}, 0
    previous = None
    for row in tick_starts:
        _require(type(row) is list and len(row) == 2, "Invalid tick-start callback")
        tick, net = _pair(*row)
        if previous is not None:
            _require(
                tick >= previous[0] and net >= previous[1],
                "Native clock tick-start callbacks moved backwards",
            )
        if tick in starts:
            _require(starts[tick] == net, "Conflicting duplicate tick-start callback")
            duplicate_starts += 1
        starts[tick], previous = net, row
    raw_map, anchors, duplicate_ends, unavailable_prefix = {}, set(), 0, 0
    previous, previous_raw, previous_total = None, None, 0
    for row in packet_ends:
        _require(type(row) is list and len(row) == 3, "Invalid packet-end callback")
        tick, net = _pair(*row[:2])
        fields = row[2]
        if previous is not None:
            _require(
                tick >= previous[0] and net >= previous[1],
                "Native clock packet-end callbacks moved backwards",
            )
            if tick == previous[0]:
                _require(row == previous, "Conflicting duplicate native clock packet")
                duplicate_ends += 1
        previous = row
        if fields is None:
            _require(not raw_map, "Native clock fields disappeared after initialization")
            unavailable_prefix += 1
            continue
        _require(tick >= 0, "Native clock has a negative replay tick")
        raw = _raw_time(fields, net)
        _require(
            previous_raw is None or raw >= previous_raw,
            "Native unrounded packet-end clock moved backwards",
        )
        _require(fields[2] >= previous_total, "Native total paused ticks decreased")
        previous_raw, previous_total = raw, fields[2]
        if fields[3] != 0:
            anchors.add(fields[3])
        raw_map[tick] = (net, raw)
    _require(len(anchors) == 1, "Native game-start anchor is missing or changed")
    anchor = next(iter(anchors))
    mapping = {
        tick: (math.floor(raw / 30 + 0.5) - math.floor(anchor + 0.5), net, raw)
        for tick, (net, raw) in raw_map.items()
    }
    start, end = identity["game_start_tick"], identity["post_game_tick"]
    _require(
        start in mapping and end in mapping and mapping[end][0] > 0,
        "Native clock lacks exact game-start or terminal ticks",
    )
    for tick, (_second, net, _raw) in mapping.items():
        _require(starts.get(tick) == net, "Native packet tick lacks its exact tick-start callback")
    first_native_tick = min(mapping)
    for tick, net in tick_starts:
        if tick >= first_native_tick:
            _require(
                tick in mapping and mapping[tick][1] == net,
                "Tick-start callback lacks its exact native packet mapping",
            )
    for tick, _net, fields in packet_ends:
        if tick >= start:
            _require(
                fields is not None and fields[3] == anchor,
                "Native game-start anchor disappeared after the game-start marker",
            )
    selected, last = [], None
    seen = set()
    for tick, net in tick_starts:
        if tick < start:
            continue
        _require(
            tick in mapping and mapping[tick][1] == net,
            "Tick-start callback lacks its exact native packet mapping",
        )
        if tick in seen:
            continue
        seen.add(tick)
        second = mapping[tick][0]
        _require(second >= 0, "Native clock is negative after the game-start marker")
        if last is None or second != last:
            # The game-start marker may arrive after second zero. Keep the
            # first observed sample; never backfill it with pregame entities.
            # Continuous samples thereafter are this implementation's support
            # boundary, not a research-protocol inclusion criterion.
            _require(
                last is None or second == last + 1,
                "Native clock is missing a sampled game second",
            )
            selected.append([second, tick, net])
            last = second
    _require(
        selected and selected[-1][1] <= max(mapping) and last >= mapping[end][0],
        "Native clock sampling stops before the complete game end",
    )
    summary = dict(
        tick_start_callbacks=len(tick_starts),
        packet_end_callbacks=len(packet_ends),
        identical_tick_start_duplicates=duplicate_starts,
        identical_packet_end_duplicates=duplicate_ends,
        unavailable_prefix_callbacks=unavailable_prefix,
        mapped_ticks=len(mapping),
        selected_frames=len(selected),
        first_observed_second=selected[0][0],
        initial_missing_seconds_count=selected[0][0],
        initial_missing_seconds_range=([0, selected[0][0] - 1] if selected[0][0] else None),
        last_observed_second=last,
        selected_frames_sha256=clock_digest(selected),
        game_start_time_s=anchor,
        native_total_paused_ticks=previous_total,
    )
    return mapping, selected, summary


def event_header(entry):
    """Keep wire timestamps for diagnosis; do not replace the reception tick axis."""
    kind, tick = entry.log_type, entry.tick
    wire, timestamp = getattr(entry, "game_time_s", None), getattr(entry, "timestamp_s", None)
    _require(kind in EVENT_TYPES and type(tick) is int, "Invalid research event tick/type")
    _require(wire is None or type(wire) is int, "Invalid combat-wire game second")
    _require(timestamp is None or _finite(timestamp), "Invalid combat-wire timestamp")
    return [kind, tick, wire, timestamp]


def validate_event_clocks(events, clock, mapping):
    """Authenticate delivered-event times without treating wire time as a substitute."""
    _require(type(events) is list, "Research capture lacks explicit events")
    headers = []
    for event in events:
        _require(type(event) is dict, "Invalid research event record")
        kind, tick, second = event.get("log_type"), event.get("tick"), event.get("t")
        _require(
            kind in EVENT_TYPES
            and type(tick) is int
            and tick in mapping
            and type(second) is int
            and second == mapping[tick][0],
            "Research event disagrees with its native reception clock",
        )
        _require(
            {"wire_game_time_s", "wire_timestamp_s", "native_minus_wire_seconds"} <= event.keys(),
            "Research event lacks explicit independent wire-time evidence",
        )
        wire, timestamp = event["wire_game_time_s"], event["wire_timestamp_s"]
        _require(
            (wire is None or type(wire) is int)
            and (timestamp is None or _finite(timestamp))
            and event["native_minus_wire_seconds"] == (None if wire is None else second - wire),
            "Research combat-wire time or difference is invalid",
        )
        headers.append([kind, tick, wire, timestamp])
    _require(
        len(headers) == clock["event_count"]
        and clock_digest(headers) == clock["event_headers_sha256"],
        "Research events differ from the verified clock-pass callbacks",
    )


def seal_clock(
    tick_starts,
    packet_ends,
    identity,
    headers,
    *,
    replay_sha256,
    compat_manifest_sha256,
    gem_diagnostic=None,
):
    """Seal raw scalar evidence; useful for synthetic fixtures as well as parsing."""
    mapping, _selected, summary = _index(tick_starts, packet_ends, identity)
    _require(
        all(row[1] in mapping for row in headers),
        "Research event lacks its exact native packet clock",
    )
    identity = {**identity, "post_game_seconds": mapping[identity["post_game_tick"]][0]}
    record = dict(
        schema=SCHEMA,
        strategy=STRATEGY,
        replay_sha256=replay_sha256,
        compat_manifest_sha256=compat_manifest_sha256,
        parser=identity,
        tick_starts=tick_starts,
        packet_ends=packet_ends,
        summary=summary,
        tick_start_sha256=clock_digest(tick_starts),
        packet_end_sha256=clock_digest(packet_ends),
        map_sha256=clock_digest([[tick, *values] for tick, values in mapping.items()]),
        event_headers_sha256=clock_digest(headers),
        event_count=len(headers),
        gem_diagnostic=gem_diagnostic or {},
    )
    validate_clock(record)
    return record


def validate_clock(record):
    """Pure verification shared by capture and data; never reads files or entities."""
    _require(
        type(record) is dict
        and record.get("schema") == SCHEMA
        and record.get("strategy") == STRATEGY,
        "Unregistered native clock strategy",
    )
    for name in (
        "replay_sha256",
        "compat_manifest_sha256",
        "tick_start_sha256",
        "packet_end_sha256",
        "map_sha256",
        "event_headers_sha256",
    ):
        _require(
            type(record.get(name)) is str and HASH.fullmatch(record[name]),
            "Native clock source or callback hash is missing",
        )
    _require(
        type(record.get("event_count")) is int and record["event_count"] >= 0,
        "Native clock event count is invalid",
    )
    mapping, selected, summary = _index(
        record.get("tick_starts"), record.get("packet_ends"), record.get("parser")
    )
    _require(
        record["tick_start_sha256"] == clock_digest(record["tick_starts"])
        and record["packet_end_sha256"] == clock_digest(record["packet_ends"])
        and record["map_sha256"]
        == clock_digest([[tick, *values] for tick, values in mapping.items()])
        and record.get("summary") == summary
        and record["parser"].get("post_game_seconds")
        == mapping[record["parser"]["post_game_tick"]][0],
        "Native clock map/callback/terminal binding changed",
    )
    return mapping, selected


def pass_receipt(clock):
    return {
        "schema": PASS_SCHEMA,
        **{
            name: clock[name]
            for name in (
                "strategy",
                "replay_sha256",
                "compat_manifest_sha256",
                "parser",
                "summary",
                "tick_start_sha256",
                "packet_end_sha256",
                "map_sha256",
                "event_headers_sha256",
                "event_count",
            )
        },
    }


class ClockCollector:
    """Observe callback order and raw clock scalars without collecting entity features."""

    def __init__(self, parser):
        self.parser = parser
        self.starts, self.ends, self.headers = [], [], []
        parser.on_tick_start(self.tick_start)
        parser._on_packet_end(self.packet_end)
        parser.on_combat_log_entry(self.combat)

    def tick_start(self, net_tick):
        self.starts.append(_pair(self.parser.tick, net_tick))

    def packet_end(self, tick):
        _require(tick == self.parser.tick, "Packet-end callback differs from its parser tick")
        self.ends.append([*_pair(tick, self.parser.net_tick), native_fields(self.parser)])

    def combat(self, entry):
        if entry.log_type in EVENT_TYPES:
            self.headers.append(event_header(entry))

    def finish(self, *, replay_sha256, compat_manifest_sha256):
        identity = parser_identity(self.parser)
        mapping, _selected, _summary = _index(self.starts, self.ends, identity)
        differences = Counter()
        for tick, (second, _net, _raw) in mapping.items():
            old = self.parser.game_clock.game_seconds_at(tick)
            differences["unknown" if old is None else str(second - old)] += 1
        return seal_clock(
            self.starts,
            self.ends,
            identity,
            self.headers,
            replay_sha256=replay_sha256,
            compat_manifest_sha256=compat_manifest_sha256,
            gem_diagnostic={
                "meaning": "comparison_only_not_clock_truth",
                "native_minus_gem_seconds": dict(differences),
            },
        )
