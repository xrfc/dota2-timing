"""Independent research capture; raw omniscient evidence, never model features.

The caller verifies replay/patch/build identity and owns compressed publication.
All entity fields and visibility words are read before the same tick's updates.
No frozen producer or protocol implementation is modified by this producer.
"""

import math
from pathlib import Path

from dota_items.storage import file_hash

from .gem_camp_evidence import (
    TEAM_CLASSES,
    _observers,
    _position,
    _unique_entity,
    _unit,
    verify_compatibility,
)
from .gem_capture_v3 import LANE_CREEPS, NULL_HANDLE, _abilities, _items
from .review_study_clock import (
    EVENT_TYPES,
    ClockCollector,
    event_header,
    pass_receipt,
    validate_clock,
)
from .review_study_decoder import build_first_parser, decoder_evidence

SCHEMA = "review-study-capture/3"
COORDINATES = "unsigned_cell_space:cell*128+vec"
SAMPLING = "first_tick_start_before_entity_updates"
COUNTERS = {
    "creep": "m_iCreepKillGold",
    "neutral": "m_iNeutralKillGold",
    "last_hits": "m_iLastHitCount",
}
EVENT_FIELDS = (
    "log_type",
    "attacker_name",
    "target_name",
    "inflictor_name",
    "attacker_team",
    "target_team",
    "attacker_is_hero",
    "target_is_hero",
    "attacker_is_illusion",
    "target_is_illusion",
    "attacker_is_hero_present",
    "target_is_hero_present",
    "attacker_is_illusion_present",
    "target_is_illusion_present",
    "value",
    "gold_reason",
    "visible_radiant",
    "visible_dire",
    "will_reincarnate",
)


def _runtime():
    import gem
    from gem.parser import ReplayParser

    root = Path(gem.__file__).resolve().parent
    return build_first_parser(ReplayParser), root


def _number(value):
    if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
        raise ValueError("Research capture has a nonnumeric scalar")
    return value


def _equipment(hero, em, names):
    handles = {}
    for kind, field, count in (("items", "m_hItems", 17), ("abilities", "m_hAbilities", 32)):
        handles[kind] = {str(i): hero.get(f"{field}.{i:04d}") for i in range(count)}
    return {
        "abilities": _abilities(hero, em, names),
        "items": _items(hero, em, names),
        "equipment_handles": handles,
        "empty_handle": NULL_HANDLE,
    }


def _frame(parser, second, net_tick):
    em = parser.entity_manager
    result = dict(t=second, tick=parser.tick, net_tick=net_tick, heroes=[], units=[], camps=[])
    if em is None:
        return {**result, "status": "missing_entity_manager"}
    active = list(em.all_active())
    names = parser.string_tables.get_by_name("EntityNames")
    unit_names = parser.string_tables.get_by_name("UnitNames")
    teams = {team: _unique_entity(active, classes) for team, classes in TEAM_CLASSES.items()}
    observers = _observers(em, active, names)
    resource = _unique_entity(active, ("CDOTA_PlayerResource",))
    for hero, (identity, evidence) in sorted(observers.items()):
        entity = em.find_by_handle(evidence["selected_handle"])
        row = _unit(entity, teams, names, unit_names)
        row.update(identity, hero=hero, observer_evidence=evidence)
        row["player_slot"] = identity["slot"] + (128 if identity["team"] == 3 else 0)
        row.update(_equipment(entity, em, names))
        row.update(
            mana=_number(entity.get("m_flMana")),
            max_mana=_number(entity.get("m_flMaxMana")),
            move_speed=_number(entity.get("m_iMoveSpeed")),
            unit_state_raw=entity.get("m_nUnitState64"),
            raw_hero_id=None
            if resource is None
            else resource.get(
                f"m_vecPlayerTeamData.{identity['resource_index']:04d}.m_nSelectedHeroID"
            ),
        )
        team_data = teams["radiant" if identity["team"] == 2 else "dire"]
        row["counters"] = {}
        for kind, field in COUNTERS.items():
            value = (
                None
                if team_data is None
                else team_data.get(f"m_vecDataTeam.{identity['slot']:04d}.{field}")
            )
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError("Research cumulative counter must be nonnegative or missing")
            row["counters"][kind] = value
        result["heroes"].append(row)
    for entity in active:
        cls = entity.get_class_name()
        if cls in (*LANE_CREEPS, "CDOTA_BaseNPC_Creep_Neutral"):
            result["units"].append(_unit(entity, teams, names, unit_names))
        elif cls == "CDOTA_NeutralSpawner":
            result["camps"].append(
                dict(
                    entity_index=entity.get_index(),
                    entity_serial=entity.get_serial(),
                    class_name=cls,
                    x=_position(entity, "x"),
                    y=_position(entity, "y"),
                    camp_type=entity.get("m_iCampType"),
                    raw_type=entity.get("m_Type"),
                    source="replay_native_spawner",
                    tick=parser.tick,
                    build=getattr(parser, "game_build", None),
                )
            )
    for key in ("heroes", "units", "camps"):
        rows = result[key]
        if len({r["entity_index"] for r in rows}) != len(rows):
            raise ValueError("Research frame has duplicate active entity identities")
    return {**result, "status": "observed"}


