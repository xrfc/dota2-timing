"""Post-hoc synthetic attack evidence. Nothing here generates a label or a prediction.

Identifiers for direct damage and lethal damage must be explicit native witnesses.
Never synthesize an association by distance, time, amount or being the only candidate.
"""

from dataclasses import asdict, dataclass

from dota_items.contracts.numeric import number
from dota_items.contracts.review_study_versions import protocol_digest, require_digest
from dota_items.contracts.transition_player import PlayerKey

from .carry_arrival import TICK_RATE

SCHEMA = "synthetic-attack-credit/1"


def _count(value):
    return type(value) is int and value >= 0


@dataclass(frozen=True, slots=True, order=True)
class Stamp:
    """Replay receipt, pause-adjusted simulation tick and observed order within a tick."""

    tick: int
    simulation: int
    ordinal: int = 0

    def __post_init__(self):
        if not all(_count(i) for i in (self.tick, self.simulation, self.ordinal)):
            raise ValueError("Invalid clock")


@dataclass(frozen=True, slots=True)
class Unit:
    index: int
    serial: int
    team: int
    kind: str

    def __post_init__(self):
        if not (
            _count(self.index)
            and self.index < 1 << 14
            and _count(self.serial)
            and self.serial < 1 << 18
            and type(self.team) is int
            and type(self.kind) is str
            and (
                self.team == 4
                if self.kind == "neutral"
                else self.team in (2, 3) and self.kind in ("hero", "lane", "siege", "tower")
            )
        ):
            raise ValueError("Invalid entity")


@dataclass(frozen=True, slots=True)
class Origin:
    """Caller supplies one verified decision digest, not a digest of the future archive."""

    schema = SCHEMA

    case_id: str
    player: PlayerKey
    hero: Unit
    anchor: Stamp

    def __post_init__(self):
        require_digest(self.case_id)
        if not (
            type(self.player) is PlayerKey
            and type(self.hero) is Unit
            and self.hero.team == self.player.observer_team
            and self.hero.kind == "hero"
            and type(self.anchor) is Stamp
        ):
            raise ValueError("Invalid selected player or observation clock")

    @property
    def binding(self):
        return protocol_digest([self.schema, asdict(self)])


@dataclass(frozen=True, slots=True)
class NeutralOrigin(Origin):
    """Opt-in neutral protocol. Lane bindings and admissible lane evidence remain unchanged."""

    schema = "synthetic-neutral-credit/1"


@dataclass(frozen=True, slots=True)
class Flight:
    """Geometry at release. No positions after the release may enter this baseline."""

    range_units: float
    speed_units_per_s: float

    def __post_init__(self):
        if not (
            number(self.range_units)
            and self.range_units >= 0
            and number(self.speed_units_per_s)
            and self.speed_units_per_s > 0
            and number(self.range_units / self.speed_units_per_s)
        ):
            raise ValueError("Invalid release geometry")


@dataclass(frozen=True, slots=True)
class Strike:
    """A local sequence belongs to one attacking entity, even on repeated attacks."""

    binding: str
    source: Unit
    target: Unit
    sequence: int
    style: str
    order: Stamp | None = None
    start: Stamp | None = None
    release: Stamp | None = None
    impact: Stamp | None = None
    retired: Stamp | None = None
    flight: Flight | None = None

    def __post_init__(self):
        if not _count(self.sequence) or self.style not in ("ranged", "melee", "special"):
            raise ValueError("Invalid attack sequence or path")
        stages = (self.order, self.start, self.release, self.impact, self.retired)
        times = [v for v in stages if v is not None]
        if not times or not all(type(v) is Stamp for v in times) or times != sorted(set(times)):
            raise ValueError("Attack stages need explicit chronological order")
        if self.style == "melee" and (self.release is not None or self.retired is not None):
            raise ValueError("An ordinary melee attack has no projectile")
        if self.flight is not None and (self.release is None or type(self.flight) is not Flight):
            raise ValueError("A release is required for flight geometry")

    @property
    def key(self):
        return self.source, self.sequence


