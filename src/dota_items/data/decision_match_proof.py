"""Independent checks on the disclosed wire records. No producer, forecast or reference."""

from collections import defaultdict

from dota_items.contracts.decision_match import clock

_SECOND = clock(1)[1] - clock(0)[1]


def _near(a, b, limit):
    if not a["xy"] or not b["xy"]:
        return False
    x, y = a["xy"]
    u, v = b["xy"]
    return (x - u) ** 2 + (y - v) ** 2 <= limit**2


def _ordered(rows):
    return sorted(rows, key=lambda e: (e["occurred"], e["id"]))


def _proves(answer, status, records):
    keys = list(dict.fromkeys(e["id"] for e in records))
    return answer["status"] == status and answer["refs"] == keys


def crossing(state, goal, answer, scope, seal):
    """Find the first crossing independently of the cited station or final verdict."""
    if state["batch"] is None or state["status"] != "alive":
        return False
    batch = state["batch"] + int(goal == "reach")
    kind = "station" if goal == "contact" else "position"
    lane = _ordered(e for e in scope if e["site"] == "lane")
    units = [e for e in lane if e["kind"] in ("join", "opposing")]
    by_time = defaultdict(list)
    for e in units:
        if e["batch"] == batch and e["target"]:
            by_time[e["occurred"][1]].append(e)

    for tick, frame in by_time.items():
        pairs = [
            (a, b)
            for a in frame
            if a["kind"] == "join"
            for b in frame
            if b["kind"] == "opposing" and a["target"] != b["target"] and _near(a, b, 250)
        ]
        if not pairs:
            continue
        # A simultaneous mixed wave or reuse of a participating entity index
        # cannot be converted into either a positive or a negative distance.
        identities = {e["target"][0]: e["target"] for pair in pairs for e in pair}
        if any(
            (e["batch"] != batch and e["occurred"][1] == tick)
            or (
                e["batch"] == batch
                and e["target"]
                and identities.get(e["target"][0], e["target"]) != e["target"]
            )
            for e in units
        ):
            return False
        here = next(
            (
                e
                for e in lane
                if e["kind"] == kind and e["batch"] == batch and e["occurred"][1] == tick
            ),
            None,
        )
        if not here or not here["xy"]:
            return False
        pairs.sort(key=lambda pair: (pair[0]["target"], pair[1]["target"]))
        for ally, enemy in pairs:
            if _near(here, enemy, 500):
                return _proves(answer, "yes", (ally, enemy, here))
        # Ruling out contact requires checking every simultaneous pair.
        members = [e for pair in pairs for e in pair]
        return _proves(answer, "no", [*members, here])

    if not seal:
        return False
    # A closed absence must cite all candidate members, even a one-sided wave.
    unmatched = [
        e
        for team in ("join", "opposing")
        for e in units
        if e["kind"] == team and e["batch"] == batch
    ]
    return _proves(answer, "no", [*unmatched, seal])


def survival(state, answer, scope, seal):
    if state["status"] != "alive" or state["batch"] is None:
        return False
    deaths = _ordered(e for e in scope if e["kind"] == "death")
    if deaths:
        return _proves(answer, "no", deaths[:1])
    return seal is not None and _proves(answer, "yes", [seal])


def shot_receipt(state, refs, scope):
    """Unique positive attribution requires an unbroken release through payment."""
    if [r["kind"] for r in refs] != ["launch", "impact", "lethal", "close", "payment"]:
        return False
    launch, impact, lethal, seal, paid = refs
    shot = launch["value"]
    if not shot or impact["value"] != shot or lethal["value"] != shot or not paid["value"]:
        return False
    if any(
        e["target"] != state["target"] or e["batch"] != state["batch"]
        for e in (launch, impact, lethal, paid)
    ):
        return False
    if any(
        sum(e["kind"] == k and e["value"] == shot for e in scope) != 1 for k in ("launch", "impact")
    ):
        return False
    return (
        launch["occurred"] < impact["occurred"] <= lethal["occurred"] <= paid["occurred"]
        and impact["occurred"][0] == lethal["occurred"][0] == paid["occurred"][0]
        and seal["occurred"][0] > paid["occurred"][0]
        and sum(e["kind"] == "payment" and e["target"] == paid["target"] for e in scope) == 1
        and not any(
            e["kind"] in ("gap", "death", "spawn")
            and launch["occurred"] <= e["occurred"] <= paid["occurred"]
            for e in scope
        )
    )


def _same_target(e, state):
    return e["target"] == state["target"] and e["batch"] == state["batch"]


