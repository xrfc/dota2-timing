"""Reconcile the anonymous timelines, including the contacts that did not make the list."""

from collections import Counter, defaultdict

from dota_items.sources.carry_journey_replay import HISTORY, ROLE_AT, START, STOP

from .carry_journey_proof import CONTACT_AGE
from .carry_macro import PERIOD
from .carry_pace_activity import WALK, activity, budget
from .carry_pace_clock import CLOCKS, balance, close_proof, partitions, proven, totals
from .carry_recovery import reconcile
from .carry_recovery_choice import compare
from .transition_receipts import RESOURCES


def _require(ok, label):
    if not ok:
        raise ValueError(f"Inconsistent anonymous {label}")


def _ledger(rows, ledger):
    payments = ledger["payments"]
    states = balance(ledger)
    previous, order, index = START - 1, 0, 0
    for batch in ledger["batches"]:
        at = batch["at"]
        order = order + 1 if previous == at else 1
        _require(
            type(at) is int and START <= at < STOP and previous <= at and batch["batch"] == order,
            "batch clock",
        )
        previous = at
        ids = batch["ids"]
        _require(ids and ids == list(range(index, index + len(ids))), "batch members")
        group = payments[index : index + len(ids)]
        _require(len(group) == len(ids), "receipt count")
        for i, p in zip(ids, group, strict=True):
            _require(
                p["id"] == i
                and (p["paid"], p["batch"]) == (at, order)
                and p["kind"] in (*RESOURCES, "other")
                and type(p["gold"]) is int
                and p["gold"] > 0,
                "payment",
            )
            _require((p["damage"] is not None) == proven(p), "damage evidence")
            if proven(p):
                hit = p["damage"]
                _require(
                    START <= hit <= p["contact"] <= at <= hit + CONTACT_AGE
                    and states[at] == "balanced"
                    and p["kind"] in rows[hit - START]["work"]
                    and p["kind"] in rows[p["contact"] - START]["near"]
                    and not any(r["cut"] for r in rows[hit + 1 - START : at + 1 - START]),
                    "payment link",
                )
        index += len(group)
        farm = [p for p in group if p["kind"] in RESOURCES]
        _require(
            batch["gold"] == totals(group)
            and batch["farm"] == sum(p["gold"] for p in farm)
            and batch["linked"] == sum(p["gold"] for p in farm if proven(p))
            and batch["secure"] == (bool(farm) and all(map(proven, farm))),
            "batch totals",
        )
    _require(index == len(payments) and ledger["gold"] == totals(payments), "wallet")
    for window, start in zip(ledger["windows"], range(START, STOP - 1, PERIOD), strict=True):
        end = min(STOP - 1, start + PERIOD)
        _require((window["start"], window["end"]) == (start, end), "account clock")
        summed = totals(p for p in payments if start <= p["paid"] < end)
        for kind in RESOURCES:
            entry = window[kind]
            _require(
                summed.get(kind, 0) == entry["packets"]
                and (
                    entry["status"] not in ("matched", "zero_no_positive_packet")
                    or entry["packets"] == entry["delta"]
                ),
                "account totals",
            )
    return states


def _timeline(t):
    rows, ledger = t["rows"], t["ledger"]
    _require([r["at"] for r in rows] == list(range(START, STOP)), "sample clock")
    states = _ledger(rows, ledger)
    for r in rows:
        work = [k for k in RESOURCES if k in r["near"] and r["actions"].get(k)]
        _require(
            work == r["work"] and r["balance"] == states[r["at"]] and activity(r) == r["primary"],
            "activity",
        )
        stages = set()
        for p in r["pauses"]:
            _require(START <= p["origin"] <= r["at"] and p["stage"] not in stages, "decision clock")
            stages.add(p["stage"])
    for clock in CLOCKS:
        spans = t["clocks"][clock]["spans"]
        for s, decomp in zip(spans, partitions(ledger, clock), strict=True):
            _require(
                all(s[k] == v for k, v in decomp.items())
                and s["budget"] == budget(rows[s["start"] - START : s["end"] - START])
                and s["closing"] == close_proof(ledger, s),
                "interval",
            )
    _require(
        t["total"]["budget"] == budget(rows)
        and t["total"]["gold"] == ledger["gold"]
        and t["total"]["farm"] == sum(b["farm"] for b in ledger["batches"]),
        "window totals",
    )


