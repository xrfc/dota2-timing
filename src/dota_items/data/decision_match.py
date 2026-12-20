"""Independent questions for each period of the invented match.

A goal is an existential claim within this clip, not a judgment of play quality.
A complete channel is needed to *exclude* an occurrence. A positive observation
survives an unrelated later gap. Joins require identity, source order and clock.
"""

from math import dist

from dota_items.contracts.decision_match import GOALS, PRIMARY, SPANS, clock

from .decision_match_continuity import consistent
from .decision_match_ledger import checked, departure_samples
from .decision_match_state import validate


def _has(state, kind, mine):
    if state["status"] == "missing":
        return None
    return any(u["kind"] == kind and (u["team"] == mine if mine else True) for u in state["units"])


def forecast(s, state):
    """Precommitted hypotheses, deliberately simple and allowed to be wrong."""
    topic = s.topic
    name, span = PRIMARY[topic]
    own = s.player.observer_team
    wave = _has(state, "lane", 5 - own)
    ally = _has(state, "hero", own)
    switch = state["route"]
    actor = state["xy"]
    if topic == "opening":
        conditions = (wave, ally, switch)
    elif topic == "hit":
        unit = next((u for u in state["units"] if u["entity"] == state["target"]), None)
        reach = low = None
        if unit:
            low = unit["hp"] <= 90
            if actor and state["attack_range"] is not None:
                reach = dist(actor, unit["xy"]) <= state["attack_range"]
        conditions = (reach, low, state["ready"])
    elif topic == "wave":
        age = state["camp_seen"]
        conditions = (wave, None if age is None else s.second - age <= 5, ally)
    elif topic == "exit":
        conditions = (
            state["tower"],
            _has(state, "neutral", None),
            None if state["wave_eta"] is None else True,
        )
    elif topic == "support":

        def in_time(end):
            if state["tp_min"] is not None and end is not None:
                return state["tp_min"] <= end

        conditions = (
            state["tp"],
            state["landing"],
            in_time(state["ally_eta"]),
            in_time(state["objective_eta"]),
        )
    else:
        conditions = (state["buyback"], state["skill"], switch)
    prediction = "unknown"
    if state["status"] == "alive":
        prediction = "no" if False in conditions else "yes" if all(conditions) else "unknown"
    return dict(goal=name, span=span, prediction=prediction)


def _verdict(status, *events):
    return dict(status=status, refs=list(dict.fromkeys(e.id for e in events if e is not None)))


def _yes(*events):
    return _verdict("yes", *events)


def _unknown(*events):
    return _verdict("unknown", *events)


def _conflict(*events):
    return _verdict("conflict", *events)


def _order(e):
    return e.occurred, e.id


def _first(seq):
    return next(iter(seq), None)


class _Scope:
    def __init__(self, s, state, actions, results, span):
        self.s = s
        self.state = state
        self.batch = state["batch"]
        self.target = tuple(state["target"] or ())
        self.end = clock(s.second + span)
        self.side = s.player.observer_team
        self.rows = sorted(
            (
                e
                for e in (*actions, *results)
                if (
                    e.index == s.index
                    and e.known <= self.end
                    and e.life == state["life"]
                    and list(e.actor) == state["actor"]
                )
            ),
            key=_order,
        )
        self.gap = self.one("gap")
        self.seal = self.one("close", occurred=self.end)
        self.complete = self.seal is not None and self.gap is None
        self.death = self.one("death")
        self.spawn = _first(
            e
            for e in results
            if e.index == s.index
            and e.known <= self.end
            and e.kind == "spawn"
            and e.life == state["life"] + 1
            and list(e.actor) == state["actor"]
        )

    yes = staticmethod(_yes)
    unknown = staticmethod(_unknown)
    conflict = staticmethod(_conflict)

    def all(self, kind, **fields):
        return [
            r
            for r in self.rows
            if r.kind == kind and all(getattr(r, k) == v for k, v in fields.items())
        ]

    def one(self, kind, **fields):
        return _first(self.all(kind, **fields))

    def payments(self, target):
        # The same victim cannot be paid twice just because one receipt
        # names another site or batch. Check those labels only after grouping.
        return self.all("payment", target=target)

    def absent(self, *refs):
        if self.complete:
            return _verdict("no", *refs, self.seal)
        return _unknown(*refs, self.gap)

    def observed(self, kind, **fields):
        row = self.one(kind, **fields)
        return _yes(row) if row else self.absent()

    def alive(self):
        if self.death:
            return _verdict("no", self.death)
        return _yes(self.seal) if self.complete else _unknown(self.gap)

    def continuous(self, start, end):
        return not any(
            r.kind in ("death", "gap", "spawn") and start.occurred <= r.occurred <= end.occurred
            for r in self.rows
        )


