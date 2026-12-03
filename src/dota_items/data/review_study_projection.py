"""Pure 7.42a team-view study projection, with outcomes kept in a separate namespace.

Source hashes, roster metadata, partition access and producer admission belong to
the caller. This module has no filesystem access and never reads a training split.
"""

import math
import re
from collections import Counter
from itertools import pairwise

from dota_items.contracts.review_study import PATCH, TASK_NAMES, fold_for
from dota_items.sources.review_study_clock import (
    pass_receipt,
    validate_clock,
    validate_event_clocks,
)
from dota_items.sources.review_study_decoder import validate_decoder_evidence

SCHEMA = "review-study-cases/1"
CAPTURE_SCHEMA = "review-study-capture/3"
COORDINATES = "unsigned_cell_space:cell*128+vec"
LANE_CLASSES = {"CDOTA_BaseNPC_Creep_Lane", "CDOTA_BaseNPC_Creep_Siege"}
HASH = re.compile(r"[a-f0-9]{64}\Z")
UNIT_FIELDS = (
    "entity_index",
    "entity_serial",
    "class_name",
    "team",
    "x",
    "y",
    "health",
    "life_state",
    "visibility",
)
HERO_FIELDS = (*UNIT_FIELDS, "hero", "player_slot", "max_health", "mana", "counters")


def validate_hero_roster(capture_roster, metadata_players, hero_registry):
    """Validate exact slot/name identity; capability and patch claims are not admitted.

    The caller pins all input bytes. Raw HeroID_t is intentionally not converted.
    This narrow use also accepts a draft capability registry's identity pairs.
    """
    if (
        hero_registry.get("schema") != "draft-hero-capability-registry/1"
        or hero_registry.get("target_patch") != PATCH
        or not isinstance(hero_registry.get("heroes"), list)
    ):
        raise ValueError("Unsupported hero identity registry")
    by_id, names = {}, set()
    for row in hero_registry["heroes"]:
        hero_id, name = row.get("hero_id"), row.get("npc_name")
        if (
            type(hero_id) is not int
            or hero_id <= 0
            or hero_id in by_id
            or not isinstance(name, str)
            or not name.startswith("npc_dota_hero_")
            or name in names
        ):
            raise ValueError("Hero registry identity pairs must be unique")
        by_id[hero_id] = name
        names.add(name)
    if not isinstance(metadata_players, list) or len(metadata_players) != 10:
        raise ValueError("Metadata must contain ten playing slots")
    expected, result = {}, []
    slots = {*range(5), *range(128, 133)}
    for row in metadata_players:
        slot, hero_id = row.get("player_slot"), row.get("hero_id")
        if (
            type(slot) is not int
            or slot not in slots
            or slot in expected
            or type(hero_id) is not int
            or hero_id not in by_id
        ):
            raise ValueError("Metadata has duplicate slots or an unknown hero identity")
        expected[slot] = by_id[hero_id]
        result.append(dict(player_slot=slot, hero_id=hero_id, npc_name=by_id[hero_id]))
    if not isinstance(capture_roster, list) or len(capture_roster) != 10:
        raise ValueError("Capture must contain ten canonical hero identities")
    actual = {}
    for row in capture_roster:
        slot, name = row.get("player_slot"), row.get("hero")
        if (
            type(slot) is not int
            or slot not in slots
            or slot in actual
            or row.get("team") != (2 if slot < 5 else 3)
        ):
            raise ValueError("Capture has duplicate or invalid roster slots")
        actual[slot] = name
    if actual != expected or len(set(actual.values())) != 10:
        raise ValueError("Native canonical hero roster disagrees with metadata registry")
    return dict(
        scope="hero_identity_only",
        mechanics_admitted=False,
        players=sorted(result, key=lambda row: row["player_slot"]),
    )


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def world_position(row):
    """Convert the declared replay cell coordinates once; never guess the axis system."""
    if not row or not all(_number(row.get(axis)) for axis in ("x", "y")):
        return None
    return (row["x"] - 16384, row["y"] - 16384)


def _lane(point):
    x, y = point
    return "top" if y - x > 3000 else "bot" if x - y > 3000 else "mid"


