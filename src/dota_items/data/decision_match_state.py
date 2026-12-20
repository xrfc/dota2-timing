"""Strictly the observer's knowledge. No future availability or answers."""

from dota_items.contracts.decision_match import SITES, clock

_NUMBERS = (
    "health mana hits gold speed attack_range camp_seen wave_eta ally_eta objective_eta "
    "tp_min respawn allies enemies"
).split()
_FLAGS = "tower ready skill route tp landing buyback".split()
_FIELDS = set(
    "source clock status actor life xy sites units seen batch target trigger starting_pair".split()
    + _NUMBERS
    + _FLAGS
)


def _pair(value, *, entity=False):
    return (
        type(value) is list
        and len(value) == 2
        and all(type(n) is int and (0 if entity else -20000) <= n <= 20000 for n in value)
    )


def _units(s, a):
    identities = {100}
    expected = {"support": "hero", "siege": "building"}.get(s.topic, "lane")
    for u in a["units"]:
        if not (
            type(u) is dict
            and u.keys() == {"entity", "kind", "team", "xy", "hp", "batch"}
            and _pair(u["entity"], entity=True)
            and u["entity"][0] not in identities
            and u["kind"] in ("hero", "neutral", "building", "lane")
            and type(u["team"]) is int
            and (u["team"] == 4 if u["kind"] == "neutral" else u["team"] in (2, 3))
            and _pair(u["xy"])
            and type(u["hp"]) is int
            and 0 < u["hp"] < 1_000_000
            and (u["batch"] is None or type(u["batch"]) is int and 0 <= u["batch"] < 10000)
        ):
            raise ValueError("Unbound current sighting")
        identities.add(u["entity"][0])
        if u["entity"] == a["target"] and (
            u["team"] != 5 - s.player.observer_team
            or u["kind"] != expected
            or expected == "lane"
            and u["batch"] != a["batch"]
        ):
            raise ValueError("Incompatible type, side or batch for the visible target")
    for u in a["seen"]:
        if not (
            type(u) is dict
            and u.keys() == {"entity", "at", "xy"}
            and _pair(u["entity"], entity=True)
            and u["entity"][0] not in identities
            and _pair(u["xy"])
            and type(u["at"]) is list
            and len(u["at"]) == 3
            and all(type(n) is int for n in u["at"])
            and u["at"] == list(clock(u["at"][0]))
            and u["at"][0] < s.second
        ):
            raise ValueError("Unconfirmed earlier sighting")
        identities.add(u["entity"][0])


def _opening(s, a):
    prior = a["starting_pair"]
    if s.topic != "opening" or a["status"] == "missing":
        if prior is not None:
            raise ValueError("Unregistered opening sample")
        return
    if not (
        type(prior) is dict
        and prior.keys() == {"clock", "actor", "life", "ally", "actor_xy", "ally_xy"}
        and prior["clock"] == list(clock(0))
        and all(type(t) is int for t in prior["clock"])
        and _pair(prior["actor"], entity=True)
        and prior["actor"] == a["actor"]
        and type(prior["life"]) is int
        and prior["life"] == a["life"]
        and _pair(prior["ally"], entity=True)
        and prior["ally"] == [200, 3]
        and _pair(prior["actor_xy"])
        and _pair(prior["ally_xy"])
    ):
        raise ValueError("Unbound historical opening positions")


def validate(s, a):
    if not (
        type(a) is dict
        and a.keys() == _FIELDS
        and a["source"] == s.player.source_identity
        and a["clock"] == list(clock(s.second))
        and all(type(t) is int for t in a["clock"])
        and a["status"] in ("alive", "missing", "dead")
        and type(a["life"]) is int
        and 1 <= a["life"] < 100
        and (
            a["actor"] is None
            if a["status"] == "missing"
            else a["actor"] == [100, 7] and _pair(a["actor"])
        )
        and (a["xy"] is None if a["status"] != "alive" else _pair(a["xy"]))
        and type(a["sites"]) is dict
        and a["sites"].keys() == SITES
        and all(_pair(point) for point in a["sites"].values())
        and type(a["units"]) is list
        and type(a["seen"]) is list
        and (a["batch"] is None or type(a["batch"]) is int and 0 <= a["batch"] < 10000)
        and (a["target"] is None or _pair(a["target"], entity=True) and a["target"] != a["actor"])
        and all(a[k] is None or type(a[k]) is int and 0 <= a[k] < 1_000_000 for k in _NUMBERS)
        and all(a[k] is None or type(a[k]) is bool for k in _FLAGS)
        and (a["camp_seen"] is None or a["camp_seen"] <= s.second)
        and a["trigger"] in (None, "death", "roshan")
        and (
            a["status"] == "alive"
            or all(a[k] is None for k in ("health", "mana", "hits", "ready", "skill"))
        )
        and (a["status"] != "missing" or not (a["units"] or a["seen"] or a["target"]))
    ):
        raise ValueError("Wrong match, clock, perspective or observer fields")
    _units(s, a)
    _opening(s, a)