def _meeting(c, b):
    own = c.all("join", batch=b, site="lane")
    other = c.all("opposing", batch=b, site="lane")
    candidates = [
        (a, z)
        for a in own
        for z in other
        if (
            a.occurred == z.occurred
            and a.target
            and z.target
            and a.target != z.target
            and a.xy
            and z.xy
            and dist(a.xy, z.xy) <= 250
        )
    ]
    if not candidates:
        return c.absent(*(own + other)), ()
    # The first crossing is one instant, not whichever of the simultaneous
    # packets happened to be assigned the smallest source ordinal.
    at = candidates[0][0].occurred
    pairs = sorted(
        (pair for pair in candidates if pair[0].occurred == at),
        key=lambda pair: (pair[0].target, pair[1].target),
    )
    members = [e for pair in pairs for e in pair]
    slots = {r.target[0]: r.target for r in members}
    if any(r.target[0] in slots and r.target != slots[r.target[0]] for r in own + other):
        return _conflict(*own, *other), ()
    mixed = [
        r
        for r in c.rows
        if r.kind in ("join", "opposing") and r.site == "lane" and r.occurred == at and r.batch != b
    ]
    if mixed:
        return _unknown(*members, *mixed), ()
    return _yes(*members), pairs


def _near(c, pairs, kind, meeting):
    if not pairs:
        return meeting
    _, enemy = pairs[0]
    here = c.one(kind, occurred=enemy.occurred, batch=enemy.batch, site="lane")
    members = [e for pair in pairs for e in pair]
    if not here or not here.xy:
        return _unknown(*members)
    for ally, other in pairs:
        if dist(here.xy, other.xy) <= 500:
            return _yes(ally, other, here)
    return _verdict("no", *members, here)


def _opening(c):
    meeting, pairs = _meeting(c, c.batch)
    return dict(
        sighting=c.observed("spot", target=(210, 5), batch=c.batch),
        meeting=meeting,
        contact=_near(c, pairs, "station", meeting),
        departure=c.observed("ally_left", target=(200, 3), batch=c.batch),
    )


