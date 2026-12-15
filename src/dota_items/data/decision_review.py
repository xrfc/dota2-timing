"""Retrospective facts from a single validated DecisionCase. No choices or forecasts."""

from dataclasses import asdict
from math import dist

from dota_items.contracts.decision_context import Situation
from dota_items.contracts.decision_trace import DecisionCase

from .decision_segments import tower_path
from .decision_trips import WAVE_RADIUS, camp_timing, contest_pairs, excursions, payment_witnesses

# Registered only for the invented practice map. A circle does not imply path access.
_FOUNTAINS = {2: (-6750, -6450), 3: (6750, 6450)}


def _contacts(point, frames):
    """Only registered, disjoint cohorts. Never equate a new visible unit with a wave."""
    if not point.wave or not point.actor.position:
        return []
    return [
        dict(
            second=frame.actor.second,
            units=[asdict(u) for u in frame.units if u.target in frame.wave],
        )
        for frame in frames[1:]
        if frame.wave and set(frame.wave).isdisjoint(point.wave)
    ]


def _cohort(point, sightings, outcome, lane_center, payments):
    """The next observed, separately registered wave near the start of the lane.

    Use simultaneous observations, never the predicted ETA. A broken or partial
    sample cannot certify that the player stayed away for an entire passage.
    """
    targets = set()
    shared = set()
    members_at = {}
    contacts = []
    for row in sightings:
        members = row["units"]
        if not any(
            dist(u["position"], lane_center or point.actor.position) <= WAVE_RADIUS for u in members
        ):
            continue
        seen = {u["target"]["entity"] for u in members}
        # A -> A+B -> B cannot authenticate one continuous wave without
        # a separate cohort ID. Use the same common witness as lane segments.
        if shared and seen.isdisjoint(shared):
            break
        shared = shared & seen if shared else seen
        members_at[row["second"]] = seen
        targets.update(seen)
        a = outcome["samples"][row["second"] - point.actor.second]
        nearby = (
            min(dist(a["position"], u["position"]) for u in members) <= WAVE_RADIUS
            if a["position"] and a["entity"] == point.actor.entity
            else None
        )
        contacts.append((row["second"], nearby))
    if not contacts:
        return None
    start, end = contacts[0][0], contacts[-1][0]
    complete = (
        end - start + 1 == len(contacts)
        and all(v is not None for _, v in contacts)
        and all(
            row["connection"] == "continuous"
            for row in outcome["samples"][1 : end - point.actor.second + 1]
        )
    )
    return dict(
        first=start,
        last=end,
        observations=len(contacts),
        close=any(v for _, v in contacts) if complete else None,
        credited=any(
            e["kind"] == "lane_gold"
            and e["event_id"] in payments
            and tuple(e["target"]["entity"]) in members_at.get(e["end"]["second"], ())
            and e["entity"] == point.actor.entity
            for e in outcome["events"]
        ),
        targets=[list(t) for t in sorted(targets)],
    )


def _relocations(point, sightings, outcome):
    """Only mark a change of area on continuous travel to another observed cohort."""
    first = point.actor
    fountain = _FOUNTAINS[first.player.observer_team]
    home = other = None
    visible = {row["second"]: row["units"] for row in sightings}
    respawn = {e["end"]["second"] for e in outcome["events"] if e["kind"] == "respawn_observed"}
    uninterrupted = first.position is not None
    for row in outcome["samples"]:
        uninterrupted &= row["connection"] in ("initial", "continuous")
        if not (xy := row["position"]) or row["entity"] != first.entity:
            continue
        t = row["second"]
        if home is None and t in respawn and dist(xy, fountain) <= 200:
            home = t
        if (
            uninterrupted
            and other is None
            and dist(first.position, xy) > 1000
            and any(dist(u["position"], xy) <= WAVE_RADIUS for u in visible.get(t, ()))
        ):
            other = t
    return home, other


