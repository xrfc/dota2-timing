"""A manifest is a public identity. A command label must never become a shell input."""

import importlib.util
import json
from configparser import ConfigParser
from fnmatch import fnmatchcase
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "delivery", ROOT / "scripts/verify_decision_delivery.py"
)
delivery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(delivery)


def raw(edition):
    return (ROOT / "docs/acceptance" / delivery.EDITIONS[edition][0] / "manifest.json").read_bytes()


@pytest.mark.parametrize("edition", sorted(delivery.EDITIONS))
def test_manifests_bind_original_inputs_fixed_outputs_and_the_same_eleven_commands(edition):
    reference = delivery.manifest(raw("002"), "002")
    body = delivery.manifest(raw(edition), edition)
    assert len(body["sources"]) >= 142
    if edition == "007":
        assert len(body["sources"]) == 164
        assert body["coaching_preregistration"] == "9376d792e6c36b18029078bb53e457f4394c0b97"
        assert delivery.commands_for(edition) == (
            *delivery.COMMANDS,
            "coaching-audit",
            "coaching-audit --details",
        )
        assert len(body["commands"]) == 13
        for group, filename in (
            ("inputs", "decision-coaching-plan-001.json"),
            ("outputs", "decision-coaching-001.json"),
        ):
            path = "docs/acceptance/" + filename
            digest = body[group].pop(path)
            assert digest == delivery.digest(delivery.local(ROOT, path))
            if group == "outputs":
                assert digest == body["commands"][delivery.LABEL + "coaching-audit"]
        for command in delivery.COACHING:
            assert len(body["commands"].pop(delivery.LABEL + command)) == 64
    else:
        assert delivery.commands_for(edition) == delivery.COMMANDS
    assert len(body["commands"]) == len(delivery.COMMANDS) == 11
    assert body["commands"] == reference["commands"]
    assert body["preregistration"] == reference["preregistration"]
    for group, count in (("inputs", 3), ("outputs", 7)):
        assert len(body[group]) == count and body[group] == reference[group]
        for name, expected in body[group].items():
            assert delivery.digest(delivery.local(ROOT, name)) == expected
            if group == "outputs":
                assert expected in body["commands"].values()


@pytest.mark.parametrize("edition", ["002", "007"])
@pytest.mark.parametrize(
    "change", ["purpose", "command", "path", "fewer", "edit", "revision", "line"]
)
def test_fail_before_resolving_any_unregistered_path_or_running_a_command(change, edition):
    content = raw(edition)
    body = json.loads(content)
    error = "scope"
    if change == "purpose":
        body["purpose"] = "other"
    elif change == "command":
        body["commands"]["echo injected"] = body["commands"].popitem()[1]
    elif change == "path":
        body["sources"]["../unregistered"] = body["sources"].popitem()[1]
    elif change == "fewer":
        body["inputs"].popitem()
    elif change == "revision":
        body["code"] = "not-a-revision"
        error = "changed bytes"
    elif change == "edit":
        body["outputs"][next(iter(body["outputs"]))] = "0" * 64
        error = "changed bytes"
    else:
        error = "platform line endings"
    data = content.replace(b"\n", b"\r\n") if change == "line" else json.dumps(body).encode()
    with pytest.raises(delivery.Mismatch, match=error):
        delivery.manifest(data, edition)


def test_missing_and_changed_files_are_reported_without_executing_the_copy(tmp_path, monkeypatch):
    path = tmp_path / "docs/acceptance" / delivery.EDITIONS["002"][0] / "manifest.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(raw("002"))
    script = tmp_path / "scripts/review_casebook.py"
    script.parent.mkdir()
    script.write_text("changed", encoding="utf-8")
    monkeypatch.setattr(delivery, "run", lambda *_: pytest.fail("unverified copy executed"))
    with pytest.raises(delivery.Mismatch) as exc:
        delivery.verify("002", False, tmp_path)
    assert "changed bytes: scripts/review_casebook.py" in str(exc.value)
    assert "missing file: src/dota_items/__init__.py" in str(exc.value)


def test_indirect_sources_cannot_substitute_for_public_files(tmp_path):
    other = tmp_path / "copy"
    other.write_text("safe", encoding="utf-8")
    (tmp_path / "link").symlink_to(other)
    with pytest.raises(delivery.Mismatch, match="indirect path"):
        delivery.local(tmp_path, "link")


