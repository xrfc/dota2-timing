"""Match-balanced, common-row comparisons for the fixed 006 launch-clock protocol."""

import math
from collections import Counter
from statistics import mean

RATE = 30
TIE_S = 1e-12  # Equivalent arithmetic on shifted clock axes can differ by a few ulps.
MODELS = ("receipt", "centered", "wire")
LAUNCH = ("competition", "no_competition", "unknown_competition")
DAMAGE = ("damage_competition", "damage_alone")
HERO = ("hero_at_launch", "hero_at_damage")
GROUPS = ("all", "carry", "strict", "added", "isolated", *LAUNCH, *DAMAGE, *HERO)


def _predict(launch_shift, duration):
    """Arrival relative to the launch receipt. No damage or competition input."""
    return {
        "receipt": duration,
        "centered": duration - 0.5 / RATE,
        "wire": duration + launch_shift / RATE,
    }


def _errors(values):
    absolute = sorted(map(abs, values))
    return {
        "mae_s": mean(absolute),
        "signed_s": mean(values),
        "p90_s": absolute[math.ceil(len(values) * 0.9) - 1],
    }


def _measure(rows, bias):
    """All predictions see exactly the same log tick and packet end per launch."""
    signed = {k: [] for k in MODELS}
    sensitivity = {k: [] for k in MODELS}
    brackets = {k: Counter() for k in MODELS}
    clocks = Counter()
    for r in rows:
        start = r["launch_raw"]
        launch_shift = r["launch_wire"] - start
        damage_shift = r["damage_wire"] - r["damage_raw"]
        clocks[f"{launch_shift},{damage_shift}"] += 1
        duration = max(0.0, r["predicted_s"] + bias)
        log = (r["damage_wire"] - start) / RATE
        left = (r["damage_previous"] - start) / RATE
        right = (r["damage_raw"] - start) / RATE
        for name, forecast in _predict(launch_shift, duration).items():
            signed[name].append(forecast - log)
            sensitivity[name].append(forecast - right)
            position = (
                "early"
                if forecast < left - TIE_S
                else "late"
                if forecast > right + TIE_S
                else "inside"
            )
            brackets[name][position] += 1
    result = {"clocks": dict(clocks), "brackets": {k: dict(v) for k, v in brackets.items()}}
    if rows:
        result["log"] = {k: _errors(v) for k, v in signed.items()}
        result["packet"] = {k: _errors(v) for k, v in sensitivity.items()}
    return result


def score(rows, bias):
    if type(bias) not in (int, float) or not math.isfinite(bias):
        raise ValueError("Missing frozen 003 offset")
    groups = {k: [] for k in GROUPS}
    seen = set()
    for r in rows:
        lid = r["launch_id"]
        group = r["group"]
        paired = group != "unpaired"
        if (
            type(lid) is not int
            or lid in seen
            or group not in ("unpaired", "strict", "added", "isolated")
            or (r["status"] == "unpaired") == paired
            or r["competition"] not in LAUNCH
            or (paired and type(r.get("damage_competition")) is not bool)
        ):
            raise ValueError("Repeated launch or inconsistent clock group")
        seen.add(lid)
        groups["all"].append(r)
        groups[r["competition"]].append(r)
        # Source class alone does not establish human control or a competing hit.
        if r["competition"] == "competition" and r["other_hero_launch"]:
            groups["hero_at_launch"].append(r)
        if r["carry"] is True:
            groups["carry"].append(r)
        if paired:
            groups[group].append(r)
            if group == "isolated":
                groups["added"].append(r)
            groups[DAMAGE[0] if r["damage_competition"] else DAMAGE[1]].append(r)
            if r["damage_competition"] and r["other_hero_damage"]:
                groups["hero_at_damage"].append(r)
    result = {}
    for key, subset in groups.items():
        scored = [r for r in subset if r["status"] == "scored"]
        result[key] = {
            "count": len(subset),
            "paired": sum(r["group"] != "unpaired" for r in subset),
            "scored": len(scored),
            "statuses": dict(Counter(r["status"] for r in subset)),
            "direct": sum(r["direct"] for r in subset),
            "max_rounding_ticks": max((r["rounding_error_ticks"] for r in scored), default=None),
            **_measure(scored, bias),
        }
    return result


