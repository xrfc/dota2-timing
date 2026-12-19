"""Index every observed neutral hit. Seeing a spawner is not proof that a camp is up."""

from dataclasses import dataclass
from math import dist

from dota_items.sources.carry_response_replay import START, STOP

from .carry_exit_window import local_hits
from .carry_journey_map import AREA
from .carry_macro import PERIOD
from .whole_wave_review import ACCESS


@dataclass(frozen=True, slots=True)
class Pack:
    at: int
    point: tuple
    members: frozenset
    site: tuple | None
    ambiguous: bool = False


def _site(b, point):
    nearby = [p for p in b.sites if dist(p, point) <= ACCESS]
    return nearby[0] if len(nearby) == 1 else None


def _pack(b, t, point):
    site = _site(b, point)
    group = frozenset(
        k
        for k, p in b.wild.items()
        if dist(point, p) <= ACCESS or (site is not None and _site(b, p) == site)
    )
    return Pack(t, point, group, site)


def tapped(b, t, here):
    near = {k: p for k, p in b.wild.items() if dist(here, p) <= ACCESS}
    if not near:
        return None
    pack = _pack(b, t, min(near.values(), key=lambda p: (dist(here, p), p)))
    if near.keys() <= pack.members:
        return pack
    # Damage has a class, not a victim identity. Do not pick between two nearby groups.
    return Pack(t, pack.point, frozenset(near), None, True)


def separation(origin, pack):
    """Stable spawners are stronger evidence than two separated visible clusters."""
    if origin.ambiguous or pack.ambiguous or origin.members & pack.members:
        return None
    if origin.site is not None and pack.site is not None:
        return "sites" if origin.site != pack.site else None
    return "apart" if dist(origin.point, pack.point) > AREA else None


def options(b, t, here, origin):
    """Find a real, visible next group. Never use a refresh schedule or hidden neutrals."""
    extra = []
    used = set()
    current = []
    for p in sorted(b.wild.values(), key=lambda p: (dist(here, p), p)):
        pack = _pack(b, t, p)
        if basis := separation(origin, pack):
            if not used.intersection(pack.members):
                extra.append((pack, basis))
                used.update(pack.members)
        elif origin.members & pack.members or (
            origin.site is not None and origin.site == pack.site
        ):
            current.append(pack)
    return extra, (current[0] if current else None)


def _prior(track, hits, t):
    """One witnessed approach from elsewhere. No need for a payment or subsequent clear."""
    start = max(START, t - PERIOD)
    last = None
    for s in range(t - 1, start - 1, -1):
        if not track.continuous(s, t):
            break
        gap = dist(track.point(s), track.point(t))
        if gap <= AREA:
            continue
        if last is None:
            last = dict(at=s, kind="move", distance=round(gap))
        kinds = [k for k in ("creep", "neutral", "tower") if hits.get(s, {}).get(k)]
        if local_hits(track, s):
            kinds.append("fight")
        if kinds:
            return dict(at=s, kind=kinds[0] if len(kinds) == 1 else "mixed", distance=round(gap))
    return last


def segment(track, at, alerts):
    until = min(at + PERIOD, STOP)
    for t in range(at, until):
        if t in track.breaks:
            return t, track.breaks[t]
        if t in alerts:
            return t, "alert"
        if local_hits(track, t):
            # Incoming damage after sampling t is only known on the next frame.
            return t, "battle"
    return until, "complete" if until == at + PERIOD else "truncated"


def stops(track, hits, boards):
    """One nonoverlapping clock for each rotation. Subsequent groups stay inside that clock."""
    index, choices, contacts = [], [], {}
    alerts = {a[0] for a in track.alerts}
    previous = None
    through = START
    for t in sorted(hits):
        if not hits[t].get("neutral"):
            continue
        row = dict(at=t)
        index.append(row)
        here = track.point(t)
        if here is None:
            row["state"] = "missing"
            continue
        pack = tapped(boards[t], t, here)
        if pack is None:
            row["state"] = "distant"
            continue
        if pack.ambiguous:
            row["state"] = "ambiguous"
            continue
        contacts[t] = pack
        old = previous
        previous = pack
        if (
            old
            and t - old.at <= PERIOD
            and track.continuous(old.at, t)
            and not separation(old, pack)
            and all(dist(track.point(old.at), track.point(s)) <= AREA for s in range(old.at, t + 1))
        ):
            row["state"] = "repeat"
            continue
        if t < through:
            row["state"] = "follow"
            continue
        prior = _prior(track, hits, t)
        q = t + 1
        if prior is None:
            row["state"] = "local"
        elif local_hits(track, t):
            row["state"] = "busy"
        elif q >= STOP:
            row["state"] = "boundary"
        elif q in track.breaks:
            row["state"] = track.breaks[q]
        elif q in alerts:
            row["state"] = "alert"
        else:
            end, reason = segment(track, q, alerts)
            through = end + int(reason == "battle")
            row.update(state="ready", start=q)
            choices.append((q, pack, prior, end, reason))
    return index, choices, contacts