def _life_state(row):
    value = row.get("life_state") if row else None
    if value == 0 and (not _number(row.get("health")) or row["health"] <= 0):
        return None
    return value if type(value) is int and value in (0, 1, 2) else None


def _alive(row):
    return _life_state(row) == 0


def _team_name(team):
    return "radiant" if team == 2 else "dire"


def _visible(row, team):
    return row.get("visibility", {}).get(_team_name(team), "unknown")


def _front(frame, own):
    """Nearest front of explicitly visible allied lane units; no hidden creep lookup."""
    here = world_position(own)
    if here is None:
        return None
    fronts = {}
    for unit in frame.get("units", ()):
        if (
            unit.get("class_name") not in LANE_CLASSES
            or unit.get("team") != own["team"]
            or not _alive(unit)
            or _visible(unit, own["team"]) != "visible"
        ):
            continue
        point = world_position(unit)
        if point is None:
            continue
        lane = _lane(point)
        progress = sum(point) * (1 if own["team"] == 2 else -1)
        if lane not in fronts or progress > fronts[lane][0]:
            fronts[lane] = (progress, point)
    options = [
        (math.dist(here, point), lane, point)
        for _, point in fronts.values()
        for lane in (_lane(point),)
    ]
    return min(options) if options else None


def infer_position_one(frames, roster):
    """Existing U8 heuristic, with missing lane history and close LH gaps kept unknown."""
    if len(roster) != 10:
        return (
            {hero: None for hero in roster},
            {hero: "incomplete_canonical_roster" for hero in roster},
        )
    candidates, reasons = {2: [], 3: []}, {}
    for hero, identity in roster.items():
        rows = [frames.get(t, {}).get("heroes_by_name", {}).get(hero) for t in range(60, 601)]
        if any(
            row is None or _life_state(row) is None or (_alive(row) and world_position(row) is None)
            for row in rows
        ):
            reasons[hero] = "incomplete_lane_history"
            continue
        lanes = Counter(_lane(world_position(row)) for row in rows if _alive(row))
        ordered = lanes.most_common()
        if not ordered or (len(ordered) > 1 and ordered[0][1] == ordered[1][1]):
            reasons[hero] = "ambiguous_lane"
            continue
        if ordered[0][0] == {2: "bot", 3: "top"}[identity["team"]]:
            candidates[identity["team"]].append(hero)
    positions = {hero: None for hero in roster}
    for team, heroes in candidates.items():
        team_unknown = any(roster[h]["team"] == team for h in reasons)
        if len(heroes) != 2 or team_unknown:
            for hero in heroes:
                reasons[hero] = "ambiguous_safelane_pair"
            continue
        values = {
            h: frames.get(900, {})
            .get("heroes_by_name", {})
            .get(h, {})
            .get("counters", {})
            .get("last_hits")
            for h in heroes
        }
        if any(type(value) is not int or value < 0 for value in values.values()):
            reasons.update({h: "missing_last_hits_15" for h in heroes})
            continue
        low, high = sorted(heroes, key=values.get)
        if values[high] - values[low] < 25:
            reasons.update({h: "last_hit_gap_below_25" for h in heroes})
            continue
        positions.update({high: 1, low: 5})
    return positions, reasons


def movement(path, front, camps):
    """Preserve registered 2026-11-24 route thresholds; this is observed behavior only."""
    if len(path) != 7:
        raise ValueError("Route path must contain t through t+6")
    if path[0] is None or front is None:
        return "unknown", "missing_start_or_front"
    initial = math.dist(path[0], front)
    for second, (previous, point) in enumerate(pairwise(path), 1):
        if point is None:
            return "unknown", "interrupted_before_commitment"
        if math.dist(previous, point) > 700:
            return "unknown", "jump_before_commitment"
        if second < 3 or math.dist(point, front) - initial < 350:
            continue
        for camp in camps:
            gaps = [math.dist(p, camp) for p in path[: second + 1]]
            if (
                gaps[-1] <= 1200
                and gaps[0] - gaps[-1] >= 450
                and sum(b < a for a, b in pairwise(gaps)) >= 3
                and math.dist(point, front) >= 850
            ):
                return "move_to_jungle", "committed_departure"
    gaps = [math.dist(p, front) for p in path]
    if sum(g <= 800 for g in gaps) >= 4 and gaps[-1] <= 800 and gaps[-1] - initial <= 150:
        return "stay_lane", "stayed_near_front"
    return "unknown", "ambiguous_geometry" if camps else "missing_camp_geometry"


