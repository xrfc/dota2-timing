"""Map the two transition slices to one raw chapter ledger, before any verdict.

The original case IDs are local to a prompt. The public ledger instead carries
the source order, absolute clock, unit identities and the observed life segment.
"""

from dataclasses import replace
from math import dist

from dota_items.contracts.decision_case import Camp
from dota_items.contracts.decision_match import CHAPTERS, SITES, Event, Start, clock, site
from dota_items.contracts.decision_trace import AMOUNTS, HORIZONS, DecisionCase
from dota_items.data.decision_case import order_view
from dota_items.data.decision_conditions import skill_state

from . import decision_match_exit as source
from .decision_case import Selection

_INDEX = 4
_ANCHOR = CHAPTERS[_INDEX][1]
_CUTS = frozenset(h + d for h in HORIZONS for d in (0, 1))
# Explicit exercise rosters. A serial number alone never identifies a wave.
_COHORTS = {
    **{(i, 100): ("lane", 100) for i in (341, 342, 343, 345, 346)},
    **{(i, 101): ("lane", 101) for i in (361, 362)},
    **{(i, 102): ("other", 102) for i in (361, 362)},
}


def _cohort(target):
    if target.entity not in _COHORTS:
        raise ValueError("Unregistered departure group member")
    return _COHORTS[target.entity]


def _stamp(row):
    return row.second, row.tick, row.net_tick


def departure_state(s, recorded):
    """Only observations available at the prompt, including earlier enemy sightings."""
    if type(s) is not Start or s.index != _INDEX:
        raise ValueError("Not a departure prompt")
    point = source.observation(Selection(s.player, s.second))
    setup = source.situation(point)
    setup.bind(point)
    who = point.actor
    # A missing landmark has no negative meaning by itself. Explicit tower
    # presence/absence is supplied independently by the starting map state.
    tower = site(s.player, "tower") if recorded["tower"] is True else None
    if (
        who.player != s.player
        or _stamp(who) != clock(s.second)
        or type(recorded["life"]) is not int
        or recorded["life"] != 1
        or recorded["clock"] != list(_stamp(who))
        or recorded["source"] != s.player.source_identity
        or recorded["sites"] != {k: list(site(s.player, k)) for k in SITES}
        or setup.tower != tower
        or point.camp != Camp(9, site(s.player, "camp"), 180)
    ):
        raise ValueError("Mismatched departure profile, clock or geometry")
    units = [
        dict(
            entity=list(u.target.entity),
            kind=u.target.kind,
            team=u.target.team,
            xy=list(u.position),
            hp=u.health,
            batch=_cohort(u.target)[1] if u.target.kind == "lane" else None,
        )
        for u in point.units
    ]
    prior = [
        dict(entity=list(u.target.entity), at=list(_stamp(u)), xy=list(u.position))
        for u in point.last_seen
    ]
    return dict(
        recorded,
        status="alive" if who.position else "missing",
        actor=list(who.entity) if who.entity else None,
        xy=list(who.position) if who.position else None,
        units=units,
        seen=prior,
        batch=_cohort(point.focus)[1] if point.focus else None,
        target=list(point.focus.entity) if point.focus else None,
        health=who.health,
        mana=who.mana,
        hits=who.last_hits,
        ready=point.readiness.attack_ready if point.readiness else None,
        skill={"unknown": None, "met": True, "unmet": False}[skill_state(point)],
        wave_eta=setup.next_wave_eta,
        speed=setup.speed,
        camp_seen=setup.camp_seen,
    )


def _layers(p, commands):
    """Bind each local source before comparing the shared seconds."""
    for t in (_ANCHOR, _ANCHOR + 1):
        s = Selection(p, t)
        point = source.observation(s)
        if point.actor.player != p or _stamp(point.actor) != clock(t):
            raise ValueError("Mismatched departure selection")
        action = source.activity(s)
        results = None if commands else source.results(s)
        DecisionCase(point, action, results)
        # The compact map has only camp 9. Silently dropping another site
        # would allow its last visit to borrow an earlier site's payment.
        for layer in (action, results):
            if layer and (
                layer.trace.camps != (Camp(9, site(p, "camp"), 180),)
                or layer.trace.lane_center != source.lane_center(p)
            ):
                raise ValueError("Unsupported departure geometry")
        if action:
            order_view(point, action.order)
        yield action if commands else results


