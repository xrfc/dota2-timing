"""In-memory archives only. The preflight must not read, write or list real game data."""

import json
import stat
import sys
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_carry_motion import _archive

from dota_items.data.source_io import AuditInputError
from dota_items.storage import json_bytes
from dota_items.workflow import carry_motion as flow
from dota_items.workflow import carry_motion_readiness as check


@pytest.fixture
def store(monkeypatch):
    # The archive digest is over opaque bytes. This suite also runs without replay extras.
    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected archive decoding, game scoring, or directory scan")

    zstd = SimpleNamespace(
        ZstdCompressor=lambda: SimpleNamespace(compress=lambda b: b"opaque" + b),
        ZstdDecompressor=forbidden,
    )
    monkeypatch.setitem(sys.modules, "zstandard", zstd)
    monkeypatch.setattr(flow, "_game", forbidden)
    monkeypatch.setattr(Path, "iterdir", forbidden)
    monkeypatch.setattr(Path, "glob", forbidden)
    real_regular = flow._regular
    files, paths = _archive(monkeypatch)
    allowed = set(files) - {paths["source"]}
    inspected = []
    reads = []

    def regular(path):
        assert path in allowed
        inspected.append(path)
        if path not in files:
            raise FileNotFoundError("PRIVATE-FILENAME")

    def read(path):
        assert path in files
        reads.append(path)
        value = files[path]
        if isinstance(value, Exception):
            raise value
        return value

    monkeypatch.setattr(flow, "_regular", regular)
    monkeypatch.setattr(flow, "read_source_bytes", read)
    return SimpleNamespace(
        files=files, paths=paths, allowed=allowed, seen=inspected, reads=reads, regular=real_regular
    )


def run():
    result = check.preflight()
    assert result["development_only"] and result["real_fits"] == 0
    assert not result["decompressed"] and not result["directions_available"]
    assert "PRIVATE" not in json.dumps(result)
    assert sum(v["expected"] for v in result["files"].values()) == 91
    for group in result["files"].values():
        assert group["expected"] == sum(v for k, v in group.items() if k != "expected")
    return result


def test_exact_files_without_decoding(store):
    result = run()
    assert result["ready"]
    assert set(store.seen) == store.allowed and len(store.seen) == 91
    assert set(store.reads) == set(store.files) and len(store.reads) == 92
    assert all(v["verified"] == v["expected"] for v in result["files"].values())
    for path in store.allowed:
        assert str(path) not in json.dumps(result) and path.name not in json.dumps(result)


def test_multiple_missing_files_across_layers_and_games(store):
    for component in ("rows", "lane", "receipt"):
        del store.files[store.paths[component]]
    del store.files[store.paths["rows"].with_name("130.json")]
    result = run()
    assert not result["ready"] and len(store.seen) == 91
    for k, n in (("rows", 2), ("receipt", 1), ("lane", 1)):
        assert result["files"][k]["missing"] == n
        assert result["files"][k]["verified"] == 30 - n


def test_missing_report_does_not_hide_missing_rows_or_read_unbound_bytes(store):
    del store.files[store.paths["report"]]
    del store.files[store.paths["rows"]]
    result = run()
    assert not result["ready"] and store.reads == [store.paths["source"]]
    assert result["files"]["report"]["missing"] == 1
    assert result["files"]["rows"]["missing"] == 1
    assert result["files"]["rows"]["unverified"] == 29
    assert result["files"]["lane"]["unverified"] == 30


@pytest.mark.parametrize("component", ["report", "receipt", "rows", "lane"])
def test_mismatch_is_local_and_blocks_only_dependents(store, component):
    store.files[store.paths[component]] += b" "
    result = run()
    assert not result["ready"]
    files = result["files"]
    assert files[component]["mismatch"] == 1
    if component == "report":
        assert len(store.reads) == 2
        assert all(files[k]["unverified"] == 30 for k in ("receipt", "rows", "lane"))
    elif component == "receipt":
        assert files["lane"]["unverified"] == 1 and files["rows"]["verified"] == 30
        assert store.paths["lane"] not in store.reads
    else:
        assert sum(g["verified"] for g in files.values()) == 90


