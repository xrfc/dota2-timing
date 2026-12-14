"""Anonymous evidence inventory on one registered, clock-aligned prefix.

Count observable changes and incomplete sources. Do not invent native attack
times, enemy knowledge, complete damage logs, waves or camp occupancy.
"""

from collections import Counter, defaultdict
from itertools import pairwise
from math import dist

from dota_items.contracts.decision_pilot import GAMES, PER_GAME
from dota_items.contracts.transition_player import SLOTS, START, STOP

from .decision_case import decision_at
from .decision_highlights import CUE_KINDS
from .decision_windows import motion_step
from .transition_player import observe, slot_counts
from .transition_receipts import RESOURCES, Receipts, count_window, group_receipts
from .transition_resources import observe_resources
from .whole_wave_review import ACCESS

# Missing *bindings* in this adapter. This is not a claim of absence in a replay.
MISSING = {
    "survival": ("occurrence_damage_or_death",),
    "costly_hit": ("per_creep_payment", "occurrence_damage"),
    "clear_and_catch": ("wave_identity", "per_neutral_attack_and_payment", "clear_witness"),
    "withdraw": ("verified_enemy_tower", "complete_harm_and_death_log"),
    "contest": ("same_target_attacks_and_damage",),
    "late_wave": ("wave_identity", "camp_visit_witness"),
    "tower": ("verified_enemy_tower", "last_seen_history"),
    "support": ("verified_enemy_tower", "observed_support_departure"),
    "no_replacement": ("wave_identity", "complete_occurrence_gold_log"),
    "low_creep": ("complete_occurrence_gold_log",),
    "changed": ("wave_identity", "camp_contact_history"),
    "movement": ("wave_or_visit_identity",),
}
PROBES = ("low_lane_counter", "observed_death_transition", "camp_entry")
FEATURES = (
    "selected_entity",
    "located",
    "observed_life",
    "unit_channel",
    "visible_enemy",
    "near_enemy_creep",
    "near_neutral",
    "camp_geometry",
    "continuous_6s",
    "continuous_8s",
    "continuous_20s",
    "continuous_30s",
    *(
        f"{kind}_{suffix}_6s"
        for kind in RESOURCES
        for suffix in ("counter_reconciled", "qualified_damage_packet", "positive_matched", "joint")
    ),
)


def _observations(players, frames, points):
    """Read each buffer before advancing the iterator. No outcome log is in scope."""
    last_hits = {}
    for frame in frames:
        if frame["t"] < START:
            continue
        if frame["status"] == "observed":
            heroes = frame.get("heroes")
            if type(heroes) is not list or any(
                type(h) is not dict
                or type(h.get("player_slot")) is not int
                or h["player_slot"] not in players
                for h in heroes
            ):
                raise ValueError("Unregistered player in the pilot frame")
        for slot, (player, index) in players.items():
            sample = observe(player, frame, resource_index=index)
            if sample.last_hits is not None:
                if sample.last_hits < last_hits.get(slot, 0):
                    raise ValueError("Decreasing cumulative pilot last hits")
                last_hits[slot] = sample.last_hits
            point = decision_at(sample, frame, resource_index=index)
            if point.wave:
                raise ValueError("No registered wave assignment in this source")
            points[slot][sample.second] = point
        yield frame


def _ledger(rows, boxes, slot, i, kind, span):
    receipts = [boxes.get((slot, kind, r.actor.second), Receipts()) for r in rows[i : i + span]]
    out = Counter()
    count_window(out, rows[i : i + span + 1], receipts, kind, span)
    return out