def _overlap(left, right, commands):
    a, b = left.trace, right.trace
    size = 11 if commands else 31
    if (
        len(a.frames) != size
        or len(b.frames) != size
        or a.frames[1:] != b.frames[:-1]
        or a.camps != b.camps
        or a.lane_center != b.lane_center
    ):
        raise ValueError("Contradictory departure samples")
    if commands:
        if not left.order or replace(left.order, case_id=b.frames[0].case_id) != right.order:
            raise ValueError("Contradictory departure order")
    # The shared interval is open on the left and closed on the right. Only
    # packets already knowable by the first endpoint must occur in both slices.
    # Compare against the scheduled boundary even if its frame is missing.
    # No sample, contact, or completeness claim is created by this bound.
    first, last = b.frames[0].actor.tick, clock(a.frames[-1].actor.second)[1]
    if tuple(e for e in a.signals if e.occurred.tick > first) != tuple(
        e for e in b.signals if e.known.tick <= last
    ):
        raise ValueError("Contradictory departure packets")
    return a.frames + b.frames[-1:], a.signals + tuple(e for e in b.signals if e.known.tick > last)


def _landmark(p, xy):
    return next((k for k in ("lane", "camp", "base", "other") if xy == site(p, k)), None)


def _order(record):
    p = record.player
    if record.target:
        name, batch = _cohort(record.target)
    else:
        name = _landmark(p, record.destination)
        batch = 9 if name == "camp" else 100
    if not name:
        raise ValueError("Unregistered departure destination")
    # The exercise records the local input synchronously. Combat packets
    # below have separate, explicitly recorded receipt and confirmation times.
    at = _stamp(record)
    return Event(
        p,
        _INDEX,
        1,
        1,
        record.kind,
        at,
        at,
        at,
        actor=record.entity,
        target=record.target.entity if record.target else None,
        site=name,
        batch=batch,
        xy=record.destination,
    )


def _packet(signal, frame, life, following):
    kind = {
        "attack": "attack",
        "neutral_damage": "damage",
        "damage_received": "taken",
        "neutral_gold": "payment",
        "lane_gold": "payment",
        "camp_clear": "clear",
        "death": "death",
    }[signal.kind]
    target = signal.target
    where, batch = _cohort(target) if target and target.kind == "lane" else ("camp", 9)
    xy = frame.actor.position
    if target:
        xy = next(u.position for u in frame.units if u.target == target)
    # The compact ledger only has room for a corroborated death. Do not
    # convert a lone log entry into a death, or make it known ahead of its proof.
    if kind == "death" and not (
        following
        and following.actor.status in ("dying", "dead")
        and following.actor.entity == signal.entity
        and following.actor.tick <= signal.known.tick
    ):
        raise ValueError("Unsupported departure death or premature confirmation")
    if (
        not signal.received
        or signal.camp_site not in (None, batch)
        or where == "camp"
        and (not xy or dist(xy, frame.camp.center) > frame.camp.radius)
    ):
        raise ValueError("Unbound departure packet or camp")
    return Event(
        signal.player,
        _INDEX,
        signal.ordinal,
        life,
        kind,
        _stamp(signal.occurred),
        _stamp(signal.received),
        _stamp(signal.known),
        actor=signal.entity,
        target=target.entity if target else None,
        site=where,
        batch=batch,
        value=signal.amount,
        xy=xy,
    )


