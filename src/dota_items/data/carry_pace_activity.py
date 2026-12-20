"""Partition every sampled second, retaining competing observations on separate channels."""

from collections import Counter
from math import dist

from dota_items.sources.carry_response_replay import START, STOP

from .carry_defense_map import tower_hit
from .carry_exit_actions import FARM_REACH
from .carry_exit_evidence import MOVE, STEP
from .carry_exit_window import QUIET, local_hits
from .carry_journey_map import AREA, JUMP, ratio
from .carry_journey_proof import CONTACT_AGE, homes
from .carry_macro import PERIOD, RADIUS
from .carry_response_context import LOOK
from .carry_routes_context import _prior
from .transition_receipts import RESOURCES
from .whole_wave_review import ACCESS

WALK = MOVE // STEP
SCALES = (WALK // 2, WALK, WALK * 2)


def snapshot(world, t):
    """Only the acting team's visibility, and no event at t. Exclude any role evidence."""
    tr = world.track
    here = tr.point(t)
    if here is None:
        return None
    view, board = tr.views[t], world.boards[t]
    return dict(
        hp=ratio(view.hp),
        mana=ratio(view.mana),
        line=len(view.resources["creep"]),
        wild=len(view.resources["neutral"]),
        foes=sum(dist(here, p) <= RADIUS for p in view.enemies.values()),
        fog=any(age <= LOOK and dist(here, p) <= RADIUS for age, p in _prior(tr, t)),
        allies=sum(dist(here, p) <= RADIUS for p in view.allies),
        home=tr.at_home(t),
        defend=sum(g.falling for g in board.own),
        push=sum(g.falling for g in board.enemy),
    )


def _wait(world, rows, hit):
    """Retrospective only. A visible creep travelled toward a stationary player.

    Demand continuous observation of the same lead up to a local lane hit. A
    vanishing creep, nearby competing work or the hero walking up stops the check.
    """
    tr = world.track
    point = tr.point(hit)
    now = world.boards[hit].creeps
    near = {k for k, p in now.items() if dist(point, p) <= ACCESS}
    earliest = None
    entry = hit
    for t in range(hit - 1, max(START - 1, hit - CONTACT_AGE - 1), -1):
        r = rows[t - START]
        if (
            not tr.continuous(t, hit)
            or dist(point, tr.point(t)) > MOVE
            or "neutral" in r["near"]
            or r["actions"]
            or r["view"]["home"]
            or r["local"]
            or (r["step"] or 0) >= WALK
            or (rows[t + 1 - START]["step"] or 0) >= WALK
        ):
            break
        prev = world.boards[t].creeps
        near = {
            k
            for k in near
            if k in prev
            and dist(prev[k], now[k]) <= JUMP
            and dist(prev[k], point) > dist(now[k], point)
        }
        if not near:
            break
        if "creep" in r["near"]:
            if not any(dist(prev[k], tr.point(t)) <= ACCESS for k in near):
                break
            entry = t
        elif hit - t >= STEP and any(
            dist(prev[k], point) > ACCESS
            and dist(prev[k], point) - dist(world.boards[hit].creeps[k], point) >= MOVE
            for k in near
        ):
            earliest = t
        now = prev
    return range(earliest, entry) if earliest is not None else ()


def _combat(tr, t):
    combat = local_hits(tr, t)
    return len(combat), sum(a == tr.name for a, _ in combat), sum(b == tr.name for _, b in combat)


def _observe(world, links, t):
    tr = world.track
    row = tr.rows[t]
    acts = dict(world.hits[tr.name].get(t, {}))
    step = None
    if t > START and tr.continuous(t - 1, t):
        step = round(dist(tr.point(t - 1), tr.point(t)), 3)
    local, outgoing, incoming = _combat(tr, t)
    return dict(
        at=t,
        status=row.status,
        cut=tr.breaks.get(t),
        step=step,
        view=snapshot(world, t),
        pauses=links.pauses.get(t, []),
        near=sorted(row.near),
        actions=acts,
        local=local,
        outgoing=outgoing,
        incoming=incoming,
        work=[k for k in RESOURCES if acts.get(k) and k in row.near],
        death=bool(tr.obs.deaths.get((tr.name, t))),
    )


def _mark(world, links, rows):
    tr = world.track
    home = {}
    links.visits = homes(tr)
    for v in links.visits:
        links.mark(v["start"], v["kind"])
        for t in range(v["start"], v["last"] + 1):
            home[t] = v["kind"]
    last = prior = None
    for r in rows:
        t = r["at"]
        if r["cut"] or (t > START and rows[t - START - 1]["death"]):
            last = prior = None
        if (
            r["actions"].get("tower")
            and tr.point(t) is not None
            and any(
                dist(tr.point(t), g.pos) <= FARM_REACH and tower_hit(world, t, g)
                for g in world.boards[t].enemy
            )
        ):
            links.mark(t, "near_tower")
        if t in tr.casts:
            links.mark(t, "cast")
        if last is not None and last + 1 + QUIET == t:
            links.mark(last, "last")
            links.mark(t, "quiet")
            last = None
        if r["local"]:
            if last is None:
                links.mark(t, "contact")
            last = t
        if r["work"]:
            if prior is not None and t - prior <= PERIOD:
                if r["work"] != rows[prior - START]["work"]:
                    links.mark(t, "switch")
                if dist(tr.point(prior), tr.point(t)) > AREA:
                    links.mark(t, "area")
            prior = t
        if r["work"] == ["creep"]:
            for u in _wait(world, rows, t):
                links.mark(u, "wave_wait")
        r["base"] = home.get(t)
    for r in rows:
        r["marks"] = sorted(links.marks.get(r["at"], ()))


def activity(r, threshold=WALK):
    """The primary code is for addition only. Do not infer intent from the priority."""
    if r["status"] in ("dead", "dying"):
        return "dead"
    if r["view"] is None:
        return "gap"
    actions, marks = r["actions"], r["marks"]
    if r["incoming"] or r["outgoing"]:
        return "battle"
    if actions.get("tower"):
        return "tower"
    if r["work"]:
        return "mixed" if len(r["work"]) > 1 else r["work"][0]
    if r["base"]:
        return r["base"]
    if "transfer" in marks or "landed" in marks:
        return "tp"
    if r["cut"] == "jump":
        return "jump"
    if actions.get("tower_in"):
        return "fire"
    if r["step"] is not None and r["step"] >= threshold:
        if "toward_ally" in marks:
            return "support"
        if "returning" in marks:
            return "return"
        return "walk"
    if r["local"]:
        return "near_fight"
    if "tower_wait" in marks or "wave_wait" in marks:
        return "wait"
    if actions.get("travel_cast"):
        return "cast"
    if actions:
        return "remote"
    if r["near"]:
        return "near"
    return "small" if r["step"] else "unknown"


def observe(world, links):
    rows = [_observe(world, links, t) for t in range(START, STOP)]
    _mark(world, links, rows)
    for r in rows:
        r["primary"] = activity(r)
    return rows


def budget(rows):
    return dict(Counter(r["primary"] for r in rows))


def sensitivity(rows):
    return {str(n): dict(Counter(activity(r, n) for r in rows)) for n in SCALES}
