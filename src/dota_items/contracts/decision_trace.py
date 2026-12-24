"""Bound, synthetic postdecision sources. No arbitrary text or inferred player intent."""

from dataclasses import dataclass, field
from itertools import chain
from math import dist

from .decision_case import (
    Camp,
    DecisionPoint,
    Entity,
    EvidenceLink,
    Position,
    RecordedOrder,
    Target,
    require_consistent_clocks,
)
from .numeric import number
from .review_study_versions import require_digest
from .transition_player import START, STOP, PlayerKey, PlayerSample

HORIZONS = (6, 8, 20, 30)
ACTION_SPAN = 12
ACTION_SIGNALS = frozenset(("attack", "cast", "attack_cancelled"))
AMOUNTS = frozenset(("lane_gold", "neutral_gold", "damage_dealt", "damage_received"))
NEUTRAL_DAMAGE = frozenset(("neutral_damage", "competing_damage"))
SITE_OBSERVATIONS = frozenset(("camp_clear", "camp_empty"))
OUTCOME_SIGNALS = AMOUNTS | SITE_OBSERVATIONS | NEUTRAL_DAMAGE | {"death"}


@dataclass(frozen=True, slots=True)
class Moment:
    second: int
    tick: int
    net_tick: int

    def __post_init__(self):
        if not (
            all(type(n) is int and n >= 0 for n in (self.second, self.tick, self.net_tick))
            and START <= self.second < STOP
        ):
            raise ValueError("Invalid game second or native clock")

    @classmethod
    def at(cls, sample: PlayerSample):
        return cls(sample.second, sample.tick, sample.net_tick)

    def precedes(self, other):
        return (
            self.second <= other.second
            and self.tick < other.tick
            and self.net_tick <= other.net_tick
        )


def _index(value):
    return type(value) is int and 0 <= value < 2**53


@dataclass(frozen=True, slots=True)
class AttackWitness:
    """Independent action evidence. No victim outcome or payment may enter this layer."""

    case_id: str
    sequence: int
    method: str
    elapsed: int  # Pause-adjusted simulation ticks since the observation, supplied separately.
    schema: str = field(default="synthetic-release/1", init=False)

    def __post_init__(self):
        require_digest(self.case_id, "Recorded attack")
        if not (
            _index(self.sequence)
            and _index(self.elapsed)
            and type(self.method) is str
            and self.method in ("ranged_release", "melee_start")
        ):
            raise ValueError("Invalid independent release or melee start")


@dataclass(frozen=True, slots=True)
class Signal:
    """A separately attributed fact. The event clock and the first usable clock can differ."""

    player: PlayerKey
    entity: Entity
    occurred: Moment
    known: Moment
    ordinal: int
    kind: str
    target: Target | None = None
    amount: float | None = None
    camp_site: int | None = None
    attack: AttackWitness | None = None
    received: Moment | None = None
    contributor: Target | None = None

    def __post_init__(self):
        if not (
            type(self.player) is PlayerKey
            and type(self.entity) is tuple
            and len(self.entity) == 2
            and all(type(v) is int and v >= 0 for v in self.entity)
            and type(self.occurred) is Moment
            and type(self.known) is Moment
            and (self.occurred == self.known or self.occurred.precedes(self.known))
            and type(self.ordinal) is int
            and self.ordinal >= 0
            and type(self.kind) is str
            and self.kind in ACTION_SIGNALS | OUTCOME_SIGNALS
        ):
            raise ValueError("Invalid event identity or observation time")
        if self.received is not None and not (
            type(self.received) is Moment
            and (self.occurred == self.received or self.occurred.precedes(self.received))
            and (self.received == self.known or self.received.precedes(self.known))
        ):
            raise ValueError("Receipt outside occurrence and confirmation")
        if self.kind == "competing_damage":
            if (
                type(self.contributor) is not Target
                or self.contributor.kind != "hero"
                or self.contributor.entity[0] == self.entity[0]
            ):
                raise ValueError("Missing independent damage source")
        elif self.contributor is not None:
            raise ValueError("Unexpected damage source")
        if self.attack is not None and not (
            type(self.attack) is AttackWitness
            and self.kind == "attack"
            and type(self.target) is Target
            and self.target.kind == "neutral"
            and _index(self.ordinal)
        ):
            raise ValueError("Invalid attack witness")
        if self.kind in AMOUNTS | NEUTRAL_DAMAGE:
            if not number(self.amount) or self.amount <= 0:
                raise ValueError("Expected a positive attributed amount")
            if self.kind.endswith("_gold") and (
                type(self.amount) is not int or self.amount >= 2**53
            ):
                raise ValueError("Expected whole recorded gold")
        elif self.amount is not None:
            raise ValueError("Unexpected event amount")
        if self.kind in SITE_OBSERVATIONS:
            if type(self.camp_site) is not int or self.camp_site < 0:
                raise ValueError("A clear observation needs its own camp evidence")
        elif self.camp_site is not None:
            raise ValueError("Unexpected camp attribution")
        if self.kind in {"cast", "death"} | SITE_OBSERVATIONS:
            if self.target is not None:
                raise ValueError("Unexpected event target")
        elif (
            type(self.target) is not Target
            or self.target.team == self.player.observer_team
            or self.kind == "lane_gold"
            and self.target.kind not in ("lane", "siege")
            or self.kind in {"neutral_gold"} | NEUTRAL_DAMAGE
            and self.target.kind != "neutral"
            or self.kind.startswith("damage_")
            and self.target.kind != "hero"
        ):
            raise ValueError("Missing or contradictory event target")


