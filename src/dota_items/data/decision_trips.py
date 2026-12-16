"""Retrospective excursions. Membership uses occurrence, never the arrival order of logs."""

from collections import Counter
from itertools import chain
from math import dist
from statistics import fmean

# Local synthetic radius. This is not an attack range or a registered route label.
WAVE_RADIUS = 500

_BREAKS = frozenset(
    (
        "death",
        "dead_observed",
        "dying_observed",
        "respawn_observed",
        "entity_changed",
        "position_lost",
        "displacement_jump",
    )
)
_WAVE_END = frozenset(("wave_no_longer_observable", "wave_moved_in", "enter_wave_area"))
_VISIT = frozenset(
    (
        "attack_neutral",
        "attack_cancelled",
        "neutral_gold",
        "neutral_damage",
        "competing_damage",
        "camp_clear",
        "camp_empty",
    )
)
_RISK = frozenset(("enemy_visible", "enemy_visibility_lost", "damage_received", "attack_hero"))
# Boundaries precede simultaneous receipts. This priority describes interval
# membership only. It is never proof that two simultaneous attacks were ordered.
_ORDER = {"leave_wave_area": 0, "leave_camp_area": 1, "enter_camp_area": 2, "return_to_wave": 3}


def _order(e):
    kind = e["kind"]
    return (
        e["end"]["second"],
        e["end"]["tick"] or 0,
        -1 if kind in _BREAKS | _WAVE_END else _ORDER.get(kind, 4),
        e["event_id"],
    )


def _outings(events):
    events = tuple(events)
    trips = []
    broken = {e["end"]["tick"] for e in events if e["kind"] in _BREAKS}
    current = visit = None
    approaching = []

    def start(left):
        trip = dict(depart=left, visits=[], contact=[], stop=None, catch=[], overlap=[])
        trips.append(trip)
        return trip

    for e in sorted(events, key=_order):
        k, ref = e["kind"], e["event_id"]
        if e["end"]["tick"] in broken and k not in _BREAKS:
            continue
        if k in _BREAKS | _WAVE_END or k in ("leave_wave_area", "return_to_wave"):
            if current:
                current["stop"] = ref
            current = start(ref) if k == "leave_wave_area" else None
            visit = None
            approaching = []
        elif k in ("enter_camp_area", "camp_at_start"):
            if current is None:
                current = start(None)  # Joined mid-trip, no observed departure.
            outside = [r["event_id"] for r in approaching if r.get("site") == e["site"]]
            visit = dict(site=e["site"], enter=ref, exit=None, approach=outside, events=[])
            approaching = []
            current["visits"].append(visit)
        elif current and not visit and k == "attack_neutral":
            approaching.append(e)
        elif current and k in _RISK:
            current["contact"].append(ref)
        elif visit and e.get("site") == visit["site"]:
            if k == "leave_camp_area":
                visit["exit"] = ref
                visit = None
            elif k in _VISIT:
                visit["events"].append(ref)
    return trips


def confirmed_returns(records):
    """Use the last observed visit even in the original short sequence summary."""
    events = {e["event_id"]: e for e in records}
    result = {}
    for trip in _outings(events.values()):
        left, back = events.get(trip["depart"]), events.get(trip["stop"])
        if not left or not back or back["kind"] != "return_to_wave" or not trip["visits"]:
            continue
        for ref in trip["visits"][-1]["events"]:
            e = events[ref]
            if (
                e["kind"] == "camp_clear"
                and left["entity"] == e["entity"] == back["entity"]
                and left["end"]["tick"] < e["end"]["tick"]
                and e["known"]["tick"] < back["end"]["tick"]
            ):
                result[trip["stop"]] = ref
    return result


def unconfirmed_entry(trips, activity):
    shots = {e["event_id"] for e in activity if e["kind"] == "attack_neutral"}
    entries = {e["event_id"] for e in activity if e["kind"] == "enter_camp_area"}
    return any(
        v["enter"] in entries and not v["approach"] and shots.isdisjoint(v["events"])
        for t in trips
        for v in t["visits"]
    )


