"""Inspect pinned patch sources and queue every candidate fact for explicit review.

Byte/JSON differences and direct identifier links are evidence inventories, not
mechanics approval or proof that an unversioned datafeed matches a client build.
"""

import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

from dota_items.data.mechanics_candidate import verify_mechanics_candidate
from dota_items.data.patch_asset_evidence import EvidencePins, decode_json, validate_ref
from dota_items.data.source_io import read_source_bytes

SCHEMA = "patch-source-delta-spec/1"
CAPABILITIES = {
    "source_inspection": True,
    "mechanics_admission": False,
    "action_review": False,
    "training": False,
}
PRODUCERS = (
    "src/dota_items/data/source_io.py",
    "src/dota_items/data/patch_asset_evidence.py",
    "src/dota_items/data/mechanics_candidate.py",
    "src/dota_items/storage.py",
)
GROUPS = {"heroes", "items", "game_scripts", "item_scripts", "neutral_scripts"}

SOURCE_PATH = "src/dota_items/data/patch_source_delta.py"
BASELINE_REGISTRY = {
    "path": "knowledge/hero-capabilities/versions/7.42/hero-registry.json",
    "sha256": "c131eee765c2dc1e04001b78ebf5e0f730ca0b70bab10fafb16ccbc120d16856",
}
# Explicit historical registration, not an inference from an unversioned API.
BASELINE_MANIFESTS = {
    "heroes": {
        "path": "knowledge/hero-capabilities/snapshots/2026-11-19/manifest.json",
        "sha256": "3a41e553664ba5a1e23164954b5b3692efc33dd1faaf1b1dd33d91859e340dea",
    },
    "items": {
        "path": "knowledge/items/sources/itemdata-english-2026-11-19/manifest.json",
        "sha256": "a34c2a6da78123b701d007a63e3db94161c8d034f163a3375d56a8a50a7a5741",
    },
    "game_scripts": {
        "path": "knowledge/game-files/snapshots/2026-11-19/manifest.json",
        "sha256": "b1a2da35af150e250ed9bed1282d8fac4629da73644d60c8a163d98d1ae4fc20",
    },
    "item_scripts": {
        "path": "knowledge/game-files/snapshots/2026-11-19-items/manifest.json",
        "sha256": "dc29cba5da3f18e7c48ee9a5c5c29b86e60ca7e9bb1c3c37d977a911e80d7d5e",
    },
    "neutral_scripts": {
        "path": "knowledge/game-files/snapshots/2026-11-19-neutral/manifest.json",
        "sha256": "caee091bb6a5a530142bd75a1b22cc1185e87f6876e45c1c72085d8210ea818e",
    },
}


def canonical_sha(value):
    raw = json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _path(root, name):
    if (
        not isinstance(name, str)
        or not name
        or "\\" in name
        or PurePosixPath(name).is_absolute()
        or str(PurePosixPath(name)) != name
        or any(part in {".", ".."} for part in PurePosixPath(name).parts)
    ):
        raise ValueError("Expected a canonical relative source path")
    path = root / name
    if path.resolve() != path or path.is_symlink():
        raise ValueError("Source symbolic links are not permitted")
    return path


def _inventory(root):
    result = set()
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("Source inventory contains a symbolic link")
        if path.is_file():
            result.add(path.relative_to(root).as_posix())
        elif not path.is_dir():
            raise ValueError("Source inventory contains a nonregular entry")
    return result


class SourceDeltaPins(EvidencePins):
    """Also recheck directory membership before the caller publishes output."""

    def __init__(self):
        super().__init__()
        self.directories = {}

    def remember_directory(self, root, expected):
        if _inventory(root) != expected:
            raise ValueError("Source directory inventory differs from manifest")
        if root in self.directories and self.directories[root] != expected:
            raise ValueError("Conflicting source directory inventories")
        self.directories[root] = set(expected)

    def verify(self):
        super().verify()
        for root, expected in self.directories.items():
            if _inventory(root) != expected:
                raise ValueError("Source directory inventory changed before publication")


