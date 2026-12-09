"""Reconcile already charged Q17 steps without starting the development schedule."""

from pathlib import Path

from dota_items.contracts.review_q17 import fit_slots
from dota_items.contracts.review_study_versions import candidate_spec
from dota_items.data.review_q17_ledger import FitLedger
from dota_items.data.review_study_registry import AUTHORIZATION_ANCHOR, study_lock
from dota_items.workflow.review_q17_inputs import OUTPUT, ROOT, development_inputs


def recover_q17(root):
    """Use the original authority, locks, input preflight and immutable receipt reader."""
    root = Path(root).resolve(strict=True)
    if root != ROOT or not (root / "modeling").is_dir():
        raise ValueError("Q17 recovery requires its original development study")
    with study_lock(root / "modeling"), study_lock(root):
        path = AUTHORIZATION_ANCHOR.with_name("review-q17-20261208-ledger.json")
        if not path.is_file() or not OUTPUT.is_dir():
            raise ValueError("Original Q17 ledger or output is missing; cannot recover fit budget")
        plan, identity, _, _ = development_inputs()
        ledger = FitLedger(path, OUTPUT, identity)
        allowed = {}
        for task, candidate in plan["candidates"].items():
            spec = candidate_spec(candidate, task)
            for fold in (*range(5), None):
                allowed[ledger.key(spec, fold)] = (spec, fold)

        existing = ledger.data["steps"]
        if existing.keys() - allowed.keys():
            raise ValueError("Unknown Q17 step in original ledger")
        for key, step in existing.items():
            slots = fit_slots(*allowed[key])
            attempts = step["attempts"]
            if (
                not isinstance(attempts, list)
                or any(
                    not isinstance(a, list)
                    or len(a) != 2
                    or type(a[0]) is not str
                    or type(a[1]) is not int
                    or tuple(a) not in slots
                    for a in attempts
                )
                or len({tuple(a) for a in attempts}) != len(attempts)
            ):
                raise ValueError("Unrecognized or duplicate Q17 fit charge")
        results = {}
        # Check all committed artifacts before closing any unfinished steps.
        for key in sorted(existing, key=lambda name: "receipt" not in existing[name]):
            # begin() on an EXISTING key verifies the bound receipt, or records a terminal
            # interruption if the process died before linking one. Never iterate absent keys.
            receipt = ledger.begin(*allowed[key])
            results[key] = {"status": receipt["status"], "charged_fits": len(receipt["attempts"])}
        return {
            "run_identity": ledger.identity,
            "steps": results,
            "charged_fits": sum(r["charged_fits"] for r in results.values()),
        }
