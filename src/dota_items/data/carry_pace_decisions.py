"""Align earlier reasoning and observed milestones. Neither owns a second of the clock."""

from collections import defaultdict
from dataclasses import dataclass, field
from math import dist

from dota_items.sources.carry_response_replay import START, STOP

from .carry_exit_window import QUIET
from .carry_relay_wave import group


@dataclass(slots=True)
class Links:
    # These channels have very different visibility. Nothing in marks goes into a prompt.
    pauses: dict = field(default_factory=lambda: defaultdict(list))
    marks: dict = field(default_factory=lambda: defaultdict(set))
    landings: dict = field(default_factory=dict)
    visits: list = field(default_factory=list)

    def pause(self, t, stage, call, origin, **kwargs):
        if not START <= origin <= t < STOP:
            raise ValueError("Pause before the original decision")
        if any(p["stage"] == stage for p in self.pauses[t]):
            raise ValueError("Duplicated decision clock")
        self.pauses[t].append(dict(stage=stage, call=call, origin=origin, **kwargs))

    def mark(self, t, code):
        if t is not None:
            if not START <= t < STOP:
                raise ValueError("Event outside review")
            self.marks[t].add(code)


def _response(links, tr, signal, response, leave, cutoff):
    s = signal[0]
    entry = leave["entry"]
    if s != response["alert"]["at"] or s != entry["signal"]:
        raise ValueError("Signal evidence moved")
    prompts = [response["alert"]]
    if response["contact"] and response["contact"]["at"] != s:
        prompts.append(response["contact"])
    for p in prompts:
        if p["at"] >= cutoff:
            break
        travel = p["travel"]
        links.pause(
            p["at"],
            "support",
            p["choice"]["direction"],
            s,
            severity=p["ally"]["severity"],
            hp=p["ally"]["hp"],
            threats=p["ally"]["attackers"],
            remaining=p["choice"]["remaining"],
            eta=travel and travel["trip"]["eta"],
            via=travel and travel["trip"]["via"],
        )
    at = entry["at"]
    if at is None:
        if entry["fixed"] is not None and entry["fixed"] < cutoff:
            links.mark(entry["fixed"], "site")
        return
    if at >= cutoff:
        return
    links.mark(at, "onsite" if at == s else "joined")
    # Include only steps that actually approached the original alert AND the
    # moving ally. Arrival alone can be due to movement by the teammate.
    if at > s and tr.continuous(s, at):
        samples = response["actual"]["motion"]["samples"]
        for a, b in zip(samples, samples[1:], strict=False):
            if b["at"] > at:
                break
            if (
                a["moving"] is not None
                and b["moving"] is not None
                and b["fixed"] < a["fixed"]
                and b["moving"] < a["moving"]
            ):
                links.mark(b["at"], "toward_ally")
    study = leave["study"]
    if study is None:
        raise ValueError("Arrival without an exit record")
    for p in study["pauses"]:
        if p["at"] >= cutoff:
            break
        pick = p["choice"]
        links.pause(
            p["at"],
            "exit",
            pick["call"],
            s,
            risk=pick["risk"],
            unavailable=pick["unavailable"],
            disarmed=p["actor"]["disarmed"],
            resources=pick["resources"],
            hot=pick["hot"],
            urgent=pick["urgent"],
            defend=pick["defend"],
        )
    for row in study["actions"]:
        if row["at"] < cutoff:
            for clue in row["clues"]:
                if clue["kind"] in ("cover", "chase"):
                    links.mark(row["at"], clue["kind"])


def _route(links, case):
    for p in case["pauses"]:
        choice, v = p["decision"], p["view"]
        links.pause(
            v["at"],
            "route",
            choice["call"],
            case["at"],
            reason=choice["reason"],
            options=choice["available"],
            since=case["last"],
        )
    zone = case["actual"]["zone"]
    if zone["held"]:
        for t in range(zone["stage"], zone["wave"]):
            links.mark(t, "tower_wait")
        links.mark(zone["wave"], "tower_wave")


