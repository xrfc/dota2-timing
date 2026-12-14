"""Reconcile independently recorded attacks and neutral receipts only at the last reveal."""

from collections import Counter
from dataclasses import asdict

from dota_items.contracts.decision_trace import HORIZONS, DecisionCase

from .attack_credit import Credit, Damage, Death, NeutralOrigin, Stamp, Strike, Unit, review
from .decision_windows import observed_signals

SCHEMA = "synthetic-attack-income/1"


def _unit(target):
    return Unit(*target.entity, target.team, target.kind)


def _strike(origin, signal):
    marker = signal.attack
    at = Stamp(signal.occurred.tick, marker.elapsed, signal.ordinal)
    ranged = marker.method == "ranged_release"
    return Strike(
        origin.binding,
        origin.hero,
        _unit(signal.target),
        marker.sequence,
        "ranged" if ranged else "melee",
        release=at if ranged else None,
        start=None if ranged else at,
    )


def _record_time(row):
    return Stamp(row.at.tick, row.elapsed, row.ordinal)


def _contested_credits(actor, records):
    """Retain rival, well-formed claims. Neither can settle a contested award."""
    slots = {actor.player.player_slot: actor.entity}
    heroes = {actor.entity: actor.player.player_slot}
    claims = {}
    for r in records:
        if r.kind != "credit":
            continue
        candidates = claims.setdefault(r.target, set())
        if (
            slots.setdefault(r.slot, r.hero.entity) != r.hero.entity
            or heroes.setdefault(r.hero.entity, r.slot) != r.slot
            or r.hero.entity in candidates
        ):
            raise ValueError("Duplicate or inconsistent claim identity")
        candidates.add(r.hero.entity)
    return {t for t, owners in claims.items() if len(owners) > 1}


def _references(records):
    """IDs are global within the outcome. Attack sequences have a separate source namespace."""
    rows = {r.id: r for r in records}
    types = {"death": "damage", "credit": "death", "payment": "credit"}
    payments = {}
    parents = {}
    for row in records:
        if row.kind == "damage" or row.parent is None:
            continue
        # A missing witness cannot simultaneously have two incompatible identities.
        expected = (types[row.kind], row.target)
        if parents.setdefault(row.parent, expected) != expected:
            raise ValueError("Conflicting parent identities")
        parent = rows.get(row.parent)
        if parent is not None and (
            parent.kind != types[row.kind]
            or row.target != parent.target
            or _record_time(row) <= _record_time(parent)
        ):
            raise ValueError("Neutral record has a contradictory reference")
        if row.kind == "payment":
            if row.parent in payments or (
                parent is not None and (row.hero, row.slot) != (parent.hero, parent.slot)
            ):
                raise ValueError("Duplicate payment or inconsistent recipient")
            payments[row.parent] = row
    # An absent credit can still be named by a payment. Collect claims over
    # the whole target lifetime, including orphans at *other* receive ticks.
    counts = Counter(r.target for r in payments.values())
    disputed = {target for target, n in counts.items() if n > 1}
    return payments, disputed


def _balances(actor, records, intervals):
    """A matching total is only a guard. The target and credit must come from the packet."""
    checks = {}
    for interval in intervals:
        if interval.entity != actor.entity:
            raise ValueError("Cannot reconcile another incarnation of the hero")
        second = interval.start.second
        actual = Counter()
        for row in records:
            if row.kind == "payment" and row.at.second == second:
                actual[row.at] += row.amount
                if actual[row.at] >= 2**53:
                    raise ValueError("Inexact packet total")
        reported = {r.received: r.gold for r in interval.receipts if r.gold is not None}
        before, after = interval.gold_before, interval.gold_after
        if before is None or after is None:
            status = "missing_counter"
        elif after - before != sum(reported.values()):
            status = "counter_mismatch"
        else:
            status = "matched"
        # Reconcile the category over the full second. Only the claimed tick
        # also needs a complete itemization. Never split a partial tick by amount.
        for stamp, total in actual.items():
            checks[stamp] = status if reported.get(stamp) == total else "packet_mismatch"
    return checks


