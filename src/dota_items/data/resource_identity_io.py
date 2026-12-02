"""Capture and verify a bounded, static installation resource identity bundle."""

import hashlib
import json
import os
import re
import stat
import tempfile
import zlib
from pathlib import Path

from dota_items.data.atomic_directory import publish_directory
from dota_items.data.patch_asset_evidence import decode_json
from dota_items.data.resource_identity import analyze_resources, kv_scalar
from dota_items.data.source_io import read_source_bytes
from dota_items.sources.vpk_reader import read_directory, read_entry

RESOURCE_PATHS = (
    "scripts/npc/npc_ability_ids.txt",
    "scripts/npc/npc_units.txt",
    "scripts/npc/npc_heroes.txt",
    "scripts/npc/heroes/npc_dota_hero_lone_druid.txt",
    "scripts/npc/heroes/npc_dota_hero_abyssal_underlord.txt",
    "scripts/npc/heroes/npc_dota_hero_visage.txt",
    "resource/localization/abilities_english.txt",
)
NOTES_PATH = (
    "knowledge/mechanics/reviews/patch-update-2026-12-01/valve-patchnotes-7.42a-english.json"
)
NOTES_SHA256 = "e0a08c6ceca0fa3d7900d9644f1db0d76a970ae07feeb53b518c30cda13d3770"
PRODUCERS = (
    "src/dota_items/__init__.py",
    "src/dota_items/data/__init__.py",
    "src/dota_items/sources/__init__.py",
    "src/dota_items/data/resource_identity.py",
    "src/dota_items/data/resource_identity_io.py",
    "src/dota_items/data/mechanics_source_blocks.py",
    "src/dota_items/data/patch_source_delta.py",
    "src/dota_items/data/source_io.py",
    "src/dota_items/data/patch_asset_evidence.py",
    "src/dota_items/data/atomic_directory.py",
    "src/dota_items/sources/vpk_reader.py",
    "scripts/inspect_resource_identity.py",
)
GATES = {
    key: False
    for key in (
        "runtime_verified",
        "runtime_search_path_verified",
        "mechanics_admitted",
        "formal_use_allowed",
        "action_review_allowed",
        "training_allowed",
        "scoring_allowed",
        "patch_admission_allowed",
        "target_user_approval",
        "applied_to_continuity",
    )
}


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def _digest_file(path, *, limit=512 * 1024 * 1024):
    """Hash complete selected archives; reject growth, oversize and in-read drift."""
    path = Path(path).absolute()
    if path.resolve(strict=True) != path or not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("Selected archive must be a regular canonical file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("Selected archive must be a regular file")
        if before.st_size > limit:
            raise ValueError("Selected archive exceeds bound")
        digest, count = hashlib.sha256(), 0
        while chunk := stream.read(1024 * 1024):
            count += len(chunk)
            if count > limit:
                raise ValueError("Selected archive exceeds bound")
            digest.update(chunk)
        after = os.fstat(stream.fileno())

    def identity(s):
        return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)

    if (
        path.resolve(strict=True) != path
        or identity(path.stat()) != identity(before)
        or identity(after) != identity(before)
        or count != before.st_size
    ):
        raise ValueError("Selected archive changed during hashing")
    return {"sha256": digest.hexdigest(), "size": count}


def _version(steam_raw, manifest_raw):
    fields = {}
    for line in steam_raw.decode("utf-8-sig").splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition("=")
        if not sep or key in fields:
            raise ValueError("Invalid or duplicate steam.inf field")
        fields[key] = value
    expected = {"ClientVersion": "6999", "ServerVersion": "6999", "appID": "570"}
    if any(fields.get(k) != v for k, v in expected.items()):
        raise ValueError("Installation is not the required 6999 build")
    # Read only these public fields; LastOwner and all other account fields are omitted.
    manifest = {
        k: kv_scalar(manifest_raw.decode("utf-8-sig"), ("AppState", k))
        for k in ("appid", "StateFlags", "installdir", "buildid")
    }
    if manifest != {
        "appid": "570",
        "StateFlags": "4",
        "installdir": "dota 2 beta",
        "buildid": "27041011",
    }:
        raise ValueError("Installation manifest version/state mismatch")
    allowed = (*expected, "SourceRevision", "VersionDate", "VersionTime", "ProductName")
    return {
        "steam_inf_sha256": _sha(steam_raw),
        "steam_inf_fields": {k: fields[k] for k in allowed if k in fields},
        "appmanifest_sha256": _sha(manifest_raw),
        "appmanifest_fields": manifest,
        "attestation": "local_installation_metadata_and_selected_archive_bytes",
    }


def _requires_external_archive(length, archive_index):
    """Only a nonempty external body is a dependency; preload is in the directory."""
    return length > 0 and archive_index != 0x7FFF