def test_upstream_read_limit_and_permissions_are_not_missing_or_changed(store):
    store.files[store.paths["rows"]] = PermissionError("PRIVATE-ROW")
    store.files[store.paths["lane"]] = AuditInputError("PRIVATE-LANE")
    result = run()
    assert not result["ready"]
    assert result["files"]["rows"]["unverified"] == 1
    assert result["files"]["lane"]["oversized"] == 1


def test_receipt_must_bind_development_even_when_rehashed(store, monkeypatch):
    receipt = json.loads(store.files[store.paths["receipt"]])
    receipt["binding"]["split"] = "validation"
    data = store.files[store.paths["receipt"]] = json_bytes(receipt)
    report = json.loads(store.files[store.paths["report"]])
    for values in (report["receipts"], report["binding"]["development"]):
        values["101"] = sha256(data).hexdigest()
    data = store.files[store.paths["report"]] = json_bytes(report)
    source = json.loads(store.files[store.paths["source"]])
    source["development"]["report_sha256"] = sha256(data).hexdigest()
    data = store.files[store.paths["source"]] = json_bytes(source)
    monkeypatch.setattr(flow, "SOURCE", sha256(data).hexdigest())
    result = run()
    assert not result["ready"]
    assert result["files"]["receipt"]["mismatch"] == 1
    assert result["files"]["lane"]["unverified"] == 1
    assert store.paths["lane"] not in store.reads


@pytest.mark.parametrize("bad", [False, 0, "../validation", 102])
def test_invalid_roster_never_constructs_game_paths(store, monkeypatch, bad):
    monkeypatch.setattr(flow.cohort, "matches", lambda _: [bad, *range(102, 131)])
    result = run()
    assert result["checks"]["roster_002"] == "mismatch" and not result["ready"]
    assert store.seen == [store.paths["report"]]
    assert store.reads == [store.paths["source"]]
    assert result["files"]["receipt"]["unverified"] == 30


def test_untrusted_public_capture_never_selects_a_directory(store, monkeypatch):
    source = json.loads(store.files[store.paths["source"]])
    source["capture_sha256"] = "../validation"
    raw = store.files[store.paths["source"]] = json_bytes(source)
    monkeypatch.setattr(flow, "SOURCE", sha256(raw).hexdigest())
    result = run()
    assert not result["ready"] and result["checks"]["public_006"] == "mismatch"
    assert len(store.seen) == 61 and store.paths["lane"] not in store.seen
    assert result["files"]["lane"]["unverified"] == 30


def test_source_drift_never_changes_original_paths(store, monkeypatch):
    monkeypatch.setattr(flow.cohort, "capture_version", lambda: "b" * 64)
    monkeypatch.setattr(flow.study, "version", lambda: "d" * 64)
    result = run()
    assert not result["ready"] and set(store.seen) == store.allowed
    assert result["checks"]["capture_002"] == result["checks"]["code_006"] == "mismatch"
    assert result["files"]["lane"]["unverified"] == 30
    assert result["files"]["lane"]["missing"] == 0


def test_decoder_unavailable_does_not_hide_archive_status(store, monkeypatch):
    monkeypatch.setitem(sys.modules, "zstandard", None)
    store.files[store.paths["lane"]] += b" "
    result = run()
    assert not result["ready"] and result["checks"]["zstandard"] == "unverified"
    assert result["files"]["lane"]["mismatch"] == 1
    assert result["files"]["rows"]["verified"] == 30


def test_regular_file_limit_and_symlink_guard(monkeypatch):
    path = flow.cohort.REPO / "synthetic-only" / "archive"
    with monkeypatch.context() as guard:
        guard.setattr(Path, "is_symlink", lambda self: self == path)
        assert check._attempt(lambda: flow._regular(path))[0] == "mismatch"
    info = SimpleNamespace(st_mode=stat.S_IFREG, st_size=flow.MAX_BYTES)
    monkeypatch.setattr(flow, "inside", lambda *_: SimpleNamespace(stat=lambda: info))
    assert check._attempt(lambda: flow._regular(path))[0] == "verified"
    info.st_size += 1
    assert check._attempt(lambda: flow._regular(path))[0] == "oversized"
    info.st_mode = stat.S_IFIFO
    assert check._attempt(lambda: flow._regular(path))[0] == "mismatch"