def _measure_slot(counts, rows, points, boxes):
    slot = rows[0].actor.player.player_slot
    if slot not in SLOTS or len(rows) != STOP - START:
        raise ValueError("Incomplete pilot timeline")
    samples = tuple(row.actor for row in rows)
    counts["statuses"].update(slot_counts(samples)["statuses"])
    steps = [motion_step(a, b)[0] for a, b in pairwise(samples)]
    counts["edges"].update(steps)
    evidence = counts["features"]
    previous_flag = {}

    def probe(name, ready, subject=None):
        counts["ready"][name] += int(ready)
        if subject is not None:
            if not ready:
                raise ValueError("Cannot trigger a question without its evidence")
            counts["flags"][name] += 1
            # One contiguous run per player, actor generation and target.
            # Changes and missing evidence break the run even one second later.
            if previous_flag.get(name) != (i - 1, actor.entity, subject):
                counts["episodes"][name] += 1
            previous_flag[name] = (i, actor.entity, subject)

    for i, row in enumerate(rows):
        actor = row.actor
        point = points.get(actor.second)
        if point is not None:
            if (point.actor.player, point.actor.entity, point.actor.position, point.actor.tick) != (
                actor.player,
                actor.entity,
                actor.position,
                actor.tick,
            ):
                raise ValueError("Mismatched observation projections")
        elif actor.status != "missing_frame":
            raise ValueError("Missing projected pilot observation")
        evidence["selected_entity"] += actor.entity is not None
        evidence["located"] += actor.position is not None
        evidence["observed_life"] += actor.health is not None or actor.status in ("dead", "dying")
        evidence["unit_channel"] += bool(point and point.unit_feed)
        evidence["visible_enemy"] += bool(
            point
            and any(
                u.target.kind == "hero" and u.target.team != actor.player.observer_team
                for u in point.units
            )
        )
        evidence["near_enemy_creep"] += bool(row.near["creep"])
        evidence["near_neutral"] += bool(row.near["neutral"])
        evidence["camp_geometry"] += row.in_area is not None
        continuous = {}
        for span in (6, 8, 20, 30):
            continuous[span] = i + span < len(rows) and all(
                k == "continuous" for k in steps[i : i + span]
            )
            evidence[f"continuous_{span}s"] += continuous[span]
        for kind in RESOURCES:
            c = _ledger(rows, boxes, slot, i, kind, 6)
            evidence[kind + "_counter_reconciled_6s"] += c["matched"] + c["zero_no_positive_packet"]
            evidence[kind + "_positive_matched_6s"] += c["matched"]
            evidence[kind + "_qualified_damage_packet_6s"] += c["damage_qualified"]
            evidence[kind + "_joint_6s"] += c["joint"]

        after = rows[i + 1] if i + 1 < len(rows) else None
        life = bool(
            after
            and actor.health is not None
            and actor.entity == after.actor.entity
            and (after.actor.health is not None or after.actor.status in ("dead", "dying"))
        )
        probe(
            "observed_death_transition",
            life,
            "life" if life and after.actor.status in ("dead", "dying") else None,
        )
        area = bool(after and steps[i] == "continuous" and None not in (row.in_area, after.in_area))
        probe("camp_entry", area, "entry" if area and not row.in_area and after.in_area else None)

        focus = next((u for u in point.units if u.target == point.focus), None) if point else None
        lane = _ledger(rows, boxes, slot, i, "creep", 8)
        ready = bool(
            continuous[8]
            and focus
            and dist(focus.position, actor.position) <= ACCESS
            and actor.second + 8 in points
            and all(
                t in points and points[t].actor.last_hits is not None
                for t in range(actor.second, actor.second + 9)
            )
            and (lane["matched"] or lane["zero_no_positive_packet"])
        )
        probe(
            "low_lane_counter",
            ready,
            focus.target.entity
            if ready
            and focus.health <= 100
            and point.actor.last_hits == points[actor.second + 8].actor.last_hits
            and lane["zero_no_positive_packet"]
            else None,
        )


def measure(players, frames, events, post_game_tick):
    if players.keys() != SLOTS or any(p.player_slot != slot for slot, (p, _) in players.items()):
        raise ValueError("Expected all ten pilot observers")
    points = defaultdict(dict)
    projected = tuple(observe_resources(players, _observations(players, frames, points)))
    boxes, _ = group_receipts(events, players, post_game_tick)
    counts = defaultdict(Counter)
    for rows in projected:
        slot = rows[0].actor.player.player_slot
        _measure_slot(counts, rows, points[slot], boxes)
    if sum(counts["statuses"].values()) != PER_GAME:
        raise ValueError("Lost scheduled observations")
    return counts


def _fraction(n, d):
    if not 0 <= n <= d:
        raise ValueError("Evidence counts outside the scheduled grid")
    return dict(n=n, d=d, rate=n / d if d else None)


def summarize(games):
    if len(games) not in (0, GAMES):
        raise ValueError("Partial rehearsal reports are not supported")
    totals = defaultdict(Counter)
    for game in games:
        if (
            sum(game["statuses"].values()) != PER_GAME
            or sum(game["edges"].values()) != PER_GAME - len(SLOTS)
            or any(
                not 0 <= game["episodes"][k] <= game["flags"][k] <= game["ready"][k] <= PER_GAME
                for k in PROBES
            )
        ):
            raise ValueError("Unreconciled match counts")
        for key, counts in game.items():
            totals[key].update(counts)
    n = len(games) * PER_GAME
    if (
        sum(totals["statuses"].values()) != n
        or sum(totals["edges"].values()) != n - len(SLOTS) * len(games)
        or MISSING.keys() != set(CUE_KINDS)
    ):
        raise ValueError("Inconsistent pilot inventory")
    return dict(
        scheduled=n,
        statuses=dict(totals["statuses"]),
        edges=dict(totals["edges"]),
        truncated_by_boundary={
            str(span): span * len(SLOTS) * len(games) for span in (6, 8, 20, 30)
        },
        coverage={k: _fraction(totals["features"][k], n) for k in FEATURES},
        # A weaker question is never counted as support for a full practice rule.
        full_rules={
            k: dict(assessable=_fraction(0, n), needs=MISSING[k], triggered=None) for k in CUE_KINDS
        },
        questions={
            k: dict(
                assessable=_fraction(totals["ready"][k], n),
                raw=_fraction(totals["flags"][k], totals["ready"][k]),
                independent=totals["episodes"][k],
            )
            for k in PROBES
        },
        matches=[
            dict(
                ordinal=i,
                scheduled=PER_GAME,
                raw=sum(game["flags"].values()),
                independent=sum(game["episodes"].values()),
                by_question={k: game["episodes"][k] for k in PROBES},
                teaching_value=None,
            )
            for i, game in enumerate(games, 1)
        ],
    )