def _collect(installation):
    installation = Path(installation).resolve(strict=True)
    dota = installation / "game/dota"
    steam = dota / "steam.inf"
    manifest = installation.parent.parent / "appmanifest_570.acf"
    steam_raw = read_source_bytes(steam, max_bytes=65536)
    manifest_raw = read_source_bytes(manifest, max_bytes=1024 * 1024)
    environment = _version(steam_raw, manifest_raw)
    directory = read_directory(dota / "pak01_dir.vpk")
    entries = [directory[name] for name in RESOURCE_PATHS]
    archive_names = sorted(
        {
            f"pak01_{e.archive_index:03d}.vpk"
            for e in entries
            if _requires_external_archive(e.length, e.archive_index)
        }
    )
    archives = {name: _digest_file(dota / name) for name in archive_names}
    resources, members = {}, {}
    for name, entry in zip(RESOURCE_PATHS, entries, strict=True):
        raw = read_entry(directory, entry)
        resources[name] = raw
        members[name] = {
            "sha256": _sha(raw),
            "size": len(raw),
            "crc32": entry.crc32,
            "preload_bytes": len(entry.preload),
            "archive_index": entry.archive_index,
            "offset": entry.offset,
            "length": entry.length,
        }
    provenance = {
        "environment": environment,
        "directory": {
            "name": "pak01_dir.vpk",
            "sha256": directory.sha256,
            "size": directory.file_size,
            "entries": len(directory),
            "tree_size": directory.tree_size,
        },
        "archives": archives,
        "members": members,
    }

    def verify_unchanged():
        if (
            read_source_bytes(steam, max_bytes=65536) != steam_raw
            or read_source_bytes(manifest, max_bytes=1024 * 1024) != manifest_raw
            or _digest_file(dota / "pak01_dir.vpk")["sha256"] != directory.sha256
            or any(_digest_file(dota / n) != pin for n, pin in archives.items())
        ):
            raise ValueError("Installation changed before completion")

    return resources, provenance, verify_unchanged


def _inputs(repository_root):
    root = Path(repository_root)
    notes = read_source_bytes(root / NOTES_PATH)
    if _sha(notes) != NOTES_SHA256:
        raise ValueError("Fixed patch notes changed")
    producers = {name: _sha(read_source_bytes(root / name)) for name in PRODUCERS}
    return decode_json(notes), producers


def _packet(resources, provenance, notes, producers):
    return {
        "schema": "static-resource-identity/1",
        "target_patch": "7.42a",
        "purpose": "static_source_inspection",
        "provenance": provenance,
        "notes": {"path": NOTES_PATH, "sha256": NOTES_SHA256},
        "producers": producers,
        "analysis": analyze_resources(resources, notes),
        **GATES,
    }


def _validate_provenance(provenance, resources):
    if set(provenance) != {"environment", "directory", "archives", "members"}:
        raise ValueError("Unexpected identity provenance fields")
    env = provenance["environment"]
    if set(env) != {
        "steam_inf_sha256",
        "steam_inf_fields",
        "appmanifest_sha256",
        "appmanifest_fields",
        "attestation",
    } or set(env["steam_inf_fields"]) - {
        "ClientVersion",
        "ServerVersion",
        "appID",
        "SourceRevision",
        "VersionDate",
        "VersionTime",
        "ProductName",
    }:
        raise ValueError("Unexpected environment fields")
    if any(not isinstance(v, str) for v in env["steam_inf_fields"].values()):
        raise ValueError("Invalid installation metadata value")
    if (
        env["steam_inf_fields"].get("ClientVersion") != "6999"
        or env["steam_inf_fields"].get("ServerVersion") != "6999"
        or env["steam_inf_fields"].get("appID") != "570"
        or env["appmanifest_fields"]
        != {"appid": "570", "StateFlags": "4", "installdir": "dota 2 beta", "buildid": "27041011"}
        or env["attestation"] != "local_installation_metadata_and_selected_archive_bytes"
    ):
        raise ValueError("Pinned installation version mismatch")
    directory = provenance["directory"]
    if (
        set(directory) != {"name", "sha256", "size", "entries", "tree_size"}
        or directory["name"] != "pak01_dir.vpk"
    ):
        raise ValueError("Unexpected VPK directory")
    if (
        any(
            type(directory[k]) is not int or directory[k] <= 0
            for k in ("size", "entries", "tree_size")
        )
        or directory["size"] > 128 * 1024**2
        or directory["tree_size"] > directory["size"] - 28
        or not 7 <= directory["entries"] <= 1_000_000
    ):
        raise ValueError("Invalid directory metadata")
    for archive in provenance["archives"].values():
        if (
            set(archive) != {"sha256", "size"}
            or type(archive["size"]) is not int
            or not 0 < archive["size"] <= 512 * 1024**2
        ):
            raise ValueError("Invalid archive metadata")
    hashes = [env["steam_inf_sha256"], env["appmanifest_sha256"], directory["sha256"]]
    required_archives = set()
    for name, raw in resources.items():
        member = provenance["members"][name]
        if set(member) != {
            "sha256",
            "size",
            "crc32",
            "preload_bytes",
            "archive_index",
            "offset",
            "length",
        }:
            raise ValueError("Unexpected VPK member metadata")
        if any(type(member[k]) is not int or member[k] < 0 for k in member if k != "sha256"):
            raise ValueError("Invalid VPK member metadata")
        if (
            member["size"] != member["preload_bytes"] + member["length"]
            or member["crc32"] != zlib.crc32(raw)
            or member["preload_bytes"] > 65535
            or member["archive_index"] > 0x7FFF
        ):
            raise ValueError("VPK member size/CRC mismatch")
        if _requires_external_archive(member["length"], member["archive_index"]):
            archive = f"pak01_{member['archive_index']:03d}.vpk"
            required_archives.add(archive)
            if archive not in provenance["archives"]:
                raise ValueError("Missing selected archive metadata")
            if member["offset"] + member["length"] > provenance["archives"][archive]["size"]:
                raise ValueError("VPK member exceeds archive")
        hashes.append(member["sha256"])
    if set(provenance["archives"]) != required_archives:
        raise ValueError("Unexpected selected archive inventory")
    hashes.extend(a["sha256"] for a in provenance["archives"].values())
    if any(not isinstance(h, str) or not re.fullmatch(r"[0-9a-f]{64}", h) for h in hashes):
        raise ValueError("Invalid provenance digest")


