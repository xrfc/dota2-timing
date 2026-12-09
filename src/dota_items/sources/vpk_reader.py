"""Bounded, read-only Valve VPK version 2 directory and entry reader.

The layout follows ValvePython/vpk (vpk/__init__.py) and ValvePak. This module
checks structure, directory SHA256 and selected-entry CRC32; it does not verify
the archive MD5 table or a publisher signature. It never extracts files to disk.
"""

from __future__ import annotations

import hashlib
import os
import stat
import struct
import unicodedata
import zlib
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import BinaryIO

_SIGNATURE = 0x55AA1234
_EMBEDDED = 0x7FFF
_HEADER = struct.Struct("<7I")
_ENTRY = struct.Struct("<IHHIIH")
_HASH_BLOCK = 1024 * 1024
_MAX_NAME_BYTES = 4096
_Snapshot = tuple[int, int, int, int, int]


class VPKError(ValueError):
    """Unsupported, malformed, changed or unverifiable VPK input."""


@dataclass(frozen=True, slots=True)
class VPKEntry:
    """One exact directory record; offset and length exclude preload bytes."""

    path: str
    crc32: int
    preload: bytes
    archive_index: int
    offset: int
    length: int

    @property
    def total_size(self) -> int:
        return len(self.preload) + self.length


@dataclass(frozen=True, slots=True, eq=False)
class VPKDirectory(Mapping[str, VPKEntry]):
    """Immutable index with the SHA256 of the complete directory file."""

    path: Path
    sha256: str
    tree_size: int
    file_data_offset: int
    file_data_size: int
    archive_md5_size: int
    other_md5_size: int
    signature_size: int
    file_size: int
    _entries: Mapping[str, VPKEntry] = field(repr=False)
    _snapshot: _Snapshot = field(repr=False)

    def __getitem__(self, key: str) -> VPKEntry:
        return self._entries[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._entries)

    def __len__(self) -> int:
        return len(self._entries)


def _limit(value: int, name: str, *, zero: bool = False) -> None:
    if type(value) is not int or value < (0 if zero else 1):
        raise VPKError(f"{name} must be a {'nonnegative' if zero else 'positive'} integer")


def _snapshot(info: os.stat_result) -> _Snapshot:
    if not stat.S_ISREG(info.st_mode):
        raise VPKError("VPK source must be a regular file")
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _canonical_path(path: str | os.PathLike[str]) -> Path:
    candidate = Path(path).absolute()
    if ".." in candidate.parts:
        raise VPKError("VPK source path must not contain parent traversal")
    try:
        if candidate.resolve(strict=True) != candidate:
            raise VPKError("VPK source path must not use symlinks")
    except OSError as exc:
        raise VPKError(f"Cannot resolve VPK source: {candidate}") from exc
    return candidate


@contextmanager
def _open_regular(path: Path) -> Iterator[tuple[BinaryIO, _Snapshot]]:
    """Reject special files and detect ordinary replacement/write races."""
    try:
        _canonical_path(path)
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as stream:
            before = _snapshot(os.fstat(stream.fileno()))
            if _snapshot(path.stat(follow_symlinks=False)) != before:
                raise VPKError("VPK source changed while opening")
            yield stream, before
            _canonical_path(path)
            if (
                _snapshot(os.fstat(stream.fileno())) != before
                or _snapshot(path.stat(follow_symlinks=False)) != before
            ):
                raise VPKError("VPK source changed while reading")
    except OSError as exc:
        raise VPKError(f"Cannot read VPK source: {path}") from exc


def _read_exact(stream: BinaryIO, size: int) -> bytes:
    parts = []
    remaining = size
    while remaining:
        part = stream.read(remaining)
        if not part:
            raise VPKError("Truncated VPK data")
        parts.append(part)
        remaining -= len(part)
    return b"".join(parts)


