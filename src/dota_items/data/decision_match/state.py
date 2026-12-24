"""Decision-match state validation, cross-window continuity and event ledger."""

from collections import defaultdict

from dota_items.contracts.decision_match import (
    ACTION_SECONDS,
    CHAPTERS,
    COMMANDS,
    CUTS,
    DIRECTED,
    MEASURED,
    OFFSETS,
    SITES,
    SPANS,
    Event,
    clock,
    cohort,
    permits,
)

# --- from decision_match_state.py ---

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


# --- from decision_match_continuity.py ---


def provenance(state, e):
    """Fixed sites are the marked points of this exercise, not game geometry."""
    topic = CHAPTERS[e.index][0]
    if topic == "exit":
        return  # The transition projection has independent camp and wave keys.
    if (
        e.kind in COMMANDS or e.kind in ("close", "spend", "ally_left", "escape", "buyback")
    ) and e.batch != cohort(e.index):
        raise ValueError("A different cohort cannot attest this observation")
    fixed = {
        "cast": ("lane",),
        "contact": ("high",),
        "defend": ("home",),
        "spend": ("high", "home"),
    }
    if topic == "wave" and e.kind in ("pulling", "neutral", "engaged") and e.site == "camp":
        fixed[e.kind] = ("camp",)
    if topic == "siege":
        fixed["withdraw"] = ("retreat",)
        if e.kind == "defend" and e.target != (291, e.batch):
            raise ValueError("Wrong home defense target")
    if e.kind in fixed and (e.site not in fixed[e.kind] or list(e.xy) != state["sites"][e.site]):
        raise ValueError("Event outside the designated location")


def _roles(s, state, rows):
    units = {u["entity"][0]: u for u in state["units"]}
    # These hero indices are explicitly assigned by the exercise. A later
    # generation of a lane unit, however, may belong to a different wave.
    heroes = {100, 200, 210}
    heroes.update(i for i, u in units.items() if u["kind"] == "hero")
    heroes.update(u["entity"][0] for u in state["seen"])
    lanes = {
        tuple(u["entity"]): (u["batch"], u["team"]) for u in units.values() if u["kind"] == "lane"
    }
    own = s.player.observer_team
    positions = set()
    lethal = set()
    victims = set()
    revivals = set()
    shot_targets = {}
    serials = defaultdict(lambda: defaultdict(set))
    for e in rows:
        topic = CHAPTERS[e.index][0]
        allied = e.kind in ("join", "pulling", "engaged")
        opposing = e.kind == "opposing" or (
            topic == "wave" and e.kind == "payment" and e.site == "lane"
        )
        if allied or opposing:
            role = e.batch, own if allied else 5 - own
            if e.target[0] in heroes or lanes.setdefault(e.target, role) != role:
                raise ValueError("Lane identity changed team, wave or role")
        elif topic == "hit" and e.kind in ("attack", "launch", "impact", "lethal", "payment"):
            if e.target[0] in heroes:
                raise ValueError("A hero cannot witness the target creep")
            instant = e.index, e.life, e.occurred, e.target[0]
            if shot_targets.setdefault(instant, e.target) != e.target:
                raise ValueError("Contradictory target generations at the same shot instant")
        if e.kind in ("join", "opposing"):
            unit = units.get(e.target[0])
            team = own if e.kind == "join" else 5 - own
            if unit and (unit["kind"] != "lane" or unit["team"] != team):
                raise ValueError("An incompatible unit cannot represent a lane")
            if (
                unit
                and e.batch == unit["batch"]
                and not any(
                    r.kind == e.kind
                    and r.occurred == e.occurred
                    and r.target == tuple(unit["entity"])
                    for r in rows
                )
            ):
                raise ValueError("Unregistered generation at the meeting point")
        if e.kind in ("join", "opposing", "station", "position", "hits"):
            owner = e.target if e.kind in ("join", "opposing") else e.actor
            key = e.occurred, owner, e.kind
            if key in positions:
                raise ValueError("Two observations assigned to the same instant")
            positions.add(key)
        if e.kind == "lethal":
            key = e.life, e.index, e.value
            if key in lethal:
                raise ValueError("One single-target projectile killed twice")
            if e.target in victims:
                raise ValueError("The same target died twice")
            lethal.add(key)
            victims.add(e.target)
        if e.kind == "buyback":
            if (e.index, e.target) in revivals:
                raise ValueError("Repeated buyback for the same casualty")
            revivals.add((e.index, e.target))
        if (
            e.kind
            in ("attack", "launch", "impact", "lethal", "damage", "payment", "join", "opposing")
            and e.target
        ):
            serials[e.life, e.target[0]][e.occurred].add(e.target[1])
    for times in serials.values():
        history = set()
        current = set()
        for stamp in sorted(times):
            generations = times[stamp]
            if history.intersection(generations - current):
                raise ValueError("A replaced entity returned in the same observation")
            history.update(generations)
            current = generations