def _binding(value, patch, build):
    if (
        not isinstance(value, dict)
        or value.get("patch") != patch
        or value.get("build") != build
        or not isinstance(value.get("source_sha256"), str)
        or HASH.fullmatch(value["source_sha256"]) is None
    ):
        raise ValueError("External knowledge requires matching patch/build and source SHA-256")


def _camps(frame, external, build):
    if external is not None:
        if external.get("coordinate_space") != "world":
            raise ValueError("External camps must declare world coordinates")
        points = external.get("camps", ())
        if any(
            not isinstance(p, dict) or not all(_number(p.get(a)) for a in ("x", "y"))
            for p in points
        ):
            raise ValueError("External camps require finite world coordinates")
        return [(p["x"], p["y"]) for p in points]
    return [
        world_position(c)
        for c in frame.get("camps", ())
        if c.get("class_name") == "CDOTA_NeutralSpawner"
        and c.get("source") == "replay_native_spawner"
        and c.get("tick") == frame["tick"]
        and c.get("build") == build
        and world_position(c) is not None
    ]


def _ready_saves(own, binding):
    if binding is None:
        return None
    names = binding.get("names")
    if not isinstance(names, list) or any(not isinstance(n, str) or not n for n in names):
        raise ValueError("Save means require an explicit list of bound names")
    if not _number(own.get("mana")):
        return None
    handles = own.get("equipment_handles", {})
    if any(
        any(v is None for v in handles.get(k, {}).values()) or not handles.get(k)
        for k in ("items", "abilities")
    ):
        return None
    ready = 0
    for ability in own.get("abilities", ()):
        if ability.get("name") not in names or ability.get("level") == 0:
            continue
        if any(ability.get(k) is None for k in ("cd", "mana_cost", "activated", "hidden")):
            return None
        ready += (
            ability["cd"] <= 0
            and ability["mana_cost"] <= own["mana"]
            and ability["activated"]
            and not ability["hidden"]
        )
    for slot, item in own.get("items", {}).items():
        if int(slot) not in range(6) or item.get("name") not in names:
            continue
        if item.get("cd") is None:
            return None
        ready += item["cd"] <= 0
    return int(ready)


def _history(frame, own, roster, last_seen):
    point = world_position(own)
    if point is None:
        return [None] * 7, []
    enemy_distances, ally_distances, missing, unknown, markers = [], [], 0, False, []
    enemy_geometry_unknown = ally_geometry_unknown = False
    for name, identity in roster.items():
        row = frame["heroes_by_name"].get(name)
        if identity["team"] == own["team"]:
            if name != own["hero"]:
                if _life_state(row) is None or (_alive(row) and world_position(row) is None):
                    ally_geometry_unknown = True
                elif _alive(row):
                    ally_distances.append(math.dist(point, world_position(row)))
            continue
        state = _visible(row or {}, own["team"])
        if state == "unknown":
            unknown = True
            enemy_geometry_unknown = True
        if state == "visible" and (
            _life_state(row) is None or (_alive(row) and world_position(row) is None)
        ):
            enemy_geometry_unknown = True
        if state == "visible" and row and _alive(row) and world_position(row) is not None:
            location = world_position(row)
            enemy_distances.append(math.dist(point, location))
            markers.append(dict(hero=name, pos=list(location), t=frame["t"], tick=frame["tick"]))
        seen = last_seen.get((own["team"], name))
        missing += seen is None or frame["t"] - seen >= 10
    front = _front(frame, own)
    return [
        None if enemy_geometry_unknown else len(enemy_distances),
        None if enemy_geometry_unknown else min(enemy_distances, default=None),
        None if ally_geometry_unknown else min(ally_distances, default=None),
        None if unknown else missing,
        *point,
        front[0] if front else None,
    ], markers


