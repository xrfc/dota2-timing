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
    if edition == "010":
        assert body["base"] == "d48143b71736a96eddd64801012417a8b3875851"
        assert body["attack_plan"] == "6c333d433ec59495629048b2498690ce6e084e8f"
        assert len(body["sources"]) == 201 and len(body["commands"]) == 22
        assert delivery.commands_for(edition) == (
            *delivery.commands_for("009"),
            "attack-audit",
            "attack-audit --details",
            "attack-audit --html",
        )
        for k in ("plan", "examples"):
            name = f"docs/acceptance/decision-attack-{k}-001.json"
            assert body["inputs"].pop(name) == delivery.digest(delivery.local(ROOT, name))
        path = "docs/acceptance/decision-attack-001.json"
        digest = body["outputs"].pop(path)
        assert digest == delivery.digest(delivery.local(ROOT, path))
        assert digest == body["commands"][delivery.LABEL + "attack-audit"]
        for command in delivery.ATTACK:
            assert len(body["commands"].pop(delivery.LABEL + command)) == 64
        assert body["commands"] == delivery.manifest(raw("009"), "009")["commands"]
    if edition in ("009", "010"):
        if edition == "009":
            assert body["base"] == "a7944c0808ebac7fadd4e26d303ce5d91b5016fc"
            assert len(body["sources"]) == 186
        assert body["wave_plan"] == "d32561770ad5435f8b2df62f226e267a331c98a0"
        assert len(body["commands"]) == 19
        assert delivery.commands_for("009") == (
            *delivery.commands_for("008"),
            "wave-audit",
            "wave-audit --details",
            "wave-audit --html",
        )
        for k in ("plan", "examples"):
            name = f"docs/acceptance/decision-wave-{k}-001.json"
            assert body["inputs"].pop(name) == delivery.digest(delivery.local(ROOT, name))
        path = "docs/acceptance/decision-wave-001.json"
        digest = body["outputs"].pop(path)
        assert digest == delivery.digest(delivery.local(ROOT, path))
        assert digest == body["commands"][delivery.LABEL + "wave-audit"]
        for command in delivery.WAVE:
            assert len(body["commands"].pop(delivery.LABEL + command)) == 64
        assert body["commands"] == delivery.manifest(raw("008"), "008")["commands"]
    if edition in ("008", "009", "010"):
        assert body["transfer_preregistration"] == "90de053cf45bb294815b874f4cd9e295459bc325"
        assert body["transfer_fixtures"] == "b5fbef69b5c8655e27813e674bb0e42bffa56559"
        if edition == "008":
            assert body["base"] == "6983be6d25d7c8c4ec236be5821f42a4251636cc"
            assert len(body["sources"]) == 171
        assert len(body["commands"]) == 16
        assert delivery.commands_for("008") == (
            *delivery.commands_for("007"),
            "transfer-audit",
            "transfer-audit --details",
            "transfer-audit --html",
        )
        for k in ("plan", "observations", "commands", "events", "reference"):
            path = "docs/acceptance/decision-transfer-" + k + "-001.json"
            assert body["inputs"].pop(path) == delivery.digest(delivery.local(ROOT, path))
        path = "docs/acceptance/decision-transfer-001.json"
        assert body["outputs"].pop(path) == delivery.digest(delivery.local(ROOT, path))
        assert body["commands"][delivery.LABEL + "transfer-audit"] == delivery.digest(
            delivery.local(ROOT, path)
        )
        for command in delivery.TRANSFER:
            assert len(body["commands"].pop(delivery.LABEL + command)) == 64
        assert body["commands"] == delivery.manifest(raw("007"), "007")["commands"]
    if edition in ("007", "008", "009", "010"):
        if edition == "007":
            assert len(body["sources"]) == 164
        assert body["coaching_preregistration"] == "9376d792e6c36b18029078bb53e457f4394c0b97"
        assert delivery.commands_for("007") == (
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


@pytest.mark.parametrize("edition", ["002", "007", "008", "009", "010"])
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


def _snapshot(edition, tmp_path, monkeypatch):
    # Keep the real path and command allowlists. Use independent test blobs so
    # later releases can edit their working copy without invalidating this test.
    folder, _, scope = delivery.EDITIONS[edition]
    body = json.loads(raw(edition))
    for group in delivery.FILES:
        body[group] = {name: delivery.digest(name.encode()) for name in body[group]}
    body["commands"] = dict.fromkeys(body["commands"], delivery.digest(b""))
    data = json.dumps(body).encode()
    manifest = tmp_path / "docs/acceptance" / folder / "manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_bytes(data)
    monkeypatch.setitem(delivery.EDITIONS, edition, (folder, delivery.digest(data), scope))
    if edition in delivery.HISTORICAL:
        monkeypatch.setitem(
            delivery.HISTORICAL, edition, ("historic", delivery.digest(delivery.VERIFIER.encode()))
        )
    monkeypatch.setattr(delivery, "recorded", lambda root, revision, name: name.encode())
    monkeypatch.setattr(delivery, "run", _fake_run)
    return data


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    return _snapshot("007", tmp_path, monkeypatch)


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
        assert archive.read(delivery.VERIFIER) == delivery.VERIFIER.encode()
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


@pytest.mark.parametrize(
    ("edition", "changed"),
    [
        (edition, name)
        for edition in ("008", "009", "010")
        for name in ("START.txt", "REPORT.html", "pytest.ini", "WAVES.html", "ATTACKS.html")
        if (edition != "008" or name != "WAVES.html")
        and (edition == "010" or name != "ATTACKS.html")
    ],
)
def test_report_only_after_success_and_the_extracted_aliases_are_checked(
    edition, changed, tmp_path, monkeypatch
):
    data = _snapshot(edition, tmp_path, monkeypatch)
    path = tmp_path / "first.zip"
    delivery.verify(edition, True, root=tmp_path, bundle=path)
    body = delivery.manifest(data, edition)
    with ZipFile(path) as archive:
        all_files = {k for group in delivery.FILES for k in body[group]}
        assert len(all_files) == {"008": 189, "009": 207, "010": 225}[edition]
        aliases = {
            "START.txt",
            "REPORT.html",
            delivery.VERIFIER,
            "pytest.ini",
            "docs/acceptance/" + delivery.EDITIONS[edition][0] + "/manifest.json",
        }
        if edition == "010":
            aliases.add("ATTACKS.html")
            assert (
                delivery.digest(archive.read("ATTACKS.html"))
                == body["commands"][delivery.LABEL + delivery.ATTACKS]
            )
        if edition in ("009", "010"):
            aliases.add("WAVES.html")
            assert (
                delivery.digest(archive.read("WAVES.html"))
                == body["commands"][delivery.LABEL + delivery.WAVES]
            )
        assert set(archive.namelist()) == all_files | aliases
        assert not any("local" in k for k in archive.namelist() if k not in all_files)
        assert (
            delivery.digest(archive.read("REPORT.html"))
            == body["commands"][delivery.LABEL + delivery.REPORT]
        )
        expected_verifier = (
            delivery.VERIFIER.encode()
            if edition in ("008", "009")
            else delivery.local(ROOT, delivery.VERIFIER)
        )
        assert archive.read(delivery.VERIFIER) == expected_verifier
        config = ConfigParser()
        config.read_string(archive.read("pytest.ini").decode("utf-8"))
        patterns = config["pytest"]["python_files"].split()
        assert all(
            any(fnmatchcase(Path(n).name, p) for p in patterns)
            for n in all_files
            if n.startswith("tests/test_") and n.endswith(".py")
        )
        folder = tmp_path / "extracted"
        archive.extractall(folder)
    delivery.verify(edition, False, root=folder, unpacked=True)
    (folder / changed).write_bytes(b"tampered")
    monkeypatch.setattr(delivery, "run", lambda *_: pytest.fail("unverified bundle executed"))
    with pytest.raises(delivery.Mismatch, match=changed):
        delivery.verify(edition, False, root=folder, unpacked=True)


@pytest.mark.parametrize(
    ("edition", "report"),
    [
        ("008", "transfer-audit"),
        ("009", "transfer-audit"),
        ("009", "wave-audit"),
        ("010", "transfer-audit"),
        ("010", "wave-audit"),
        ("010", "attack-audit"),
    ],
)
def test_changed_report_cannot_be_exported(tmp_path, monkeypatch, edition, report):
    _snapshot(edition, tmp_path, monkeypatch)

    def wrong(copy, *args):
        return b"changed" if "--html" in args and report in args else _fake_run(copy, *args)

    monkeypatch.setattr(delivery, "run", wrong)
    path = tmp_path / "rejected.zip"
    with pytest.raises(delivery.Mismatch, match=report + " --html"):
        delivery.verify(edition, True, root=tmp_path, bundle=path)
    assert not path.exists()


@pytest.mark.parametrize("edition", ["007", "008", "009"])
def test_cannot_repackage_a_new_verifier_as_the_historical_one(tmp_path, monkeypatch, edition):
    _snapshot(edition, tmp_path, monkeypatch)
    monkeypatch.setitem(delivery.HISTORICAL, edition, ("historic", "0" * 64))
    path = tmp_path / "wrong.zip"
    with pytest.raises(delivery.Mismatch, match="scripts/verify_decision_delivery"):
        delivery.verify(edition, True, root=tmp_path, bundle=path)
    assert not path.exists()


@pytest.mark.parametrize(
    "edition, recorded, bundle",
    [
        ("007", False, None),
        ("008", True, None),
        ("008", False, Path("unused.zip")),
        ("009", True, None),
        ("009", False, Path("unused.zip")),
        ("010", True, None),
        ("010", False, Path("unused.zip")),
    ],
)
def test_unpacked_requires_only_local_files(edition, recorded, bundle, tmp_path):
    with pytest.raises(delivery.Mismatch, match="--unpacked"):
        delivery.verify(edition, recorded, root=tmp_path, bundle=bundle, unpacked=True)