def _verify_time(samples, moment):
    beginning = samples[0].actor
    index = moment.second - beginning.second
    if not 0 <= index < len(samples):
        raise ValueError("Signal outside the observed interval")
    point = samples[index]
    current = point.actor
    if current.tick is None or not (
        Moment.at(current) == moment or Moment.at(current).precedes(moment)
    ):
        raise ValueError("Signal precedes its observed second")
    if moment.tick != current.tick:
        after = next((p.actor for p in samples[index + 1 :] if p.actor.tick is not None), None)
        if after is None or not moment.precedes(Moment.at(after)):
            raise ValueError("Signal past the end of the recorded interval")
    return point


@dataclass(frozen=True, slots=True)
class Trace:
    """Includes the first point. In-stream missing seconds have explicit gap samples.

    Each (duration, channel) certifies a log independently at that endpoint.
    Absence from a partial log never proves that an event did not occur.
    """

    frames: tuple[DecisionPoint, ...]
    signals: tuple[Signal, ...] = ()
    complete_channels: frozenset[tuple[int, str]] = frozenset()
    extra_camps: tuple[Camp, ...] = ()
    lane_center: Position | None = None

    @property
    def camps(self):
        main = self.frames[0].camp
        return ((main,) if main else ()) + self.extra_camps

    def __post_init__(self):
        if not (
            type(self.frames) is tuple
            and 1 <= len(self.frames) <= max(HORIZONS) + 1
            and all(type(p) is DecisionPoint for p in self.frames)
            and type(self.signals) is tuple
            and all(type(e) is Signal for e in self.signals)
            and type(self.complete_channels) is frozenset
            and all(
                type(entry) is tuple
                and len(entry) == 2
                and type(entry[0]) is int
                and entry[0] in HORIZONS
                and entry[0] < len(self.frames)
                and self.frames[entry[0]].actor.tick is not None
                and entry[1] in OUTCOME_SIGNALS
                for entry in self.complete_channels
            )
        ):
            raise ValueError("Invalid trace or log coverage")
        first = self.frames[0]
        if self.lane_center is not None and not (
            type(self.lane_center) is tuple
            and len(self.lane_center) == 2
            and all(number(v) for v in self.lane_center)
        ):
            raise ValueError("Expected an explicitly registered lane center")
        if (
            type(self.extra_camps) is not tuple
            or any(type(c) is not Camp for c in self.extra_camps)
            or self.extra_camps
            and first.camp is None
            or len({c.site for c in self.camps}) != len(self.camps)
            or any(
                dist(c.center, d.center) <= c.radius + d.radius
                for i, c in enumerate(self.camps)
                for d in self.camps[i + 1 :]
            )
        ):
            raise ValueError("Duplicate or overlapping camp areas")
        previous = None
        hits = None
        for i, point in enumerate(self.frames):
            sample = point.actor
            if (
                sample.player != first.actor.player
                or sample.second != first.actor.second + i
                or point.camp != first.camp
            ):
                raise ValueError("Trace player, area or second differs")
            if sample.tick is not None:
                now = Moment.at(sample)
                if previous is not None and not previous.precedes(now):
                    raise ValueError("Unordered trace clocks")
                previous = now
            if sample.last_hits is not None:
                if hits is not None and hits > sample.last_hits:
                    raise ValueError("Decreasing cumulative last hits")
                hits = sample.last_hits

        if (self.signals or self.complete_channels) and first.actor.tick is None:
            raise ValueError("An event log requires an observed origin")
        keys = [(s.known.tick, s.occurred.tick, s.ordinal) for s in self.signals]
        if keys != sorted(keys) or len({key[1:] for key in keys}) != len(keys):
            raise ValueError("Duplicate or unordered event log")
        for signal in self.signals:
            moment = _verify_time(self.frames, signal.occurred)
            _verify_time(self.frames, signal.known)
            if signal.received is not None:
                _verify_time(self.frames, signal.received)
            if signal.contributor is not None and not any(
                u.target == signal.contributor for u in moment.units
            ):
                raise ValueError("Missing competitor in the bound observation")
            if signal.kind == "camp_empty" and (
                not moment.unit_feed
                or any(
                    u.target.kind == "neutral"
                    and c.site == signal.camp_site
                    and dist(u.position, c.center) <= c.radius
                    for c in self.camps
                    for u in moment.units
                )
            ):
                raise ValueError("Observed stock conflicts with empty camp")
            if (
                signal.player != first.actor.player
                or signal.entity != moment.actor.entity
                or not Moment.at(first.actor).precedes(signal.occurred)
                or signal.target is not None
                and not any(u.target == signal.target for u in moment.units)
                or signal.kind in SITE_OBSERVATIONS
                and not any(c.site == signal.camp_site for c in self.camps)
            ):
                raise ValueError("Event does not match the observed actor, clock or visible target")
            if any(
                channel == signal.kind
                and signal.occurred.tick <= self.frames[h].actor.tick < signal.known.tick
                for h, channel in self.complete_channels
            ):
                raise ValueError("An event was still unconfirmed at a claimed complete endpoint")
        require_consistent_clocks(self.clocks())

    def clocks(self):
        for point in self.frames:
            yield point.actor
            yield from point.last_seen
        for signal in self.signals:
            yield signal.occurred
            if signal.received is not None:
                yield signal.received
            yield signal.known