@dataclass(frozen=True, slots=True)
class Damage:
    """Only recorded damage. direct_sequence requires an independently identified attack."""

    binding: str
    id: int
    source: Unit
    target: Unit
    at: Stamp
    amount: float
    direct_sequence: int | None = None


@dataclass(frozen=True, slots=True)
class Death:
    binding: str
    id: int
    target: Unit
    at: Stamp
    lethal_damage_id: int | None = None


@dataclass(frozen=True, slots=True)
class Credit:
    """Independent, target-specific last-hit receipt. A cumulative count is not a receipt."""

    binding: str
    death_id: int
    target: Unit
    hero: Unit
    player_slot: int
    at: Stamp


def _unique(items, key):
    index = {key(row): row for row in items}
    if len(index) != len(items):
        raise ValueError("Repeated evidence identifier")
    return index


def _check_context(origin, strikes, damage, deaths, credits):
    if type(origin) not in (Origin, NeutralOrigin):
        raise ValueError("Expected a verified synthetic origin")
    neutral = type(origin) is NeutralOrigin
    binding = origin.binding
    player, hero, anchor = origin.player, origin.hero, origin.anchor
    actors = {}
    credited_slots = {hero: player.player_slot}
    credited_heroes = {player.player_slot: hero}
    timestamps = [anchor]

    def register(unit):
        if type(unit) is not Unit:
            raise ValueError("Missing entity identity")
        prior = actors.setdefault((unit.index, unit.serial), unit)
        if prior != unit:
            raise ValueError("Entity changed team or type without changing identity")

    register(hero)
    for rows, cls in ((strikes, Strike), (damage, Damage), (deaths, Death), (credits, Credit)):
        if type(rows) is not tuple:
            raise ValueError("Expected immutable evidence")
        for row in rows:
            if type(row) is not cls or row.binding != binding:
                raise ValueError("Observation mismatch")
            register(row.target)
            if neutral:
                if row.target.kind != "neutral":
                    raise ValueError("Expected a neutral unit")
            elif row.target.kind not in ("lane", "siege") or row.target.team == hero.team:
                raise ValueError("Expected an enemy lane unit")
            if cls in (Strike, Damage):
                register(row.source)
                if row.source.kind == "neutral":
                    raise ValueError("Unexpected neutral attack source")
                if row.source.index == row.target.index:
                    raise ValueError("Self attack")
            if cls is Strike:
                timestamps.extend(
                    s for s in (row.order, row.start, row.release, row.impact, row.retired) if s
                )
                continue
            if type(row.at) is not Stamp:
                raise ValueError("Missing event time")
            timestamps.append(row.at)
            if cls in (Damage, Death) and not _count(row.id):
                raise ValueError("Invalid event reference")
            if cls is Damage and not (
                number(row.amount)
                and row.amount > 0
                and (row.direct_sequence is None or _count(row.direct_sequence))
            ):
                raise ValueError("Invalid recorded damage")
            if (
                cls is Death
                and row.lethal_damage_id is not None
                and not _count(row.lethal_damage_id)
            ):
                raise ValueError("Invalid lethal damage reference")
            if cls is Credit:
                register(row.hero)
                slot = row.player_slot
                if not (
                    _count(row.death_id)
                    and row.hero.kind == "hero"
                    and (neutral or row.hero.team == hero.team)
                    and _count(slot)
                    and slot % 128 < 5
                    and slot // 128 == row.hero.team - 2
                    and (slot == player.player_slot) == (row.hero == hero)
                    and credited_slots.setdefault(row.hero, slot) == slot
                    and (not neutral or credited_heroes.setdefault(slot, row.hero) == row.hero)
                ):
                    raise ValueError("Conflicting last-hit identity")
    stamps = sorted(set(timestamps))
    if stamps[0] != anchor or anchor in timestamps[1:]:
        raise ValueError("Evidence must follow the selected observation")
    for a, b in zip(stamps, stamps[1:], strict=False):
        if b.simulation < a.simulation or (a.tick == b.tick and a.simulation != b.simulation):
            raise ValueError("Conflicting native and simulation clocks")


