"""Per-enemy last-hit evidence in an explicitly copied lane encounter."""

from dota_items.contracts.decision_attack import HERO

from .decision_attack_evidence import checked, confirm_link, health, shots


def _result(reason, status="unknown", **fields):
    return dict(status=status, reason=reason, **fields)


def _lethal(encounter, facts, attacks, changes, by_id):
    """Which observed shot can explain a recorded death? Money is not an input."""
    kills = [r for r in facts if r.kind == "kill"]
    damage = [r for r in facts if r.kind == "damage"]
    if not kills:
        if damage:
            return _result(
                "missing_kill" if any(c["status"] == "zero" for c in changes) else "no_kill"
            )
        if not attacks:
            return _result("no_attack")
        phase = attacks[-1]["phase"]
        if phase in ("cancel", "miss") and len(attacks) == 1:
            return _result(phase, "no")
        return _result("no_damage" if phase == "hit" else phase)
    if len(kills) > 1:
        return _result("duplicate_kill", "conflict")
    kill = kills[0]
    hit = by_id.get(kill.ref)
    if not hit:
        return _result("no_lethal_ref")
    if any(r.occurred > hit.occurred for r in damage):
        return _result("later_damage", "conflict")
    if any(
        r.kind in ("order", "windup", "release", "impact") and r.occurred > kill.occurred
        for r in facts
    ):
        return _result("dead_target", "conflict")
    impact = by_id.get(hit.ref)
    if not impact:
        return _result("no_direct_ref")
    if sum(r.ref == impact.id for r in damage) > 1:
        return _result("repeated_damage", "conflict")
    attack = next(a for a in attacks if impact.id in a["refs"])
    phase = attack["phase"]
    if phase != "hit":
        return _result(phase, "conflict" if phase in ("collision", "reversed") else "unknown")
    released = next(by_id[k] for k in attack["refs"] if by_id[k].kind == "release")
    if hit.actor == HERO and hit.life != encounter.life:
        return _result("life")
    for r in by_id.values():
        if r.occurred > kill.occurred:
            break
        if r.kind == "gap" or r.kind == "replace" and r.target[0] == hit.target[0]:
            return _result(r.kind)
        if hit.actor == HERO and r.kind in ("fall", "respawn") and r.occurred <= released.occurred:
            return _result(r.kind)
    if any(r.kind == "hp" and r.ref not in by_id for r in facts):
        return _result("orphan_hp")
    for c in changes:
        if c["status"] in ("missing_hp", "simultaneous_damage", "hp_time"):
            return _result(c["status"])
        if c["status"] not in ("zero", "alive"):
            return _result(c["status"], "conflict")
        if (c["damage"] == hit.id) != (c["status"] == "zero"):
            return _result("nonlethal", "conflict")
    refs = [*attack["refs"], hit.id, *changes[-1]["readings"], kill.id]
    return _result(
        "own" if hit.actor == HERO else "ally",
        "yes",
        seq=impact.seq,
        actor=list(hit.actor),
        refs=refs,
    )


def _award(facts, by_id):
    awards = [r for r in facts if r.kind == "award"]
    if len(awards) > 1:
        return _result("duplicate_award", "conflict")
    if not awards:
        return _result("no_award")
    if sum(r.kind == "kill" for r in facts) > 1:
        return _result("duplicate_kill", "conflict")
    a = awards[0]
    if a.ref not in by_id:
        return _result("no_kill_ref")
    return _result("own" if a.actor == HERO else "ally", "yes", refs=[a.ref, a.id])


def _payment(encounter, target, rows, facts, by_id, lethal, award, seal):
    """One direct payment for a verified attack. Check collisions before filtering."""
    payments = [r for r in facts if r.kind == "payment"]
    if len(payments) > 1:
        return _result("duplicate_payment", "conflict")
    if award["status"] == "conflict":
        return award
    if lethal["status"] == "conflict":
        return lethal
    if not payments:
        return _result("no_payment", "no" if seal else "unknown")
    paid = payments[0]
    if paid.ref not in by_id:
        return _result("no_award_ref")
    claim = by_id[paid.ref]
    if claim.actor != paid.actor:
        return _result("beneficiary", "conflict")
    if paid.value != claim.value:
        return _result("amount", "conflict")
    if paid.site != "lane" or paid.batch != encounter.batch:
        return _result("site" if paid.site != "lane" else "batch", "conflict")
    if award["status"] != "yes":
        return award
    if lethal["status"] != "yes":
        return lethal
    if list(claim.actor) != lethal["actor"]:
        return _result("killer", "conflict")
    if paid.actor != HERO:
        return _result("ally", "no")
    # A receipt may be learned after death. Test the payment's occurrence,
    # not its delivery, against both life boundaries and replacement.
    for r in rows:
        if r.occurred > paid.occurred:
            break
        if r.kind in ("fall", "respawn", "gap"):
            return _result(r.kind)
        if r.kind == "replace" and r.target[0] == target[0]:
            return _result("replace")
    evidence = [by_id[k] for k in lethal["refs"]]
    if any(r.actor == HERO and r.life != encounter.life for r in (*evidence, claim, paid)):
        return _result("life")
    if not seal:
        return _result("pending")
    *strike, hit, _, kill = evidence
    confirm_link(encounter, target, strike, hit, kill, claim)
    return _result(
        "linked",
        "yes",
        amount=paid.value,
        refs=[*lethal["refs"], claim.id, paid.id, seal.id],
    )


def _target(encounter, target, upstream, rows, attacks, by_id, seal):
    facts = [r for r in rows if r.target == target]
    attempts = [a for a in attacks if any(by_id[k].target == target for k in a["refs"])]
    changes = health(facts)
    lethal = _lethal(encounter, facts, attempts, changes, by_id)
    award = _award(facts, by_id)
    payment = _payment(encounter, target, rows, facts, by_id, lethal, award, seal)
    whole = payment
    if payment["status"] == "yes" and upstream != "ready":
        whole = _result(upstream, "no" if upstream == "far" else "unknown")
    return dict(
        target=list(target),
        upstream=upstream,
        health=changes,
        lethal=lethal,
        award=award,
        payment=payment,
        whole=whole,
    )


def _amount(results, seal):
    positive = [r["amount"] for r in results if r["status"] == "yes"]
    if positive:
        return sum(positive)
    if seal and all(r["status"] == "no" for r in results):
        return 0
    return None


def _snapshot(encounter, rows, step):
    if type(step) is not int or not 0 <= step <= encounter.limit:
        raise ValueError("Outside the attack window")
    end = encounter.at[1] + step
    known = [r for r in rows if r.known[1] <= end]
    by_id = {r.id: r for r in known}
    raw = [r for r in known if r.kind == "payment" and r.actor == HERO]
    seal = next((r for r in known if r.kind == "close"), None)
    attacks = shots(known)
    targets = [
        _target(encounter, t, u, known, attacks, by_id, seal)
        for t, u in zip(encounter.targets, encounter.upstream, strict=True)
    ]
    return dict(
        step=step,
        seal=seal.id if seal else None,
        visible=list(by_id),
        attacks=attacks,
        targets=targets,
        raw=sum(r.value for r in raw) if raw or seal else None,
        linked=_amount([t["payment"] for t in targets], seal),
        whole=_amount([t["whole"] for t in targets], seal),
    )


def snapshots(encounter, facts, steps=None):
    """Analyze either requested steps or just the instants when knowledge changes."""
    rows = checked(encounter, facts)
    if steps is None:
        steps = sorted({0, *(r.known[1] - encounter.at[1] for r in rows)})
    return [_snapshot(encounter, rows, step) for step in steps]
