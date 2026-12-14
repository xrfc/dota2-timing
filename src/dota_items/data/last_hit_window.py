"""Reconstruct team-visible last-hit references at each original wave-access sample."""

import hashlib
import json
import math
from collections import Counter

LOCAL_RADIUS = 1800
LOW_HP_FRACTION = 0.25


def _sha(value):
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def _number(value):
    return type(value) in (float, int) and math.isfinite(value)


def _located(point):
    return point is not None and _number(point.get("x")) and _number(point.get("y"))


def _distance(start, end):
    if _located(start) and _located(end):
        return math.hypot(end["x"] - start["x"], end["y"] - start["y"])
    return None


def _timeline(frames):
    rows = list(frames.values() if isinstance(frames, dict) else frames)
    by_t = {row["t"]: row for row in rows}
    if len(by_t) != len(rows) or any(type(t) is not int or not 0 <= t < 600 for t in by_t):
        raise ValueError("Expected unique opening seconds")
    return by_t


def _bounds(case):
    start, entry, end = (case["access"][k] for k in ("start", "t", "end"))
    if not (
        case["team"] in (2, 3)
        and all(type(t) is int for t in (case["t"], start, entry, end))
        and 0 <= case["t"] < start <= entry <= end < 600
        and end - start <= 12
    ):
        raise ValueError("Invalid parent wave access window or perspective")
    return start, entry, end


def _public_hero(hero):
    # In particular, the actor's counter is reserved for the follow-up.
    return {k: hero[k] for k in ("id", "team", "x", "y", "hp", "max_hp")}


def _attack_profile(hero):
    radius = hero.get("attack_range")
    white_min, white_max = hero.get("damage_min"), hero.get("damage_max")
    extra, quell = hero.get("damage_bonus"), hero.get("cleave_quell_bonus")
    damage = {
        "white_min": white_min,
        "white_max": white_max,
        "bonus": extra,
        "quell": quell,
        "low": None,
        "high": None,
        "basis": "unknown",
    }
    if _number(white_min) and _number(white_max) and 0 < white_min <= white_max:
        known_bonus = extra if _number(extra) else 0
        known_quell = quell if _number(quell) else 0
        damage.update(
            low=white_min + known_bonus + known_quell,
            high=white_max + known_bonus + known_quell,
            basis=(
                "native_pre_armor" if _number(extra) and _number(quell) else "partial_pre_armor"
            ),
        )
    return radius if _number(radius) and radius > 0 else None, damage


def _support(frame, history, actor, team):
    """Unique most frequent nearby, lower-CS safe-lane ally in the preceding 30 samples."""
    if not actor or not _number(actor.get("lh")):
        return None
    candidates = {
        h["id"]: h
        for h in frame["heroes"]
        if h["team"] == team and _number(h.get("lh")) and actor["lh"] - h["lh"] >= 2
    }
    visits = Counter()
    for past in history:
        carry = next((h for h in past["heroes"] if h["id"] == actor["id"]), None)
        if carry is None:
            continue
        for other in past["heroes"]:
            if other["id"] not in candidates:
                continue
            if (other["x"] - other["y"]) * (1 if team == 2 else -1) > 3000 and _distance(
                carry, other
            ) <= 1200:
                visits[other["id"]] += 1
    best = max(visits.values(), default=0)
    winners = [name for name, count in visits.items() if count == best]
    if best >= 8 and len(winners) == 1:
        return {**_public_hero(candidates[winners[0]]), "samples": best}
    return None


def _sightings(frame, team, trails):
    """Only visible, living native hero positions update a two-sample trail."""
    t = frame["t"]
    actual = {h["id"]: h for h in frame["heroes"] if h["team"] != team}
    enemies = []
    for row in frame.get("enemies", ()):
        name = row["id"]
        hero = actual.get(name) if row["status"] == "visible" else None
        last, previous = trails.get(name, (None, None))
        if hero is not None:
            previous = last if last and last["t"] == t - 1 else None
            last = {"t": t, "x": hero["x"], "y": hero["y"]}
            trails[name] = (last, previous)
        # A projected frame may carry a legitimate sighting from before the supplied prefix.
        source = row.get("last")
        if _located(source) and 0 <= source["t"] <= t and (not last or last["t"] < source["t"]):
            last, previous = dict(source), None
            trails[name] = (last, previous)
        enemies.append(
            {
                "id": name,
                "status": row["status"] if row["status"] != "visible" or hero else "unlocated",
                "last": last,
                "previous": previous,
                "age": t - last["t"] if last is not None else None,
                **({"x": hero["x"], "y": hero["y"]} if hero is not None else {}),
            }
        )
    return enemies