def _bind(strikes, damage, deaths, credits, *, neutral):
    by_attack = _unique(strikes, lambda s: s.key)
    by_damage = _unique(damage, lambda d: d.id)
    by_death = _unique(deaths, lambda d: d.id)
    dead = _unique(deaths, lambda d: d.target)
    _unique([d for d in deaths if d.lethal_damage_id is not None], lambda d: d.lethal_damage_id)
    for s in strikes:
        if s.target in dead and any(
            stage and stage > dead[s.target].at for stage in (s.order, s.start, s.release, s.impact)
        ):
            raise ValueError("Action on a previously deceased target")
    by_credit = _unique(credits, lambda c: c.death_id)
    _unique(credits, lambda c: c.target)
    hits = {}
    direct_targets = {}
    last_damage = {}
    for event in damage:
        if event.target in dead and event.at > dead[event.target].at:
            raise ValueError("Damage after death")
        last_damage[event.target] = max(last_damage.get(event.target, event.at), event.at)
        if event.direct_sequence is None:
            continue
        key = event.source, event.direct_sequence
        if neutral and direct_targets.setdefault(key, event.target) != event.target:
            raise ValueError("Conflicting direct attack targets")
        strike = by_attack.get(key)
        if strike is None:
            # A referenced record can be missing. Never fall back to another close attack.
            continue
        if strike.target != event.target:
            raise ValueError("Damage references a different attack")
        if any(
            stage and stage > event.at
            for stage in (strike.order, strike.start, strike.release, strike.impact)
        ):
            raise ValueError("Damage before its recorded source")
        hits.setdefault(key, []).append(event)
    for death in deaths:
        if death.lethal_damage_id is not None:
            hit = by_damage.get(death.lethal_damage_id)
            if hit is not None and (hit.target != death.target or hit.at > death.at):
                raise ValueError("Unmatched lethal damage")
            if hit is not None and last_damage[death.target] > hit.at:
                raise ValueError("Later damage contradicts the explicit lethal damage order")
    for credit in credits:
        event = by_death.get(credit.death_id)
        if event is None and credit.target in dead:
            raise ValueError("Credit references a different death of the same target")
        if event and (credit.target != event.target or credit.at < event.at):
            raise ValueError("Last-hit receipt and death disagree")
    return by_damage, by_credit, hits


def _pairing(strike, death, credited, damage_by_id):
    if not death:
        return "no_observed_death"
    if credited is False:
        return "another_player"
    if credited is None:
        return "no_target_receipt"
    hit = damage_by_id.get(death.lethal_damage_id)
    if hit is None or hit.direct_sequence is None:
        return "missing_direct_link"
    if hit.source != strike.source:
        return "conflicting_damage_source"
    if hit.direct_sequence != strike.sequence:
        return "different_attack"
    if strike.retired and strike.retired < hit.at and strike.impact is None:
        return "retired_before_damage"
    if strike.style == "special":
        return "mechanism_unverified"
    if strike.style == "ranged" and not strike.release:
        return "missing_release"
    if strike.style == "melee" and not strike.start:
        return "missing_start"
    return "linked"


def _levels(strike, direct, death, credited, reason):
    """Return independent facts. The target can be credited with no particular shot identified."""
    linked = {"linked": True, "another_player": False, "different_attack": False}.get(reason)
    witnessed = {
        "L0": (True if strike.order else None, "order_not_observed"),
        "L1": (True if strike.start else None, "start_not_observed"),
        "L2": (True if strike.release else None, "release_not_observed"),
        "L3": (True if strike.impact or direct else None, "no_confirmed_impact_or_direct_damage"),
        "L4": (True if death else None, "no_observed_death"),
        "L5": (credited, "no_target_receipt"),
        "L6": (linked, reason),
    }
    levels = {k: v for k, (v, _) in witnessed.items()}
    missing = {k: why for k, (v, why) in witnessed.items() if v is None}
    applicable = True if strike.style == "ranged" or strike.release else None
    if strike.style == "melee":
        applicable = False
        missing.pop("L2")
    return dict(levels=levels, missing=missing, applicable_projectile=applicable)


