"""Overlap of credited-death pairs and scored damage proxies on the same launches.

Only the all-launch intersection is published. No hit, player credit or motion
direction is inferred from either pairing status.
"""

from collections import Counter

from . import carry_competition
from .carry_clock_metrics import LAUNCH


def cross(total, damage, credit, both):
    """Return the exact four cells when the common count is supplied."""
    low, high = carry_competition.bounds(total, damage, credit)["both"]
    if type(both) is not int or not low <= both <= high:
        raise ValueError("Impossible endpoint overlap")
    return {
        "both": both,
        "damage_only": damage - both,
        "credited_death_only": credit - both,
        "neither": total - damage - credit + both,
    }


def _counts(row, field):
    n, paired, statuses = row["launches"], row[field], row["statuses"]
    if (
        any(type(v) is not int or v < 0 for v in (n, paired, *statuses.values()))
        or sum(statuses.values()) != n
        or statuses.get("paired", 0) != paired
    ):
        raise ValueError("Unexpected endpoint inventory")
    return n, paired


def _death_window(prior):
    # 003 sets competing_launches only after reaching a death packet. These
    # three early exits account for all unclassified launches in this release.
    early = ("ambiguous_launch_packet", "first_hp_change_survived", "no_death_within_2s")
    statuses = prior["all"]["statuses"]
    outside = {k: statuses[k] for k in early}
    counted = Counter(outside)
    groups = {}
    for name in ("competition", "no_competition"):
        row = prior[name]
        n, credit = _counts(row, "n")
        groups[name] = {"launches": n, "credited_death": credit}
        counted.update(row["statuses"])
    if counted != Counter(statuses):
        raise ValueError("003 competition groups do not reconcile with the death lookback")
    return {
        "groups": groups,
        "classified": sum(r["launches"] for r in groups.values()),
        "unclassified": sum(outside.values()),
        "unclassified_reasons": outside,
    }


def summarize(followup, calibration, attribution, clock, coverage, pairing):
    """Reconcile six authenticated development summaries without match records."""
    prior = followup["development"]
    if (
        prior["matches"] != 30
        or prior["builds"] != clock["development"]["builds"]
        or any(r["matches"] != 30 or r["development_only"] is not True for r in (coverage, pairing))
        or any(
            r["prior_release_sha256"] != followup["frozen_sha256"]
            or r["capture_sha256"] != followup["capture_version"]
            for r in (attribution, clock)
        )
    ):
        raise ValueError("Different 003 development population or release")
    damage = carry_competition.summarize(calibration, attribution, clock)
    if any(pairing[k] != v for k, v in damage.items()):
        raise ValueError("007 competition report differs from 004–006")
    prior = prior["summary"]["arrival"]["groups"]
    original = calibration["development"]["summary"]["contact"]["groups"]
    contact = attribution["development"]["contact"]
    groups = {}
    for name, selection in damage["launch_groups"].items():
        endpoints = contact["groups"][name]["endpoints"]
        for key in ("credited_death", "explicit_hit"):
            if any(endpoints[key][k] != v for k, v in original[name]["endpoints"][key].items()):
                raise ValueError("Changed 004 endpoint")
        credited = endpoints["credited_death"]
        n, credit = _counts(credited, "paired")
        covered = coverage["groups"][name]
        if (
            n != selection["launches"]
            or n != covered["count"]
            or any(covered[k] != selection[k] for k in ("paired", "scored", "unpaired"))
            or credited["scored"] != credit
            or credited["unknown"] != n - credit
            or _counts(endpoints["explicit_hit"], "paired") != (n, 0)
        ):
            raise ValueError("Coverage or endpoint denominator differs")
        # The two competition windows do not define the same subgroups.
        if name in ("all", "carry") and (
            _counts(prior[name], "n") != (n, credit)
            or prior[name]["statuses"] != credited["statuses"]
        ):
            raise ValueError("Credited deaths differ between 003 and 004")
        groups[name] = {
            "launches": n,
            "credited_death": credit,
            "damage_scored": selection["scored"],
        }

    statuses = [contact["groups"][k]["endpoints"]["credited_death"]["statuses"] for k in LAUNCH]
    if sum(map(Counter, statuses), Counter()) != Counter(prior["all"]["statuses"]):
        raise ValueError("Launch competition groups do not partition credited-death statuses")
    total = groups["all"]
    diag = contact["diagnostics"]
    both, added = diag["also_credited_death"], diag["added_also_credited_death"]
    cells = cross(total["launches"], total["damage_scored"], total["credited_death"], both)
    if type(added) is not int or added != 0:
        raise ValueError("Unexpected overlap with added damage pairs")
    # With no overlap among additions, each disjoint launch group can contribute
    # at most its strict pairs. The carry subgroup overlaps them and cannot be added.
    low = high = 0
    for name in LAUNCH:
        row = damage["launch_groups"][name]
        limits = carry_competition.bounds(
            row["launches"] - row["added"], row["strict"], groups[name]["credited_death"]
        )
        low += limits["both"][0]
        high += limits["both"][1]
    if not low <= both <= high:
        raise ValueError("Overlap incompatible with strict pairs by launch competition")

    yes, no = groups["competition"], groups["no_competition"]
    return {
        "launch_groups": groups,
        "rate_difference": {
            k: yes[k] / yes["launches"] - no[k] / no["launches"]
            for k in ("damage_scored", "credited_death")
        },
        "death_window_003": _death_window(prior),
        "all_launches": cells,
        "added_also_credited_death": added,
        "explicit_hit_pairs": 0,
    }
