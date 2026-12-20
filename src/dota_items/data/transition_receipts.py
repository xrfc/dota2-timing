"""Post-observation packets only. Names and reception order do not identify an attack."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import pairwise

from dota_items.contracts.numeric import number
from dota_items.contracts.transition_player import START, STOP

GOLD = {13: "creep", 14: "neutral"}
RESOURCES = tuple(GOLD.values())
# Exhaustive, mutually exclusive first outcomes in count_window and _balance.
# Neither a damage packet nor the absence of one changes this partition.
WINDOW_REASONS = (
    "truncated",
    "entity_gap_or_change",
    "missing_counter",
    "counter_decreased",
    "gold_unconfirmed",
    "positive_packet_only",
    "increase_no_positive_packet",
    "amount_differs",
    "zero_no_positive_packet",
    "matched",
)
PAYMENT_ORDER = ("damage_first", "gold_first", "same_tick")
DIFFERENCE = ("counter_above_packets", "counter_below_packets")
WINDOW_COUNTS = (
    "windows",
    *WINDOW_REASONS,
    *DIFFERENCE,
    "same_entity",
    "damage_qualified",
    "joint",
    *PAYMENT_ORDER,
)


def window_breakdown(counts, scheduled, tail):
    """Check the whole grid, including ineligible starts, before publishing any ratios."""
    if (
        any(type(counts[k]) is not int or not 0 <= counts[k] <= scheduled for k in WINDOW_COUNTS)
        or counts["windows"] != scheduled
        or counts["truncated"] != tail
        or sum(counts[k] for k in WINDOW_REASONS) != scheduled
        or counts["same_entity"] != scheduled - tail - counts["entity_gap_or_change"]
        or sum(counts[k] for k in DIFFERENCE) != counts["amount_differs"]
        or sum(counts[k] for k in PAYMENT_ORDER) != counts["joint"]
        or not counts["joint"] <= counts["damage_qualified"] <= counts["same_entity"]
        or counts["joint"] > counts["matched"]
    ):
        raise ValueError("Unreconciled receipt windows")
    return dict(
        windows=scheduled,
        reasons={k: counts[k] for k in WINDOW_REASONS},
        difference={k: counts[k] for k in DIFFERENCE},
        same_entity=counts["same_entity"],
        qualified_damage=counts["damage_qualified"],
        joint=counts["joint"],
        first_reception={k: counts[k] for k in PAYMENT_ORDER},
    )


@dataclass(slots=True)
class Receipts:
    """One roster name, resource class and reception second. Never player input."""

    visible_positive: int = 0
    damage: list[tuple[int, str, str]] = field(default_factory=list)
    payments: list[tuple[int, int]] = field(default_factory=list)
    invalid_gold: bool = False


def _target(name, team):
    if not isinstance(name, str):
        return None
    if name.startswith("npc_dota_neutral_"):
        return "neutral"
    enemy = "badguys" if team == 2 else "goodguys"
    prefix = f"npc_dota_creep_{enemy}_"
    if name.startswith(prefix) and name[len(prefix) :].split("_")[0] in {
        "melee",
        "ranged",
        "flagbearer",
    }:
        return "creep"
    siege = f"npc_dota_{enemy}_siege"
    if name == siege or name.startswith(siege + "_"):
        return "creep"
    return None


def _qualification(event, team, kind):
    for actor, expected, hero in (
        ("attacker", team, True),
        ("target", 4 if kind == "neutral" else 5 - team, False),
    ):
        side = event.get(actor + "_team")
        if type(side) is not int or side != expected:
            return actor + "_team_unconfirmed"
        for flag, required in (("_is_hero", hero), ("_is_illusion", False)):
            key = actor + flag
            if event.get(key + "_present") is not True or type(event.get(key)) is not bool:
                return key + "_unknown"
            if event[key] is not required:
                return key + "_conflict"
    return "qualified"


def _damage(event, roster, boxes, counts):
    player = roster.get(event.get("attacker_name"))
    if player is None:
        counts["packets"]["damage_outside_roster"] += 1
        return
    team = player.observer_team
    kind = _target(event.get("target_name"), team)
    if kind is None:
        counts["packets"]["damage_other_or_unknown_target"] += 1
        return
    rows = counts[kind + "_damage"]
    rows["rows"] += 1
    visible = event.get("visible_radiant" if team == 2 else "visible_dire")
    if visible is not True:
        rows["hidden" if visible is False else "visibility_unknown"] += 1
        return
    if not number(event.get("value")) or event["value"] <= 0:
        rows["amount_not_positive_or_unknown"] += 1
        return
    box = boxes[player.player_slot, kind, event["t"]]
    box.visible_positive += 1
    rows["visible_positive"] += 1
    status = _qualification(event, team, kind)
    rows[status] += 1
    if status == "qualified":
        name = event.get("inflictor_name")
        source = "empty" if name == "" else "named" if isinstance(name, str) else "unknown"
        rows["inflictor_" + source] += 1
        box.damage.append((event["tick"], event["target_name"], source))


def _gold(event, roster, boxes, counts, unbound):
    reason = event.get("gold_reason")
    if type(reason) is not int or reason not in GOLD:
        counts["packets"]["gold_other_or_unknown_reason"] += 1
        return
    kind = GOLD[reason]
    rows = counts[kind + "_gold"]
    rows["rows"] += 1
    player = roster.get(event.get("target_name"))
    if player is None:
        rows["unbound_recipient"] += 1
        unbound.add((kind, event["t"]))
        return
    box = boxes[player.player_slot, kind, event["t"]]
    target_team = event.get("target_team")
    if (
        target_team is not None
        and (type(target_team) is not int or target_team not in (0, player.observer_team))
        or (
            event.get("target_is_illusion_present") is True
            and event.get("target_is_illusion") is True
        )
        or (event.get("target_is_hero_present") is True and event.get("target_is_hero") is False)
    ):
        rows["recipient_conflict"] += 1
        box.invalid_gold = True
        return
    value = event.get("value")
    if type(value) is not int or value < 0:
        rows["invalid_amount"] += 1
        box.invalid_gold = True
    elif value == 0:
        rows["zero"] += 1
    else:
        rows["positive"] += 1
        box.payments.append((event["tick"], value))


def group_receipts(events, players, post_game_tick):
    """Called after validating all native clock headers. Read only in-scope payloads."""
    roster = {player.npc_name: player for player, _ in players.values()}
    if len(roster) != len(players):
        raise ValueError("Ambiguous receipt roster")
    boxes, counts, unbound = defaultdict(Receipts), defaultdict(Counter), set()
    for event in events:
        if not START <= event["t"] < STOP or event["tick"] >= post_game_tick:
            continue
        if event["log_type"] == "DAMAGE":
            counts["packets"]["damage"] += 1
            counts["packets"]["damage_with_source_name"] += bool(event.get("damage_source_name"))
            counts["packets"]["damage_with_target_handle"] += event.get("target_handle") is not None
            _damage(event, roster, boxes, counts)
        elif event["log_type"] == "GOLD":
            counts["packets"]["gold"] += 1
            _gold(event, roster, boxes, counts, unbound)
    # An unassigned payment might belong to any recipient in this interval.
    for kind, second in unbound:
        for slot in players:
            boxes[slot, kind, second].invalid_gold = True
    return boxes, counts


def _balance(values, payments, invalid):
    if None in values:
        return "missing_counter", None
    if any(a > b for a, b in pairwise(values)):
        return "counter_decreased", None
    change = values[-1] - values[0]
    if invalid:
        return "gold_unconfirmed", change
    if not change:
        return ("positive_packet_only" if payments else "zero_no_positive_packet"), change
    if not payments:
        return "increase_no_positive_packet", change
    total = sum(value for _, value in payments)
    return ("matched" if total == change else "amount_differs"), change


def count_window(out, rows, receipts, kind, span) -> bool:
    """Count [t,t+h) with h+1 snapshots. Return whether all evidence coincided."""
    out["windows"] += 1
    actor = rows[0].actor
    names = rows[0].near[kind]
    out["contact"] += bool(names)
    if len(rows) < span + 1:
        out["truncated"] += 1
        return False
    if len(receipts) != span or len(rows) != span + 1:
        raise ValueError("Different frame and receipt windows")
    if any(
        row.actor.player != actor.player or row.actor.second != actor.second + offset
        for offset, row in enumerate(rows)
    ):
        raise ValueError("Different player or non-adjacent receipt observations")
    if actor.entity is None or any(row.actor.entity != actor.entity for row in rows):
        out["entity_gap_or_change"] += 1
        return False
    for (a, b), box in zip(pairwise(rows), receipts, strict=True):
        if a.actor.tick >= b.actor.tick or any(
            not a.actor.tick <= packet[0] < b.actor.tick for packet in (*box.damage, *box.payments)
        ):
            raise ValueError("Packet outside its native reception interval")
    out["same_entity"] += 1
    payments = [pay for box in receipts for pay in box.payments]
    damage = [hit for box in receipts for hit in box.damage]
    positive = any(box.visible_positive for box in receipts)
    status, delta = _balance(
        [row.counters[kind] for row in rows], payments, any(box.invalid_gold for box in receipts)
    )
    out[status] += 1
    out["counter_positive"] += bool(delta)
    out["unreconciled_increase"] += bool(delta) and status != "matched"
    if status == "amount_differs":
        higher = delta > sum(value for _, value in payments)
        out["counter_above_packets" if higher else "counter_below_packets"] += 1
    out["packet_positive"] += bool(payments)
    out["damage_visible_positive"] += positive
    out["damage_qualified"] += bool(damage)
    out["damage_and_increase"] += bool(damage and delta)
    if not names:
        return False
    out["contact_with_increase"] += bool(delta)
    out["contact_with_damage"] += bool(damage)
    out["contact_with_matched"] += status == "matched"
    out["contact_visible_damage_increase"] += bool(positive and delta)
    out["contact_visible_damage_matched"] += positive and status == "matched"
    out["contact_qualified_damage_increase"] += bool(damage and delta)
    if not damage or status != "matched":
        return False
    out["joint"] += 1
    first = min(hit[0] for hit in damage)
    paid = min(tick for tick, _ in payments)
    order = "damage_first" if first < paid else "gold_first" if paid < first else "same_tick"
    out[order] += 1
    matches = [hit for hit in damage if hit[1] in names]
    out["name_overlap"] += bool(matches)
    out["unknown_name_at_contact"] += None in names
    out["empty_inflictor"] += any(hit[2] == "empty" for hit in damage)
    empty_overlap = any(hit[2] == "empty" for hit in matches)
    out["overlap_empty_inflictor"] += empty_overlap
    out["multiple_candidates"] += any(names.count(hit[1]) > 1 for hit in matches)
    out["one_damage_one_payment"] += len(damage) == len(payments) == 1
    # Even the intersection does not supply target handles or an attack record.
    single = (
        len(damage) == len(payments) == sum(box.visible_positive for box in receipts) == 1
        and None not in names
        and names.count(damage[0][1]) == 1
        and empty_overlap
    )
    out["single_name_and_packets"] += single
    out["single_" + order] += single
    return True