def _geometry(origin, target, radius):
    distance = _distance(origin, target)
    if distance is None or not _number(radius) or radius <= 0:
        return {
            "distance": distance,
            "range": None,
            "step": None,
            "point": None,
            "status": "unknown",
        }
    step = max(0.0, distance - radius)
    fraction = step / distance if step else 0
    point = {k: origin[k] + fraction * (target[k] - origin[k]) for k in ("x", "y")}
    return {
        "range": radius,
        "distance": distance,
        "step": step,
        "point": point,
        "status": "step" if step else "in_range",
    }


def _risk(origin, point, ally, enemies):
    markers = []
    for enemy in enemies:
        visible = enemy["status"] == "visible"
        marker = enemy if visible else enemy["last"]
        if marker:
            markers.append(
                {
                    "id": enemy["id"],
                    "kind": "visible" if visible else "last",
                    "age": enemy["age"],
                    "origin": _distance(origin, marker),
                    "at_point": _distance(point, marker),
                }
            )
    return {
        "enemies": markers,
        "unseen": sum(e["status"] != "visible" for e in enemies),
        "never_seen": sum(e["last"] is None for e in enemies),
        "ally": (
            {
                "id": ally["id"],
                "origin": _distance(origin, ally),
                "at_point": _distance(point, ally),
            }
            if ally
            else None
        ),
    }


def _creep_damage(profile, creep, prior):
    # Valve 7.27 physical armor formula. Unknown modifiers, attack record and
    # projectile timing prevent a guarantee even for these ordinary lane creeps.
    armor = creep.get("armor")
    low = high = None
    basis = "unknown"
    if (
        profile["basis"] == "native_pre_armor"
        and creep["kind"] in ("melee", "ranged", "flagbearer")
        and _number(armor)
        and armor >= 0
    ):
        # Keep an exactly integral boundary integral (e.g. 53 raw vs 1 armor = 50).
        divisor = 50 + 3 * armor
        low, high = 50 * profile["low"] / divisor, 50 * profile["high"] / divisor
        basis = "armor_reference"
    return {
        **profile,
        "basis": basis,
        "low": low,
        "high": high,
        "armor": armor,
        "observed": {"low": min(prior), "high": max(prior), "n": len(prior)} if prior else None,
    }


def _damage_band(hp, damage):
    low, high = damage.get("low"), damage.get("high")
    if not (_number(low) and _number(high) and 0 < low <= high):
        return "unknown"
    if hp <= low:
        return "within_low"
    if hp <= high:
        return "within_roll"
    return "above_high"


def _second(t, frame, case, by_t, enemies):
    team = case["team"]
    sec = dict(
        t=t,
        observed=frame is not None,
        actor=None,
        ally=None,
        allies=[],
        enemies=enemies,
        creeps=[],
        targets=[],
    )
    if frame is None:
        return sec
    actor = next(
        (h for h in frame["heroes"] if h["id"] == case["actor"] and h["team"] == team), None
    )
    sec["allies"] = [
        _public_hero(h) for h in frame["heroes"] if h["team"] == team and h["id"] != case["actor"]
    ]
    if actor is None:
        return sec
    radius, damage = _attack_profile(actor)
    sec["actor"] = {**_public_hero(actor), "range": radius, "damage": damage}
    history = [by_t[s] for s in range(max(0, t - 29), t + 1) if s in by_t]
    sec["ally"] = _support(frame, history, actor, team)
    recent = {}
    for past in history:
        for event in past.get("events", ()):
            if (
                event["attacker"] == actor["id"]
                and event["attacker_team"] == team
                and event["target_team"] == 5 - team
                and event.get("inflictor") in ("", None)
                and _number(event["value"])
                and event["value"] > 0
            ):
                recent.setdefault(event["target"], []).append(event["value"])
    for creep in frame["creeps"]:
        if _distance(actor, creep) > LOCAL_RADIUS or creep["hp"] <= 0:
            continue
        unit = {k: creep[k] for k in ("id", "name", "kind", "team", "hp", "max_hp", "x", "y")}
        sec["creeps"].append(unit)
        if creep["team"] != 5 - team:
            continue
        target_damage = _creep_damage(damage, creep, recent.get(creep["name"], []))
        band = _damage_band(creep["hp"], target_damage)
        low_fraction = (
            _number(creep["max_hp"]) and 0 < creep["hp"] <= LOW_HP_FRACTION * creep["max_hp"]
        )
        if not low_fraction and band not in ("within_low", "within_roll"):
            continue
        geometry = _geometry(actor, creep, radius)
        sec["targets"].append(
            {
                **unit,
                **geometry,
                "damage": target_damage,
                "hp_band": band,
                "risk": _risk(actor, geometry["point"], sec["ally"], enemies),
            }
        )
    return sec


