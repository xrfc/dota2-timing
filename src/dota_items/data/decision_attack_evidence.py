"""Check the visible witnesses for a particular attack, independent of money."""

from collections import Counter, defaultdict

from dota_items.contracts.decision_attack import (
    HERO,
    PARENT,
    PHASES,
    Encounter,
    Fact,
)

from . import attack_credit as credit


def checked(encounter, rows):
    """Check input identity and censoring before evaluating any requested prefix."""
    if type(encounter) is not Encounter or type(rows) is not tuple:
        raise ValueError("Expected a bounded attack exercise")
    by_id = {}
    close = None
    targets = dict(encounter.targets)
    for r in rows:
        if not (
            type(r) is Fact
            and r.binding == encounter.binding
            and r.id not in by_id
            and encounter.at < r.occurred <= r.known
            and r.known[1] <= encounter.at[1] + encounter.limit
        ):
            raise ValueError("Foreign, duplicate or out-of-window attack evidence")
        by_id[r.id] = r
        if r.kind == "replace":
            if r.target[0] not in targets or r.target in encounter.targets:
                raise ValueError("Expected a different generation of a crossing slot")
        elif r.target and r.target not in encounter.targets:
            raise ValueError("Not a crossing target")
        if r.slot is not None and r.slot != encounter.slot(r.actor):
            raise ValueError("Beneficiary does not match hero and perspective")
        if r.kind == "close":
            if close or r.occurred != r.known:
                raise ValueError("Invalid closure")
            close = r
    for r in rows:
        if close and (r.known > close.occurred or r.kind == "gap"):
            raise ValueError("Premature closure or incomplete stream")
        parent = by_id.get(r.ref)
        if parent and not (
            parent.kind == PARENT[r.kind]
            and parent.target == r.target
            and parent.occurred <= r.occurred
            and (r.kind != "damage" or (parent.actor, parent.life) == (r.actor, r.life))
        ):
            raise ValueError("Impossible direct evidence reference")
    return tuple(sorted(rows, key=lambda r: (r.occurred, r.id)))


def _phase(rows, shared):
    counts = Counter(r.kind for r in rows)
    times = {r.kind: r.occurred[1] for r in rows}
    chain = ("order", "windup", "release", "impact")
    if (
        len({(r.target, r.life) for r in rows}) > 1
        or len({r.projectile for r in rows if r.projectile}) > 1
        or any(r.projectile in shared for r in rows)
        or any(n > 1 and kind != "flight" for kind, n in counts.items())
        or "cancel" in times
        and any(r.projectile for r in rows)
        or "miss" in times
        and "impact" in times
    ):
        return "collision"
    # A source ordinal is not an order within a simulation tick.
    ranks = dict(order=1, windup=2, cancel=3, release=3, flight=4, miss=5, impact=5)
    steps = [r.occurred[1] for r in rows]
    if len(set(steps)) != len(steps):
        return "tie"
    order = [ranks[r.kind] for r in rows]
    if order != sorted(order):
        return "reversed"
    if "cancel" in times:
        return "cancel"
    if "miss" in times:
        return "miss"
    for k in chain:
        if k not in times:
            return "missing_" + k
    return "hit"


def shots(rows):
    """Partition *before* target filtering. Reusing an ID cannot hide a collision."""
    groups = defaultdict(list)
    owner = {}
    shared = set()
    for r in rows:
        if r.kind in PHASES:
            key = r.actor, r.seq
            groups[key].append(r)
            p = r.projectile
            if p and owner.setdefault(p, key) != key:
                shared.add(p)

    def describe(events):
        first = events[0]
        times = {r.kind: r.occurred[1] for r in events}
        phase = _phase(events, shared)

        def duration(a, b):
            if phase not in ("collision", "reversed", "tie") and a in times and b in times:
                return times[b] - times[a]
            return None

        return dict(
            seq=first.seq,
            actor=list(first.actor),
            life=first.life,
            phase=phase,
            refs=[r.id for r in events],
            windup=duration("windup", "release"),
            flight=duration("release", "impact"),
        )

    return [describe(events) for events in groups.values()]


def health(rows):
    """Keep the recorded change separate from the arithmetic it can support."""
    hits = [r for r in rows if r.kind == "damage"]
    stamps = Counter(r.occurred for r in hits)
    changes = []
    previous = None
    for hit in hits:
        reads = [r for r in rows if r.kind == "hp" and r.ref == hit.id]
        result = dict(damage=hit.id, readings=[r.id for r in reads], expected=None, overkill=None)
        status = "missing_hp"
        if len(reads) > 1:
            status = "duplicate_hp"
        elif reads:
            hp = reads[0]
            after = max(0, hp.before - hit.value)
            result.update(expected=after, overkill=max(0, hit.value - hp.before))
            if hp.occurred != hit.occurred:
                status = "hp_time"
            elif stamps[hit.occurred] > 1:
                status = "simultaneous_damage"
            elif after != hp.value:
                status = "bad_hp"
            elif previous and (previous.value != hp.before or previous.occurred > hit.occurred):
                status = "broken_hp"
            else:
                status = "zero" if not after else "alive"
        previous = reads[0] if len(reads) == 1 else None
        changes.append(dict(result, status=status))
    return changes


def confirm_link(encounter, target, proof, hit, kill, award):
    """Require the existing direct-hit protocol too, without relaxing it for drills."""
    player = encounter.start.player
    team = player.observer_team
    unit = credit.Unit(*target, 5 - team, "lane")
    hero = credit.Unit(*HERO, team, "hero")

    def stamp(when):
        return credit.Stamp(when[2], when[1])

    origin = credit.Origin(encounter.binding, player, hero, stamp(encounter.at))
    token = origin.binding
    phases = {r.kind: stamp(r.occurred) for r in proof}
    seq = proof[0].seq
    strike = credit.Strike(
        token,
        hero,
        unit,
        seq,
        "ranged",
        phases["order"],
        phases["windup"],
        phases["release"],
        phases["impact"],
    )
    damage = credit.Damage(token, hit.id, hero, unit, stamp(hit.occurred), hit.value, seq)
    death = credit.Death(token, kill.id, unit, stamp(kill.occurred), hit.id)
    receipt = credit.Credit(token, kill.id, unit, hero, award.slot, stamp(award.occurred))
    report = credit.review(
        origin, strikes=(strike,), damage=(damage,), deaths=(death,), credits=(receipt,)
    )
    if report["targets"][0]["linked_sequence"] != seq:
        raise ValueError("Existing attack attribution disagrees with the witness")