def _totals(counts):
    combined = Counter()
    for counts_in_game in counts:
        combined.update(counts_in_game)
    return dict(combined)


def _contrast(results, baseline):
    gains = [g[baseline]["mae_s"] - g["wire"]["mae_s"] for g in results]
    leave_one = [mean(gains[:i] + gains[i + 1 :]) for i in range(len(gains)) if len(gains) > 1]
    return {
        "mae_gain_s": mean(gains),
        "wins": sum(v > TIE_S for v in gains),
        "ties": sum(abs(v) <= TIE_S for v in gains),
        "leave_one_out_gain_s": [min(leave_one), max(leave_one)] if leave_one else None,
    }


def _macro(results):
    if not results:
        return None
    return {
        **{
            k: {metric: mean(v[k][metric] for v in results) for metric in results[0][k]}
            for k in MODELS
        },
        "vs_receipt": _contrast(results, "receipt"),
        "vs_centered": _contrast(results, "centered"),
    }


def _group(games, minimum):
    count, paired, n = (sum(g[key] for g in games) for key in ("count", "paired", "scored"))
    measured = [g for g in games if g["scored"]]
    return {
        "count": count,
        "paired": paired,
        "scored": n,
        "direct": sum(g["direct"] for g in games),
        "measured_matches": len(measured),
        "supported_matches": sum(g["scored"] >= minimum for g in games),
        "retention": n / paired if paired else None,
        "statuses": _totals(g["statuses"] for g in games),
        "max_rounding_ticks": max((g["max_rounding_ticks"] for g in measured), default=None),
        "clocks": _totals(g["clocks"] for g in games),
        "brackets": {k: _totals(g["brackets"][k] for g in games) for k in MODELS},
        "log": _macro([g["log"] for g in measured]),
        "packet": _macro([g["packet"] for g in measured]),
    }


def _within(games, yes, no):
    """Only compare competing and quiet contexts in games observing both."""
    pairs = [(g[yes], g[no]) for g in games if g[yes]["scored"] and g[no]["scored"]]
    out = {"matches": len(pairs)}
    for model in ("receipt", "wire"):
        for metric in ("mae_s", "signed_s"):
            values = [a["log"][model][metric] - b["log"][model][metric] for a, b in pairs]
            out[f"{model}_{metric}_difference"] = mean(values) if values else None
    return out


def gate(spec, split, group):
    required = spec["minimum_supported_matches"][split]
    enough = (
        group["supported_matches"] >= required
        and group["coverage"] is not None
        and group["coverage"] >= spec["min_coverage"]
        and group["retention"] is not None
        and group["retention"] >= spec["min_pair_retention"]
    )
    result = {"required_matches": required, "supported_matches": group["supported_matches"]}
    log = group["log"]
    if not enough or log is None:
        return {**result, "status": "insufficient_support"}
    gain = log["vs_receipt"]
    checks = {
        "mae_gain": gain["mae_gain_s"] >= spec["min_gain_s_vs_receipt"],
        "beats_centered": log["vs_centered"]["mae_gain_s"] > TIE_S,
        "wins": gain["wins"] >= spec["min_win_fraction_vs_receipt"] * group["measured_matches"],
        "p90": (
            log["wire"]["p90_s"] - log["receipt"]["p90_s"] <= spec["max_p90_increase_s_vs_receipt"]
        ),
    }
    status = "passed" if all(checks.values()) else "not_passed"
    return {**result, "checks": checks, "status": status}


def aggregate(spec, split, reports):
    support = spec["support"]
    games = []
    for mid, report in reports.items():
        if str(report["match_id"]) != str(mid):
            raise ValueError("Clock report attached to another game")
        games.append(report["metrics"])
    groups = {}
    for name in GROUPS:
        group = _group([g[name] for g in games], support["min_scored_per_game"])
        # Endpoint-defined slices have no launch population outside the matched subset.
        if name in ("all", "carry", *LAUNCH):
            group["coverage"] = group["scored"] / group["count"] if group["count"] else None
        groups[name] = group
    return {
        "matches": len(games),
        "groups": groups,
        "within_match_competition_minus_alone": {
            "launch": _within(games, *LAUNCH[:2]),
            "damage": _within(games, *DAMAGE),
        },
        "gates": {key: gate(support, split, groups[key]) for key in ("all", "carry")},
    }