def _contact(case, rows):
    """Inspect all pauses, even where no return, participation or credit was established."""
    a, q = case["actual"], case["assessment"]
    steps = a["trace"]
    reasons = q["reasons"]
    _require(
        len(reasons) == len(steps) - int(a["hit"] is not None)
        and q["counts"] == dict(Counter(reasons))
        and q["scales"][str(WALK)] == q["tail"]
        and 0 <= q["tail"] <= len(reasons),
        "recovery assessment",
    )
    flags = defaultdict(list)
    for p, step in zip(case["pauses"], steps, strict=True):
        v = p["view"]
        at = v["at"]
        original = rows[at - START]
        scene = original["view"]
        _require(
            p["choice"] == compare(v)
            and v["fog"] == scene["fog"]
            and v["enemy"] == scene["foes"]
            and v["defending"] == scene["defend"]
            and step["advice"]
            == [dict(stage=d["stage"], call=d["call"]) for d in original["pauses"]],
            "frozen comparison",
        )
        if v["ally"]["pressure"]:
            flags["pressure"].append(at)
        if v["fog"] or v["ally"]["lost"]:
            flags["vision"].append(at)
        for k, field in (("creep", "line"), ("neutral", "wild")):
            opt, reach = v["options"][k], step["reach"][k]
            _require(
                (opt["near"] if opt else 0) == scene[field] and bool(opt) == bool(reach),
                "nearby resources",
            )
            if not opt:
                continue
            _require(
                at <= reach["through"] <= steps[-1]["at"]
                and (reach["touch"] is None or at <= reach["touch"] <= reach["through"]),
                "tracking clock",
            )
            if opt["near"] > 1 or opt["tied"]:
                flags["multiple"].append(at)
            if reach["through"] < steps[-1]["at"]:
                flags["lost"].append(at)
    start = q["review_from"]
    _require((start is not None) == (q["status"] == "review"), "recovery status")
    if start is not None:
        _require(
            case["involvement"] == "acted"
            and a["stop"] == "hit"
            and q["tail"] > 0
            and start == a["hit"] - q["tail"]
            and all(x == "possible" for x in reasons[-q["tail"] :]),
            "recovery opportunity",
        )
        for p, step in zip(case["pauses"][-q["tail"] - 1 :], steps[-q["tail"] - 1 :], strict=True):
            k = q["kind"]
            opt = p["view"]["options"][k]
            _require(
                p["choice"]["call"] == k
                and opt
                and opt["near"] == 1
                and opt["close"]
                and step["reach"][k]["through"] == a["hit"]
                and not p["view"]["ally"]["pressure"],
                "unbroken return",
            )
    return dict(
        at=case["at"],
        bout=case["bout"],
        involvement=case["involvement"],
        status=q["status"],
        hit=a["hit"],
        start=start,
        flags={k: sorted(set(ts)) for k, ts in flags.items()},
    )


def audit(pace, recovery):
    """Use the existing proof of first hit, timing, packet membership and observer identity."""
    _require(
        all(
            type(source["version"]) is int and source["version"] == 1 for source in (pace, recovery)
        ),
        "projection version",
    )
    # Check shape before the legacy contact reader indexes into the original clock.
    for team in pace["teams"]:
        if team["timeline"] is not None:
            _timeline(team["timeline"])
    reconcile(pace, recovery)
    result = []
    for a, b in zip(pace["teams"], recovery["teams"], strict=True):
        role, timeline = a["role"], a["timeline"]
        _require(
            (role["status"] == "qualified") == (timeline is not None)
            and role["available_at"] == ROLE_AT,
            "observer eligibility",
        )
        if timeline is None:
            result.append([])
            continue
        _require(
            role["uncertain"] == 0
            and role["candidates"] == 2
            and role["gap"] >= 25
            and 0 < role["lane_seconds"] <= role["alive_seconds"] <= START - HISTORY + 1,
            "position one proof",
        )
        result.append([_contact(c, timeline["rows"]) for c in b["cases"]])
    return result
