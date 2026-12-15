"""Retrospective excursions. Membership uses occurrence, never the arrival order of logs."""

from collections import Counter
from itertools import chain
from math import dist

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


def competing_shots(attacks, rivals, action, outcome):
    """Two sources observed on the same neutral during one uninterrupted encounter."""
    breaks = [
        e["end"]["tick"]
        for e in chain(action["events"], outcome["events"])
        if e["kind"] in _BREAKS | {"leave_camp_area", "return_to_wave", "enter_wave_area"}
    ]
    for shot in attacks:
        for row in rivals:
            if row["target"] != shot["target"]:
                continue
            at = row.get("at", row.get("end"))
            if abs(at["second"] - shot["end"]["second"]) > 6:
                continue
            if at["second"] > action["positions"][-1]["second"]:
                continue
            first, last = sorted([at["tick"], shot["end"]["tick"]])
            if not any(t is not None and first <= t <= last for t in breaks):
                yield shot
                break


def _lane_interruption(trace, action, outcome):
    """Bound a catch when result samples continue after the movement event log."""
    origin = trace.frames[0].actor
    center = trace.lane_center or origin.position
    # The two layers share their start and every overlapping sample. Beyond
    # that prefix a missing departure event cannot prove the player stayed.
    for sample in outcome["samples"][len(action["positions"]) :]:
        xy = sample["position"]
        if (
            sample["connection"] != "continuous"
            or not xy
            or not center
            or dist(xy, center) > WAVE_RADIUS
            or any(dist(xy, camp.center) <= camp.radius for camp in trace.camps)
        ):
            return sample["second"]
    return None


def _next_credit(trip, actor, wave, contacts, outcome, events, interruption):
    """Do not borrow a receipt from a later outing or another cohort."""
    back = events.get(trip["stop"])
    if (
        not back
        or back["kind"] != "return_to_wave"
        or back["end"]["second"] > wave["first"]
        or wave["close"] is not True
        or not wave["credited"]
    ):
        return None
    for row in outcome["events"]:
        t = row["end"]["second"]
        if (
            row["kind"] != "lane_gold"
            or row["entity"] != actor.entity
            or not wave["first"] <= t <= wave["last"]
            or (interruption is not None and t >= interruption)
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
            or payments[tuple(paid["target"]["entity"])] != 1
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


def excursions(case, action, outcome, wave, contacts):
    """Expose only references to already revealed case events and samples."""
    events = {e["event_id"]: e for e in chain(action["events"], outcome["events"])}
    trips = _outings(events.values())
    if not wave or not case.results or not trips:
        return trips
    actor = case.point.actor
    interruption = _lane_interruption(case.results.trace, action, outcome)
    payments = Counter(
        tuple(e["target"]["entity"]) for e in outcome["events"] if e["kind"] == "neutral_gold"
    )
    middle = outcome["windows"][2]
    for trip in trips:
        if not trip["depart"] or events[trip["depart"]]["entity"] != actor.entity:
            continue
        back = events.get(trip["stop"])
        credit = _next_credit(trip, actor, wave, contacts, outcome, events, interruption)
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
