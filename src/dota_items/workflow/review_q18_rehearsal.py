"""Exercise the proposed Q18 budget on caller-supplied fixtures and fit substitutes."""

from pathlib import Path

from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.review_q18_ledger import execute_slots
from dota_items.data.review_study_registry import atomic, study_lock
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
        return execute_slots(ledger, output, run_id, schedule, substitute, save=atomic)
