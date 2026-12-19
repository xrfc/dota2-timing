"""Anonymous single-replay checks. Two kinds of decisions and fixed farming intervals."""

from collections import Counter, defaultdict
from itertools import pairwise
from math import dist

from dota_items.sources.carry_macro_replay import BUILD, START, STOP

from .carry_macro_evidence import SIDES, Observations
from .review_study_projection import movement

PERIOD = 30
RESPONSE = 20
RADIUS = 1200
SINGLE = ("creep", "neutral")


def _mix(amounts):
    if amounts is None:
        return "unknown"
    paid = [kind for kind in SINGLE if amounts[kind] > 0]
    return "mixed" if len(paid) == 2 else paid[0] if paid else "none"


def _contact_payments(obs, name, start, end, kinds):
    """Receipt seconds with recent visible contact inside this interval, after reconciliation."""
    rows = obs.samples[name]
    result = defaultdict(set)
    for kind in kinds:
        for s, box in enumerate(obs.payments(name, kind, start, end), start=start):
            if box.payments and any(kind in rows[u].near for u in range(max(start, s - 6), s + 1)):
                result[s].add(kind)
    return result


def _after_six(obs, name, t, end, counts):
    """Explore what follows the route observation, never what determines the route."""
    team = obs.roster[name].observer_team
    rows = obs.samples[name]
    seen, paid = set(), set()
    pvp = cut = False
    payments = _contact_payments(obs, name, t + 6, end, SINGLE)
    first = None
    counts["checked"] += 1
    for s in range(t + 1, end):
        row = rows[s]
        if (
            row.entity != rows[t].entity
            or row.position is None
            or dist(rows[s - 1].position, row.position) > 700
        ):
            counts["path_cut"] += 1
            cut = True
            break
        if s < t + 6:
            continue
        hit = any(attacker == name for attacker, _ in obs.damage.get((team, s), ()))
        now = payments.get(s, set())
        seen.update(row.near)
        paid.update(now)
        pvp |= hit
        if first is None and (hit or now):
            kinds = now | ({"hero"} if hit else set())
            first = next(iter(kinds)) if len(kinds) == 1 else "same_second"
    if first is not None:
        counts["first_" + first] += 1
    for kind in SINGLE:
        counts["seen_near_" + kind] += int(kind in seen)
        counts["contact_then_paid_" + kind] += int(kind in paid)
    counts["outgoing_hero_damage"] += int(pvp)
    counts["paid_and_hero_damage"] += int(bool(paid) and pvp)
    counts["any_activity"] += int(bool(paid) or pvp)
    counts["none_before_cut"] += int(cut and not (paid or pvp))
    counts["none_continuous"] += int(not cut and not (paid or pvp))


def _outcome(obs, name, t, h, counts, *, continuation=None):
    status, amounts = obs.income(name, t, t + h)
    life = obs.life(name, t, t + h)
    counts["windows"] += 1
    counts["income_" + status] += 1
    counts["life_" + life] += 1
    if amounts is None or life not in ("death", "no_death_record"):
        return False, amounts, life
    counts["complete"] += 1
    counts["confirmed_" + _mix(amounts)] += 1
    counts["confirmed_deaths"] += int(life == "death")
    if continuation is not None:
        _after_six(obs, name, t, t + h, continuation)
    return True, amounts, life


def _departures(rows):
    """Eligibility and spacing depend only on observations available at the decision."""
    allowed = START
    for t, row in rows.items():
        if t >= allowed and row.front is not None:
            yield t
            allowed = t + PERIOD