def test_commands_only_see_copied_public_files_and_run_without_site_packages(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", str(ROOT))
    monkeypatch.setenv("PYTHONOPTIMIZE", "1")
    monkeypatch.setenv("EXTRA_ENV_VAR", "do not copy")
    (tmp_path / "probe.py").write_text(
        "import os,sys\n"
        "assert sys.flags.no_site and sys.dont_write_bytecode and __debug__\n"
        "assert os.environ['PYTHONPATH']=='src' and 'EXTRA_ENV_VAR' not in os.environ\n"
        "assert set(os.listdir('.'))=={'probe.py'}\n"
        "print('ok')\n",
        encoding="utf-8",
    )
    assert delivery.run(tmp_path, "probe.py").strip() == b"ok"


def _fake_run(copy, *args):
    # Include an unregistered file in the verified directory to check the export boundary.
    (copy / "do-not-bundle.local").write_bytes(b"unused")
    return b""


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    # Keep the real path and command allowlists. Use independent test blobs so
    # later releases can edit their working copy without invalidating this test.
    folder, _, scope = delivery.EDITIONS["007"]
    body = json.loads(raw("007"))
    for group in delivery.FILES:
        body[group] = {name: delivery.digest(name.encode()) for name in body[group]}
    body["commands"] = dict.fromkeys(body["commands"], delivery.digest(b""))
    data = json.dumps(body).encode()
    manifest = tmp_path / "docs/acceptance" / folder / "manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_bytes(data)
    monkeypatch.setitem(delivery.EDITIONS, "007", (folder, delivery.digest(data), scope))
    monkeypatch.setattr(delivery, "recorded", lambda root, revision, name: name.encode())
    monkeypatch.setattr(delivery, "run", _fake_run)
    return data


def test_bundle_is_deterministic_has_an_exact_file_set_and_will_not_overwrite(tmp_path, snapshot):
    a, b = tmp_path / "first.zip", tmp_path / "second.zip"
    for path in (a, b):
        delivery.verify("007", True, root=tmp_path, bundle=path)
    assert a.read_bytes() == b.read_bytes()
    with pytest.raises(FileExistsError):
        delivery.verify("007", True, root=tmp_path, bundle=b)
    assert a.read_bytes() == b.read_bytes()
    with ZipFile(a) as archive:
        body = delivery.manifest(snapshot, "007")
        folder = "docs/acceptance/" + delivery.EDITIONS["007"][0] + "/"
        expected = {
            "START.txt",
            "pytest.ini",
            folder + "manifest.json",
            "scripts/verify_decision_delivery.py",
        }
        for group in delivery.FILES:
            for name, digest in body[group].items():
                expected.add(name)
                assert delivery.digest(archive.read(name)) == digest
        assert archive.namelist() == sorted(expected)
        assert archive.read(folder + "manifest.json") == snapshot
        assert archive.read("START.txt") == archive.read(folder + "START.txt")
        assert all(n.date_time == (1980, 1, 1, 0, 0, 0) for n in archive.infolist())
        config = ConfigParser()
        config.read_string(archive.read("pytest.ini").decode("utf-8"))
        tests = {
            Path(n).name for n in expected if n.startswith("tests/test_") and n.endswith(".py")
        }
        suite = config["pytest"]
        assert suite["testpaths"] == "tests" and suite["pythonpath"] == "src"
        patterns = suite["python_files"].split()
        chosen = {n for n in tests if any(fnmatchcase(n, p) for p in patterns)}
        assert {
            "test_decision_match_coaching.py",
            "test_decision_cdp.py",
            "test_decision_public_delivery.py",
        } <= chosen
        assert tests - chosen == {
            "test_decision_center_service.py",
            "test_decision_inventory.py",
            "test_decision_pilot.py",
            "test_decision_pilot_boundary.py",
            "test_transition_coverage.py",
            "test_transition_player.py",
            "test_transition_resources.py",
            "test_transition_resources_public.py",
        }


def test_no_bundle_on_failure_or_postcheck_change(tmp_path, snapshot, monkeypatch):
    target = tmp_path / "unchecked.zip"
    monkeypatch.setattr(delivery, "run", lambda *_: b"unexpected command output")
    with pytest.raises(delivery.Mismatch, match="center-audit"):
        delivery.verify("007", True, root=tmp_path, bundle=target)
    assert not target.exists()

    def tamper(copy, *args):
        if args[0].startswith("tests/"):
            (copy / "scripts/review_casebook.py").write_bytes(b"unexpected change")
        return b""

    monkeypatch.setattr(delivery, "run", tamper)
    with pytest.raises(delivery.Mismatch, match="changed bytes: scripts/review_casebook"):
        delivery.verify("007", True, root=tmp_path, bundle=target)
    assert not target.exists()


@pytest.mark.parametrize(("edition", "name"), [("006", "old.zip"), ("007", "artifact.txt")])
def test_rejects_unregistered_exports(edition, name, tmp_path):
    with pytest.raises(delivery.Mismatch, match="--bundle"):
        delivery.verify(edition, False, bundle=tmp_path / name)
    assert not list(tmp_path.iterdir())
