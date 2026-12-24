"""Decision-match trip verification and independent primary-question proofs."""

from collections import defaultdict
from itertools import pairwise
from math import dist

from dota_items.contracts.decision_match import clock

# --- from decision_match_return.py ---


def _first(rows):
    return next(iter(rows), None)


def _in(e, center, radius):
    return e.xy is not None and dist(e.xy, center) <= radius


def _track(c, first, last, check):
    """Require each sample through occurrence. Do not extend to confirmation."""
    if not first or not last or not c.continuous(first, last):
        return False
    times = range(first.occurred[0], last.occurred[0] + 1)
    actual = [e for e in c.all("position") if e.occurred[0] in times]
    return [e.occurred[0] for e in actual] == list(times) and all(check(e) for e in actual)


def _complete_path(c, receipt):
    path = [c.state["xy"]]
    for t in range(c.s.second + 1, receipt.occurred[0] + 1):
        here = [e for e in c.all("position") if e.occurred[0] == t]
        if len(here) != 1 or not here[0].xy or dist(path[-1], here[0].xy) > 700:
            return False
        path.append(here[0].xy)
    return not any(
        e.kind in ("gap", "death", "spawn") and e.occurred <= receipt.occurred for e in c.rows
    )


def _return_trip(c, station, camp):
    leave = _first(e for e in c.all("position") if not _in(e, station, 500))
    entry = _first(
        e for e in c.all("position") if leave and e.occurred >= leave.occurred and _in(e, camp, 180)
    )
    back = _first(
        e
        for e in c.all("position")
        if entry and e.occurred > entry.occurred and _in(e, station, 500)
    )
    cleared = _first(
        e
        for e in c.all("clear", site="camp", batch=9)
        if entry
        and entry.occurred <= e.occurred
        and _track(c, entry, e, lambda p: _in(p, camp, 180))
    )
    if back and not _track(c, entry, back, lambda _: True):
        back = None
    return leave, entry, cleared, back


def _camp_income(c, entry, cleared, back):
    """Only the disputed entity loses its credit. Damage is a separate observation."""
    neutral = c.all("neutral", batch=9, site="camp")
    failures = []
    late = False
    for attack in c.all("attack", batch=9, site="camp"):
        if not entry.occurred <= attack.occurred <= cleared.occurred or not attack.target:
            continue
        paid = c.payments(attack.target)
        if len(paid) > 1:
            failures.extend(paid)
            continue
        if not paid or paid[0].site != "camp" or paid[0].batch != 9:
            continue
        receipt = paid[0]
        if (
            not attack.occurred < receipt.occurred <= cleared.occurred
            or max(attack.known, receipt.known) > back.occurred
        ):
            late = True
            continue
        # A predecessor seen before the first sighting of this entity is legitimate.
        # A→B→A within this observation is not. Hidden ticks do not introduce B.
        seen = any(tuple(u["entity"]) == attack.target for u in c.state["units"])
        witnesses = []
        for sample in neutral:
            if sample.occurred > receipt.occurred or not sample.target:
                continue
            seen |= sample.target == attack.target
            if seen and sample.target[0] == attack.target[0]:
                witnesses.append(sample)
        if any(n.target != attack.target for n in witnesses):
            failures.extend(witnesses)
            continue
        if {attack.occurred[0], receipt.occurred[0]} <= {n.occurred[0] for n in witnesses}:
            damage = _first(
                e
                for e in c.all("damage", batch=9, site="camp", target=attack.target)
                if e.value and attack.occurred <= e.occurred <= receipt.occurred
            )
            return (attack, damage, receipt), None
    if failures:
        return None, c.conflict(*failures)
    return None, c.absent() if late else c.unknown(entry, cleared)