def _life(rows):
    deaths = {}
    released = []
    for e in sorted(rows, key=lambda r: r.occurred):
        if e.kind == "death":
            if e.life in deaths:
                raise ValueError("Repeated death in one life")
            deaths[e.life] = e.occurred
        if e.kind == "launch":
            released.append(e)
        if e.life not in deaths or e.occurred <= deaths[e.life]:
            continue
        topic = CHAPTERS[e.index][0]
        if (
            topic == "hit"
            and e.kind in ("payment", "damage")
            and any(
                r.life == e.life
                and r.index == e.index
                and r.occurred < deaths[e.life]
                and (e.kind != "payment" or e.target == r.target)
                for r in released
            )
        ):
            # An earlier projectile may continue. It cannot by itself establish
            # an uninterrupted release-to-credit chain across death.
            continue
        if (
            e.kind in COMMANDS
            or e.kind
            in (
                "launch",
                "station",
                "position",
                "arrive",
                "channel",
                "payment",
                "contact",
                "defend",
                "spend",
            )
            or e.kind == "escape"
            and topic == "siege"
            or e.kind == "damage"
            and topic == "support"
        ):
            raise ValueError("Action outside the player's life")


def consistent(s, state, actions, results):
    if s.topic == "exit":
        return
    rows = (*actions, *results)
    for e in rows:
        provenance(state, e)
    _roles(s, state, rows)
    _life(rows)


def _shared_departure_frame(p, events):
    a = p["state"]
    frame = [r for r in events if r["index"] == p["item"]["index"] and r["occurred"] == a["clock"]]
    positions = [r for r in frame if r["kind"] == "position"]
    if len(positions) != int(a["status"] == "alive") or any(
        (r["life"], r["actor"], r["xy"], r["value"])
        != (a["life"], a["actor"], a["xy"], a["health"])
        for r in positions
    ):
        raise ValueError("Departure starting position changed between adjacent projections")
    for kind, unit in (("next", "lane"), ("neutral", "neutral"), ("spot", "hero")):
        samples = sorted(
            (r["life"], r["target"], r["xy"], r["value"], r["batch"] if kind == "next" else None)
            for r in frame
            if r["kind"] == kind
        )
        before = sorted(
            (a["life"], u["entity"], u["xy"], u["hp"], u["batch"] if kind == "next" else None)
            for u in a["units"]
            if u["kind"] == unit and u["team"] != p["item"]["team"]
        )
        if samples != before:
            raise ValueError("Inconsistent unit samples at the shared frame")


def cumulative_hits(evidence):
    """Merge already disclosed readouts by game tick, independent of delivery order."""
    timelines = defaultdict(dict)

    def record(observer, subject, tick, value):
        if type(value) is not int or value < 0:
            raise ValueError("Last-hit count must be a nonnegative integer")
        readings = timelines[observer, tuple(subject["actor"]), subject["life"]]
        if readings.setdefault(tick, value) != value:
            raise ValueError("Last-hit counts differ at the same instant")

    for p, _, outcome in evidence:
        state, item = p["state"], p["item"]
        observer = item["match_id"], item["player_slot"], state["source"]
        if state["hits"] is not None:
            record(observer, state, state["clock"][1], state["hits"])
        for e in outcome["events"]:
            if e["kind"] == "hits":
                record(observer, e, e["occurred"][1], e["value"])

    for readings in timelines.values():
        lower = 0
        for tick in sorted(readings):
            value = readings[tick]
            if value < lower:
                raise ValueError("Last-hit count contradicts a prior observation")
            lower = value


def history(evidence):
    """For explicitly revealed batches only. Never read another clip on a blind request."""
    evidence = tuple(evidence)
    cumulative_hits(evidence)
    ledgers = defaultdict(dict)
    previous = {}
    camps = {}
    covered_until = {}
    for p, _, outcome in evidence:
        m = p["item"]["match_id"]
        a = p["state"]
        now = a["clock"]
        prior = previous.get(m)
        if prior and (
            prior["state"]["source"] != a["source"] or prior["state"]["life"] > a["life"]
        ):
            raise ValueError("Timeline changed its observer or reverted to a prior life")
        if a["camp_seen"] is not None:
            key = m, tuple(a["sites"]["camp"])
            if camps.get(key, -1) > a["camp_seen"]:
                raise ValueError("Last sighting of a camp moved backwards")
            camps[key] = a["camp_seen"]
        events = ledgers[m]
        known = [e for e in events.values() if e["known"] <= now]
        if prior and p["item"]["topic"] == "exit" and prior["item"]["index"] == p["item"]["index"]:
            _shared_departure_frame(p, known)
        for e in known:
            if e["kind"] == "death" and e["life"] == a["life"] and a["status"] == "alive":
                raise ValueError("A new life is required after confirmed death")
            if e["kind"] == "lethal" and any(u["entity"] == e["target"] for u in a["units"]):
                raise ValueError("A killed creep reappeared with the same identity")
            if e["kind"] == "spot":
                if (
                    a["status"] != "missing"
                    and now[0] <= covered_until[e["id"]]
                    and not any(u["entity"] == e["target"] for u in (*a["units"], *a["seen"]))
                ):
                    raise ValueError("Confirmed sighting lost in overlapping observations")
                for u in a["seen"]:
                    if u["entity"] == e["target"] and (
                        u["at"] < e["occurred"] or u["at"] == e["occurred"] and u["xy"] != e["xy"]
                    ):
                        raise ValueError("Earlier sighting contradicts an observed location")
        for r in outcome["events"]:
            if r["kind"] == "spot":
                covered_until[r["id"]] = now[0] + SPANS[-1]
            if events.setdefault(r["id"], r) != r:
                raise ValueError("An event changed inside an overlapping result")
        previous[m] = p


