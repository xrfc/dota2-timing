"""Run only on published arithmetic. Damage one input at a time in memory."""

import io
import json
import socket
import stat
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from dota_items.workflow import carry_motion, lane_forecast_study, wave_geometry
from scripts import verify_carry_public as cli

ROOT = lane_forecast_study.ROOT
REPORTS = ROOT / "docs/acceptance"
SOURCES = (
    ROOT / "configs/replay/lane-forecast-001.json",
    REPORTS / "carry-calibration-004.json",
    REPORTS / "carry-attribution-005.json",
    REPORTS / "carry-clock-006.json",
    REPORTS / "lane-forecast-pilot-001.json",
    REPORTS / "wave-state-ablation-001.json",
)
OUTPUTS = (
    REPORTS / "lane-forecast-001.json",
    REPORTS / "carry-motion-coverage-007.json",
    REPORTS / "carry-competition-007.json",
    REPORTS / "wave-pilot-bounds-003.json",
    REPORTS / "wave-metrics-003.json",
)
ALLOWED = {*SOURCES, *OUTPUTS}


@pytest.fixture
def public_only(monkeypatch):
    opened = set()
    original = Path.open

    def checked(path, mode="r", *args, **kwargs):
        assert mode in ("r", "rb") and path in ALLOWED
        opened.add(path)
        return original(path, mode, *args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected non-public input, training, or network operation")

    monkeypatch.setattr(sys, "argv", ["verify_carry_public.py"])
    monkeypatch.setattr(Path, "open", checked)
    monkeypatch.setattr(Path, "iterdir", forbidden)
    monkeypatch.setattr(Path, "glob", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(carry_motion, "development", forbidden)
    monkeypatch.setattr(lane_forecast_study, "evaluate", forbidden)
    monkeypatch.setattr(lane_forecast_study, "status", forbidden)
    monkeypatch.setattr(wave_geometry, "historical", forbidden)
    for package in ("gem", "zstandard", "numpy", "scipy", "sklearn"):
        monkeypatch.setitem(sys.modules, package, None)
    return opened


def test_public_only_checks_all_five_reports(public_only, monkeypatch, capsys):
    monkeypatch.setattr(cli, "__doc__", None)  # Also report the scope under python -OO.
    cli.main()
    output = capsys.readouterr()
    assert not output.err and public_only == ALLOWED
    result = json.loads(output.out)
    stages = result["stages"]
    assert len({item["name"] for item in stages}) == result["stage_count"] == 5
    assert [item["cohort"] for item in stages] == [cli.OPENING, *([cli.CLOUD] * 4)]
    assert [item["category"] for item in stages] == ["公开计数复算"] * 4 + [
        "公开分箱复算与指标对账"
    ]
    assert "公开汇总" in result["scope"] and "逐例" in result["scope"]
    assert all(set(item) == {"cohort", "name", "category"} for item in stages)


def _blocked_before_read(opened, capsys):
    with pytest.raises(SystemExit) as error:
        cli.main()
    output = capsys.readouterr()
    assert error.value.code == 2 and not output.out and not opened
    assert "未能核对目录" in output.err and str(ROOT) not in output.err


@pytest.mark.parametrize(
    "module, attr",
    [(lane_forecast_study, "ROOT"), (wave_geometry, "ROOT"), (carry_motion.cohort, "REPO")],
)
def test_wrong_workflow_checkout_is_rejected(public_only, monkeypatch, capsys, module, attr):
    monkeypatch.setattr(module, attr, ROOT / "other-checkout")
    _blocked_before_read(public_only, capsys)


@pytest.mark.parametrize(
    "relative",
    ["copy/scripts/verify_carry_public.py", "copy/verify_carry_public.py", "scripts/copy.py"],
)
def test_only_the_registered_script_path_is_accepted(public_only, monkeypatch, capsys, relative):
    monkeypatch.setattr(cli, "__file__", str(ROOT / relative))
    _blocked_before_read(public_only, capsys)


@pytest.mark.parametrize(
    "link",
    [
        ROOT / "scripts/verify_carry_public.py",
        ROOT / "scripts",
        ROOT / "configs/replay",
        REPORTS,
        *SOURCES,
        *OUTPUTS,
    ],
    ids=lambda p: str(p.relative_to(ROOT)),
)
def test_linked_input_or_parent_is_rejected(public_only, monkeypatch, capsys, link):
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda p: p == link or original(p))
    _blocked_before_read(public_only, capsys)


@pytest.mark.parametrize("mode", [stat.S_IFDIR, stat.S_IFIFO, None])
def test_nonregular_or_missing_last_output_blocks_all_reads(public_only, monkeypatch, capsys, mode):
    original = Path.stat

    def metadata(path, *args, **kwargs):
        if path == OUTPUTS[-1]:
            if mode is None:
                raise FileNotFoundError("UNPUBLISHED-LOCATION")
            return SimpleNamespace(st_mode=mode)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", metadata)
    _blocked_before_read(public_only, capsys)


@pytest.mark.parametrize("path", [*SOURCES, *OUTPUTS], ids=lambda p: p.name)
@pytest.mark.parametrize("fault", ["missing", "different_bytes"])
def test_any_missing_or_changed_file_blocks_success(public_only, monkeypatch, capsys, path, fault):
    allowed = Path.open

    def changed(file, mode="r", *args, **kwargs):
        if file != path:
            return allowed(file, mode, *args, **kwargs)
        if fault == "missing":
            raise FileNotFoundError("UNPUBLISHED-LOCATION")
        # Whitespace preserves the JSON values while changing the original bytes.
        assert mode == "rb"
        with allowed(file, mode) as stream:
            return io.BytesIO(stream.read() + b"\n")

    monkeypatch.setattr(Path, "open", changed)
    with pytest.raises(SystemExit) as error:
        cli.main()
    output = capsys.readouterr()
    assert error.value.code == 2 and not output.out
    assert "未能核对" in output.err and "UNPUBLISHED-LOCATION" not in output.err


def test_opening_protocol_uses_the_authenticated_bytes(public_only, monkeypatch, capsys):
    """Simulate replacement after the hash read, keeping all derived totals unchanged."""
    allowed = Path.open
    reads = []

    def replacing(path, mode="r", *args, **kwargs):
        if path != SOURCES[0]:
            return allowed(path, mode, *args, **kwargs)
        reads.append(mode)
        with allowed(path, "rb") as stream:
            raw = stream.read()
        if len(reads) > 1:
            protocol = json.loads(raw)
            protocol["wave"]["no_actor"] += 1
            protocol["wave"]["no_front"] -= 1
            raw = json.dumps(protocol).encode()
        return io.BytesIO(raw) if mode == "rb" else io.StringIO(raw.decode())

    monkeypatch.setattr(Path, "open", replacing)
    try:
        cli.main()
    except SystemExit as exc:
        # An implementation that authenticates a second read must reject the swap.
        assert len(reads) > 1 and exc.code == 2 and not capsys.readouterr().out
    else:
        assert reads == ["rb"], "The protocol changed between authentication and use"
        assert json.loads(capsys.readouterr().out)["stage_count"] == 5