def _catch(c, station, entry, cleared, back, wave):
    if not (entry and cleared and back and wave and cleared.known < back.occurred <= wave.occurred):
        return c.absent()
    # Returning to the same camp after leaving starts a new visit. The
    # command and receipts of visit one do not certify visit two.
    outside = False
    for position in c.all("position"):
        if cleared.occurred < position.occurred < back.occurred:
            if _in(position, c.state["sites"]["camp"], 180):
                if outside:
                    return c.absent()
            else:
                outside = True
    neutral, missing = _camp_income(c, entry, cleared, back)
    if missing:
        return missing
    group = c.batch + 1
    failures = []
    for receipt in c.all("payment", site="lane", batch=group):
        if (
            not receipt.target
            or not receipt.value
            or receipt.occurred < max(wave.occurred, back.occurred)
        ):
            continue
        credits = c.payments(receipt.target)
        if len(credits) > 1:
            failures.extend(credits)
            continue
        members = [
            r
            for r in c.all("next", site="lane", batch=group)
            if wave.occurred <= r.occurred <= receipt.occurred
            and r.target
            and r.target[0] == receipt.target[0]
        ]
        if any(r.target != receipt.target for r in members):
            failures.extend([*members, receipt])
            continue
        member = _first(
            r for r in members if r.occurred[0] == receipt.occurred[0] and _in(r, station, 500)
        )
        here = _first(e for e in c.all("position") if e.occurred[0] == receipt.occurred[0])
        visible = {
            e.occurred[0]
            for e in c.all("next", site="lane", batch=group)
            if wave.occurred <= e.occurred <= receipt.occurred and _in(e, station, 500)
        }
        if not _complete_path(c, receipt):
            return c.unknown(entry, back, c.gap)
        if (
            member
            and here
            and _in(member, here.xy, 500)
            and len(visible) == receipt.occurred[0] - wave.occurred[0] + 1
            and _track(c, back, receipt, lambda e: _in(e, station, 500))
        ):
            return c.yes(entry, *neutral, cleared, back, wave, member, receipt)
    return c.conflict(*failures) if failures else c.absent()


def _other(c, base, station):
    spawn = c.spawn
    home = c.absent()
    if spawn and c.death and c.death.occurred < spawn.occurred and _in(spawn, base, 200):
        home = c.yes(c.death, spawn)
    rotate = resupply = c.absent()
    positions = {e.occurred[0]: e for e in c.all("position")}
    first = positions.get(c.s.second + 1)
    for other in c.all("next", site="other"):
        here = positions.get(other.occurred[0])
        if (
            here
            and other.batch != c.batch
            and _in(here, other.xy, 500)
            and not _in(here, station, 1000)
            and _track(c, first, here, lambda _: True)
        ):
            rotate = c.yes(other, here)
            break
    pools = c.all("resupply", site="base")
    for left, right in zip(pools, pools[1:], strict=False):
        a, b = positions.get(left.occurred[0]), positions.get(right.occurred[0])
        if (
            a
            and b
            and _in(a, base, 200)
            and _in(b, base, 200)
            and b.occurred[0] == a.occurred[0] + 1
            and None not in (a.value, b.value, left.value, right.value)
            and b.value > a.value
            and right.value > left.value
            and _track(c, first, b, lambda _: True)
        ):
            resupply = c.yes(a, left, b, right)
            break
    return home, resupply, rotate


def exit_goals(c):
    places = c.state["sites"]
    station = places["lane"]
    left, entered, cleared, back = _return_trip(c, station, places["camp"])
    wave = _first(e for e in c.all("next", batch=c.batch + 1, site="lane") if _in(e, station, 500))
    home, resupply, rotate = _other(c, places["base"], station)
    return {
        "leave": c.yes(left) if left else c.absent(),
        "enter": c.yes(entered) if entered else c.absent(),
        "clear": c.yes(entered, cleared) if cleared else c.absent(),
        "return": c.yes(entered, back) if back else c.absent(),
        "next_wave": c.yes(wave) if wave else c.absent(),
        "catch": _catch(c, station, entered, cleared, back, wave),
        "fountain": home,
        "resupply": resupply,
        "rotate": rotate,
    }


# --- from decision_match_return_proof.py ---

_BREAKS = {"death", "spawn", "gap"}


def _return_near(event, point, radius):
    return event["xy"] is not None and dist(event["xy"], point) <= radius


def _positions(rows, start, end):
    """One point per observed second, on one uninterrupted life."""
    if start > end or any(e["kind"] in _BREAKS and start <= e["occurred"] <= end for e in rows):
        return ()
    points = defaultdict(list)
    for e in rows:
        if e["kind"] == "position" and start[0] <= e["occurred"][0] <= end[0]:
            points[e["occurred"][0]].append(e)
    if len(points) != end[0] - start[0] + 1 or any(len(p) != 1 for p in points.values()):
        return ()
    return tuple(p[0] for p in points.values())


