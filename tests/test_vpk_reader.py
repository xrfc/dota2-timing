"""Small independent binary fixtures for the bounded VPK2 reader."""

import dataclasses
import hashlib
import struct
import zlib
from pathlib import Path

import pytest

from dota_items.sources import vpk_reader as vpk


def _record(
    *,
    name="example",
    directory="scripts/npc",
    extension="txt",
    preload=b"",
    body=b"body",
    archive=0x7FFF,
    offset=0,
    crc=None,
    terminator=0xFFFF,
):
    crc = zlib.crc32(preload + body) if crc is None else crc
    strings = [extension, directory, name]
    prefix = b"".join(item.encode("utf-8") + b"\0" for item in strings)
    record = struct.pack("<IHHIIH", crc, len(preload), archive, offset, len(body), terminator)
    return prefix + record + preload + b"\0\0"


def _write(
    tmp_path,
    *,
    records=None,
    data=b"body",
    tree=None,
    metadata=(b"", b"", b""),
    name="pak01_dir.vpk",
):
    if tree is None:
        tree = b"".join(records if records is not None else [_record()]) + b"\0"
    archive_md5, other_md5, signature = metadata
    raw = (
        struct.pack(
            "<7I",
            0x55AA1234,
            2,
            len(tree),
            len(data),
            len(archive_md5),
            len(other_md5),
            len(signature),
        )
        + tree
        + data
        + archive_md5
        + other_md5
        + signature
    )
    path = tmp_path / name
    path.write_bytes(raw)
    return path


def test_embedded_preload_metadata_and_immutable_index(tmp_path):
    path = _write(
        tmp_path,
        records=[_record(preload=b"prefix", offset=3)],
        data=b"padbody",
        metadata=(b"x" * 28, b"y" * 48, b"z" * 20),
    )
    directory = vpk.read_directory(path)
    entry = directory["scripts/npc/example.txt"]
    assert directory.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    assert directory.path == path
    assert directory.file_data_offset == 28 + directory.tree_size
    assert (
        directory.file_data_size,
        directory.archive_md5_size,
        directory.other_md5_size,
        directory.signature_size,
    ) == (7, 28, 48, 20)
    assert directory.file_size == path.stat().st_size
    assert list(directory) == [entry.path]
    assert entry.total_size == 10
    assert entry.archive_index == 0x7FFF
    assert vpk.read_entry(directory, entry) == b"prefixbody"
    assert vpk.read_entry(directory, entry.path) == b"prefixbody"
    with pytest.raises(TypeError):
        directory._entries[entry.path] = entry
    with pytest.raises(dataclasses.FrozenInstanceError):
        entry.length = 8


def test_external_entry_reads_only_selected_chunk(tmp_path):
    path = _write(
        tmp_path,
        data=b"",
        records=[
            _record(preload=b"pre", archive=167, offset=3),
            _record(name="unselected", archive=168),
        ],
    )
    (tmp_path / "pak01_167.vpk").write_bytes(b"padbodyunused")
    directory = vpk.read_directory(path)
    assert vpk.read_entry(directory, "scripts/npc/example.txt") == b"prebody"
    with pytest.raises(vpk.VPKError, match="resolve"):
        vpk.read_entry(directory, "scripts/npc/unselected.txt")


def test_preload_only_empty_root_and_no_extension_need_no_chunk(tmp_path):
    path = _write(
        tmp_path,
        data=b"",
        records=[
            _record(
                directory=" ",
                extension=" ",
                preload=b"all",
                body=b"",
                archive=90,
                offset=0xFFFFFFFF,
            ),
            _record(name="empty", directory=" ", body=b"", archive=0x7FFF),
        ],
    )
    directory = vpk.read_directory(path)
    assert vpk.read_entry(directory, "example") == b"all"
    assert vpk.read_entry(directory, "empty.txt", max_bytes=0) == b""


def test_empty_directory_and_standalone_embedded_vpk(tmp_path):
    path = _write(tmp_path, records=[], data=b"", name="empty.vpk")
    assert len(vpk.read_directory(path)) == 0
    path = _write(tmp_path, name="standalone.vpk")
    assert vpk.read_entry(vpk.read_directory(path), "scripts/npc/example.txt") == b"body"


@pytest.mark.parametrize(
    "keyword,value",
    [
        ("name", "../escape"),
        ("directory", "../escape"),
        ("directory", "/absolute"),
        ("directory", "scripts//npc"),
        ("directory", "scripts/./npc"),
        ("directory", "C:/escape"),
        ("directory", "scripts\\npc"),
        ("name", "alternate:stream"),
        ("name", "bad\nname"),
        ("name", "trailing."),
        ("name", "trailing "),
        ("extension", "../txt"),
    ],
)
def test_rejects_dangerous_or_ambiguous_paths(tmp_path, keyword, value):
    path = _write(tmp_path, records=[_record(**{keyword: value})])
    with pytest.raises(vpk.VPKError, match="Unsafe"):
        vpk.read_directory(path)