def _observations(frames):
    """Post-game witnesses only, including single exercises without another wave."""
    identities = {}
    for frame in frames:
        for unit in frame.units:
            target = unit.target
            if identities.setdefault(target.entity, target) != target:
                raise ValueError("Same entity changed team or unit kind")
        yield dict(
            second=frame.actor.second,
            units=[asdict(u) for u in frame.units],
            wave=[asdict(t) for t in frame.wave],
            unit_feed=frame.unit_feed,
        )


def review_facts(case: DecisionCase, situation: Situation, action, outcome):
    """Require the same stage, actor and point for every retrospective comparison."""
    p = case.point
    a = p.actor
    situation.bind(p)
    if (
        action["case_id"] != p.case_id
        or outcome["case_id"] != p.case_id
        or (action["stage"], outcome["stage"]) != ("action", "outcome")
        or action["source_present"] != (case.action is not None)
        or outcome["source_present"] != (case.results is not None)
    ):
        raise ValueError("Mismatched retrospective layers")
    frames = case.results.trace.frames if case.results else ()
    events = action["events"]
    after = outcome["events"]
    observations = list(_observations(frames))
    payments = payment_witnesses(after, observations)
    sightings = _contacts(p, frames)
    home, other = _relocations(p, sightings, outcome)
    new_wave = _cohort(
        p, sightings, outcome, case.results.trace.lane_center if case.results else None, payments
    )
    # An overview can include stops and turns. Only individual continuous
    # runs of the raw positions may warrant a movement cue.
    towards = tower_path(situation.tower, action["positions"])
    tower_change = None
    if len(towards) > 1:
        tower_change = dict(start=towards[0], closest=min(towards), end=towards[-1])
    income = outcome.get("attack_income", {})
    mine = [
        e
        for e in income.get("records", [])
        if e["kind"] == "damage" and tuple(e["hero"]["entity"]) == a.entity
    ]
    sealed_credits = {r["credit_id"] for r in income.get("targets", ())}
    rivals = [
        e
        for e in income.get("records", [])
        if (e["kind"] == "damage" or e["id"] in sealed_credits)
        and tuple(e["hero"]["entity"]) != a.entity
    ]
    attacks = [e for e in events if e["kind"] == "attack_neutral"]
    observed_damage = [e for e in after if e["kind"] == "neutral_damage"]
    rivals.extend(e for e in after if e["kind"] == "competing_damage")
    pairs = list(contest_pairs(attacks, rivals, action, outcome, observations))
    joined = {p["shot"] for p in pairs if p["joined"]}
    shots = [e for e in attacks if e["event_id"] in joined]
    trips = excursions(case, action, outcome, new_wave, sightings, payments)
    contested = {tuple(e["target"]["entity"]) for e in shots}
    # No attack, money, inventory or path is imputed from a near position.
    return dict(
        case_id=p.case_id,
        wave_contacts=sightings,
        next_wave=new_wave,
        trips=trips,
        camp_timing=camp_timing(p, trips, action, outcome),
        contest_pairs=pairs,
        fountain_after_death=home,
        other_area=other,
        tower=tower_change,
        competition=[list(t) for t in sorted(contested)],
        contest_shots=[e["event_id"] for e in shots],
        neutral_damage=sum(e["amount"] for e in mine + observed_damage) or None,
        camp_entered=next(
            (e["end"]["second"] for e in events if e["kind"] == "enter_camp_area"), None
        ),
        attack_observed=attacks[0]["end"]["second"] if attacks else None,
        clear_confirmed=next(
            (e["known"]["second"] for e in after if e["kind"] == "camp_clear"), None
        ),
        return_after_clear=next(
            (
                e["known"]["second"]
                for e in outcome["episodes"]
                if e["phase"] == "return_after_clear"
            ),
            None,
        ),
        exit_safe=None,
        **({"observations": observations} if case.results else {}),
    )
