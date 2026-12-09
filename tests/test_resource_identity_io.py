"""Artifact closure and installation drift, using an actual small split VPK."""

import hashlib
import json
import os
import struct
import zlib
from pathlib import Path

import pytest
from test_resource_identity import make_resources

from dota_items.data import resource_identity as semantics
from dota_items.data import resource_identity_io as io


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


@pytest.fixture
def installed(tmp_path, monkeypatch):
    root = tmp_path / "repository"
    root.mkdir()
    for name in io.PRODUCERS:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# fixture producer\n")
    notes = root / io.NOTES_PATH
    notes.parent.mkdir(parents=True)
    notes.write_bytes((Path(__file__).resolve().parents[1] / io.NOTES_PATH).read_bytes())
    install = tmp_path / "steamapps/common/dota 2 beta"
    dota = install / "game/dota"
    dota.mkdir(parents=True)
    (dota / "steam.inf").write_text("ClientVersion=6999\nServerVersion=6999\nappID=570\n")
    manifest = install.parent.parent / "appmanifest_570.acf"
    manifest.write_text(
        '"AppState" { "appid" "570" "StateFlags" "4" "installdir" "dota 2 beta" '
        '"buildid" "27041011" "LastOwner" "private-test-value" }'
    )
    groups = {}
    for name in io.RESOURCE_PATHS:
        parent, filename = name.rsplit("/", 1)
        groups.setdefault(parent, []).append(filename[:-4])
    tree, data = bytearray(b"txt\0"), bytearray()
    for parent, filenames in groups.items():
        tree.extend(parent.encode() + b"\0")
        for filename in filenames:
            raw = f"{parent}/{filename}".encode()
            tree.extend(filename.encode() + b"\0")
            tree.extend(struct.pack("<IHHIIH", zlib.crc32(raw), 0, 0, len(data), len(raw), 65535))
            data.extend(raw)
        tree.extend(b"\0")
    tree.extend(b"\0\0")
    (dota / "pak01_dir.vpk").write_bytes(
        struct.pack("<7I", 0x55AA1234, 2, len(tree), 0, 0, 0, 0) + tree
    )
    (dota / "pak01_000.vpk").write_bytes(data)
    # I/O tests isolate semantic analysis, which has its own adversarial fixture suite.
    monkeypatch.setattr(io, "analyze_resources", lambda resources, notes: {"count": len(resources)})
    output = tmp_path / "bundle"
    result = io.publish_identity(install, output, repository_root=root)
    return root, install, output, result["packet_sha256"]


def test_roundtrip_offline_and_live_no_account_disclosure(installed):
    root, install, output, sha = installed
    assert io.verify_identity(output, sha, repository_root=root) == {
        "verified": True,
        "resources": 7,
        "live_installation_checked": False,
    }
    assert io.verify_identity(output, sha, repository_root=root, installation=install)[
        "live_installation_checked"
    ]
    assert "private-test-value" not in (output / "identity.json").read_text()
    assert not any("manifest" in str(p) for p in output.rglob("*"))


@pytest.mark.parametrize("change", ["source", "producer", "note", "wrong_sha"])
def test_rejects_unpinned_bytes(installed, change):
    root, _, output, sha = installed
    if change == "source":
        (output / "resources" / io.RESOURCE_PATHS[0]).write_bytes(b"drift")
    elif change == "producer":
        (root / io.PRODUCERS[0]).write_text("# changed")
    elif change == "note":
        (root / io.NOTES_PATH).write_bytes(b"{}")
    else:
        sha = "0" * 64
    with pytest.raises(ValueError):
        io.verify_identity(output, sha, repository_root=root)


