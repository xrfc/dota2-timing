"""One fixed Q17 ledger under the parent authority, independent of output folders.

The workflow holds the parent study lock across all mutations. A fit attempt is
committed before calling the learner. A crash in an unfinished step fails that
step closed. Completed or failed receipts are immutable and verified on reuse.
"""

from pathlib import Path

from dota_items.contracts.review_q17 import PROTOCOL_SHA256, fit_slots
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.review_study_artifacts import reference, verified_reference
from dota_items.data.review_study_registry import atomic, load


class FitLedger:
    def __init__(self, path, output, identity):
        self.path, self.output = Path(path), Path(output)
        self.identity = protocol_digest(identity)
        header = {"schema": "review-q17-ledger/1", "identity": self.identity, "output": str(output)}
        if self.path.exists():
            self.data = load(self.path)
            if self.data["header"] != header:
                raise ValueError("Q17 parent, sources, environment or destination differ")
            self._verify_inputs()
        else:
            self.output.mkdir()  # existing output with missing ledger cannot reset a run
            atomic(self.output / "inputs.json", identity, immutable=True)
            self.data = {"header": header, "steps": {}}
            atomic(self.path, self.data, immutable=True)

    def _verify_inputs(self):
        verified_reference({"path": "inputs.json", "sha256": self.identity}, self.output)

    def _save(self):
        atomic(self.path, self.data)

    @staticmethod
    def key(spec, fold):
        return f"{spec.task_name}-{'final' if fold is None else fold}"

    def begin(self, spec, fold):
        key = self.key(spec, fold)
        if key in self.data["steps"]:
            step = self.data["steps"][key]
            if "receipt" in step:
                receipt = load(verified_reference(step["receipt"], self.output))
                if (
                    receipt["identity"],
                    receipt["task"],
                    receipt["candidate"],
                    receipt["outer_fold"],
                    receipt["attempts"],
                ) != (self.identity, spec.task_name, spec.name, fold, step["attempts"]):
                    raise ValueError("Completed Q17 step binding differs")
                for digest in receipt.get("backend_sha256", {}).values():
                    verified_reference(
                        {"path": f"{key}-{digest}.bin", "sha256": digest}, self.output
                    )
                if "artifact" in receipt:
                    artifact = receipt["artifact"]
                    bundle = self.output / (spec.task_name + "-model")
                    for filename, digest in [
                        ("manifest.json", artifact["manifest_sha256"]),
                        ("model.json", artifact["payload_sha256"]),
                        ("protocol.json", PROTOCOL_SHA256),
                        *(
                            (f"backend-{d}.bin", d)
                            for d in receipt.get("backend_sha256", {}).values()
                        ),
                    ]:
                        verified_reference(
                            {"path": str(bundle / filename), "sha256": digest}, self.output
                        )
                return receipt
            # The process may have died immediately after reserving or calling a fit.
            return self.finish(
                spec, fold, {"status": "failed", "error": "interrupted_step_no_retry"}
            )
        self.data["steps"][key] = {"attempts": []}
        self._save()
        return None

    def reserve(self, spec, fold, role, seed):
        step = self.data["steps"][self.key(spec, fold)]
        if (
            (role, seed) not in fit_slots(spec, fold)
            or "receipt" in step
            or [role, seed] in step["attempts"]
        ):
            raise ValueError("Unregistered, closed or already consumed Q17 fit slot")
        step["attempts"].append([role, seed])
        self._save()

    def finish(self, spec, fold, result):
        key = self.key(spec, fold)
        step = self.data["steps"][key]
        if "receipt" in step:
            raise ValueError("Q17 step has already finished")
        value = {
            **result,
            "identity": self.identity,
            "candidate": spec.name,
            "task": spec.task_name,
            "outer_fold": fold,
            "attempts": step["attempts"],
        }
        path = self.output / (
            key
            + ("-interrupted" if result.get("error") == "interrupted_step_no_retry" else "")
            + ".json"
        )
        atomic(path, value, immutable=True)
        step["receipt"] = reference(path)
        self._save()
        return value
