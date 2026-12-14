"""In-memory Gem adapter for arrival evidence, independent of the frozen opening decoder.

The input is a stream of *inner* packets, a dedicated entity manager and a sealed clock.
No demo is opened here. The caller owns the input identities and initial entity state.
Gem rejects a short declared payload but ignores fewer than eight trailing bits.
Missing whole messages or packets cannot be detected from an inner payload alone.
All observations are retrospective. A stable index at reception is not a wire handle
at the instant of damage, nor does a dispatch position identify a killing shot.
"""

import hashlib
import math
import re
from collections import defaultdict, deque
from copy import deepcopy
from importlib.metadata import version

from .gem_capture_v3 import NULL_HANDLE
from .projectile_flights import entity_ref, field
from .review_study_clock import clock_digest, native_fields, validate_clock

SCHEMA = "attack-arrival-packet/2"
GEM_VERSION = "0.10.0"
EVENTS = ("entity_hurt", "entity_killed", "last_hit")
_INT_FIELDS = {3: "val_long", 4: "val_short", 5: "val_byte"}


def _require_version():
    if version("gem-dota") != GEM_VERSION:
        raise ValueError(f"{SCHEMA} requires gem-dota=={GEM_VERSION}")


def _require_target(target_id):
    if type(target_id) is not str or not re.fullmatch(
        "[1-9][0-9]{0,4}-(0|[1-9][0-9]{0,5})", target_id
    ):
        raise ValueError("Expected target entity index-serial")
    index, serial = map(int, target_id.split("-"))
    if index >= 1 << 14 or serial >= 1 << 17 or (serial << 14 | index) == NULL_HANDLE:
        raise ValueError("Invalid target entity index or serial")


def _read(event, name, *, damage=False):
    # Gem 0.10's getters validate the registered field type, but return protobuf
    # defaults for a missing value in a present key. There is no public presence
    # accessor on GameEvent. Keep the version-specific key access local.
    definition = event.schema.fields.get(name)
    if definition is None:
        return None, "missing_field"
    index, declared = definition
    if not 0 <= index < len(event._keys):
        return None, "missing_key"
    key = event._keys[index]
    attribute = ({2: "val_float"} if damage else _INT_FIELDS).get(declared)
    if attribute is None or field(key, "type") != declared:
        return None, "wrong_type"
    if any(f.name.startswith("val_") and f.name != attribute for f, _ in key.ListFields()):
        return None, "conflicting_values"
    if not key.HasField(attribute):
        return None, "missing_value"
    value, error = (event.get_float if damage else event.get_int32)(name)
    if (
        error
        or not math.isfinite(value)
        or value < 0
        or declared == 5
        and value > 255
        or declared == 4
        and value > 32767
    ):
        return None, "invalid_value"
    return value, None


def _resolve(event, name, manager, changed):
    index, reason = _read(event, name)
    if reason:
        return None, reason
    if not 0 < index < 1 << 14:
        return None, "invalid_index"
    if index in changed:
        return None, "lifetime_changed"
    unit = manager.find(index)
    if unit is None or not unit.active:
        return None, "inactive_or_missing"
    if unit.get_index() != index:
        raise ValueError("Entity manager returned a different slot")
    reference = entity_ref(unit)
    _require_target(reference)
    return reference, None


def _conflict(message, number, name, size):
    # GameEvent drops both the wire ID and the optional name. Check the
    # original protobuf before calling Gem's ID-only dispatcher.
    if field(message, "eventid") != number:
        return "event_id_conflict"
    if field(message, "event_name") not in (None, name):
        return "event_name_conflict"
    if len(message.keys) > size:
        return "unregistered_key"
    return None