@pytest.mark.parametrize(
    "names",
    [
        ("same", "same"),
        ("Same", "same"),
        ("caf\u00e9", "cafe\u0301"),
    ],
)
def test_rejects_duplicate_keys_and_aliases(tmp_path, names):
    path = _write(tmp_path, records=[_record(name=name) for name in names])
    with pytest.raises(vpk.VPKError, match="Duplicate"):
        vpk.read_directory(path)


@pytest.mark.parametrize("header_index,value", [(0, 0), (1, 1), (1, 3)])
def test_rejects_signature_and_unsupported_versions(tmp_path, header_index, value):
    path = _write(tmp_path)
    raw = bytearray(path.read_bytes())
    struct.pack_into("<I", raw, header_index * 4, value)
    path.write_bytes(raw)
    with pytest.raises(vpk.VPKError, match="version 2"):
        vpk.read_directory(path)


@pytest.mark.parametrize(
    "tree,message",
    [
        (b"", "tree size"),
        (b"txt", "Unterminated"),
        (b"txt\0scripts\0name\0" + b"\0" * 5, "record"),
        (b"txt\0scripts\0name\0" + struct.pack("<IHHIIH", 0, 20, 0, 0, 0, 0xFFFF), "preload"),
        (_record(terminator=0) + b"\0", "terminator"),
        (_record() + b"\0junk", "Unexpected bytes"),
        (b"\xff\0", "UTF-8"),
        (b"a" * 4097 + b"\0", "overlong"),
    ],
)
def test_rejects_malformed_tree(tmp_path, tree, message):
    path = _write(tmp_path, tree=tree)
    with pytest.raises(vpk.VPKError, match=message):
        vpk.read_directory(path)


@pytest.mark.parametrize("mode", ["header", "tree", "trailing", "data"])
def test_rejects_truncated_or_extra_sections(tmp_path, mode):
    path = _write(tmp_path)
    raw = path.read_bytes()
    edits = {"header": raw[:27], "tree": raw[:-5], "data": raw[:-1], "trailing": raw + b"extra"}
    path.write_bytes(edits[mode])
    with pytest.raises(vpk.VPKError, match="Truncated|section lengths"):
        vpk.read_directory(path)


@pytest.mark.parametrize("metadata", [(b"a", b"", b""), (b"", b"a" * 47, b"")])
def test_rejects_malformed_md5_section_sizes(tmp_path, metadata):
    with pytest.raises(vpk.VPKError, match="MD5 section sizes"):
        vpk.read_directory(_write(tmp_path, metadata=metadata))


def test_rejects_embedded_and_external_bounds(tmp_path):
    path = _write(tmp_path, records=[_record(offset=1)])
    with pytest.raises(vpk.VPKError, match="file-data section"):
        vpk.read_directory(path)
    path = _write(tmp_path, records=[_record(archive=3, offset=3)], data=b"")
    (tmp_path / "pak01_003.vpk").write_bytes(b"short")
    directory = vpk.read_directory(path)
    with pytest.raises(vpk.VPKError, match="chunk size"):
        vpk.read_entry(directory, "scripts/npc/example.txt")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_tree_bytes": 1},
        {"max_directory_bytes": 28},
        {"max_entries": 1},
        {"max_entries": True},
        {"max_entries": 0},
        {"max_tree_bytes": 1.5},
    ],
)
def test_directory_limits(tmp_path, kwargs):
    path = _write(tmp_path, records=[_record(), _record(name="second")])
    with pytest.raises(vpk.VPKError, match="max_|integer"):
        vpk.read_directory(path, **kwargs)


@pytest.mark.parametrize("maximum", [3, 6, -1, True, 6.5])
def test_entry_total_limit_applies_before_opening_missing_chunk(tmp_path, maximum):
    path = _write(tmp_path, records=[_record(archive=3, preload=b"pre")], data=b"")
    directory = vpk.read_directory(path)
    with pytest.raises(vpk.VPKError, match="max_bytes"):
        vpk.read_entry(directory, "scripts/npc/example.txt", max_bytes=maximum)


