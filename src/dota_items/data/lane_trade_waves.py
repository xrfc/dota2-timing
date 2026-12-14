"""Project pre-decision, safe-lane trade opportunities from opening capture frames.

Coordinates are native unsigned cells on input and world units on output. The
caller binds match, partition, producer and source hashes before using this API.
A visible low-health creep and a reachable opponent define an opportunity;
a later hit, kill or farm counter never decides whether an opportunity exists.
"""

import math
from collections import Counter

from .review_study_projection import LANE_CLASSES, world_position

SIDES = {2: "radiant", 3: "dire"}
SAFE_LANES = {2: "bot", 3: "top"}
HISTORY_OFFSETS = (-30, -20, -10, -6, -5, -4, -3, -2, -1, 0)
AFTER_SECONDS = 8


def _lane(point):
    delta = point["x"] - point["y"]
    if delta > 3000:
        return "bot"
    if delta < -3000:
        return "top"
    return "mid"


def _distance(first, second):
    return math.hypot(first["x"] - second["x"], first["y"] - second["y"])


def _number(value):
    return type(value) in (float, int) and math.isfinite(value)


def _living_point(row):
    position = world_position(row)
    hp = row.get("health")
    if row.get("life_state") != 0 or not _number(hp) or hp <= 0 or position is None:
        return None
    maximum = row.get("max_health")
    return {
        "x": position[0],
        "y": position[1],
        "hp": hp,
        "max_hp": maximum if _number(maximum) and maximum > 0 else None,
        "team": row["team"],
    }


def _visibility(row, team):
    state = row.get("visibility", {}).get(SIDES[team])
    return state if state in ("visible", "hidden") else "unknown"


def _creep_kind(row):
    name = row.get("unit_name") or ""
    if row["class_name"] == "CDOTA_BaseNPC_Creep_Siege":
        return "siege"
    for kind in ("ranged", "melee", "flagbearer"):
        if name.endswith("_" + kind):
            return kind
    return "lane"


def _team_view(frame, team, hero_teams, last_seen):
    heroes, creeps, last_hits, dead_creeps = {}, {}, {}, set()
    enemies = {hero: "unknown" for hero, side in hero_teams.items() if team != side}
    for row in frame["heroes"]:
        hero = row["hero"]
        if hero_teams.get(hero) != row["team"]:
            raise ValueError("Opening hero does not match its bound roster")
        visible = _visibility(row, team)
        if hero in enemies:
            enemies[hero] = visible
        if visible != "visible":
            continue
        point = _living_point(row)
        if point is None:
            continue
        mana, maximum = row.get("mana"), row.get("max_mana")
        heroes[hero] = {
            "id": hero,
            **point,
            "mana": mana if _number(mana) and mana >= 0 else None,
            "max_mana": maximum if _number(maximum) and maximum >= 0 else None,
        }
        if hero in enemies:
            last_seen[hero] = {"t": frame["t"], "x": point["x"], "y": point["y"]}
        else:
            counter = row.get("counters", {}).get("last_hits")
            if type(counter) is int and counter >= 0:
                last_hits[hero] = counter

    for row in frame["units"]:
        if (
            row["class_name"] not in LANE_CLASSES
            or row["team"] not in SIDES
            or _visibility(row, team) != "visible"
        ):
            continue
        index, serial = row["entity_index"], row["entity_serial"]
        if type(index) is not int or type(serial) is not int:
            raise ValueError("Visible opening creep lacks an entity identity")
        identity = f"{index}-{serial}"
        if row.get("life_state") in (1, 2):
            dead_creeps.add(identity)
        point = _living_point(row)
        if point is not None:
            creeps[identity] = {"id": identity, "kind": _creep_kind(row), **point}

    return {
        "t": frame["t"],
        "tick": frame["tick"],
        "heroes": heroes,
        "creeps": creeps,
        "dead_creeps": dead_creeps,
        "last_hits": last_hits,
        "enemies": [
            {"id": hero, "status": state, "last": last_seen.get(hero)}
            for hero, state in sorted(enemies.items())
        ],
    }