def entity_event(manager, target_id, event, *, changed_indices=(), raw_event=None):
    """Read one actual GameEvent. Pass every index created, removed or re-entered this packet.

    Unmatched events contain only a reason. The target and source identities on a
    match describe active entities at reception. PlayerID is a separate native hint.
    A callback alone cannot certify the discarded wire header. A missing original
    is an unmatched observation. The packet reader supplies the message itself.
    """
    _require_version()
    _require_target(target_id)
    from gem.state.game_events import GameEvent

    if type(event) is not GameEvent:
        raise ValueError("Expected the registered Gem GameEvent")
    # Both lookups must see the same lifetime changes even for a one-shot iterator.
    changes = tuple(changed_indices)
    if any(type(i) is not int or not 0 <= i < 1 << 14 for i in changes):
        raise ValueError("Invalid changed entity index")
    changed_indices = frozenset(changes)
    kind = event.schema.name
    if kind not in EVENTS:
        raise ValueError("Unregistered arrival event")
    if raw_event is None:
        return dict(kind=kind, unmatched="missing_wire_header")
    from gem.proto.gameevents_pb2 import CMsgSource1LegacyGameEvent

    if type(raw_event) is not CMsgSource1LegacyGameEvent:
        raise ValueError("Expected a raw legacy event")
    reason = _conflict(raw_event, event.schema.event_id, kind, len(event.schema.fields))
    # Compare bytes to handle NaNs and signed zero identically on both sides.
    if (
        reason
        or len(event._keys) != len(raw_event.keys)
        or any(
            a.SerializeToString() != b.SerializeToString()
            for a, b in zip(event._keys, raw_event.keys, strict=True)
        )
    ):
        return dict(kind=kind, unmatched=reason or "event_payload_conflict")
    victim = "EntKilled" if kind == "last_hit" else "entindex_killed"
    target, reason = _resolve(event, victim, manager, changed_indices)
    if reason or target != target_id:
        return dict(kind=kind, unmatched=reason or "different_target")
    row = dict(
        kind=kind,
        target_id=target,
        identity_basis="active_at_reception",
        event_target_id=None,
        event_source_id=None,
    )
    if kind == "last_hit":
        row["player_id"], row["player_unknown"] = _read(event, "PlayerID")
    else:
        row["source_id"], row["source_unknown"] = _resolve(
            event, "entindex_attacker", manager, changed_indices
        )
    if kind == "entity_hurt":
        row["value"], row["damage_unknown"] = _read(event, "damage", damage=True)
    return row


