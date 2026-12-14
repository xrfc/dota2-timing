"""Immutable invented traces on a small practice map. No labels or selection policy.

Times in the script are game seconds. A sighting describes what the observer
can see, never the death of a unit that simply moves out of view. The world
ledger includes off-player impacts as well as explicit self receipts.
"""

from dataclasses import dataclass
from functools import cache
from itertools import pairwise

from dota_items.contracts.decision_case import Camp, Position, Target

MATCHES = (301, 302, 303)
LANE = (0, -4300)
TOWER = (1160, -4300)
CAMP = Camp(9, (-690, -3900), 195)
SECOND = Camp(10, (-1210, -3910), 175)
HOME = (-6750, -6450)
SELF = 100


@dataclass(frozen=True, slots=True)
class Sighting:
    target: Target
    start: int
    stop: int  # inclusive tick-start sample
    origin: Position
    hp: int
    drift: Position = (0, 0)

    def at(self, t):
        x, y = self.origin
        dx, dy = self.drift
        return x + (t - self.start) * dx, y + (t - self.start) * dy


@dataclass(frozen=True, slots=True)
class Entry:
    second: int
    tick: int  # offset within second, 1..29
    kind: str
    target: int | None = None
    amount: int | None = None
    source: int = SELF
    site: int | None = None
    receipt: int = 0  # whole seconds of transport latency
    confirmation: int = 0  # additional seconds pending other evidence


@dataclass(frozen=True, slots=True)
class World:
    knots: tuple
    contacts: tuple[Sighting, ...]
    ledger: tuple[Entry, ...]
    blackout: tuple[int, ...] = ()
    serial_from: int = 900
    respawn: int | None = None
    incomplete: tuple[tuple[int, str], ...] = ()

    def position(self, t):
        for (s, (x, y)), (u, (a, b)) in pairwise(self.knots):
            if s <= t <= u:
                k = (t - s) / (u - s)
                return round(x + (a - x) * k), round(y + (b - y) * k)
        raise ValueError("Outside practice world")


