"""Development-only breakdown of the frozen 006 receipt-clock residuals.

One row per original launch, including failed pairs and unknown motion. The caller
verifies the development roster, row digests, out-of-fold offsets and motion inputs.
Only the recorded launch-time competition flag is used for the competition slices.
"""

import math
from collections import Counter
from statistics import mean

from .carry_clock_metrics import LAUNCH, RATE

DIRECTIONS = ("approaching", "unchanged", "receding", "unknown")
ROLES = ("all", "carry")
MIN_SCORED = 10  # Descriptive 006 support count. Smaller games still contribute.
_CLOCK_STATUSES = (
    "unpaired",
    "scored",
    "missing_or_conflicting_launch",
    "invalid_distance_or_speed",
    "missing_or_ambiguous_log",
    "conflicting_damage_evidence",
    "different_damage_packets",
    "invalid_packet_brackets",
    "invalid_launch_clock",
    "off_grid_log_time",
    "invalid_damage_clock",
)


def _index(record):
    if record.get("split", "development") != "development":
        raise ValueError("Expected development data")
    indexed = {}
    for row in record["rows"]:
        lid = row.get("launch_id")
        if type(lid) is not int or lid < 0 or lid in indexed:
            raise ValueError("Invalid or repeated launch ID")
        indexed[lid] = row
    return indexed


def _finite(x):
    return type(x) in (int, float) and math.isfinite(x)


def _residual(row, bias):
    """Frozen duration minus elapsed time to the original native damage log, in seconds."""
    status, group = row.get("status"), row.get("group")
    if (
        status not in _CLOCK_STATUSES
        or group not in ("strict", "added", "isolated", "unpaired")
        or (status == "unpaired") != (group == "unpaired")
        or row.get("competition") not in LAUNCH
        or "carry" not in row
        or (row["carry"] is not None and type(row["carry"]) is not bool)
    ):
        raise ValueError("Invalid 006 launch status or grouping")
    if status != "scored":
        return None
    predicted = row.get("predicted_s")
    start, end = row.get("launch_raw"), row.get("damage_wire")
    if (
        not _finite(predicted)
        or predicted < 0
        or not _finite(predicted + bias)
        or type(start) is not int
        or type(end) is not int
        or end <= start
    ):
        raise ValueError("Invalid scored 006 receipt duration or clock")
    return max(0.0, predicted + bias) - (end - start) / RATE


def _cell(rows):
    statuses = Counter(status for status, _ in rows)
    errors = [error for _, error in rows if error is not None]
    return {
        "count": len(rows),
        "paired": len(rows) - statuses["unpaired"],
        "scored": len(errors),
        "statuses": dict(statuses),
        "signed_s": mean(errors) if errors else None,
        "mae_s": mean(map(abs, errors)) if errors else None,
    }


def _matrix(cell):
    return {
        role: {
            direction: {flag: cell(role, direction, flag) for flag in ("all", *LAUNCH)}
            for direction in ("all", *DIRECTIONS)
        }
        for role in ROLES
    }


def score(record, motion):
    """Join a single 006 development record to its motion rows by match and launch."""
    mid, bias = record.get("match_id"), record.get("bias_s")
    if (
        type(mid) is not int
        or type(motion.get("match_id")) is not int
        or motion["match_id"] != mid
        or not _finite(bias)
    ):
        raise ValueError("Inconsistent match or missing frozen offset")
    clocks, moves = _index(record), _index(motion)
    if clocks.keys() != moves.keys():
        raise ValueError("Motion must cover exactly the original 006 launches")
    cells = _matrix(lambda *_: [])
    reasons = Counter()
    for lid, row in clocks.items():
        direction = moves[lid].get("direction")
        if direction not in DIRECTIONS:
            raise ValueError("Unknown motion category")
        if direction == "unknown":
            reasons[moves[lid].get("reason") or "unspecified"] += 1
        residual = _residual(row, bias)
        observation = (row["status"], residual)
        for role in ROLES if row["carry"] is True else ("all",):
            for label in ("all", direction):
                for flag in ("all", row["competition"]):
                    cells[role][label][flag].append(observation)
    return {
        "match_id": mid,
        "unknown_carry": sum(row["carry"] is None for row in clocks.values()),
        "unknown_direction_reasons": dict(reasons),
        "groups": _matrix(lambda r, d, c: _cell(cells[r][d][c])),
    }


def _counts(parts):
    result = Counter()
    for part in parts:
        result.update(part)
    return dict(result)


def _summary(games):
    measured = [g for g in games if g["scored"]]
    count, paired, scored = (sum(g[k] for g in games) for k in ("count", "paired", "scored"))
    return {
        "count": count,
        "paired": paired,
        "scored": scored,
        "unpaired": count - paired,
        "paired_unscored": paired - scored,
        "unscored": count - scored,
        "coverage": scored / count if count else None,
        "retention": scored / paired if paired else None,
        "statuses": _counts(g["statuses"] for g in games),
        "matches_with_launches": sum(g["count"] > 0 for g in games),
        "measured_matches": len(measured),
        "supported_matches": sum(g["scored"] >= MIN_SCORED for g in games),
        "signed_s": mean(g["signed_s"] for g in measured) if measured else None,
        "mae_s": mean(g["mae_s"] for g in measured) if measured else None,
    }


def _within(pairs):
    """Mean of left minus right per game; never subtract unmatched group means."""
    shared = [(a, b) for a, b in pairs if a["scored"] and b["scored"]]
    return {
        "matches": len(shared),
        "left_scored": sum(a["scored"] for a, _ in shared),
        "right_scored": sum(b["scored"] for _, b in shared),
        **{
            k: mean(a[k] - b[k] for a, b in shared) if shared else None
            for k in ("signed_s", "mae_s")
        },
    }


def aggregate(reports):
    """Equal weight per measured match in each cell. Positive signed errors mean late."""
    games = []
    seen = set()
    for key, report in reports.items():
        mid = report["match_id"]
        if type(mid) is not int or str(key) != str(mid) or mid in seen:
            raise ValueError("Duplicate or misbound match")
        seen.add(mid)
        games.append(report["groups"])
    return {
        "matches": len(games),
        "unknown_carry": sum(g["unknown_carry"] for g in reports.values()),
        "unknown_direction_reasons": _counts(
            g["unknown_direction_reasons"] for g in reports.values()
        ),
        "groups": _matrix(lambda r, d, c: _summary([g[r][d][c] for g in games])),
        "within_match": {
            role: {
                "receding_minus_approaching": {
                    c: _within((g[role]["receding"][c], g[role]["approaching"][c]) for g in games)
                    for c in ("all", *LAUNCH)
                },
                "competition_minus_no_competition": {
                    d: _within(
                        (g[role][d]["competition"], g[role][d]["no_competition"]) for g in games
                    )
                    for d in ("all", *DIRECTIONS)
                },
            }
            for role in ROLES
        },
    }