def _bytes(ref, pins):
    path = validate_ref(ref)
    raw = read_source_bytes(path)
    if hashlib.sha256(raw).hexdigest() != ref["sha256"]:
        raise ValueError("Source digest mismatch")
    pins.add(ref)
    return raw


def _hero_collection(manifest, payloads):
    def rows(value):
        try:
            result = value["result"]["data"]["heroes"]
        except (KeyError, TypeError) as error:
            raise ValueError("Hero response envelope missing") from error
        if not isinstance(result, list) or any(not isinstance(row, dict) for row in result):
            raise ValueError("Invalid hero response collection")
        identities = {}
        for row in result:
            identifier, name = row.get("id"), row.get("name")
            if (
                type(identifier) is not int
                or identifier <= 0
                or identifier in identities
                or not isinstance(name, str)
                or not name.startswith("npc_dota_hero_")
            ):
                raise ValueError("Duplicate or invalid hero response identity")
            identities[identifier] = name
        return identities

    lists = []
    expected = set()
    for language in ("english", "schinese"):
        name = f"sources/herolist-{language}.json"
        if name not in payloads:
            raise ValueError("Both language hero lists are required")
        identities = rows(payloads[name]["json"])
        lists.append(identities)
        expected.add(name)
        for identifier, npc_name in identities.items():
            detail = f"sources/hero-{identifier}-{language}.json"
            expected.add(detail)
            if detail not in payloads or rows(payloads[detail]["json"]) != {identifier: npc_name}:
                raise ValueError("Hero detail identity or bilingual coverage differs")
    if (
        lists[0] != lists[1]
        or type(manifest.get("heroes")) is not int
        or manifest["heroes"] != len(lists[0])
        or not lists[0]
        or set(payloads) != expected
    ):
        raise ValueError("Hero lists, count or complete bilingual inventory differ")
    return len(lists[0])


def _item_collection(manifest, payloads):
    aggregate = payloads.get("items.json", {}).get("json")
    if (
        not isinstance(aggregate, dict)
        or not aggregate
        or type(manifest.get("items")) is not int
        or manifest["items"] != len(aggregate)
    ):
        raise ValueError("Selected item count differs from aggregate")

    def response(name, key):
        try:
            rows = payloads[name]["json"]["result"]["data"][key]
        except (KeyError, TypeError) as error:
            raise ValueError("Item response envelope missing") from error
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError("Invalid item response collection")
        return rows

    selected, identifiers = {}, set()
    catalog_name = "sources/itemlist-english.json"
    for record in manifest["records"]:
        name = record["file"]
        if name == "catalog-probe.json":
            probe = payloads[name]["json"]
            catalog_payload = payloads.get(catalog_name)
            if (
                "subject" in record
                or "item_id" in record
                or not isinstance(probe, dict)
                or catalog_payload is None
                or probe.get("file") != catalog_name
                or probe.get("sha256") != catalog_payload["ref"]["sha256"]
                or type(probe.get("bytes")) is not int
                or probe["bytes"] != len(catalog_payload["raw"])
                or type(probe.get("status")) is not int
                or probe["status"] != 200
                or probe.get("valid_json") is not True
            ):
                raise ValueError("Item catalog probe metadata differs from pinned response")
            continue
        if name in {"items.json", catalog_name}:
            if "subject" in record or "item_id" in record:
                raise ValueError("Aggregate/catalog record cannot declare a selected item")
            continue
        subject, identifier = record.get("subject"), record.get("item_id")
        if (
            not isinstance(subject, str)
            or not subject
            or subject in selected
            or type(identifier) is not int
            or identifier <= 0
            or identifier in identifiers
        ):
            raise ValueError("Missing or duplicate selected item subject/ID")
        rows = response(name, "items")
        if (
            len(rows) != 1
            or type(rows[0].get("id")) is not int
            or rows[0]["id"] != identifier
            or rows[0].get("name") != "item_" + subject
            or rows[0].get("is_item") is not True
        ):
            raise ValueError("Selected item response identity differs from record")
        if subject not in aggregate or canonical_sha(aggregate[subject]) != canonical_sha(rows[0]):
            raise ValueError("Selected item aggregate differs from complete raw object")
        selected[subject] = identifier
        identifiers.add(identifier)
    if set(selected) != set(aggregate):
        raise ValueError("Selected item records do not cover aggregate subjects")

    catalog = None
    if catalog_name in payloads:
        catalog, names = {}, set()
        for row in response(catalog_name, "itemabilities"):
            identifier, name = row.get("id"), row.get("name")
            if (
                type(identifier) is not int
                or identifier <= 0
                or identifier in catalog
                or not isinstance(name, str)
                or not name.startswith("item_")
                or len(name) == len("item_")
                or name in names
            ):
                raise ValueError("Duplicate or invalid item catalog identity")
            catalog[identifier] = name
            names.add(name)
        if any(
            catalog.get(identifier) != "item_" + subject for subject, identifier in selected.items()
        ):
            raise ValueError("Selected item identity conflicts with catalog")
    return {
        "selected_detail_count": len(selected),
        "catalog_item_count": None if catalog is None else len(catalog),
        "aggregate_matches_complete_detail_objects": True,
        "selection_scope": "explicit_selected_subjects",
        "full_item_detail_inventory_verified": False,
    }


