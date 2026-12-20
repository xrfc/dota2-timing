"""Two exhaustive partitions of the same sampled time, plus fixed phase comparisons."""

from collections import Counter
from statistics import median

from dota_items.sources.carry_response_replay import START, STOP

from .carry_pace_activity import budget, sensitivity
from .carry_pace_clock import CLOCKS, balance, close_proof, partitions, proven, totals
from .carry_pace_interruptions import examine, shortlist
from .transition_receipts import RESOURCES

PHASE = 300


def _distribution(spans):
    values = [s["elapsed"] for s in spans]
    return dict(
        count=len(values),
        seconds=sum(values),
        median=median(values) if values else None,
        longest=max(values, default=None),
        zero=values.count(0),
    )


def split_totals(split):
    return {k: sum(budget.values()) for k, budget in split.items()}


def _result(spans):
    pairs = [s for s in spans if s["left"] is not None and s["right"] is not None]
    certain = [s for s in pairs if not s["audit"]["reasons"]]
    tasks = [s for s in certain if s["audit"]["status"] == "task"]
    pressure = [s for s in certain if s["audit"]["status"] == "pressure"]
    occupied = Counter()
    for s in certain:
        occupied.update(split_totals(s["audit"]["split"]))
    jobs = Counter()
    stretches = []
    tail = Counter()
    for s in tasks:
        for block in s["audit"]["blocks"]:
            jobs.update({k: len(v) for k, v in block["jobs"].items()})
    for i, s in enumerate(spans):
        for j, b in enumerate(s["audit"]["blocks"]):
            contact = b["resource"]
            if contact is None or b["pressure_only"]:
                continue
            if len(contact["states"]) != b["resume"] - contact["since"]:
                raise ValueError("Lost a re-entry second")
            tail.update(contact["states"])
            if n := contact["recheck"]:
                stretches.append(dict(index=i, block=j, at=b["resume"] - n, seconds=n))
    return dict(
        all=_distribution(pairs),
        reentry=sorted(stretches, key=lambda p: (-p["seconds"], p["at"])),
        nearby=dict(tail),
        located=_distribution(certain),
        switched=_distribution(tasks),
        pressure=_distribution(pressure),
        parts=dict(occupied),
        jobs=dict(jobs),
        counts=dict(Counter(s["audit"]["status"] for s in pairs)),
        excluded=dict(Counter(k for s in pairs for k in s["audit"]["reasons"])),
        edges=sum(s["elapsed"] for s in spans if s["left"] is None or s["right"] is None),
        **shortlist(spans),
    )


def _clock(tr, rows, ledger, states, clock):
    spans = []
    witnessed = Counter()
    ids = []
    for span in partitions(ledger, clock):
        a, b = span["start"], span["end"]
        part = rows[a - START : b - START]
        span["closing"] = close_proof(ledger, span)
        span["budget"] = budget(part)
        span["audit"] = examine(tr, span, ledger, part, states)
        if len(part) != span["elapsed"] or sum(span["budget"].values()) != len(part):
            raise ValueError("Did not account for a full interval")
        if split := span["audit"]["split"]:
            merged = Counter()
            for b in split.values():
                merged.update(b)
            if merged != span["budget"]:
                raise ValueError("Unreconciled time before and after work")
        for block in span["audit"]["blocks"]:
            if sum(block["during"].values()) != block["until"] or (
                sum(block["recovery"].values()) != block["resume"] - block["last"] - 1
            ):
                raise ValueError("Re-entry did not reconcile")
        witnessed.update(span["budget"])
        ids.extend(span["received"])
        spans.append(span)
    if (
        ids != list(range(len(ledger["batches"])))
        or dict(witnessed) != budget(rows)
        or sum(witnessed.values()) != STOP - START
    ):
        raise ValueError("A payment or a second was counted twice")
    return dict(spans=spans, summary=_result(spans))


def _phase(rows, ledger, states, start, end):
    payments = [r for r in ledger["payments"] if start <= r["paid"] < end]
    batches = [b for b in ledger["batches"] if start <= b["at"] < end and b["farm"]]
    farm = sum(b["farm"] for b in batches)
    period = rows[start - START : end - START]
    return dict(
        start=start,
        end=end,
        budget=budget(period),
        gold=totals(payments),
        batches=len(batches),
        farm=farm,
        linked=sum(p["gold"] for p in payments if proven(p)),
        per_minute=round(60 * farm / (end - start), 1),
        balanced=sum(states[t] == "balanced" for t in range(start, end)),
        located=sum(r["view"] is not None for r in period),
        marks=dict(Counter(k for r in period for k in r["marks"])),
    )


def account(track, rows, ledger):
    if [r["at"] for r in rows] != list(range(START, STOP)):
        raise ValueError("Second missing, repeated, or out of order")
    states = balance(ledger)
    for r in rows:
        r["balance"] = states[r["at"]]
    for p in ledger["payments"]:
        if proven(p) and p["kind"] not in rows[p["damage"] - START]["work"]:
            raise ValueError("Incompatible farm-hit clock")
    periods = [
        _phase(rows, ledger, states, t, min(STOP, t + PHASE)) for t in range(START, STOP, PHASE)
    ]
    total = _phase(rows, ledger, states, START, STOP)
    for key in ("farm", "linked", "located", "batches", "balanced"):
        if sum(p[key] for p in periods) != total[key]:
            raise ValueError("Phase accounting failed")
    if total["farm"] != sum(ledger["gold"].get(k, 0) for k in RESOURCES):
        raise ValueError("Different farm totals")
    return dict(
        total=total,
        periods=periods,
        scales=sensitivity(rows),
        clocks={k: _clock(track, rows, ledger, states, k) for k in CLOCKS},
    )