# --- from decision_match_ledger.py ---

_FRAMES = set("position hits spawn resupply neutral next spot".split())


def _valid(s, e, commands):
    topic, start = CHAPTERS[e.index]
    span = ACTION_SECONDS if commands else SPANS[-1]
    if not (
        e.player == s.player
        and e.actor == (100, 7)
        and permits(e.index, e.kind, commands=commands)
        and clock(max(start, s.second))
        < e.occurred
        <= e.known
        <= clock(min(start + OFFSETS[-1], s.second) + span)
        and (e.batch is not None or e.kind == "gap")
        and (e.kind not in DIRECTED or e.target)
        and (e.kind not in MEASURED or e.value is not None)
        and (e.kind not in ("launch", "impact", "lethal", "payment") or e.value)
        and (e.kind in ("gap", "hits", "spot", "position", "close", "death") or e.site)
        and (e.kind in ("gap", "close", "hits", "death", "attack") or e.xy)
    ):
        return False
    if e.kind == "close":
        return (
            e.occurred[0] - start in CUTS
            and e.occurred == clock(e.occurred[0]) == e.known
            and e.xy is e.target is e.value is e.site is None
        )
    if e.kind == "gap":
        return e.xy is e.target is e.site is None and e.value in (0, 1, 2)
    if commands and e.kind != "cast" and e.value is not None:
        return False
    if e.kind in ("spot", "buyback"):
        return e.target == (210, 5)
    if e.kind in ("ally_left", "cast") or e.kind == "escape" and topic == "hit":
        return e.target == (200, 3)
    if topic == "exit" and e.kind in ("position", "neutral"):
        return e.value is not None
    return True


def checked(s, rows, *, commands):
    if type(rows) is not tuple or any(type(e) is not Event for e in rows):
        raise ValueError("Expected bound observations")
    if len({r.id for r in rows}) != len(rows):
        raise ValueError("Repeated source identifier")
    streams = defaultdict(list)
    for e in rows:
        if not _valid(s, e, commands):
            raise ValueError("Invalid practice observation or reveal interval")
        streams[e.index, e.life].append(e)
    for events in streams.values():
        # A later, richer clip can reveal an impossible earlier seal. Never
        # silently drop the pending evidence or certify a zero in that slice.
        closed = set()
        for e in events:
            if e.kind != "close":
                continue
            if e.occurred in closed or any(
                r.occurred <= e.occurred and (r.kind == "gap" or r.known > e.occurred)
                for r in events
            ):
                raise ValueError("Overlapping or premature closure")
            closed.add(e.occurred)
    return tuple(sorted(rows, key=lambda r: (r.known, r.occurred, r.id)))


def departure_samples(state, results):
    """Observed transition frames are strict whole seconds, combat packets are not."""
    positions = {}
    holes = set()
    units = set()
    membership = {tuple(u["entity"]): u["batch"] for u in state["units"] if u["kind"] == "lane"}
    death = None
    spawned = None
    for e in sorted(results, key=lambda e: (e.occurred, e.id)):
        at = e.occurred
        if e.kind == "death" and e.life == state["life"]:
            death = at
        if e.kind == "gap":
            if at in holes or at != clock(at[0]):
                raise ValueError("Duplicate or uncalibrated frame gap")
            holes.add(at)
        if e.kind not in _FRAMES:
            continue
        if not at == clock(at[0]) == e.known:
            raise ValueError("Unexpected sample clock")
        if e.kind == "spawn":
            if not (death and death < at and e.life == state["life"] + 1 and spawned is None):
                raise ValueError("Unbound life segment")
            spawned = at
        if e.kind == "position":
            name = next(
                (k for k in ("lane", "camp", "base", "other") if state["sites"][k] == list(e.xy)),
                None,
            )
            if (
                at in positions
                or e.site != name
                or e.batch != state["batch"]
                or (death and at >= death and e.life == state["life"])
            ):
                raise ValueError("Inconsistent player frame")
            positions[at] = e
        if e.target:
            key = at, e.target[0]
            if key in units:
                raise ValueError("Two samples of one entity at the same tick")
            units.add(key)
        if e.kind == "next" and membership.setdefault(e.target, e.batch) != e.batch:
            raise ValueError("A registered member changed waves")
    for t, position in positions.items():
        if t in holes or position.life != state["life"] + int(spawned is not None and t >= spawned):
            raise ValueError("Missing or unbound player frame")
    for e in results:
        if e.kind in ("hits", "resupply", "spawn"):
            a = positions.get(e.occurred)
            if not a or (a.life, a.xy, a.site, a.batch) != (e.life, e.xy, e.site, e.batch):
                raise ValueError("No matching player for resource sample")
