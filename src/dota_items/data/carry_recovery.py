"""When, after visible local combat, could the carry have returned to a resource?"""

from collections import Counter

from dota_items.sources.carry_response_replay import START, STOP

from . import carry_pace
from .carry_journey_role import identify
from .carry_macro_evidence import Observations
from .carry_recovery_return import assess
from .carry_recovery_trail import _boundary, _money, starts, trail
from .carry_relay import observer


def _summary(timeline, cases):
    if len(cases) != sum(bool(r["local"]) for r in timeline["rows"]):
        raise ValueError("Missing combat second")
    options = []
    money = []
    counts = Counter()
    activities = Counter()
    for c in cases:
        act = c["actual"]
        counts[c["assessment"]["status"]] += 1
        activities.update(act["budget"])
        options.extend(p["view"]["at"] for p in c["pauses"])
        money.extend(b["number"] for b in act["money"]["items"])
        if c["pauses"] and c["pauses"][0]["view"]["at"] != c["at"] + 1:
            raise ValueError("Changed pause clock")
        if len(c["pauses"]) != len(act["trace"]):
            raise ValueError("Unpaired pause")
    if options != sorted(set(options)) or money != sorted(set(money)):
        raise ValueError("Repeated second or receipt")
    if sum(activities.values()) + sum(c["actual"]["hit"] is not None for c in cases) != len(
        options
    ):
        raise ValueError("Unbalanced decision time")
    # One representative per bout. The next payment is deliberately absent from this sort.
    eligible = [i for i, c in enumerate(cases) if c["assessment"]["review_from"] is not None]
    order = sorted(
        eligible,
        key=lambda i: (-cases[i]["assessment"]["tail"], cases[i]["assessment"]["review_from"]),
    )
    picks = {}
    for i in order:
        picks.setdefault(cases[i]["bout"], i)
    return dict(
        contacts=len(cases),
        bouts=len({c["bout"] for c in cases}),
        pauses=len(options),
        seconds=dict(activities),
        batches=len(money),
        counts=dict(counts),
        participated=len({c["bout"] for c in cases if c["involvement"] == "acted"}),
        first_hits=sum(c["actual"]["hit"] is not None for c in cases),
        with_receipt=sum(c["actual"]["money"]["first_link"] is not None for c in cases),
        opportunity=len(eligible),
        picks=list(picks.values())[:3],
        seconds_to_review=sum(cases[i]["assessment"]["tail"] for i in eligible),
    )


def _side(world, prior):
    timeline = prior["timeline"]
    if (timeline is not None) != (world is not None):
        raise ValueError("Inconsistent observer eligibility")
    if world is None:
        return dict(role=prior["role"], cases=[], summary=None)
    cases = []
    for origin in starts(timeline):
        record, targets = trail(world, timeline, origin)
        case = dict(**origin, **record)
        case["assessment"] = assess(world, timeline, case, targets)
        cases.append(case)
    return dict(role=prior["role"], cases=cases, summary=_summary(timeline, cases))


def _crosscheck(timeline, origin, case):
    """Audit against the original second and packet streams, not just equal totals."""
    if any(case[k] != value for k, value in origin.items()):
        raise ValueError("Different contact")
    rows = timeline["rows"]
    s = origin["at"]
    a = case["actual"]
    end, why = _boundary(rows, s)
    if (a["end"], a["cutoff"]) != (end, why):
        raise ValueError("Different observation limit")
    interval = [] if origin["together"] else rows[s + 1 - START : end - START]
    first = next((r for r in interval if r["work"]), None)
    hit = first and first["at"]
    work = first["work"] if first else []
    if hit != a["hit"]:
        raise ValueError("Different first hit")
    expected = interval if hit is None else interval[: hit - s]
    before = expected if hit is None else expected[:-1]
    if dict(Counter(r["primary"] for r in before)) != a["budget"]:
        raise ValueError("Different time allocation")
    for source, p, trace in zip(expected, case["pauses"], a["trace"], strict=True):
        v = p["view"]
        if (
            v["at"] != source["at"]
            or v["since"] != source["at"] - s - 1
            or trace["activity"] != source["primary"]
            or trace["actions"] != sorted(source["actions"])
            or any(trace[k] != source[k] for k in ("at", "local", "death", "work", "step"))
        ):
            raise ValueError("Different action clock")
    if a["money"] != _money(timeline["ledger"], s, end, why, hit, work):
        raise ValueError("Different receipts")


def reconcile(pace, result):
    """Refuse to package clocks belonging to different observers or episodes."""
    for report in (pace, result):
        if (report["start"], report["stop"], len(report["teams"])) != (START, STOP, 2):
            raise ValueError("Different observation window")
    for original, new in zip(pace["teams"], result["teams"], strict=True):
        t = original["timeline"]
        cases = new["cases"]
        if original["role"] != new["role"] or (t is None) != (new["summary"] is None):
            raise ValueError("Different observer")
        if t is None:
            if cases:
                raise ValueError("Unqualified observer")
            continue
        for origin, case in zip(starts(t), cases, strict=True):
            _crosscheck(t, origin, case)
        if _summary(t, cases) != new["summary"]:
            raise ValueError("Different summary")


def with_pace(history, frames, events, *, require_defense=None):
    """Rebuild the entire chain once. Prior output alone lacks the observations we need."""
    pace = carry_pace.review(history, frames, events, require_defense=require_defense)
    obs = Observations(frames, events)
    roles, names = identify(history, frames, obs.roster)
    teams = []
    for role, name, source in zip(roles, names, pace["teams"], strict=True):
        if role != source["role"]:
            raise ValueError("Role changed")
        world = observer(obs, frames, events, name) if name is not None else None
        teams.append(_side(world, source))
    result = dict(version=1, start=START, stop=STOP, teams=teams)
    reconcile(pace, result)
    return pace, result


def review(history, frames, events):
    return with_pace(history, frames, events)[1]