def _target(result, direct_hits, credits, payments, disputed, checks, contested):
    death = result["death"]["id"]
    credit = credits.get(death)
    pay = payments.get(credit.id) if credit else None
    if death in contested:
        status = "ambiguous_credit"
    elif credit is None:
        status = "missing_credit"
    elif not result["credited_to_player"]:
        status = "other_player"
    elif not pay:
        status = "missing_payment"
    elif pay.target in disputed:
        status = "ambiguous_payment"
        pay = None
    else:
        status = checks.get(pay.at, "missing_interval")
    return {
        "death_id": death,
        "credit_id": credit.id if credit else None,
        "payment_id": pay.id if pay else None,
        "balance": status,
        "gold": pay.amount if status == "matched" else None,
        "lethal_sequence": direct_hits.get(result["death"]["lethal_damage_id"]),
        "credited_sequence": result["linked_sequence"],
    }


def _verified_amounts(case, targets, records):
    """Count only payments whose whole receiving interval has closed by this endpoint."""
    by_id = {r.id: r for r in records}
    frames = case.results.trace.frames
    for span in HORIZONS:
        end = frames[min(span, len(frames) - 1)].actor
        known = observed_signals(case.action.trace, end) if case.action else ()
        shots = {s.attack.sequence for s in known if s.attack is not None}
        paid = [
            t
            for t in targets
            if t["gold"] is not None and by_id[t["payment_id"]].at.second < end.second
        ]
        confirmed = sum(t["gold"] for t in paid)
        if confirmed >= 2**53:
            raise ValueError("Inexact sum of verified receipts")
        yield {
            "span": span,
            "confirmed_gold": confirmed or None,
            "linked_gold": sum(t["gold"] for t in paid if t["credited_sequence"] in shots) or None,
        }


def neutral_income(case: DecisionCase):
    """One row per observed death. Exclude unbound payments from per-target amounts only."""
    if type(case) is not DecisionCase or case.results is None or not case.results.neutral_records:
        raise ValueError("Neutral attribution needs an independent outcome source")
    actor = case.point.actor
    origin = NeutralOrigin(
        case.point.case_id,
        actor.player,
        Unit(*actor.entity, actor.player.observer_team, "hero"),
        Stamp(actor.tick, 0),
    )
    signals = case.action.trace.signals if case.action else ()
    strikes = tuple(_strike(origin, s) for s in signals if s.attack is not None)
    records = sorted(case.results.neutral_records, key=_record_time)
    payments, disputed = _references(records)
    conflict = _contested_credits(actor, records)
    checks = _balances(actor, records, case.results.neutral_intervals)
    damage, deaths, credits = [], [], []
    binding = origin.binding
    for row in records:
        at = _record_time(row)
        if row.kind == "payment":
            continue
        target = _unit(row.target)
        if row.kind == "damage":
            damage.append(
                Damage(binding, row.id, _unit(row.hero), target, at, row.amount, row.parent)
            )
        elif row.kind == "death":
            deaths.append(Death(binding, row.id, target, at, row.parent))
        elif row.target not in conflict:
            credits.append(Credit(binding, row.parent, target, _unit(row.hero), row.slot, at))
    review_rows = review(
        origin, strikes=strikes, damage=tuple(damage), deaths=tuple(deaths), credits=tuple(credits)
    )
    by_death = {r.parent: r for r in records if r.kind == "credit" and r.target not in conflict}
    contested = {r.id for r in records if r.kind == "death" and r.target in conflict}
    # The damage log can name the lethal hit even when the independent credit
    # is absent. The legacy L6 gate still applies to any per-shot earnings.
    direct_hits = {
        hit: attack["strike"]["sequence"]
        for attack in review_rows["attacks"]
        for hit in attack["damage_ids"]
    }
    targets = [
        _target(t, direct_hits, by_death, payments, disputed, checks, contested)
        for t in review_rows["targets"]
    ]
    return {
        "schema": SCHEMA,
        "records": [asdict(r) for r in records],
        "targets": targets,
        "windows": list(_verified_amounts(case, targets, records)),
    }