def _shot_for(c, start):
    b, t = c.batch, c.target
    cast = c.one("cast", target=(200, 3), batch=b)
    incoming = c.all("impact", target=t, batch=b)
    arrived = next(
        (
            e
            for e in incoming
            if start
            and e.value == start.value
            and start.occurred < e.occurred
            and c.continuous(start, e)
        ),
        None,
    )
    launches = c.all("launch", value=start.value) if start else []
    impacts = c.all("impact", value=start.value) if start else []
    if start and (not start.value or len(launches) != 1 or len(impacts) > 1):
        arrived = None
    launch = _yes(start) if start else c.absent()
    arrival = _yes(start, arrived) if arrived else _unknown(start, *incoming)
    last = c.one("lethal", target=t, batch=b, value=start.value) if start else None
    receipts = c.payments(t)
    paid = [e for e in receipts if e.batch == b]
    if start and (len(launches) > 1 or len(impacts) > 1):
        arrival = _conflict(*launches, *impacts)
        credit = arrival
    elif len(receipts) > 1:
        credit = _conflict(*receipts)
    elif (
        last
        and arrived
        and paid
        and paid[0].value
        and arrived.occurred <= last.occurred <= paid[0].occurred
        and arrived.occurred[0] == last.occurred[0] == paid[0].occurred[0]
        and c.continuous(arrived, paid[0])
    ):
        # A positive amount is already a fact. Unique attribution needs the
        # receipt second to be closed, even if the rest of the window is lost.
        seal = _first(r for r in c.all("close") if r.occurred[0] > last.occurred[0])
        proof = _yes if seal else _unknown
        credit = proof(start, arrived, last, seal, paid[0])
    elif not arrived or not last or (paid and not c.continuous(arrived, paid[0])):
        credit = _unknown(start, arrived, last, *paid)
    else:
        credit = c.absent(arrived, last)
    return (
        launch,
        arrival,
        credit,
        (
            _verdict(
                "unknown"
                if cast.occurred == start.occurred
                else "yes"
                if cast.occurred < start.occurred
                else "no",
                cast,
                start,
            )
            if start and cast
            else _unknown(cast, start)
        ),
    )


def _shot(c):
    starts = c.all("launch", target=c.target, batch=c.batch)
    if not starts:
        return _shot_for(c, None)

    # Evaluate each release independently. Never join one projectile's impact
    # to another's lethal record, or compare a different shot to the cast.
    def priority(option):
        start, (_, arrival, credit, _) = option
        return (
            credit["status"] != "yes",
            arrival["status"] != "yes",
            start.occurred,
            start.value,
        )

    return min(((e, _shot_for(c, e)) for e in starts), key=priority)[1]


def _hit(c):
    launch, arrival, credit, first = _shot(c)
    base = c.state["hits"]
    values = [r for r in c.all("hits") if r.value is not None]
    samples = [base, *[r.value for r in values]]
    increase = _unknown(*values)
    if base is not None:
        if any(a > b for a, b in zip(samples, samples[1:], strict=False)):
            increase = _conflict(*values)
        elif values and values[-1].value > base:
            increase = _yes(next(r for r in values if r.value > base))
        elif values and values[-1].occurred == c.end:
            increase = _verdict("no", values[-1])
    return dict(
        launch=launch,
        arrival=arrival,
        credit=credit,
        increase=increase,
        cover_first=first,
        escape=c.observed("escape", target=(200, 3)),
        alive=c.alive(),
    )


def _next_credit(c, pairs):
    enemies = {z.target: z for _, z in pairs}
    disputed = []
    eligible = []
    for z in enemies.values():
        receipts = c.payments(z.target)
        if len(receipts) > 1:
            disputed.extend(receipts)
        elif receipts:
            payment = receipts[0]
            if (
                payment.batch == z.batch
                and payment.site == "lane"
                and payment.occurred >= z.occurred
            ):
                eligible.append((z, payment))
    if eligible:
        return _yes(*min(eligible, key=lambda pair: (pair[1].occurred, pair[0].target)))
    return _conflict(*disputed) if disputed else c.absent(*enemies.values())


def _fight(c, group, paired):
    neutrals = c.all("neutral", site="camp", batch=group)
    engaged = [
        r for r in c.all("engaged", site="camp", batch=group) if r.target in paired and r.value
    ]
    for hit in engaged:
        entrance = paired[hit.target][1]
        for neutral in neutrals:
            if (
                neutral.target == (411, group)
                and neutral.occurred == hit.occurred
                and entrance.occurred <= hit.occurred
            ):
                return _yes(entrance, neutral, hit)
    return _unknown(*neutrals, *engaged) if neutrals or engaged else c.absent()