def freeze_window(case, frames):
    """Project each observation from its own time and earlier team-visible samples only."""
    start, entry, end = _bounds(case)
    by_t = _timeline(frames)
    trails, seconds = {}, []
    for t in range(min(by_t, default=start), end + 1):
        frame = by_t.get(t)
        enemies = _sightings(frame, case["team"], trails) if frame is not None else []
        if t >= start:
            seconds.append(_second(t, frame, case, by_t, enemies))
    if not seconds or seconds[0]["t"] != start:
        raise ValueError("Replay lacks the start of the selected access window")
    before = {
        **{k: case[k] for k in ("id", "match", "team", "t", "actor")},
        "start": start,
        "end": end,
        "entry": entry,
        "seconds": seconds,
    }
    return {**before, "fingerprint": _sha(before)}


def _followup_seconds(case, frames, before):
    team, actor = case["team"], case["actor"]
    observed_names = set()
    prior_clock = None
    seconds = []
    for snap in before["seconds"]:
        t = snap["t"]
        frame = frames.get(t, {})
        hero = next(
            (h for h in frame.get("heroes", ()) if h["id"] == actor and h["team"] == team), {}
        )
        lh = hero.get("lh")
        lh = lh if type(lh) is int and lh >= 0 else None
        creeps = [c for c in snap["creeps"] if c["team"] == 5 - team]
        names = {c["name"] for c in frame.get("creeps", ()) if c["team"] == 5 - team}
        # Only positive callbacks received between this window's first and last frame ticks.
        # Native DAMAGE names identify the unit type; many entities share it.
        damage = []
        if t > before["start"]:
            for event in frame.get("events", ()):
                if (
                    event["attacker"] == actor
                    and event["attacker_team"] == team
                    and event["target_team"] == 5 - team
                    and event["target"] in names | observed_names
                    and _number(event["value"])
                    and event["value"] > 0
                ):
                    damage.append(
                        {
                            **{k: event[k] for k in ("tick", "t", "target", "value")},
                            "inflictor": event.get("inflictor"),
                            "attack": "named_inflictor"
                            if event.get("inflictor")
                            else "no_named_inflictor",
                        }
                    )
        clock = hero.get("last_attack_time")
        advanced = None
        if _number(clock) and _number(prior_clock) and clock >= prior_clock:
            advanced = clock > prior_clock
        prior_clock = clock
        previous_lh = seconds[-1]["lh"] if seconds else None
        seconds.append(
            {
                "t": t,
                "observed": bool(frame),
                "lh": lh,
                "delta": None if lh is None or previous_lh is None else lh - previous_lh,
                "damage": damage,
                "attack_clock_advanced": advanced,
                "creeps": [{"id": c["id"], "hp": c["hp"]} for c in creeps],
            }
        )
        observed_names = names
    return seconds