@pytest.mark.parametrize(
    "change",
    ["gate", "analysis", "membership", "crc", "version", "extra_archive", "account", "size_type"],
)
def test_rejects_modified_packet_even_with_new_digest(installed, change):
    root, _, output, _ = installed
    path = output / "identity.json"
    packet = json.loads(path.read_bytes())
    if change == "gate":
        packet["runtime_verified"] = True
    elif change == "analysis":
        packet["analysis"]["count"] = 99
    elif change == "membership":
        del packet["provenance"]["members"][io.RESOURCE_PATHS[0]]
    elif change == "crc":
        packet["provenance"]["members"][io.RESOURCE_PATHS[0]]["crc32"] ^= 1
    elif change == "version":
        packet["provenance"]["environment"]["steam_inf_fields"]["ClientVersion"] = "6993"
    elif change == "extra_archive":
        packet["provenance"]["archives"]["unused.vpk"] = {"sha256": "1" * 64, "size": 1}
    elif change == "account":
        packet["provenance"]["environment"]["LastOwner"] = "private-test-value"
    else:
        packet["provenance"]["directory"]["size"] = True
    raw = json.dumps(packet).encode()
    path.write_bytes(raw)
    with pytest.raises(ValueError):
        io.verify_identity(output, digest(raw), repository_root=root)


@pytest.mark.parametrize("change", ["archive", "manifest", "steam"])
def test_live_check_detects_installation_drift_but_offline_remains_scoped(installed, change):
    root, install, output, sha = installed
    if change == "archive":
        path = install / "game/dota/pak01_000.vpk"
        path.write_bytes(path.read_bytes() + b"unselected drift")
    elif change == "manifest":
        path = install.parent.parent / "appmanifest_570.acf"
        path.write_text(path.read_text().replace("27041011", "27041012"))
    else:
        path = install / "game/dota/steam.inf"
        path.write_text(path.read_text().replace("6999", "7000"))
    assert io.verify_identity(output, sha, repository_root=root)["verified"]
    with pytest.raises(ValueError):
        io.verify_identity(output, sha, repository_root=root, installation=install)


def test_no_overwrite(installed):
    root, install, output, _ = installed
    original = (output / "identity.json").read_bytes()
    with pytest.raises(ValueError, match="already exists"):
        io.publish_identity(install, output, repository_root=root)
    assert (output / "identity.json").read_bytes() == original


def test_post_read_installation_drift_prevents_publication(installed, monkeypatch, tmp_path):
    root, install, _, _ = installed
    actual = io.analyze_resources

    def drift(resources, notes):
        path = install / "game/dota/pak01_000.vpk"
        path.write_bytes(path.read_bytes() + b"changed")
        return actual(resources, notes)

    monkeypatch.setattr(io, "analyze_resources", drift)
    output = tmp_path / "must-not-publish"
    with pytest.raises(ValueError, match="changed before completion"):
        io.publish_identity(install, output, repository_root=root)
    assert not output.exists()


def test_bounded_hash_rejects_oversize(tmp_path):
    path = tmp_path / "archive"
    path.write_bytes(b"1234")
    with pytest.raises(ValueError, match="bound"):
        io._digest_file(path, limit=3)


@pytest.mark.parametrize("kind", ["symlink", "fifo"])
def test_hash_refuses_special_or_aliased_archive(tmp_path, kind):
    path = tmp_path / "archive"
    if kind == "symlink":
        target = tmp_path / "target"
        target.write_bytes(b"data")
        path.symlink_to(target)
    else:
        os.mkfifo(path)
    with pytest.raises(ValueError, match="regular"):
        io._digest_file(path)


@pytest.mark.parametrize("alias", [False, True])
def test_publication_cannot_write_inside_installation(installed, tmp_path, alias):
    root, install, _, _ = installed
    parent = install
    if alias:
        parent = tmp_path / "alias"
        parent.symlink_to(install, target_is_directory=True)
    output = parent / "accidental-output"
    with pytest.raises(ValueError, match="outside"):
        io.publish_identity(install, output, repository_root=root)
    assert not output.exists()


@pytest.mark.parametrize("kind", ["extra", "symlink", "fifo"])
def test_verification_rejects_unexpected_bundle_members(installed, tmp_path, kind):
    root, _, output, sha = installed
    path = output / "resources/extra"
    if kind == "extra":
        path.write_text("unverified")
    elif kind == "symlink":
        path.symlink_to(tmp_path / "absent")
    else:
        os.mkfifo(path)
    with pytest.raises(ValueError):
        io.verify_identity(output, sha, repository_root=root)


