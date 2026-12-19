"""One invented observer across a match. No extension of the transition clock."""

from dataclasses import asdict, dataclass

from .decision_trace import HORIZONS
from .review_study_versions import protocol_digest
from .transition_player import PlayerKey

SCHEMA = "carry-journey/1"
MATCHES = tuple(range(401, 411))
# A second, disjoint catalog shares the questions and the clock, never a ticket.
TRANSFER_MATCHES = tuple(range(501, 525))
TRANSFER_DIRE = frozenset((505, 506, 507, 508, 513, 514, 515, 516, 521, 522, 523, 524))
CHAPTERS = (
    ("opening", 18),
    ("hit", 41),
    ("wave", 46),
    ("support", 188),
    ("exit", 715),
    ("support", 1140),
    ("wave", 2140),
    ("siege", 2290),
)
ROUTE = (0, 1, 2, 4, 5, 7)
SPANS = HORIZONS
ACTION_SECONDS = 10
OFFSETS = (0, 1)
CUTS = frozenset(span + offset for span in SPANS for offset in OFFSETS)
PRIMARY = {
    "opening": ("contact", 20),
    "hit": ("credit", 8),
    "wave": ("reach", 30),
    "exit": ("catch", 30),
    "support": ("participate", 20),
    "siege": ("escape", 30),
}
GOALS = {
    "opening": ("sighting", "meeting", "contact", "departure"),
    "hit": ("launch", "arrival", "credit", "increase", "cover_first", "escape", "alive"),
    "wave": ("pull", "fight", "shift", "reach", "credit"),
    "exit": (
        "leave",
        "enter",
        "clear",
        "return",
        "next_wave",
        "catch",
        "fountain",
        "resupply",
        "rotate",
    ),
    "support": ("channel", "arrive", "participate", "credit", "ally_left", "objective_end"),
    "siege": ("contact", "defend", "spend", "escape", "alive", "buyback"),
}


def cohort(index: int) -> int:
    """First wave spans three prompts. Other episodes have their own group."""
    return 1 if index < 3 else (index + 1) * 20


def player(match: int) -> PlayerKey:
    if type(match) is not int or match not in MATCHES + TRANSFER_MATCHES:
        raise ValueError("Unregistered synthetic practice")
    mirrored = match == 404 or match in TRANSFER_DIRE
    return PlayerKey(
        match,
        128 if mirrored else 0,
        6,
        "npc_dota_hero_drow_ranger",
        3 if mirrored else 2,
        "7.42a",
        6999,
        protocol_digest([SCHEMA, "simulated-perspective", match]),
    )


@dataclass(frozen=True, slots=True)
class Start:
    """Scheduled from setup alone. Neighboring starts share a chapter."""

    player: PlayerKey
    index: int
    second: int

    def __post_init__(self):
        if not (
            type(self.player) is PlayerKey
            and self.player == player(self.player.match_id)
            and type(self.index) is int
            and 0 <= self.index < len(CHAPTERS)
            and type(self.second) is int
            and self.second - self.anchor in OFFSETS
        ):
            raise ValueError("Unscheduled observer or moment")

    @property
    def topic(self):
        return CHAPTERS[self.index][0]

    @property
    def anchor(self):
        return CHAPTERS[self.index][1]

    @property
    def selection_id(self):
        return protocol_digest([SCHEMA, asdict(self)])

    def item(self, number):
        p = self.player
        return dict(
            number=number,
            selection_id=self.selection_id,
            match_id=p.match_id,
            player_slot=p.player_slot,
            hero_id=p.hero_id,
            team=p.observer_team,
            index=self.index,
            second=self.second,
            topic=self.topic,
        )


def clock(second: int, step: int = 0) -> tuple[int, int, int]:
    """The explicit synthetic calibration. A pause only advances the packet clock."""
    if type(second) is not int or second < 0 or type(step) is not int or not 0 <= step < 30:
        raise ValueError("Invalid simulated moment")
    # Two records can have identical clocks; their distinct source ordinals persist.
    return second, 30 * second + 1 + step, 30 * second + 2985 + step + 90 * (second >= 1143)


def _moment(when):
    return (
        type(when) is tuple
        and len(when) == 3
        and all(type(t) is int for t in when)
        and when == clock(when[0], when[1] - 30 * when[0] - 1)
    )


def _pair(xy):
    return (
        type(xy) is tuple and len(xy) == 2 and all(type(n) is int and abs(n) <= 20000 for n in xy)
    )