def _within_action(at, last):
    """The last position covers that instant, not the rest of its second."""
    if at["second"] != last["second"]:
        return at["second"] < last["second"]
    return at["tick"] is not None and last["tick"] is not None and at["tick"] <= last["tick"]


def camp_timing(point, trips, action, outcome):
    """Freeze the observed site, then take its first visit without looking at rewards."""
    actor = point.actor
    site = point.camp.site if point.camp else None
    result = dict(
        site=site, status="unobserved", trip=None, visit=None, entry=None, clear=None, back=None
    )
    if site is None or not action["source_present"]:
        return result
    events = {e["event_id"]: e for e in chain(action["events"], outcome["events"])}
    # An interruption before the selected visit could hide a previous entry.
    broken = [e["end"] for e in events.values() if e["kind"] in _BREAKS]
    if not actor.position or broken:
        result["status"] = "interrupted"
    for i, trip in enumerate(trips, 1):
        for j, visit in enumerate(trip["visits"], 1):
            if visit["site"] != site:
                continue
            entry = events[visit["enter"]]
            if (
                not actor.position
                or entry["entity"] != actor.entity
                or any(
                    t["second"] <= entry["end"]["second"]
                    and (t["tick"] is None or t["tick"] <= entry["end"]["tick"])
                    for t in broken
                )
            ):
                return result
            result.update(
                status="inside" if entry["kind"] == "camp_at_start" else "entered",
                trip=i,
                visit=j,
                entry=visit["enter"],
            )
            for ref in visit["events"]:
                clear = events[ref]
                if (
                    clear["kind"] != "camp_clear"
                    or clear["entity"] != actor.entity
                    or not _within_action(clear["end"], action["positions"][-1])
                ):
                    continue
                result["clear"] = ref
                if any(
                    e["phase"] == "return_after_clear" and e["evidence"] == [ref, trip["stop"]]
                    for e in outcome["episodes"]
                ):
                    result["back"] = trip["stop"]
                break
            return result
    return result


def _between(stamp, first, last):
    """A missing tick cannot establish that a boundary is outside this interval."""
    if stamp["tick"] is None:
        return first["second"] <= stamp["second"] <= last["second"]
    return first["tick"] <= stamp["tick"] <= last["tick"]


def _replacement(observations, target, first, last):
    """The target may leave sight. An observed successor retires its old serial.

    A recorded hit can precede the first sighting. Use that endpoint, or an
    earlier sighting of this exact life, as the start of the identity check.
    Never extend it through a delayed confirmation.
    """
    index, serial = target["entity"]
    seen = False
    for frame in observations:
        if frame["second"] > last:
            break
        for unit in frame["units"]:
            other, generation = unit["target"]["entity"]
            if other != index:
                continue
            if generation == serial:
                seen = True
            elif seen or frame["second"] >= first:
                return frame["second"]
    return None


def payment_witnesses(events, observations):
    """Unique, uncontradicted payments in the revealed log. Totals keep every row."""
    payments = [e for e in events if e["kind"] in ("lane_gold", "neutral_gold")]
    counts = Counter(tuple(e["target"]["entity"]) for e in payments)
    return {
        e["event_id"]
        for e in payments
        if counts[tuple(e["target"]["entity"])] == 1
        and _replacement(observations, e["target"], e["end"]["second"], e["end"]["second"]) is None
    }