def _witness_clocks(start, signals, records):
    # Capture/3 rounds the unpaused 30 Hz clock. The start sample need not be at
    # the first simulation tick of its second. All rows need one common phase.
    stamps = [
        (s.occurred.tick, s.ordinal, s.attack.elapsed, s.occurred.second)
        for s in signals
        if s.attack is not None
    ] + [(r.at.tick, r.ordinal, r.elapsed, r.at.second) for r in records]
    earliest, latest = 0, 29
    previous = None
    for tick, ordinal, elapsed, second in sorted(stamps):
        offset = 30 * (second - start) - elapsed
        earliest, latest = max(earliest, offset), min(latest, offset + 29)
        if earliest > latest:
            raise ValueError("Simulation clock cannot produce these game seconds")
        if previous:
            prior, order, before = previous
            if elapsed < before or (tick == prior and (ordinal == order or elapsed != before)):
                raise ValueError("Duplicate event or conflicting simulation clocks")
        previous = tick, ordinal, elapsed


@dataclass(frozen=True, slots=True)
class Activity:
    """Kept separate from money, health, elimination and attribution records."""

    trace: Trace
    order: RecordedOrder | None = None
    span: int = ACTION_SPAN

    def __post_init__(self):
        if (
            type(self.trace) is not Trace
            or type(self.span) is not int
            or self.span not in (ACTION_SPAN, max(HORIZONS))
            or len(self.trace.frames) > self.span + 1
            or self.trace.complete_channels
            or any(s.kind not in ACTION_SIGNALS for s in self.trace.signals)
            or (self.order is not None and type(self.order) is not RecordedOrder)
        ):
            raise ValueError("Unexpected action source, result fields or trace length")
        recorded = [s for s in self.trace.signals if s.attack is not None]
        if recorded:
            first = self.trace.frames[0]
            if len({s.attack.sequence for s in recorded}) != len(recorded) or any(
                s.attack.case_id != first.case_id
                or s.entity != first.actor.entity
                or _verify_time(self.trace.frames, s.occurred).actor.health is None
                for s in recorded
            ):
                raise ValueError("Reused sequence or unbound attack")
            _witness_clocks(first.actor.second, recorded, ())
        if self.order:
            stamp = Moment(self.order.second, self.order.tick, self.order.net_tick)
            at = _verify_time(self.trace.frames, stamp)
            if (
                at.actor.entity != self.order.entity
                or at.actor.player != self.order.player
                or at.actor.health is None
                or self.order.target is not None
                and not any(u.target == self.order.target for u in at.units)
            ):
                raise ValueError("No matching player or target at the order clock")
            require_consistent_clocks(self.clocks())

    def clocks(self):
        yield from self.trace.clocks()
        if self.order:
            yield self.order