def _shot_miss(state, refs, scope):
    if [e["kind"] for e in refs] != ["impact", "lethal", "close"]:
        return False
    hit, death, _ = refs
    if (
        not all(_same_target(e, state) for e in (hit, death))
        or hit["occurred"] > death["occurred"]
        or hit["value"] != death["value"]
    ):
        return False
    shots = [e for e in scope if e["kind"] == "launch" and e["value"] == hit["value"]]
    if (
        len(shots) != 1
        or not _same_target(shots[0], state)
        or shots[0]["occurred"] >= hit["occurred"]
    ):
        return False
    return not any(
        _same_target(e, state)
        and e["kind"] == "payment"
        and e["value"]
        and death["occurred"] <= e["occurred"]
        and hit["occurred"][0] == death["occurred"][0] == e["occurred"][0]
        for e in scope
    )


def active_channel(state, local, start, end):
    """Check that the cited channel belongs to a fresh order and is still open."""

    def at_point(e):
        return e["xy"] == state["sites"]["support"]

    before, until = start["occurred"], end["occurred"]
    if not at_point(start) or before >= until:
        return False
    orders = [
        e["occurred"]
        for e in local
        if e["kind"] == "teleport" and at_point(e) and e["occurred"] < before
    ]
    if not orders:
        return False
    order = max(orders)
    for event in local:
        if not at_point(event):
            continue
        t = event["occurred"]
        if event["kind"] == "channel" and order <= t < before:
            return False
        if event["kind"] == "cancel" and order <= t <= until and event != end:
            return False
        if event["kind"] == "arrive" and before < t < until and state["tp_min"] is not None:
            if t[1] - before[1] >= state["tp_min"] * _SECOND:
                return False
    return True


def _travelled(state, local, scope, start, arrival):
    if start["xy"] != state["sites"]["support"] or any(
        e["kind"] in ("gap", "spawn", "death")
        and start["occurred"] <= e["occurred"] <= arrival["occurred"]
        for e in scope
    ):
        return False
    elapsed = arrival["occurred"][1] - start["occurred"][1]
    if start["kind"] == "walk":
        x, y = state["xy"]
        a, b = arrival["xy"]
        return state["speed"] is not None and (
            ((x - a) ** 2 + (y - b) ** 2) * _SECOND**2 <= (elapsed * state["speed"]) ** 2
        )
    return (
        state["tp_min"] is not None
        and elapsed >= state["tp_min"] * _SECOND
        and active_channel(state, local, start, arrival)
    )


def _participation(state, answer, scope, arrival_goal):
    # Consider only engagement at the selected site, after arrival and
    # strictly before the first exit condition. A seal is necessary as well.
    local = [e for e in scope if _same_target(e, state) and e["site"] == "support"]
    arrivals = {e["id"]: e for e in local if e["kind"] == "arrive"}
    if not arrivals:
        return answer["status"] == arrival_goal["status"] == "no"
    # Only the qualifying arrival may witness engagement. An earlier
    # impossible sighting can coexist with a later completed journey.
    route = arrival_goal["refs"]
    if arrival_goal["status"] != "yes" or len(route) != 2 or route[1] not in arrivals:
        return False
    arrival = arrivals[route[1]]
    if arrival["xy"] != state["sites"]["support"] or not any(
        e["kind"] in ("channel", "walk")
        and e["id"] == route[0]
        and e["occurred"] < arrival["occurred"]
        and (answer["status"] == "no" or _travelled(state, local, scope, e, arrival))
        for e in local
    ):
        return False
    stop = next(
        (
            e
            for e in scope
            if e["kind"] == "death"
            or (e["kind"] == "ally_left" and e["target"] == [200, 3])
            or (e["kind"] == "fight_end" and e in local)
            or (
                e["kind"] == "objective_end" and _same_target(e, state) and e["site"] == "objective"
            )
        ),
        None,
    )
    for damage in local:
        if damage["kind"] != "damage" or not damage["value"]:
            continue
        at = damage["occurred"]
        if at < arrival["occurred"] or (stop and at >= stop["occurred"]):
            continue
        if any(
            e["kind"] in ("gap", "spawn", "death") and arrival["occurred"] <= e["occurred"] <= at
            for e in scope
        ):
            continue
        seal = next((e for e in scope if e["kind"] == "close" and e["occurred"] >= at), None)
        return seal is not None and _proves(answer, "yes", (arrival, seal, damage))
    return answer["status"] == "no"