def _motion(strike, death):
    end = strike.retired
    relation = "unknown"
    if end and death:
        relation = "before" if end < death.at else "after" if end > death.at else "same_stamp"
    elapsed = residual = None
    if strike.release and strike.impact:
        duration = strike.impact.simulation - strike.release.simulation
        if duration > 0:
            elapsed = duration / TICK_RATE
            if strike.flight is not None:
                residual = strike.flight.range_units / strike.flight.speed_units_per_s - elapsed
    return dict(retired_vs_death=relation, flight_s=elapsed, predicted_minus_observed_s=residual)


def review(
    origin: Origin,
    *,
    strikes: tuple[Strike, ...] = (),
    damage: tuple[Damage, ...] = (),
    deaths: tuple[Death, ...] = (),
    credits: tuple[Credit, ...] = (),
    observed_last_hit_delta: int | None = None,
):
    """Join a completed synthetic record. A counter is contextual, never a join key."""
    if observed_last_hit_delta is not None and not _count(observed_last_hit_delta):
        raise ValueError("Invalid observation counter")
    _check_context(origin, strikes, damage, deaths, credits)
    hero = origin.hero
    by_damage, by_credit, hits = _bind(
        strikes, damage, deaths, credits, neutral=type(origin) is NeutralOrigin
    )
    by_target = {d.target: d for d in deaths}
    all_strikes = sorted(strikes, key=lambda s: (s.source.index, s.source.serial, s.sequence))
    selected = [s for s in all_strikes if s.source == hero]
    records = []
    links = {}
    for s in selected:
        direct = sorted(hits.get(s.key, ()), key=lambda d: (d.at, d.id))
        death = by_target.get(s.target)
        award = by_credit.get(death.id) if death else None
        credited = None if award is None else award.hero == hero
        reason = _pairing(s, death, credited, by_damage)
        if reason == "linked":
            links[death.id] = s.sequence
        records.append(
            dict(
                strike=asdict(s),
                reason=reason,
                **_levels(s, direct, death, credited, reason),
                other_same_target=[
                    dict(source=asdict(x.source), sequence=x.sequence)
                    for x in all_strikes
                    if x.target == s.target and x.key != s.key
                ],
                damage_ids=[d.id for d in direct],
                death_id=death.id if death else None,
                **_motion(s, death),
            )
        )
    targets = []
    for d in sorted(deaths, key=lambda row: (row.at, row.id)):
        credit = by_credit.get(d.id)
        targets.append(
            dict(
                death=asdict(d),
                receipt=asdict(credit) if credit else None,
                credited_to_player=credit.hero == hero if credit else None,
                linked_sequence=links.get(d.id),
            )
        )
    counts = dict(
        player_attack_records=len(selected),
        player_projectile_releases=sum(s.release is not None for s in selected),
        player_melee_attempts=sum(s.style == "melee" for s in selected),
        all_target_deaths=len(targets),
        credited_targets=sum(t["credited_to_player"] is True for t in targets),
        directly_linked=len(links),
        timed_impacts=sum(r["flight_s"] is not None for r in records),
        scored_flights=sum(r["predicted_minus_observed_s"] is not None for r in records),
    )
    counter_check = "unavailable"
    if observed_last_hit_delta is not None:
        n = counts["credited_targets"]
        counter_check = (
            "more_increments"
            if observed_last_hit_delta > n
            else "conflict"
            if observed_last_hit_delta < n
            else "same_total"
        )
    missing_death = sorted(
        (c for c in credits if c.target not in by_target or by_target[c.target].id != c.death_id),
        key=lambda c: (c.at, c.death_id),
    )
    return dict(
        schema=origin.schema,
        origin=asdict(origin),
        binding=origin.binding,
        counts=counts,
        attacks=records,
        targets=targets,
        other_strikes=[asdict(s) for s in all_strikes if s.source != hero],
        unmatched_receipts=[asdict(c) for c in missing_death],
        missing_damage_ids=sorted(
            {
                d.lethal_damage_id
                for d in deaths
                if d.lethal_damage_id is not None and d.lethal_damage_id not in by_damage
            }
        ),
        recorded_damage=[asdict(d) for d in sorted(damage, key=lambda d: (d.at, d.id))],
        observed_last_hit_delta=observed_last_hit_delta,
        counter_check=counter_check,
    )
