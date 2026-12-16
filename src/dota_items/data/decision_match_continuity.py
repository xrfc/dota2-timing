"""Contradictions within a public exercise and between its observed slices.

Clocks and common frame fields are evidence. A matching hash only binds the
payload; it cannot prove that a later observation agrees with an earlier one.
"""

from collections import defaultdict

from dota_items.contracts.decision_match import CHAPTERS, COMMANDS, SPANS, cohort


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