def _manifest(ref, patch, pins, group):
    manifest = pins.read(ref)
    if not isinstance(manifest, dict):
        raise ValueError("Expected a source manifest object")
    for key in ("target_patch", "source_patch", "exact_patch"):
        if manifest.get(key) is not None and manifest[key] != patch:
            raise ValueError("Source manifest patch differs from requested patch")
    root = validate_ref(ref).parent
    records = manifest.get("records")
    if not isinstance(records, list) or not records:
        raise ValueError("Source records must be a nonempty list")
    schemas = {
        "heroes": {"hero-source-manifest/2"},
        "items": {"item-sources/1", "selected-item-source-manifest/1"},
        "game_scripts": {"game-files-manifest/1"},
        "item_scripts": {"game-files-manifest/1"},
        "neutral_scripts": {"game-files-manifest/1"},
    }
    if manifest.get("schema") not in schemas[group]:
        raise ValueError("Source schema does not match its declared group")
    legacy = manifest.get("schema") == "item-sources/1"
    if legacy:
        names = [row.get("subject") for row in records if isinstance(row, dict)]
        if (
            len(names) != len(records)
            or any(not isinstance(name, str) or not name for name in names)
            or len(set(names)) != len(names)
            or type(manifest.get("items")) is not int
            or manifest["items"] != len(names)
            or any(
                not isinstance(row.get("sha256"), str)
                or re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) is None
                for row in records
            )
        ):
            raise ValueError("Legacy item subject inventory differs")
        payload_records = [{"file": "items.json", "sha256": manifest.get("sha256")}]
    else:
        if manifest.get("schema") not in {
            "hero-source-manifest/2",
            "game-files-manifest/1",
            "selected-item-source-manifest/1",
        }:
            raise ValueError("Unsupported source manifest schema")
        payload_records = records
    payloads = {}
    for record in payload_records:
        if not isinstance(record, dict):
            raise ValueError("Invalid source record")
        name = record.get("file")
        path = _path(root, name)
        if name in payloads or path == Path(ref["path"]):
            raise ValueError("Duplicate or self-referential source record")
        file_ref = {"path": str(path), "sha256": record.get("sha256")}
        raw = _bytes(file_ref, pins)
        if "bytes" in record and (type(record["bytes"]) is not int or record["bytes"] != len(raw)):
            raise ValueError("Source byte length differs from manifest")
        value = decode_json(raw) if path.suffix == ".json" else None
        payloads[name] = {"ref": file_ref, "raw": raw, "json": value}
    pins.remember_directory(root, set(payloads) | {Path(ref["path"]).name})
    if legacy and (
        not isinstance(payloads["items.json"]["json"], dict)
        or set(payloads["items.json"]["json"]) != set(names)
    ):
        raise ValueError("Legacy item aggregate subjects differ from manifest")
    hero_count = _hero_collection(manifest, payloads) if group == "heroes" else None
    items = (
        _item_collection(manifest, payloads)
        if manifest["schema"] == "selected-item-source-manifest/1"
        else None
    )
    return {
        "selected_item_collection": items,
        "manifest": ref,
        "verified_bilingual_hero_count": hero_count,
        "schema": manifest["schema"],
        "declared_source_patch": manifest.get("source_patch"),
        "declared_target_patch": manifest.get("target_patch"),
        "exact_build_certified": False,
        "payload_count": len(payloads),
        "historical_response_hashes_verified": False if legacy else None,
        "limitation": (
            "Legacy response bodies absent; aggregate bytes and subject inventory verified."
            if legacy
            else "Pinned bytes do not independently certify an exact installed client build."
        ),
    }, payloads


