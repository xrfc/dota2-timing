"""After a far-side handoff fails: spend a TP, change receiver, or stay across the map?"""

from collections import Counter
from math import dist

from dota_items.sources.carry_response_replay import START, STOP

from . import carry_relay as relay
from .carry_defense_choice import compare
from .carry_defense_handoff import find
from .carry_defense_map import freeze
from .carry_defense_trail import reveal
from .carry_exit_farm import accounts
from .carry_exit_window import QUIET, friend_position, local_hits
from .carry_journey_role import identify
from .carry_macro import RADIUS, RESPONSE
from .carry_macro_evidence import Observations
from .carry_relay_camps import stops


def _support(track, source):
    """Retain a verified upstream link only. An unrelated, nearby fight is not a switch."""
    quiet = source["route"]
    if quiet is None:
        return None
    last = quiet - QUIET - 1
    signal = next((a for a in reversed(track.alerts) if a[0] <= last), None)
    if not signal or not local_hits(track, last) or quiet > source["hit"]:
        raise ValueError("Missing prior combat evidence")
    for t in range(signal[0], min(last, signal[0] + RESPONSE) + 1):
        partner = friend_position(track, signal, t)
        point = track.point(t)
        if partner and point and dist(partner, point) <= RADIUS:
            return dict(signal=signal[0], near=t, last=last)
    raise ValueError("Missing prior arrival")


def _case(world, source, episode, targets, people, ledger, until):
    pauses = []
    buildings, towers = {}, {}
    for row in episode.rows:
        t = row["at"]
        view, buildings[t] = freeze(world, row, targets[t], towers)
        pauses.append(dict(view=view, decision=compare(view, episode.plan["ally"])))
    actual = reveal(world, source, episode, targets, buildings, people, towers, ledger, until)
    return dict(
        at=pauses[0]["view"]["at"],
        relay=source["at"],
        hit=source["hit"],
        prior=source["prior"],
        route=source["route"],
        support=_support(world.track, source),
        plan=episode.plan,
        pauses=pauses,
        actual=actual,
    )


def _side(world, previous, events):
    role = previous["role"]
    if not world:
        if previous["index"] or previous["cases"] or previous["summary"]:
            raise ValueError("Activity on an unassigned side")
        return dict(role=role, index=[], cases=[], summary=None)
    index, prompts, contacts = stops(world.track, world.hits[world.track.name], world.boards)
    if index != previous["index"] or len(prompts) != len(previous["cases"]):
        raise ValueError("Rotation evidence changed")
    records, pending = [], []
    for source, (q, origin, prior, end, cause) in zip(previous["cases"], prompts, strict=True):
        people = relay._labels(world, q)
        samples, targets = relay._pauses(world, q, end, cause, origin, contacts, people)
        if (
            source["at"] != q
            or source["hit"] != origin.at
            or source["prior"] != prior
            or samples != source["pauses"]
        ):
            raise ValueError("Handoff evidence changed")
        record, episodes = find(world, source, targets)
        records.append(record)
        for episode in episodes:
            pending.append((source, episode, targets, people))
    # No action, payment or jump after the pause participates in opening the exercise.
    cases = []
    ledger = accounts(world.track, events)["payments"]
    for i, item in enumerate(pending):
        until = pending[i + 1][1].rows[0]["at"] if i + 1 < len(pending) else STOP
        cases.append(_case(world, *item, ledger, until))
    pauses = [p for c in cases for p in c["pauses"]]
    seconds = [p["view"]["at"] for p in pauses]
    ids = [p["id"] for c in cases for p in c["actual"]["money"]["rows"]]
    if sorted(set(seconds)) != seconds or len(ids) != len(set(ids)):
        raise ValueError("Overlapping defense episodes")
    summary = dict(
        rotations=len(index),
        sources=len(records),
        states=Counter(a["status"] for a in records),
        plans=Counter(p["status"] for a in records for p in a["attempts"]),
        cases=len(cases),
        seconds=len(pauses),
        calls=Counter(c["pauses"][0]["decision"]["call"] for c in cases),
    )
    return dict(role=role, index=records, cases=cases, summary=summary)


def from_relay(previous, history, frames, events):
    """The same observer frames are mandatory. A prior report alone cannot price a TP."""
    if (previous.get("version"), previous.get("start"), previous.get("stop")) != (1, START, STOP):
        raise ValueError("Requires the registered relay projection")
    obs = Observations(frames, events)
    roles, names = identify(history, frames, obs.roster)
    teams = []
    for side, role, name in zip(previous["teams"], roles, names, strict=True):
        if role["status"] != side["role"] or (name is not None) != (side["role"] == "qualified"):
            raise ValueError("Position one changed")
        world = None if name is None else relay.observer(obs, frames, events, name)
        teams.append(_side(world, side, events))
    return dict(version=1, start=START, stop=STOP, teams=teams)


def review(history, frames, events):
    return from_relay(relay.review(history, frames, events), history, frames, events)
