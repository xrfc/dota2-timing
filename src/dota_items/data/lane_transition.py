"""Trace one selected player through the 10:00–14:59 lane-review gap."""

import math
from collections import defaultdict

from dota_items.data.decision_team_state import player_id
from dota_items.data.observer import ObserverIndex

START = 570
END = 930


def _samples(player):
    """Join on the actual recorded tick, retaining one complete second at a time."""

    def index(rows):
        result = {}
        for row in rows:
            second = row["time"]
            if START <= second <= END:
                if type(second) is not int or second in result:
                    raise ValueError("Ambiguous player sample within the review window")
                result[second] = row
        return result

    positions = index(player["position_log"])
    economy = index(player["economy_log"])
    rows = []
    for second in range(START, END + 1):
        pos, econ = positions.get(second), economy.get(second)
        if pos is None or econ is None or pos["source_tick"] != econ["source_tick"]:
            raise ValueError(f"Missing aligned position and economy sample at {second}")
        tick, hits = pos["source_tick"], econ["last_hits"]
        xy = [pos["x"], pos["y"]]
        if (
            type(tick) is not int
            or (rows and rows[-1]["tick"] >= tick)
            or type(hits) is not int
            or hits < 0
            or any(type(n) not in (float, int) or not math.isfinite(n) for n in xy)
        ):
            raise ValueError(f"Invalid player sample at {second}")
        rows.append({"second": second, "tick": tick, "position": xy, "last_hits": hits})
    return rows


def _hero_name(visibility, pid):
    names = defaultdict(set)
    for event in visibility:
        row = event["payload"]
        if row.get("hero_name"):
            names[row["player_id"]].add(row["hero_name"])
    if len(names[pid]) != 1:
        raise ValueError("No unique hero identity for the selected slot")
    hero = next(iter(names[pid]))
    if any(hero in choices for other, choices in names.items() if other != pid):
        raise ValueError("The combat log hero name maps to multiple player slots")
    return hero


def _visible_hits(events, hero, team):
    enemy_creep = "npc_dota_creep_badguys_" if team == 2 else "npc_dota_creep_goodguys_"
    visible = "visible_radiant" if team == 2 else "visible_dire"
    hits, omitted = [], 0
    for event in events:
        second, p = event["time"], event["payload"]
        if not START <= second <= END or p.get("log_type") != "DAMAGE":
            continue
        if (
            p.get("attacker_name") != hero
            or p.get("damage_source_name") != hero
            or p.get("attacker_team") != team
            or p.get("attacker_is_hero") is not True
            or p.get("attacker_is_illusion") is not False
            or p.get("attacker_is_illusion_present") is not True
            or p.get("inflictor_name") != ""
            or type(p.get("value")) not in (int, float)
            or not math.isfinite(p["value"])
            or p["value"] <= 0
        ):
            continue
        target = p.get("target_name", "")
        if target.startswith(enemy_creep) and p.get("target_team") == 5 - team:
            kind = "lane"
        elif target.startswith("npc_dota_neutral_") and p.get("target_team") == 4:
            kind = "neutral"
        else:
            continue
        if p.get(visible) is not True:
            omitted += 1
            continue
        tick = event["source_tick"]
        if type(second) is not int or type(tick) is not int or p.get("tick") != tick:
            raise ValueError("Combat event has inconsistent timing")
        hits.append(
            {
                "second": second,
                "tick": tick,
                "source_ref": event["source_ref"],
                "target": target,
                "kind": kind,
            }
        )
    return sorted(hits, key=lambda hit: hit["tick"]), omitted


def build_review(match, player_slot):
    """Retrospective observations only. No lane classification or alternative payoff."""
    if type(player_slot) is not int:
        raise ValueError("An integer roster slot is required")
    pid = player_id(player_slot)
    players = [p for p in match["players"] if p["player_slot"] == player_slot]
    if len(players) != 1 or match["duration"] < END or type(match["match_id"]) is not int:
        raise ValueError("A single selected slot and the full review window are required")
    player = players[0]
    channels = match["context"]["channels"]
    hero = _hero_name(channels["hero_visibility_events"], pid)
    hits, omitted = _visible_hits(channels["combat_log"], hero, 2 if player_slot < 5 else 3)

    # Simultaneous impacts can have different target types. Drop the ordering across
    # such a group, instead of manufacturing a path from event serialization order.
    by_tick = defaultdict(list)
    for hit in hits:
        by_tick[hit["tick"]].append(hit)
    transitions = []
    previous = None
    for group in by_tick.values():
        if len({hit["kind"] for hit in group}) > 1:
            previous = None
            continue
        current = group[0]
        if previous and previous["kind"] != current["kind"]:
            transitions.append({"previous": previous, "current": current})
        previous = group[-1]

    observer = ObserverIndex(match)
    perspectives = [
        {"second": second, "enemies": observer.sample(player_slot, second, history=0)["enemies"]}
        for second in (START, *range(600, 901, 60), END)
    ]
    return {
        "perspectives": perspectives,
        "schema": "lane-transition-observations/1",
        "match_id": match["match_id"],
        "duration": match["duration"],
        "player_slot": player_slot,
        "hero_name": hero,
        "hero_id": player["hero_id"],
        "start": START,
        "end": END,
        "samples": _samples(player),
        "hits": hits,
        "omitted_damage_events": omitted,
        "transitions": transitions,
    }