# Episode-specific names, independent of the display labels or choice vocabulary.
ACTION_KINDS = {
    "opening": frozenset({"move"}),
    "hit": frozenset("cast attack".split()),
    "wave": frozenset("hold withdraw move".split()),
    "exit": frozenset("move attack".split()),
    "support": frozenset("teleport walk".split()),
    "siege": frozenset("push guard withdraw".split()),
}
RESULT_KINDS = {
    "opening": frozenset("join opposing station ally_left".split()),
    "hit": frozenset("launch impact lethal escape".split()),
    "wave": frozenset("pulling neutral engaged join opposing position".split()),
    "exit": frozenset("neutral next position clear resupply".split()),
    "support": frozenset("channel cancel arrive ally_left objective_end fight_end".split()),
    "siege": frozenset("contact defend spend escape buyback".split()),
}
COMMON_RESULTS = frozenset("spot damage taken payment hits death spawn gap close".split())
DIRECTED = frozenset(
    (
        "cast attack teleport walk push spot join opposing ally_left launch impact lethal "
        "payment damage taken pulling neutral engaged next channel cancel arrive "
        "objective_end fight_end contact defend buyback"
    ).split()
)
MEASURED = frozenset(
    (
        "cast launch impact lethal payment damage taken hits "
        "engaged next resupply contact defend spend"
    ).split()
)
COMMANDS = frozenset().union(*ACTION_KINDS.values())
FACTS = COMMON_RESULTS.union(*RESULT_KINDS.values())


def permits(index: int, kind: str, *, commands: bool) -> bool:
    if type(index) is not int or not 0 <= index < len(CHAPTERS) or type(kind) is not str:
        return False
    topic = CHAPTERS[index][0]
    if commands:
        return kind in ACTION_KINDS[topic]
    return kind in RESULT_KINDS[topic] or kind in COMMON_RESULTS


# Coordinates are only exercise geometry. No passability or real-map claim.
_SITES = {
    "lane": (0, -4300),
    "front": (460, -4300),
    "flank": (480, -3590),
    "tower": (-990, -4300),
    "retreat": (-800, -4620),
    "camp": (-840, -3970),
    "lotus": (1160, -3700),
    "other": (-360, 710),
    "base": (-6750, -6450),
    "support": (2800, 160),
    "objective": (3020, 360),
    "river": (1570, -2220),
    "high": (5020, 4490),
    "home": (-4780, -4270),
}


def _flip(p, point):
    sign = 1 if p.observer_team == 2 else -1
    return tuple(sign * v for v in point)


def site(p, name):
    return _flip(p, _SITES[name])


SITES = frozenset(_SITES)


@dataclass(frozen=True, slots=True)
class Event:
    """One observation, independent of which overlapping clip will eventually use it."""

    player: PlayerKey
    index: int
    ordinal: int
    life: int
    kind: str
    occurred: tuple[int, int, int]
    received: tuple[int, int, int]
    known: tuple[int, int, int]
    actor: tuple[int, int] = (100, 7)
    target: tuple[int, int] | None = None
    site: str | None = None
    batch: int | None = None
    value: int | None = None
    xy: tuple[int, int] | None = None

    def __post_init__(self):
        if not (
            type(self.player) is PlayerKey
            and self.player == player(self.player.match_id)
            and type(self.index) is int
            and 0 <= self.index < len(CHAPTERS)
            and type(self.ordinal) is int
            and 0 <= self.ordinal < 10000
            and type(self.life) is int
            and 1 <= self.life < 100
            and type(self.kind) is str
            and self.kind in COMMANDS | FACTS
            and _pair(self.actor)
            and min(self.actor) >= 0
            and (self.target is None or _pair(self.target) and min(self.target) >= 0)
            and (self.site is None or type(self.site) is str and self.site in SITES)
            and (self.batch is None or type(self.batch) is int and 0 <= self.batch < 10000)
            and (self.value is None or type(self.value) is int and 0 <= self.value < 1_000_000)
            and (self.xy is None or _pair(self.xy))
            and all(_moment(t) for t in (self.occurred, self.received, self.known))
            and self.occurred <= self.received <= self.known
        ):
            raise ValueError("Invalid practice event or source clock")

    @property
    def id(self):
        p = self.player
        return f"{p.match_id}.{p.player_slot}.{self.index}.{self.life}.{self.ordinal:04}"

    def wire(self):
        return dict(
            id=self.id,
            index=self.index,
            actor=list(self.actor),
            life=self.life,
            kind=self.kind,
            occurred=list(self.occurred),
            received=list(self.received),
            known=list(self.known),
            target=list(self.target) if self.target else None,
            site=self.site,
            batch=self.batch,
            value=self.value,
            xy=list(self.xy) if self.xy else None,
        )
