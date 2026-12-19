"""Independent checks for local farm, recovery and arrival after allied distress."""

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from math import dist

from dota_items.contracts.numeric import number
from dota_items.sources.carry_journey_replay import START, STOP

from .carry_journey_map import grid
from .carry_macro import PERIOD, RADIUS, RESPONSE, _response, _together
from .carry_macro_evidence import SIDES
from .transition_receipts import RESOURCES, _balance, _qualification, _target

CONTACT_AGE = 6
RESTORE = 5


@dataclass(frozen=True, slots=True)
class Receipt:
    """A packet has exactly one disposition. A contact is not a victim identifier."""

    paid: int
    kind: str
    gold: int
    status: str
    contact: int | None = None
    damage: int | None = None
    front: bool | None = None


def _strikes(track, events):
    """Only positive team-visible hits on a confirmed class. Keep reception order."""
    strikes = defaultdict(list)
    for e in events:
        if (
            e["log_type"] != "DAMAGE"
            or e["attacker_name"] != track.name
            or e["visible_" + SIDES[track.team]] is not True
            or not number(e["value"])
            or e["value"] <= 0
        ):
            continue
        kind = _target(e["target_name"], track.team)
        if kind and _qualification(e, track.team, kind) == "qualified":
            strikes[e["t"], kind].append(e["tick"])
    return strikes


def _link(track, strikes, t, tick, kind, value, status):
    if status != "balanced":
        return Receipt(t, kind, value, status)
    contact = damage = None
    for u in range(t, max(START, t - CONTACT_AGE) - 1, -1):
        if not track.continuous(u, t):
            break
        if kind not in track.rows[u].near:
            continue
        if contact is None:
            contact = u
        if any(hit <= tick for hit in strikes.get((u, kind), ())):
            damage = u
            break
    if contact is None:
        return Receipt(t, kind, value, "unlocated")
    front = track.rows[contact].front is not None if kind == "creep" else None
    return Receipt(t, kind, value, "linked", contact, damage, front)


def _account(track, kind, start, end, boxes):
    rows = [track.rows[t] for t in range(start, end + 1)]
    delta = None
    if rows[0].entity is None or any(r.entity != rows[0].entity for r in rows):
        state = "entity_gap"
    else:
        state, delta = _balance(
            [r.counters.get(kind) for r in rows],
            [p for b in boxes for p in b.payments],
            any(b.invalid_gold for b in boxes),
        )
    return dict(status=state, delta=delta, packets=sum(v for b in boxes for _, v in b.payments))


def reconcile(track, events):
    """Non-overlapping half-open windows. The very last packet second has no closing sample."""
    strikes = _strikes(track, events)
    receipts, windows = [], []
    obs, name = track.obs, track.name
    for start in range(START, STOP - 1, PERIOD):
        end = min(start + PERIOD, STOP - 1)
        status, _ = obs.income(name, start, end)
        window = dict(start=start, end=end, status=status)
        for kind in RESOURCES:
            boxes = obs.payments(name, kind, start, end)
            window[kind] = _account(track, kind, start, end, boxes)
            for t, box in enumerate(boxes, start):
                for tick, value in box.payments:
                    receipts.append(_link(track, strikes, t, tick, kind, value, status))
        windows.append(window)
    for kind in RESOURCES:
        for _, v in obs.payments(name, kind, STOP - 1, STOP)[0].payments:
            receipts.append(Receipt(STOP - 1, kind, v, "truncated"))
    receipts.sort(key=lambda p: p.paid)
    return dict(windows=windows, receipts=[asdict(p) for p in receipts])


def _gain(track, start, last, field):
    """Net change in percent of one unchanged capacity, rounded down."""
    samples = [getattr(track.views[t], field) for t in range(start, last + 1)]
    if last == start or None in samples or len({x[1] for x in samples}) != 1:
        return None
    return int(100 * (samples[-1][0] - samples[0][0]) // samples[0][1])


def _arrival(track, start):
    if start == START:
        return "initial"
    row = track.rows[start - 1]
    if row.entity != track.rows[start].entity:
        return "unknown"
    if row.status in ("dying", "dead"):
        return "respawn"
    if row.position is None or track.views[start - 1].fountain != track.views[start].fountain:
        return "unknown"
    if (
        track.at_home(start - 1)
        or track.obs.life(track.name, start - 1, start) != "no_death_record"
    ):
        return "unknown"
    return "jump" if start in track.breaks else "continuous"


def homes(track):
    visits = []
    for t in track.rows:
        if not track.at_home(t):
            continue
        if (
            visits
            and visits[-1]["last"] == t - 1
            and track.continuous(t - 1, t)
            and track.views[t - 1].fountain == track.views[t].fountain
        ):
            visits[-1]["last"] = t
        else:
            visits.append(dict(start=t, last=t, arrival=_arrival(track, t)))
    for visit in visits:
        start, last = visit["start"], visit["last"]
        gains = {k: _gain(track, start, last, k) for k in ("hp", "mana")}
        recovered = any(v is not None and v >= RESTORE for v in gains.values())
        if visit["arrival"] == "respawn":
            kind = "respawn"
            before = start - 1
            while before > START and track.rows[before].status in ("dead", "dying"):
                before -= 1
            visit["death_confirmed"] = track.obs.life(track.name, before, start) == "death"
        elif visit["arrival"] in ("continuous", "jump") and recovered:
            kind = "refill"
        else:
            kind = "fountain"
        visit.update(kind=kind, **gains)
    return visits


def outcome(track, start, end):
    status, amounts = track.obs.income(track.name, start, end)
    life = track.obs.life(track.name, start, end)
    return dict(start=start, end=end, status=status, amounts=amounts, life=life)


def _shared(track, signal, entry):
    counts = Counter()
    _together(track.obs, signal, track.name, entry, counts)
    ally = next(k for k in ("ally_present", "ally_interrupted", "ally_elsewhere") if counts[k])
    first_hit = None
    if counts["actor_hit_enemy"]:
        # _together confirmed a hit within the initial shared interval. Its first
        # reception after entry is therefore also in that uninterrupted interval.
        t, team, _, opponent, _ = signal
        first_hit = next(
            s
            for s in range(entry, t + RESPONSE)
            if (track.name, opponent) in track.obs.damage.get((team, s), ())
        )
    return dict(
        ally=ally,
        first_hit=first_hit,
        ally_hit_again=bool(counts["ally_hit_again"]) if ally == "ally_present" else None,
        actor_hit_enemy=bool(counts["actor_hit_enemy"]) if ally == "ally_present" else None,
    )


def responses(track, receipts=()):
    result = []
    for signal in track.alerts:
        t, _, _, enemy, point = signal
        pos = track.point(t)
        entry, jumped = None, None
        if pos is None:
            status = "unlocated"
        elif dist(pos, point) <= RADIUS:
            status = "already_near"
        else:
            status, jumped, entry = _response(track.obs, t, track.name, enemy, point)
        shared = None if entry is None else _shared(track, signal, entry)
        on_way = None
        if entry is not None:
            on_way = outcome(track, t, entry)
            on_way["receipts"] = [
                i
                for i, p in enumerate(receipts)
                if p["status"] == "linked" and t <= p["contact"] <= p["paid"] < entry
            ]
        result.append(
            dict(
                signal=t,
                cell=grid(point),
                distance=None if pos is None else round(dist(pos, point)),
                snapshot=None if pos is None else track.context(t),
                status=status,
                jumped=jumped,
                entry=entry,
                shared=shared,
                on_way=on_way,
                before=outcome(track, t - RESPONSE, t),
                after=outcome(track, t, t + RESPONSE),
            )
        )
    return result
