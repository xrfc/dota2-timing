"""Run the repository checks using the checkout's virtual environment when available."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


MODEL_TESTS = {
    "test_lane_forecast_metrics.py",
    "test_lane_forecast_models.py",
    "test_lane_forecast_warnings.py",
    "test_review_camp_distance_metrics.py",
    "test_review_sequence_routes.py",
    "test_review_study_candidates.py",
    "test_review_study_inference.py",
    "test_review_study_training.py",
    "test_review_study_modeling.py",
    "test_review_study_modeling_workflow.py",
    "test_lineup_analysis.py",
    "test_lineup_comparison.py",
    "test_wave_ablation_sides.py",
    "test_wave_metric_audit.py",
    "test_wave_retreat_bounds.py",
    "test_model_foundation.py",
    "test_model_foundation_validation.py",
    "test_purchase_baseline.py",
    "test_purchase_diagnostics.py",
    "test_purchase_sensitivity.py",
    "test_modular_maintenance.py",
    "test_whole_log_experiment.py",
    "test_whole_log_regularization.py",
    "test_whole_log_handoff.py",
    "test_whole_log_diagnostics.py",
    "test_experiment_structure.py",
}


# These suites exercise model APIs and data/application adapters together. Keep
# their existing data coverage while also running them in the modeling scope.
DATA_MODEL_TESTS = {
    "test_lane_forecast_study.py",
    "test_b5_experiment_data.py",
    "test_b5_experiment_io.py",
    "test_review_q17.py",
    "test_wave_ablation.py",
    "test_wave_geometry.py",
    "test_review_q18.py",
    "test_review_q18_development.py",
    "test_review_camp_distance_inputs.py",
    "test_diagnose_review_q17.py",
    "test_review_study_artifacts.py",
    "test_review_study_bindings.py",
    "test_review_study_engineering.py",
    "test_review_study_versions.py",
    "test_review_study_versions_io.py",
    "test_review_study_app.py",
    "test_review_study_registry.py",
    "test_review_study_processing.py",
    "test_review_study_recovery.py",
    "test_review_study_conclusions.py",
    "test_review_study_report.py",
    "test_daynight_source.py",
    "test_viewer_lifecycle.py",
    "test_viewer_grid.py",
    "test_viewer_wire.py",
    "test_viewer_motion_inputs.py",
    "test_coach_app.py",
    "test_death_risk_tables.py",
    "test_item_timing.py",
    "test_random_cohort_snapshot.py",
    "test_situational_items.py",
    "test_situational_reference.py",
    "test_situational_triggers.py",
    "test_whole_log_snapshot.py",
}


def module_paths(scope):
    """Explicit ownership for existing suites; unknown suites conservatively join data."""
    all_tests = sorted(path.name for path in (ROOT / "tests").glob("test_*.py"))
    recommendation = {name for name in all_tests if name.startswith("test_recommendation_")}
    model_tests = MODEL_TESTS | {name for name in all_tests if name.startswith("test_model_")}
    shared = {
        "test_architecture.py",
        "test_check_scopes.py",
        "test_docs_links.py",
        "test_task_contracts.py",
        "test_artifact_versions.py",
        "test_action_outcomes_contract.py",
        "test_b5_experiment_contract.py",
        "test_replay_collection_contract.py",
    }
    selected = {
        "modeling": model_tests | DATA_MODEL_TESTS | shared,
        "recommendation": recommendation | shared,
        "data": (set(all_tests) - model_tests - recommendation) | DATA_MODEL_TESTS | shared,
    }[scope]
    source = {
        "modeling": [
            "src/dota_items/modeling",
            "src/dota_items/contracts",
            "src/dota_items/experiments",
        ],
        "data": [
            "src/dota_items/data",
            "src/dota_items/sources",
            "src/dota_items/handoff",
            "src/dota_items/contracts",
            "src/dota_items/workflow",
        ],
        "recommendation": ["src/dota_items/recommendation"],
    }[scope]
    tests = ["tests/" + name for name in sorted(selected)]
    return source, tests


def module_check_paths(scope):
    """Include orchestration scripts in static checks without executing them."""
    source, tests = module_paths(scope)
    return [*source, *tests, "scripts"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scope",
        choices=("all", "engineering", "learning", "data", "modeling", "recommendation"),
        default="all",
    )
    args = parser.parse_args()
    environment = ROOT / ".venv"
    installed = environment / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    python = str(installed) if installed.is_file() else sys.executable
    commands = []
    if args.scope in ("all", "engineering"):
        commands.extend(
            [
                [python, "-m", "ruff", "check", "--output-format", "full", "."],
                [python, "-m", "ruff", "format", "--check", "--diff", "."],
                [python, "-m", "pytest", "-q"],
            ]
        )
    if args.scope in ("data", "modeling", "recommendation"):
        _, tests = module_paths(args.scope)
        paths = module_check_paths(args.scope)
        commands.extend(
            [
                [python, "-m", "ruff", "check", "--output-format", "full", *paths],
                [python, "-m", "ruff", "format", "--check", "--diff", *paths],
                [python, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests],
            ]
        )
    if args.scope in ("all", "learning"):
        commands.append([python, "-m", "unittest", "discover", "-s", "learning/tests", "-q"])
        commands.append(
            [python, "-m", "unittest", "discover", "-s", "knowledge/hero-capabilities", "-q"]
        )
        node = shutil.which("node")
        if node:
            commands.extend(
                [
                    [node, "--check", "learning/assets/learning.js"],
                    [node, "learning/tests/test_labs.cjs"],
                ]
            )
        else:
            print(
                "Node.js unavailable: JavaScript checks skipped; CI runs them with Node 22.",
                flush=True,
            )
    if args.scope in ("all", "engineering", "data"):
        node = shutil.which("node")
        if node:
            # Each UI suite runs in its own Node process, as before.
            scripts = sorted((ROOT / "scripts").glob("*_assets/*.js"))
            scripts += sorted((ROOT / "scripts/acceptance").glob("*.cjs"))
            scripts += sorted((ROOT / "src/dota_items/workflow/review_casebook_ui").glob("*.js"))
            scripts += sorted((ROOT / "tests").glob("casebook*.cjs"))
            scripts += sorted((ROOT / "tests").glob("decision*.cjs"))
            commands.extend([node, "--check", str(path)] for path in scripts)
            commands.extend(
                [node, "--test", str(path)] for path in sorted((ROOT / "tests").glob("test_*.cjs"))
            )
        else:
            print("Node.js unavailable: replay viewer UI logic checks skipped.", flush=True)
    # A moved checkout may retain an editable install pointing to its old path.
    # Test this checkout, including subprocesses, without reinstalling shared deps.
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT / "src"), env.get("PYTHONPATH")]))
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    exit_code = 0
    for command in commands:
        print("Running: " + " ".join(command), flush=True)
        result = subprocess.run(command, cwd=ROOT, env=env, check=False)
        # On POSIX, termination by a signal is reported as a negative number.
        status = result.returncode if result.returncode >= 0 else 128 - result.returncode
        exit_code = max(exit_code, status)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
