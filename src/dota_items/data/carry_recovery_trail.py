"""An event-driven clock opened by actual combat, never by the next income packet."""

from collections import Counter
from math import dist

from dota_items.sources.carry_response_replay import START, STOP

from .carry_macro import PERIOD, RADIUS
from .carry_pace_clock import proven
from .carry_recovery_choice import compare
from .carry_recovery_options import freeze, interception, tracked
from .carry_relay_wave import same_tower
from .transition_receipts import RESOURCES
from .whole_wave_review import ACCESS


def starts(timeline):
    """The first payment is irrelevant here. Keep every refresh and the bout denominator."""
    bout = 0
    sent = taken = 0
    for r in timeline["rows"]:
        if not r["local"]:
            continue
        if "contact" in r["marks"]:
            bout += 1
            sent = taken = 0
        if not bout:
            raise ValueError("Missing original contact")
        sent += r["outgoing"]
        taken += r["incoming"]
        yield dict(
            at=r["at"],
            bout=bout,
            involvement="acted" if sent else "attacked" if taken else "nearby",
            outgoing=r["outgoing"],
            incoming=r["incoming"],
            together=bool(r["work"]),
            death=r["death"],
            cast=bool(r["actions"].get("travel_cast")),
        )


def _boundary(rows, s):
    """Limit accounting to a disjoint interval (s,end). Keep a renewal second once."""
    origin = rows[s - START]
    if origin["death"] or origin["actions"].get("travel_cast"):
        return s + 1, "death" if origin["death"] else "travel"
    end = min(s + PERIOD + 1, STOP)
    for t in range(s + 1, end):
        r = rows[t - START]
        if r["cut"] or r["view"] is None:
            return t, r["cut"] or "gap"
        if r["death"]:
            return t + 1, "death"
        if r["local"]:
            return t + 1, "renewed"
        if r["actions"].get("travel_cast"):
            return t + 1, "travel"
    return end, "horizon" if end == s + PERIOD + 1 else "truncated"


def _batch(ledger, i, first, work, stop):
    b = ledger["batches"][i]
    lines = []
    for j in b["ids"]:
        p = ledger["payments"][j]
        if p["kind"] == "other":
            proof = "other"
        elif not proven(p):
            proof = "unknown"
        elif first is None or p["damage"] < first:
            proof = "outside"
        elif stop is not None and b["at"] >= stop:
            proof = "conflict"
        elif p["damage"] == first and p["kind"] not in work:
            proof = "outside"
        elif p["damage"] == first:
            proof = "first"
        else:
            proof = "later"
        lines.append(dict(kind=p["kind"], gold=p["gold"], proof=proof, hit=p["damage"]))
    return dict(number=i, at=b["at"], order=b["batch"], farm=b["farm"], lines=lines)


def _money(ledger, s, end, why, hit, work):
    """A receipt closes before the reveal cutoff. Never carry a hit across the break."""
    previous = None
    items = []
    conflict = end - 1 if why in ("death", "renewed", "travel") else None
    for i, b in enumerate(ledger["batches"]):
        if b["at"] <= s:
            if b["farm"]:
                previous = dict(at=b["at"], order=b["batch"], farm=b["farm"])
        elif b["at"] < end:
            items.append(_batch(ledger, i, hit, work, conflict))
        else:
            break
    return dict(
        previous=previous,
        items=items,
        first_farm=next((i for i, b in enumerate(items) if b["farm"]), None),
        first_link=next(
            (i for i, b in enumerate(items) if any(p["proof"] == "first" for p in b["lines"])), None
        ),
    )


def _reach(world, kind, key, start, last):
    """Recheck the ORIGINAL candidate along the observed path, even if it stops being nearest."""
    if key is None:
        return None
    touch = None
    through = start
    for u in range(start, last + 1):
        if not tracked(world, kind, key, through, u):
            break
        through = u
        if touch is None and key[0] in world.track.views[u].resources[kind]:
            touch = u
    return dict(through=through, touch=touch)


def _entered(world, pause, key, through):
    """Actual contact with the forecast tower circle. No interpolating across a gap."""
    v = pause["view"]
    option = v["options"]["creep"]
    if not option or option["wave"] is None:
        return None
    start = v["at"]
    _, tower, _ = interception(world, start, key)
    last = start
    for u in range(start, through + 1):
        b = world.boards[u]
        if not any(same_tower(tower, g) for g in b.own):
            break
        last = u
        point = b.creeps[key]
        if dist(tower.pos, point) <= RADIUS:
            return dict(through=u, at=u, near=dist(point, world.track.point(u)) <= ACCESS)
    return dict(through=last, at=None, near=None)


def trail(world, timeline, start):
    """Every pause includes t, but a t action can only close it after its decision."""
    rows = timeline["rows"]
    s = start["at"]
    end, why = _boundary(rows, s)
    pauses = []
    targets = []
    trace = []
    stop = why
    hit = None
    if start["together"]:
        stop = "together"
    else:
        for u in range(s + 1, end):
            r = rows[u - START]
            view, keys = freeze(world, s, u)
            if view["at"] != r["at"] or any(
                (view["options"][k] or {}).get("near", 0) != r["view"][v]
                for k, v in (("creep", "line"), ("neutral", "wild"))
            ):
                raise ValueError("Different observer or contact")
            pauses.append(dict(view=view, choice=compare(view)))
            targets.append(keys)
            trace.append(
                dict(
                    at=u,
                    activity=r["primary"],
                    work=r["work"],
                    step=r["step"],
                    local=r["local"],
                    actions=sorted(r["actions"]),
                    death=r["death"],
                    advice=[dict(stage=p["stage"], call=p["call"]) for p in r["pauses"]],
                )
            )
            if r["work"]:
                hit = u
                stop = (
                    "overlap"
                    if r["death"] or r["local"] or r["actions"].get("travel_cast")
                    else "hit"
                )
                break
    # These facts become visible only on reveal. Stop at the same first hit or censor.
    for row, ids, p in zip(trace, targets, pauses, strict=True):
        row["reach"] = {k: _reach(world, k, ids[k], row["at"], trace[-1]["at"]) for k in RESOURCES}
        line = row["reach"]["creep"]
        row["entry"] = _entered(world, p, ids["creep"], line["through"]) if line else None
    last = hit if hit is not None else s + len(trace) + 1
    budget = Counter(r["activity"] for r in trace if r["at"] < last)
    if sum(budget.values()) != len(trace) - int(hit is not None):
        raise ValueError("Unreconciled activity")
    return dict(
        pauses=pauses,
        actual=dict(
            end=end,
            cutoff=why,
            stop=stop,
            hit=hit,
            trace=trace,
            budget=dict(budget),
            money=_money(
                timeline["ledger"], s, end, why, hit, trace[-1]["work"] if hit is not None else []
            ),
        ),
    ), targets
