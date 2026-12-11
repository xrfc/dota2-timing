"""Record replay decoder identity and the source files used by flight measurements."""

from importlib import import_module
from pathlib import Path

from dota_items.storage import file_hash
from dota_items.workflow.replay_collection import DEFAULT_COMPAT
from dota_items.workflow.review_study_environment import inspect_environment


def producer(script, proxy=False):
    environment = inspect_environment(DEFAULT_COMPAT)
    modules = [
        "sources.projectile_flights",
        "sources.gem_camp_evidence",
        "sources.gem_capture_v3",
        "sources.gem_replay",
        "sources.gem_capture",
        "sources.review_study_clock",
        "sources.replay_capture_bundle",
        "storage",
        "workflow.projectile_producer",
        "workflow.review_study_environment",
    ]
    if proxy:
        modules.append("sources.projectile_damage_proxy")
    sources = {
        name: file_hash(Path(import_module("dota_items." + name).__file__)) for name in modules
    }
    sources[Path(script).name] = file_hash(Path(script))
    return {
        "parser": environment["parser"],
        "python": environment["python"],
        "dependencies": environment["dependencies"],
        "verified_resources": environment["verified_resources"],
        "sources_sha256": sources,
        "position_basis": "pre-delta entity XY in launch packet; horizontal centre distance",
        "time_basis": "message reception to message reception in unpaused network ticks",
    }