def _routes(obs):
    actions, reasons, counts = Counter(), Counter(), defaultdict(Counter)
    later = defaultdict(Counter)
    context = Counter()
    for name, rows in obs.samples.items():
        for t in _departures(rows):
            row = rows[t]
            context["contacts"] += 1
            context["no_enemy_seen"] += int(row.enemies_seen == 0)
            context["visible_neutral_nearby"] += int("neutral" in row.near)
            if t + 6 >= STOP:
                action, reason = "unknown", "truncated"
            else:
                path = [
                    r.position if r.entity == row.entity else None
                    for r in (rows[s] for s in range(t, t + 7))
                ]
                action, reason = movement(path, row.front, obs.camps[t])
            actions[action] += 1
            reasons[reason] += 1
            complete = []
            for h in (20, 30):
                key = f"{action}_{h}"
                ok, _, _ = _outcome(obs, name, t, h, counts[key], continuation=later[key])
                complete.append(ok)
            if all(complete):
                counts["both"][action] += 1
    return dict(
        at_contact=context,
        actions=actions,
        reasons=reasons,
        outcomes=dict(counts),
        after_six=dict(later),
    )


def _leg(obs, name, t, status, amounts):
    """One half-minute with a shared endpoint. A jump or missing sample breaks the path."""
    end = t + PERIOD
    if amounts is None:
        return status
    rows = obs.samples[name]
    points = [rows[s].position for s in range(t, end + 1)]
    if None in points:
        return "not_located"
    if any(dist(a, b) > 700 for a, b in pairwise(points)):
        return "jump"
    kind = _mix(amounts)
    if kind not in SINGLE:
        return kind
    return kind if _contact_payments(obs, name, t, end, (kind,)) else "no_contact"


def _farming(obs):
    legs, transitions, triples, reconciliation = Counter(), Counter(), Counter(), Counter()
    for name in obs.roster:
        series = []
        for t in range(START, STOP, PERIOD):
            status, amounts = obs.income(name, t, t + PERIOD)
            reconciliation[status] += 1
            if amounts is not None:
                reconciliation["paid_" + _mix(amounts)] += 1
            series.append(_leg(obs, name, t, status, amounts))
        legs.update(series)
        for a, b in pairwise(series):
            transitions[f"{a}_to_{b}" if a in SINGLE and b in SINGLE else "unlinked"] += 1
        for a, b, c in zip(series[:-2], series[1:-1], series[2:], strict=True):
            key = f"{a}_{b}_{c}" if all(x in SINGLE for x in (a, b, c)) else "unlinked"
            triples[key] += 1
    return dict(
        interval_seconds=PERIOD,
        reconciliation=reconciliation,
        legs=legs,
        pairs=transitions,
        triples=triples,
    )


def _signals(obs):
    """Freeze the first visible ally position after a received hit. Never use later movement."""
    for team in SIDES:
        allowed = START + 1
        for t in range(START + 1, STOP):
            if t < allowed:
                continue
            for enemy, ally in obs.damage.get((team, t - 1), ()):
                if obs.roster[ally].observer_team != team:
                    continue
                rows = obs.samples[ally]
                if rows[t].position is not None and rows[t - 1].entity == rows[t].entity:
                    yield t, team, ally, enemy, rows[t].position
                    allowed = t + PERIOD
                    break


def _response(obs, t, name, enemy, point):
    """A proximity sample and a later hit on the same opponent are distinct observations."""
    end = t + RESPONSE
    if end >= STOP:
        return "truncated", False, None
    team = obs.roster[name].observer_team
    rows = obs.samples[name]
    original = obs.samples[enemy][t - 1].entity
    entry, jumped = None, False
    for s in range(t + 1, end + 1):
        row = rows[s]
        if row.entity != rows[t].entity or row.position is None:
            return ("near_only" if entry else "interrupted"), jumped, entry
        if entry is None and dist(rows[s - 1].position, row.position) > 700:
            jumped = True
        if dist(row.position, point) <= RADIUS:
            if entry is None:
                entry = s
            if (
                s < end
                and original is not None
                and obs.samples[enemy][s].entity == original
                and (name, enemy) in obs.damage.get((team, s), ())
            ):
                return "near_then_damage", jumped, entry
    return ("near_only" if entry else "not_seen_near"), jumped, entry