def write_semantic_vpk(install, resources, *, fault=None):
    """One preload-only member, one split member, and five embedded members."""
    groups = {}
    for name in io.RESOURCE_PATHS:
        parent, filename = name.rsplit("/", 1)
        groups.setdefault(parent, []).append(filename[:-4])
    tree = bytearray(b"txt\0")
    external, embedded = bytearray(b"unselected prefix"), bytearray()
    for parent, filenames in groups.items():
        tree.extend(parent.encode() + b"\0")
        for filename in filenames:
            name = f"{parent}/{filename}.txt"
            raw = resources[name]
            if name == semantics.UNITS:
                # 009 is exclusive to this member and intentionally never exists.
                preload, body, index, offset = raw, b"", 9, 0xFFFFFFF0
                if fault == "preload_crc":
                    preload = bytes([preload[0] ^ 1]) + preload[1:]
            elif name == semantics.IDS:
                preload, body, index, offset = raw[:19], raw[19:], 0, len(external)
                external.extend(body)
                if fault == "body_crc":
                    external[offset] ^= 1
                elif fault == "offset":
                    offset = len(external) + 1
            else:
                preload, body, index, offset = raw[:7], raw[7:], 0x7FFF, len(embedded)
                embedded.extend(body)
            tree.extend(filename.encode() + b"\0")
            tree.extend(
                struct.pack(
                    "<IHHIIH", zlib.crc32(raw), len(preload), index, offset, len(body), 65535
                )
            )
            tree.extend(preload)
        tree.extend(b"\0")
    tree.extend(b"\0\0")
    dota = install / "game/dota"
    (dota / "pak01_dir.vpk").write_bytes(
        struct.pack("<7I", 0x55AA1234, 2, len(tree), len(embedded), 0, 0, 0) + tree + embedded
    )
    (dota / "pak01_000.vpk").write_bytes(external)


@pytest.fixture
def semantic_installation(tmp_path):
    """Seven valid minimal resources, with the production analyzer left untouched."""
    install = tmp_path / "steamapps/common/dota 2 beta"
    dota = install / "game/dota"
    dota.mkdir(parents=True)
    (dota / "steam.inf").write_text("ClientVersion=6999\nServerVersion=6999\nappID=570\n")
    (install.parent.parent / "appmanifest_570.acf").write_text(
        '"AppState" { "appid" "570" "StateFlags" "4" "installdir" "dota 2 beta" '
        '"buildid" "27041011" }'
    )
    resources = make_resources()
    write_semantic_vpk(install, resources)
    # Bind the actual tested producer files and pinned notes, not fixture stand-ins.
    return Path(__file__).resolve().parents[1], install, resources


def test_real_analysis_publishes_preload_only_member_and_verifies_without_installation(
    semantic_installation, tmp_path
):
    root, install, resources = semantic_installation
    assert io.analyze_resources is semantics.analyze_resources
    assert not (install / "game/dota/pak01_009.vpk").exists()
    output = tmp_path / "capture-preload-r2"
    published = io.publish_identity(install, output, repository_root=root)
    packet = json.loads((output / "identity.json").read_bytes())
    provenance, analysis = packet["provenance"], packet["analysis"]
    assert provenance["archives"] == {
        "pak01_000.vpk": {
            "size": (install / "game/dota/pak01_000.vpk").stat().st_size,
            "sha256": digest((install / "game/dota/pak01_000.vpk").read_bytes()),
        }
    }
    preload = provenance["members"][semantics.UNITS]
    assert (preload["archive_index"], preload["offset"], preload["length"]) == (9, 0xFFFFFFF0, 0)
    assert preload["size"] == preload["preload_bytes"] == len(resources[semantics.UNITS])
    split = provenance["members"][semantics.IDS]
    assert split["preload_bytes"] == 19 and split["length"] > 0
    for name, raw in resources.items():
        assert (output / "resources" / name).read_bytes() == raw
        member = provenance["members"][name]
        assert member["size"] == member["preload_bytes"] + member["length"] == len(raw)
        assert (member["sha256"], member["crc32"]) == (digest(raw), zlib.crc32(raw))

    # A specific static interpretation must survive the full VPK-to-analysis path.
    bear = analysis["bear"]
    assert bear["ability_id_static_link_resolved"] is True
    assert bear["unit_ability_id"] == 1888
    assert bear["unit_ability_slot"]["value"] == semantics.BEAR
    assert bear["unit_ability_slot"]["kv_path"] == [
        "DOTAUnits",
        "npc_dota_lone_druid_bear1",
        "Ability4",
    ]
    assert all(packet[key] is False for key in io.GATES)
    assert all(analysis[key] is False for key in semantics.CLOSED)
    assert analysis["summary"]["runtime_events_verified"] == 0
    assert analysis["summary"]["formal_admitted_rows"] == 0
    assert (
        io.verify_identity(
            output, published["packet_sha256"], repository_root=root, installation=install
        )["live_installation_checked"]
        is True
    )

    install.rename(install.with_name("detached-installation"))
    assert not install.exists()
    assert io.verify_identity(output, published["packet_sha256"], repository_root=root) == {
        "verified": True,
        "resources": 7,
        "live_installation_checked": False,
    }