def _sha256(stream: BinaryIO, size: int) -> str:
    stream.seek(0)
    digest = hashlib.sha256()
    remaining = size
    while remaining:
        block = _read_exact(stream, min(remaining, _HASH_BLOCK))
        digest.update(block)
        remaining -= len(block)
    return digest.hexdigest()


def _component(value: str, label: str) -> None:
    # Windows aliases, separators and drive/stream syntax are not canonical keys.
    if (
        not value
        or value in (".", "..")
        or value[-1] in (".", " ")
        or any(
            character in '/\\:<>"|?*' or ord(character) < 32 or ord(character) == 127
            for character in value
        )
    ):
        raise VPKError(f"Unsafe VPK {label}: {value!r}")


def _entry_path(extension: str, directory: str, name: str) -> str:
    _component(name, "filename")
    if extension != " ":
        _component(extension, "extension")
    if directory != " ":
        for component in directory.split("/"):
            _component(component, "directory")
    filename = name if extension == " " else f"{name}.{extension}"
    path = filename if directory == " " else f"{directory}/{filename}"
    if len(path.encode("utf-8")) > _MAX_NAME_BYTES:
        raise VPKError("VPK entry path is too long")
    return path


def _parse_tree(tree: bytes, file_data_size: int, max_entries: int) -> dict[str, VPKEntry]:
    position = 0
    entries: dict[str, VPKEntry] = {}
    aliases: set[str] = set()

    def string() -> str:
        nonlocal position
        end = tree.find(b"\0", position, position + _MAX_NAME_BYTES + 1)
        if end == -1:
            raise VPKError("Unterminated or overlong VPK directory string")
        try:
            value = tree[position:end].decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise VPKError("VPK directory string is not UTF-8") from exc
        position = end + 1
        return value

    while extension := string():
        while directory := string():
            while name := string():
                if len(entries) >= max_entries:
                    raise VPKError("VPK directory exceeds max_entries")
                path = _entry_path(extension, directory, name)
                alias = unicodedata.normalize("NFC", path).casefold()
                if alias in aliases:
                    raise VPKError(f"Duplicate or aliased VPK entry: {path}")
                if position + _ENTRY.size > len(tree):
                    raise VPKError("Truncated VPK entry record")
                crc, preload_size, index, offset, length, terminator = _ENTRY.unpack_from(
                    tree, position
                )
                position += _ENTRY.size
                if terminator != 0xFFFF:
                    raise VPKError("Invalid VPK entry terminator")
                if position + preload_size > len(tree):
                    raise VPKError("Truncated VPK preload data")
                preload = tree[position : position + preload_size]
                position += preload_size
                if index == _EMBEDDED and length and offset + length > file_data_size:
                    raise VPKError("Embedded VPK entry exceeds file-data section")
                entries[path] = VPKEntry(path, crc, preload, index, offset, length)
                aliases.add(alias)
    if position != len(tree):
        raise VPKError("Unexpected bytes after VPK directory terminator")
    return entries


