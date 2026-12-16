"""AD5 checks use installed dependencies, temporary backports and synthetic study authorities."""

import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from test_review_study_processing import registered
from test_review_study_recovery import completed_worker

from dota_items.data import review_study_registry as registry_io
from dota_items.data.review_study_artifacts import reference
from dota_items.workflow import review_study_environment as environment
from dota_items.workflow import review_study_recovery as recovery


@pytest.fixture(scope="module")
def rebuilt(tmp_path_factory):
    path = tmp_path_factory.mktemp("rebuild") / "compat-v1"
    subprocess.run(
        [
            sys.executable,
            str(environment.REPOSITORY / "scripts/build_replay_compat.py"),
            "--output",
            str(path),
        ],
        check=True,
    )
    return path


def test_rebuilt_private_interfaces_with_synthetic_entities(rebuilt):
    # Import the rebuilt package in a fresh interpreter without opening a replay.
    env = dict(
        os.environ,
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONOPTIMIZE="0",
        PYTHONPATH=os.pathsep.join(map(str, (rebuilt, environment.REPOSITORY / "src"))),
    )
    subprocess.run(
        [sys.executable, "-B", Path(__file__).with_name("review_gem_probe.py"), rebuilt],
        check=True,
        env=env,
        timeout=30,
    )


def test_standalone_cli_checks_fresh_package_without_opening_study(rebuilt):
    before = {p.relative_to(rebuilt) for p in rebuilt.rglob("*")}
    command = environment.REPOSITORY / "scripts/review_study_recovery.py"
    result = subprocess.run(
        [sys.executable, str(command), "preflight", "--compat", str(rebuilt)],
        check=True,
        cwd=environment.REPOSITORY,
        capture_output=True,
        text=True,
    )
    receipt = json.loads(result.stdout)
    identity = receipt["parser"]
    assert identity["manifest_sha256"] == environment.DEFAULT_COMPAT_SHA
    assert identity["verified_python_files"] == 190 and receipt["verified_resources"] == 102
    assert Path(identity["parser_path"]) == rebuilt / "gem/parser.py"
    assert Path(identity["module_path"]) == rebuilt / "gem/__init__.py"
    assert receipt["target_build"] == 6999 and receipt["observed_replay_build"] is None
    pins = {f"{name}=={value}" for name, value in receipt["dependencies"].items()}
    project = tomllib.loads((environment.REPOSITORY / "pyproject.toml").read_text())["project"]
    assert pins <= set(project["optional-dependencies"]["replay"])
    assert "_on_packet_end" in receipt["callbacks"]
    assert {p.relative_to(rebuilt) for p in rebuilt.rglob("*")} == before


@pytest.mark.parametrize(
    "damage,reason",
    [
        ("missing", "Missing fixed Gem environment"),
        ("manifest", "manifest SHA-256 mismatch"),
        ("code", "Python source mismatch: parser.py"),
        ("resource", "resource SHA-256 mismatch: data/heroes.json"),
        ("extra_resource", "extra.json"),
        ("dependency", "protobuf==7.36.2 required, found 0.1"),
    ],
)
def test_prepare_failure_keeps_registry_attempt_and_budget(
    root_path, rebuilt, tmp_path, monkeypatch, damage, reason
):
    compat = tmp_path / "compat-v1"
    if damage != "missing":
        shutil.copytree(rebuilt, compat)
        paths = {
            "manifest": "manifest.json",
            "code": "gem/parser.py",
            "resource": "gem/data/heroes.json",
            "extra_resource": "gem/extra.json",
        }
        if damage == "dependency":
            info = compat / "protobuf-0.1.dist-info"
            info.mkdir()
            (info / "METADATA").write_text("Name: protobuf\nVersion: 0.1\n")
        else:
            (compat / paths[damage]).write_text("changed")
    monkeypatch.setattr(recovery, "COMPATIBILITY", compat)
    monkeypatch.setattr(recovery, "_run_worker", lambda *a, **kw: pytest.fail("dispatched"))
    before = (root_path / "registry.json").read_bytes()
    storage = registry_io.storage_bytes(root_path)
    with pytest.raises(ValueError, match=reason):
        recovery.prepare_development(root_path)
    assert (root_path / "registry.json").read_bytes() == before
    assert registry_io.storage_bytes(root_path) == storage
    assert not (root_path / "prepared").exists()


@pytest.fixture
def root_path(tmp_path, monkeypatch):
    monkeypatch.setattr(registry_io, "AUTHORIZATION_ANCHOR", tmp_path / "authority.json")
    root = registered(tmp_path)
    registry = registry_io.read_registry(root)
    registry["snapshot"] = reference(root / "protocol.json")
    next(iter(registry["matches"].values())).update(
        metadata=registry["snapshot"], demo=registry["snapshot"]
    )
    registry_io.reserve(root, registry, "download_attempts")
    return root


def test_verified_rebuild_allows_one_synthetic_development_attempt(root_path, rebuilt, monkeypatch):
    monkeypatch.setattr(recovery, "COMPATIBILITY", rebuilt)
    monkeypatch.setattr(recovery, "_run_worker", completed_worker)
    assert recovery.prepare_development(root_path)["counts"] == {"prepared": 1}
    registry = registry_io.read_registry(root_path)
    assert len(next(iter(registry["matches"].values()))["preparation_history"]) == 1
    assert registry["counters"]["download_attempts"] == 1
    assert registry["evaluation_state"] == "sealed"


def test_installed_gem_cannot_substitute_for_rebuilt_import(rebuilt):
    # This process imported from site-packages. Only the explicit child search path is valid.
    with pytest.raises(ValueError, match="unverified compatibility path"):
        environment.inspect_environment(rebuilt)


@pytest.mark.parametrize(
    "name",
    [
        "_on_server_info",
        "_on_send_tables",
        "_on_packet_end",
        "on_tick_start",
        "on_combat_log_entry",
        "parse",
    ],
)
def test_callback_drift_identifies_the_incompatible_handler(name, monkeypatch):
    from gem.parser import ReplayParser

    parser = ReplayParser(b"")
    monkeypatch.setattr(parser, name, lambda required, extra: None)
    with pytest.raises(ValueError, match=f"ReplayParser.{name}"):
        environment._callbacks(parser)


def test_missing_pending_message_slot_is_rejected():
    from gem.parser import ReplayParser

    parser = ReplayParser(b"")
    del parser._pending_server_info
    with pytest.raises(ValueError, match="_pending_server_info"):
        environment._callbacks(parser)


@pytest.mark.parametrize(
    "raw",
    [
        b"ClientVersion=6999\nServerVersion=7000\n",
        b"ClientVersion=6999\n",
        b"ClientVersion=6999\nClientVersion=7000\nServerVersion=6999\n",
    ],
)
def test_target_requires_both_unambiguous_build_fields(raw):
    with pytest.raises(ValueError, match="steam.inf"):
        environment._target_build(raw)
