"""A manifest is a public identity. A command label must never become a shell input."""

import importlib.util
import json
from pathlib import Path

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
    assert len(body["commands"]) == len(delivery.COMMANDS) == 11
    assert body["commands"] == reference["commands"]
    assert body["preregistration"] == reference["preregistration"]
    for group, count in (("inputs", 3), ("outputs", 7)):
        assert len(body[group]) == count and body[group] == reference[group]
        for name, expected in body[group].items():
            assert delivery.digest(delivery.local(ROOT, name)) == expected
            if group == "outputs":
                assert expected in body["commands"].values()


@pytest.mark.parametrize(
    "change", ["purpose", "command", "path", "fewer", "edit", "revision", "line"]
)
def test_fail_before_resolving_any_unregistered_path_or_running_a_command(change):
    content = raw("002")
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
        delivery.manifest(data, "002")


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