@dataclass(frozen=True, slots=True)
class NeutralReceipt:
    """Synthetic positive totals per receive tick, with no target or attack attribution."""

    received: Moment
    damage: int | None = None
    gold: int | None = None

    def __post_init__(self):
        if (
            type(self.received) is not Moment
            or self.damage is None
            and self.gold is None
            or any(
                v is not None and (type(v) is not int or not 0 < v < 2**53)
                for v in (self.damage, self.gold)
            )
        ):
            raise ValueError("Invalid class-only receipt")


@dataclass(frozen=True, slots=True)
class NeutralInterval:
    """Independent [start, end) reception evidence. Missing packets never certify zero."""

    player: PlayerKey
    entity: Entity
    start: Moment
    end: Moment
    gold_before: int | None
    gold_after: int | None
    receipts: tuple[NeutralReceipt, ...] = ()

    def __post_init__(self):
        if not (
            type(self.player) is PlayerKey
            and type(self.entity) is tuple
            and len(self.entity) == 2
            and all(type(v) is int and v >= 0 for v in self.entity)
            and self.entity[0] < 1 << 14
            and self.entity[1] < 1 << 18
            and type(self.start) is type(self.end) is Moment
            and self.start.second + 1 == self.end.second
            and self.start.precedes(self.end)
            and all(
                v is None or type(v) is int and 0 <= v < 2**53
                for v in (self.gold_before, self.gold_after)
            )
            and type(self.receipts) is tuple
            and all(type(r) is NeutralReceipt for r in self.receipts)
        ):
            raise ValueError("Invalid neutral interval")
        if (
            self.gold_before is not None
            and self.gold_after is not None
            and self.gold_after < self.gold_before
        ):
            raise ValueError("Decreasing neutral counter")
        previous = None
        for row in self.receipts:
            at = row.received
            if (
                at.second != self.start.second
                or not (at == self.start or self.start.precedes(at))
                or not at.precedes(self.end)
                or previous is not None
                and not previous.precedes(at)
            ):
                raise ValueError("Unordered or out-of-range neutral receipt")
            previous = at
        if (
            sum(r.gold or 0 for r in self.receipts) >= 2**53
            or sum(r.damage or 0 for r in self.receipts) >= 2**53
        ):
            raise ValueError("Inexact neutral receipt total")