def _wave(c):
    group = c.batch
    own = {
        tuple(u["entity"])
        for u in c.state["units"]
        if (u["kind"] == "lane" and u["team"] == c.side and u["batch"] == group)
    }
    before = c.all("pulling", batch=group, site="lane")
    after = c.all("pulling", batch=group, site="camp")
    paired = {}
    for a in before:
        if a.target not in own:
            continue
        for z in after:
            if a.target == z.target and a.occurred < z.occurred and c.continuous(a, z):
                paired.setdefault(a.target, (a, z))
                break
    if len(paired) >= 2:
        pull = _yes(*(e for pair in paired.values() for e in pair))
    elif before or after:
        pull = _unknown(*before, *after)
    else:
        pull = c.absent()
    fight = _fight(c, group, paired)
    meeting, pairs = _meeting(c, group + 1)
    shift = reach = credit = meeting
    if pairs:
        sign = 1 if c.side == 2 else -1
        origin = c.state["sites"]["lane"][0]
        moved = [(z.xy[0] - origin) * sign <= -300 for _, z in pairs]
        status = "yes" if all(moved) else "unknown" if any(moved) else "no"
        shift = _verdict(status, *(e for pair in pairs for e in pair))
        reach = _near(c, pairs, "position", meeting)
        credit = _next_credit(c, pairs)
    return dict(pull=pull, fight=fight, shift=shift, reach=reach, credit=credit)


def _possible_arrival(c, first, arrival):
    a = c.state
    if not arrival.xy or list(arrival.xy) != a["sites"]["support"]:
        return False
    elapsed = arrival.occurred[1] - first.occurred[1]
    steps = clock(1)[1] - clock(0)[1]
    if first.kind == "walk":
        return a["speed"] is not None and dist(a["xy"], arrival.xy) * steps <= elapsed * a["speed"]
    return a["tp_min"] is not None and a["tp_min"] * steps <= elapsed


def _support_route(c, enemy):
    # A cast may start one channel. A new channel after cancellation needs
    # its own order. Do not infer that a walk cancels a teleport.
    def here(kind):
        return [
            e
            for e in c.all(kind, site="support", **enemy)
            if e.xy and list(e.xy) == c.state["sites"]["support"]
        ]

    casts, channels, stops = here("teleport"), here("channel"), here("cancel")
    starts = here("walk")
    opening = None
    previous = None
    for channel in channels:
        cast = _first(
            r
            for r in reversed(casts)
            if r.occurred < channel.occurred and (not previous or previous.occurred < r.occurred)
        )
        previous = channel
        if not cast or not c.continuous(cast, channel):
            continue
        if any(cast.occurred <= r.occurred < channel.occurred for r in stops):
            continue
        starts.append(channel)
        opening = opening or _yes(cast, channel)
    starts.sort(key=_order)
    if not opening:
        opening = _unknown(channels[0]) if channels else c.absent(_first(casts))
    cancel = _first(stops)
    arrivals = c.all("arrive", site="support", **enemy)
    if not arrivals:
        return opening, c.absent(cancel), None, cancel

    # Prefer the earliest supported arrival, regardless of travel mode.
    # A cancelled attempt cannot veto a later or independent valid journey.
    conflict = None
    for arrival in arrivals:
        for start in starts:
            if start.occurred >= arrival.occurred:
                break
            if not c.continuous(start, arrival) or not _possible_arrival(c, start, arrival):
                continue
            if start.kind == "channel":
                stop = _first(e for e in stops if start.occurred <= e.occurred <= arrival.occurred)
                if stop:
                    conflict = conflict or _conflict(stop, arrival)
                    continue
            return opening, _yes(start, arrival), arrival, cancel
    first = _first(e for e in starts if e.occurred < arrivals[0].occurred)
    return opening, conflict or _unknown(first, arrivals[0]), None, cancel