def _opportunity(view, team, seen_creeps):
    lane = SAFE_LANES[team]
    allies = [hero for hero in view["heroes"].values() if hero["team"] == team]
    enemies = [hero for hero in view["heroes"].values() if hero["team"] != team]
    lane_creeps = [unit for unit in view["creeps"].values() if _lane(unit) == lane]
    # Do not assume a fixed attack range or damage for every hero. These bounds
    # find a contestable scene; the viewer can judge the next attack themselves.
    targets = [
        creep
        for creep in lane_creeps
        if creep["team"] != team
        and creep["max_hp"] is not None
        and creep["hp"] <= min(110, 0.25 * creep["max_hp"])
    ]
    for target in sorted(targets, key=lambda point: (point["hp"], point["id"])):
        nearby = [creep for creep in lane_creeps if _distance(target, creep) <= 850]
        group = {creep["id"] for creep in nearby}
        if group & seen_creeps or not any(creep["team"] == team for creep in nearby):
            continue
        pair = [hero for hero in allies if _lane(hero) == lane and _distance(target, hero) <= 1100]
        counts = view["last_hits"]
        if len(pair) != 2 or any(hero["id"] not in counts for hero in pair):
            continue
        actor, partner = sorted(pair, key=lambda hero: counts[hero["id"]], reverse=True)
        if counts[actor["id"]] - counts[partner["id"]] < 2 or _distance(actor, target) > 650:
            continue
        opponents = [
            enemy
            for enemy in enemies
            if _distance(enemy, partner) <= 600 and _distance(enemy, actor) <= 900
        ]
        if opponents:
            opponent = min(opponents, key=lambda enemy: (_distance(enemy, partner), enemy["id"]))
            return actor["id"], partner["id"], opponent["id"], target, group
    return None


def _snapshot(view, team, actor, partner, anchor):
    def role(point):
        if point["id"] == actor:
            return "actor"
        if point["id"] == partner:
            return "partner"
        return "ally" if point["team"] == team else "enemy"

    center = anchor or view["heroes"].get(actor) or view["heroes"].get(partner)
    return {
        "t": view["t"],
        "heroes": [{**point, "role": role(point)} for point in view["heroes"].values()],
        "creeps": [
            point
            for point in view["creeps"].values()
            if center is not None and _distance(point, center) <= 1800
        ],
        "enemies": view["enemies"],
    }


def _eligible_pair_history(history, t, team, actor, partner):
    # Require recurring safe-lane presence before naming the other nearby hero a
    # lane partner. No slot or role assigned from minute 15 enters this view.
    present = Counter()
    for second in range(t - 15, t + 1):
        heroes = history.get(second, {}).get("heroes", {})
        for name in (actor, partner):
            if name in heroes and _lane(heroes[name]) == SAFE_LANES[team]:
                present[name] += 1
    return all(present[name] >= 10 for name in (actor, partner))


def _select(history, team):
    selected, seen_creeps = [], set()
    previous = -30
    for t, view in history.items():
        if t - previous < 30 or t < 30 or t + AFTER_SECONDS > 599:
            continue
        if not all(t + offset in history for offset in HISTORY_OFFSETS):
            continue
        candidate = _opportunity(view, team, seen_creeps)
        if candidate is None:
            continue
        actor, partner, opponent, target, group = candidate
        if not _eligible_pair_history(history, t, team, actor, partner):
            continue
        selected.append(
            {
                "t": t,
                "team": team,
                "lane": SAFE_LANES[team],
                "actor": actor,
                "partner": partner,
                "opponent": opponent,
                "target": target["id"],
                "actor_lh": view["last_hits"][actor],
                "partner_lh": view["last_hits"][partner],
                "frames": [
                    _snapshot(
                        history[t + offset], team, actor, partner, target if offset == 0 else None
                    )
                    for offset in HISTORY_OFFSETS
                ],
            }
        )
        previous = t
        seen_creeps.update(group)
    return selected