def _gold_stream(events, roster, counters):
    """Detect missing/invalid classified event streams without demanding exact equality.

    Counter/event discrepancies are diagnostics, as in the registered income
    protocol. A completely absent recipient/category stream is not an observed zero.
    """
    counts, bad, global_bad = Counter(), {}, {}
    for event in events:
        if event.get("log_type") != "GOLD" or event.get("gold_reason") not in (13, 14):
            continue
        kind = {13: "creep", 14: "neutral"}[event["gold_reason"]]
        hero = event.get("target_name")
        if hero not in roster:
            global_bad[kind] = "unknown_gold_recipient"
        elif type(event.get("value")) is not int or event["value"] < 0:
            bad[hero, kind] = "invalid_gold_amount"
        else:
            counts[hero, kind] += 1
    reasons = {}
    for hero in roster:
        for kind in ("creep", "neutral"):
            reason = global_bad.get(kind) or bad.get((hero, kind))
            if reason is None and counters.get((hero, kind), 0) > 0 and not counts[hero, kind]:
                reason = "missing_recipient_gold_stream"
            reasons[hero, kind] = reason
    return reasons


def _explicit(event, name, value):
    return event.get(name + "_present") is True and event.get(name) is value


def _recent_damage(events, hero, team):
    uncertain = False
    for event in events:
        if event.get("log_type") != "DAMAGE" or event.get("target_name") != hero:
            continue
        if _explicit(event, "target_is_illusion", True):
            continue
        if _explicit(event, "attacker_is_hero", False):
            continue
        if (
            _explicit(event, "target_is_illusion", False)
            and _explicit(event, "attacker_is_hero", True)
            and event.get("attacker_team") == 5 - team
        ):
            return 1
        if event.get("attacker_team") != team:
            uncertain = True
    return None if uncertain else 0


def _recent_lane_hit(event, hero, team):
    prefix = "npc_dota_creep_badguys_" if team == 2 else "npc_dota_creep_goodguys_"
    target = event.get("target_name") or ""
    return (
        event.get("log_type") == "DEATH"
        and event.get("attacker_name") == hero
        and _explicit(event, "attacker_is_illusion", False)
        and target.startswith(prefix)
        and target[len(prefix) :].split("_")[0] in {"melee", "ranged", "flagbearer"}
    )


def _income(start, end, events, hero, horizon, duration, gold_reasons):
    result = {}
    reason = "truncated" if start["t"] + horizon > duration else None
    first = start["heroes_by_name"].get(hero, {})
    last = end.get("heroes_by_name", {}).get(hero, {}) if end else {}
    for kind, gold_reason in (("creep", 13), ("neutral", 14)):
        a, b = first.get("counters", {}).get(kind), last.get("counters", {}).get(kind)
        missing = reason or ("missing_endpoint" if not last else None)
        if missing is None and (type(a) is not int or type(b) is not int):
            missing = "missing_counter"
        if missing is None and b < a:
            missing = "counter_decreased"
        total = None if missing else b - a
        selected = (
            []
            if end is None
            else [
                e
                for e in events
                if e.get("log_type") == "GOLD"
                and e.get("target_name") == hero
                and e.get("gold_reason") == gold_reason
                and start["tick"] <= e["tick"] < end["tick"]
            ]
        )
        event_total = (
            sum(e["value"] for e in selected)
            if all(type(e.get("value")) is int and e["value"] >= 0 for e in selected)
            and missing is None
            and gold_reasons.get((hero, kind)) is None
            else None
        )
        result[kind] = dict(
            counter=total,
            event=event_total,
            reason=missing,
            gold_stream_reason=gold_reasons.get((hero, kind)),
            difference=total - event_total
            if total is not None and event_total is not None
            else None,
        )
    return result