def _handoff(links, case):
    links.mark(case["hit"], "rotation")
    for p, follow in zip(case["pauses"], case["actual"]["later"], strict=True):
        choice, v = p["decision"], p["view"]
        if v["at"] != follow["at"]:
            raise ValueError("Changed wave timeline")
        links.pause(
            v["at"],
            "relay",
            choice["call"],
            case["at"],
            reason=choice["reason"],
            ally=choice["ally"],
            eta=v["wave"] and v["wave"]["eta"],
            spare=choice["clocks"]["1"]["leave"],
            room=choice["clocks"]["1"]["room"],
            ready=sum(int(bool(a["ready"])) for a in v["allies"]),
            hit=case["hit"],
        )
        if choice["call"] == "split" and follow["wave"]:
            for visit in follow["wave"]["visits"]:
                if visit["label"] == choice["ally"] and visit["hit"] is not None:
                    links.mark(visit["hit"], "ally_hit")


def _returning(world, case, landing, catch):
    """After a compatible landing count only actual steps toward the original point."""
    tr = world.track
    at = case["at"]
    wave = group(world.boards, at, tr.point(at))
    # The relay also numbers the sequential waves. It is the geometry here
    # that must agree with the frozen comparison at the start of the defense.
    frozen = case["pauses"][0]["view"]["wave"]
    if not wave or any(frozen[k] != v for k, v in wave.view(tr.point(at)).items()):
        raise ValueError("Different interception point")
    for t in range(landing + 1, catch + 1):
        if not tr.continuous(landing, t):
            raise ValueError("Lost observation after TP")
        if dist(tr.point(t), wave.point) < dist(tr.point(t - 1), wave.point):
            yield t


def _defense(links, world, case):
    plan, outcome = case["plan"], case["actual"]
    links.mark(case["at"], "failed")
    for p in case["pauses"]:
        choice, v = p["decision"], p["view"]
        best, pressure = choice["best"], v["pressure"]
        links.pause(
            v["at"],
            "defense",
            choice["call"],
            case["at"],
            reason=choice["reason"],
            receiver=plan["ally"],
            lost=plan["lost"],
            late=plan["late"],
            ally=choice["ally"],
            margin=v["gap"],
            wave=v["wave"]["eta"],
            from_here=v["direct"]["walk"],
            guards=pressure["guards"],
            candidates=sum(
                int(bool(a["ready"])) for a in v["allies"] if a["label"] != plan["ally"]
            ),
            loss=pressure["loss"],
            tp=choice["tp"],
            spare=best and best["spare"],
            eta=best and best["time"],
        )
    landing = outcome["landed"]
    if landing is not None:
        jump = outcome["jump"]
        if not jump["linked"] or jump["at"] != landing or landing in links.landings:
            raise ValueError("Duplicated or incompatible TP")
        links.landings[landing] = jump["cast"]
        for t in range(jump["cast"] + 1, landing + 1):
            links.mark(t, "transfer")
        links.mark(landing, "landed")
    for visit in outcome["later"][0]["visits"]:
        if not visit["label"]:
            links.mark(visit["catch"], "arrive")
            links.mark(visit["hit"], "defended")
            if (
                landing is not None
                and visit["catch"] is not None
                and landing <= visit["catch"] <= (visit["hit"] or -1)
            ):
                for t in _returning(world, case, landing, visit["catch"]):
                    links.mark(t, "returning")
        elif visit["hit"] is not None:
            links.mark(
                visit["hit"], "original_hit" if visit["label"] == plan["ally"] else "other_hit"
            )


def align(world, responses, exits, routes, relays, defenses):
    """Use the most recent eligible alert at every pause. Keep other tasks in parallel."""
    links = Links()
    track = world.track
    signals = track.alerts
    bounds = [s[0] for s in signals[1:]] + ([STOP] if signals else [])
    for args in zip(signals, responses, exits, bounds, strict=True):
        _response(links, track, *args)
    for c in routes:
        if c["at"] != c["last"] + QUIET + 1:
            raise ValueError("Different post-fight clock")
        _route(links, c)
    for c in relays:
        _handoff(links, c)
    for c in defenses:
        _defense(links, world, c)
    return links
