"""From the original support alerts to visible disengagement and the next payment."""

from collections import Counter

from dota_items.sources.carry_response_replay import START, STOP

from .carry_exit_actions import BURST, LOW_HP, choose, danger, observe
from .carry_exit_context import freeze
from .carry_exit_evidence import strikes, visible_losses
from .carry_exit_farm import accounts, route
from .carry_exit_window import HORIZON, QUIET, TEST_GAPS, bouts, entry, limit
from .carry_journey_map import Track
from .carry_journey_role import identify
from .carry_macro_evidence import Observations
from .carry_response import review as response


def pause(track, frames, hits, signal, t):
    view = freeze(track, frames, hits, signal, t)
    return dict(**view, choice=choose(view))


def _runs(pauses):
    periods = []
    for view in pauses:
        choice = view["choice"]
        key = (choice["call"], choice["risk"], choice["unavailable"])
        if not periods or key != (
            periods[-1]["call"],
            periods[-1]["risk"],
            periods[-1]["unavailable"],
        ):
            periods.append(dict(start=view["at"], call=key[0], risk=key[1], unavailable=key[2]))
        periods[-1]["last"] = view["at"]
    return periods


def _warnings(pauses, *, low_hp=LOW_HP, burst=BURST):
    """Require a second observed risk pause to flag persistent exposure. Do not backdate."""
    spans = []
    for p in pauses:
        if danger(p, low_hp=low_hp, burst=burst) in (None, "missing"):
            continue
        t = p["at"]
        if not spans or t > spans[-1]["last"] + 1:
            spans.append(dict(first=t, confirmed=None, free=None))
        warning = spans[-1]
        warning["last"] = t
        if t > warning["first"]:
            if warning["confirmed"] is None:
                warning["confirmed"] = t
            if not p["choice"]["unavailable"] and warning["free"] is None:
                warning["free"] = t
    return spans


def stress(pauses, actions):
    """Change thresholds only. Neither an additional sample nor a recalibration."""
    variants = []
    for hp, loss in ((30, 25), (LOW_HP, BURST), (40, 15)):
        alarms = _warnings(pauses, low_hp=hp, burst=loss)
        variants.append(
            dict(
                hp=hp,
                loss=loss,
                spans=[[w["confirmed"], w["last"]] for w in alarms if w["confirmed"] is not None],
            )
        )
    motion = {}
    for kind in ("cover", "chase"):
        base = set()
        strict = set()
        for row in actions:
            t = row["at"]
            for clue in row["clues"]:
                if clue["kind"] != kind:
                    continue
                base.add(t)
                if kind == "cover":
                    passes = clue["home_gain"] >= 300 and t - clue["threat"] <= 3
                else:
                    passes = min(clue["away"], clue["advance"]) >= 300
                if passes:
                    strict.add(t)
        motion[kind] = dict(base=sorted(base), strict=sorted(strict))
    return dict(alerts=variants, motion=motion)


def _timing(group, rows, warnings, available):
    """Measure later action only while a sustained warning is still visible in this bout."""
    active = [r for r in rows if group["first"] <= r["at"] <= group["last"]]
    direct = [r["at"] for r in active if r["hits"].get("incoming") or r["hits"].get("outgoing")]
    sent = [r["at"] for r in active if r["hits"].get("outgoing")]
    group.update(
        first_direct=direct[0] if direct else None,
        last_direct=direct[-1] if direct else None,
        last_outgoing=sent[-1] if sent else None,
    )
    previous = group["first"]
    matches = []
    for w in warnings:
        if w["first"] > group["last"] or w["last"] < previous:
            continue
        # A warning may span a resumption. Only evidence in this bout counts.
        effective = None if w["confirmed"] is None else max(previous, w["confirmed"])
        if effective is None or effective > group["last"]:
            continue
        until = min(w["last"], group["last"])
        onward = [t for t in sent if effective < t <= until]
        pursuit = [
            r["at"]
            for r in active
            if effective < r["at"] <= until
            and any(c["kind"] == "chase" and c["hit"] > effective for c in r["clues"])
        ]
        matches.append(
            dict(
                at=effective,
                until=until,
                attacks=onward,
                chase=pursuit,
                same=effective in sent,
                free=next((s for s in range(effective, until + 1) if s in available), None),
            )
        )
    group["warnings"] = matches
    if not direct:
        return "nearby"
    if any(m["chase"] for m in matches):
        return "press_on"
    if any(m["attacks"] for m in matches):
        return "exchange"
    if group["quiet"] is None:
        return "unconfirmed"
    if matches:
        return "eased"
    return "watch"