def test_local_004_capture_file_is_informational_only(store, monkeypatch):
    monkeypatch.setattr(flow.calibration, "source_version", lambda: "1" * 64)
    result = run()
    assert result["local_contact_004"] == "mismatch"
    assert result["ready"]


def _cli(monkeypatch, mode):
    import runpy

    tool = Path(__file__).resolve().parents[1] / "scripts/diagnose_carry_motion.py"
    monkeypatch.setattr(sys, "argv", [str(tool), mode])
    runpy.run_path(str(tool), run_name="__main__")


@pytest.mark.parametrize("component", ["report", "receipt", "rows", "lane"])
@pytest.mark.parametrize("issue", ["link", "parent_link", "directory"])
def test_bad_original_path_blocks_both_commands_before_read(
    store, monkeypatch, capsys, component, issue
):
    path = store.paths[component]
    blocked = path.parent if issue == "parent_link" else path
    simulated = flow._regular

    def regular(candidate):
        if blocked == candidate or blocked in candidate.parents:
            return store.regular(candidate)
        return simulated(candidate)

    monkeypatch.setattr(flow, "_regular", regular)
    if issue == "directory":
        info = SimpleNamespace(st_mode=stat.S_IFDIR, st_size=0)
        monkeypatch.setattr(flow, "inside", lambda *_: SimpleNamespace(stat=lambda: info))
    else:
        monkeypatch.setattr(Path, "is_symlink", lambda candidate: candidate == blocked)

    result = run()
    assert not result["ready"] and result["files"][component]["mismatch"]
    with pytest.raises(SystemExit) as stop:
        _cli(monkeypatch, "development")
    output = capsys.readouterr()
    assert stop.value.code == 2 and not output.out and "preflight" in output.err
    assert path not in store.reads and str(path) not in output.err


def test_each_missing_original_rejects_the_whole_development_set(monkeypatch, capsys):
    files, paths = _archive(monkeypatch)
    originals = set(files) - {paths["source"]}
    assert len(originals) == 91
    # Keep the source and protocol fixed for all 91 trials.
    for module, name in (
        (flow.cohort, "capture_version"),
        (flow.study, "version"),
        (flow.calibration, "source_version"),
        (flow.study, "protocol"),
    ):
        value = getattr(module, name)()
        monkeypatch.setattr(module, name, lambda value=value: value)
    for path in sorted(originals):
        data = files.pop(path)
        result = run()
        assert not result["ready"]
        assert sum(group["missing"] for group in result["files"].values()) == 1
        with pytest.raises(SystemExit) as stop:
            _cli(monkeypatch, "development")
        output = capsys.readouterr()
        assert stop.value.code == 2 and not output.out and "preflight" in output.err
        files[path] = data


def test_cli_uses_nonzero_exit_with_complete_sanitized_missing_report(store, monkeypatch, capsys):
    del store.files[store.paths["report"]]
    with pytest.raises(SystemExit) as stop:
        _cli(monkeypatch, "preflight")
    assert stop.value.code == 1
    result = capsys.readouterr()
    assert result.err == ""
    assert json.loads(result.out) == run()


def test_cli_prints_ready_without_scoring(store, monkeypatch, capsys):
    _cli(monkeypatch, "preflight")
    result = capsys.readouterr()
    assert json.loads(result.out)["ready"] and result.err == ""


@pytest.mark.parametrize("problem", [FileNotFoundError, ValueError, ImportError, KeyError])
def test_cli_does_not_publish_private_files_or_payloads(monkeypatch, capsys, problem):
    def broken():
        raise problem("PRIVATE-FILENAME")

    monkeypatch.setattr(flow, "development", broken)
    with pytest.raises(SystemExit) as stop:
        _cli(monkeypatch, "development")
    assert stop.value.code == 2
    result = capsys.readouterr()
    assert not result.out and "PRIVATE" not in result.err
    assert "zstandard" in result.err or "preflight" in result.err
