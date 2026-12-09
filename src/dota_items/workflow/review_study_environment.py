"""Read-only identity probe for the 7.42a development worker, without opening a replay."""

import hashlib
import inspect
import json
import os
import platform
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

from dota_items.data.review_study_artifacts import REPOSITORY
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.sources.replay_capture_bundle import parser_identity
from dota_items.sources.review_study_decoder import SUPPORTED_BUILD
from dota_items.storage import file_hash
from dota_items.workflow.replay_processing import DEFAULT_COMPAT_SHA

PROFILE = REPOSITORY / "configs/replay"
STEAM = Path("knowledge/game-files/snapshots/2026-12-01/sources/steam.inf")
STEAM_SHA256 = "0dd6eaabf93656bf06a4c9e807726318bedb4e079f789b96ee79d0f5377c8798"


def _target_build(raw):
    # Require both registered fields, exactly once, from the same verified bytes.
    fields = [line.split("=", 1) for line in raw.decode().splitlines() if "=" in line]
    for key in ("ClientVersion", "ServerVersion"):
        values = [value for name, value in fields if name == key]
        if values != [str(SUPPORTED_BUILD)]:
            raise ValueError(
                f"Unsupported steam.inf {key}: {values!r} (expected {SUPPORTED_BUILD})"
            )
    return SUPPORTED_BUILD


def _dependencies():
    result = {}
    for pin in (PROFILE / "6999-requirements.txt").read_text().splitlines():
        name, expected = pin.split("==")
        actual = version(name)
        if actual != expected:
            raise ValueError(f"Dependency {name}=={expected} required, found {actual}")
        result[name] = actual
    return result


def _resources(package):
    if not package.is_dir() or package.is_symlink():
        raise ValueError(f"Missing or redirected fixed Gem package: {package}")
    expected = parse_source_json(read_source_bytes(PROFILE / "compat-v1-resources.json"))
    actual = set()
    for path in package.rglob("*"):
        rel = path.relative_to(package)
        if path.is_symlink():
            raise ValueError(f"Symlink in compatibility package: {rel}")
        if path.is_file() and path.suffix != ".py" and "__pycache__" not in rel.parts:
            actual.add(rel.as_posix())
    if actual != expected.keys():
        raise ValueError(
            f"Compatibility resource inventory differs: {sorted(actual ^ expected.keys())}"
        )
    for name, sha in expected.items():
        if file_hash(package / name) != sha:
            raise ValueError(f"Compatibility resource SHA-256 mismatch: {name}")
    return len(actual)


def _callbacks(parser):
    # Check the base before the subclass masks its two overridden private handlers.
    required = (
        "_on_server_info",
        "_on_send_tables",
        "_on_packet_end",
        "on_tick_start",
        "on_combat_log_entry",
        "parse",
    )
    for name in required:
        method = getattr(parser, name, None)
        try:
            arguments = () if name == "parse" else (object(),)
            inspect.signature(method).bind(*arguments)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Incompatible Gem callback ReplayParser.{name}: {exc}") from exc
    if getattr(parser, "_pending_server_info", False) is not None:
        raise ValueError("Missing or changed Gem initial state: ReplayParser._pending_server_info")
    return required


def inspect_environment(compat):
    compat = Path(compat).resolve(strict=True)
    steam = read_source_bytes(REPOSITORY / STEAM)
    if hashlib.sha256(steam).hexdigest() != STEAM_SHA256:
        raise ValueError(f"Registered build source SHA-256 mismatch: {STEAM}")
    build = _target_build(steam)
    dependencies = _dependencies()
    resources = _resources(compat / "gem")
    identity = parser_identity(compat, DEFAULT_COMPAT_SHA)
    from gem.parser import ReplayParser

    return {
        "parser": identity,
        "verified_resources": resources,
        "python": platform.python_version(),
        "dependencies": dependencies,
        "callbacks": _callbacks(ReplayParser(b"")),
        "target_build": build,
        "target_build_source": {"path": STEAM.as_posix(), "sha256": STEAM_SHA256},
        "observed_replay_build": None,
    }


def preflight(compat):
    """Use the worker's interpreter, working directory and package search order."""
    compat = Path(compat).resolve()
    if not (compat / "manifest.json").is_file():
        raise ValueError(f"Missing fixed Gem environment: {compat / 'manifest.json'}")
    env = dict(
        os.environ,
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH=os.pathsep.join(map(str, (compat, REPOSITORY / "src"))),
    )
    result = subprocess.run(
        [sys.executable, "-m", "dota_items.workflow.review_study_environment", str(compat)],
        cwd=REPOSITORY,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode:
        raise ValueError(f"Gem preflight failed for {compat}: {result.stderr.strip()}")
    return json.loads(result.stdout)


if __name__ == "__main__":
    try:
        print(json.dumps(inspect_environment(Path(sys.argv[1]))))
    except (ImportError, OSError, ValueError) as error:
        sys.exit(str(error))
