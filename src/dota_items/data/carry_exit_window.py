"""Keep the original denominator and separate the last hit from observable quiet."""

from math import dist

from dota_items.sources.carry_response_replay import STOP

from .carry_macro import RADIUS, RESPONSE

HORIZON = 60
QUIET = 5
TEST_GAPS = (3, QUIET, 8)


def friend_position(track, signal, at):
    """No connection through a death, a missing observation, or another generation."""
    t, _, friend, _, _ = signal
    line = track.obs.samples[friend]
    for s in range(min(at, t), max(at, t) + 1):
        if line[s].position is None or line[s].entity != line[t].entity:
            return None
    return line[at].position


def entry(track, signal, prior):
    t, _, _, _, point = signal
    motion = prior["actual"]["motion"]
    if prior["alert"]["at"] != t:
        raise ValueError("Mismatched alert")
    fixed = moving = None
    own = track.rows
    for u in range(t, min(t + RESPONSE + 1, STOP)):
        if own[t].entity != own[u].entity or track.point(u) is None:
            break
        ally = friend_position(track, signal, u)
        if fixed is None and dist(track.point(u), point) <= RADIUS:
            fixed = u
        if moving is None and ally and dist(track.point(u), ally) <= RADIUS:
            moving = u
    if (fixed, moving) != (motion["fixed"], motion["moving"]):
        raise ValueError("Arrival did not match the response review")
    if moving is not None:
        kind = "present" if moving == t else "joined"
    elif fixed is not None:
        kind = "site_only"
    else:
        kind = motion["state"] if motion["state"] != "complete" else "outside"
    return dict(signal=t, kind=kind, at=moving, fixed=fixed)


def limit(track, start):
    """Half-open action span. Its closing sample can confirm elapsed quiet only if alive."""
    end = min(start + HORIZON, STOP - 1)
    for t in range(start + 1, end + 1):
        row = track.rows[t]
        if row.entity != track.rows[start].entity:
            return t, "identity"
        if row.position is None:
            return t, "death" if row.status in ("dying", "dead") else "gap"
    return end, "complete" if end == start + HORIZON else "truncated"


def local_hits(track, at):
    """Team-visible hero damage involving us or allied heroes near us at that second."""
    records = track.obs.damage.get((track.team, at), ())
    here = track.point(at)
    if not here:
        return []
    results = []
    for source, target in records:
        friendly = source if track.obs.roster[source].observer_team == track.team else target
        pos = track.obs.samples[friendly][at].position
        if friendly == track.name or (pos and dist(here, pos) <= RADIUS):
            results.append((source, target))
    return results


def bouts(seconds, end, stop, gap):
    """At the start of u, the last completed packet second is u-1."""
    if gap <= 0 or seconds != sorted(set(seconds)) or any(s >= end for s in seconds):
        raise ValueError("Invalid contact history")
    groups = []
    for s in seconds:
        if not groups or s - groups[-1][-1] > gap:
            groups.append([])
        groups[-1].append(s)
    moments = []
    for i, g in enumerate(groups):
        ready = g[-1] + 1 + gap
        confirmed = ready < end or (ready == end and stop in ("complete", "truncated"))
        moments.append(
            dict(
                first=g[0],
                last=g[-1],
                seconds=len(g),
                quiet=ready if confirmed else None,
                resumed=groups[i + 1][0] if i + 1 < len(groups) else None,
            )
        )
    return moments
