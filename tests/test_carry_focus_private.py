"""Only temporary, invented report pairs. No test reads the workspace replay or receipts."""

import json
import logging
import os
import runpy
import sys
from functools import cache
from hashlib import sha256

import pytest
from carry_focus_lab import pair, result

from dota_items.storage import json_bytes
from dota_items.workflow import carry_focus as focus
from dota_items.workflow import carry_recovery

SCRIPT = focus.ROOT / "scripts/review_carry_focus.py"
OUTPUTS = ("focus.json", "focus.md", "carry-focus.html", "focus-receipt.json")


def _sha(raw):
    return sha256(raw).hexdigest()


def _private(file, contents):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(contents)
    file.chmod(0o600)


@cache
def _invented():
    pace, recovery = pair()
    return carry_recovery._outputs({"review": pace}, {"review": recovery})


@pytest.fixture
def folder(tmp_path, monkeypatch):
    if os.name != "posix":
        pytest.skip("Restricted local folders require POSIX modes")
    monkeypatch.setattr(focus, "ROOT", tmp_path)
    monkeypatch.setattr(focus, "verify", lambda: None)
    work = tmp_path / focus.OUTPUT
    work.mkdir(parents=True, mode=0o700)
    _private(tmp_path / focus.MANIFEST, b"registered")
    _private(tmp_path / carry_recovery.MANIFEST, b"published")
    files = _invented()
    assert set(files) == set(focus.PAIR)
    for name, content in files.items():
        _private(work / name, content)
    receipt = dict(
        schema="carry-focus-input/1",
        upstream=_sha(b"published"),
        files={name: _sha(raw) for name, raw in files.items()},
    )
    _private(work / focus.RECEIPT, json_bytes(receipt))
    return work


def _blocked(*a, **kw):
    pytest.fail("No new observation or classroom reconstruction allowed here")


def test_private_edition_uses_the_same_clock_and_never_requests_a_replay(folder, monkeypatch):
    from dota_items.sources import carry_response_replay

    monkeypatch.setattr(carry_response_replay, "capture", _blocked)
    monkeypatch.setattr(focus, "with_pace", _blocked)
    monkeypatch.setattr(carry_recovery, "local", _blocked)
    monkeypatch.setattr(focus.carry_pace, "_observations", _blocked)
    checks = []
    monkeypatch.setattr(focus, "verify", lambda: checks.append(1))
    focus.local()
    assert checks == [1, 1]
    stats = {p.name: p.stat().st_mtime_ns for p in folder.iterdir()}
    focus.local()
    assert stats == {p.name: p.stat().st_mtime_ns for p in folder.iterdir()}
    for name in OUTPUTS:
        assert (folder / name).stat().st_mode & 0o777 == 0o600
    assert (folder / "focus.json").read_bytes() == json_bytes({"review": result()})
    page = (folder / "carry-focus.html").read_text(encoding="utf-8")
    assert "工作区匿名复盘" in page and "独立构造练习" not in page
    assert "carry-pace.html#review-a-660" in page
    assert "carry-recovery.html#review-a-644-650" in page
    meta = json.loads((folder / "focus-receipt.json").read_bytes())
    assert meta["input_sha256"] == _sha((folder / focus.RECEIPT).read_bytes())
    assert meta["outputs"] == {n: _sha((folder / n).read_bytes()) for n in OUTPUTS[:-1]}


@pytest.mark.parametrize("name", (*focus.PAIR, focus.RECEIPT))
@pytest.mark.parametrize("mode", ["changed", "wide", "linked"])
def test_all_seven_private_inputs_are_checked_before_writing(folder, name, mode):
    path = folder / name
    if mode == "changed":
        path.write_bytes(path.read_bytes() + b" ")
    elif mode == "wide":
        path.chmod(0o640)
    else:
        os.link(path, folder / "extra")
    with pytest.raises(ValueError):
        focus.local()
    assert not any((folder / k).exists() for k in OUTPUTS)


@pytest.mark.parametrize(
    "mode", ["unsafe", "parent", "input", "output", "collision", "absent", "mismatch"]
)
def test_invalid_directory_moved_receipt_or_existing_report_is_not_overwritten(folder, mode):
    path = folder / OUTPUTS[-1]
    if mode == "unsafe":
        folder.chmod(0o755)
    elif mode == "parent":
        moved = folder.with_name("original")
        folder.rename(moved)
        folder.symlink_to(moved, target_is_directory=True)
    elif mode == "input":
        original = folder / focus.RECEIPT
        moved = original.rename(folder / "copied")
        original.symlink_to(moved)
    elif mode == "output":
        path.symlink_to(folder / "other")
    elif mode == "collision":
        _private(path, b"old")
    elif mode == "absent":
        (folder / "pace.json").rename(folder / "wrong")
    else:
        (focus.ROOT / carry_recovery.MANIFEST).write_bytes(b"new")
    with pytest.raises((ValueError, FileNotFoundError)):
        focus.local()
    assert not any((folder / n).exists() for n in OUTPUTS[:-1])
    if mode == "collision":
        assert path.read_bytes() == b"old"


def test_detects_late_drift_before_creating_anyfile(folder, monkeypatch):
    render = focus.render

    def changed(*args, **kw):
        value = render(*args, **kw)
        (folder / "recovery.md").write_bytes(b"other")
        return value

    monkeypatch.setattr(focus, "render", changed)
    with pytest.raises(ValueError, match="receipt"):
        focus.local()
    assert not any((folder / n).exists() for n in OUTPUTS)


@pytest.mark.parametrize("ok", [True, False])
def test_local_cli_does_not_echo_case_evidence_or_error_details(ok, monkeypatch, capsys):
    def fake():
        print("sensitive")
        print("sensitive", file=sys.stderr)
        logging.error("sensitive")
        if not ok:
            raise ValueError("sensitive")

    monkeypatch.setattr(focus, "local", fake)
    prior = logging.root.manager.disable
    main = runpy.run_path(str(SCRIPT))["main"]
    assert main(["--local"]) == int(not ok)
    out, err = capsys.readouterr()
    assert bool(out) == ok and bool(err) != ok and "sensitive" not in out + err
    assert logging.root.manager.disable == prior


@pytest.mark.parametrize(
    "args",
    [
        ["--fixture"],
        ["--local", "--text"],
        ["--html", "--local"],
        ["--local", "--check"],
        ["--loc"],
        ["--local", "other.json"],
        ["--input", "fixture.dem"],
    ],
)
def test_no_fixture_export_path_or_abbreviated_local_flags(args, monkeypatch):
    monkeypatch.setattr(focus, "local", _blocked)
    main = runpy.run_path(str(SCRIPT))["main"]
    with pytest.raises(SystemExit) as caught:
        main(args)
    assert caught.value.code == 2
