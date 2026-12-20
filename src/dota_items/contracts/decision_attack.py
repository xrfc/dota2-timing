"""Independent post-crossing exercises. No new events in carry-journey/1."""

from dataclasses import asdict, dataclass

from .decision_match import SITES, Start, clock
from .review_study_versions import require_digest

SCHEMA = "carry-attack/1"
HERO = (100, 7)
ALLY = (101, 8)
RATE = 30
PHASES = frozenset("order windup cancel release flight impact miss".split())
IN_AIR = frozenset("release flight impact miss".split())
PARENT = dict(damage="impact", hp="damage", kill="damage", award="kill", payment="award")
MARKS = frozenset("fall respawn gap close".split())
KINDS = PHASES | PARENT.keys() | MARKS | {"replace"}
Moment = tuple[int, int, int]
Entity = tuple[int, int]


def moment(tick: int) -> Moment:
    if type(tick) is not int or tick <= 0:
        raise ValueError("Expected a positive simulation tick")
    return clock(*divmod(tick - 1, RATE))


def _stamp(t):
    return type(t) is tuple and len(t) == 3 and all(type(n) is int for n in t) and t == moment(t[1])


def _unit(value):
    return (
        type(value) is tuple
        and len(value) == 2
        and all(type(n) is int for n in value)
        and 0 < value[0] < 1 << 14
        and 0 < value[1] < 1 << 18
    )


def _number(n):
    return type(n) is int and 0 < n < 1_000_000


@dataclass(frozen=True, slots=True)
class Fact:
    """A local ID only names a record within one copy of a wave.

    A missing parent is allowed. Its absence is not an invitation to infer a link.
    Damage is post-mitigation. The HP witness records both sides of one change.
    """

    binding: str
    id: int
    kind: str
    occurred: Moment
    received: Moment
    known: Moment
    target: Entity | None = None
    actor: Entity | None = None
    life: int | None = None
    slot: int | None = None
    seq: int | None = None
    projectile: int | None = None
    ref: int | None = None
    value: int | None = None
    before: int | None = None
    batch: int | None = None
    site: str | None = None

    def __post_init__(self):
        require_digest(self.binding)
        k = self.kind
        if not (
            _number(self.id)
            and type(k) is str
            and k in KINDS
            and all(_stamp(t) for t in (self.occurred, self.received, self.known))
            and self.occurred <= self.received <= self.known
        ):
            raise ValueError("Invalid attack evidence or clock")
        if k in MARKS:
            if self.target is not None:
                raise ValueError("A barrier cannot name a creep")
        elif not _unit(self.target) or self.target[0] in (HERO[0], ALLY[0]):
            raise ValueError("Missing or conflicting creep identity")
        if k in PHASES or k in ("damage", "award", "payment", "fall", "respawn"):
            if not (_unit(self.actor) and self.actor in (HERO, ALLY) and _number(self.life)):
                raise ValueError("Missing attack source or life")
            if k in ("fall", "respawn") and self.actor != HERO:
                raise ValueError("Expected a player life boundary")
        elif self.actor is not None or self.life is not None:
            raise ValueError("Unexpected source")
        for value, required in (
            (self.seq, k in PHASES),
            (self.projectile, k in IN_AIR),
            (self.before, k == "hp"),
            (self.batch, k == "payment"),
        ):
            if not (_number(value) if required else value is None):
                raise ValueError("Invalid sequence, projectile, HP or wave")
        if self.ref is not None and not (k in PARENT and _number(self.ref) and self.ref != self.id):
            raise ValueError("Invalid evidence reference")
        if k == "hp":
            if type(self.value) is not int or not 0 <= self.value < 1_000_000:
                raise ValueError("Invalid HP reading")
        elif not (
            _number(self.value) if k in ("damage", "award", "payment") else self.value is None
        ):
            raise ValueError("Unexpected or missing measurement")
        if k in ("award", "payment"):
            if type(self.slot) is not int or self.slot not in (0, 1, 128, 129):
                raise ValueError("Invalid beneficiary")
        elif self.slot is not None:
            raise ValueError("Unexpected beneficiary")
        if k == "payment":
            if type(self.site) is not str or self.site not in SITES:
                raise ValueError("Unknown payment site")
        elif self.site is not None:
            raise ValueError("Unexpected payment site")

    def wire(self):
        return {
            key: list(v) if type(v) is tuple else v
            for key, v in asdict(self).items()
            if v is not None and key != "binding"
        }


@dataclass(frozen=True, slots=True)
class Encounter:
    """The shared first contact, with one upstream witness per enemy."""

    binding: str
    start: Start
    life: int
    batch: int
    at: Moment
    targets: tuple[Entity, ...]
    upstream: tuple[str, ...]

    def __post_init__(self):
        require_digest(self.binding)
        if not (
            type(self.start) is Start
            and self.start.topic == "wave"
            and _number(self.life)
            and _number(self.batch)
            and _stamp(self.at)
            and clock(self.start.second) < self.at <= clock(self.start.second + 30)
            and type(self.targets) is tuple
            and self.targets
            and all(_unit(t) and t[0] not in (HERO[0], ALLY[0]) for t in self.targets)
            and len({t[0] for t in self.targets}) == len(self.targets)
            and type(self.upstream) is tuple
            and len(self.upstream) == len(self.targets)
            and all(
                k in ("pull", "fight", "order", "position", "far", "gap", "ready")
                for k in self.upstream
            )
        ):
            raise ValueError("Invalid crossing context")

    @property
    def limit(self):
        return clock(self.start.second + 30)[1] - self.at[1]

    def slot(self, actor):
        return self.start.player.player_slot + int(actor == ALLY)
