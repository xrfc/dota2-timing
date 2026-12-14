"""Anonymous development-only resource coverage on top of the existing slot audit."""

from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path

from dota_items.contracts.transition_player import SLOTS, START, STOP
from dota_items.data.review_camp_distance import NATIVE_CENTRES_SHA256
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.data.transition_player import merge_counts, slot_counts
from dota_items.data.transition_receipts import RESOURCES, group_receipts
from dota_items.data.transition_resources import SIDES, SPAN, measure_slot, observe_resources
from dota_items.data.whole_wave_review import ACCESS
from dota_items.storage import digest, inside, json_bytes

from .carry_public_metrics import PINS
from .transition_coverage import aligned_frames, development_bindings, transition_clock
from .transition_player import (
    bound_players,
    player_report,
    registered_window,
    verify_player_slots,
)
from .whole_wave_inputs import ROOT

SCHEMA = "carry-transition-resources/1"
PLAYERS = "carry-transition-players-001"
REPORT = "carry-transition-resources-001"
REPORT_SHA256 = "5ef3e9ff3116d6603f7c336b9991b40d7428b0f59da7f8cee3a46006a4b0853f"
SOURCE_KEYS = (
    "observation_schema",
    "development_only",
    "source_sha256",
    "protocol_sha256",
    "patch",
    "build",
    "start",
    "stop_exclusive",
    "matches",
    "real_fits",
    "role_inference",
)


def _support(groups, unit):
    """Count distinct match-slots and matches with each signal before pooling."""
    for key, c in groups.items():
        if key.endswith(("1s", "6s")):
            for metric in ("windows", "contact", "damage_qualified", "counter_positive", "joint"):
                c[unit + "_with_" + metric] += bool(c[metric])
            if key.endswith("_1s"):
                c[unit + "_with_unreconciled_increase"] += bool(c["unreconciled_increase"])


def measure(capture, manifest, hero_registry, frames):
    """Run one authenticated source or in-memory synthetic fixture. Return only counters."""
    # Claims about absent attack records only apply to this inventory.
    if capture.get("schema") != "review-study-capture/3":
        raise ValueError("Expected the original development capture inventory")
    players = bound_players(capture, manifest, hero_registry, SLOTS)
    selected = transition_clock(capture, manifest, verify_events=True)
    # Clock validation above checks headers. Finish all ten observer projections before
    # consuming any outcome payload. Leaving this as a generator inverts that order.
    projected = tuple(
        observe_resources(players, aligned_frames(frames, selected, stop_exclusive=STOP))
    )
    boxes, packets = group_receipts(
        capture["events"], players, capture["parser_evidence"]["post_game_tick"]
    )
    grid, sides, minutes = defaultdict(list), defaultdict(list), defaultdict(list)
    for rows in projected:
        side = SIDES[rows[0].actor.player.observer_team]
        grid[side].append(slot_counts(tuple(s.actor for s in rows)))
        observed = measure_slot(rows, boxes)
        for minute, counts in observed.items():
            minutes[minute].append(counts)
        totals = merge_counts(observed.values())
        _support(totals, "slots")
        sides[side].append(totals)
    sides = {side: merge_counts(parts) for side, parts in sides.items()}
    overall = merge_counts(sides.values())
    _support(overall, "matches")
    return (
        {side: merge_counts(parts) for side, parts in grid.items()},
        overall,
        sides,
        {m: merge_counts(parts) for m, parts in minutes.items()},
        dict(packets),
    )


def _measure(binding):
    with registered_window(binding) as inputs:
        return measure(*inputs)


def _breakdown(groups):
    """Keep additive counts only. A match can contribute to many minutes and both sides."""
    return {
        key: {
            metric: v[metric]
            for metric in (
                "windows",
                "contact",
                "truncated",
                "same_entity",
                "damage_qualified",
                "counter_positive",
                "matched",
                "contact_qualified_damage_increase",
                "joint",
            )
        }
        for key, v in groups.items()
        if key.endswith(("1s", "6s"))
    }