def _switches(pauses, actions, trail):
    """Compare the visible opportunity with execution, separately for tower, lane and camp.

    A first hit can precede any plausible opportunity. Distances, cooldowns and the other
    jobs that compete for the same time prevent reading the difference as wasted time.
    """
    switches = {}
    for key in ("tower", "creep", "neutral"):
        first_offer = first_hit = first_contact = None
        for p, action in zip(pauses, actions, strict=True):
            if p["at"] < trail["boundary"]:
                continue
            call = p["choice"]
            if first_offer is None and (
                call["call"] == "push" if key == "tower" else key in call["resources"]
            ):
                first_offer = p["at"]
            if first_hit is None and action["hits"].get(key):
                first_hit = p["at"]
            if (
                key != "tower"
                and first_contact is None
                and p["actor"]["near_line" if key == "creep" else "near_wild"]
            ):
                first_contact = p["at"]
        switches[key] = dict(offer=first_offer, contact=first_contact, hit=first_hit)
    return switches


def _case(track, frames, events, signal, old, hits, book):
    arrival = entry(track, signal, old)
    actual = old["actual"]
    at = arrival["at"]
    result = dict(
        entry=arrival,
        approach=dict(
            direction=old["alert"]["choice"]["direction"],
            pattern=actual["pattern"],
            line=actual["line"]["evidence"],
            jumped=actual["motion"]["jumped"],
        ),
    )
    if at is None:
        return dict(**result, study=None)
    end, stop = limit(track, at)
    losses = visible_losses(track, events, signal)
    pauses = [pause(track, frames, hits, signal, s) for s in range(at, end)]
    observed = [observe(track, frames, signal, at, p, hits, losses) for p in pauses]
    contacts = [r["at"] for r in observed if r["hits"].get("local")]
    checks = {str(n): bouts(contacts, end, stop, n) for n in TEST_GAPS}
    groups = [g.copy() for g in checks[str(QUIET)]]
    warnings = _warnings(pauses)
    available = {p["at"] for p in pauses if not p["choice"]["unavailable"]}
    for g in groups:
        g["assessment"] = _timing(g, observed, warnings, available)
    trail = route(track, book, hits, arrival, end, stop, groups)
    return dict(
        **result,
        study=dict(
            end=end,
            stop=stop,
            pauses=pauses,
            actions=observed,
            runs=_runs(pauses),
            warnings=warnings,
            gaps=checks,
            bouts=groups,
            trail=trail,
            switches=_switches(pauses, observed, trail),
            stress=stress(pauses, observed),
        ),
    )


def _book(book, cases):
    """Include only payments referenced by a study, once per team even if clips overlap."""
    keep = set()
    for c in cases:
        if c["study"]:
            trail = c["study"]["trail"]
            keep.update(trail["ids"])
            if trail["later"]:
                keep.update(trail["later"]["first"])
    payments = [p for p in book["payments"] if p["id"] in keep]
    windows = [
        w
        for w in book["windows"]
        if any(p["kind"] != "other" and w["start"] <= p["paid"] < w["end"] for p in payments)
    ]
    return dict(payments=payments, windows=windows)


def _summary(cases):
    active = [c["study"] for c in cases if c["study"]]
    return dict(
        signals=len(cases),
        entries=Counter(c["entry"]["kind"] for c in cases),
        followed=len(active),
        first=Counter(s["bouts"][0]["assessment"] if s["bouts"] else "none" for s in active),
        quiet=sum(bool(s["bouts"]) and s["bouts"][0]["quiet"] is not None for s in active),
        returned=sum(len(s["bouts"]) > 1 for s in active),
    )


def from_response(history, frames, events, previous):
    obs = Observations(frames, events)
    roles, names = identify(history, frames, obs.roster)
    teams = []
    for role, name, side in zip(roles, names, previous["teams"], strict=True):
        if role != side["role"] or side["summary"]["alerts"] != len(side["cases"]):
            raise ValueError("Inconsistent role or signal count")
        cases = []
        ledger = None
        if name is not None:
            track = Track(obs, frames, events, name)
            hits = strikes(track, events)
            book = accounts(track, events)
            for signal, old in zip(track.alerts, side["cases"], strict=True):
                cases.append(_case(track, frames, events, signal, old, hits, book))
            ledger = _book(book, cases)
        elif side["cases"]:
            raise ValueError("No confirmed position one for these cases")
        teams.append(dict(role=role, summary=_summary(cases), cases=cases, ledger=ledger))
    return dict(version=1, start=START, stop=STOP, horizon=HORIZON, quiet=QUIET, teams=teams)


def review(history, frames, events):
    return from_response(history, frames, events, response(history, frames, events))
