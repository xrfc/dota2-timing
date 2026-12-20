"""One trip, one uninterrupted return and a separately witnessed lane payment."""

from math import dist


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


def _trip(c, station, camp):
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
    left, entered, cleared, back = _trip(c, station, places["camp"])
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