def _pointer(path, key):
    return path + "/" + str(key).replace("~", "~0").replace("/", "~1")


def json_changes(old, new, path=""):
    """Compare every JSON member and ordered array element, retaining changed values."""
    if type(old) is not type(new):
        return [{"pointer": path, "change": "replaced", "old": old, "new": new}]
    if isinstance(old, dict):
        rows = []
        for key in sorted(set(old) | set(new)):
            pointer = _pointer(path, key)
            if key not in old:
                rows.append({"pointer": pointer, "change": "added", "new": new[key]})
            elif key not in new:
                rows.append({"pointer": pointer, "change": "deleted", "old": old[key]})
            else:
                rows.extend(json_changes(old[key], new[key], pointer))
        return rows
    if isinstance(old, list):
        rows = []
        for i in range(max(len(old), len(new))):
            pointer = _pointer(path, i)
            if i >= len(old):
                rows.append({"pointer": pointer, "change": "added", "new": new[i]})
            elif i >= len(new):
                rows.append({"pointer": pointer, "change": "deleted", "old": old[i]})
            else:
                rows.extend(json_changes(old[i], new[i], pointer))
        return rows
    return [] if old == new else [{"pointer": path, "change": "replaced", "old": old, "new": new}]


def _compare(old, new):
    rows = []
    for name in sorted(set(old) | set(new)):
        left, right = old.get(name), new.get(name)
        status = (
            "added"
            if left is None
            else "deleted"
            if right is None
            else ("equal" if left["raw"] == right["raw"] else "different")
        )
        row = {
            "file": name,
            "bytes_status": status,
            "old": None if left is None else left["ref"],
            "new": None if right is None else right["ref"],
        }
        if name.endswith(".json"):
            if left is None:
                changes = [{"pointer": "", "change": "added", "new": right["json"]}]
            elif right is None:
                changes = [{"pointer": "", "change": "deleted", "old": left["json"]}]
            else:
                changes = json_changes(left["json"], right["json"])
            row.update(json_changes=changes, json_semantically_equal=not changes)
        elif status != "equal":
            # Preserve KV as original text, including duplicate keys and ordering.
            row["raw_text"] = {
                "old": None if left is None else left["raw"].decode("utf-8"),
                "new": None if right is None else right["raw"].decode("utf-8"),
            }
        rows.append(row)
    return {"counts": dict(Counter(row["bytes_status"] for row in rows)), "files": rows}


def _identities(registry, item_registry, payloads):
    heroes, abilities, items = defaultdict(set), defaultdict(set), defaultdict(set)

    def add(index, identifier, name):
        if type(identifier) is int and identifier > 0 and isinstance(name, str) and name:
            index[identifier].add(name)

    for hero in registry.get("heroes", []):
        add(heroes, hero.get("hero_id"), hero.get("npc_name"))
        for ability in hero.get("abilities", []):
            add(abilities, ability.get("id"), ability.get("name"))
    for subject, item in item_registry.get("items", {}).items():
        add(items, item.get("id"), subject)

    def visit(value):
        if isinstance(value, dict):
            for hero in value.get("heroes", []) if isinstance(value.get("heroes"), list) else []:
                if isinstance(hero, dict):
                    add(heroes, hero.get("id"), hero.get("name"))
            for ability in (
                value.get("abilities", []) if isinstance(value.get("abilities"), list) else []
            ):
                if isinstance(ability, dict):
                    add(abilities, ability.get("id"), ability.get("name"))
            for item in (
                value.get("itemabilities", [])
                if isinstance(value.get("itemabilities"), list)
                else []
            ):
                if isinstance(item, dict):
                    name = item.get("name")
                    if isinstance(name, str) and name.startswith("item_"):
                        add(items, item.get("id"), name.removeprefix("item_"))
            if value.get("is_item") is True:
                name = value.get("name")
                if isinstance(name, str) and name.startswith("item_"):
                    add(items, value.get("id"), name.removeprefix("item_"))
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    for files in payloads:
        for payload in files.values():
            visit(payload["json"])
    return heroes, abilities, items