def _visit(rows, camp, lane):
    left = entry = back = cleared = None
    for e in rows:
        if e["kind"] == "position":
            if not left and not _return_near(e, lane, 500):
                left = e
            if left and not entry and _return_near(e, camp, 180):
                entry = e
            if (
                entry
                and not back
                and e["occurred"] > entry["occurred"]
                and _return_near(e, lane, 500)
            ):
                back = e
        elif e["kind"] == "clear" and e["site"] == "camp" and e["batch"] == 9 and not cleared:
            if entry:
                path = _positions(rows, entry["occurred"], e["occurred"])
                if path and all(_return_near(p, camp, 180) for p in path):
                    cleared = e
    if back and not _positions(rows, entry["occurred"], back["occurred"]):
        back = None
    return left, entry, cleared, back


def _camp(state, rows, start, end, back):
    """Dispute a victim locally, allowing a different undisputed receipt."""
    events = [e for e in rows if e["site"] == "camp" and e["batch"] == 9]
    late = disputed = False
    for hit in events:
        target = hit["target"]
        if hit["kind"] != "attack" or not target or not start <= hit["occurred"] <= end:
            continue
        paid = [e for e in rows if e["kind"] == "payment" and e["target"] == target]
        if len(paid) != 1 or paid[0] not in events:
            disputed |= len(paid) > 1
            continue
        receipt = paid[0]
        at = receipt["occurred"]
        if not hit["occurred"] < at <= end or max(hit["known"], receipt["known"]) > back:
            late = True
            continue
        # Earlier generations before the first sighting are harmless.
        seen = any(u["entity"] == target for u in state["units"])
        samples = set()
        for e in events:
            if e["kind"] != "neutral" or e["occurred"] > at or not e["target"]:
                continue
            if e["target"] == target:
                seen = True
                samples.add(e["occurred"][0])
            elif seen and e["target"][0] == target[0]:
                disputed = True
                samples.clear()
                break
        if {hit["occurred"][0], at[0]} <= samples:
            damage = [
                e
                for e in events
                if e["kind"] == "damage"
                and e["value"]
                and e["target"] == target
                and hit["occurred"] <= e["occurred"] <= at
            ]
            return hit, *damage[:1], receipt
    return () if late and not disputed else None


def _income(state, rows, lane, wave, back, group):
    station = state["sites"]["lane"]
    disputed = False
    for paid in lane:
        target, at = paid["target"], paid["occurred"]
        if paid["kind"] != "payment" or not target or not paid["value"] or at < wave:
            continue
        sightings = [e for e in group if wave <= e["occurred"] <= at]
        same = [e for e in sightings if e["target"] and e["target"][0] == target[0]]
        if any(e["target"] != target for e in same) or any(
            e["kind"] == "payment" and e["target"] == target and e != paid for e in rows
        ):
            disputed = True
            continue

        # Check the complete path, even for seconds not listed by the answer.
        first = list(clock(state["clock"][0] + 1))
        path = _positions(rows, first, at)
        if not path or any(e["kind"] in _BREAKS and e["occurred"] <= at for e in rows):
            return None
        coords = [state["xy"], *(e["xy"] for e in path)]
        if not all(coords) or any(dist(a, b) > 700 for a, b in pairwise(coords)):
            return None
        if any(not _return_near(p, station, 500) for p in path if p["occurred"][0] >= back[0]):
            continue
        visible = {e["occurred"][0] for e in sightings if _return_near(e, station, 500)}
        if len(visible) != at[0] - wave[0] + 1:
            continue
        member = next(
            (e for e in same if e["occurred"][0] == at[0] and _return_near(e, station, 500)), None
        )
        if member and _return_near(member, coords[-1], 500):
            return member, paid
    return None if disputed else ()


def trip_evidence(state, rows):
    camp, station = state["sites"]["camp"], state["sites"]["lane"]
    left, entry, clear, back = _visit(rows, camp, station)
    lane = [r for r in rows if r["site"] == "lane" and r["batch"] == state["batch"] + 1]
    group = [e for e in lane if e["kind"] == "next"]
    wave = next((e for e in group if _return_near(e, station, 500)), None)
    milestones = {
        "leave": (left,) if left else (),
        "enter": (entry,) if entry else (),
        "clear": (entry, clear) if clear else (),
        "return": (entry, back) if back else (),
        "next_wave": (wave,) if wave else (),
    }
    if not all(milestones.values()) or not clear["known"] < back["occurred"] <= wave["occurred"]:
        return milestones, ()
    outside = False
    for e in rows:
        if e["kind"] == "position" and clear["occurred"] < e["occurred"] < back["occurred"]:
            if not _return_near(e, camp, 180):
                outside = True
            elif outside:
                return milestones, ()  # A second visit cannot finish the first.
    neutral = _camp(state, rows, entry["occurred"], clear["occurred"], back["occurred"])
    if not neutral:
        return milestones, neutral
    receipt = _income(state, rows, lane, wave["occurred"], back["occurred"], group)
    if not receipt:
        return milestones, receipt
    return milestones, (entry, *neutral, clear, back, wave, *receipt)


