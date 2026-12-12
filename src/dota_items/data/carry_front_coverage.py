"""Visibility along the existing lane and within 1800 of the original proxy.

Classify evidence only. A missing perspective cannot establish an empty lane.
"""

from collections import Counter

from . import whole_wave_review as wave

VIEWS = {
    (False, False): "neither",
    (True, False): "own_only",
    (False, True): "enemy_only",
    (True, True): "both",
}
# The nearby set must be a subset of the lane observation. When both
# sides are nearby, distinguish a missing close pair from an actual front.
LOCAL = {
    "neither": ("neither",),
    "own_only": ("neither", "own_only"),
    "enemy_only": ("neither", "enemy_only"),
    "both": ("neither", "own_only", "enemy_only", "separated", "front"),
}
POSITIONS = ("inside", "outside")


def nearby(frame, team, actor):
    """Check the same two lane and distance conditions that precede pair selection."""
    sides = {
        c["team"] for c in frame["creeps"] if wave._in_lane(c, team) and wave._d(c, actor) <= 1800
    }
    return VIEWS[team in sides, 5 - team in sides]


def _cell(row):
    status = row["proxy_status"]
    if status not in (
        "proxy",
        "missing_frame",
        "one_candidate",
        "incomplete_history",
        "insufficient_lead",
        "no_candidate",
    ):
        raise ValueError("Unexpected proxy status")
    if status != "proxy" and (
        row["front"] is not None
        or row.get("nearby_sides") is not None
        or row["proxy_in_lane"] is not None
    ):
        raise ValueError("A front cannot be evaluated without an actor")
    if status == "missing_frame":
        if any(row[key] is not None for key in ("own_lane_creeps", "enemy_lane_creeps")):
            raise ValueError("Missing frame cannot support a lane observation")
        return "missing", None, None
    own, enemy = row["own_lane_creeps"], row["enemy_lane_creeps"]
    if any(type(n) is not int or n < 0 for n in (own, enemy)):
        raise ValueError("Invalid projected lane count")
    lane = VIEWS[own > 0, enemy > 0]
    if status != "proxy":
        return "unknown", lane, None
    near = row.get("nearby_sides")
    if (
        near not in VIEWS.values()
        or type(row["proxy_in_lane"]) is not bool
        or type(row["front"]) is not bool
        or (row["front"] and near != "both")
    ):
        raise ValueError("Nearby units inconsistent with front evidence")
    local = ("front" if row["front"] else "separated") if near == "both" else near
    if local not in LOCAL[lane]:
        raise ValueError("Nearby units absent from the lane")
    return ("inside" if row["proxy_in_lane"] else "outside"), lane, local


def _tally(counts):
    return {
        "missing_frame": counts["missing", None, None],
        "no_proxy": {k: counts["unknown", k, None] for k in LOCAL},
        **{
            p: {
                k: {local: counts[p, k, local] for local in supported}
                for k, supported in LOCAL.items()
            }
            for p in POSITIONS
        },
    }


def summarize(games):
    """Use all team-seconds, with missing records and proxy-unknown cases separate."""
    counts = Counter()
    for game in games:
        for r in game["rows"]:
            if (
                type(r["team"]) is not int
                or r["team"] not in (2, 3)
                or type(r["t"]) is not int
                or not 600 <= r["t"] < 900
            ):
                raise ValueError("Unexpected side or transition time")
            counts[r["team"], r["t"] // 60, _cell(r)] += 1

    def section(teams):
        total = Counter()
        by_minute = {}
        for minute in range(10, 15):
            cells = Counter()
            for (team, m, cell), n in counts.items():
                if team in teams and minute == m:
                    cells[cell] += n
            by_minute[str(minute)] = _tally(cells)
            total.update(cells)
        return {**_tally(total), "by_minute": by_minute}

    return {"all": section((2, 3)), "radiant": section((2,)), "dire": section((3,))}
