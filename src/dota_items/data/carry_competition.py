"""What published development marginals imply about competition and scoring.

The inputs are the unchanged, authenticated 004, 005 and 006 public summaries.
Only the development fields are used. No row labels are inferred or exported.
"""

from .carry_clock_metrics import LAUNCH


def _count(n):
    if type(n) is not int or n < 0:
        raise ValueError("Expected a nonnegative count")
    return n


def bounds(total, launch, damage):
    """Integer bounds for two yes/no observations in a common population."""
    n, a, b = map(_count, (total, launch, damage))
    if max(a, b) > n:
        raise ValueError("Competition exceeds its population")
    # For intersection x, all four cells x, a-x, b-x, n-a-b+x are nonnegative.
    low, high = max(0, a + b - n), min(a, b)
    return {
        "total": n,
        "launch": a,
        "damage": b,
        "both": [low, high],
        "launch_only": [a - high, a - low],
        "damage_only": [b - high, b - low],
        "neither": [n - a - b + low, n - a - b + high],
        "different": [a + b - 2 * high, a + b - 2 * low],
    }


def _status(count, table):
    if sum(_count(v) for v in table.values()) != count:
        raise ValueError("Status counts do not partition launches")


def _pairs(n, result):
    paired = _count(result["paired"])
    _status(n, result["statuses"])
    if (
        _count(result["launches"]) != n
        or _count(result["scored"]) != paired
        or result["statuses"].get("paired", 0) != paired
    ):
        raise ValueError("Invalid damage-pair inventory")
    return paired


def _row(original, endpoints, current):
    proxy = endpoints["damage_proxy"]
    if any(proxy[k] != v for k, v in original.items()):
        raise ValueError("Strict endpoint differs from 004")
    n = _count(current["count"])
    strict = _pairs(n, proxy)
    added = _pairs(n, endpoints["added"])
    isolated = _pairs(n, endpoints["isolated"])
    union = endpoints["extended"]
    paired = _pairs(n, union)
    _status(n, current["statuses"])
    if (
        strict + added != paired
        or isolated > added
        or _count(current["paired"]) != paired
        or _count(current["scored"]) != paired
        or current["statuses"].get("scored", 0) != paired
        or current["statuses"].get("unpaired", 0) != n - paired
    ):
        raise ValueError("Expected the original disjoint pairs and full clock retention")
    if paired:
        corrected = union["metrics"]["corrected"]
        receipt = current["packet"]["receipt"]
        if corrected["mean_signed_error_s"] != receipt["signed_s"] or any(
            corrected[k] != receipt[k] for k in ("mae_s", "p90_s")
        ):
            raise ValueError("The packet-end baseline has changed")
    return {
        "launches": n,
        "strict": strict,
        "added": added,
        "isolated": isolated,
        "paired": paired,
        "scored": current["scored"],
        "unpaired": n - paired,
        "hp_disagreement": union["statuses"].get("target_hp_delta_disagrees", 0),
    }


def _windows(rows, clock, added_damage):
    all_rows, yes = rows["all"], rows["competition"]
    damage = _count(clock["damage_competition"]["scored"])
    alone = _count(clock["damage_alone"]["scored"])
    if (
        damage + alone != all_rows["scored"]
        or rows["unknown_competition"]["launches"]
        or any(_count(clock[k]["scored"]) != all_rows[k] for k in ("strict", "added", "isolated"))
    ):
        raise ValueError("Inconsistent paired competition population")
    # 005 isolated is a subset of added. It excludes damage-window competition
    # but may still contain launches with competition at the earlier instant.
    parts = {
        "strict": bounds(all_rows["strict"], yes["strict"], damage - added_damage),
        "isolated": bounds(all_rows["isolated"], yes["isolated"], 0),
        "other_added": bounds(
            all_rows["added"] - all_rows["isolated"],
            yes["added"] - yes["isolated"],
            added_damage,
        ),
    }
    combined = {k: sum(part[k] for part in parts.values()) for k in ("total", "launch", "damage")}
    for key in ("both", "launch_only", "damage_only", "neither", "different"):
        combined[key] = [sum(part[key][i] for part in parts.values()) for i in (0, 1)]
    return {"parts": parts, "combined": combined}


def summarize(calibration, attribution, clock):
    """Account for every retained launch and bound changes between two observation times."""
    if (
        calibration["frozen_sha256"] != attribution["calibration_release_sha256"]
        or calibration["frozen_sha256"] != clock["calibration_release_sha256"]
        or attribution["frozen_sha256"] != clock["attribution_release_sha256"]
        or attribution["capture_sha256"] != clock["capture_sha256"]
        or any(r["contact_sha256"] != clock["contact_sha256"] for r in (calibration, attribution))
    ):
        raise ValueError("Different frozen sources or endpoint releases")
    prior, pairs, times = (v["development"] for v in (calibration, attribution, clock))
    if any(r["matches"] != 30 or r["builds"] != times["builds"] for r in (prior, pairs, times)):
        raise ValueError("Expected the same 30 development games")
    old = prior["summary"]["contact"]["groups"]
    group = pairs["contact"]["groups"]
    rows = {
        k: _row(
            old[k]["endpoints"]["damage_proxy"],
            group[k]["endpoints"],
            times["groups"][k],
        )
        for k in ("all", "carry", *LAUNCH)
    }
    for key, total in rows["all"].items():
        if sum(rows[k][key] for k in LAUNCH) != total or rows["carry"][key] > total:
            raise ValueError("Launch groups do not account for the full population")
    yes, no = rows["competition"], rows["no_competition"]
    if not yes["launches"] or not no["launches"]:
        raise ValueError("Missing required launch comparison group")
    difference = {
        k: yes[k] / yes["launches"] - no[k] / no["launches"] for k in ("strict", "added", "scored")
    }
    added_damage = _count(pairs["contact"]["diagnostics"]["added_with_competition"])
    return {
        "launch_groups": rows,
        "rate_difference": difference,
        "competition_bounds": _windows(rows, times["groups"], added_damage),
    }