def _notes(patchnotes, identities):
    heroes, abilities, items = identities
    result = []

    def visit(value, pointer="", context=None):
        context = dict(context or {})
        if isinstance(value, dict):
            context.update(
                {
                    key: value[key]
                    for key in ("hero_id", "ability_id", "name", "title")
                    if key in value
                }
            )
            for key in ("hero_id", "ability_id"):
                if key in context and (type(context[key]) is not int or context[key] <= 0):
                    raise ValueError("Patchnote identity must be a positive integer")
            if "note" in value:
                if not isinstance(value["note"], str):
                    raise ValueError("Official note must be text")
                if "ability_id" in context and pointer.startswith(("/items/", "/neutral_items/")):
                    names = items.get(context["ability_id"], set())
                elif "ability_id" in context and pointer.startswith("/heroes/"):
                    names = abilities.get(context["ability_id"], set())
                elif "hero_id" in context and pointer.startswith("/heroes/"):
                    names = heroes.get(context["hero_id"], set())
                else:
                    names = set()
                result.append(
                    {
                        "pointer": _pointer(pointer, "note"),
                        "note": value["note"],
                        "context": context,
                        "direct_subjects": sorted(names) if len(names) == 1 else [],
                        "identity_status": "direct"
                        if len(names) == 1
                        else "ambiguous"
                        if names
                        else "unresolved",
                        "admission": False,
                    }
                )
            for key, child in value.items():
                visit(child, _pointer(pointer, key), context)
        elif isinstance(value, list):
            for i, child in enumerate(value):
                visit(child, _pointer(pointer, i), context)

    visit(patchnotes)
    return result