def contest_pairs(attacks, rivals, action, outcome, observations):
    """Keep both references, including rejected links, for the independent gap audit."""
    positions = action["positions"]
    rivals = tuple(rivals)
    start = positions[0]["second"]
    breaks = sorted(
        (
            e
            for e in chain(action["events"], outcome["events"])
            if e["kind"] in _BREAKS | {"leave_camp_area", "return_to_wave", "enter_wave_area"}
        ),
        key=_order,
    )
    for shot in attacks:
        for row in rivals:
            if row["target"] != shot["target"]:
                continue
            at = row.get("at", row.get("end"))
            if abs(at["second"] - shot["end"]["second"]) > 6:
                continue
            if not _within_action(at, positions[-1]):
                continue
            first, last = sorted((at, shot["end"]), key=lambda stamp: stamp["tick"])
            samples = positions[first["second"] - start : last["second"] - start + 1]
            boundary = next(
                (e["event_id"] for e in breaks if _between(e["end"], first, last)), None
            )
            changed = _replacement(observations, shot["target"], first["second"], last["second"])
            if boundary is None and changed is not None:
                boundary = next(
                    (
                        e["event_id"]
                        for e in action["events"]
                        if e["kind"] == "neutral_observed"
                        and e["end"]["second"] == changed
                        and e["target"]["entity"][0] == shot["target"]["entity"][0]
                    ),
                    None,
                )
            joined = (
                boundary is None
                and changed is None
                and last["second"] <= observations[-1]["second"]
                and all(s["position"] and s["entity"] == shot["entity"] for s in samples)
                and all(s["connection"] == "continuous" for s in samples[1:])
            )
            yield dict(
                shot=shot["event_id"],
                rival=row.get("event_id", row.get("id")),
                boundary=boundary,
                joined=joined,
            )


def competing_shots(attacks, rivals, action, outcome, observations):
    """Two sources observed on the same neutral during one uninterrupted encounter."""
    attacks = tuple(attacks)
    pairs = contest_pairs(attacks, rivals, action, outcome, observations)
    joined = {p["shot"] for p in pairs if p["joined"]}
    yield from (shot for shot in attacks if shot["event_id"] in joined)


def wave_center(point, origin):
    # Keep the original membership fixed. A smaller surviving subset would move the centroid.
    if not origin.wave:
        return None
    positions = [u.position for u in point.units if u.target in origin.wave]
    if len(positions) != len(origin.wave):
        return None
    return tuple(fmean(coords) for coords in zip(*positions, strict=True))


def _lane_interruption(trace, outcome, back, at):
    """Check the same closed interval regardless of the last action sample."""
    origin = trace.frames[0].actor
    center = trace.lane_center or origin.position
    # Preserve the original same-player requirement up to the receipt, even
    # when later missing frames make the full passage unevaluable.
    if any(s["connection"] != "continuous" for s in outcome["samples"][1 : at - origin.second + 1]):
        return True
    previous = prior = None
    for sample in outcome["samples"][back - origin.second : at - origin.second + 1]:
        xy = sample["position"]
        if (
            sample["entity"] != origin.entity
            or not xy
            or not center
            or dist(xy, center) > WAVE_RADIUS
            or any(dist(xy, camp.center) <= camp.radius for camp in trace.camps)
        ):
            return True
        if trace.lane_center is None:
            # Replay the original wave departure even when the activity log
            # ended first. Losing a member alone never implies player motion.
            frame = trace.frames[sample["second"] - origin.second]
            current = wave_center(frame, trace.frames[0])
            if (
                previous
                and current
                and (
                    dist(prior, previous) <= WAVE_RADIUS < dist(xy, previous)
                    and dist(xy, current) > WAVE_RADIUS
                )
            ):
                return True
            previous, prior = current, xy
    return False


def _next_credit(trip, actor, wave, contacts, outcome, events, trace, payments):
    """Do not borrow a receipt from a later outing or another cohort."""
    back = events.get(trip["stop"])
    if (
        not back
        or back["kind"] != "return_to_wave"
        or back["end"]["second"] > wave["first"]
        or not wave["credited"]
    ):
        return None
    credits = [e for e in outcome["events"] if e["kind"] == "lane_gold"]
    for row in sorted(credits, key=lambda e: (e["end"]["tick"], e["ordinal"])):
        t = row["end"]["second"]
        if (
            row["event_id"] not in payments
            or row["entity"] != actor.entity
            or not wave["first"] <= t <= wave["last"]
            or _lane_interruption(trace, outcome, back["end"]["second"], t)
            # Require the cohort through this payment, not after it.
            or sum(
                wave["first"] <= r["second"] <= t
                and any(
                    dist(u["position"], trace.lane_center or actor.position) <= WAVE_RADIUS
                    for u in r["units"]
                )
                for r in contacts
            )
            != t - wave["first"] + 1
            or list(row["target"]["entity"]) not in wave["targets"]
        ):
            continue
        if any(
            e["kind"] in _BREAKS | {"leave_wave_area", "enter_camp_area"}
            and back["end"]["tick"] <= (e["end"]["tick"] or -1) <= row["end"]["tick"]
            for e in events.values()
        ):
            continue
        sample = outcome["samples"][t - actor.second]
        # Proximity to one member at a different second cannot confirm this one.
        if any(
            r["second"] == t
            and any(
                u["target"] == row["target"]
                and dist(u["position"], sample["position"]) <= WAVE_RADIUS
                for u in r["units"]
            )
            for r in contacts
        ):
            return row
    return None


