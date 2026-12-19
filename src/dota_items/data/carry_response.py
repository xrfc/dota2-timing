"""One public exercise and one local review use identical evidence and stopping rules."""

from collections import Counter

from dota_items.sources.carry_response_replay import START, STOP

from .carry_journey import review as journey
from .carry_journey_map import Track
from .carry_journey_role import identify
from .carry_macro_evidence import Observations
from .carry_response_choices import assess, choose
from .carry_response_context import visible_context
from .carry_response_follow import simulate
from .carry_response_mobility import estimate
from .carry_response_route import opportunity, reconstruct


def freeze(track, frames, signal, at):
    """Re-centre on the same teammate, without resetting the original comparison clock."""
    t, team, friend, enemy, _ = signal
    rows = track.obs.samples[friend]
    if not all(
        rows[s].position is not None and rows[s].entity == rows[t].entity for s in range(t, at + 1)
    ):
        raise ValueError("Lost the original teammate")
    point = rows[at].position
    view, towers = visible_context(track, frames, (at, team, friend, enemy, point))
    view["travel"] = estimate(track, frames, at, point, towers)
    view["choice"] = choose(view, t)
    return view


def _changes(track, frames, signal, contact, actual):
    """Recheck a short-farm hypothesis up to the last lane hit or linked receipt."""
    if contact is None or contact["choice"]["direction"] != "brief" or not actual["during"]:
        return []
    t = contact["at"]
    reasons = []
    end = max([actual["during"]["end"], *actual["line"]["hits"]])
    for s in range(t + 1, end + 1):
        rows = track.obs.samples[signal[2]]
        if (
            not track.continuous(t, s)
            or rows[s].position is None
            or rows[s].entity != rows[t].entity
        ):
            reasons.append(dict(at=s, direction="interrupted"))
            break
        view = freeze(track, frames, signal, s)
        direction = view["choice"]["direction"]
        if direction not in ("brief", "approach"):
            trip = view["travel"]["trip"]
            reasons.append(
                dict(
                    at=s,
                    direction=direction,
                    hp=view["ally"]["hp"],
                    severity=view["ally"]["severity"],
                    goals=view["choice"]["goals"],
                    eta=trip["eta"],
                    stress=trip["stress"],
                    remaining=view["choice"]["remaining"],
                    same_hits=actual["line"]["hits"].count(s),
                    later_hits=sum(v > s for v in actual["line"]["hits"]),
                    later_gold=sum(p["gold"] for p in actual["line"]["payments"] if p["at"] > s),
                )
            )
            break
    return reasons


def _case(track, frames, events, signal, original, receipts):
    t = signal[0]
    if t != original["signal"]:
        raise ValueError("Signal shifted since the original journey")
    alert = freeze(track, frames, signal, t)
    op, reason = opportunity(track, signal)
    contact = None if op is None else alert if op == t else freeze(track, frames, signal, op)
    actual = reconstruct(track, frames, events, receipts, signal, original, contact)
    changes = _changes(track, frames, signal, contact, actual)
    pauses = [alert]
    if op is not None and op > t:
        pauses.append(contact)
    tests = [s for v in pauses if (s := simulate(track, frames, signal, v, actual))]
    return dict(
        pursuit=tests,
        alert=alert,
        opportunity=reason,
        contact=contact,
        actual=actual,
        changes=changes,
        assessment=assess(alert, contact, actual, changes),
    )


def _summary(cases):
    return dict(
        alerts=len(cases),
        actions=Counter(x["actual"]["pattern"] for x in cases),
        opportunities=Counter(x["opportunity"] for x in cases),
        evidence=Counter(x["actual"]["line"]["evidence"] for x in cases),
        assessments=Counter(x["assessment"] for x in cases),
    )


def review(history, frames, events):
    previous = journey(history, frames, events)
    obs = Observations(frames, events)
    roles, names = identify(history, frames, obs.roster)
    teams = []
    for role, name, old in zip(roles, names, previous["teams"], strict=True):
        if old["role"] != role or (name is None) != (old["route"] is None):
            raise ValueError("Role disagrees with the original journey")
        cases = []
        if name is not None:
            track = Track(obs, frames, events, name)
            route = old["route"]
            for signal, original in zip(track.alerts, route["signals"], strict=True):
                cases.append(
                    _case(track, frames, events, signal, original, route["ledger"]["receipts"])
                )
        teams.append(dict(role=role, summary=_summary(cases), cases=cases))
    return dict(version=1, start=START, stop=STOP, teams=teams)