@pytest.mark.parametrize("preload,body", [(b"wrong", b"body"), (b"pre", b"xxxx")])
def test_crc_covers_preload_and_body(tmp_path, preload, body):
    expected_crc = zlib.crc32(b"prebody")
    path = _write(
        tmp_path, records=[_record(preload=preload, body=body, crc=expected_crc)], data=body
    )
    with pytest.raises(vpk.VPKError, match="CRC32"):
        vpk.read_entry(vpk.read_directory(path), "scripts/npc/example.txt")


def test_rejects_foreign_entry_and_nonexact_selection(tmp_path):
    directory = vpk.read_directory(_write(tmp_path))
    entry = directory["scripts/npc/example.txt"]
    with pytest.raises(vpk.VPKError, match="does not belong"):
        vpk.read_entry(directory, dataclasses.replace(entry))
    for selector in ["SCRIPTS/npc/example.txt", "scripts\\npc\\example.txt", "*.txt"]:
        with pytest.raises(vpk.VPKError, match="not found"):
            vpk.read_entry(directory, selector)
    with pytest.raises(vpk.VPKError, match="exact"):
        vpk.read_entry(directory, Path(entry.path))


def test_rejects_external_entries_in_non_dir_source(tmp_path):
    path = _write(tmp_path, records=[_record(archive=1)], data=b"", name="standalone.vpk")
    with pytest.raises(vpk.VPKError, match="_dir.vpk"):
        vpk.read_entry(vpk.read_directory(path), "scripts/npc/example.txt")


def test_rejects_directory_drift_after_indexing(tmp_path):
    path = _write(tmp_path)
    directory = vpk.read_directory(path)
    path.write_bytes(path.read_bytes().replace(b"body", b"evil"))
    with pytest.raises(vpk.VPKError, match="changed since indexing"):
        vpk.read_entry(directory, "scripts/npc/example.txt")


def test_directory_sha_is_rechecked_even_if_stat_snapshot_matches(tmp_path):
    path = _write(tmp_path)
    directory = vpk.read_directory(path)
    path.write_bytes(path.read_bytes().replace(b"body", b"evil"))
    # Force the stat pin to match, so this exercises the separate SHA protection.
    directory = dataclasses.replace(directory, _snapshot=vpk._snapshot(path.stat()))
    with pytest.raises(vpk.VPKError, match="SHA256"):
        vpk.read_entry(directory, "scripts/npc/example.txt")


def test_rejects_chunk_drift_during_read(tmp_path, monkeypatch):
    path = _write(tmp_path, records=[_record(archive=3)], data=b"")
    chunk_path = tmp_path / "pak01_003.vpk"
    chunk_path.write_bytes(b"body")
    directory = vpk.read_directory(path)
    original = vpk._read_exact

    def drift(stream, size):
        result = original(stream, size)
        if size == 4:
            chunk_path.write_bytes(b"changed")
        return result

    monkeypatch.setattr(vpk, "_read_exact", drift)
    with pytest.raises(vpk.VPKError, match="changed while reading"):
        vpk.read_entry(directory, "scripts/npc/example.txt")


def test_rejects_directory_drift_during_selected_chunk_read(tmp_path, monkeypatch):
    path = _write(tmp_path, records=[_record(archive=3)], data=b"")
    (tmp_path / "pak01_003.vpk").write_bytes(b"body")
    directory = vpk.read_directory(path)
    original = vpk._read_exact

    def drift(stream, size):
        result = original(stream, size)
        if size == 4:
            path.write_bytes(path.read_bytes() + b"extra")
        return result

    monkeypatch.setattr(vpk, "_read_exact", drift)
    with pytest.raises(vpk.VPKError, match="changed while reading"):
        vpk.read_entry(directory, "scripts/npc/example.txt")


def test_rejects_symlink_directory_chunk_and_parent(tmp_path):
    path = _write(tmp_path, records=[_record(archive=3)], data=b"")
    alias = tmp_path / "alias_dir.vpk"
    alias.symlink_to(path)
    with pytest.raises(vpk.VPKError, match="symlinks"):
        vpk.read_directory(alias)
    (tmp_path / "pak01_003.vpk").symlink_to(path)
    with pytest.raises(vpk.VPKError, match="symlinks"):
        vpk.read_entry(vpk.read_directory(path), "scripts/npc/example.txt")
    alias_parent = tmp_path / "parent-link"
    alias_parent.symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(vpk.VPKError, match="symlinks"):
        vpk.read_directory(alias_parent / path.name)


def test_short_reads_are_completed_and_eof_rejected():
    class ShortReader:
        def __init__(self):
            self.parts = iter([b"a", b"bc", b""])

        def read(self, size):
            return next(self.parts)

    assert vpk._read_exact(ShortReader(), 3) == b"abc"
    with pytest.raises(vpk.VPKError, match="Truncated"):
        vpk._read_exact(ShortReader(), 4)
