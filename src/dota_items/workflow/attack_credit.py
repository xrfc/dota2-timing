"""Small, entirely invented postdecision receipts. No cohort readers or stored artifacts."""

from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.contracts.transition_player import PlayerKey
from dota_items.data.attack_credit import (
    Credit,
    Damage,
    Death,
    Flight,
    Origin,
    Stamp,
    Strike,
    Unit,
    review,
)


def _origin(n):
    player = PlayerKey(
        n,
        0,
        9000 + n,
        "npc_dota_hero_synthetic",
        2,
        "7.42a",
        6999,
        protocol_digest(["synthetic-credit", n]),
    )
    actor = Unit(25, 4, 2, "hero")
    anchor = Stamp(100, 80)
    return Origin(protocol_digest(["synthetic-observation", n]), player, actor, anchor)


def _at(t, order=0):
    return Stamp(100 + t, 80 + t, order)


def _ranged():
    """Two shots at the same creep. A third party attacks too. Only #2 has the direct link."""
    origin = _origin(1)
    hero, b = origin.hero, origin.binding
    ally, target = Unit(30, 6, 2, "hero"), Unit(52, 1, 3, "lane")
    other = Unit(53, 3, 3, "lane")
    return review(
        origin,
        strikes=(
            Strike(
                b,
                hero,
                target,
                1,
                "ranged",
                order=_at(1),
                start=_at(2),
                release=_at(4),
                impact=_at(14),
                retired=_at(15),
                flight=Flight(400, 1000),
            ),
            Strike(b, ally, target, 1, "ranged", release=_at(9), retired=_at(41)),
            Strike(
                b,
                hero,
                target,
                2,
                "ranged",
                start=_at(20),
                release=_at(23),
                impact=_at(38),
                retired=_at(40),
                flight=Flight(400, 1000),
            ),
            Strike(b, hero, other, 3, "ranged", release=_at(45), retired=_at(55)),
        ),
        damage=(
            Damage(b, 1, hero, target, _at(14, 1), 36, 1),
            Damage(b, 2, hero, target, _at(38, 1), 28, 2),
            Damage(b, 3, hero, other, _at(54), 11),
        ),
        deaths=(Death(b, 1, target, _at(39), 2), Death(b, 2, other, _at(58))),
        credits=(Credit(b, 1, target, hero, 0, _at(40)), Credit(b, 2, other, ally, 1, _at(59))),
        observed_last_hit_delta=1,
    )


def _melee():
    origin = _origin(2)
    hero, b = origin.hero, origin.binding
    target = Unit(52, 8, 3, "siege")
    return review(
        origin,
        strikes=(Strike(b, hero, target, 5, "melee", start=_at(1)),),
        damage=(Damage(b, 9, hero, target, _at(12), 31, 5),),
        deaths=(Death(b, 3, target, _at(12, 1), 9),),
        credits=(Credit(b, 3, target, hero, 0, _at(13)),),
        observed_last_hit_delta=1,
    )


def _incomplete():
    origin = _origin(3)
    hero, b = origin.hero, origin.binding
    a, newer = Unit(52, 1, 3, "lane"), Unit(52, 2, 3, "lane")
    return review(
        origin,
        strikes=(Strike(b, hero, a, 1, "ranged", release=_at(2)),),
        deaths=(Death(b, 1, a, _at(12)), Death(b, 2, newer, _at(30))),
        credits=(Credit(b, 2, newer, hero, 0, _at(31)),),
        observed_last_hit_delta=1,
    )


def examples():
    """The three records are independent. Their invented counts are not performance metrics."""
    return dict(
        synthetic_only=True,
        real_fits=0,
        ranged=_ranged(),
        melee=_melee(),
        missing_link=_incomplete(),
    )
