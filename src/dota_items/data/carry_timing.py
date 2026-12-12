"""Opening-lane prediction grid and outcome joins. Entity keys include the serial."""

import math
from collections import Counter, defaultdict, deque

from .carry_outcomes import outcomes


def _living(unit):
    return (
        unit is not None
        and unit["life"] == 0
        and type(unit["hp"]) is int
        and type(unit.get("maximum")) is int
        and 0 < unit["hp"] <= unit["maximum"]
    )


def _history(past, target, team):
    """Stop at the first gap in vision, life, identity or packet clock."""
    samples = []
    for p in reversed(past):
        u = p["units"].get(target)
        if not _living(u) or team not in u["visible_to"]:
            break
        if samples and (samples[-1][0] - p["raw"] > 2 or samples[-1][2] - p["tick"] > 2):
            break
        samples.append((p["raw"], u["hp"], p["tick"]))
        if samples[0][0] - samples[-1][0] >= 30:
            break
    first, hp, _ = samples[0]
    drops = [
        first - newer[0]
        for newer, older in zip(samples, samples[1:], strict=False)
        if newer[1] < older[1]
    ]
    result = {}
    for horizon in (15, 30):
        prior = next((s for s in samples if first - s[0] >= horizon), None)
        # Only an actually observed historical value is used. Times can differ by one tick.
        result[f"loss{horizon}"] = (
            max(0, prior[1] - hp) * horizon / (first - prior[0]) if prior else None
        )
    result["hits30"] = len(drops) if result["loss30"] is not None else None
    result["since_hit"] = min(drops) / 30 if drops else None
    return result


class AttackHistory:
    """Prefix of visible observations. No retroactive changes to launch or animation rows."""

    def __init__(self):
        self.flights = {}
        self.animations = defaultdict(lambda: deque(maxlen=12))
        self.ends = {}
        self.speeds = {}
        self.classes = {}

    def advance(self, raw, events):
        for event in events:
            kind = event["kind"]
            # The replacement for a reused handle can be hidden even if its old
            # endpoints were visible. Spectator orders are also outside the grid.
            if kind in ("projectile_reuse", "attack_order", "stop_order"):
                continue
            source, target = event["source_id"], event["target_id"]
            when = event["raw"]
            for key in ("source", "target"):
                ident = event[key + "_id"]
                if ident is not None and event[key + "_class"]:
                    self.classes[ident] = event[key + "_class"]
            if kind == "projectile":
                self.ends[source] = when
                if event.get("speed") and event["speed"] > 0:
                    self.speeds[source] = (when, event["speed"])
                travel = event["travel_s"]
                if travel is not None and travel > 0:
                    self.flights[event["launch_id"]] = (source, target, when + 30 * travel)
            elif kind == "projectile_end":
                self.flights.pop(event["launch_id"], None)
            elif kind == "projectile_dodge":
                self.flights = {k: v for k, v in self.flights.items() if v[1] != target}
            elif kind == "attack_animation":
                self.animations[source].append(event)
            elif kind == "animation_end":
                self.ends[source] = when
        self.flights = {k: v for k, v in self.flights.items() if v[2] > raw}

    def profile(self, actor, raw):
        owner = actor["id"]
        anims = self.animations[owner]
        last = anims[-1] if anims else None
        bat, release = actor["base_attack_time"], actor["last_attack_time"]
        interval = cooldown = cast = None
        if bat and bat > 0 and release and 0 < release <= raw / 30:
            for animation in reversed(anims):
                point, rate = animation["castpoint_s"], animation["playback_rate"]
                start = animation["raw"] / 30
                if (
                    point
                    and point > 0
                    and rate
                    and rate > 0
                    and abs(start + point - release) <= 4 / 30
                    and raw / 30 - release <= 30
                ):
                    interval = bat / rate
                    cooldown = max(0, start + interval - raw / 30)
                    cast = point
                    break
        windup = False
        if last and last["castpoint_s"]:
            end = self.ends.get(owner, -1)
            if raw - last["raw"] < 30 * last["castpoint_s"]:
                windup = None if end == last["raw"] else end < last["raw"]
        speed = self.speeds.get(owner)
        speed = speed[1] if speed and raw - speed[0] <= 900 else None
        return interval, cooldown, cast, windup, speed


def _window(hp, loss, damage, armor, ready, delay, in_range, windup):
    """Conditional stationary-target estimate. Times refer to impact, then to command start."""
    result = dict(enter_s=None, exit_s=None, window_s=None, ready_in_window=None)
    if None in (loss, damage, armor) or damage <= 0 or armor < 0:
        return result
    threshold = damage / (1 + 0.06 * armor)
    if loss == 0:
        enter = 0 if hp <= threshold else None
        end = 1
    else:
        enter = max(0, (hp - threshold) / loss)
        end = min(1, hp / loss)
    # A still-living target at the one-second observation limit is eligible.
    # The estimated instant of death itself is excluded.
    end_inclusive = loss < hp
    if enter is None or enter > end or (enter == end and not end_inclusive):
        result.update(window_s=0, ready_in_window=False)
        return result
    result.update(enter_s=enter, exit_s=end, window_s=end - enter)
    if in_range is False:
        result["ready_in_window"] = False
    elif ready is not None and delay is not None and in_range and windup is False:
        first = max(ready, enter - delay)
        last = end - delay
        if math.isclose(first, last, rel_tol=0, abs_tol=1e-12):
            last = first
        result["ready_in_window"] = first < last or (first == last and end_inclusive)
        if result["ready_in_window"]:
            result.update(command_from_s=first, command_until_s=last)
            result["command_until_inclusive"] = end_inclusive
    return result