def _death(frames, events, hero, t, horizon, duration):
    states = {
        s: _life_state(frames.get(s, {}).get("heroes_by_name", {}).get(hero))
        for s in range(t, t + horizon + 1)
    }
    relevant = [
        e
        for e in events
        if e.get("log_type") == "DEATH"
        and e.get("target_name") == hero
        and t < e["t"] <= t + horizon
        and not _explicit(e, "target_is_illusion", True)
    ]
    deaths = [
        e["t"]
        for e in relevant
        if _explicit(e, "target_is_illusion", False) and _explicit(e, "target_is_hero", True)
    ]
    reason = None
    if t + horizon > duration:
        reason = "truncated"
    elif any(value not in (0, 1, 2) for value in states.values()):
        reason = "missing_life_state"
    elif states[t] != 0:
        reason = "not_alive_at_decision"
    elif len(deaths) != len(relevant):
        reason = "ambiguous_death_identity"
    else:
        dead = {s for s, value in states.items() if value in (1, 2)}
        transitions = {s for s in dead if states.get(s - 1) == 0}
        if any(not ({s, s + 1} & dead) for s in deaths) or any(
            not ({s - 1, s} & set(deaths)) for s in transitions
        ):
            reason = "event_state_conflict"
    return dict(
        target=None if reason else int(bool(deaths)),
        reason=reason,
        death_seconds=deaths,
        observed_seconds=sum(v is not None for v in states.values()),
    )