def packet_reader(clock, target_id, entity_manager):
    """Create a stateful, single-stream reader for sequential read_packet(tick, data) calls.

    The supplied entity manager is advanced by Gem. Discard it and the reader on
    error. A clock authenticates callback timing, not the source of arbitrary bytes.
    Use an independent manager for each test or stream.
    """
    _require_version()
    _require_target(target_id)
    from gem.parser import _SVC_PACKET_ENTITIES, ReplayParser, _read_inner_messages
    from gem.proto.netmessages_pb2 import CSVCMsg_PacketEntities
    from gem.state.entities import EntityOp

    mapping, _ = validate_clock(clock)
    ends = deepcopy(clock["packet_ends"])
    starts = deque(map(tuple, clock["tick_starts"]))
    binding = {k: clock[k] for k in ("replay_sha256", "packet_end_sha256", "map_sha256")}
    binding.update({k: clock["parser"][k] for k in ("match_id", "game_build")})
    if entity_manager.game_build != binding["game_build"]:
        raise ValueError("Entity manager and clock build differ")

    class Reader(ReplayParser):
        def __init__(self):
            super().__init__(b"")
            self.entity_manager = entity_manager
            self.string_tables = entity_manager.string_tables
            self._next = 0
            self._failed = False
            self._definitions = {}
            self._names = {}
            self._transcript = hashlib.sha256()
            self._unresolved = 0
            self.on_entity(self._update)
            self.on_tick_start(self._start)
            for name in EVENTS:
                self.on_game_event(name, self._receive)

        def _start(self, net_tick):
            if not starts or starts.popleft() != (self.tick, net_tick):
                raise ValueError("Unexpected network tick-start callback")

        def _dispatch_inner(self, type_id, payload):
            # Gem uses a stable priority sort. Equal byte strings in the same
            # class must still retain every occurrence, including duplicates.
            positions = self._indices[type_id, payload]
            if not positions:
                raise ValueError("Unregistered inner message")
            self._dispatch.append(positions.popleft())
            if type_id != _SVC_PACKET_ENTITIES:
                return super()._dispatch_inner(type_id, payload)
            # Gem silently skips the second non-delta update, even when that
            # packet would remove our target. No later slot is trustworthy.
            update = CSVCMsg_PacketEntities.FromString(payload)
            em = self.entity_manager
            if em.class_id_size <= 0 or (not update.legacy_is_delta and em._full_packets):
                raise ValueError("Gem would skip an entity update")
            if (
                field(update, "updated_entries") is None
                or not 0 <= update.updated_entries <= 1 << 14
                or bool(update.updated_entries) != bool(update.entity_data)
            ):
                raise ValueError("Invalid entity update count")
            before = len(self._updates)
            super()._dispatch_inner(type_id, payload)
            if len(self._updates) - before != update.updated_entries:
                raise ValueError("Incomplete entity update dispatch")
            return None

        def _position(self):
            return dict(wire_index=self._dispatch[-1], dispatch_index=len(self._dispatch) - 1)

        def _update(self, entity, op):
            if op & (EntityOp.CREATED | EntityOp.LEFT | EntityOp.ENTERED | EntityOp.DELETED):
                self._changed.add(entity.get_index())
            self._updates.append(dict(**self._position(), entity_id=entity_ref(entity), op=op.name))

        def _on_game_event_list(self, message):
            # Gem's field map silently takes the last definition. Once the map
            # exists a GameEvent alone cannot recover a shadowed field name.
            for spec in message.descriptors:
                number = field(spec, "eventid")
                names = tuple((field(k, "name"), field(k, "type")) for k in spec.keys)
                definition = (field(spec, "name"), names)
                if (
                    number is None
                    or number < 0
                    or not definition[0]
                    or self._names.setdefault(definition[0], number) != number
                    or any(not name or code is None for name, code in names)
                    or len({name for name, _ in names}) != len(names)
                    or self._definitions.setdefault(number, definition) != definition
                ):
                    raise ValueError("Ambiguous game event definition")
            return super()._on_game_event_list(message)

        def _on_game_event(self, message):
            self._server_tick = field(message, "server_tick")
            number = field(message, "eventid")
            if number not in self._definitions:
                self._unknown.append(
                    dict(**self._position(), server_tick=self._server_tick, event_id=number)
                )
                return
            name, fields = self._definitions[number]
            conflict = _conflict(message, number, name, len(fields))
            if conflict:
                self._unknown.append(
                    dict(
                        **self._position(),
                        server_tick=self._server_tick,
                        event_id=number,
                        reason=conflict,
                        declared=name,
                        explicit=field(message, "event_name"),
                    )
                )
                return
            self._raw_event = message
            try:
                return super()._on_game_event(message)
            finally:
                self._raw_event = None

        def _receive(self, event):
            self._events.append((self._position(), self._server_tick, event, self._raw_event))

        def read_packet(self, tick, data):
            """Expose rows only after all entity updates and the packet clock agree."""
            if self._failed:
                raise ValueError("Discard failed packet reader")
            self._failed = True
            if type(data) is not bytes:
                raise ValueError("Expected immutable inner packet bytes")
            if type(tick) is not int or self._next >= len(ends) or tick != ends[self._next][0]:
                raise ValueError("Packet does not match the next clock receipt")
            self.tick = tick
            self._indices = defaultdict(deque)
            self._dispatch, self._updates, self._events, self._changed = [], [], [], set()
            self._unknown = []
            wire = _read_inner_messages(data)
            for i, message in enumerate(wire):
                self._indices[message].append(i)
            self._dispatch_inner_packet(data)
            if len(self._dispatch) != len(wire):
                raise ValueError("Missing inner message")
            if self._next + 1 == len(ends) or ends[self._next + 1][0] != tick:
                if starts and starts[0][0] <= tick:
                    raise ValueError("Missing network tick-start callback")
            clock_row = [tick, self.net_tick, native_fields(self)]
            if clock_digest(clock_row) != clock_digest(ends[self._next]):
                raise ValueError("Packet differs from sealed network or pause clock")
            if self.entity_manager.game_build != binding["game_build"]:
                raise ValueError("Entity build changed during dispatch")
            second, net, raw = mapping.get(tick, (None, self.net_tick, None))
            events, unmatched = [], []
            for position, server_tick, event, original in self._events:
                row = entity_event(
                    self.entity_manager,
                    target_id,
                    event,
                    changed_indices=self._changed,
                    raw_event=original,
                )
                row.update(position, server_tick=server_tick, occurrence_order=None)
                (unmatched if "unmatched" in row else events).append(row)
            result = dict(
                schema=SCHEMA,
                gem_version=GEM_VERSION,
                **binding,
                target_id=target_id,
                packet_sha256=hashlib.sha256(data).hexdigest(),
                confirmable_at=dict(packet_index=self._next, replay_tick=tick, phase="packet_end"),
                net_tick=net,
                simulation_tick=raw,
                game_second=second,
                wire_types=[kind for kind, _ in wire],
                dispatch_order=self._dispatch.copy(),
                entity_updates=self._updates.copy(),
                events=events,
                unmatched=unmatched,
                unresolved_definitions=self._unknown.copy(),
            )
            self._unresolved += len(self._unknown)
            self._transcript.update(bytes.fromhex(clock_digest([tick, result["packet_sha256"]])))
            self._next += 1
            self._failed = False
            return result

        def finish(self):
            """Prove receipt coverage against this ledger, never completeness of the replay."""
            if self._failed or starts or self._next != len(ends):
                raise ValueError("Incomplete or failed packet stream")
            return dict(
                schema=SCHEMA,
                **binding,
                gem_version=GEM_VERSION,
                target_id=target_id,
                packet_count=self._next,
                transcript_sha256=self._transcript.hexdigest(),
                unresolved_definitions=self._unresolved,
            )

    return Reader()
