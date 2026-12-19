"""Two-pass, in-memory observation of one public test replay, outside research capture.

The caller authenticates the immutable bytes and the isolated Gem installation.
No match identifiers, raw packet clocks, chat or account fields leave the parser.
Only the aggregate returned by the data layer may be exported.
"""

import math

from .decision_mana import server_build
from .gem_camp_evidence import TEAM_CLASSES, _observers, _position, _unique_entity, _unit
from .gem_capture_v3 import LANE_CREEPS
from .review_study_capture import COUNTERS, EVENT_FIELDS
from .review_study_clock import ClockCollector, _index, parser_identity

BUILD = 6986
START, STOP = 600, 1500
UNITS = (*LANE_CREEPS, "CDOTA_BaseNPC_Creep_Neutral")
FIELDS = (
    "entity_index",
    "entity_serial",
    "class_name",
    "team",
    "life_state",
    "health",
    "visibility",
    "x",
    "y",
)


def _parser_type(base):
    """The base delays ServerInfo until after schema selection. Bind it first."""

    class Parser(base):
        schema_build = None

        def _on_server_info(self, message):
            if (
                server_build(message) != BUILD
                or self.game_build not in (0, BUILD)
                or not math.isclose(message.tick_interval, 1 / 30, abs_tol=1e-6)
            ):
                raise ValueError("Unsupported test replay server or tick interval")
            self.game_build = BUILD
            super()._on_server_info(message)
            if self.game_build != BUILD:
                raise ValueError("Test replay build changed")

        def _on_send_tables(self, data):
            if (
                self.entity_manager is not None
                or self.schema_build is not None
                or self.game_build != BUILD
                or server_build(self._pending_server_info) != BUILD
            ):
                raise ValueError("Test replay requires a build before its schema")
            super()._on_send_tables(data)
            self.schema_build = self.game_build

    return Parser


class _Clock(ClockCollector):
    def combat(self, entry):
        # Only the bounded, second-pass handler below reads gameplay payloads.
        pass

    def run(self):
        self.parser.parse()
        identity = parser_identity(self.parser)
        mapping, selected, _ = _index(self.starts, self.ends, identity)
        terminal = mapping[identity["post_game_tick"]][0]
        if (
            self.parser.schema_build != BUILD
            or identity["game_build"] != BUILD
            or terminal < STOP
            or abs(terminal - identity["duration_s"]) > 2
        ):
            raise ValueError("Test replay lacks a verified endpoint or schema")
        window = [row for row in selected if START <= row[0] < STOP]
        if [row[0] for row in window] != list(range(START, STOP)):
            raise ValueError("Incomplete test replay window")
        return identity, mapping, window


def _frame(parser, second):
    em = parser.entity_manager
    active = list(em.all_active())
    names = parser.string_tables.get_by_name("EntityNames")
    unit_names = parser.string_tables.get_by_name("UnitNames")
    teams = {team: _unique_entity(active, classes) for team, classes in TEAM_CLASSES.items()}

    def short(entity):
        unit = _unit(entity, teams, names, unit_names)
        return {field: unit[field] for field in FIELDS}

    heroes, units, camps = {}, [], []
    for name, (identity, evidence) in _observers(em, active, names).items():
        row = short(em.find_by_handle(evidence["selected_handle"]))
        team = teams["radiant" if identity["team"] == 2 else "dire"]
        slot = identity["slot"]
        row["player_slot"] = slot + (128 if identity["team"] == 3 else 0)
        row["resource_index"] = identity["resource_index"]
        row["counters"] = {
            kind: None if team is None else team.get(f"m_vecDataTeam.{slot:04d}.{COUNTERS[kind]}")
            for kind in ("creep", "neutral")
        }
        heroes[name] = row
    for entity in active:
        cls = entity.get_class_name()
        if cls in UNITS:
            units.append(short(entity))
        elif cls == "CDOTA_NeutralSpawner":
            camps.append({axis: _position(entity, axis) for axis in ("x", "y")})
    return dict(t=second, tick=parser.tick, heroes=heroes, units=units, camps=camps)


def capture(payload: bytes):
    """Freeze the native clock before reading pre-update entities and delivered events."""
    from gem.parser import ReplayParser

    parser_type = _parser_type(ReplayParser)
    clock = _Clock(parser_type(payload))
    identity, mapping, window = clock.run()
    parser = parser_type(payload)
    repeated = _Clock(parser)
    schedule = {tick: (t, net) for t, tick, net in window}
    frames, events = {}, []

    def sample(net_tick):
        tick = parser.tick
        if tick not in schedule:
            return
        t, expected = schedule[tick]
        if net_tick != expected:
            raise ValueError("Native tick changed during capture")
        if t not in frames:
            frames[t] = _frame(parser, t)

    def combat(entry):
        if entry.log_type not in ("GOLD", "DAMAGE", "DEATH"):
            return
        tick = entry.tick
        if tick not in mapping:
            raise ValueError("Unmapped combat log event")
        t = mapping[tick][0]
        if START <= t < STOP:
            fields = {key: getattr(entry, key, None) for key in EVENT_FIELDS}
            events.append(dict(t=t, tick=tick, **fields))

    parser.on_tick_start(sample)
    parser.on_combat_log_entry(combat)
    if (
        repeated.run() != (identity, mapping, window)
        or clock.starts != repeated.starts
        or clock.ends != repeated.ends
        or [(t, frame["tick"]) for t, frame in frames.items()]
        != [(t, tick) for t, tick, _ in window]
    ):
        raise ValueError("Test replay clock, identity or sampling changed across passes")
    return frames, events
