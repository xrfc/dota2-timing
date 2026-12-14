"""Observed lane outcomes after a live packet-end decision. Receipts belong to one match."""

HORIZONS = (9, 15, 30)
TASKS = ("death", "hp", "lh9", "lh15", "lh30")


def _life(unit):
    if unit is None:
        return "target_absent_or_reused"
    hp, life = unit.get("hp"), unit.get("life")
    if type(hp) is not int or type(life) is not int:
        return "missing_life_fields"
    if hp > 0 and life == 0:
        return "alive"
    if hp <= 0 and life in (1, 2):
        return "dead"
    return "ambiguous_life_fields"


def _health(unit):
    maximum = unit.get("maximum")
    if type(maximum) is int and 0 < unit["hp"] <= maximum:
        return unit["hp"], maximum
    return None


def _paused_boundary(packets, index, target, unit):
    """At one unpaused instant several ordered replay packets can carry different states."""
    time = packets[index]["raw"]
    last_tick = packets[index]["tick"]
    health = _health(unit)
    for i in range(index + 1, len(packets)):
        other = packets[i]
        if other["raw"] != time:
            break
        current = other["units"].get(target)
        if not 0 < other["tick"] - last_tick <= 2 or _life(current) != "alive":
            return False, None
        if _health(current) != health:
            health = None
        last_tick = other["tick"]
    return True, health


def _credit(row, target, tick, raw, target_team, actor, actor_team_slot):
    if row is None:
        return None, "no_credit_receipt"
    if row["target_id"] != target or row["death_tick"] != tick or row["death_raw_tick"] != raw:
        return None, "credit_identity_conflict"
    if row["status"] != "confirmed":
        return None, f"credit_{row['status']}:{row['reason']}"
    if target_team not in (2, 3) or row["target_team"] != target_team:
        return None, "credit_target_team_conflict"
    if row["credit_type"] == "tower" and row["hero_id"] is None:
        return 0, "confirmed_tower_kill"
    hero, team, kind = row["hero_id"], row["hero_team"], row["kind"]
    if (
        row["credit_type"] != "player"
        or not hero
        or team not in (2, 3)
        or kind not in ("last_hit", "deny")
        or (kind == "deny") != (team == target_team)
    ):
        return None, "invalid_player_credit"
    if actor_team_slot is not None and actor_team_slot[0] == target_team:
        return None, "actor_not_enemy_of_target"
    if kind == "deny":
        return (None, "actor_credit_conflict") if hero == actor else (0, "confirmed_deny")
    if actor_team_slot is None:
        return (1, "actor_hero_credit") if hero == actor else (None, "actor_slot_unavailable")
    slot = row["slot"]
    if type(slot) is not int or not 0 <= slot < 5:
        return None, "credit_slot_unavailable"
    if (team, slot) == actor_team_slot:
        return 1, "actor_hero_credit" if hero == actor else "actor_slot_credit"
    if hero == actor:
        return None, "actor_credit_conflict"
    return 0, "confirmed_other_player_credit"


def _horizon(labels, reasons, horizon, alive, hp, hp_reason, credit):
    key = f"lh{horizon}"
    if alive:
        labels[key], reasons[key] = 0, "target_alive_at_horizon"
    else:
        labels[key], reasons[key] = credit
    if horizon == 15:
        labels["death"] = int(not alive)
        reasons["death"] = "observed_death" if not alive else "target_alive_at_horizon"
        labels["hp"], reasons["hp"] = hp, hp_reason


def outcomes(packets, index, target_id, actor_id, credits_by_key, *, actor_team_slot=None):
    """Use only positively ordered evidence for the same serial-bound target.

    An equally dated pause packet cannot establish a death after the live anchor. HP at
    a skipped 15th tick requires identical measured health and maximum bracketing it.
    Credit time is the bound death event; a message may corroborate it in an adjacent packet.
    `actor_team_slot` identifies the player when their selected hero entity changes.
    """
    if not 0 <= index < len(packets):
        raise ValueError("Decision index outside packet series")
    if actor_team_slot is not None:
        team, slot = actor_team_slot
        if (
            type(team) is not int
            or team not in (2, 3)
            or type(slot) is not int
            or not 0 <= slot < 5
        ):
            raise ValueError("Invalid actor team and player slot")
        actor_team_slot = team, slot
    anchor = packets[index]
    start = previous_raw = anchor["raw"]
    previous_tick = anchor["tick"]
    previous_unit = anchor["units"].get(target_id)
    if _life(previous_unit) != "alive" or type(start) is not int or type(previous_tick) is not int:
        raise ValueError("Decision requires an observed living target and integer packet clock")
    target_team = previous_unit.get("team")
    labels = dict.fromkeys(TASKS)
    reasons = dict.fromkeys(TASKS, "end_of_capture")
    next_horizon = 0
    failure = None
    for i in range(index + 1, len(packets)):
        p = packets[i]
        raw, tick = p["raw"], p["tick"]
        if (
            type(tick) is not int
            or type(raw) is not int
            or not 0 < tick - previous_tick <= 2
            or not 0 <= raw - previous_raw <= 2
        ):
            failure = "packet_clock_gap"
            break
        unit = p["units"].get(target_id)
        state = _life(unit)
        elapsed = raw - start
        if state not in ("alive", "dead"):
            failure = state
            break
        if state == "dead":
            if elapsed == 0:
                failure = "death_at_anchor_clock"
                break
            credit = _credit(
                credits_by_key.get((target_id, tick)),
                target_id,
                tick,
                raw,
                target_team,
                actor_id,
                actor_team_slot,
            )
            for horizon in HORIZONS[next_horizon:]:
                if elapsed > horizon:
                    key = f"lh{horizon}"
                    reasons[key] = "death_interval_crosses_horizon"
                    if horizon == 15:
                        reasons["death"] = reasons["hp"] = reasons[key]
                else:
                    _horizon(labels, reasons, horizon, False, 0.0, "observed_death", credit)
            return labels, reasons
        horizon = HORIZONS[next_horizon]
        if elapsed >= horizon:
            hp, reason = None, "hp_not_observed_at_horizon"
            if horizon == 15:
                now = _health(unit)
                if now and (elapsed == horizon or now == _health(previous_unit)):
                    hp = now[0] / now[1]
                    reason = "exact_horizon_hp" if elapsed == horizon else "unchanged_bracketing_hp"
            stable = True
            if elapsed == horizon and i + 1 < len(packets) and packets[i + 1]["raw"] == raw:
                stable, boundary_hp = _paused_boundary(packets, i, target_id, unit)
                if boundary_hp is None and hp is not None:
                    hp, reason = None, "hp_changes_at_paused_horizon"
            if stable:
                _horizon(labels, reasons, horizon, True, hp, reason, None)
            else:
                reasons[f"lh{horizon}"] = "ambiguous_paused_horizon"
                if horizon == 15:
                    reasons["death"] = reasons["hp"] = "ambiguous_paused_horizon"
            next_horizon += 1
            if next_horizon == len(HORIZONS):
                break
        previous_tick, previous_raw, previous_unit = tick, raw, unit
    if failure:
        for key in TASKS:
            if reasons[key] == "end_of_capture":
                reasons[key] = failure
    return labels, reasons
