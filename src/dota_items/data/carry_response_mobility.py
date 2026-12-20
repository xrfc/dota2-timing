"""Conditional travel scenarios at the pause, never fitted to the observed arrival."""

from math import ceil, dist, isclose
from statistics import median

from dota_items.contracts.numeric import number
from dota_items.sources.carry_response_replay import START

from .carry_journey_map import grid
from .carry_macro import RADIUS
from .teleports import MAX_WAIT
from .unit_state import decode

DELAYS = (0, 2, 4, 6)
CHANNELS = (3, 5)
HISTORY = 8
DETOUR = 1.2
BLOCKING = {"rooted", "stunned", "hexed"}


def _seconds(v):
    # Never round a non-zero travel duration down to "already there".
    return ceil(v * 10) / 10


def _speed(track, t, raw):
    rates = []
    for u in range(t, max(START, t - HISTORY), -1):
        if not track.continuous(u - 1, u):
            break
        speed = dist(track.point(u - 1), track.point(u))
        if 150 <= speed <= 550:
            rates.append(round(speed, 1))
    field = raw if number(raw) and 0 < raw <= 700 else None
    recent = median(rates) if len(rates) >= 3 else None
    if recent is not None:
        recent = round(recent, 1)
    return dict(
        field=field,
        recent=recent,
        samples=len(rates),
        reference=recent if recent is not None else field,
    )


def _cooldown(opt, previous):
    now = opt["cooldown"]
    if not number(now) or now < 0:
        return "unknown"
    if now == 0:
        return "zero"
    matching = [
        p
        for p in previous
        if all(p[k] == opt[k] for k in ("family", "item", "handle", "slot", "entity"))
    ]
    elapsed = matching[0]["cooldown"] if len(matching) == 1 else None
    if number(elapsed) and isclose(elapsed - now, 1.0, abs_tol=0.05):
        return "countdown"
    return "positive"


def _gate(opt, previous, flags, mana, hit):
    family = opt["family"]
    held = opt["item"]
    cd = _cooldown(opt, previous)
    if family == "travel":
        return dict(family=family, state="modifier", reasons=["travel_upgrade"])
    missing, blocked = [], []
    if held:
        if family == "scroll" and opt["slot"] != 15:
            missing.append("special_slot")
        elif family != "scroll" and opt["slot"] not in range(6):
            blocked.append("outside_inventory")
    elif type(opt["level"]) is not int or opt["level"] < 0:
        missing.append("level")
    elif opt["level"] == 0:
        blocked.append("unlearned")
    for key, expected in (("activated", True), ("hidden", False), ("phase", False)):
        if type(opt[key]) is not bool:
            missing.append(key + "_unknown")
        elif opt[key] != expected:
            blocked.append(key)
    if cd in ("unknown", "positive"):
        missing.append("cooldown_" + cd)
    elif cd == "countdown":
        blocked.append("cooling")
    cost = opt["cost"]
    if not number(cost) or cost < 0 or mana is None:
        missing.append("mana_unknown")
    elif mana < cost:
        blocked.append("mana")
    if family == "scroll":
        if type(opt["charges"]) is not int or opt["charges"] < 0:
            missing.append("count_unknown")
        elif opt["charges"] == 0:
            blocked.append("empty")
    if flags is None:
        missing.append("control_unknown")
    else:
        inhibit = BLOCKING | ({"muted"} if held else {"silenced"})
        missing.extend(sorted(set(flags) & inhibit))
    if family == "dagger" and hit:
        missing.append("recent_hit")
    if family in ("target", "point", "push", "global"):
        missing.append("special_target")
    elif family in ("blink", "dagger") and (not number(opt["range"]) or opt["range"] <= 0):
        missing.append("distance_unknown")
    state = "blocked" if blocked else "uncertain" if missing else "candidate"
    return dict(
        family=family,
        state=state,
        reasons=blocked + missing,
        cooldown=cd,
        seconds=_seconds(opt["cooldown"]) if cd not in ("zero", "unknown") else None,
        cost=cost if number(cost) and cost >= 0 else None,
        count=opt["charges"] if family == "scroll" and type(opt["charges"]) is int else None,
        reach=opt["range"] if number(opt["range"]) and opt["range"] > 0 else None,
    )