@pytest.mark.parametrize("fault", ["missing_body_volume", "offset", "preload_crc", "body_crc"])
def test_real_analysis_rejects_unreadable_members_before_publication(
    semantic_installation, tmp_path, fault
):
    root, install, resources = semantic_installation
    if fault == "missing_body_volume":
        archive = install / "game/dota/pak01_000.vpk"
        archive.rename(archive.with_suffix(".absent"))
        error, message = FileNotFoundError, "pak01_000"
    else:
        write_semantic_vpk(install, resources, fault=fault)
        error, message = ValueError, "exceeds selected chunk" if fault == "offset" else "CRC32"
    output = tmp_path / "must-not-publish"
    with pytest.raises(error, match=message):
        io.publish_identity(install, output, repository_root=root)
    assert not output.exists()


def test_real_analysis_rejects_published_member_tampering(semantic_installation, tmp_path):
    root, install, _ = semantic_installation
    output = tmp_path / "capture-preload-r2"
    published = io.publish_identity(install, output, repository_root=root)
    path = output / "resources" / semantics.UNITS
    path.write_bytes(path.read_bytes().replace(b'"Ability4"', b'"Ability5"'))
    with pytest.raises(ValueError, match="resource digest mismatch"):
        io.verify_identity(output, published["packet_sha256"], repository_root=root)


@pytest.mark.parametrize("fault", ["missing_archive", "offset", "preload_crc", "size"])
def test_real_analysis_offline_manifest_retains_integrity_checks(
    semantic_installation, tmp_path, fault
):
    root, install, _ = semantic_installation
    output = tmp_path / "capture-preload-r2"
    io.publish_identity(install, output, repository_root=root)
    path = output / "identity.json"
    packet = json.loads(path.read_bytes())
    provenance = packet["provenance"]
    if fault == "missing_archive":
        provenance["archives"].clear()
        message = "Missing selected archive"
    elif fault == "offset":
        provenance["members"][semantics.IDS]["offset"] = provenance["archives"]["pak01_000.vpk"][
            "size"
        ]
        message = "exceeds archive"
    elif fault == "preload_crc":
        provenance["members"][semantics.UNITS]["crc32"] ^= 1
        message = "size/CRC mismatch"
    else:
        provenance["members"][semantics.UNITS]["preload_bytes"] -= 1
        message = "size/CRC mismatch"
    raw = json.dumps(packet).encode()
    path.write_bytes(raw)
    with pytest.raises(ValueError, match=message):
        io.verify_identity(output, digest(raw), repository_root=root)


def test_real_analysis_retains_full_dependent_archive_digest(semantic_installation, tmp_path):
    root, install, _ = semantic_installation
    output = tmp_path / "capture-preload-r2"
    published = io.publish_identity(install, output, repository_root=root)
    archive = install / "game/dota/pak01_000.vpk"
    raw = bytearray(archive.read_bytes())
    raw[0] ^= 1  # Outside the selected member, so its CRC and SHA remain unchanged.
    archive.write_bytes(raw)
    assert io.verify_identity(output, published["packet_sha256"], repository_root=root)["verified"]
    with pytest.raises(ValueError, match="Installed resources differ"):
        io.verify_identity(
            output, published["packet_sha256"], repository_root=root, installation=install
        )
