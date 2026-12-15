"""Anonymous evidence inventory on one registered, clock-aligned prefix.

Count observable changes and incomplete sources. Do not invent native attack
times, enemy knowledge, complete damage logs, waves or camp occupancy.
"""

from collections import Counter, defaultdict
from itertools import pairwise
from math import dist

from dota_items.contracts.decision_pilot import GAMES, PER_GAME
from dota_items.contracts.transition_player import SLOTS, START, STOP, UNLOCATED, UNOBSERVED

from . import decision_requirements as requirements
from .decision_case import decision_at
from .decision_highlights import CUE_KINDS
from .decision_pilot_projection import restricted_frames, restricted_receipts
from .decision_windows import motion_step
from .transition_player import observe, slot_counts
from .transition_receipts import (
    RESOURCES,
    WINDOW_COUNTS,
    Receipts,
    count_window,
    group_receipts,
    window_breakdown,
)
from .transition_resources import observe_resources
from .whole_wave_review import ACCESS

# Display-only compatibility labels for the archived v1 report.
V1_NEEDS = {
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
LEDGERS = {"creep_6s": 6, "neutral_6s": 6, "creep_8s": 8}
SOURCE_ROWS = ("qualified_damage", "positive_payments")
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
    """Exhaust the integrity-checked iterator before observing the restricted copy."""
    last_hits = {}
    for frame in tuple(restricted_frames(players, frames)):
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


def _count_sources(counts, key, box):
    counts[key + "_qualified_damage"] += len(box.damage)
    counts[key + "_positive_payments"] += len(box.payments)


def _ledger(counts, rows, boxes, slot, i, kind, span, included):
    seconds = [r.actor.second for r in rows[i : i + span]]
    receipts = [boxes.get((slot, kind, t), Receipts()) for t in seconds]
    out = Counter()
    count_window(out, rows[i : i + span + 1], receipts, kind, span)
    ledger = f"{kind}_{span}s"
    totals = counts[ledger]
    for key in WINDOW_COUNTS:
        totals[key] += out[key]
    if out["joint"]:
        # A joint window includes all its receipt buckets in full. Count each
        # bucket once per slot and ledger, keeping even identical same-tick rows.
        for second, box in zip(seconds, receipts, strict=True):
            if second not in included[ledger]:
                included[ledger].add(second)
                _count_sources(counts["sources"], ledger, box)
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
    included = defaultdict(set)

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
        available = dict(
            selected_entity=actor.entity is not None,
            located=actor.position is not None,
            observed_life=actor.health is not None or actor.status in ("dead", "dying"),
            unit_channel=bool(point and point.unit_feed),
            camp_geometry=row.in_area is not None,
        )
        for name, present in available.items():
            evidence[name] += present
        evidence["visible_enemy"] += bool(
            point
            and any(
                u.target.kind == "hero" and u.target.team != actor.player.observer_team
                for u in point.units
            )
        )
        evidence["near_enemy_creep"] += bool(row.near["creep"])
        evidence["near_neutral"] += bool(row.near["neutral"])
        continuous = {}
        for span in (6, 8, 20, 30):
            continuous[span] = i + span < len(rows) and all(
                k == "continuous" for k in steps[i : i + span]
            )
            evidence[f"continuous_{span}s"] += continuous[span]
            if span != 30:
                available[f"continuous_{span}s"] = continuous[span]
        for kind in RESOURCES:
            c = _ledger(counts, rows, boxes, slot, i, kind, 6, included)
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
        lane = _ledger(counts, rows, boxes, slot, i, "creep", 8, included)
        available["focus"] = focus is not None
        available["adjacent"] = bool(after and steps[i] == "continuous")
        available["last_hits_8s"] = continuous[8] and all(
            points[t].actor.last_hits is not None for t in range(actor.second, actor.second + 9)
        )
        requirements.record(counts, available)
        ready = bool(
            available["last_hits_8s"]
            and focus
            and dist(focus.position, actor.position) <= ACCESS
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


def measure(players, frames, events, post_game_tick, *, check=None):
    if (
        players.keys() != SLOTS
        or any(type(slot) is not int or p.player_slot != slot for slot, (p, _) in players.items())
        or len({(p.match_id, p.source_identity) for p, _ in players.values()}) != 1
        or any(type(index) is not int or not 0 <= index < 30 for _, index in players.values())
        or len({index for _, index in players.values()}) != len(SLOTS)
    ):
        raise ValueError("Expected all ten pilot observers")
    points = defaultdict(dict)
    projected = tuple(observe_resources(players, _observations(players, frames, points)))
    receipts = restricted_receipts(players, events, post_game_tick)
    boxes, packets = group_receipts(receipts, players, post_game_tick)
    counts = {key: Counter() for key in SECTIONS}
    counts["sources"].update(dict.fromkeys(SECTIONS["sources"], 0))
    for (_, kind, _), box in boxes.items():
        _count_sources(counts["sources"], kind, box)
    for kind in RESOURCES:
        if (
            counts["sources"][kind + "_qualified_damage"] != packets[kind + "_damage"]["qualified"]
            or counts["sources"][kind + "_positive_payments"] != packets[kind + "_gold"]["positive"]
        ):
            raise ValueError("Receipt buckets differ from the classified packets")
    for key in ("flags", "ready", "episodes"):
        counts[key].update(dict.fromkeys(PROBES, 0))
    counts["bindings"].update(dict.fromkeys(requirements.BOUND, 0))
    for rows in projected:
        if check:
            check()
        slot = rows[0].actor.player.player_slot
        _measure_slot(counts, rows, points[slot], boxes)
    if sum(counts["statuses"].values()) != PER_GAME:
        raise ValueError("Lost scheduled observations")
    return counts


SECTIONS = {
    "combinations": None,  # internal histogram, verified separately and never published
    "sources": {f"{k}_{suffix}" for k in (*RESOURCES, *LEDGERS) for suffix in SOURCE_ROWS},
    "statuses": UNOBSERVED | UNLOCATED | {"located"},
    "edges": {"continuous", "entity_changed", "jump", "gap"},
    "features": set(FEATURES),
    "bindings": set(requirements.BOUND),
    "partial": set(CUE_KINDS),
    "assessable": set(CUE_KINDS),
    **{k: set(PROBES) for k in ("ready", "flags", "episodes")},
    **{k: set(WINDOW_COUNTS) for k in LEDGERS},
}


def _fraction(n, d):
    if type(n) is not int or type(d) is not int or not 0 <= n <= d:
        raise ValueError("Evidence counts outside the scheduled grid")
    return dict(n=n, d=d, rate=n / d if d else None)


def _check_game(game):
    if set(game) != SECTIONS.keys():
        raise ValueError("Incomplete inventory sections")
    for name, fields in SECTIONS.items():
        rows = game[name]
        if (
            type(rows) is not Counter
            or (fields is not None and not rows.keys() <= fields)
            or (fields is not None and name not in ("statuses", "edges") and rows.keys() != fields)
            or any(
                type(v) is not int or v < 0 or (name != "sources" and v > PER_GAME)
                for v in rows.values()
            )
        ):
            raise ValueError("Invalid anonymous inventory counters")
    requirements.verify(game, PER_GAME)
    for ledger, span in LEDGERS.items():
        resource = ledger.split("_")[0]
        joint = game[ledger]["joint"]
        for suffix, metric in zip(SOURCE_ROWS, ("damage_qualified", "matched"), strict=True):
            available = game["sources"][resource + "_" + suffix]
            participating = game["sources"][ledger + "_" + suffix]
            if (
                participating > available
                or bool(participating) != bool(joint)
                or joint > participating * span
                or game[ledger][metric] > available * span
            ):
                raise ValueError("Unreconciled source and window counts")
    status, edges, features, bound = (
        game["statuses"],
        game["edges"],
        game["features"],
        game["bindings"],
    )
    if (
        sum(status.values()) != PER_GAME
        or sum(edges.values()) != PER_GAME - len(SLOTS)
        or features["located"] != status["located"]
        or features["selected_entity"] != PER_GAME - sum(status[k] for k in UNOBSERVED)
        or features["observed_life"]
        != sum(status[k] for k in ("located", "position_unknown", "dying", "dead"))
        or bound["adjacent"] != edges["continuous"]
        or any(bound[k] != features[k] for k in features.keys() & bound.keys())
        or not features["continuous_30s"]
        <= features["continuous_20s"]
        <= features["continuous_8s"]
        <= features["continuous_6s"]
        <= bound["adjacent"]
        or any(features[f"continuous_{h}s"] > PER_GAME - h * len(SLOTS) for h in (6, 8, 20, 30))
        or any(not game["episodes"][k] <= game["flags"][k] <= game["ready"][k] for k in PROBES)
        or any(bool(game["flags"][k]) != bool(game["episodes"][k]) for k in PROBES)
        or game["ready"]["low_lane_counter"] > min(bound["last_hits_8s"], bound["focus"])
        or game["ready"]["camp_entry"] > min(bound["camp_geometry"], bound["adjacent"])
        or game["ready"]["observed_death_transition"] > PER_GAME - len(SLOTS)
        or any(
            not game["assessable"][k] <= game["partial"][k] <= features["located"]
            for k in CUE_KINDS
        )
    ):
        raise ValueError("Unreconciled match counts")
    for kind in RESOURCES:
        receipts = game[kind + "_6s"]
        if (
            features[kind + "_counter_reconciled_6s"]
            != receipts["matched"] + receipts["zero_no_positive_packet"]
            or features[kind + "_positive_matched_6s"] != receipts["matched"]
            or features[kind + "_qualified_damage_packet_6s"] != receipts["damage_qualified"]
            or features[kind + "_joint_6s"] != receipts["joint"]
        ):
            raise ValueError("Receipt coverage differs from the window ledger")


def _summary(rows, games, details):
    n = PER_GAME * games
    tails = {str(h): h * len(SLOTS) * games for h in (6, 8, 20, 30)}
    ledgers = {k: window_breakdown(rows[k], n, tails[str(span)]) for k, span in LEDGERS.items()}
    full = {}
    for k in CUE_KINDS:
        ready, partial = rows["assessable"][k], rows["partial"][k]
        entry = dict(assessable=_fraction(ready, n), triggered=None)
        if details:
            entry.update(
                partial_basis=_fraction(partial, n),
                missing_in_window=n - partial,
                blocked_by_source=partial - ready,
            )
        else:
            entry["needs"] = V1_NEEDS[k]
        full[k] = entry
    result = dict(
        scheduled=n,
        statuses=dict(rows["statuses"]),
        edges=dict(rows["edges"]),
        truncated_by_boundary=tails,
        coverage={k: _fraction(rows["features"][k], n) for k in FEATURES},
        full_rules=full,
        questions={
            k: dict(
                assessable=_fraction(rows["ready"][k], n),
                raw=_fraction(rows["flags"][k], rows["ready"][k]),
                independent=rows["episodes"][k],
            )
            for k in PROBES
        },
    )
    if details:
        result.update(
            adjacent_pairs=n - len(SLOTS) * games,
            receipts=ledgers,
            bound_channels={
                k: dict(
                    present=_fraction(rows["bindings"][k], n),
                    missing_in_window=n - rows["bindings"][k],
                )
                for k in requirements.BOUND
            },
        )
    return result


def summarize(games, *, details=False):
    """Validate each game independently before aggregating. No cancellation across games."""
    if len(games) not in (0, GAMES) or type(details) is not bool:
        raise ValueError("Partial rehearsal reports are not supported")
    matrix = requirements.matrix()
    totals = {k: Counter() for k in SECTIONS}
    matches = []
    for i, game in enumerate(games, 1):
        _check_game(game)
        checked = _summary(game, 1, details)
        match = dict(
            ordinal=i,
            scheduled=PER_GAME,
            raw=sum(game["flags"].values()),
            independent=sum(game["episodes"].values()),
            by_question={k: game["episodes"][k] for k in PROBES},
            teaching_value=None,
        )
        if details:
            match.update(checked)
        matches.append(match)
        for key, counts in game.items():
            totals[key].update(counts)
    report = _summary(totals, len(games), details)
    if details:
        report["evidence_matrix"] = matrix
    return dict(**report, matches=matches)


def summarize_evidence(games):
    """A narrow view for the evidence audit. Keep both published reports unchanged."""
    summary = summarize(games, details=True)

    def section(row, counts):
        def sources(key):
            return {suffix: counts[key + "_" + suffix] for suffix in SOURCE_ROWS}

        result = {k: row[k] for k in ("scheduled", "full_rules", "questions", "receipts")}
        result["sources"] = {
            **{kind: sources(kind) for kind in RESOURCES},
            "joint": {ledger: sources(ledger) for ledger in LEDGERS},
        }
        return result

    total = Counter()
    matches = []
    for row, game in zip(summary["matches"], games, strict=True):
        total.update(game["sources"])
        matches.append(dict(ordinal=row["ordinal"], **section(row, game["sources"])))
    return dict(matches=matches, **section(summary, total))