def features(past, heroes, actor, target, distance, history, profile):
    """Only receive information available by this packet, including the anchor packet."""
    now = past[-1]
    unit = now["units"][target]
    raw, team = now["raw"], actor["team"]
    values = _history(past, target, team)
    interval, cooldown, cast, windup, speed = profile
    flights = [v for v in history.flights.values() if v[1] == target]
    rivals = [
        (math.dist(h["xy"], unit["xy"]), h["attack_range"])
        for h in heroes
        if h["team"] != team and team in h["visible_to"] and h["alive"] and h["xy"] is not None
    ]
    # Deny proximity is a visible opportunity proxy. Missing range stays unknown.
    deniable = 2 * unit["hp"] <= unit["maximum"]
    ranges = [d <= r for d, r in rivals if r is not None]
    if not deniable or any(ranges) or len(ranges) == len(rivals):
        deny_range = deniable and any(ranges)
    else:
        deny_range = None
    reach = actor["attack_range"]
    in_range = distance <= reach if reach is not None else None
    values.update(
        hp_fraction=unit["hp"] / unit["maximum"],
        incoming=len(flights),
        arriving15=sum(v[2] <= raw + 15 for v in flights),
        windups=windup,
        own_flight=sum(v[0] == actor["id"] for v in flights),
        attack_interval=interval,
        armor=unit["armor"],
        distance=distance,
        deny_near=sum(d <= 1100 for d, _ in rivals) if deniable else 0,
        deny_in_range=deny_range,
        own_in_range=in_range,
        cooldown=cooldown,
    )
    for key in ("damage_min", "damage_max"):
        white, bonus = actor[key], actor["damage_bonus"]
        values[key] = white + bonus if None not in (white, bonus) else None
    delay = None
    if cast and actor["ranged"] is False:
        delay = cast
    elif cast and actor["ranged"] is True and speed:
        delay = cast + distance / speed
    # Apply the ordinary physical-damage approximation only when a visible event
    # has established the creep class by this packet. Siege units have distinct rules.
    ordinary = history.classes.get(target) == "CDOTA_BaseNPC_Creep_Lane"
    window = _window(
        unit["hp"],
        values["loss30"],
        values["damage_min"] if ordinary else None,
        unit["armor"],
        cooldown,
        delay,
        in_range,
        windup,
    )
    values.update({k: v for k, v in window.items() if not k.startswith("command_")})
    return values, window


def grid(evidence):
    """Yield feature rows only, once per observed half-second bin and hero/creep pair."""
    start, interval = evidence["start_s"], evidence["interval_s"]
    schedules = {team: AttackHistory() for team in (2, 3)}
    frames, attacks = evidence["heroes"], evidence["attacks"]
    frame_index, event_index, previous = -1, 0, -1
    past = deque()
    for i, packet in enumerate(evidence["packets"]):
        raw, tick = packet["raw"], packet["tick"]
        seconds = raw * interval - start
        if seconds >= 600:
            break
        past.append(packet)
        while past[0]["raw"] < raw - 31:
            past.popleft()
        slot = math.floor(2 * seconds)
        if slot <= previous:
            continue
        while frame_index + 1 < len(frames) and frames[frame_index + 1]["tick"] <= tick:
            frame_index += 1
        # The first complete packet in each half-second bin has both hero and
        # creep observations. A stale enemy position cannot establish current vision.
        if frame_index < 0 or frames[frame_index]["tick"] != tick:
            continue
        if frames[frame_index]["raw"] != raw:
            raise ValueError("Hero frame differs from native packet clock")
        previous = slot
        start_event = event_index
        while event_index < len(attacks) and attacks[event_index]["tick"] <= tick:
            event_index += 1
        events = attacks[start_event:event_index]
        for team, history in schedules.items():
            history.advance(
                raw,
                (
                    e
                    for e in events
                    if e["raw"] is not None and e["raw"] <= raw and team in e["visible_to"]
                ),
            )
        heroes = frames[frame_index]["heroes"]
        for actor in heroes:
            side = actor["team"]
            if not (
                actor["carry"]
                and actor["alive"]
                and actor["xy"] is not None
                and side in actor["visible_to"]
            ):
                continue
            history = schedules[side]
            profile = history.profile(actor, raw)
            for target, u in packet["units"].items():
                if not (
                    _living(u)
                    and u["team"] == 5 - side
                    and side in u["visible_to"]
                    and u["xy"] is not None
                ):
                    continue
                distance = math.dist(actor["xy"], u["xy"])
                if distance > 1100:
                    continue
                x, window = features(past, heroes, actor, target, distance, history, profile)
                yield (
                    i,
                    {
                        "match_id": evidence["identity"]["match_id"],
                        "tick": tick,
                        "actor_id": actor["id"],
                        "team": side,
                        "slot": actor["slot"],
                        "target_id": target,
                        "ranged": actor["ranged"],
                        "features": x,
                        "window": window,
                    },
                )


def samples(evidence):
    packets = evidence["packets"]
    observed = evidence["credit"]["deaths"]
    credits = {(c["target_id"], c["death_tick"]): c for c in observed}
    if len(credits) != len(observed):
        raise ValueError("Repeated credit record for the same death")
    counts = defaultdict(Counter)
    rows = []
    for i, row in grid(evidence):
        labels, reasons = outcomes(
            packets,
            i,
            row["target_id"],
            row["actor_id"],
            credits,
            actor_team_slot=(row["team"], row["slot"]),
        )
        for name, reason in reasons.items():
            counts[name][reason] += 1
        row["labels"] = labels
        rows.append(row)
    return rows, dict(counts)
