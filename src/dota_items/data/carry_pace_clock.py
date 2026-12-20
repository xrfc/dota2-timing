"""One chronological book, two receipt clocks. No resource filtering before reconciliation."""

from collections import Counter
from itertools import groupby

from dota_items.sources.carry_response_replay import START, STOP

from .carry_exit_farm import accounts
from .transition_receipts import RESOURCES

CLOCKS = ("farm", "all")


def proven(p):
    """A class-level link, never an assertion that this particular hit killed the unit."""
    return (
        p["kind"] in RESOURCES
        and p["status"] == "linked"
        and p["contact"] is not None
        and p["damage"] is not None
    )


def totals(payments):
    amounts = Counter()
    for p in payments:
        amounts[p["kind"]] += p["gold"]
    return dict(amounts)


def book(track, events):
    """Preserve all positive receipts, including ties and other reasons on the same tick."""
    result = accounts(track, events)
    rows = result["payments"]
    batches = []
    for (t, seq), group in groupby(rows, key=lambda p: (p["paid"], p["batch"])):
        items = list(group)
        farm = [p for p in items if p["kind"] in RESOURCES]
        if not START <= t < STOP or (batches and t < batches[-1]["at"]):
            raise ValueError("Unordered receipt")
        expected = batches[-1]["batch"] + 1 if batches and batches[-1]["at"] == t else 1
        if seq != expected:
            raise ValueError("Lost a reception batch")
        batches.append(
            dict(
                at=t,
                batch=seq,
                ids=[p["id"] for p in items],
                gold=totals(items),
                farm=sum(p["gold"] for p in farm),
                linked=sum(p["gold"] for p in farm if proven(p)),
                secure=bool(farm) and all(proven(p) for p in farm),
            )
        )
    ids = [i for b in batches for i in b["ids"]]
    if ids != list(range(len(rows))):
        raise ValueError("Receipt order or identity changed")
    for p in rows:
        if p["gold"] <= 0 or p["kind"] not in (*RESOURCES, "other"):
            raise ValueError("Expected a positive payment")
        if proven(p) and not (
            START <= p["damage"] <= p["contact"] <= p["paid"] < STOP
            and track.continuous(p["damage"], p["paid"])
        ):
            raise ValueError("Crossed a motion break")
    return dict(**result, batches=batches, gold=totals(rows))


def partitions(ledger, clock):
    """A receipt second closes a leg. Its later batches consume zero whole seconds.

    For consecutive receipts a and b allocate sample labels (a, b]. Thus a batch at
    the window's last second is included even though its balance cannot be checked.
    Packet membership is by reception order, not by integer-second membership.
    """
    if clock not in CLOCKS:
        raise ValueError("Unknown income clock")
    batches = ledger["batches"]
    marks = [i for i, b in enumerate(batches) if clock == "all" or b["farm"]]
    left = None
    start = START
    first = 0
    for right in [*marks, None]:
        end = STOP if right is None else batches[right]["at"] + 1
        after = len(batches) if right is None else right + 1
        if end < start or after < first:
            raise ValueError("Income time travelled backwards")
        yield dict(
            left=left,
            right=right,
            start=start,
            end=end,
            elapsed=end - start,
            received=list(range(first, after)),
        )
        start, first, left = end, after, right


def close_proof(ledger, span):
    """A later receipt alone cannot place the start of a fresh farming action."""
    if span["right"] is None:
        return "open"
    batch = ledger["batches"][span["right"]]
    if not batch["farm"]:
        return "other"
    if not batch["secure"]:
        return "uncertain"
    rows = [ledger["payments"][i] for i in batch["ids"]]
    new = [p["damage"] >= span["start"] for p in rows if proven(p)]
    return "new" if all(new) else "mixed" if any(new) else "prior"


def balance(ledger):
    """Unobserved wallet changes in a quiet gap also invalidate an efficiency claim."""
    states = {}
    for w in ledger["windows"]:
        for t in range(w["start"], w["end"]):
            if t in states:
                raise ValueError("Overlapping accounting windows")
            states[t] = w["status"]
    if list(states) != list(range(START, STOP - 1)):
        raise ValueError("Incomplete accounting")
    states[STOP - 1] = "truncated"
    return states