# --- from decision_match_proof.py ---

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


def _uncontested(scope, launch, impact, lethal):
    shot = launch["value"]
    return (
        bool(shot)
        and impact["value"] == lethal["value"] == shot
        and sum(e["kind"] == "launch" and e["value"] == shot for e in scope) == 1
        and sum(e["kind"] == "impact" and e["value"] == shot for e in scope) == 1
        and sum(e["kind"] == "lethal" and e["target"] == lethal["target"] for e in scope) == 1
        and sum(e["kind"] == "payment" and e["target"] == lethal["target"] for e in scope) <= 1
    )


def shot_receipt(state, refs, scope):
    """Unique positive attribution requires an unbroken release through payment."""
    if [r["kind"] for r in refs] != ["launch", "impact", "lethal", "close", "payment"]:
        return False
    launch, impact, lethal, seal, paid = refs
    if not paid["value"] or not _uncontested(scope, launch, impact, lethal):
        return False
    if any(
        e["target"] != state["target"] or e["batch"] != state["batch"]
        for e in (launch, impact, lethal, paid)
    ):
        return False
    return (
        launch["occurred"] < impact["occurred"] <= lethal["occurred"] <= paid["occurred"]
        and impact["occurred"][0] == lethal["occurred"][0] == paid["occurred"][0]
        and seal["occurred"][0] > paid["occurred"][0]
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
        or not _uncontested(scope, shots[0], hit, death)
        or shots[0]["occurred"] >= hit["occurred"]
        or any(
            e["kind"] in ("gap", "death", "spawn")
            and shots[0]["occurred"] <= e["occurred"] <= hit["occurred"]
            for e in scope
        )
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


def active_channel(state, local, start, end, *, scope=()):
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
    if any(
        e["kind"] in ("gap", "death", "spawn") and order <= e["occurred"] <= before for e in scope
    ):
        return False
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
        and active_channel(state, local, start, arrival, scope=scope)
    )


def _participation(state, answer, scope, arrival_goal, seal):
    local = [e for e in scope if _same_target(e, state) and e["site"] == "support"]
    arrivals = [e for e in local if e["kind"] == "arrive"]
    target = state["sites"]["support"]
    cancel = next((e for e in local if e["kind"] == "cancel" and e["xy"] == target), None)
    arrival = None
    if arrivals:
        # Establish the first feasible route from the clock, independently
        # of both the cited arrival and whether engagement was reported.
        starts = [e for e in local if e["kind"] in ("walk", "channel")]
        route = next(
            (
                (start, landing)
                for landing in arrivals
                if landing["xy"] == target
                for start in starts
                if start["occurred"] < landing["occurred"]
                and _travelled(state, local, scope, start, landing)
            ),
            None,
        )
        if not route or not _proves(arrival_goal, "yes", route):
            return False
        arrival = route[1]
    elif not seal or not _proves(arrival_goal, "no", [e for e in (cancel, seal) if e]):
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
        if not arrival or at < arrival["occurred"] or (stop and at >= stop["occurred"]):
            continue
        if any(
            e["kind"] in ("gap", "spawn", "death") and arrival["occurred"] <= e["occurred"] <= at
            for e in scope
        ):
            continue
        closed = next((e for e in scope if e["kind"] == "close" and e["occurred"] >= at), None)
        return closed is not None and _proves(answer, "yes", (arrival, closed, damage))
    records = [e for e in (arrival, stop or cancel, seal) if e]
    return seal is not None and _proves(answer, "no", records)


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


def _trip(state, answer, scope, goals, seal):
    milestones, receipts = trip_evidence(state, scope)
    for name, observed in milestones.items():
        if observed:
            if not _proves(goals[name], "yes", observed):
                return False
        elif not seal or not _proves(goals[name], "no", [seal]):
            return False
    if receipts is None:
        return False
    if receipts:
        return _proves(answer, "yes", receipts)
    return seal is not None and _proves(answer, "no", [seal])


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
        return _participation(state, answer, rows, window["goals"]["arrive"], seal)
    if goal == "catch":
        return _trip(state, answer, rows, window["goals"], seal)
    return False
