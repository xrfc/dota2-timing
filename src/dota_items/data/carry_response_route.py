"""Reconstruct the response without conflating income, movement or participation."""

from math import dist

from dota_items.contracts.numeric import number
from dota_items.sources.carry_response_replay import CLASSES, START, STOP

from .carry_journey_map import ratio, vitality
from .carry_journey_proof import outcome
from .carry_macro import RADIUS, RESPONSE
from .carry_macro_evidence import SIDES
from .review_study_projection import _explicit
from .transition_receipts import _qualification, _target

EARLY = 3
GAIN = 300
LEAD = 2


def _located(rows, t, s):
    return rows[s].position is not None and rows[t].entity == rows[s].entity


def opportunity(track, signal):
    """A stopping rule. Do not search for an eventual payment or a subsequent fight."""
    t, _, friend, _, point = signal
    ally = track.obs.samples[friend]
    for s in range(t, min(t + RESPONSE, STOP)):
        if not _located(track.rows, t, s) or not _located(ally, t, s):
            return None, "interrupted"
        pos = track.point(s)
        if min(dist(pos, point), dist(pos, ally[s].position)) <= RADIUS:
            return None, "close"
        if track.views[s].resources["creep"]:
            return s, "lane"
    return None, "truncated" if t + RESPONSE >= STOP else "no_lane"


def _motion(track, signal):
    t, _, friend, _, point = signal
    ally = track.obs.samples[friend]
    if track.point(t) is None:
        return dict(
            state="unlocated",
            end=t,
            progress=None,
            fixed=None,
            moving=None,
            prior=None,
            jumped=False,
            samples=[],
        )
    initial = dist(track.point(t), point)
    prior = None
    if t - LEAD >= START and track.continuous(t - LEAD, t):
        prior = round(dist(track.point(t - LEAD), point) - initial)
    status = "complete" if t + RESPONSE < STOP else "truncated"
    end = min(t + RESPONSE, STOP - 1)
    fixed = moving = progress = None
    jumped = False
    together = True
    samples = []
    for s in range(t, end + 1):
        if not _located(track.rows, t, s):
            status = "interrupted"
            end = s
            break
        if s > t and track.breaks.get(s) == "jump" and progress is None:
            jumped = True
        here = track.point(s)
        gap = dist(here, point)
        if progress is None and (gap <= RADIUS or initial - gap >= GAIN):
            progress = s
        if fixed is None and gap <= RADIUS:
            fixed = s
        together = together and _located(ally, t, s)
        live = dist(here, ally[s].position) if together else None
        if moving is None and live is not None and live <= RADIUS:
            moving = s
        samples.append(
            dict(
                at=s,
                fixed=round(gap),
                moving=None if live is None else round(live),
                jump=s > t and track.breaks.get(s) == "jump",
            )
        )
    if initial <= RADIUS:
        status = "on_site"
    return dict(
        state=status,
        end=end,
        progress=progress,
        fixed=fixed,
        moving=moving,
        prior=prior,
        jumped=jumped,
        samples=samples,
    )


def _lane_events(track, events, t, end):
    hits, deaths, casts = [], [], []
    for e in events:
        s = e["t"]
        if (
            not t <= s < end
            or e.get("attacker_name") != track.name
            or e.get("visible_" + SIDES[track.team]) is not True
        ):
            continue
        if e["log_type"] in ("ABILITY", "ITEM"):
            kind = CLASSES.get(e.get("inflictor_name"))
            if (
                kind
                and e.get("attacker_team") in (None, 0, track.team)
                and _explicit(e, "attacker_is_hero", True)
                and _explicit(e, "attacker_is_illusion", False)
            ):
                casts.append(dict(at=s, family=kind))
            continue
        if (
            _target(e.get("target_name"), track.team) != "creep"
            or _qualification(e, track.team, "creep") != "qualified"
        ):
            continue
        if e["log_type"] == "DAMAGE" and number(e["value"]) and e["value"] > 0:
            hits.append(s)
        if e["log_type"] == "DEATH":
            deaths.append(s)
    return hits, deaths, casts


def _cohort(track, frames, at, stop):
    """Keep previously visible bodies distinct. Disappearance is not evidence of death."""
    initial = set(track.views[at].resources["creep"])
    dead = set()
    for s in range(at + 1, stop):
        for row in frames[s]["units"]:
            if (
                row["visibility"].get(SIDES[track.team]) != "visible"
                or row["team"] != 5 - track.team
            ):
                continue
            key = (row["entity_index"], row["entity_serial"])
            if key in initial and type(row["life_state"]) is int and row["life_state"] in (1, 2):
                dead.add(key)
    return dict(initial=len(initial), seen_dead=len(dead))


def _ally_result(track, frames, signal):
    t, team, friend, _, point = signal
    rows = track.obs.samples[friend]
    follow_up = []
    fallen = exit_at = None
    hp = []
    for s in range(t, min(t + RESPONSE + 1, STOP)):
        row = rows[s]
        if row.entity != rows[t].entity:
            break
        if row.status in ("dead", "dying"):
            fallen = s
        if row.position is None:
            break
        if s < t + RESPONSE and any(
            target == friend for _, target in track.obs.damage.get((team, s), ())
        ):
            follow_up.append(s)
        vital = ratio(vitality(frames[s]["heroes"][friend], "health"))
        if vital is not None:
            hp.append(vital)
        if exit_at is None and dist(row.position, point) > RADIUS:
            exit_at = s
    life = track.obs.life(friend, t, t + RESPONSE)
    return dict(
        low=min(hp, default=None), left=exit_at, fallen=fallen, life=life, follow_up=follow_up
    )