def capture_review_study(raw_demo_path, *, emit_frame=None):
    """Verify native time, then sample original pre-update entities on a second pass.

    A sink receives provisional frames. Its owner must publish only after this
    function returns successfully. Missing opening ticks are not backfilled.
    The capture has no training admission or inferred patch/build identity.
    """
    if emit_frame is not None and not callable(emit_frame):
        raise TypeError("emit_frame must be callable")
    parser_type, root = _runtime()
    compatibility = verify_compatibility(root)
    replay_sha256 = file_hash(Path(raw_demo_path))
    first_parser = parser_type(str(raw_demo_path))
    first = ClockCollector(first_parser)
    first_parser.parse()
    first_decoder = decoder_evidence(first_parser)
    clock = first.finish(replay_sha256=replay_sha256, compat_manifest_sha256=compatibility)
    mapping, selected = validate_clock(clock)
    del first, first_parser
    if file_hash(Path(raw_demo_path)) != replay_sha256:
        raise ValueError("Research replay changed between clock and entity passes")
    parser = parser_type(str(raw_demo_path))
    second_pass = ClockCollector(parser)
    frames, clocks, events, identities, sampled = [], [], [], {}, set()
    selected_by_tick = {tick: (second, net) for second, tick, net in selected}

    def sample(net_tick):
        tick = parser.tick
        if tick not in selected_by_tick or tick in sampled:
            return
        second, expected_net = selected_by_tick[tick]
        if type(net_tick) is not int or net_tick != expected_net:
            raise ValueError("Research sample differs from its verified native clock tick")
        sampled.add(tick)
        row = _frame(parser, second, net_tick)
        for hero in row["heroes"]:
            identity = (hero["hero"], hero["team"], hero["slot"], hero["resource_index"])
            if identities.setdefault(hero["player_slot"], identity) != identity:
                raise ValueError("Research selected hero roster changed")
        clocks.append([second, tick, net_tick])
        if emit_frame is None:
            frames.append(row)
        else:
            emit_frame(row)

    def combat(entry):
        if entry.log_type not in EVENT_TYPES:
            return
        _kind, tick, wire, timestamp = event_header(entry)
        if tick not in mapping:
            raise ValueError("Research event lacks its verified native packet clock")
        event = {name: getattr(entry, name, None) for name in EVENT_FIELDS}
        event.update(
            tick=tick,
            t=mapping[tick][0],
            wire_game_time_s=wire,
            wire_timestamp_s=timestamp,
            native_minus_wire_seconds=None if wire is None else mapping[tick][0] - wire,
        )
        # Combat wire names are retained; absent entity handles are not invented.
        events.append(event)

    parser.on_tick_start(sample)
    parser.on_combat_log_entry(combat)
    parser.parse()
    second_decoder = decoder_evidence(parser)
    if first_decoder != second_decoder:
        raise ValueError("Research schema decoder changed between passes")
    repeated = second_pass.finish(replay_sha256=replay_sha256, compat_manifest_sha256=compatibility)
    if pass_receipt(repeated) != pass_receipt(clock) or clocks != selected:
        raise ValueError(
            "Research clock callbacks, identity, endpoint or sampling changed between passes"
        )
    if file_hash(Path(raw_demo_path)) != replay_sha256:
        raise ValueError("Research replay changed during the entity pass")
    verify_compatibility(root)
    result = dict(
        schema=SCHEMA,
        match_id=parser.match_id,
        compat_manifest_sha256=compatibility,
        game_build=getattr(parser, "game_build", None),
        decoder_evidence=first_decoder,
        second_pass_decoder_evidence=second_decoder,
        parser_evidence=clock["parser"],
        clock=clock,
        second_pass=pass_receipt(repeated),
        event_time_basis="reception_tick",
        sampling=SAMPLING,
        coordinates=COORDINATES,
        omniscient=True,
        training_allowed=False,
        frame_count=len(clocks),
        last_observed_second=clocks[-1][0],
        roster=[
            dict(player_slot=slot, hero=v[0], team=v[1], slot=v[2], resource_index=v[3])
            for slot, v in sorted(identities.items())
        ],
        events=events,
    )
    if emit_frame is None:
        result["frames"] = frames
    return result
