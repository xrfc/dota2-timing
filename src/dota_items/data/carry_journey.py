"""Anonymous position-one review, covering every observed second from 10:00 through 24:59."""

from collections import Counter, defaultdict
from math import dist

from dota_items.sources.carry_journey_replay import START, STOP

from .carry_journey_context import bookmarks, explain, phases
from .carry_journey_map import AREA, Track
from .carry_journey_proof import homes, reconcile, responses
from .carry_journey_role import identify
from .carry_macro_evidence import Observations
from .transition_receipts import RESOURCES

QUIET = 10
WATCH = 3


def _combat(track, t):
    records = track.obs.damage.get((track.team, t), ())
    return dict(
        incoming=sum(victim == track.name for _, victim in records),
        outgoing=sum(source == track.name for source, _ in records),
    )


def _spans(track, homes, contacts, hits):
    """A complete partition, including brief sightings and every non-playing second."""
    here = {t: i for i, visit in enumerate(homes) for t in range(visit["start"], visit["last"] + 1)}
    spans = []
    for t, row in track.rows.items():
        tags = dict(
            status=row.status,
            near=sorted(row.near),
            battle=any(hits[t].values()),
            visit=here.get(t),
        )
        if not spans or track.breaks.get(t) in ("identity", "jump") or spans[-1]["tags"] != tags:
            spans.append(dict(start=t, end=t + 1, tags=tags, linked=0))
        else:
            spans[-1]["end"] = t + 1
        spans[-1]["linked"] += len(contacts.get(t, ()))
    if sum(s["end"] - s["start"] for s in spans) != STOP - START:
        raise ValueError("Incomplete journey")
    return spans


def _moments(track, receipts, visits, signals):
    """Preserve simultaneous evidence. A payment can belong to only one stage."""
    contacts = defaultdict(list)
    for i, payment in enumerate(receipts):
        if payment["status"] == "linked":
            contacts[payment["contact"]].append(i)
    arrivals = {r["entry"]: i for i, r in enumerate(signals) if r["entry"] is not None}
    at_home = {v["start"]: i for i, v in enumerate(visits)}
    hits = {t: _combat(track, t) for t in track.rows}
    spans = _spans(track, visits, contacts, hits)
    sights = {
        s["start"]: s["tags"]["near"]
        for s in spans
        if s["tags"]["near"] and s["end"] - s["start"] >= WATCH and not s["linked"]
    }
    moments = []
    for t, row in track.rows.items():
        if row.position is None:
            continue
        links = contacts.get(t, [])
        farm = sorted({receipts[i]["kind"] for i in links})
        arrival, visit = arrivals.get(t), at_home.get(t)
        seen = sights.get(t, [])
        if arrival is not None:
            kind = "support" if signals[arrival]["shared"]["actor_hit_enemy"] else "approach"
        elif visit is not None:
            kind = visits[visit]["kind"]
        elif farm:
            kind = farm[0] if len(farm) == 1 else "mixed"
        elif any(hits[t].values()):
            kind = "combat"
        elif seen:
            kind = "sighting"
        else:
            continue
        moments.append(
            dict(
                kind=kind,
                start=t,
                last=t,
                farm=farm,
                receipts=links,
                visit=visit,
                response=arrival,
                seen=seen,
                **hits[t],
            )
        )
    return spans, moments


def _combine(track, prior, current):
    if prior["kind"] != current["kind"] or current["kind"] not in (*RESOURCES, "mixed", "combat"):
        return False
    t = current["start"]
    if t - prior["last"] > QUIET or not track.continuous(prior["last"], t):
        return False
    # A loop outside the old area or a change of location deserves a new question.
    for origin in {prior["start"], prior["last"]}:
        pos = track.point(origin)
        if any(dist(pos, track.point(s)) > AREA for s in range(prior["last"], t + 1)):
            return False
    return True


def _stages(track, moments, receipts):
    stages = []
    for point in moments:
        if not stages or not _combine(track, stages[-1], point):
            stages.append(point)
            continue
        active = stages[-1]
        active["last"] = point["last"]
        active["receipts"].extend(point["receipts"])
        for key in ("incoming", "outgoing"):
            active[key] += point[key]
    expected = [i for i, r in enumerate(receipts) if r["status"] == "linked"]
    if sorted(i for s in stages for i in s["receipts"]) != expected:
        raise ValueError("Resource payment lost or assigned twice")
    return stages


def _journey(track, events):
    ledger = reconcile(track, events)
    receipts = ledger["receipts"]
    visits, signals = homes(track), responses(track, receipts)
    spans, moments = _moments(track, receipts, visits, signals)
    stages = _stages(track, moments, receipts)
    explain(track, stages, signals, receipts, visits)
    return dict(
        coverage=track.coverage(),
        ledger=ledger,
        payments=Counter(r["status"] for r in receipts),
        visits=visits,
        signals=signals,
        spans=spans,
        stages=stages,
        bookmarks=bookmarks(stages),
        phases=phases(stages, receipts, signals),
    )


def review(history, frames, events):
    obs = Observations(frames, events)
    proofs, names = identify(history, frames, obs.roster)
    teams = []
    for role, name in zip(proofs, names, strict=True):
        route = None if name is None else _journey(Track(obs, frames, events, name), events)
        teams.append(dict(role=role, route=route))
    return dict(version=1, start=START, stop=STOP, teams=teams)