def _support(c):
    enemy = dict(target=c.target, batch=c.batch)
    opening, arrive, arrival, cancel = _support_route(c, enemy)
    ally = c.one("ally_left", target=(200, 3))
    end = c.one("objective_end", site="objective", **enemy)
    fight = c.one("fight_end", site="support", **enemy)
    paid = c.payments(c.target)
    stop = min((e for e in (end, ally, fight, c.death) if e), key=_order, default=None)
    damage = _first(
        e
        for e in c.all("damage", site="support", **enemy)
        if arrival
        and e.value
        and e.occurred >= arrival.occurred
        and (not stop or stop.occurred > e.occurred)
        and c.continuous(arrival, e)
    )
    if arrive["status"] in ("conflict", "unknown"):
        act = arrive
    elif damage:
        # A late stop can precede otherwise convincing damage. A seal after
        # this event is enough, even if observation is lost later on.
        sealed = _first(row for row in c.all("close") if row.occurred >= damage.occurred)
        act = _yes(arrival, sealed, damage) if sealed else _unknown(arrival, damage)
    else:
        act = c.absent(arrival, stop or cancel)
    reward = (
        _conflict(*paid)
        if len(paid) > 1
        else _yes(paid[0])
        if paid and paid[0].site == "support" and paid[0].batch == c.batch
        else c.absent()
    )
    return dict(
        channel=opening,
        arrive=arrive,
        participate=act,
        credit=reward,
        ally_left=_yes(ally) if ally else c.absent(),
        objective_end=_yes(end) if end else c.absent(),
    )


def _siege(c):
    def positive(kind, **fields):
        record = _first(e for e in c.all(kind, **fields) if e.value)
        return _yes(record) if record else c.absent()

    orders = c.all("withdraw")
    exits = c.all("escape", site="retreat", target=None)
    returned = c.one("buyback", target=(210, 5))
    retreat = _unknown(_first(orders), exits[0]) if exits else c.absent(_first(orders), c.death)
    for left in exits:
        if not left.xy or dist(left.xy, c.state["sites"]["retreat"]) > 200:
            continue
        prior = _first(e for e in orders if e.occurred < left.occurred and c.continuous(e, left))
        if prior:
            retreat = _yes(prior, left)
            break
    return dict(
        contact=positive("contact", site="high", target=c.target, batch=c.batch),
        defend=positive("defend", site="home", batch=c.batch),
        spend=positive("spend"),
        escape=retreat,
        alive=c.alive(),
        buyback=_yes(returned) if returned else _unknown(),
    )


def _goals(c):
    if c.state["status"] != "alive" or c.batch is None:
        return {g: _unknown(c.gap) for g in GOALS[c.s.topic]}
    if c.s.topic == "exit":
        from .decision_match_return import exit_goals

        return exit_goals(c)
    return dict(opening=_opening, hit=_hit, wave=_wave, support=_support, siege=_siege)[c.s.topic](
        c
    )


def windows(s, state, actions, results):
    validate(s, state)
    actions = checked(s, actions, commands=True)
    results = checked(s, results, commands=False)
    if {r.id for r in actions} & {r.id for r in results}:
        raise ValueError("Ambiguous event identities")
    if s.topic == "exit":
        departure_samples(state, results)
    else:
        consistent(s, state, actions, results)
    reports = []
    for span in SPANS:
        c = _Scope(s, state, actions, results, span)
        goals = _goals(c)
        if tuple(goals) != GOALS[s.topic]:
            raise ValueError("Unregistered goal")
        cash = [r for r in c.rows if r.kind == "payment" and r.value]
        amounts = sum(e.value for e in cash) if cash or c.complete else None
        samples = [r.value for r in c.all("hits", occurred=c.end) if r.value is not None]
        delta = None
        if len(samples) == 1 and state["hits"] is not None and samples[0] >= state["hits"]:
            delta = samples[0] - state["hits"]
        reports.append(
            dict(
                span=span,
                goals=goals,
                complete=c.complete,
                cash=amounts,
                receipts=[e.id for e in cash],
                hit_delta=delta,
            )
        )
    return reports