def audit_resources(workers=1):
    """Use the original verified sources and cross-check every old anonymous player count."""
    sources = development_bindings(workers)
    grids, games, packets = [], [], []
    sides, minutes = defaultdict(list), defaultdict(list)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for grid, groups, teams, times, events in pool.map(_measure, sources):
            grids.append(grid)
            games.append(groups)
            packets.append(events)
            for side, counts in teams.items():
                sides[side].append(counts)
            for minute, counts in times.items():
                minutes[minute].append(counts)
    old = player_report(grids)
    checked = verify_player_slots(old)
    if checked["sha256"] != PINS[PLAYERS]:
        raise ValueError("Anonymous player source differs from the fixed receipt")
    result = {
        **{field: old[field] for field in SOURCE_KEYS},
        "schema": SCHEMA,
        "player_audit_sha256": checked["sha256"],
        "camp_centres_sha256": NATIVE_CENTRES_SHA256,
        "radius_world_units": ACCESS,
        "follow_up_seconds": SPAN,
        "attack_command_or_release": "not_recorded",
        "damage_entity_handles": "not_recorded",
        "damage_source_name": "not_recorded",
        "all": merge_counts(games),
        "event_rows": merge_counts(packets),
        "by_side": {side: _breakdown(merge_counts(counts)) for side, counts in sides.items()},
        "by_start_minute": {m: _breakdown(merge_counts(counts)) for m, counts in minutes.items()},
    }
    check_counts(result)
    return result