class _Scene:
    def __init__(self):
        self.contacts = []
        self.ledger = []

    def add(self, *args, **kwargs):
        self.ledger.append(Entry(*args, **kwargs))

    def hero(self, n, start, stop, position, drift=(0, 0), *, team=3):
        self.contacts.append(
            Sighting(Target((n, 1), team, "hero"), start, stop, position, 950, drift)
        )

    def camp(self, n, start, stop, hp, *, area=CAMP, shift=0):
        x, y = area.center
        self.contacts.append(
            Sighting(Target((n, 1), 4, "neutral"), start, stop, (x + shift, y), hp)
        )

    def hit(self, t, n, amount, gold=None, *, source=SELF, receipt=0, confirmation=0):
        if source == SELF:
            self.add(t, 3, "release", n)
        self.add(t, 13, "impact", n, amount, source=source)
        if gold is not None:
            self.add(
                t, 18, "payment", n, gold, source=source, receipt=receipt, confirmation=confirmation
            )

    def wave(self, t, *, first=None, second=None, stop=None, miss=False, offset=0):
        """Two visible members from each wave. Untaken units can leave observation."""
        for k, earned in enumerate((first, second)):
            n = 300 + 2 * ((t - 600) // 30) + k
            hp = (74 if k == 0 else 86) if earned or miss else 240
            self.contacts.append(
                Sighting(
                    Target((n, 1), 3, "lane"),
                    t,
                    earned or stop or t + 15,
                    (300 + offset + 60 * k, -4300 + 40 * k),
                    hp,
                    (-22, 0),
                )
            )
            if earned:
                self.hit(earned, n, hp, 38 + k * 3)

    def build(self, path, **kwargs):
        return World(
            tuple(path),
            tuple(sorted(self.contacts, key=lambda u: (u.target.entity, u.start))),
            tuple(sorted(self.ledger, key=lambda e: (e.second, e.tick))),
            **kwargs,
        )


def _river():
    s = _Scene()
    for t, first, second in [
        (600, 604, 613),
        (630, 633, 639),
        (660, 663, None),
        (720, 724, 730),
        (750, None, 758),
        (780, 784, 790),
        (810, 811, 816),
        (840, 846, 852),
        (870, 873, 881),
    ]:
        s.wave(t, first=first, second=second)
    s.wave(690, stop=693)
    s.hero(200, 600, 603, (720, -3820), (-80, 0))
    s.hero(201, 600, 604, (930, -3970), (-90, 0))
    s.hero(206, 600, 645, (-265, -4480), team=2)
    s.camp(410, 609, 621, 136)
    s.hit(618, 410, 68)
    s.hit(621, 410, 68, 32, receipt=1, confirmation=1)
    s.add(622, 5, "clear", site=9, receipt=1, confirmation=1)
    s.hero(202, 648, 655, (930, -4200), (-55, 0))
    s.add(649, 10, "hurt", 202, 260, source=202)
    s.add(651, 10, "hurt", 202, 108, source=202)
    s.camp(411, 672, 691, 292)
    for t in (678, 682, 687):
        s.hit(t, 411, 73)
    s.hit(691, 411, 73, 45)
    s.add(692, 5, "clear", site=9)
    s.add(708, 5, "empty", site=9)
    s.hero(206, 730, 744, (-530, -4140), team=2)
    s.camp(412, 732, 739, 160, shift=50)
    s.camp(413, 732, 742, 80, shift=-50)
    s.hit(738, 412, 74)
    s.add(739, 4, "cancel", 412)
    s.hit(739, 412, 86, 27, source=206)
    s.hit(742, 413, 80, 21)
    s.add(743, 5, "clear", site=9)
    s.camp(414, 744, 748, 164, area=SECOND)
    s.hero(203, 747, 752, (-1380, -3840), (60, 0))
    s.add(746, 6, "cancel", 414)
    s.hit(747, 414, 74)
    s.hit(748, 414, 90, 39, source=203)
    s.add(749, 6, "hurt", 203, 130, source=203)
    s.add(749, 12, "clear", site=10)
    s.camp(415, 788, 795, 81)
    s.camp(416, 788, 805, 98, shift=65)
    s.hit(795, 415, 81, 23, receipt=5, confirmation=2)
    s.hero(206, 800, 807, (-790, -4010), team=2)
    s.hit(805, 416, 98, 29, source=206)
    s.add(806, 4, "clear", site=9, confirmation=1)
    s.add(866, 3, "empty", site=9)
    return s.build(
        [
            (600, (-180, -4300)),
            (610, (140, -4300)),
            (614, LANE),
            (617, CAMP.center),
            (624, CAMP.center),
            (628, LANE),
            (642, LANE),
            (643, (25, -4300)),
            (648, (900, -4300)),
            (651, (900, -4300)),
            (656, (-90, -4300)),
            (665, (120, -4300)),
            (672, LANE),
            (675, CAMP.center),
            (695, CAMP.center),
            (700, LANE),
            (704, LANE),
            (707, CAMP.center),
            (709, CAMP.center),
            (713, LANE),
            (724, (80, -4300)),
            (734, LANE),
            (737, CAMP.center),
            (743, CAMP.center),
            (746, SECOND.center),
            (749, SECOND.center),
            (755, LANE),
            (760, (150, -4300)),
            (763, (-125, -4250)),
            (766, (160, -4260)),
            (770, LANE),
            (784, (100, -4300)),
            (791, LANE),
            (794, CAMP.center),
            (796, CAMP.center),
            (799, LANE),
            (801, LANE),
            (804, CAMP.center),
            (807, CAMP.center),
            (810, LANE),
            (817, (-100, -4300)),
            (841, (-100, -4300)),
            (846, LANE),
            (856, LANE),
            (859, CAMP.center),
            (866, CAMP.center),
            (870, LANE),
            (899, (50, -4300)),
        ],
        blackout=(861, 862),
        serial_from=863,
        incomplete=((804, "neutral_gold"), (840, "lane_gold")),
    )


def _ridge():
    s = _Scene()
    s.wave(600, miss=True)
    for t, first, second in (
        (630, 633, 640),
        (660, 664, 669),
        (690, 693, 700),
        (720, None, None),
        (750, None, None),
        (780, 782, 787),
        (810, 814, 822),
        (840, 844, 852),
        (870, 871, 879),
    ):
        s.wave(t, first=first, second=second)
    s.hero(200, 600, 624, (610, -3900))
    s.hero(201, 600, 625, (710, -3840))
    s.hero(206, 610, 644, (-320, -4560), team=2)
    s.hero(207, 650, 656, (1060, -4110), (-65, 0))
    s.camp(420, 670, 708, 250)
    s.hit(676, 420, 82)
    s.hero(204, 677, 686, (-880, -3730), (55, 0))
    s.add(678, 11, "hurt", 204, 154, source=204)
    s.add(679, 6, "cancel", 420)
    s.hero(204, 707, 716, (-860, -3950))
    s.hit(707, 420, 84)
    s.hit(708, 420, 84, 34, source=204)
    s.add(708, 22, "hurt", 204, 381, source=204)
    s.add(709, 4, "clear", site=9)
    s.add(710, 12, "hurt", 204, 465, source=204)
    s.add(710, 19, "death", receipt=2, confirmation=2)
    s.camp(421, 793, 806, 152)
    s.hit(798, 421, 76)
    s.hit(806, 421, 76, 26)
    s.add(807, 5, "clear", site=9)
    s.camp(422, 850, 860, 154)
    s.add(857, 4, "cancel", 422)
    s.hit(858, 422, 77)
    s.hit(860, 422, 77, 37)
    s.add(861, 5, "clear", site=9, confirmation=1)
    return s.build(
        [
            (600, (-140, -4300)),
            (621, (110, -4300)),
            (641, LANE),
            (648, (980, -4300)),
            (649, (980, -4300)),
            (654, LANE),
            (671, LANE),
            (675, CAMP.center),
            (679, CAMP.center),
            (683, LANE),
            (702, LANE),
            (706, CAMP.center),
            (710, CAMP.center),
            (733, CAMP.center),
            (734, HOME),
            (764, LANE),
            (790, (80, -4300)),
            (794, LANE),
            (797, CAMP.center),
            (809, CAMP.center),
            (813, LANE),
            (829, (120, -4300)),
            (853, LANE),
            (856, CAMP.center),
            (863, CAMP.center),
            (867, LANE),
            (899, (-120, -4300)),
        ],
        blackout=(800, 801),
        serial_from=803,
        respawn=734,
        incomplete=((679, "damage_received"),),
    )


def _steady():
    s = _Scene()
    path = []
    for t in range(600, 900, 30):
        s.wave(t, first=t + 4, second=t + 11)
        path.extend(((t, (-100, -4300)), (t + 11, (100, -4300)), (t + 19, LANE)))
    return s.build([*path, (899, LANE)])


@cache
def world(match):
    """No archive loader. Each script is independent of the evaluation key."""
    return {301: _river, 302: _ridge, 303: _steady}[match]()
