"""Check whether opening-lane observations remain computable in [10:00, 15:00).

The caller authenticates the development capture/3 and projects visible, living
map points separately for both teams. A count of zero concerns that projection
only. A computable opening proxy cannot establish a player's role after 10:00.
The nearby creep groups describe visible geometry, not spawn cohorts or intent.
"""

import math
from collections import Counter, defaultdict

from . import whole_wave_review as wave

START, STOP = 600, 900
HISTORY = 30
HISTORY_START = START - HISTORY + 1
SIDES = {2: "radiant", 3: "dire"}
COUNTS = (
    "candidates",
    "eligible_without_lh",
    "own_lane_heroes",
    "enemy_lane_heroes",
    "own_creeps",
    "enemy_creeps",
    "own_lane_creeps",
    "enemy_lane_creeps",
    "own_group",
    "enemy_group",
)


def _valid_number(x):
    return type(x) in (int, float) and math.isfinite(x)


def _points(units):
    seen = set()
    for u in units:
        identity = u.get("id")
        if (
            not isinstance(identity, str)
            or not identity
            or identity in seen
            or type(u.get("team")) is not int
            or u["team"] not in SIDES
            or not all(_valid_number(u.get(k)) for k in ("x", "y", "hp"))
            or u["hp"] <= 0
            or u.get("lh") is not None
            and (type(u["lh"]) is not int or u["lh"] < 0)
            or u.get("max_hp") is not None
            and (not _valid_number(u["max_hp"]) or u["max_hp"] <= 0)
        ):
            raise ValueError("Invalid or repeated projected living unit")
        seen.add(identity)


def _index(frames):
    result = {}
    previous = None
    for f in frames:
        t = f.get("t")
        if type(t) is not int:
            raise ValueError("Expected an integer capture second")
        if t >= STOP:
            break
        if t < HISTORY_START:
            continue
        if type(f.get("tick")) is not int or (
            previous and (t <= previous["t"] or f["tick"] <= previous["tick"])
        ):
            raise ValueError("Unordered or repeated transition frame")
        _points(f["heroes"])
        if t >= START:
            _points(f["creeps"])
        result[t] = previous = f
    return result


def _row(team, t, frames):
    row = {
        "team": team,
        "t": t,
        "proxy_status": "missing_frame",
        "proxy_in_lane": None,
        "front": None,
        "balance": None,
        **dict.fromkeys(COUNTS),
    }
    frame = frames.get(t)
    if frame is None:
        return row

    for label, side in (("own", team), ("enemy", 5 - team)):
        row[label + "_lane_heroes"] = sum(
            h["team"] == side and wave._in_lane(h, team) for h in frame["heroes"]
        )
        creeps = [c for c in frame["creeps"] if c["team"] == side]
        row[label + "_creeps"] = len(creeps)
        row[label + "_lane_creeps"] = sum(wave._in_lane(c, team) for c in creeps)

    # Require every second in [t-29, t]. Do not replace a gap with an older sample.
    history = [frames[s] for s in range(t - HISTORY + 1, t + 1) if s in frames]
    if len(history) < HISTORY:
        return {**row, "proxy_status": "incomplete_history"}
    presence = Counter(
        h["id"]
        for f in history
        for h in f["heroes"]
        if h["team"] == team and wave._in_lane(h, team)
    )
    # The historical rule allows a current point outside the lane. Count those
    # candidates separately from the heroes currently observed inside the lane.
    eligible = [h for h in frame["heroes"] if h["team"] == team and presence[h["id"]] >= 8]
    row["candidates"] = n = sum(type(h.get("lh")) is int for h in eligible)
    row["eligible_without_lh"] = len(eligible) - n
    actor = wave._actor(history, team)
    if actor is None:
        status = ("no_candidate", "one_candidate", "insufficient_lead")[min(n, 2)]
        return {**row, "proxy_status": status}

    row["proxy_status"] = "proxy"
    row["proxy_in_lane"] = wave._in_lane(actor, team)
    front = wave._front(frame, team, actor)
    row["front"] = front is not None
    if front is not None:
        groups = wave._balance(frame, front, team)
        row["own_group"] = groups["own"]["n"]
        row["enemy_group"] = groups["enemy"]["n"]
        row["balance"] = all(g["hp_units"] is not None for g in groups.values())
    return row


def _coverage(rows):
    counts = Counter(r["proxy_status"] for r in rows)
    n = len(rows)
    visible_pairs = [r for r in rows if r["own_lane_creeps"] and r["enemy_lane_creeps"]]
    observed = n - counts["missing_frame"]
    front = sum(r["front"] is True for r in rows)
    balance = sum(r["balance"] is True for r in rows)
    return {
        "seconds": n,
        "observed": observed,
        "missing": counts["missing_frame"],
        "history_incomplete": counts["incomplete_history"],
        "history_complete": observed - counts["incomplete_history"],
        "proxy_statuses": dict(counts),
        "proxy": counts["proxy"],
        "proxy_unknown": n - counts["proxy"],
        "proxy_in_lane": sum(r["proxy_in_lane"] is True for r in rows),
        "front": front,
        "front_unassessed": sum(r["front"] is None for r in rows),
        "front_absent_in_view": sum(r["front"] is False for r in rows),
        "balance": balance,
        "balance_without_front": n - front,
        "balance_missing_health": front - balance,
        "both_lane_creeps": len(visible_pairs),
        "both_lane_creeps_without_proxy": sum(r["front"] is None for r in visible_pairs),
        "both_lane_creeps_proxy_no_front": sum(r["front"] is False for r in visible_pairs),
    }


def _summary(rows):
    def group(subset):
        result = _coverage(subset)
        result["counts"] = {}
        for key in COUNTS:
            values = [r[key] for r in subset if r[key] is not None]
            result["counts"][key] = {
                "unknown": len(subset) - len(values),
                "zero": values.count(0),
                "one": values.count(1),
                "multiple": sum(v >= 2 for v in values),
                "unit_seconds": sum(values),
            }
        return result

    return {
        "all": group(rows),
        **{name: group([r for r in rows if r["team"] == s]) for s, name in SIDES.items()},
    }


def score(match_id, views):
    """Retain every team-second, with no actor, foreknowledge or missing-frame imputation."""
    if type(match_id) is not int or match_id <= 0 or views.keys() != SIDES.keys():
        raise ValueError("Expected one match with both team perspectives")
    frames = {side: _index(views[side]) for side in SIDES}
    for t in frames[2].keys() & frames[3].keys():
        if frames[2][t]["tick"] != frames[3][t]["tick"]:
            raise ValueError("Mismatched team projection clocks")
    rows = [_row(side, t, frames[side]) for side in SIDES for t in range(START, STOP)]
    return {"match_id": match_id, "rows": rows, "summary": _summary(rows)}


def aggregate(reports):
    """Count opportunities, not distinct players, creep identities or independent matches."""
    rows = []
    seen = set()
    grouped = defaultdict(list)
    expected = [(side, t) for side in SIDES for t in range(START, STOP)]
    for key, report in reports.items():
        mid, game = report["match_id"], report["rows"]
        if (
            type(mid) is not int
            or str(mid) != str(key)
            or mid in seen
            or [(r["team"], r["t"]) for r in game] != expected
            or report["summary"] != _summary(game)
        ):
            raise ValueError("Changed match, denominator or transition summary")
        seen.add(mid)
        rows.extend(game)
        for r in game:
            grouped[r["t"]].append(r)
    return {
        "matches": len(seen),
        **_summary(rows),
        "by_second": [{"t": t, **_coverage(grouped[t])} for t in range(START, STOP)],
    }