def _line(track, frames, events, receipts, signal, motion, op):
    t = signal[0]
    lost = next((r["at"] for r in motion["samples"] if r["moving"] is None), None)
    stop = min(x for x in (motion["end"], motion["fixed"], motion["moving"], lost) if x is not None)
    cut = op if op is not None else t
    linked = (
        [
            p
            for p in receipts
            if p["status"] == "linked"
            and p["kind"] == "creep"
            and cut <= p["contact"] <= p["paid"] < stop
        ]
        if op is not None
        else []
    )
    hits, deaths, casts = _lane_events(track, events, t, motion["end"])
    balance = outcome(track, cut, stop) if cut < stop else None
    evidence = (
        "struck"
        if balance
        and balance["status"] == "balanced"
        and any(p["damage"] is not None and cut <= p["damage"] <= p["paid"] for p in linked)
        else "proximity"
        if linked
        else "none"
    )
    return dict(
        stop=stop,
        lost=lost,
        evidence=evidence,
        cohort=_cohort(track, frames, op, stop) if op is not None else None,
        payments=[
            dict(
                at=p["paid"],
                gold=p["gold"],
                front=p["front"],
                contact=p["contact"],
                hit=p["damage"] if p["damage"] is not None and p["damage"] >= cut else None,
            )
            for p in linked
        ],
        hits=[s for s in hits if cut <= s < stop],
        deaths=[s for s in deaths if cut <= s < stop],
        casts=casts,
        balance=balance,
    )


def _pattern(motion, line, t):
    if motion["state"] in ("unlocated", "on_site"):
        return motion["state"]
    arrived = motion["fixed"] is not None or motion["moving"] is not None
    close = motion["progress"]
    if motion["moving"] is not None and close is not None and close > motion["moving"]:
        close = None  # Approach to the old location after meeting cannot count.
    order = line["payments"] if line["evidence"] == "struck" else []
    if order:
        if close is not None and close < order[0]["at"]:
            return "approach_and_farm" if arrived else "advance_and_farm_outside"
        if close is not None and close == order[0]["at"]:
            return "same_second"
        if arrived:
            return "farm_then_close" if close is not None else "met_during_farm"
        return "farm_seen" if motion["state"] == "complete" else motion["state"]
    if not arrived:
        if motion["state"] != "complete":
            return motion["state"]
        return "advance_no_entry" if close is not None else "outside"
    if close is None:
        return "ally_met"
    if motion["jumped"]:
        return "jump_entry"
    if close <= t + EARLY:
        prior = motion["prior"]
        return "already_heading" if prior is not None and prior >= GAIN else "early_advance"
    return "late_advance"


def _during(track, point, op, end, rate):
    if not track.continuous(op, end):
        return dict(start=op, end=end, continuous=False)
    first = track.point(op)
    last = track.point(end)
    covered = sum(dist(track.point(s), track.point(s + 1)) for s in range(op, end))
    gain = dist(first, point) - dist(last, point)
    return dict(
        start=op,
        end=end,
        continuous=True,
        distance=round(covered),
        gain=round(gain),
        difference=None if rate is None else round(end - op - gain / rate, 1),
    )


def _point_entry(track, signal, at, motion):
    point = track.obs.samples[signal[2]][at].position
    return next(
        (
            s
            for s in range(at, motion["end"] + 1)
            if _located(track.rows, at, s) and dist(track.point(s), point) <= RADIUS
        ),
        None,
    )


def reconstruct(track, frames, events, receipts, signal, original, contact):
    """Only this retrospective layer sees payment records and later damage."""
    t, _, friend, _, _ = signal
    motion = _motion(track, signal)
    if (
        motion["state"] != "on_site"
        and original["status"] != "truncated"
        and motion["fixed"] != original["entry"]
    ):
        raise ValueError("Original fixed-point response changed")
    op = None if contact is None else contact["at"]
    line = _line(track, frames, events, receipts, signal, motion, op)
    during = until_hit = None
    if contact is not None and line["payments"]:
        rate = contact["travel"]["speed"]["reference"]
        point = track.obs.samples[friend][op].position
        during = _during(track, point, op, line["payments"][-1]["at"], rate)
        if line["hits"]:
            until_hit = _during(track, point, op, line["hits"][-1], rate)
    start = next((r for r in motion["samples"] if r["at"] == t + EARLY), None)
    initial = None if start is None else motion["samples"][0]["fixed"] - start["fixed"]
    return dict(
        pattern=_pattern(motion, line, t),
        opening_gain=initial,
        status=original["status"],
        contact_entry=None if op is None else _point_entry(track, signal, op, motion),
        motion=motion,
        line=line,
        during=during,
        until_hit=until_hit,
        ally=_ally_result(track, frames, signal),
        shared=original["shared"],
        income=original["after"],
        prior_income=original["before"],
    )