def _check_bundle_members(bundle):
    if bundle.is_symlink() or bundle.resolve(strict=True) != bundle.absolute():
        raise ValueError("Bundle must use a canonical directory")
    expected = {"identity.json", *("resources/" + name for name in RESOURCE_PATHS)}
    actual = set()
    for path in bundle.rglob("*"):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError("Bundle contains non-regular or aliased evidence")
        if path.is_file():
            actual.add(path.relative_to(bundle).as_posix())
    if actual != expected:
        raise ValueError("Bundle file inventory mismatch")


def publish_identity(installation, output, *, repository_root):
    """Publish new local raw members and a public packet, never touch the game install."""
    output = Path(output).absolute()
    if output.resolve().is_relative_to(Path(installation).resolve(strict=True)):
        raise ValueError("Output must be outside the read-only installation")
    if output.exists() or output.is_symlink():
        raise ValueError("Output already exists")
    notes, producers = _inputs(repository_root)
    resources, provenance, unchanged = _collect(installation)
    _validate_provenance(provenance, resources)
    packet = _packet(resources, provenance, notes, producers)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".resource-identity-", dir=output.parent) as tmp:
        staging = Path(tmp) / "result"
        staging.mkdir()
        for name, raw in resources.items():
            path = staging / "resources" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        packet_raw = _encoded(packet)
        (staging / "identity.json").write_bytes(packet_raw)
        unchanged()
        if _inputs(repository_root) != (notes, producers):
            raise ValueError("Producer or patch note drift before publication")
        publish_directory(staging, output)
    return {"output": str(output), "packet_sha256": _sha(packet_raw)}


def verify_identity(bundle, expected_sha256, *, repository_root, installation=None):
    """Recompute every observation; optionally re-read all selected installed archives."""
    bundle = Path(bundle).absolute()
    _check_bundle_members(bundle)
    raw = read_source_bytes(bundle / "identity.json")
    if _sha(raw) != expected_sha256:
        raise ValueError("Identity packet digest mismatch")
    packet = decode_json(raw)
    notes, producers = _inputs(repository_root)
    provenance = packet["provenance"]
    if set(provenance["members"]) != set(RESOURCE_PATHS):
        raise ValueError("Identity resource membership changed")
    resources = {}
    for name in RESOURCE_PATHS:
        resources[name] = read_source_bytes(bundle / "resources" / name, max_bytes=16 * 1024**2)
        member = provenance["members"][name]
        if _sha(resources[name]) != member["sha256"] or len(resources[name]) != member["size"]:
            raise ValueError("Identity resource digest mismatch")
    _validate_provenance(provenance, resources)
    # Provenance is an attestation bound by the externally supplied packet SHA. Offline
    # verification cannot independently recreate an absent installation or Steam metadata.
    if _encoded(packet) != _encoded(_packet(resources, provenance, notes, producers)):
        raise ValueError("Identity packet differs from deterministic reconstruction")
    if installation is not None:
        actual, current_provenance, unchanged = _collect(installation)
        if current_provenance != provenance or actual != resources:
            raise ValueError("Installed resources differ from the pinned bundle")
        unchanged()
    if _inputs(repository_root) != (notes, producers):
        raise ValueError("Producer or note drift during verification")
    if read_source_bytes(bundle / "identity.json") != raw or any(
        read_source_bytes(bundle / "resources" / n, max_bytes=16 * 1024**2) != b
        for n, b in resources.items()
    ):
        raise ValueError("Identity bundle changed during verification")
    _check_bundle_members(bundle)
    return {
        "verified": True,
        "resources": len(resources),
        "live_installation_checked": installation is not None,
    }