def _sample(frame, life, born, following):
    a = frame.actor
    p, t = a.player, a.second
    offset = t - _ANCHOR
    ordinal = 1000 + 20 * offset
    if a.tick is None:
        # Only the scheduled gap has a nominal timestamp. No unit or player
        # location is synthesized. The next received sample reveals the hole.
        if following is None:
            return  # No later packet can confirm a terminal hole. The seal stays absent.
        known = _stamp(following.actor)
        yield Event(p, _INDEX, ordinal + 4, life, "gap", clock(t), known, known, value=1)
        return
    if _stamp(a) != clock(t) or a.entity != (100, 7):
        raise ValueError("Unbound departure sample")
    at = _stamp(a)

    def fact(slot, kind, where, xy, amount, target=None, batch=100):
        return Event(
            p,
            _INDEX,
            ordinal + slot,
            life,
            kind,
            at,
            at,
            at,
            actor=a.entity,
            site=where,
            xy=xy,
            value=amount,
            target=target,
            batch=batch,
        )

    if a.position:
        place = _landmark(p, a.position)
        yield fact(0, "position", place, a.position, a.health)
        if offset in _CUTS and a.last_hits is not None:
            yield fact(1, "hits", place, a.position, a.last_hits)
        if born:
            yield fact(2, "spawn", place, a.position, None)
        if place == "base" and a.mana is not None:
            # Even a flat resource trace is retained. The consumer must check
            # life continuity and changes in both resources to claim recovery.
            yield fact(3, "resupply", place, a.position, a.mana)
    elif a.status not in ("dead", "dying"):
        yield fact(4, "gap", None, None, 1)
    # One slot for the first neutral. Additional observations have separate
    # source slots so a disputed victim cannot hide another legal payment.
    neutral_slots = iter((5, *range(11, 20)))
    for u in frame.units:
        target = u.target
        if target in frame.wave:
            name, group = _cohort(target)
            slot = 6 + frame.wave.index(target)
            yield fact(slot, "next", name, u.position, u.health, target.entity, group)
        elif target.kind == "neutral":
            if dist(u.position, frame.camp.center) > frame.camp.radius:
                raise ValueError("Unbound departure camp sighting")
            slot = next(neutral_slots, None)
            if slot is None:
                raise ValueError("Unsupported departure camp roster size")
            yield fact(
                slot, "neutral", "camp", u.position, u.health, target.entity, frame.camp.site
            )
        elif target.kind == "hero" and target.team != p.observer_team:
            yield fact(10, "spot", _landmark(p, u.position), u.position, u.health, target.entity)


def _seals(p, sources, rows):
    for i, layer in enumerate(sources):
        for span in HORIZONS:
            offset = span + i
            end = clock(_ANCHOR + offset)
            if not all((span, k) in layer.trace.complete_channels for k in AMOUNTS | {"death"}):
                continue
            if any(r.occurred <= end and (r.kind == "gap" or r.known > end) for r in rows):
                continue
            # This seals the starting life only, even if the next life has
            # already begun. It does not assign new-life receipts to this one.
            yield Event(p, _INDEX, 9000 + offset, 1, "close", end, end, end, batch=100)


def departure_events(p, commands):
    """One immutable ledger per layer, with stable ordinals across both windows."""
    if type(commands) is not bool:
        raise ValueError("Unknown departure layer")
    first, second = _layers(p, commands)
    if first is second is None:
        return ()
    if first is None or second is None:
        raise ValueError("Inconsistent availability across adjacent departure slices")
    frames, signals = _overlap(first, second, commands)
    rows = [_order(first.order)] if commands else []
    lives = [1]
    for i, frame in enumerate(frames[1:], 1):
        born = frames[i - 1].actor.status == "dead" and frame.actor.status == "located"
        lives.append(lives[-1] + int(born))
        if not commands:
            following = None
            if frame.actor.tick is None:
                following = next((f for f in frames[i + 1 :] if f.actor.tick is not None), None)
            rows.extend(_sample(frame, lives[i], born, following))
    for signal in signals:
        i = signal.occurred.second - _ANCHOR
        following = frames[i + 1] if i + 1 < len(frames) else None
        rows.append(_packet(signal, frames[i], lives[i], following))
    if not commands:
        rows.extend(_seals(p, (first, second), tuple(rows)))
    if len({r.id for r in rows}) != len(rows):
        raise ValueError("Reused departure event identity")
    return tuple(sorted(rows, key=lambda r: (r.known, r.occurred, r.id)))
