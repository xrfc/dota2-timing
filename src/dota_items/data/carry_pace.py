"""Position-one pace over an entire observer window, independent of which prompts fired."""

from dota_items.sources.carry_response_replay import START, STOP

from . import carry_defense, carry_exit, carry_relay, carry_response, carry_routes
from .carry_journey_role import identify
from .carry_macro_evidence import Observations
from .carry_pace_activity import observe
from .carry_pace_clock import book
from .carry_pace_decisions import align
from .carry_pace_intervals import account


def _reconcile(ledger, exits, routes, relays, defenses):
    """A historical decision may refer to a payment, but cannot add another payment."""

    def compare(packet):
        i = packet.get("id")
        if type(i) is not int or not 0 <= i < len(ledger["payments"]):
            raise ValueError("Invalid prior receipt reference")
        original = ledger["payments"][i]
        if any(k not in packet or packet[k] != v for k, v in original.items()):
            raise ValueError("Different prior receipt")

    if exits["ledger"] != carry_exit._book(ledger, exits["cases"]):
        raise ValueError("Different prior receipt sequence")
    for stage in (routes, relays, defenses):
        for c in stage["cases"]:
            for p in c["actual"]["money"]["rows"]:
                compare(p)


def _side(world, events, role, response, exits, routes, relays, defenses):
    stages = response, exits, routes, relays, defenses
    if any(s["role"] != role for s in stages[:2]) or any(
        s["role"] != role["status"] for s in stages[2:]
    ):
        raise ValueError("Different position-one observer")
    if world is None:
        if any(s["cases"] for s in stages) or role["status"] == "qualified":
            raise ValueError("Work assigned to an unknown player")
        return dict(role=role, timeline=None)
    ledger = book(world.track, events)
    _reconcile(ledger, exits, routes, relays, defenses)
    links = align(world, *(s["cases"] for s in stages))
    rows = observe(world, links)
    report = account(world.track, rows, ledger)
    return dict(
        role=role,
        timeline=dict(
            ledger=ledger,
            rows=rows,
            visits=links.visits,
            coverage=dict(
                alerts=len(response["cases"]),
                arrivals=exits["summary"]["followed"],
                routes=len(routes["cases"]),
                rotations=len(relays["cases"]),
                splits=sum(
                    any(row["stage"] == "relay" and row["call"] == "split" for row in r["pauses"])
                    for r in rows
                ),
                defenses=len(defenses["cases"]),
            ),
            **report,
        ),
    )


def chain(history, frames, events):
    """Build all decisions from the same frames. No stitching of different exercises."""
    if any(frame.get("objectives") is None for frame in frames.values()):
        # A journey-only frame lacks the tower review. Empty visible goals and
        # an unrecorded channel are different observations.
        raise ValueError("Missing objective observations")
    responses = carry_response.review(history, frames, events)
    exits = carry_exit.from_response(history, frames, events, responses)
    routes = carry_routes.with_map(exits, history, frames, events)
    relays = carry_relay.from_routes(routes, history, frames, events)
    defenses = carry_defense.from_relay(relays, history, frames, events)
    return responses, exits, routes, relays, defenses


def review(history, frames, events, *, require_defense=None):
    stages = chain(history, frames, events)
    if require_defense is not None and stages[-1] != require_defense:
        raise ValueError("Different defense projection")
    obs = Observations(frames, events)
    roles, names = identify(history, frames, obs.roster)
    teams = []
    for role, name, *prior in zip(roles, names, *(s["teams"] for s in stages), strict=True):
        world = carry_relay.observer(obs, frames, events, name) if name is not None else None
        teams.append(_side(world, events, role, *prior))
    return dict(version=1, start=START, stop=STOP, teams=teams)