@dataclass(frozen=True, slots=True)
class NeutralRecord:
    """A synthetic post-hoc record with an explicit upstream ID, never a nearest neighbour.

    Damage can name a source-local attack sequence. Death can name lethal damage,
    credit names a death, and payment can name a credit. Other IDs are case-local.
    """

    case_id: str
    id: int
    kind: str
    at: Moment
    elapsed: int
    ordinal: int
    target: Target | None
    parent: int | None = None
    hero: Target | None = None
    slot: int | None = None
    amount: int | None = None
    cause: str | None = None

    def __post_init__(self):
        require_digest(self.case_id, "Neutral record")
        if not (
            _index(self.id)
            and type(self.kind) is str
            and self.kind in {"damage", "death", "credit", "payment"}
            and type(self.at) is Moment
            and _index(self.elapsed)
            and _index(self.ordinal)
            and (self.parent is None or _index(self.parent))
            and (self.kind != "credit" or self.parent is not None)
        ):
            raise ValueError("Invalid neutral record or reference")
        if self.kind == "payment" and self.parent is None:
            if self.target is not None:
                raise ValueError("Unbound payment cannot claim a target")
        elif type(self.target) is not Target or self.target.kind != "neutral":
            raise ValueError("Missing neutral target")
        if self.kind == "damage":
            if (
                self.cause is not None
                and (type(self.cause) is not str or self.cause not in ("attack", "spell"))
            ) or (self.parent is not None and self.cause != "attack"):
                raise ValueError("Only direct ordinary attack damage can name an attack")
        elif self.cause is not None:
            raise ValueError("Unexpected damage mechanism")
        if self.kind == "death":
            if self.hero is not None:
                raise ValueError("Death cannot name an inferred killer")
        elif type(self.hero) is not Target or self.hero.kind != "hero":
            raise ValueError("Missing source or recipient hero")
        elif self.target is not None and self.hero.entity[0] == self.target.entity[0]:
            raise ValueError("One entity index cannot denote both hero and neutral")
        if self.kind in {"credit", "payment"}:
            if not (
                _index(self.slot) and self.slot % 128 < 5 and self.slot // 128 == self.hero.team - 2
            ):
                raise ValueError("Invalid recipient slot")
        elif self.slot is not None:
            raise ValueError("Unexpected recipient")
        if self.kind in {"damage", "payment"}:
            if not _index(self.amount) or not self.amount:
                raise ValueError("Expected a positive recorded amount")
        elif self.amount is not None:
            raise ValueError("Unexpected record amount")


def _verify_living_neutrals(records, trace):
    """Tick-start sightings may precede a death in that tick, never follow it."""
    deaths = {r.target: r.at.tick for r in records if r.kind == "death"}
    targets = {r.target.entity for r in records if r.target is not None}
    observed, retired = {}, set()
    identities = {}
    for record in records:
        for unit in (record.hero, record.target):
            if unit is not None and identities.setdefault(unit.entity, unit) != unit:
                raise ValueError("One entity cannot change its team or type")
    for point in trace.frames:
        for unit in point.units:
            if identities.get(unit.target.entity, unit.target) != unit.target:
                raise ValueError("Recorded identity conflicts with an observed unit")
            # Only a visible successor retires a serial. A late payment is not
            # a new sighting of the victim, nor is an empty sample a successor.
            entity = unit.target.entity
            previous = observed.get(entity[0])
            if previous != entity:
                if previous in targets:
                    retired.add(previous)
                if entity in retired:
                    raise ValueError("Recorded target reappeared after a generation change")
                observed[entity[0]] = entity
            tick = deaths.get(unit.target)
            if tick is not None and point.actor.tick > tick:
                raise ValueError("Observed a living neutral after its recorded death")
    for event in trace.signals:
        if (
            event.kind == "attack"
            and event.target in deaths
            and event.occurred.tick > deaths[event.target]
        ):
            raise ValueError("Attack after target death")


