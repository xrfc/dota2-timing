"""Cross-layer synthetic integration and the dedicated engineering CLI."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from dota_items.contracts.artifact_versions import REAL_COMPATIBILITY_MATRIX
from dota_items.workflow.review_study_engineering import synthetic_check

ROOT = Path(__file__).resolve().parents[1]


def test_constructed_state_roundtrip_and_presentation_revision(tmp_path):
    output = tmp_path / "check"
    receipt = synthetic_check(output)
    assert all(receipt["checks"].values())
    assert receipt["real_training_runs"] == receipt["real_models_loaded"] == 0
    assert receipt["study_ledgers_opened"] == 0
    assert REAL_COMPATIBILITY_MATRIX == ()
    assert json.loads((output / "receipt.json").read_bytes()) == receipt
    before = {p.relative_to(output): p.read_bytes() for p in output.rglob("*") if p.is_file()}
    with pytest.raises(FileExistsError):
        synthetic_check(output)
    assert before == {
        p.relative_to(output): p.read_bytes() for p in output.rglob("*") if p.is_file()
    }


def test_cli_roundtrip_in_process_without_training_imports(tmp_path):
    code = """
import importlib.abc, runpy, sys
class NoTraining(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith(("scipy.optimize", "sklearn", "joblib")) or (
            fullname.rsplit(".",1)[-1] in (
            "review_study_training", "review_study_models", "review_study_candidates"
            )
        ):
            raise AssertionError("Unexpected training import: " + fullname)
sys.meta_path.insert(0, NoTraining())
sys.argv = ["review_study_engineering.py", "self-check", "--destination", sys.argv[1]]
runpy.run_path("scripts/review_study_engineering.py", run_name="__main__")
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path / "cli")],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        check=True,
    )
    assert all(json.loads(result.stdout)["checks"].values())


def test_cli_has_no_real_training_or_evaluation_command():
    result = subprocess.run(
        [sys.executable, "scripts/review_study_engineering.py", "train"],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2
    assert "invalid choice" in result.stderr