def _moves(track, frames, t):
    row = frames[t]["heroes"][track.name]["movement"]
    old = []
    if (
        t > START
        and track.rows[t - 1].entity == track.rows[t].entity
        and track.point(t - 1) is not None
    ):
        old = frames[t - 1]["heroes"][track.name]["movement"]["moves"]
    state = row["state"]
    flags = decode(state) if type(state) is int and 0 <= state < 2**64 else None
    mana = track.views[t].mana
    hit = any(
        victim == track.name
        for s in range(max(START, t - 3), t)
        for _, victim in track.obs.damage.get((track.team, s), ())
    )
    gates = [_gate(o, old, flags, None if mana is None else mana[0], hit) for o in row["moves"]]
    seen = next(
        (u for u in reversed(track.casts) if 0 < t - u <= MAX_WAIT and track.continuous(u, t)), None
    )
    return dict(
        speed=_speed(track, t, row["speed"]),
        state=flags,
        recent_scroll=seen,
        items_incomplete=bool(row["unknown_slots"]),
        scroll_unknown=15 in row["unknown_slots"],
        mana=None if mana is None else int(mana[0]),
        options=gates,
    )


def _travel(point, here, towers, moves):
    speed = moves["speed"]
    rate = speed["reference"]
    need = max(0, dist(point, here) - RADIUS)
    ready = [g["family"] for g in moves["options"] if g["state"] == "candidate"]
    controls = moves["state"]
    impeded = controls is None or bool(BLOCKING.intersection(controls))
    walk = None if rate is None else _seconds(need / rate)
    native = None if speed["field"] is None else _seconds(need / speed["field"])
    anchor = min(towers, key=lambda p: (dist(p, point), p), default=None)
    scroll = None
    remain = 0
    if anchor is not None:
        remain = max(0, dist(anchor, point) - RADIUS)
        leg = remain / rate if rate is not None else (0 if not remain else None)
        eligible = (
            ready.count("scroll") == 1
            and not moves["scroll_unknown"]
            and moves["recent_scroll"] is None
        )
        scroll = dict(
            cell=grid(anchor),
            distance=round(dist(anchor, point)),
            eligible=eligible,
            times=None if leg is None else [_seconds(delay + leg) for delay in CHANNELS],
        )
    gap_closer = None
    for opt in moves["options"]:
        if opt["family"] in ("blink", "dagger") and opt["state"] == "candidate" and rate:
            value = _seconds(max(0, need - opt["reach"]) / rate)
            gap_closer = value if gap_closer is None else min(value, gap_closer)
    # Use the slower scroll assumption to select a candidate. This is not a pathfinder.
    methods = {}
    if not impeded and walk is not None and moves["recent_scroll"] is None:
        methods["walk"] = walk
    if scroll and scroll["eligible"] and scroll["times"] is not None:
        methods["tower"] = max(scroll["times"])
    via = min(methods, key=methods.get) if methods else None
    eta = methods.get(via)
    if need == 0:
        via, eta = "here", 0
    stress = None
    if via:
        # A sensitivity check only. No path information or future speed goes in.
        distance = remain if via == "tower" else need
        slow = min(v for v in (speed["field"], rate) if v) if distance else None
        stress = _seconds(
            (max(CHANNELS) if via == "tower" else 0) + (DETOUR * distance / slow if distance else 0)
        )
    return dict(
        distance=round(dist(point, here)),
        stress=stress,
        walk=walk,
        native=native,
        scroll=scroll,
        blink_floor=gap_closer,
        via=via,
        eta=eta,
        delays=[
            dict(
                wait=d,
                arrival=None if eta is None else round(eta + d, 1),
                stress=None if stress is None else round(stress + d, 1),
            )
            for d in DELAYS
        ],
    )


def estimate(track, frames, t, point, towers):
    if track.point(t) is None:
        return None
    moves = _moves(track, frames, t)
    return dict(**moves, trip=_travel(point, track.point(t), towers, moves))