def grade_window(case, before, frames):
    """Verify the same frozen scene, then document observed damage and both endpoint counters."""
    if before["fingerprint"] != _sha({k: v for k, v in before.items() if k != "fingerprint"}):
        raise ValueError("Last-hit scene fingerprint mismatch")
    by_t = _timeline(frames)
    if freeze_window(case, by_t)["fingerprint"] != before["fingerprint"]:
        raise ValueError("Follow-up does not match the frozen scene")
    cohort_ids = set(case["cohorts"]["enemy"])
    contact = case["access"]["enemy_id"]
    touches = [
        (s["t"], c["id"])
        for s in before["seconds"]
        if s["actor"] is not None and s["t"] <= before["entry"]
        for c in s["creeps"]
        if c["id"] in cohort_ids
        and c["team"] == 5 - case["team"]
        and _distance(s["actor"], c) <= 650
    ]
    if not touches or touches[0][0] != before["entry"] or (before["entry"], contact) not in touches:
        raise ValueError("Parent first approach is not reproduced by replay")
    seconds = _followup_seconds(case, by_t, before)
    lh_start, lh_end = seconds[0]["lh"], seconds[-1]["lh"]
    if lh_start is None or lh_end != lh_start or case["access"].get("last_hits") != 0:
        raise ValueError("Registered zero last-hit endpoints differ from replay")
    if any(sec["lh"] not in (None, lh_start) for sec in seconds):
        raise ValueError("Nonmonotone or inconsistent last-hit counter")
    entry = before["entry"]
    return {
        **{k: before[k] for k in ("id", "match", "team", "start", "entry", "end")},
        "before_sha256": before["fingerprint"],
        "cohort_ids": sorted(case["cohorts"]["enemy"]),
        "last_hits": lh_end - lh_start,
        "seconds": seconds,
        "damage_events": sum(len(s["damage"]) for s in seconds),
        "attack_clock_advances": sum(s["attack_clock_advanced"] is True for s in seconds),
        "damage_events_after_entry": sum(len(s["damage"]) for s in seconds if s["t"] > entry),
    }


def summarize_windows(pairs):
    """Count distinct cases as well as per-second and per-candidate observations after entry."""
    seen, matches = set(), set()
    totals, geometry, bands, by_case = Counter(), Counter(), Counter(), Counter()
    for before, after in pairs:
        key = before["id"]
        if (
            key in seen
            or key != after["id"]
            or before["match"] != after["match"]
            or before["fingerprint"] != after["before_sha256"]
        ):
            raise ValueError("Repeated or mismatched last-hit case")
        seen.add(key)
        matches.add(before["match"])
        flags = set()
        for second in before["seconds"]:
            if second["t"] < before["entry"]:
                continue
            totals["seconds"] += 1
            totals["observed_seconds"] += int(second["observed"])
            totals["actor_seconds"] += int(second["actor"] is not None)
            totals["ally_proxy_seconds"] += int(second["ally"] is not None)
            if any(e["status"] != "visible" for e in second["enemies"]):
                totals["unlocated_enemy_seconds"] += 1
                flags.add("unlocated_enemy")
            if second["targets"]:
                totals["low_hp_seconds"] += 1
                flags.add("low_hp")
            for target in second["targets"]:
                totals["target_samples"] += 1
                geometry[target["status"]] += 1
                bands[target["hp_band"]] += 1
                flags.add(target["status"])
                if target["hp_band"] in ("within_low", "within_roll"):
                    flags.add("hp_within_reference")
                    if target["status"] == "in_range":
                        flags.add("in_range_within_reference")
                if target["status"] == "step":
                    if any(
                        e["kind"] == "visible" and e["at_point"] < e["origin"]
                        for e in target["risk"]["enemies"]
                    ):
                        flags.add("step_nearer_visible_enemy")
        if after["damage_events_after_entry"]:
            flags.add("observed_damage")
        by_case.update(flags)
    return {
        "cases": len(seen),
        "matches": len(matches),
        **totals,
        "target_geometry": {k: geometry[k] for k in ("in_range", "step", "unknown")},
        "target_hp_band": {
            k: bands[k] for k in ("within_low", "within_roll", "above_high", "unknown")
        },
        "case_counts": {
            k: by_case[k]
            for k in (
                "low_hp",
                "in_range",
                "step",
                "unknown",
                "hp_within_reference",
                "in_range_within_reference",
                "step_nearer_visible_enemy",
                "unlocated_enemy",
                "observed_damage",
            )
        },
    }
