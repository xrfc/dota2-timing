"""Paired coverage and timing on the unchanged launch population, without refitting."""

from collections import Counter

from . import carry_contact as strict
from . import carry_credit_gaps as gaps

EXTRA = ("added", "extended", "isolated")
ENDPOINTS = (*strict.ENDPOINTS, *EXTRA)


def _witness_counts(observation):
    by_id = {w["witness_id"]: w for w in observation["one_point_witnesses"]}
    if len(by_id) != len(observation["one_point_witnesses"]) or len(by_id) != observation[
        "delta_mismatches"
    ].get("alive_delta_diff_1", 0):
        raise ValueError("Mismatched one-point witness counts")
    reports = {}
    for direction in ("low", "high"):
        subset = {k: r for k, r in by_id.items() if r["direction"] == direction}
        attempts = [
            a
            for shot in observation["shots"]
            for a in shot["one_point_attempts"]
            if a["witness_id"] in subset
        ]
        refs = Counter(a["witness_id"] for a in attempts)
        if set(refs) != set(subset):
            raise ValueError("Witness without a launch reference")
        reports[direction] = {
            "witnesses": len(subset),
            "repeated_witnesses": sum(n > 1 for n in refs.values()),
            "references": len(attempts),
            "ordinary": sum(w["log_status"] == "ordinary" for w in subset.values()),
            "same_source_ambiguous": len(
                {
                    a["witness_id"]
                    for a in attempts
                    if a["status"] == "ambiguous_same_source_launches"
                }
            ),
            **{
                k: sum(r.get(k, False) for r in subset.values())
                for k in ("matches_remaining", "matches_drop", "matches_alert")
            },
        }
    return reports


def _audit(shots):
    ids, alerts, logs, packets = set(), set(), set(), set()
    counts = Counter()
    for shot in shots:
        if shot["launch_id"] in ids:
            raise ValueError("Duplicate launch in attribution report")
        ids.add(shot["launch_id"])
        endpoints = shot["endpoints"]
        old, new, union, isolated = (
            endpoints[k] for k in ("damage_proxy", "added", "extended", "isolated")
        )
        added = new["status"] == "paired"
        if (added and old["status"] == "paired") or union != (new if added else old):
            raise ValueError("Non-disjoint or changed attribution")
        if isolated["status"] == "paired" and (not added or isolated != new):
            raise ValueError("Isolated result outside additions")
        if any(a["status"] == "paired" for a in shot["one_point_attempts"]):
            counts["eligible_addition_launches"] += 1
            if not added:
                counts["blocked_" + new["status"]] += 1
        if added:
            if not (
                new["amount"] == new["alert_amount"] + 1 == new["hp_before"] - new["hp_after"]
                and new["hp_after"] > 0
                and new["alert_amount"] > 0
            ):
                raise ValueError("New pair lacks one-sided corroboration")
            counts["added_with_competition"] += int(new["competing_launches_in_lookback"] > 0)
            counts["added_with_multiple_candidates"] += int(len(shot["proxy_candidates"]) > 1)
        if union["status"] != "paired":
            continue
        key = (shot["target_id"], union["tick"])
        if union["witness_id"] in alerts or union["combat_id"] in logs or key in packets:
            raise ValueError("Reused damage evidence in union")
        alerts.add(union["witness_id"])
        logs.add(union["combat_id"])
        packets.add(key)
        if endpoints["credited_death"]["status"] == "paired":
            counts["also_credited_death"] += 1
            counts["added_also_credited_death"] += int(added)
    return dict(counts)


def score(observation, offset, reference=None):
    """Require per-game 004 compatibility on development, then summarize the additions."""
    result = strict.summarize(observation, offset)
    if reference is not None and result != reference:
        raise ValueError("Strict performance does not reproduce 004")
    shots = observation["shots"]
    result["diagnostics"] = _audit(shots)
    result["one_point"] = _witness_counts(observation)
    for name, group in result["groups"].items():
        if name == "all":
            selected = shots
        elif name == "carry":
            selected = [s for s in shots if s["carry"] is True]
        else:
            selected = [s for s in shots if s["competition"] == name]
        for endpoint in EXTRA:
            group["endpoints"][endpoint] = strict._summary(selected, endpoint, offset["bias_s"])
    return result


def _sum(rows):
    total = Counter()
    for counts in rows:
        total.update(counts)
    return dict(total)


def _summarize_group(cases, name, minimum):
    games = [case["groups"][name]["endpoints"] for case in cases]
    for g in games:
        old, new, union = (g[k] for k in ("damage_proxy", "added", "extended"))
        if (
            any(x["launches"] != union["launches"] for x in g.values())
            or old["paired"] + new["paired"] != union["paired"]
            or not 0
            <= g["isolated"]["paired"]
            <= new["paired"]
            <= union["paired"]
            <= union["launches"]
            or any(
                sum(x["statuses"].values()) != x["launches"]
                or x["statuses"].get("paired", 0) != x["paired"]
                for x in g.values()
            )
        ):
            raise ValueError("Broken paired denominator or endpoint counts")
    endpoints = {}
    for k in ENDPOINTS:
        per_game = [g[k] for g in games]
        endpoints[k] = {
            **strict._aggregate(per_game),
            "supported_matches": sum(g["paired"] >= minimum for g in per_game),
        }
    n = endpoints["extended"]["launches"]
    return {
        "endpoints": endpoints,
        "coverage_gain": endpoints["added"]["paired"] / n if n else None,
        "improved_matches": sum(g["added"]["paired"] > 0 for g in games),
        "matches": len(games),
    }


def gate(support, split, group):
    required = support["minimum_supported_matches"][split]
    combined = group["endpoints"]["extended"]
    enough = combined["supported_matches"] >= required and (
        combined["coverage"] is not None and combined["coverage"] >= support["min_pooled_coverage"]
    )
    passed = (
        enough
        and group["coverage_gain"] >= support["min_pooled_coverage_gain"]
        and group["improved_matches"] >= support["min_match_gain_fraction"] * group["matches"]
    )
    return {
        "status": "passed" if passed else "not_passed" if enough else "insufficient_support",
        "required_matches": required,
        "supported_matches": combined["supported_matches"],
    }


def aggregate(spec, split, reports):
    cases = []
    for mid, game in reports.items():
        if str(game["contact"]["match_id"]) != str(mid):
            raise ValueError("Contact report attached to another game")
        cases.append(game["contact"])
    support = spec["support"]
    groups = {
        name: _summarize_group(cases, name, support["min_pairs_per_game"]) for name in strict.GROUPS
    }
    return {
        "matches": len(cases),
        "contact": {
            "groups": groups,
            "diagnostics": _sum(c["diagnostics"] for c in cases),
            "one_point": {key: _sum(c["one_point"][key] for c in cases) for key in ("low", "high")},
        },
        "credit": gaps.aggregate({mid: g["credit"] for mid, g in reports.items()}),
        "gate": gate(support, split, groups["all"]),
    }
