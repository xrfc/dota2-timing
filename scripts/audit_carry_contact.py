"""Audit the pinned Gem protobuf schemas for native attack-to-damage attribution keys.

Run with the same compat-v1 PYTHONPATH as capture. Use --verify for a read-only
comparison with a previously published report. A changed schema requires review.
"""

import argparse
import ast
import hashlib
import json
import re
from pathlib import Path

from dota_items.sources.gem_camp_evidence import verify_compatibility
from dota_items.storage import digest, json_bytes
from dota_items.workflow.replay_collection import write_new

OUTPUT = (
    Path(__file__).resolve().parents[1] / "data/carry-calibration-004/protobuf-capabilities.json"
)
ENDPOINTS = (
    "CMsgDOTACombatLogEntry",
    "CDOTAUserMsg_CombatLogBulkData",
    "CDOTAUserMsg_DamageReport",
    "CDOTAUserMsg_KillcamDamageTaken",
    "CDOTAUserMsg_OverheadEvent",
    "CDOTAUserMsg_TE_DotaBloodImpact",
    "CDOTAUserMsg_UnitEvent",
    "CDOTAUserMsg_UnitEvent.BloodImpact",
)
# Each fingerprint covers a serialized DescriptorProto, including nested messages.
REVIEWED = {
    "CDOTAUserMsg_CombatLogBulkData": (
        "80b8ab31416945a559ffda05a7ad50874615f26c3b3715cea46e7a91351e47c0"
    ),
    "CDOTAUserMsg_CreateLinearProjectile": (
        "1f4143a5fcd3e3ad4c3e081a169dcfb05d18c722096f8527df10803d8a040756"
    ),
    "CDOTAUserMsg_DamageReport": (
        "940f7f98d412965d393d003ca79b5c8718d3b04ea8fab470ea24ff14ba1f1642"
    ),
    "CDOTAUserMsg_DestroyLinearProjectile": (
        "cc00255b11534a0755d5fbfde8429b172b99ae420e8a200a404e72b638a98197"
    ),
    "CDOTAUserMsg_DodgeTrackingProjectiles": (
        "94457358f492574bf6a57f3cbec2589501147b18ee6bd00bffd939862b309509"
    ),
    "CDOTAUserMsg_KillcamDamageTaken": (
        "822012888867d653ed6436a148cfcd5b8117967a12ade8f16562cc2c3096cb6f"
    ),
    "CDOTAUserMsg_MarsArenaOfBloodAttack": (
        "8e86aa7deda44ad7da859bee1ca01ffda10cfa38569e401168e82393dfcfb01d"
    ),
    "CDOTAUserMsg_OverheadEvent": (
        "0878e5002057d8bee10273860965fa93a0d6413b1351bea759af172b4d68bcef"
    ),
    "CDOTAUserMsg_TE_DestroyProjectile": (
        "8966d4f0d069169a75d3c4a40e4b2cbebf1eeaf54cfc214b5079093c0ad81e9c"
    ),
    "CDOTAUserMsg_TE_DotaBloodImpact": (
        "0980c36962ba6ccfa6ffb791301fead45747a0af54e3c48324f66c22ab8d6de7"
    ),
    "CDOTAUserMsg_TE_Projectile": (
        "ec86c1cd1fd7716b20d679242f022e524a735c308f43b6ac6608977810741d67"
    ),
    "CDOTAUserMsg_TE_ProjectileLoc": (
        "ea89ccc03c52bb9585c8e56c1c1b447fb3bfc014e9fac9a3b119f3c028882816"
    ),
    "CDOTAUserMsg_UnitEvent": ("3a9ebb1b5b49b3a88db9168e5d15beb2b74f3de8197645f90f301d9c5861baec"),
    "CDOTAUserMsg_UnitEvent.BloodImpact": (
        "e488f23ab27aa43fed28f95628fcddbcebb697678019ea0d8bc87e31c7e0fccc"
    ),
    "CMsgDOTACombatLogEntry": ("3ed6ba62d2341495443facdb5bf57796a3010db32215a73bb6bd5ad6e979ba81"),
    "CMsgSource1LegacyGameEvent": (
        "51303351eef1d01be8135e473599f27d651c13768f90e5c8c52198a5895a88d4"
    ),
    "CUserMsg_ParticleManager": (
        "643fca19f49f1b319df86aa7ea6b5a032b31607a9c3289b856b2aa2a2504eb6c"
    ),
}
REVIEWED_ENUM = "1df47ec9c5311a53c23cc13c58f7ab20c13e72006cba144367f1f42e9a93aa68"
IDENTITY_FIELD = re.compile(
    r"^handle$|attack_?record|attack_?(?:event_?)?id(?:entifier)?$|projectile_?(?:id|handle)$",
    re.I,
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def generated_descriptors(package):
    """Read descriptors independently to avoid collisions in protobuf's default pool."""
    files = {}
    for path in sorted(package.rglob("*_pb2.py")):
        payloads = [
            node.args[0].value
            for node in ast.walk(ast.parse(path.read_bytes()))
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "AddSerializedFile"
            and len(node.args) == 1
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, bytes)
        ]
        if len(payloads) != 1:
            raise ValueError(f"Review required for descriptor encoding in {path.name}")
        files[path.relative_to(package).as_posix()] = payloads[0]
    return files


