"""Ingress checks shared by the public reveal, offline evaluator and post-game cards."""

from collections import defaultdict

from dota_items.contracts.decision_match import CHAPTERS, SPANS, Event, clock

_ACTIONS = {
    "opening": "move",
    "hit": "cast attack",
    "wave": "hold withdraw move",
    "exit": "move attack",
    "support": "teleport walk",
    "siege": "push guard withdraw",
}
_OUTCOMES = {
    "opening": "join opposing station ally_left",
    "hit": "launch impact lethal escape",
    "wave": "pulling neutral engaged join opposing position",
    "exit": "neutral next position clear resupply",
    "support": "channel cancel arrive ally_left objective_end fight_end",
    "siege": "contact defend spend escape buyback",
}
_COMMON = set("spot damage taken payment hits death spawn gap close".split())
_TARGET = set(
    (
        "cast attack teleport walk push spot join opposing ally_left launch impact lethal "
        "payment damage taken pulling neutral engaged next channel cancel arrive "
        "objective_end fight_end contact defend buyback"
    ).split()
)
_VALUE = set(
    (
        "cast launch impact lethal payment damage taken hits "
        "engaged next resupply contact defend spend"
    ).split()
)
_FRAMES = set("position hits spawn resupply neutral next spot".split())
_CUTS = {h + d for h in SPANS for d in (0, 1)}


def _valid(s, e, commands):
    topic, start = CHAPTERS[e.index]
    span = 10 if commands else 30
    allowed = (_ACTIONS if commands else _OUTCOMES)[topic].split()
    if not (
        e.player == s.player
        and e.actor == (100, 7)
        and (e.kind in allowed or not commands and e.kind in _COMMON)
        and clock(max(start, s.second))
        < e.occurred
        <= e.known
        <= clock(min(start + 1, s.second) + span)
        and (e.batch is not None or e.kind == "gap")
        and (e.kind not in _TARGET or e.target)
        and (e.kind not in _VALUE or e.value is not None)
        and (e.kind not in ("launch", "impact", "lethal", "payment") or e.value)
        and (e.kind in ("gap", "hits", "spot", "position", "close", "death") or e.site)
        and (e.kind in ("gap", "close", "hits", "death", "attack") or e.xy)
    ):
        return False
    if e.kind == "close":
        return (
            e.occurred[0] - start in _CUTS
            and e.occurred == clock(e.occurred[0]) == e.known
            and e.xy is e.target is e.value is e.site is None
        )
    if e.kind == "gap":
        return e.xy is e.target is e.site is None and e.value in (0, 1, 2)
    if commands and e.kind != "cast" and e.value is not None:
        return False
    if e.kind in ("spot", "buyback"):
        return e.target == (210, 5)
    if e.kind in ("ally_left", "cast") or e.kind == "escape" and topic == "hit":
        return e.target == (200, 3)
    if topic == "exit" and e.kind in ("position", "neutral"):
        return e.value is not None
    return True


def checked(s, rows, *, commands):
    if type(rows) is not tuple or any(type(e) is not Event for e in rows):
        raise ValueError("Expected bound observations")
    if len({r.id for r in rows}) != len(rows):
        raise ValueError("Repeated source identifier")
    streams = defaultdict(list)
    for e in rows:
        if not _valid(s, e, commands):
            raise ValueError("Invalid practice observation or reveal interval")
        streams[e.index, e.life].append(e)
    for events in streams.values():
        # A later, richer clip can reveal an impossible earlier seal. Never
        # silently drop the pending evidence or certify a zero in that slice.
        closed = set()
        for e in events:
            if e.kind != "close":
                continue
            if e.occurred in closed or any(
                r.occurred <= e.occurred and (r.kind == "gap" or r.known > e.occurred)
                for r in events
            ):
                raise ValueError("Overlapping or premature closure")
            closed.add(e.occurred)
    return tuple(sorted(rows, key=lambda r: (r.known, r.occurred, r.id)))


def departure_samples(state, results):
    """Observed transition frames are strict whole seconds, combat packets are not."""
    positions = {}
    holes = set()
    units = set()
    membership = {tuple(u["entity"]): u["batch"] for u in state["units"] if u["kind"] == "lane"}
    death = None
    spawned = None
    for e in sorted(results, key=lambda e: (e.occurred, e.id)):
        at = e.occurred
        if e.kind == "death" and e.life == state["life"]:
            death = at
        if e.kind == "gap":
            if at in holes or at != clock(at[0]):
                raise ValueError("Duplicate or uncalibrated frame gap")
            holes.add(at)
        if e.kind not in _FRAMES:
            continue
        if not at == clock(at[0]) == e.known:
            raise ValueError("Unexpected sample clock")
        if e.kind == "spawn":
            if not (death and death < at and e.life == state["life"] + 1 and spawned is None):
                raise ValueError("Unbound life segment")
            spawned = at
        if e.kind == "position":
            name = next(
                (k for k in ("lane", "camp", "base", "other") if state["sites"][k] == list(e.xy)),
                None,
            )
            if (
                at in positions
                or e.site != name
                or e.batch != state["batch"]
                or (death and at >= death and e.life == state["life"])
            ):
                raise ValueError("Inconsistent player frame")
            positions[at] = e
        if e.target:
            key = at, e.target[0]
            if key in units:
                raise ValueError("Two samples of one entity at the same tick")
            units.add(key)
        if e.kind == "next" and membership.setdefault(e.target, e.batch) != e.batch:
            raise ValueError("A registered member changed waves")
    for t, position in positions.items():
        if t in holes or position.life != state["life"] + int(spawned is not None and t >= spawned):
            raise ValueError("Missing or unbound player frame")
    for e in results:
        if e.kind in ("hits", "resupply", "spawn"):
            a = positions.get(e.occurred)
            if not a or (a.life, a.xy, a.site, a.batch) != (e.life, e.xy, e.site, e.batch):
                raise ValueError("No matching player for resource sample")