def _hero_damage(events, hero_teams, decision, first_tick, stop_tick):
    pair = {decision["actor"], decision["partner"]}
    damage = []
    uncertain = 0
    for event in events:
        if event["log_type"] != "DAMAGE" or not first_tick <= event["tick"] < stop_tick:
            continue
        attacker, target = event["attacker_name"], event["target_name"]
        if (
            not pair.intersection((attacker, target))
            or attacker not in hero_teams
            or target not in hero_teams
            or hero_teams[attacker] == hero_teams[target]
        ):
            continue
        if any(
            event.get(f"{side}_is_illusion_present") is True
            and event.get(f"{side}_is_illusion") is True
            for side in ("attacker", "target")
        ):
            continue
        if (
            not all(
                event.get(f"{side}_is_hero_present") is True
                and event.get(f"{side}_is_hero") is True
                and event.get(f"{side}_is_illusion_present") is True
                and event.get(f"{side}_is_illusion") is False
                and event.get(f"{side}_team") == hero_teams[hero]
                for side, hero in (("attacker", attacker), ("target", target))
            )
            or event.get("visible_" + SIDES[decision["team"]]) is not True
        ):
            uncertain += 1
            continue
        value = event.get("value")
        if not _number(value) or value < 0:
            uncertain += 1
            continue
        damage.append({"t": event["t"], "attacker": attacker, "target": target, "value": value})
    return damage, uncertain


def _reveal(decision, history, hero_teams, events):
    t, actor, target = decision["t"], decision["actor"], decision["target"]
    stop = t + AFTER_SECONDS
    endpoint = history.get(stop)
    change, damage, uncertain = None, [], 0
    target_state = {"status": "unobserved", "t": None, "hp": None}
    for second in range(t + 1, stop + 1):
        if target in history.get(second, {}).get("dead_creeps", ()):
            target_state = {"status": "dead", "t": second, "hp": None}
            break
    if endpoint is not None:
        after_lh = endpoint["last_hits"].get(actor)
        if after_lh is not None and after_lh >= decision["actor_lh"]:
            change = after_lh - decision["actor_lh"]
        if target_state["status"] != "dead" and target in endpoint["creeps"]:
            target_state = {
                "status": "visible_alive",
                "t": stop,
                "hp": endpoint["creeps"][target]["hp"],
            }
        damage, uncertain = _hero_damage(
            events, hero_teams, decision, history[t]["tick"], endpoint["tick"]
        )
    return {
        "start": t,
        "end": stop,
        "last_hits": change,
        "damage": damage,
        "damage_window_known": endpoint is not None,
        "damage_uncertain": uncertain,
        "target_state": target_state,
    }


def build_lane_trade_waves(frames, roster, events):
    """Return (decision, reveal) pairs; inputs are native frames, roster and events."""
    if isinstance(roster, dict):
        hero_teams = {name: identity[0] for name, identity in roster.items()}
    else:
        hero_teams = {row["hero"]: row["team"] for row in roster}
    if Counter(hero_teams.values()) != {2: 5, 3: 5}:
        raise ValueError("Opening roster requires five canonical heroes per team")
    views, sightings = {team: {} for team in SIDES}, {team: {} for team in SIDES}
    previous = -1
    for frame in frames:
        t = frame["t"]
        if t < 0:
            continue
        if t >= 600:
            break
        if type(t) is not int or t <= previous:
            raise ValueError("Opening frames must use increasing integer seconds")
        previous = t
        if frame["status"] != "observed":
            continue
        for team in SIDES:
            views[team][t] = _team_view(frame, team, hero_teams, sightings[team])
    opening_events = [
        event for event in events if 0 <= event["t"] < 600 and event["log_type"] == "DAMAGE"
    ]
    pairs = [
        (decision, _reveal(decision, views[team], hero_teams, opening_events))
        for team in SIDES
        for decision in _select(views[team], team)
    ]
    return sorted(pairs, key=lambda pair: (pair[0]["t"], pair[0]["team"]))