def build_delta(spec, *, repository_root):
    """Return source inspection document, publication pins, and verified old candidate."""
    if (
        not isinstance(spec, dict)
        or set(spec)
        != {"schema", "baseline_patch", "target_patch", "candidate", "patchnotes", "sources"}
        or spec.get("schema") != SCHEMA
    ):
        raise ValueError("Unsupported patch-source delta spec")
    if (spec["baseline_patch"], spec["target_patch"]) != ("7.42", "7.42a"):
        raise ValueError("Only the explicit 7.42 to 7.42a transition is supported")
    candidate_ref = spec["candidate"]
    if not isinstance(candidate_ref, dict) or set(candidate_ref) != {"root", "manifest_sha256"}:
        raise ValueError("Explicit candidate root and manifest SHA required")
    root, repository = Path(candidate_ref["root"]), Path(repository_root)
    if not root.is_absolute() or root.resolve() != root or repository.resolve() != repository:
        raise ValueError("Candidate and repository roots must be canonical absolute paths")
    sources = spec["sources"]
    if (
        not isinstance(sources, dict)
        or not {"heroes", "items", "game_scripts"} <= set(sources) <= GROUPS
    ):
        raise ValueError("Explicit hero, item and game-script source pairs required")
    pins = SourceDeltaPins()
    candidate = verify_mechanics_candidate(
        root,
        expected_manifest_sha256=candidate_ref["manifest_sha256"],
        expected_patch=spec["baseline_patch"],
        repository_root=repository,
    )
    summary = candidate.summary()
    manifest = pins.read(summary["manifest"])
    for kind, base in (("inputs", repository), ("producer", repository), ("outputs", root)):
        for name, digest in summary["evidence"][kind].items():
            ref = {"path": str(_path(base, name)), "sha256": digest}
            raw = _bytes(ref, pins)
            if name.endswith(".json"):
                decode_json(raw)
    facts_name = f"facts-v{summary['build']['version']}.json"
    facts = pins.read(
        {"path": str(root / facts_name), "sha256": summary["evidence"]["outputs"][facts_name]}
    )
    build = manifest["build_spec"]
    expected_registry = BASELINE_REGISTRY["path"]
    if (
        build["registry"] != expected_registry
        or summary["evidence"]["inputs"].get(expected_registry) != BASELINE_REGISTRY["sha256"]
    ):
        raise ValueError("Candidate is not bound to the registered 7.42 source registry")
    registry = pins.read(
        {
            "path": str(repository / build["registry"]),
            "sha256": summary["evidence"]["inputs"][build["registry"]],
        }
    )
    item_registry = {}
    if "item_registry" in build:
        name = build["item_registry"]
        item_registry = pins.read(
            {"path": str(repository / name), "sha256": summary["evidence"]["inputs"][name]}
        )
    patchnotes = pins.read(spec["patchnotes"])
    if (
        not isinstance(patchnotes, dict)
        or patchnotes.get("success") is not True
        or any(
            patchnotes.get(key) != spec["target_patch"] for key in ("patch_number", "patch_name")
        )
    ):
        raise ValueError("Official patchnotes exact patch identity differs")
    comparisons, payloads = {}, []
    for group, pair in sorted(sources.items()):
        if not isinstance(pair, dict) or set(pair) != {"old", "new"}:
            raise ValueError("Each source group requires explicit old/new manifest refs")
        registered = BASELINE_MANIFESTS[group]
        expected_ref = {
            "path": str(_path(repository, registered["path"])),
            "sha256": registered["sha256"],
        }
        if pair["old"] != expected_ref:
            raise ValueError("Old source manifest is outside the registered 7.42 baseline")
        old_meta, old = _manifest(pair["old"], spec["baseline_patch"], pins, group)
        new_meta, new = _manifest(pair["new"], spec["target_patch"], pins, group)
        comparisons[group] = {"old": old_meta, "new": new_meta, **_compare(old, new)}
        payloads.extend((old, new))
    notes = _notes(patchnotes, _identities(registry, item_registry, payloads))
    by_subject = defaultdict(list)
    unresolved = []
    for note in notes:
        for subject in note["direct_subjects"]:
            by_subject[subject].append(note["pointer"])
        if not note["direct_subjects"]:
            unresolved.append(note["pointer"])
    rows = [
        {
            "review_id": row["review_id"],
            "subject": row.get("subject"),
            "canonical_sha256": canonical_sha(row),
            "baseline_decision": row["decision"],
            "direct_note_pointers": by_subject.get(row.get("subject"), []),
            "review_status": "pending",
            "admitted": False,
            "unresolved_notes_require_review": bool(unresolved),
        }
        for row in facts["rows"]
    ]
    for path in PRODUCERS:
        pins.track(repository / path)
    producer = _path(repository, SOURCE_PATH)
    if read_source_bytes(producer) != read_source_bytes(Path(__file__).resolve()):
        raise ValueError("Loaded delta producer differs from repository source")
    pins.track(producer)
    doc = {
        "schema": "patch-source-delta/1",
        "spec": spec,
        "spec_canonical_sha256": canonical_sha(spec),
        "baseline_source_registration": "registered-742-source-baseline/1",
        "omitted_registered_source_groups": sorted(GROUPS - set(sources)),
        "baseline_candidate": summary,
        "target_patch": spec["target_patch"],
        "capabilities": dict(CAPABILITIES),
        "source_comparisons": comparisons,
        "official_notes": notes,
        "unresolved_note_pointers": unresolved,
        "review_queue": rows,
        "counts": {
            "official_notes": len(notes),
            "candidate_rows": len(rows),
            "directly_touched_rows": sum(bool(row["direct_note_pointers"]) for row in rows),
            "admitted_rows": 0,
        },
        "limitations": [
            "All candidate rows remain pending, including rows without a direct patch-note link.",
            "Global rules and unmapped names/IDs remain pending; no text-based identity guesses.",
            "Byte identity and JSON equality do not certify build compatibility or mechanics.",
        ],
    }
    candidate.verify_unchanged()
    pins.verify()
    return doc, pins, candidate
