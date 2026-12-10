"""Exercise the proposed Q18 budget on caller-supplied fixtures and fit substitutes."""

from pathlib import Path

from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.review_study_registry import atomic, load, study_lock
from dota_items.modeling.awareness.review_q18 import proposed_slots


def rehearse_budget(scratch, identity, substitute):
    """Replay verified receipts in order. A charge without its linked result stops the run."""
    scratch = Path(scratch)
    ledger = scratch / "q18-rehearsal-ledger.json"
    output = scratch / "q18-rehearsal-receipts"
    run_id = protocol_digest({"schema": "synthetic-q18/1", "inputs": identity})
    schedule = [
        {"outer": k, "role": role, "seed": seed}
        for k in range(5)
        for role, seed in proposed_slots(k)
    ]
    with study_lock(scratch):
        if not ledger.exists():
            output.mkdir()  # An orphaned receipt directory cannot start a new budget.
            atomic(ledger, {"identity": run_id, "steps": []}, immutable=True)
        journal = load(ledger)
        steps = journal["steps"]
        if journal["identity"] != run_id or [s["slot"] for s in steps] != schedule[: len(steps)]:
            raise ValueError("Q18 rehearsal identity or charged slots differ")

        results = []
        for index, slot in enumerate(schedule):
            filename = f"slot-{index}.json"
            if index < len(steps):
                digest = steps[index].get("receipt_sha256")
                if digest is None:
                    raise ValueError("Interrupted charged slot; no retry")
            else:
                steps.append({"slot": slot})
                atomic(ledger, journal)
                # A calibrator receives exactly this outer fold's three earlier results,
                # including any recovered from verified receipts in a previous invocation.
                inner_results = results[-3:] if slot["role"] == "calibration" else []
                result = substitute(slot, inner_results)
                receipt = {"identity": run_id, "slot": slot, "result": result}
                atomic(output / filename, receipt, immutable=True)
                digest = protocol_digest(receipt)
                steps[index]["receipt_sha256"] = digest
                atomic(ledger, journal)
            receipt = load(verified_reference({"path": filename, "sha256": digest}, output))
            if (receipt["identity"], receipt["slot"]) != (run_id, slot):
                raise ValueError("Rehearsal receipt binding differs")
            results.append(receipt["result"])
        return results