@dataclass(frozen=True, slots=True)
class Results:
    trace: Trace
    links: tuple[EvidenceLink, ...] = ()
    neutral_intervals: tuple[NeutralInterval, ...] = ()
    neutral_records: tuple[NeutralRecord, ...] = ()

    def __post_init__(self):
        if (
            type(self.trace) is not Trace
            or any(s.kind not in OUTCOME_SIGNALS for s in self.trace.signals)
            or type(self.links) is not tuple
            or any(type(link) is not EvidenceLink for link in self.links)
            or type(self.neutral_records) is not tuple
            or any(type(r) is not NeutralRecord for r in self.neutral_records)
            or type(self.neutral_intervals) is not tuple
            or any(type(row) is not NeutralInterval for row in self.neutral_intervals)
        ):
            raise ValueError("Unexpected outcome source")
        if self.neutral_records:
            if any(e.kind in NEUTRAL_DAMAGE for e in self.trace.signals):
                raise ValueError("Overlapping neutral damage sources")
            self._verify_records()
        if self.neutral_intervals or self.neutral_records:
            self._verify_neutral()
        if self.links or self.neutral_intervals or self.neutral_records:
            require_consistent_clocks(self.clocks())

    def _verify_records(self):
        first = self.trace.frames[0]
        actor = first.actor
        if actor.entity is None or len({r.id for r in self.neutral_records}) != len(
            self.neutral_records
        ):
            raise ValueError("Unknown player or duplicate neutral record")
        for r in self.neutral_records:
            sample = _verify_time(self.trace.frames, r.at).actor
            if (
                r.case_id != first.case_id
                or not Moment.at(actor).precedes(r.at)
                or sample.entity != actor.entity
                or r.target is not None
                and r.target.entity[0] == actor.entity[0]
                or r.hero is not None
                and r.hero.entity[0] == actor.entity[0]
                and (r.hero.entity != actor.entity or r.hero.team != actor.player.observer_team)
                or r.kind == "payment"
                and (
                    r.hero.entity != actor.entity
                    or r.hero.team != actor.player.observer_team
                    or r.slot != actor.player.player_slot
                )
            ):
                raise ValueError("Unbound neutral record or payment")
        _witness_clocks(actor.second, (), self.neutral_records)
        _verify_living_neutrals(self.neutral_records, self.trace)

    def _verify_neutral(self):
        # Version 1 has no key for deduplicating the target and class ledgers.
        if any(s.kind == "neutral_gold" for s in self.trace.signals) or any(
            kind == "neutral_gold" for _, kind in self.trace.complete_channels
        ):
            raise ValueError("Overlapping neutral income sources")
        previous = latest = None
        for row in self.neutral_intervals:
            for stamp in (row.start, row.end):
                actor = _verify_time(self.trace.frames, stamp).actor
                if (
                    actor.player != row.player
                    or actor.entity != row.entity
                    or Moment.at(actor) != stamp
                ):
                    raise ValueError("Unbound neutral interval")
            if previous is not None and (
                previous.end.second > row.start.second
                or previous.end == row.start
                and previous.gold_after != row.gold_before
            ):
                raise ValueError("Overlapping or inconsistent neutral intervals")
            for value in (row.gold_before, row.gold_after):
                if value is not None:
                    if latest is not None and value < latest:
                        raise ValueError("Decreasing neutral counter across intervals")
                    latest = value
            previous = row

    def clocks(self):
        return chain(
            self.trace.clocks(),
            self.links,
            (receipt.received for row in self.neutral_intervals for receipt in row.receipts),
            (row.at for row in self.neutral_records),
        )


@dataclass(frozen=True, slots=True)
class DecisionCase:
    """One decision with independently optional activity and postdecision evidence."""

    point: DecisionPoint
    action: Activity | None = None
    results: Results | None = None

    def __post_init__(self):
        if type(self.point) is not DecisionPoint:
            raise ValueError("Expected a frozen observation")
        for layer, kind in ((self.action, Activity), (self.results, Results)):
            if layer is not None and (
                type(layer) is not kind or layer.trace.frames[0].case_id != self.point.case_id
            ):
                raise ValueError("Mismatched decision context")
        if self.action and self.results:
            if self.action.trace.lane_center != self.results.trace.lane_center:
                raise ValueError("Conflicting lane anchors")
            if self.action.trace.camps != self.results.trace.camps:
                raise ValueError("Conflicting camp registry across layers")
            for left, right in zip(
                self.action.trace.frames, self.results.trace.frames, strict=False
            ):
                if left != right:
                    raise ValueError("Contradictory samples at the same clock")
            # Neither reader sees the other source until outcome reveal. Matching
            # sample boundaries alone cannot catch contradictory subsecond events.
            require_consistent_clocks(chain(self.action.clocks(), self.results.clocks()))
            _witness_clocks(
                self.point.actor.second, self.action.trace.signals, self.results.neutral_records
            )
            if self.results.neutral_records:
                _verify_living_neutrals(self.results.neutral_records, self.action.trace)