def _catch(trip, visit, rows, clear, back, credit, payments):
    # The two positive receipts and a recorded attack are independent
    # observations. This does not identify which shot dealt lethal damage.
    if not credit or clear["known"]["tick"] >= back["end"]["tick"]:
        return []
    for paid in rows:
        if (
            paid["kind"] != "neutral_gold"
            or paid["event_id"] not in payments
            or paid["end"]["tick"] > clear["end"]["tick"]
            or paid["known"]["tick"] > back["end"]["tick"]
        ):
            continue
        for shot in rows:
            if (
                shot["kind"] == "attack_neutral"
                and shot["target"] == paid["target"]
                and shot["end"]["tick"] < paid["end"]["tick"]
                and shot["known"]["tick"] <= back["end"]["tick"]
            ):
                return [
                    trip["depart"],
                    visit["enter"],
                    shot["event_id"],
                    paid["event_id"],
                    clear["event_id"],
                    back["event_id"],
                    credit["event_id"],
                ]
    return []


def excursions(case, action, outcome, wave, contacts, payments):
    """Expose only references to already revealed case events and samples."""
    events = {e["event_id"]: e for e in chain(action["events"], outcome["events"])}
    # A result event remains visible when the action trace has already ended,
    # but it cannot extend an otherwise open visit past its last location.
    trips = _outings(
        e
        for e in events.values()
        if e["kind"] not in _VISIT or _within_action(e["end"], action["positions"][-1])
    )
    if not wave or not case.results or not trips:
        return trips
    actor = case.point.actor
    middle = outcome["windows"][2]
    for trip in trips:
        if not trip["depart"] or events[trip["depart"]]["entity"] != actor.entity:
            continue
        back = events.get(trip["stop"])
        credit = _next_credit(
            trip, actor, wave, contacts, outcome, events, case.results.trace, payments
        )
        for visit in trip["visits"]:
            rows = [events[k] for k in visit["events"]]
            for clear in rows:
                if clear["kind"] != "camp_clear":
                    continue
                if (
                    wave["close"] is False
                    and not any(
                        e["kind"] in _BREAKS
                        and events[trip["depart"]]["end"]["second"]
                        <= e["end"]["second"]
                        <= wave["last"]
                        for e in events.values()
                    )
                    and (not back or clear["known"]["tick"] < back["end"]["tick"])
                    and wave["observations"] >= 2
                    and wave["first"]
                    <= clear["end"]["second"]
                    <= clear["known"]["second"]
                    <= wave["last"]
                    and wave["last"] <= middle["end"]
                    and middle["continuous_positions"]
                    and clear["known"]["tick"]
                    <= outcome["samples"][wave["last"] - actor.second]["tick"]
                    and middle["amounts"]["lane_gold"] == dict(value=0, complete=True)
                ):
                    trip["overlap"] = [trip["depart"], visit["enter"], clear["event_id"]]
                # Multiple visits are distinct even at the same site. An earlier
                # camp cannot provide the missing income of the final visit.
                if visit is trip["visits"][-1] and not trip["catch"]:
                    trip["catch"] = _catch(trip, visit, rows, clear, back, credit, payments)
    return trips
