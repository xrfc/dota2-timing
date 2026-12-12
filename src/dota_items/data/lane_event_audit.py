"""Count retained eight-second observations. Never infer absent upstream messages."""

from collections import Counter, defaultdict
from itertools import combinations
from math import isfinite

from . import lane_forecast

# Include all zero cells in public output.
_CROSS = (
    "waves",
    "damage_events_confirmed",
    "damage_events_uncertain",
    "damage_windows_with_events",
    "damage_windows_without_confirmed_events",
    "last_hit_windows_known",
    "last_hit_windows_unknown",
    "target_dead",
    "target_visible_alive",
    *(
        f"cs_{cs}_actor_positive_damage_{hit}"
        for cs in ("flat", "up", "unknown")
        for hit in ("seen", "unconfirmed")
    ),
)


def _overlap(books):
    """Reception windows are half open. Do not collapse observations across perspectives."""
    pairs = same = games = windows = 0
    for rows in books.values():
        overlapping = set()
        for (a, left, stop, side), (b, start, right, team) in combinations(rows, 2):
            if max(left, start) < min(stop, right):
                overlapping.update((a, b))
                pairs += 1
                same += side == team
        games += bool(overlapping)
        windows += len(overlapping)
    return dict(
        matches_with_overlap=games,
        windows_in_overlap=windows,
        window_pairs=pairs,
        same_side_pairs=same,
        opposing_side_pairs=pairs - same,
    )


def _count_events(obs, actor, partner, foe, damage, casts):
    """Occurrences inside one published window, counted before grouping by verdict."""
    actor_hits = focal = actor_casts = 0
    for event in obs["damage"]:
        source, target, value = event["attacker"], event["target"], event["value"]
        if (
            type(value) not in (int, float)
            or not isfinite(value)
            or value < 0
            or not source
            or not target
        ):
            raise ValueError("Invalid published damage")
        if (source in (actor, partner)) == (target in (actor, partner)):
            raise ValueError("Damage is not across the studied pair and their opponents")
        if source in (actor, partner):
            damage["actor_outgoing" if source == actor else "partner_outgoing"] += 1
        else:
            damage["actor_incoming" if target == actor else "partner_incoming"] += 1
        damage["positive" if value > 0 else "zero"] += 1
        if source == actor and value > 0:
            actor_hits += 1
            if target == foe:
                focal += 1
    damage["actor_to_focal_positive"] += focal
    for event in obs["casts"]:
        if event["actor"] not in (actor, partner) or not event["ability"]:
            raise ValueError("Unregistered cast participant or ability")
        casts["actor" if event["actor"] == actor else "partner"] += 1
        actor_casts += event["actor"] == actor
    return bool(actor_hits), bool(focal), bool(actor_casts)


def summarize(pairs, reference):
    """Reproduce all #89 reviews and check the #87 denominators on the same pairs."""
    groups = defaultdict(list)
    seen = set()
    common = Counter(dict.fromkeys(_CROSS, 0))
    damage = Counter(
        dict.fromkeys(
            (
                "positive",
                "zero",
                "actor_outgoing",
                "partner_outgoing",
                "actor_incoming",
                "partner_incoming",
                "actor_to_focal_positive",
            ),
            0,
        )
    )
    casts = Counter(actor=0, partner=0)
    pressure = {
        group: Counter(supported=0, contradicted=0, unknown=0)
        for group in ("positive", "no_positive_retained")
    }
    windows = Counter(
        actor_positive=0,
        actor_to_focal_positive=0,
        actor_cast=0,
        any_cast=0,
        uncertain_cast=0,
        uncertain_cast_without_actor_cast=0,
        uncertain_damage=0,
        unknown_total_with_increase=0,
    )
    uncertain_casts = 0
    for before, after in pairs:
        # The original projection reconstructs and compares the complete frozen review.
        lane_forecast.labels(before, after)
        review, obs = after["review"], after["observations"]
        key = before["id"]
        if key in seen or obs["casts_window_known"] is not True:
            raise ValueError("Repeated case or incomplete event window")
        seen.add(key)
        groups[review["match"]].append(
            (key, obs["start_tick"], obs["end_tick"], before["case"]["team"])
        )
        for field in ("damage", "casts"):
            unknown = obs[field + "_uncertain"]
            if type(unknown) is not int or unknown < 0:
                raise ValueError("Invalid uncertainty count")
            for event in obs[field]:
                if type(event["t"]) is not int or not obs["start"] <= event["t"] < obs["end"]:
                    raise ValueError("Event outside the eight-second window")
        identity = [obs[k + "_state"]["hero"] for k in ("actor", "partner", "opponent")]
        if len(set(identity)) != 3 or not all(identity):
            raise ValueError("Missing or repeated participant")
        actor, focus, cast = _count_events(obs, *identity, damage, casts)
        verdict = next(v["verdict"] for v in review["checks"] if v["key"] == "pressure")
        pressure["positive" if focus else "no_positive_retained"][verdict] += 1
        common["waves"] += 1
        common["damage_events_confirmed"] += len(obs["damage"])
        common["damage_events_uncertain"] += obs["damage_uncertain"]
        common[
            "damage_windows_with_events"
            if obs["damage"]
            else "damage_windows_without_confirmed_events"
        ] += 1
        increase = obs["last_hits"]
        common[
            "last_hit_windows_known" if increase is not None else "last_hit_windows_unknown"
        ] += 1
        state = "unknown" if increase is None else "up" if increase else "flat"
        common[f"cs_{state}_actor_positive_damage_" + ("seen" if actor else "unconfirmed")] += 1
        if obs["target_state"]["status"] in ("dead", "visible_alive"):
            common["target_" + obs["target_state"]["status"]] += 1
        uncertain_casts += obs["casts_uncertain"]
        windows["actor_positive"] += actor
        windows["actor_to_focal_positive"] += focus
        windows["actor_cast"] += cast
        windows["any_cast"] += bool(obs["casts"])
        windows["uncertain_cast"] += obs["casts_uncertain"] > 0
        windows["uncertain_cast_without_actor_cast"] += obs["casts_uncertain"] > 0 and not cast
        windows["uncertain_damage"] += obs["damage_uncertain"] > 0
        windows["unknown_total_with_increase"] += increase is None and bool(
            obs["last_hit_increases"]
        )
    base = reference["independent_source_audit"]
    if (
        not seen
        or len(groups) != reference["matches_with_opportunities"]
        or any(type(base[k]) is not int or base[k] != common[k] for k in _CROSS)
    ):
        raise ValueError("Different counts in published lane trade observations")
    return {
        "cases": len(seen),
        "matches_with_cases": len(groups),
        "common_counts": dict(common),
        "retained_damage": dict(damage),
        "retained_casts": dict(casts),
        "uncertain_cast_occurrences": uncertain_casts,
        "windows": dict(windows),
        "pressure_verdicts": {k: dict(v) for k, v in pressure.items()},
        "overlap": _overlap(groups),
        "not_recoverable": {
            "unique_raw_events": None,
            "skipped_for_missing_names": None,
            "skipped_for_invisibility": None,
            "missing_wire_value": None,
        },
    }
