"""Bound, synthetic postdecision sources. No arbitrary text or inferred player intent."""

from dataclasses import dataclass
from itertools import chain

from .decision_case import (
    DecisionPoint,
    Entity,
    EvidenceLink,
    RecordedOrder,
    Target,
    require_consistent_clocks,
)
from .numeric import number
from .transition_player import START, STOP, PlayerKey, PlayerSample

HORIZONS = (6, 8, 20, 30)
ACTION_SPAN = 12
ACTION_SIGNALS = frozenset(("attack", "cast"))
AMOUNTS = frozenset(("lane_gold", "neutral_gold", "damage_dealt", "damage_received"))
OUTCOME_SIGNALS = AMOUNTS | {"death", "camp_clear"}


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
        if self.kind in AMOUNTS:
            if not number(self.amount) or self.amount <= 0:
                raise ValueError("Expected a positive attributed amount")
        elif self.amount is not None:
            raise ValueError("Unexpected event amount")
        if self.kind == "camp_clear":
            if type(self.camp_site) is not int or self.camp_site < 0:
                raise ValueError("A clear observation needs its own camp evidence")
        elif self.camp_site is not None:
            raise ValueError("Unexpected camp attribution")
        if self.kind in {"cast", "death", "camp_clear"}:
            if self.target is not None:
                raise ValueError("Unexpected event target")
        elif (
            type(self.target) is not Target
            or self.target.team == self.player.observer_team
            or self.kind == "lane_gold"
            and self.target.kind not in ("lane", "siege")
            or self.kind == "neutral_gold"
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
            if (
                signal.player != first.actor.player
                or signal.entity != moment.actor.entity
                or not Moment.at(first.actor).precedes(signal.occurred)
                or signal.target is not None
                and not any(u.target == signal.target for u in moment.units)
                or signal.kind == "camp_clear"
                and (first.camp is None or signal.camp_site != first.camp.site)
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
            yield signal.known


@dataclass(frozen=True, slots=True)
class Activity:
    """Kept separate from money, health, elimination and attribution records."""

    trace: Trace
    order: RecordedOrder | None = None

    def __post_init__(self):
        if (
            type(self.trace) is not Trace
            or len(self.trace.frames) > ACTION_SPAN + 1
            or self.trace.complete_channels
            or any(s.kind not in ACTION_SIGNALS for s in self.trace.signals)
            or (self.order is not None and type(self.order) is not RecordedOrder)
        ):
            raise ValueError("Unexpected action source, result fields or trace length")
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
class Results:
    trace: Trace
    links: tuple[EvidenceLink, ...] = ()
    neutral_intervals: tuple[NeutralInterval, ...] = ()

    def __post_init__(self):
        if (
            type(self.trace) is not Trace
            or any(s.kind not in OUTCOME_SIGNALS for s in self.trace.signals)
            or type(self.links) is not tuple
            or any(type(link) is not EvidenceLink for link in self.links)
            or type(self.neutral_intervals) is not tuple
            or any(type(row) is not NeutralInterval for row in self.neutral_intervals)
        ):
            raise ValueError("Unexpected outcome source")
        if self.neutral_intervals:
            self._verify_neutral()
        if self.links or self.neutral_intervals:
            require_consistent_clocks(self.clocks())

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
            for left, right in zip(
                self.action.trace.frames, self.results.trace.frames, strict=False
            ):
                if left != right:
                    raise ValueError("Contradictory samples at the same clock")
            # Neither reader sees the other source until outcome reveal. Matching
            # sample boundaries alone cannot catch contradictory subsecond events.
            require_consistent_clocks(chain(self.action.clocks(), self.results.clocks()))