def _together(obs, signal, name, entry, counts):
    """Audit the shared interval at the first entry, without credit for a later return."""
    t, team, ally, enemy, point = signal
    friend = obs.samples[ally]
    for s in range(t, entry + 1):
        if friend[s].entity != friend[t].entity or friend[s].status != "located":
            counts["ally_interrupted"] += 1
            return
    if dist(friend[entry].position, point) > RADIUS:
        counts["ally_elsewhere"] += 1
        return
    counts["ally_present"] += 1
    pressure = engagement = False
    original = obs.samples[enemy][t - 1].entity
    for s in range(entry, t + RESPONSE):
        if any(
            line[s].entity != line[t].entity
            or line[s].position is None
            or dist(line[s].position, point) > RADIUS
            for line in (friend, obs.samples[name])
        ):
            break
        if original is None or obs.samples[enemy][s].entity != original:
            break
        hits = obs.damage.get((team, s), ())
        pressure |= (enemy, ally) in hits
        engagement |= (name, enemy) in hits
    counts["ally_hit_again"] += int(pressure)
    counts["actor_hit_enemy"] += int(engagement)
    counts["both_damage_records"] += int(pressure and engagement)


def _resource_order(obs, name, t, entry, amounts, life):
    """Compare receipt and arrival only on complete paths. Neither implies intent."""
    end = t + RESPONSE
    if end >= STOP:
        return "truncated"
    if life != "no_death_record":
        return "life_or_position_gap"
    if amounts is None:
        return "income_unknown"
    rows = obs.samples[name]
    if any(dist(rows[s - 1].position, rows[s].position) > 700 for s in range(t + 1, end + 1)):
        return "jump"
    payments = _contact_payments(obs, name, t, end, rows[t].near)
    if not payments:
        return "neither" if entry is None else "arrival_only"
    if entry is None:
        return "payment_only"
    first = min(payments)
    if first == entry:
        return "same_second"
    return "payment_first" if first < entry else "arrival_first"


def _support(obs):
    candidates = Counter()
    responses = Counter()
    farming = Counter()
    outcomes = Counter()
    together = Counter()
    order = Counter()
    for signal in _signals(obs):
        t, team, ally, enemy, point = signal
        candidates["signals"] += 1
        for name, player in obs.roster.items():
            if player.observer_team != team or name == ally:
                continue
            here = obs.samples[name][t].position
            if here is None:
                candidates["unlocated"] += 1
                continue
            if dist(here, point) <= RADIUS:
                candidates["already_near"] += 1
                continue
            candidates["outside"] += 1
            before = _mix(obs.income(name, t - RESPONSE, t)[1])
            response, jumped, entry = _response(obs, t, name, enemy, point)
            responses[response] += 1
            _, amounts, life = _outcome(obs, name, t, RESPONSE, outcomes)
            if obs.samples[name][t].near:
                order[_resource_order(obs, name, t, entry, amounts, life)] += 1
                together["resource_at_signal"] += 1
                together["from_resource_near"] += int(entry is not None)
                together["from_resource_then_damage"] += int(response == "near_then_damage")
            if entry is not None:
                _together(obs, signal, name, entry, together)
                if jumped:
                    candidates["jump_before_or_at_entry"] += 1
            farming["before_" + before] += 1
            if before not in ("none", "unknown"):
                farming["paid_before_" + response] += 1
                after = _mix(amounts)
                if after not in ("none", "unknown"):
                    farming["paid_both_" + response] += 1
    return dict(
        seconds=RESPONSE,
        radius=RADIUS,
        candidates=candidates,
        responses=responses,
        together=together,
        resource_order=order,
        farming=farming,
        outcomes=outcomes,
    )


def review(frames, events):
    obs = Observations(frames, events)
    return dict(
        schema="carry-macro-replay/2",
        source="single_public_test_replay",
        build=BUILD,
        start=START,
        stop_exclusive=STOP,
        samples=len(frames),
        slots=len(obs.roster),
        position_one="unknown_no_lane_history",
        statuses=Counter(r.status for rows in obs.samples.values() for r in rows.values()),
        camp_geometry=dict(
            observed_seconds=sum(bool(camps) for camps in obs.camps.values()),
            layouts=len(set(obs.camps.values())),
        ),
        farming=_farming(obs),
        lane_contact=_routes(obs),
        support=_support(obs),
    )