def project_capture(
    capture,
    *,
    patch,
    build,
    source_sha256,
    duration,
    frames=None,
    map_context=None,
    save_means=None,
):
    """Project keyed opportunities; missing targets remain in the case population.

    ``frames`` supports a caller-owned streamed channel. No source paths are read.
    The caller must verify metadata hero slots/names before admitting these cases.
    """
    if patch != PATCH or type(build) is not int or build <= 0:
        raise ValueError("Research projection requires explicit 7.42a/build binding")
    _binding(dict(patch=patch, build=build, source_sha256=source_sha256), patch, build)
    if (
        capture.get("schema") != CAPTURE_SCHEMA
        or capture.get("coordinates") != COORDINATES
        or capture.get("sampling") != "first_tick_start_before_entity_updates"
        or capture.get("omniscient") is not True
        or type(duration) is not int
        or duration < 0
        or type(capture.get("match_id")) is not int
        or capture["match_id"] <= 0
    ):
        raise ValueError("Invalid research capture identity or coordinate/clock semantics")
    decoder = validate_decoder_evidence(capture.get("decoder_evidence"))
    repeated_decoder = validate_decoder_evidence(capture.get("second_pass_decoder_evidence"))
    if decoder != repeated_decoder or decoder["schema_game_build"] != build:
        raise ValueError("Research schema decoder evidence differs between passes or build")
    parser = capture.get("parser_evidence", {})
    if (
        capture.get("game_build") != build
        or parser.get("game_build") != build
        or parser.get("match_id") != capture["match_id"]
        or parser.get("parse_error") is not None
        or parser.get("truncated_at_tick") is not None
        or type(parser.get("game_start_tick")) is not int
        or type(parser.get("post_game_tick")) is not int
        or parser["post_game_tick"] <= parser["game_start_tick"]
        or not _number(parser.get("post_game_seconds"))
        or abs(parser["post_game_seconds"] - duration) > 2
        or not _number(parser.get("duration_s"))
        or abs(parser["duration_s"] - duration) > 2
    ):
        raise ValueError("Observed parser match/build/end evidence disagrees with metadata")
    clock = capture.get("clock")
    clock_map, selected = validate_clock(clock)
    if (
        capture.get("event_time_basis") != "reception_tick"
        or clock["parser"] != parser
        or clock["compat_manifest_sha256"] != capture.get("compat_manifest_sha256")
        or capture.get("second_pass") != pass_receipt(clock)
    ):
        raise ValueError("Research capture lacks matching complete native-clock passes")
    for binding in (map_context, save_means):
        if binding is not None:
            _binding(binding, patch, build)
    table, roster, previous, previous_tick, counters = {}, {}, -1, -1, {}
    frame_count = 0
    for raw in capture.get("frames", ()) if frames is None else frames:
        frame_count += 1
        t, tick = raw.get("t"), raw.get("tick")
        if type(t) is not int or t <= previous or type(tick) is not int or tick <= previous_tick:
            raise ValueError("Research frame seconds/ticks must strictly increase")
        if (
            frame_count > len(selected)
            or [t, tick, raw.get("net_tick")] != selected[frame_count - 1]
        ):
            raise ValueError("Research frame differs from its first native tick-start sample")
        previous, previous_tick = t, tick
        if t < 0 or t > duration:
            continue
        heroes, slots = {}, set()
        if not isinstance(raw.get("heroes"), list) or not isinstance(raw.get("units"), list):
            raise ValueError("Research frame lacks explicit hero/unit channels")
        for row in raw.get("heroes", ()):
            name, team, slot = row.get("hero"), row.get("team"), row.get("player_slot")
            if (
                not isinstance(name, str)
                or not name
                or team not in (2, 3)
                or type(slot) is not int
                or slot not in range(5)
                and slot not in range(128, 133)
                or team != (2 if slot < 5 else 3)
                or name in heroes
                or slot in slots
            ):
                raise ValueError("Invalid or duplicate canonical hero identity")
            identity = dict(hero=name, team=team, player_slot=slot)
            if roster.setdefault(name, identity) != identity:
                raise ValueError("Canonical hero identity changed")
            for kind in ("creep", "neutral", "last_hits"):
                value = row.get("counters", {}).get(kind)
                if value is None:
                    continue
                if type(value) is not int or value < counters.get((name, kind), 0):
                    raise ValueError("Cumulative research counter invalid or decreased")
                counters[name, kind] = value
            fields = (
                (*HERO_FIELDS, "equipment_handles", "abilities", "items")
                if (save_means is not None)
                else HERO_FIELDS
            )
            heroes[name] = {field: row.get(field) for field in fields}
            slots.add(slot)
        # The archival capture retains raw evidence. The projector keeps only
        # consumed fields and living lane units, avoiding whole-replay raw trees.
        units = [
            {field: unit.get(field) for field in UNIT_FIELDS}
            for unit in raw["units"]
            if unit.get("class_name") in LANE_CLASSES and _alive(unit)
        ]
        table[t] = dict(
            t=t, tick=tick, heroes_by_name=heroes, units=units, camps=raw.get("camps", ())
        )
    if len({r["player_slot"] for r in roster.values()}) != len(roster):
        raise ValueError("Canonical roster slot changed hero")
    if (
        type(capture.get("frame_count")) is not int
        or capture["frame_count"] != frame_count
        or frame_count != len(selected)
        or type(capture.get("last_observed_second")) is not int
        or capture["last_observed_second"] != previous
    ):
        raise ValueError("Research frame count or final second disagrees with capture")
    declared = capture.get("roster")
    if not isinstance(declared, list):
        raise ValueError("Research capture lacks its declared canonical roster")
    declared_roster = {}
    for row in declared:
        name, team, slot = row.get("hero"), row.get("team"), row.get("player_slot")
        if (
            not isinstance(name, str)
            or not name
            or name in declared_roster
            or type(slot) is not int
            or slot not in {*range(5), *range(128, 133)}
            or type(team) is not int
            or team != (2 if slot < 5 else 3)
        ):
            raise ValueError("Research capture has an invalid declared canonical roster")
        declared_roster[name] = dict(hero=name, team=team, player_slot=slot)
    if declared_roster != roster:
        raise ValueError("Research frame canonical roster disagrees with capture")
    events = capture.get("events")
    if not isinstance(events, list) or any(
        type(e.get("t")) is not int or type(e.get("tick")) is not int for e in events
    ):
        raise ValueError("Research events require clock and tick identities")
    validate_event_clocks(events, clock, clock_map)
    gold_reasons = _gold_stream(events, roster, counters)
    positions, position_reasons = infer_position_one(table, roster)
    histories, seen, cases, next_time = {}, {}, [], {}
    for t, frame in table.items():
        for name, row in frame["heroes_by_name"].items():
            for team in (2, 3):
                if _visible(row, team) == "visible":
                    seen[team, name] = t
        for hero, position in positions.items():
            if position != 1:
                continue
            own = frame["heroes_by_name"].get(hero)
            if not own:
                continue
            histories[hero, t] = _history(frame, own, roster, seen)
            if t < max(900, next_time.get(hero, 900)) or not _alive(own):
                continue
            point, front = world_position(own), _front(frame, own)
            if point is None or front is None or front[0] > 1000:
                continue
            near = [
                u
                for u in frame.get("units", ())
                if u.get("class_name") in LANE_CLASSES
                and u.get("team") == 5 - own["team"]
                and _alive(u)
                and _visible(u, own["team"]) == "visible"
                and world_position(u) is not None
                and math.dist(point, world_position(u)) <= 800
                and math.dist(front[2], world_position(u)) <= 1000
            ]
            if not near:
                continue
            # Completed-tick evidence only: later events in the same second cannot veto a case.
            hits = [
                e
                for e in events
                if t - 6 <= e["t"] <= t
                and e["tick"] < frame["tick"]
                and _recent_lane_hit(e, hero, own["team"])
            ]
            if hits:
                continue
            next_time[hero] = t + 120
            sequence = [
                histories.get((hero, t + offset), ([None] * 7, []))[0] for offset in (-10, -5, 0)
            ]
            hp, maximum = own.get("health"), own.get("max_health")
            damage = _recent_damage(
                [e for e in events if t - 4 <= e["t"] <= t and e["tick"] < frame["tick"]],
                hero,
                own["team"],
            )
            static = [
                t,
                front[0],
                len(near),
                hp / maximum if _number(hp) and _number(maximum) and maximum > 0 else None,
                own.get("mana"),
                _ready_saves(own, save_means),
                damage,
            ]
            path = [
                world_position(row) if _alive(row) else None
                for row in [
                    table.get(s, {}).get("heroes_by_name", {}).get(hero) for s in range(t, t + 7)
                ]
            ]
            camps = _camps(frame, map_context, build)
            action, route_reason = movement(path, front[2], camps)
            labels = {
                "behavior_route": int(action == "move_to_jungle") if action != "unknown" else None
            }
            missing = {} if action != "unknown" else {"behavior_route": route_reason}
            observed = dict(
                action=action, route_reason=route_reason, route_path=path, income={}, risk={}
            )
            for horizon in (30, 20):
                income = _income(
                    frame, table.get(t + horizon), events, hero, horizon, duration, gold_reasons
                )
                risk = _death(table, events, hero, t, horizon, duration)
                observed["income"][str(horizon)], observed["risk"][str(horizon)] = income, risk
                for kind, value in income.items():
                    task = f"income_{kind}_{horizon}"
                    labels[task] = (
                        value["counter"]
                        if action != "unknown" and value["gold_stream_reason"] is None
                        else None
                    )
                    if labels[task] is None:
                        missing[task] = (
                            value["reason"] or value["gold_stream_reason"] or "unknown_action"
                        )
                task = f"risk_death_{horizon}"
                labels[task] = risk["target"]
                if risk["target"] is None:
                    missing[task] = risk["reason"]
            cases.append(
                dict(
                    key=dict(match=capture["match_id"], hero=hero, t=t),
                    fold=fold_for(capture["match_id"]),
                    static=static,
                    sequence=sequence,
                    action=action,
                    labels=labels,
                    missing_reasons=missing,
                    evidence=dict(
                        t=t,
                        tick=frame["tick"],
                        observer_team=own["team"],
                        position_rule="U8_safelane_1_to_10min_lh15_gap25",
                        coordinate_space="world",
                        front=list(front[2]),
                        lane=front[1],
                        visible_creeps=[
                            dict(
                                entity_index=u["entity_index"],
                                entity_serial=u["entity_serial"],
                                pos=list(world_position(u)),
                            )
                            for u in near
                        ],
                        history=[
                            dict(
                                t=t + offset,
                                visible_enemies=histories.get((hero, t + offset), ([], []))[1],
                            )
                            for offset in (-10, -5, 0)
                        ],
                        camps_are_geometry_only=True,
                        save_means_source=None
                        if save_means is None
                        else save_means["source_sha256"],
                    ),
                    observed=observed,
                )
            )
    return dict(
        schema=SCHEMA,
        patch=patch,
        build=build,
        source_sha256=source_sha256,
        match_id=capture["match_id"],
        cases=cases,
        training_allowed=False,
        coverage=dict(
            frames=len(table),
            roster=len(roster),
            position_one=sum(value == 1 for value in positions.values()),
            position_unknown_reasons=position_reasons,
            opportunities=len(cases),
            tasks={
                name: dict(
                    known=sum(c["labels"][name] is not None for c in cases),
                    unknown=sum(c["labels"][name] is None for c in cases),
                )
                for name in TASK_NAMES
            },
        ),
        missing_reasons=[] if len(roster) == 10 else ["incomplete_roster"],
    )