def check_counts(result):
    """Do not publish if windows, classes or breakdowns silently lost a denominator."""
    groups = defaultdict(Counter, {k: Counter(v) for k, v in result["all"].items()})
    slots = result["matches"] * len(SLOTS)
    seconds = slots * (STOP - START)
    if set(result["by_side"]) != set(SIDES.values()) or set(result["by_start_minute"]) != {
        str(t // 60) for t in range(START, STOP, 60)
    }:
        raise ValueError("Incomplete anonymous breakdown")
    _check_areas(groups, seconds)
    _check_resources(groups, seconds, slots)
    _check_packets(result["event_rows"])
    _check_windows(result, groups)


def _check_areas(groups, seconds):
    camp, entry = groups["camp"], groups["camp_follow_up"]
    if (
        camp["seconds"] != seconds
        or camp["entered"] != groups["camp_entry_6s"]["windows"]
        or camp["entered"]
        != sum(
            camp[key]
            for key in (
                "entry_both",
                "entry_same_circle_only",
                "entry_near_only",
                "entry_neither_confirmed",
                "entry_missing_channel",
            )
        )
        or camp["entry_with_visible_neutral"] != camp["entry_both"] + camp["entry_same_circle_only"]
        or groups["camp_entry_6s"]["contact"] != camp["entry_both"] + camp["entry_near_only"]
    ):
        raise ValueError("Camp denominators disagree")
    if not (
        entry["entries"] == camp["entered"]
        and entry["at_entry"] + entry["later"] == groups["camp_first_contact_6s"]["windows"]
        and entry["at_entry_joint"] == groups["camp_entry_6s"]["joint"]
        and entry["at_entry_joint"] + entry["later_joint"]
        == groups["camp_first_contact_6s"]["joint"]
        and entry["entries"]
        == sum(
            entry[k]
            for k in (
                "truncated",
                "interrupted",
                "at_entry",
                "later",
                "no_confirmed_contact",
            )
        )
        and entry["truncated"] == groups["camp_entry_6s"]["truncated"]
    ):
        raise ValueError("Camp entry follow-up totals differ")


def income_coverage(counts):
    """Partition observed increases. A missing signal cannot establish no contact or no hit."""
    c = Counter(counts)
    joint = c["joint"]
    both = c["contact_qualified_damage_increase"]
    nearby = c["contact_with_increase"]
    reconciled = c["contact_with_matched"]
    groups = {}
    for key, increases, matched in (
        ("contact_and_damage", both, joint),
        ("contact_damage_unconfirmed", nearby - both, reconciled - joint),
        ("contact_unconfirmed", c["counter_positive"] - nearby, c["matched"] - reconciled),
    ):
        if not 0 <= matched <= increases:
            raise ValueError("Impossible breakdown of income evidence")
        groups[key] = dict(increases=increases, matched=matched, unresolved=increases - matched)
    if sum(row["unresolved"] for row in groups.values()) != c["unreconciled_increase"]:
        raise ValueError("Income gaps do not add up")
    return groups


def _check_resources(groups, seconds, slots):
    for kind in RESOURCES:
        contact = groups[kind + "_contact"]
        pair = groups[kind + "_1s"]
        income_coverage(pair)
        if not (
            seconds
            == contact["seconds"]
            == sum(
                contact[k]
                for k in (
                    "unlocated",
                    "missing_channel",
                    "near",
                    "no_confirmed_contact",
                )
            )
            and contact["tail"] == slots
            and pair["windows"] == seconds - slots
            and pair["contact"] + contact["tail_contact"] == contact["near"]
            and groups[kind + "_near_6s"]["windows"] == contact["near"]
            and groups[kind + "_appeared_6s"]["windows"] == contact["appeared"]
        ):
            raise ValueError("Resource denominators disagree")


def _check_packets(packets):
    receipts = Counter(packets.get("packets", {}))
    for event, rest in (
        ("damage", ("damage_outside_roster", "damage_other_or_unknown_target")),
        ("gold", ("gold_other_or_unknown_reason",)),
    ):
        total = sum(receipts[r] for r in rest) + sum(
            packets.get(kind + "_" + event, {}).get("rows", 0) for kind in RESOURCES
        )
        if receipts[event] != total:
            raise ValueError("Packet totals differ")
    if receipts["damage_with_source_name"] or receipts["damage_with_target_handle"]:
        raise ValueError("Different damage source fields")
    for kind in RESOURCES:
        damage = Counter(packets.get(kind + "_damage", {}))
        gold = Counter(packets.get(kind + "_gold", {}))
        if not (
            damage["rows"]
            == damage["hidden"]
            + damage["visibility_unknown"]
            + damage["amount_not_positive_or_unknown"]
            + damage["visible_positive"]
            and damage["qualified"]
            == sum(v for k, v in damage.items() if k.startswith("inflictor_"))
            and damage["visible_positive"]
            == damage["qualified"]
            + sum(v for k, v in damage.items() if k.startswith(("attacker_", "target_")))
            and gold["rows"]
            == sum(
                gold[k]
                for k in (
                    "unbound_recipient",
                    "recipient_conflict",
                    "invalid_amount",
                    "zero",
                    "positive",
                )
            )
        ):
            raise ValueError("Receipt eligibility totals differ")


def _check_increase_cells(counts):
    """Contact × qualified damage in all windows and in the positive-counter subset."""

    def cells(total, nearby, damage, both):
        return both, nearby - both, damage - both, total - nearby - damage + both

    # Unconfirmed includes unknown or truncated evidence. Never infer no hit.
    windows = cells(
        counts["windows"],
        counts["contact"],
        counts["damage_qualified"],
        counts["contact_with_damage"],
    )
    increases = cells(
        counts["counter_positive"],
        counts["contact_with_increase"],
        counts["damage_and_increase"],
        counts["contact_qualified_damage_increase"],
    )
    if any(not 0 <= count <= parent for count, parent in zip(increases, windows, strict=True)):
        raise ValueError("Impossible contact and damage intersection for income increases")


def _check_windows(result, groups):
    for name, counts in _breakdown(groups).items():
        c = groups[name]
        _check_increase_cells(c)
        if not (
            0 <= c["matches_with_joint"] <= result["matches"]
            and c["matches_with_joint"] <= c["slots_with_joint"] <= c["joint"]
            and c["slots_with_joint"] <= result["matches"] * len(SLOTS)
            and c["windows"] == c["same_entity"] + c["entity_gap_or_change"] + c["truncated"]
            and c["same_entity"]
            == sum(
                c[k]
                for k in (
                    "counter_decreased",
                    "missing_counter",
                    "gold_unconfirmed",
                    "positive_packet_only",
                    "zero_no_positive_packet",
                    "increase_no_positive_packet",
                    "amount_differs",
                    "matched",
                )
            )
            and c["joint"] == c["same_tick"] + c["damage_first"] + c["gold_first"]
            and c["joint"]
            <= c["contact_qualified_damage_increase"]
            <= c["contact_with_damage"]
            <= c["contact"]
            and c["joint"] <= c["contact_with_matched"] <= c["matched"] <= c["counter_positive"]
            and c["multiple_candidates"] <= c["name_overlap"] <= c["joint"]
            and c["amount_differs"] == c["counter_above_packets"] + c["counter_below_packets"]
            and c["counter_positive"] == c["matched"] + c["unreconciled_increase"]
            and c["single_name_and_packets"] <= c["one_damage_one_payment"]
            and c["single_name_and_packets"] <= c["overlap_empty_inflictor"]
            and c["single_name_and_packets"]
            == c["single_damage_first"] + c["single_same_tick"] + c["single_gold_first"]
        ):
            raise ValueError("Inconsistent receipt and contact counts")
        for key in ("by_side", "by_start_minute"):
            if any(
                sum(group.get(name, {}).get(k, 0) for group in result[key].values()) != value
                for k, value in counts.items()
            ):
                raise ValueError("Resource breakdown disagrees with total")


def _published(name, expected):
    path = inside(ROOT, "docs/acceptance/" + name + ".json")
    if not path.is_file():
        raise ValueError("Missing public transition summary")
    raw = read_source_bytes(path)
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Different public transition digest")
    return raw


def public_resources(script):
    """Only two pinned, anonymous reports. No preparation, events or model reads."""
    entry = inside(ROOT, "scripts/verify_carry_public.py")
    if Path(script).absolute() != entry or not entry.is_file():
        raise ValueError("Expected the public reader from this same checkout")
    old = parse_source_json(_published(PLAYERS, PINS[PLAYERS]))
    result = parse_source_json(_published(REPORT, REPORT_SHA256))
    check_counts(result)
    all_groups = result["all"]
    if not (
        result["schema"] == SCHEMA
        and result["player_audit_sha256"] == PINS[PLAYERS]
        and result["camp_centres_sha256"] == NATIVE_CENTRES_SHA256
        and result["radius_world_units"] == ACCESS == 650
        and result["follow_up_seconds"] == SPAN == 6
        and all(result[k] == old[k] for k in SOURCE_KEYS)
        and all_groups["camp"]["seconds"] == old["all"]["player_seconds"]
        and all_groups["camp"]["continuous"] + all_groups["camp"]["jump"]
        == old["all"]["adjacent_pairs"]["continuous"]
        and all(
            all_groups[k + "_1s"]["windows"] == old["all"]["adjacent_player_seconds"]
            for k in RESOURCES
        )
    ):
        raise ValueError("Different resource and player evidence")
    return {
        "scope": "原 140 场开发组 10:00–14:59，全部槽位。只核对两份匿名汇总。",
        "sha256": REPORT_SHA256,
        "player_audit_sha256": PINS[PLAYERS],
        "player_seconds": old["all"]["player_seconds"],
        "adjacent_intervals": old["all"]["adjacent_player_seconds"],
        "one_second": {k: all_groups[k + "_1s"] for k in RESOURCES},
        "income_coverage": {k: income_coverage(all_groups[k + "_1s"]) for k in RESOURCES},
        "camp_follow_up": all_groups["camp_follow_up"],
        "joint": "同一槽位同类同区间，起点附近可见、伤害合格、分类金币增加且金额对上。",
        "limits": "creep 金币含敌方召唤物。伤害回执无法证明普攻出手、具体目标或一刀的收益归属。",
        "real_fits": result["real_fits"],
    }


def verify_resources(result):
    if json_bytes(result) != _published(REPORT, REPORT_SHA256):
        raise ValueError("Different anonymous resource summary")
    return {
        "sha256": digest(result),
        "matches": result["matches"],
        "player_seconds": result["all"]["camp"]["seconds"],
        "real_fits": result["real_fits"],
    }