def read_directory(
    path: str | os.PathLike[str],
    *,
    max_tree_bytes: int = 64 * 1024 * 1024,
    max_directory_bytes: int = 128 * 1024 * 1024,
    max_entries: int = 1_000_000,
) -> VPKDirectory:
    """Read only a bounded v2 directory file, never any external data chunks.

    Paths are exact UTF-8 POSIX-style keys. Ambiguous case/Unicode aliases and
    unsafe paths are rejected rather than normalized. V1 and integrity-signature
    verification are outside this reader's supported scope.
    """
    for value, name in (
        (max_tree_bytes, "max_tree_bytes"),
        (max_directory_bytes, "max_directory_bytes"),
        (max_entries, "max_entries"),
    ):
        _limit(value, name)
    canonical = _canonical_path(path)
    with _open_regular(canonical) as (stream, snapshot):
        file_size = snapshot[2]
        if file_size > max_directory_bytes:
            raise VPKError("VPK directory exceeds max_directory_bytes")
        signature, version, tree_size, data_size, archive_md5, other_md5, signature_size = (
            _HEADER.unpack(_read_exact(stream, _HEADER.size))
        )
        if signature != _SIGNATURE or version != 2:
            raise VPKError("Only Valve VPK version 2 is supported")
        if not 1 <= tree_size <= max_tree_bytes:
            raise VPKError("Invalid VPK tree size or max_tree_bytes exceeded")
        declared_size = _HEADER.size + tree_size + data_size + archive_md5 + other_md5
        declared_size += signature_size
        if declared_size != file_size:
            raise VPKError("VPK section lengths do not match directory file size")
        if archive_md5 % 28 or other_md5 not in (0, 48):
            raise VPKError("Invalid VPK MD5 section sizes")
        tree = _read_exact(stream, tree_size)
        digest = _sha256(stream, file_size)
        entries = _parse_tree(tree, data_size, max_entries)
    return VPKDirectory(
        path=canonical,
        sha256=digest,
        tree_size=tree_size,
        file_data_offset=_HEADER.size + tree_size,
        file_data_size=data_size,
        archive_md5_size=archive_md5,
        other_md5_size=other_md5,
        signature_size=signature_size,
        file_size=file_size,
        _entries=MappingProxyType(entries),
        _snapshot=snapshot,
    )


def _chunk_path(directory: VPKDirectory, entry: VPKEntry) -> Path:
    suffix = "_dir.vpk"
    if not directory.path.name.endswith(suffix):
        raise VPKError("External VPK entries require an explicit _dir.vpk source")
    prefix = directory.path.name[: -len(suffix)]
    if not prefix:
        raise VPKError("VPK chunk prefix must not be empty")
    return directory.path.with_name(f"{prefix}_{entry.archive_index:03d}.vpk")


def read_entry(
    directory: VPKDirectory,
    entry_or_path: VPKEntry | str,
    *,
    max_bytes: int = 16 * 1024 * 1024,
) -> bytes:
    """Read one selected entry, checking its full preload+body CRC32.

    The directory is rehashed before every read. The selected chunk is bounded
    and checked for ordinary concurrent changes, but is not hashed in full.
    A preload-only entry needs no chunk file. No entry path is ever written out.
    """
    if not isinstance(directory, VPKDirectory):
        raise VPKError("directory must come from read_directory")
    _limit(max_bytes, "max_bytes", zero=True)
    if isinstance(entry_or_path, str):
        try:
            entry = directory[entry_or_path]
        except KeyError as exc:
            raise VPKError(f"VPK entry not found: {entry_or_path!r}") from exc
    elif isinstance(entry_or_path, VPKEntry):
        entry = entry_or_path
        if directory._entries.get(entry.path) is not entry:
            raise VPKError("VPK entry does not belong to this directory")
    else:
        raise VPKError("Select an exact VPK entry path or its directory entry")
    if entry.total_size > max_bytes:
        raise VPKError("VPK entry exceeds max_bytes")
    with _open_regular(directory.path) as (directory_stream, snapshot):
        if snapshot != directory._snapshot:
            raise VPKError("VPK directory changed since indexing")
        if _sha256(directory_stream, directory.file_size) != directory.sha256:
            raise VPKError("VPK directory SHA256 changed since indexing")
        body = b""
        if entry.length:
            if entry.archive_index == _EMBEDDED:
                if entry.offset + entry.length > directory.file_data_size:
                    raise VPKError("Embedded VPK entry exceeds file-data section")
                directory_stream.seek(directory.file_data_offset + entry.offset)
                body = _read_exact(directory_stream, entry.length)
            else:
                with _open_regular(_chunk_path(directory, entry)) as (chunk, chunk_snapshot):
                    if entry.offset + entry.length > chunk_snapshot[2]:
                        raise VPKError("VPK entry exceeds selected chunk size")
                    chunk.seek(entry.offset)
                    body = _read_exact(chunk, entry.length)
        result = entry.preload + body
        if zlib.crc32(result) != entry.crc32:
            raise VPKError(f"VPK entry CRC32 mismatch: {entry.path}")
    return result
