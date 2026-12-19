"""After rotating into the jungle, should the carry collect the next wave?"""

from collections import Counter
from math import dist

from dota_items.sources.carry_response_replay import START, STOP

from .carry_exit_evidence import strikes
from .carry_exit_farm import accounts
from .carry_journey_map import Track
from .carry_journey_role import identify
from .carry_macro_evidence import Observations
from .carry_relay_camps import separation, stops
from .carry_relay_choice import compare
from .carry_relay_context import Boards, World, freeze
from .carry_relay_trail import reveal
from .carry_relay_wave import continued
from .carry_routes import review as previous_review


def observer(obs, frames, events, name):
    members = {
        n: Track(obs, frames, events, n)
        for n, p in obs.roster.items()
        if p.observer_team == obs.roster[name].observer_team
    }
    return World(
        frames,
        members[name],
        members,
        {n: strikes(tr, events) for n, tr in members.items()},
        Boards(frames, members[name].team),
    )


def _labels(world, t):
    here = world.track.point(t)

    def order(name):
        point = world.people[name].point(t)
        return (dist(here, point) if point else float("inf"), point, name)

    return {
        n: i for i, n in enumerate(sorted(set(world.people) - {world.track.name}, key=order), 1)
    }


def _link(previous, at):
    # Only the prior contact is referenced. No future outcome or money from that episode.
    rows = [c["at"] for c in previous["cases"] if at in c["actual"]["zone"]["hits"]["neutral"]]
    if len(rows) > 1:
        raise ValueError("Prior route was not unique")
    return rows[0] if rows else None


def _pauses(world, start, end, reason, origin, contacts, labels):
    rows = []
    targets = {}
    second = None
    members = frozenset()
    seq = 0
    for t in range(start, end + int(reason == "battle")):
        if not second and t - 1 in contacts and separation(origin, contacts[t - 1]):
            second = contacts[t - 1]
        scene, target = freeze(world, t, origin, second, labels)
        wave = target.wave
        if wave:
            if members:
                members = continued(world.boards[t - 1], world.boards[t], members) & wave.members
            if not members:
                seq += 1
                members = wave.members
            scene["wave"]["number"] = seq
        else:
            members = frozenset()
        rows.append(dict(view=scene, decision=compare(scene)))
        targets[t] = target
    return rows, targets


def _case(world, previous, prompt, contacts, ledger):
    start, origin, prior, end, reason = prompt
    labels = _labels(world, start)
    pauses, targets = _pauses(world, start, end, reason, origin, contacts, labels)
    if not pauses or pauses[0]["view"]["at"] != origin.at + 1:
        raise ValueError("Invalid farm decision clock")
    actual = reveal(world, start, end, reason, origin, contacts, labels, targets, ledger, pauses)
    return dict(
        at=start,
        hit=origin.at,
        prior=prior,
        route=_link(previous, origin.at),
        pauses=pauses,
        actual=actual,
    )


def _side(world, previous, events):
    if not world:
        return dict(role=previous["role"], index=[], summary=None, cases=[])
    hits = world.hits[world.track.name]
    index, prompts, contacts = stops(world.track, hits, world.boards)
    ledger = accounts(world.track, events)["payments"]
    cases = [_case(world, previous, p, contacts, ledger) for p in prompts]
    pauses = [p for c in cases for p in c["pauses"]]
    seconds = [p["view"]["at"] for p in pauses]
    ids = [p["id"] for c in cases for p in c["actual"]["money"]["rows"]]
    if sorted(set(seconds)) != seconds or len(ids) != len(set(ids)):
        raise ValueError("A pause or payment appears twice")
    summary = dict(
        hits=len(index),
        states=Counter(r["state"] for r in index),
        points=len(cases),
        linked=sum(c["route"] is not None for c in cases),
        seconds=len(pauses),
        waves=sum(bool(p["view"]["wave"]) for p in pauses),
        timed=sum(bool(p["view"]["wave"] and p["view"]["wave"]["eta"] is not None) for p in pauses),
        camp=sum(bool(p["view"]["camp"]) for p in pauses),
        allies=sum(bool(p["decision"]["ally"]) for p in pauses),
        all_three=sum(len(p["decision"]["available"]) == 3 for p in pauses),
        calls=Counter(c["pauses"][0]["decision"]["call"] for c in cases),
    )
    return dict(role=previous["role"], index=index, summary=summary, cases=cases)


def from_routes(previous, history, frames, events):
    """Fresh team-visible frames are required. Counts in an old report do not restore routes."""
    if previous.get("version") != 1 or not isinstance(previous.get("teams"), list):
        raise ValueError("Requires the registered, full route projection")
    obs = Observations(frames, events)
    roles, names = identify(history, frames, obs.roster)
    # The upstream projection has no map exactly when neither side has an eligible actor.
    if previous.get("precise") is not any(n is not None for n in names):
        raise ValueError("Requires the registered, full route projection")
    teams = []
    for side, role, name in zip(previous["teams"], roles, names, strict=True):
        if side["role"] != role["status"] or (name is not None) != (role["status"] == "qualified"):
            raise ValueError("Position one changed")
        if name is None and (side["cases"] or side["index"]):
            raise ValueError("Activity on an unassigned side")
        world = None if name is None else observer(obs, frames, events, name)
        teams.append(_side(world, side, events))
    return dict(version=1, start=START, stop=STOP, teams=teams)


def review(history, frames, events):
    return from_routes(previous_review(history, frames, events), history, frames, events)
