"""Ordered, durable Q18 fit charges and authenticated per-slot receipts."""

import os

from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.review_study_registry import atomic, load


def durable(path, value, *, immutable=False):
    atomic(path, value, immutable=immutable)
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def slot_result(output, index, slot, identity, digest):
    try:
        receipt = load(verified_reference({"path": f"slot-{index}.json", "sha256": digest}, output))
    except ValueError as exc:
        raise ValueError(f"Q18 slot {index}: {exc}") from exc
    if (receipt["identity"], receipt["slot"]) != (identity, slot):
        raise ValueError(f"Q18 receipt binding differs at slot {index}")
    return receipt["result"]


def execute_slots(ledger, output, identity, schedule, dispatch=None, *, save=durable):
    """Caller holds the authority lock. No dispatch means verified, complete replay only."""
    journal = load(ledger)
    steps = journal["steps"]
    if journal["identity"] != identity or [s["slot"] for s in steps] != schedule[: len(steps)]:
        raise ValueError("Q18 identity or charged slots differ")
    if len(schedule) != 20 or len({(s["outer"], s["role"], s["seed"]) for s in schedule}) != 20:
        raise ValueError("Q18 requires exactly twenty distinct registered slots")
    results = []
    for index, slot in enumerate(schedule):
        filename = f"slot-{index}.json"
        if index < len(steps):
            digest = steps[index].get("receipt_sha256")
            if digest is None:
                raise ValueError(f"Interrupted charged slot {index}; no retry")
        else:
            if dispatch is None:
                raise ValueError(f"Q18 slot {index} has no charge to replay")
            if (output / filename).exists():
                raise ValueError(f"Unlinked receipt for Q18 slot {index}")
            steps.append({"slot": slot})
            save(ledger, journal)
            previous = results[-3:] if slot["role"] == "calibration" else []
            result = dispatch(slot, previous)
            receipt = {"identity": identity, "slot": slot, "result": result}
            save(output / filename, receipt, immutable=True)
            digest = protocol_digest(receipt)
            steps[index]["receipt_sha256"] = digest
            save(ledger, journal)
        results.append(slot_result(output, index, slot, identity, digest))
    return results