def _messages(prefix, descriptors):
    for desc in descriptors:
        name = f"{prefix}.{desc.name}" if prefix else desc.name
        yield name, desc
        yield from _messages(name, desc.nested_type)


def descriptor_inventory(files):
    from google.protobuf.descriptor_pb2 import FieldDescriptorProto, FileDescriptorProto

    messages, collisions, hashes, enums = {}, {}, {}, {}
    total = 0
    for relative, raw in sorted(files.items()):
        fd = FileDescriptorProto.FromString(raw)
        hashes[relative] = sha(raw)
        if fd.name == "dota_usermessages.proto":
            for e in fd.enum_type:
                if any(v.name == "DOTA_UM_TE_Projectile" for v in e.value):
                    if enums:
                        raise ValueError("Review required for ambiguous Dota user message enum")
                    enums = {v.name: v.number for v in e.value}
        for name, d in _messages(fd.package, fd.message_type):
            total += 1
            if name in messages:
                collisions.setdefault(name, [messages[name]["file"]]).append(fd.name)
                continue
            messages[name] = {
                "file": fd.name,
                "wire_sha256": sha(d.SerializeToString(deterministic=True)),
                "fields": [
                    {
                        "name": f.name,
                        "number": f.number,
                        "type": FieldDescriptorProto.Type.Name(f.type),
                        "label": FieldDescriptorProto.Label.Name(f.label),
                        "type_name": f.type_name,
                    }
                    for f in d.field
                ],
            }
    return {
        "messages": messages,
        "collisions": collisions,
        "file_count": len(files),
        "message_count": total,
        "inventory_sha256": digest(hashes),
        "message_enum": enums,
    }


def inspect_inventory(inv, expected, endpoint_names):
    """A named key is a candidate for review. The complete schema digest catches unnamed changes."""
    names = sorted(set(expected).union(endpoint_names))
    considered = {n: inv["messages"][n] for n in names if n in inv["messages"]}
    missing = sorted(set(names) - set(considered))
    changed = [
        n for n, r in considered.items() if n not in expected or r["wire_sha256"] != expected[n]
    ]
    ambiguous = sorted(set(names).intersection(inv["collisions"]))
    endpoint_fields = {
        n: [f["name"] for f in considered[n]["fields"] if IDENTITY_FIELD.search(f["name"])]
        for n in sorted(endpoint_names)
        if n in considered
    }
    field_count = sum(len(fs) for fs in endpoint_fields.values())
    return {
        "status": "review_required"
        if missing or changed or ambiguous or field_count
        else "absence_verified",
        "enumerated_message_types": names,
        "missing_messages": missing,
        "changed_messages": changed,
        "ambiguous_messages": ambiguous,
        "endpoint_message_types": sorted(endpoint_names),
        "endpoint_identity_fields": endpoint_fields,
        "endpoint_identity_field_count": field_count,
        "schema_sha256": digest({n: r["wire_sha256"] for n, r in considered.items()}),
    }


def build_report():
    import gem
    import gem.proto

    package = Path(gem.__file__).resolve().parent
    problems = []
    try:
        manifest = verify_compatibility(package)
    except ValueError as error:
        manifest = None
        problems.append(str(error))
    inventory = descriptor_inventory(
        generated_descriptors(Path(gem.proto.__file__).resolve().parent)
    )
    summary = inspect_inventory(inventory, REVIEWED, ENDPOINTS)
    enums = inventory["message_enum"]
    enum_hash = digest(enums)
    if enum_hash != REVIEWED_ENUM:
        problems.append("Dota user message enum differs from the reviewed registration")
    if problems:
        summary["status"] = "review_required"
    # Enum identity includes every member, including any newly introduced native event family.
    summary.update(
        message_type_ids={
            k: v
            for k, v in enums.items()
            if k.replace("DOTA_UM_", "CDOTAUserMsg_") in REVIEWED
            or k in ("DOTA_UM_CombatLogData", "DOTA_UM_CombatLogDataHLTV")
        },
        message_enum_sha256=enum_hash,
        inventory_sha256=inventory["inventory_sha256"],
        compatibility_manifest_sha256=manifest,
        review_reasons=problems,
        proto_files=inventory["file_count"],
        messages_including_nested=inventory["message_count"],
    )
    return {
        "schema": "carry-contact-protobuf-capabilities/1",
        "summary": summary,
        "reviewed_descriptors": {n: inventory["messages"].get(n) for n in sorted(REVIEWED)},
        "scope": "Pinned static message definitions. Combat damage names unit types and records "
        "amount and remaining HP. Blood effects name their target. Projectile destruction carries "
        "a launch handle and lacks a damage amount or impact cause.",
        "legacy_entity_hurt": "Defined by each demo's game event list. Static protobuf descriptors "
        "cannot verify its runtime keys or event occurrences.",
    }


def publish(report, out, verify=False):
    path = Path(out)
    if verify:
        if path.read_bytes() != json_bytes(report):
            raise ValueError("Existing capability report differs from the recomputed report")
    else:
        write_new(path, report)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Read and verify an existing report")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    report = build_report()
    print(json.dumps(report["summary"], sort_keys=True))
    if report["summary"]["status"] != "absence_verified":
        raise SystemExit("Review required before publishing the native contact capability report")
    publish(report, args.output, args.verify)


if __name__ == "__main__":
    main()
