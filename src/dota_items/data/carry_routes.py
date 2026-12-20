"""Post-fight rotation review with one decision clock per observer and second."""

from collections import Counter, defaultdict

from dota_items.sources.carry_response_replay import START, STOP

from .carry_exit import review as exit_review
from .carry_exit_actions import FARM_REACH
from .carry_exit_window import HORIZON, QUIET, bouts
from .carry_journey_map import Track
from .carry_journey_role import identify
from .carry_macro_evidence import Observations
from .carry_routes_choice import ROUTES, compare
from .carry_routes_context import Map, freeze
from .carry_routes_trail import cutoff, reveal


def _check(study, start):
    end = study["end"]
    if not (START <= start <= end <= min(start + HORIZON, STOP - 1)):
        raise ValueError("Bad exit interval")
    for field in ("actions", "pauses"):
        if [r["at"] for r in study[field]] != list(range(start, end)):
            raise ValueError("Missing exit second")
    contact = [r["at"] for r in study["actions"] if r["hits"].get("local")]
    groups = bouts(contact, end, study["stop"], QUIET)
    original = [
        {k: r[k] for k in ("first", "last", "quiet", "seconds", "resumed")} for r in study["bouts"]
    ]
    if groups != original:
        raise ValueError("Different quiet clock")


def _points(side):
    index = []
    prompts = defaultdict(list)
    alerts = [case["entry"]["signal"] for case in side["cases"]]
    if sorted(set(alerts)) != alerts or len(alerts) != side["summary"]["signals"]:
        raise ValueError("Alert order changed")
    for case in side["cases"]:
        entry = case["entry"]
        s = case["study"]
        mark = dict(signal=entry["signal"], entry=entry["kind"], bouts=[])
        index.append(mark)
        if s is None:
            if entry["at"] is not None:
                raise ValueError("Lost arrival")
            mark["state"] = "absent"
            continue
        _check(s, entry["at"])
        mark["state"] = "tracked" if s["bouts"] else "no_contact"
        for b in s["bouts"]:
            t = b["quiet"]
            if t is None:
                state = "unfinished"
            elif t == s["end"]:
                state = "boundary"
            elif any(r["jump"] and b["last"] < r["at"] <= t for r in s["actions"]):
                state = "jump"
            else:
                state = "candidate"
            mark["bouts"].append(dict(last=b["last"], at=t, state=state))
            if state == "candidate":
                prompts[t].append((case, b, mark["bouts"][-1]))
    # Preserve overlap in the signal index. A fresh alert owns the new task even
    # when it never results in an arrival, so the old prompt cannot be resumed.
    selected = {}
    for t, group in prompts.items():
        for _, _, mark in group[:-1]:
            mark["state"] = "duplicate"
        case, bout, mark = group[-1]
        if any(case["entry"]["signal"] < a <= t for a in alerts):
            mark["state"] = "alert"
        else:
            mark["state"] = "ready"
            selected[t] = (case, bout)
    return alerts, index, selected


def _case(prompt, alerts, ledger, geometry):
    case, bout = prompt
    s = case["study"]
    at = bout["quiet"]
    end, stop = cutoff(s, at, alerts)
    # A damage packet at t was not known when comparing at t. Retain that last prompt.
    through = end + int(stop == "resumed")
    pauses = [p for p in s["pauses"] if at <= p["at"] < through]
    rows = []
    for p in pauses:
        view = freeze(p, geometry)
        # Only positive packets already received since arrival. A later accounting
        # window may change status, so never consult the reconciliation here.
        view["farm_since"] = case["entry"]["at"]
        view["previous"] = max(
            (
                r["paid"]
                for r in ledger
                if view["farm_since"] <= r["paid"] < p["at"] and r["kind"] in ("creep", "neutral")
            ),
            default=None,
        )
        rows.append(dict(view=view, decision=compare(view)))
    if not rows or rows[0]["view"]["at"] != at:
        raise ValueError("Lost decision point")
    actual = reveal(s, at, end, stop, ledger, rows, geometry)
    return dict(
        at=at,
        signal=case["entry"]["signal"],
        last=bout["last"],
        direct=bout["last_direct"],
        pauses=rows,
        actual=actual,
    )


def _side(side, geometry):
    alerts, index, prompts = _points(side)
    ledger = side["ledger"]
    role = side["role"]["status"]
    if (role == "qualified") != (ledger is not None) or (ledger is None and alerts):
        raise ValueError("Unconfirmed position one")
    rows = [_case(prompts[t], alerts, ledger["payments"], geometry) for t in sorted(prompts)]
    paid = [p["id"] for r in rows for p in r["actual"]["money"]["rows"]]
    if len(paid) != len(set(paid)):
        raise ValueError("Payment counted twice")
    states = Counter(b["state"] for entry in index for b in entry["bouts"])
    pauses = [p for c in rows for p in c["pauses"]]
    summary = dict(
        seconds=len(pauses),
        visible=sum(all(p["view"]["options"].values()) for p in pauses),
        nearby=sum(
            all(r and r["distance"] <= FARM_REACH for r in p["view"]["options"].values())
            for p in pauses
        ),
        unblocked=sum(all(not r["block"] for r in p["decision"]["costs"].values()) for p in pauses),
        comparable=sum(len(p["decision"]["available"]) == len(ROUTES) for p in pauses),
        initial_comparable=sum(
            len(c["pauses"][0]["decision"]["available"]) == len(ROUTES) for c in rows
        ),
        signals=len(index),
        arrived=sum(i["state"] != "absent" for i in index),
        bouts=states,
        points=len(rows),
        calls=Counter(r["pauses"][0]["decision"]["call"] for r in rows),
    )
    return dict(role=role, index=index, summary=summary, cases=rows)


def from_exit(previous, maps=(None, None)):
    """Previous anonymous records suffice for a reduced review. No inferred coordinates."""
    if any(
        previous[k] != v
        for k, v in dict(version=1, start=START, stop=STOP, horizon=HORIZON, quiet=QUIET).items()
    ):
        raise ValueError("Unknown input protocol")
    teams = [_side(side, m) for side, m in zip(previous["teams"], maps, strict=True)]
    if len(teams) != 2:
        raise ValueError("Missing observer")
    return dict(version=1, precise=any(maps), quiet=QUIET, teams=teams)


def with_map(previous, history, frames, events):
    obs = Observations(frames, events)
    roles, names = identify(history, frames, obs.roster)
    if roles != [s["role"] for s in previous["teams"]]:
        raise ValueError("Different observer proof")
    return from_exit(
        previous,
        [None if name is None else Map(Track(obs, frames, events, name), frames) for name in names],
    )


def review(history, frames, events):
    return with_map(exit_review(history, frames, events), history, frames, events)
