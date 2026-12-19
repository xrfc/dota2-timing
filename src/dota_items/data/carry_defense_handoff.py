"""Find a failed, previously supported handoff on a single observed tower and wave."""

from dataclasses import dataclass, field
from math import dist

from .carry_relay_wave import continued, same_tower
from .whole_wave_review import ACCESS


@dataclass(slots=True)
class Episode:
    plan: dict
    rows: list = field(default_factory=list)


def _peer(view, label):
    return next((p for p in view["allies"] if p["label"] == label), None)


def _unfit(peer, wave):
    if not peer:
        return "missing"
    if not peer["ready"]:
        return peer["state"]
    if wave.tower.falling and peer["state"] == "approaching":
        return "not_yet"
    return None


def _start(view, ally):
    peer = _peer(view, ally)
    if not peer or not peer["ready"]:
        raise ValueError("A relay needs an observed receiver")
    return dict(
        at=view["at"],
        ally=ally,
        state=peer["state"],
        gain=peer["gain"],
        eta=view["wave"]["eta"],
        walk=view["direct"]["walk"],
        late=None,
        lost=None,
        cause=None,
        margin=None,
    )


def _received(world, t, members):
    """Do not reinterpret a hit as a different task just because the victim vanished."""
    b = world.boards[t]
    for name, track in world.people.items():
        here = track.point(t)
        if here and world.hits[name].get(t, {}).get("creep"):
            nearby = {k for k, pos in b.creeps.items() if dist(here, pos) <= ACCESS}
            if nearby and nearby <= members:
                return True
    return False


def _closing(plan, opened, reason):
    if opened:
        return "opened"
    if reason == "received":
        return reason
    if plan["lost"] is None:
        return "kept"
    if reason == "restored":
        return "restored"
    if plan["late"] is None:
        return "walk"
    return "separate"


def find(world, source, targets):
    """Open at the first coexistence of both conditions, never at a later action.

    Shadow the *old* receiver when a different ally takes over immediately.
    Keep following the old cohort by intersection, never by transitive proximity.
    Only a new split after a reset can open another nonoverlapping episode.
    """
    attempts, episodes = [], []
    plan = active = previous = None
    cohort = served = frozenset()
    has_split = False
    missing = 0

    def close(t, reason):
        attempts.append(
            dict(
                **plan,
                end=t,
                reason=reason,
                status=_closing(plan, active, reason),
                opened=active.rows[0]["at"] if active else None,
            )
        )

    for row in source["pauses"]:
        view, choice = row["view"], row["decision"]
        t = view["at"]
        wave = targets[t].wave
        slack = choice["clocks"]["1"]["leave"]
        assigned = choice["call"] == "split"
        has_split |= assigned
        linked = wave and wave.tower and wave.eta is not None
        if assigned and not linked:
            missing += 1
        received = False
        if previous:
            same = cohort if plan else previous.members
            received = _received(world, t - 1, same)
            if received:
                served |= same
            served = continued(world.boards[t - 1], world.boards[t], served)
        else:
            served = frozenset()
        if plan:
            reset = None
            if received:
                reset = "received"
            elif not linked:
                reset = "clock"
            elif not same_tower(previous.tower, wave.tower):
                reset = "tower"
            else:
                cohort = continued(world.boards[t - 1], world.boards[t], cohort) & wave.members
                if wave.key not in cohort:
                    reset = "cohort"
            if reset is None:
                why = _unfit(_peer(view, plan["ally"]), wave)
                if plan["lost"] is not None and not why:
                    reset = "restored"
                elif active and (slack is None or slack >= 0):
                    reset = "unknown" if slack is None else "walk"
                elif not why and assigned and choice["ally"] != plan["ally"]:
                    reset = "reassigned"
            if reset:
                close(t, reset)
                plan = active = None
        if not plan and assigned and linked and not served & wave.members:
            plan = _start(view, choice["ally"])
            cohort = wave.members
            if _peer(view, plan["ally"])["previous"] is not None:
                served |= cohort
                close(t, "received")
                plan = None
        previous = wave
        if not plan:
            continue
        if slack is not None and slack < 0 and plan["late"] is None:
            plan["late"] = t
        why = _unfit(_peer(view, plan["ally"]), wave)
        if not why:
            continue
        if plan["lost"] is None:
            plan.update(lost=t, cause=why, margin=slack)
        if slack is not None and slack < 0:
            if not active:
                active = Episode(plan.copy())
                episodes.append(active)
            active.rows.append(dict(at=t, view=view, reason=why, gap=slack, cohort=cohort))
    if plan:
        close(source["pauses"][-1]["view"]["at"] + 1, "end")
    status = (
        "opened" if episodes else "none" if not has_split else "clock" if not attempts else "unmet"
    )
    return dict(
        at=source["at"],
        hit=source["hit"],
        route=source["route"],
        status=status,
        missing=missing,
        attempts=attempts,
    ), episodes
