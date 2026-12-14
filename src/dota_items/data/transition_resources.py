"""Coverage of team-visible resources and subsequent receipts. No role/route labels."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from json import dumps
from math import dist

from dota_items.contracts.numeric import number
from dota_items.contracts.transition_player import START, STOP, PlayerSample

from .decision_case import visible_unit
from .decision_windows import motion_step
from .review_camp_distance import NATIVE_CENTRES_SHA256
from .review_study_projection import LANE_CLASSES, world_position
from .transition_player import observe
from .transition_receipts import RESOURCES, Receipts, count_window
from .whole_wave_review import ACCESS

# Fixed for this diagnostic, even if the synthetic demo later adds shorter windows.
SPAN = 6
SIDES = {2: "radiant", 3: "dire"}


@dataclass(frozen=True, slots=True)
class Snapshot:
    actor: PlayerSample
    # None means location or channel unavailable. () means no confirmed contact.
    near: dict[str, tuple[str | None, ...] | None]
    counters: dict[str, int | None]
    in_area: bool | None
    neutral_in_area: bool | None


def camp_centres(frame):
    """Check static geometry independently of any current visible neutral."""
    camps = frame.get("camps")
    if camps is None:
        return None
    if type(camps) is not list:
        raise ValueError("Invalid native camp channel")
    if not camps:
        return None
    positions = []
    for row in camps:
        if not (
            type(row) is dict
            and row.get("class_name") == "CDOTA_NeutralSpawner"
            and row.get("source") == "replay_native_spawner"
            and type(row.get("build")) is int
            and row["build"] == 6999
            and type(row.get("tick")) is int
            and row["tick"] == frame["tick"]
        ):
            raise ValueError("Different native camp source")
        if any(row.get(k) is not None and not number(row[k]) for k in ("x", "y")):
            raise ValueError("Invalid native camp coordinates")
        if (point := world_position(row)) is not None:
            positions.append(tuple(map(float, point)))
    if len(positions) != len(camps):
        return None
    positions.sort()
    if (
        len(positions) != 28
        or sha256(dumps(positions, separators=(",", ":")).encode()).hexdigest()
        != NATIVE_CENTRES_SHA256
    ):
        raise ValueError("Different native camp geometry")
    return positions


def _units(frame, team):
    rows = frame.get("units")
    if rows is None:
        return None
    if type(rows) is not list:
        raise ValueError("Invalid unit observation channel")
    side = SIDES[team]
    seen = {
        h.get("entity_index")
        for h in frame["heroes"]
        if h.get("visibility", {}).get(side) == "visible"
    }
    result = {k: [] for k in RESOURCES}
    for row in rows:
        if type(row) is not dict or type(row.get("visibility", {})) is not dict:
            raise ValueError("Invalid unit observation")
        visibility = row.get("visibility", {}).get(side, "unknown")
        if visibility in ("unknown", "hidden"):
            continue
        if visibility != "visible":
            raise ValueError("Invalid unit visibility")
        cls = row.get("class_name")
        if cls in LANE_CLASSES and row.get("team") == 5 - team:
            kind = "creep"
        elif cls == "CDOTA_BaseNPC_Creep_Neutral" and row.get("team") == 4:
            kind = "neutral"
        else:
            continue
        unit = visible_unit(row, side, hero=False)
        if unit is None:
            continue
        index = unit.target.entity[0]
        if index in seen:
            raise ValueError("Duplicate visible resource index")
        seen.add(index)
        name = row.get("unit_name")
        result[kind].append((unit.position, name if type(name) is str and name else None))
    return result


def snapshot(actor, counters, units, centres):
    """Does not accept packets or a future frame."""
    amounts = {}
    for kind in RESOURCES:
        amount = counters.get(kind)
        if amount is not None and (type(amount) is not int or amount < 0):
            raise ValueError("Invalid cumulative income")
        amounts[kind] = amount
    near = dict.fromkeys(RESOURCES)
    inside = shared = None
    if actor.position is not None:
        if units is not None:
            for kind in RESOURCES:
                near[kind] = tuple(
                    name
                    for position, name in units[kind]
                    if dist(actor.position, position) <= ACCESS
                )
        if centres is not None:
            areas = [p for p in centres if dist(actor.position, p) <= ACCESS]
            inside = bool(areas)
            if inside and units is not None:
                shared = any(dist(c, pos) <= ACCESS for c in areas for pos, _ in units["neutral"])
    return Snapshot(actor, near, amounts, inside, shared)


def observe_resources(players, frames):
    """Project each team once per bound frame. All slots stay on the original clock grid."""
    projected = {slot: {} for slot in players}
    previous = START - 1
    for frame in frames:
        if frame["t"] >= STOP:
            raise ValueError("Frame beyond the transition window")
        if frame["t"] < START:
            continue
        if frame["t"] <= previous:
            raise ValueError("Repeated or reversed resource observation")
        previous = frame["t"]
        good = frame["status"] == "observed"
        if good and (
            type(frame.get("heroes")) is not list
            or any(
                type(h) is not dict or type(h.get("visibility", {})) is not dict
                for h in frame["heroes"]
            )
        ):
            raise ValueError("Invalid hero channel")
        centres = camp_centres(frame) if good else None
        teams = {team: _units(frame, team) for team in SIDES} if good else {}
        for slot, (key, index) in players.items():
            actor = observe(key, frame, resource_index=index, coverage_only=True)
            counters = {}
            if actor.entity is not None:
                row = next(h for h in frame["heroes"] if h["player_slot"] == slot)
                counters = row.get("counters", {})
                if type(counters) is not dict:
                    raise ValueError("Invalid income channel")
            projected[slot][actor.second] = snapshot(
                actor, counters, teams.get(key.observer_team), centres
            )
    for slot, (player, _) in players.items():
        yield tuple(
            projected[slot].get(t)
            or snapshot(PlayerSample(player, t, None, None, "missing_frame"), {}, None, None)
            for t in range(START, STOP)
        )


def _observe_change(out, previous, row, step):
    out["seconds"] += 1
    out["unknown_area"] += row.in_area is None
    out["inside"] += row.in_area is True
    out["inside_visible_neutral"] += row.neutral_in_area is True
    out["inside_channel_missing"] += row.in_area is True and row.neutral_in_area is None
    if previous is None:
        return False
    out[step] += 1
    if step != "continuous" or None in (row.in_area, previous.in_area):
        return False
    out["comparable"] += 1
    entered = row.in_area and not previous.in_area
    out["entered"] += entered
    out["left"] += previous.in_area and not row.in_area
    out["entry_with_visible_neutral"] += entered and row.neutral_in_area is True
    if entered:
        near, same = row.near["neutral"], row.neutral_in_area
        if near is None or same is None:
            out["entry_missing_channel"] += 1
        elif same:
            out["entry_both" if near else "entry_same_circle_only"] += 1
        else:
            out["entry_near_only" if near else "entry_neither_confirmed"] += 1
    return entered


def _contact(out, previous, row, step, kind, box):
    names = row.near[kind]
    out["seconds"] += 1
    if row.actor.position is None:
        out["unlocated"] += 1
    elif names is None:
        out["missing_channel"] += 1
    elif names:
        out["near"] += 1
        out["multiple"] += len(names) > 1
        out["name_missing"] += None in names
    else:
        out["no_confirmed_contact"] += 1
    out["with_visible_damage"] += bool(box.visible_positive)
    out["with_qualified_damage"] += bool(box.damage)
    out["with_positive_payment"] += bool(box.payments)
    if row.actor.second == STOP - 1:
        out["tail"] += 1
        out["tail_contact"] += bool(names)
        out["tail_damage"] += bool(box.damage)
        out["tail_payment"] += bool(box.payments)
    if previous is None or step != "continuous" or names is None or previous.near[kind] is None:
        return False
    was = bool(previous.near[kind])
    out["comparable"] += 1
    out["appeared"] += not was and bool(names)
    out["lost"] += was and not names
    return bool(names) and not was


def _first_after_entry(groups, rows, packets):
    """Any nearby neutral, not necessarily from the original spawner. Never extend the end."""
    out = groups["camp_follow_up"]
    out["entries"] += 1
    if len(rows) < SPAN + 1:
        out["truncated"] += 1
        return
    for offset, row in enumerate(rows[:-1]):
        if (
            offset
            and motion_step(rows[offset - 1].actor, row.actor)[0] != "continuous"
            or row.near["neutral"] is None
        ):
            out["interrupted"] += 1
            return
        if row.near["neutral"]:
            when = "later" if offset else "at_entry"
            out[when] += 1
            out[when + "_joint"] += count_window(
                groups["camp_first_contact_6s"],
                rows[offset:],
                packets[offset:],
                "neutral",
                SPAN - offset,
            )
            return
    out["no_confirmed_contact"] += 1


def measure_slot(rows, boxes):
    """Count overlapping opportunities, not attacks, payments or independent trials."""
    slot = rows[0].actor.player.player_slot
    empty = Receipts()
    streams = {
        k: [boxes.get((slot, k, row.actor.second), empty) for row in rows] for k in RESOURCES
    }
    minutes = defaultdict(lambda: defaultdict(Counter))
    previous = None
    for i, row in enumerate(rows):
        step = None if previous is None else motion_step(previous.actor, row.actor)[0]
        groups = minutes[str(row.actor.second // 60)]
        entered = _observe_change(groups["camp"], previous, row, step)
        for kind, packets in streams.items():
            appeared = _contact(groups[kind + "_contact"], previous, row, step, kind, packets[i])
            if i + 1 < len(rows):
                count_window(groups[kind + "_1s"], rows[i : i + 2], packets[i : i + 1], kind, 1)
            targets = []
            if row.near[kind]:
                targets.append(kind + "_near_6s")
                if appeared:
                    targets.append(kind + "_appeared_6s")
            if kind == "neutral" and entered:
                targets.append("camp_entry_6s")
                _first_after_entry(groups, rows[i : i + SPAN + 1], packets[i : i + SPAN])
            for key in targets:
                count_window(groups[key], rows[i : i + SPAN + 1], packets[i : i + SPAN], kind, SPAN)
        previous = row
    return minutes
