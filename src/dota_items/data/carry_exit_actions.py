"""Conditional next actions at the pause, and a separate account of observed movement."""

from math import dist

from .carry_exit_context import TOWER_DANGER
from .carry_exit_evidence import MOVE, STEP, between, pursuit
from .carry_exit_window import friend_position, local_hits
from .carry_macro import RADIUS
from .carry_response_context import LOOK

LOW_HP = 35
BURST = 20
WEAK_TARGET = 45
FARM_REACH = 1800


def danger(v, *, low_hp=LOW_HP, burst=BURST):
    p = v["actor"]
    if p["hp"] is None:
        return "missing"
    if p["hp"] <= low_hp:
        return "low"
    if v["recent"]["tower_in"]:
        return "fire"
    if p["loss"] is not None and p["loss"] >= burst and v["recent"]["incoming"]:
        return "burst"
    if p["foes"] > p["friends"] + 1:
        return "numbers"
    return None


def _chase(v):
    seen = [r for r in v["enemies"] if (r["struck"] or r["threat"]) and r["gap"] <= RADIUS]
    if not seen:
        return "unseen"
    if all(r["away"] is None for r in seen):
        return "lost_track"
    if not any(r["fleeing"] for r in seen):
        return "stationary"
    if not any(r["fleeing"] and r["hp"] is not None for r in seen):
        return "unknown_hp"
    if not any(r["fleeing"] and r["hp"] is not None and r["hp"] <= WEAK_TARGET for r in seen):
        return "healthy"
    if any(g["opposing"] and g["gap"] <= TOWER_DANGER and not g["creeps"] for g in v["towers"]):
        return "dive"
    p = v["actor"]
    if p["hp"] is None or p["hp"] < 50 or p["foes"] > p["friends"] + 1:
        return "exposed"
    return "candidate"


def _cover(v):
    a = v["ally"]
    if not a or not a["close"]:
        return "apart"
    if not a["hits"]:
        return "quiet"
    if not any(r["threat"] for r in v["enemies"]):
        return "missing_threat"
    if a["back"] or a["attackers"] >= 2 or (a["hp"] is not None and a["hp"] <= 40):
        return "candidate"
    return "nearby"


def _push(v):
    enemy = [r for r in v["towers"] if r["opposing"]]
    if not enemy:
        return "no_tower"
    if not any(r["creeps"] for r in enemy):
        return "no_wave"
    if v["actor"]["foes"] or all(r["defenders"] for r in enemy if r["creeps"]):
        return "contested"
    age = v["actor"]["last_seen_age"]
    if age is not None and age <= LOOK:
        return "fog"
    return "candidate"


def resources(v):
    """The lanes or camps plausibly reachable now, before asking which gets paid."""
    return [
        kind
        for kind in ("creep", "neutral")
        if (place := v["actor"]["nearest"][kind])
        and place["distance"] <= FARM_REACH
        and not place["threats"]
    ]


def _farm(v):
    p = v["actor"]
    nearby = [z for z in p["nearest"].values() if z and z["distance"] <= FARM_REACH]
    if not nearby:
        return "unseen"
    if any(r["opposing"] and r["gap"] <= TOWER_DANGER for r in v["towers"]):
        return "dive"
    if p["foes"] or not resources(v):
        return "contested"
    if p["last_seen_age"] is not None and p["last_seen_age"] <= 4:
        return "fog"
    return "candidate"


def choose(v):
    risk = danger(v)
    options = dict(chase=_chase(v), cover=_cover(v), push=_push(v), farm=_farm(v))
    last = v["recent"]["last_local"]
    hot = last is not None and v["at"] - last <= 2
    defend = any(not g["opposing"] and g["loss"] is not None and g["loss"] > 0 for g in v["towers"])
    urgent = bool(v["ally"] and v["ally"]["close"] and v["ally"]["hits"])
    unavailable = v["actor"]["control"] is None or bool(v["actor"]["control"])
    if risk:
        call = "unknown" if risk == "missing" else "withdraw"
    elif unavailable or v["actor"]["disarmed"]:
        call = "hold"
    elif options["cover"] == "candidate":
        call = "cover"
    elif defend:
        call = "defend"
    elif options["chase"] == "candidate":
        call = "chase"
    elif v["actor"]["foes"] or hot or urgent:
        call = "hold"
    elif options["push"] == "candidate":
        call = "push"
    elif options["farm"] == "candidate":
        call = "farm"
    else:
        call = "regroup"
    return dict(
        call=call,
        risk=risk,
        options=options,
        resources=resources(v) if call == "farm" else [],
        hot=hot,
        defend=defend,
        urgent=urgent,
        unavailable=unavailable,
    )


def _clues(track, frames, signal, start, v):
    """Two visible seconds of movement, coupled to an exchange with that same opponent.

    A hit may land on the previous or current second. It is never evidence that the
    player issued an order then. Do not carry pre-arrival movement across the join.
    """
    t = v["at"]
    if t - STEP < start or not track.continuous(t - STEP, t):
        return []
    me = track.point(t)
    friend = friend_position(track, signal, t)
    ally = v["ally"]
    details = []
    for key, pos in track.views[t].enemies.items():
        if dist(me, pos) > RADIUS:
            continue
        contact = [
            (s, a == track.name)
            for s in (t - 1, t)
            for a, b in track.obs.damage.get((track.team, s), ())
            if {a, b} == {key, track.name}
        ]
        if not contact:
            continue
        away, advance = pursuit(track, frames, key, t)
        if away is None:
            continue
        facts = dict(
            original=key == signal[3], away=away, advance=advance, gap=round(dist(me, pos))
        )
        out = [s for s, sent in contact if sent]
        if out and away >= MOVE and advance >= MOVE:
            details.append(dict(kind="chase", hit=out[-1], **facts))
        if ally and ally["back"] and between(me, friend, pos):
            before = next(
                (
                    s
                    for s in range(contact[-1][0] - 1, max(t - LOOK, signal[0] - 1) - 1, -1)
                    if (key, signal[2]) in track.obs.damage.get((track.team, s), ())
                ),
                None,
            )
            if before is not None:
                details.append(
                    dict(
                        kind="cover",
                        hit=contact[-1][0],
                        out=contact[-1][1],
                        threat=before,
                        home_gain=ally["home_gain"],
                        **facts,
                    )
                )
    return sorted(details, key=lambda x: (x["kind"], not x["original"], x["gap"]))


def observe(track, frames, signal, start, view, hits, losses):
    """Evidence from the packet interval after this pause. Never used to recommend."""
    t = view["at"]
    local = local_hits(track, t)
    data = dict(hits.get(t, {}))
    data.update(losses.get(t, {}))
    if local:
        data["local"] = len(local)
        for key, n in dict(
            outgoing=sum(a == track.name for a, _ in local),
            original=local.count((track.name, signal[3])),
            incoming=sum(b == track.name for _, b in local),
            ally_in=sum(b == signal[2] for _, b in local) if view["ally"] else 0,
        ).items():
            if n:
                data[key] = n
    clues = _clues(track, frames, signal, start, view)
    return dict(at=t, hits=data, clues=clues, jump=track.breaks.get(t) == "jump")