def _escape(state, answer, scope):
    exits = [
        e for e in scope if e["kind"] == "escape" and e["site"] == "retreat" and e["target"] is None
    ]
    for exit_row in exits:
        if not _near(exit_row, {"xy": state["sites"]["retreat"]}, 200):
            continue
        for start in scope:
            if start["kind"] != "withdraw" or start["occurred"] >= exit_row["occurred"]:
                continue
            if not any(
                e["kind"] in ("death", "gap", "spawn")
                and start["occurred"] <= e["occurred"] <= exit_row["occurred"]
                for e in scope
            ):
                return _proves(answer, "yes", [start, exit_row])
    return not exits and answer["status"] == "no"


def _trip(state, answer, scope, goals):
    # Reconcile the four independently disclosed milestones with the two
    # directed receipts. Observations are scoped to this life and horizon.
    milestones = [goals[k] for k in ("enter", "clear", "return", "next_wave")]
    if any(g["status"] != "yes" for g in milestones):
        return answer["status"] == "no"
    known = {e["id"]: e for e in scope}
    if any(not g["refs"] or g["refs"][-1] not in known for g in milestones):
        return False
    entry, clear, back, wave = [known[g["refs"][-1]] for g in milestones]
    if (entry["kind"], clear["kind"], back["kind"], wave["kind"]) != (
        "position",
        "clear",
        "position",
        "next",
    ):
        return False
    no = answer["status"] == "no"
    start, stop, returned = entry["occurred"], clear["occurred"], back["occurred"]
    if not (start <= stop and clear["known"] < returned <= wave["occurred"]):
        return no
    camp = {"xy": state["sites"]["camp"]}
    station = {"xy": state["sites"]["lane"]}
    if not (_near(entry, camp, 180) and _near(back, station, 500) and _near(wave, station, 500)):
        return False
    after = [e for e in scope if e["kind"] == "position" and stop < e["occurred"] < returned]
    left = False
    for point in after:
        if not _near(point, camp, 180):
            left = True
        elif left:
            return no
    jungle = [
        e
        for e in scope
        if e["site"] == "camp" and e["batch"] == 9 and start <= e["occurred"] <= stop
    ]
    lane = [
        e
        for e in scope
        if e["site"] == "lane"
        and e["batch"] == state["batch"] + 1
        and e["occurred"] >= wave["occurred"]
    ]
    for attack in jungle:
        if attack["kind"] != "attack" or not attack["target"]:
            continue
        victim = [e for e in jungle if e["target"] == attack["target"]]
        paid = [
            e
            for e in victim
            if e["kind"] == "payment"
            and attack["occurred"] < e["occurred"]
            and max(e["known"], attack["known"]) <= returned
        ]
        if len(paid) != 1:
            continue
        payout = paid[0]
        samples = {e["occurred"][0] for e in victim if e["kind"] == "neutral"}
        if not {attack["occurred"][0], payout["occurred"][0]} <= samples:
            continue
        damage = next(
            (
                e
                for e in victim
                if e["kind"] == "damage"
                and e["value"]
                and attack["occurred"] <= e["occurred"] <= payout["occurred"]
            ),
            None,
        )
        path = [entry, attack, *([damage] if damage else []), payout, clear, back, wave]
        for receipt in lane:
            if receipt["kind"] != "payment" or not receipt["value"] or not receipt["target"]:
                continue
            member = next(
                (
                    e
                    for e in lane
                    if e["kind"] == "next"
                    and e["target"] == receipt["target"]
                    and e["occurred"][0] == receipt["occurred"][0]
                    and _near(e, station, 500)
                ),
                None,
            )
            if member:
                return _proves(answer, "yes", [*path, member, receipt])
    return no


def supported(state, goal, window, scope, deadline):
    answer = window["goals"][goal]
    if state["status"] != "alive" or state["batch"] is None:
        return False
    rows = _ordered(scope)
    known = {e["id"]: e for e in rows}
    if not answer["refs"] or any(k not in known for k in answer["refs"]):
        return False
    refs = [known[k] for k in answer["refs"]]
    seal = next((e for e in rows if e["kind"] == "close" and e["occurred"][1] == deadline), None)
    if not window["complete"] or any(e["kind"] == "gap" for e in rows):
        seal = None
    if goal in ("contact", "reach"):
        return crossing(state, goal, answer, rows, seal)
    if answer["status"] == "no" and refs[-1] != seal:
        return False
    if goal == "credit":
        return (
            shot_receipt(state, refs, rows)
            if answer["status"] == "yes"
            else _shot_miss(state, refs, rows)
        )
    if goal == "escape":
        return _escape(state, answer, rows)
    if goal == "participate":
        return _participation(state, answer, rows, window["goals"]["arrive"])
    if goal == "catch":
        return _trip(state, answer, rows, window["goals"])
    return False
