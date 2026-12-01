"""Pinned upstream map supplements for review; never a replacement runtime map."""

import hashlib
import io
import json
import math
import zipfile
from collections import Counter
from copy import deepcopy
from pathlib import Path

from dota_items.data.map_snapshot import FILES, verify_map_snapshot
from dota_items.data.patch_asset_evidence import EvidencePins, decode_json, validate_ref
from dota_items.data.source_io import read_source_bytes
from dota_items.data.tree_identity import parse_tree_export, reconcile_tree_identity

COMMIT = "2376f9770e8365318fb94231bf1a36c82636acbb"
REPOSITORY = "leamare/dota-map-coordinates"
LOCAL_MANIFEST_SHA256 = "35ce2b5e18a20269fc4e8fbbb9d7bb0a5e4133fc9672d392400e98b1d39a0f7d"
TREE_ZIP_SHA256 = "9484f2b04f46b58c2544581ac3f175b6176349b598fd823aac5da920f1b46f93"
# Select only these registered data/ files. Root mapdata.json is an unchanged
# historical table and is deliberately not an input.
UPSTREAM_FILES = {
    "elevationdata.json": (
        "56916ceed3e731a14e8dbf96dfbd60f829790cb9a757f42b54d08be054b0c6d2",
        "85369e602549bdb00ee54e68dee7010be80b01e9",
        664279,
    ),
    "gridnavdata.json": (
        "308195fb3e3d9ea5f594cfc8a758451aad5f9bb1841f9e6d370de4e837d62400",
        "c4393011d21a0e62f1437a4afd403539e403a70c",
        1969845,
    ),
    "lanedata.json": (
        "bec25847b2e25c6b96a5cc834a79f708f0ddffa232c0fde74e9e495230275f68",
        "1052906d401c0e4850b7f6d5f6848a4eed8d32cc",
        3940,
    ),
    "mapdata.json": (
        "2ac7cb04fab9f59f6cd2a6bcf57a15c4925248e18e7c99d098dd77050045373f",
        "3c7ba7eaf2cf28031e78e620671b6658055bb051",
        173285,
    ),
    "metadata.json": (
        "e64dedb370c8b00f936151753a308dd7370c36828d5b0c8ea7f5103772cce9eb",
        "364643972600f1dce12fb79d48b26c364f71a236",
        4322,
    ),
    "neutral_camps.json": (
        "d5f2de09ed4881e6194088e6b4d0dffb3570fda9d338230a9dcf62d2bd85206a",
        "134dbfc6a69fb1f1b9689e4e8c5a2d4a6cb580f7",
        8581,
    ),
    "riverflow.json": (
        "d4be90a3b0fad376243aab69c41869a3b75acf97eecc1d922a1be84ca7ad2ca3",
        "c1be3679dfbd0bc74058440f88132d62c778ec83",
        21113,
    ),
    "tools_no_wards.json": (
        "4547f214ebe035109b14cbb579bea5c064371beb35f556d8afd23bea3d2c4926",
        "b4d35b25dbc461060f99dc15db1d804ee81ec583",
        1716,
    ),
    "worlddata.json": (
        "ada172f19e8c7588da3c92da8282d0ec69f323fe56513ea09e8d83bfb1f4ed69",
        "defcd7542914d8b4ad6aaf5093dde1594bc79e87",
        340,
    ),
}


def _canonical(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )


def _index(rows, key):
    result = {}
    for index, row in enumerate(rows):
        name = row.get(key)
        if not isinstance(name, str) or not name or name in result:
            raise ValueError("Missing or ambiguous source name")
        result[name] = index, row
    return result


def _point(row, axes=("x", "y")):
    point = tuple(row.get(key) for key in axes)
    if any(type(value) not in (int, float) or not math.isfinite(value) for value in point):
        raise ValueError("Expected explicit finite source coordinates")
    return point


def _dictionary(values, index):
    if type(index) is not int or not 0 <= index < len(values):
        raise ValueError("Source dictionary index is invalid")
    return deepcopy(values[index])


def _camps(documents, local, evidence):
    entities = documents["mapdata.json"]["data"]
    normalized = documents["neutral_camps.json"]
    metadata = documents["metadata.json"]
    dictionary = metadata["dota_creep_groups"]
    if _canonical(entities["dota_creep_groups"]) != _canonical(dictionary):
        raise ValueError("Metadata and raw map creep dictionaries differ")
    raw = _index(entities["npc_dota_neutral_spawner"], "VolumeName")
    summaries = _index(normalized["npc_dota_neutral_spawner"], "triggerName")
    triggers = _index(local["mapdata.json"]["data"]["trigger_multiple"], "name")
    if (
        set(raw) != set(summaries)
        or set(raw) != set(triggers)
        or len(raw) != metadata["neutralCamps"]
    ):
        raise ValueError("Camp names do not match the three explicit inventories")
    rows = []
    for name, (index, record) in raw.items():
        other_index, other = summaries[name]
        pairs = {
            "NeutralType": other["neutralType"],
            "AggroType": other["aggroType"],
            "PullType": other["pullType"],
            "BatchLimit": other["batchLimit"],
            "MinSpawnType": other["creepGroups"]["minimumType"],
            "MaxSpawnType": other["creepGroups"]["maximumType"],
            "ForcedSubType": other["creepGroups"]["forcedSubType"],
            "MaxUpgradeCount": other["upgrades"]["maximumCount"],
            "x": other["x"],
            "y": other["y"],
        }
        if "IsUpgradable" in record or "enabled" in other["upgrades"]:
            pairs["IsUpgradable"] = other["upgrades"].get("enabled")
        if any(_canonical(record.get(key)) != _canonical(value) for key, value in pairs.items()):
            raise ValueError("Camp normalized fields differ from raw source")
        rows.append(
            {
                "camp_id": name,
                "raw": evidence("mapdata.json", f"/data/npc_dota_neutral_spawner/{index}", record),
                "normalized": evidence(
                    "neutral_camps.json", f"/npc_dota_neutral_spawner/{other_index}", other
                ),
                "local_trigger_pointer": f"/data/trigger_multiple/{triggers[name][0]}",
                "local_trigger": deepcopy(triggers[name][1]),
                "initial_type": {
                    "raw": record["NeutralType"],
                    "source_label": _dictionary(dictionary["neutralTypes"], record["NeutralType"]),
                    "dictionary_pointer": (
                        f"/dota_creep_groups/neutralTypes/{record['NeutralType']}"
                    ),
                    "permanent_type_certified": False,
                },
                "aggro_source_label": _dictionary(dictionary["aggroTypes"], record["AggroType"]),
                "pull_source_label": _dictionary(dictionary["pullTypes"], record["PullType"]),
                "upgrade_configuration": {
                    "maximum_count": record["MaxUpgradeCount"],
                    "forced_subtype": record["ForcedSubType"],
                    "enabled_field_present": "IsUpgradable" in record,
                    "enabled_raw": record.get("IsUpgradable"),
                    "interval_seconds": None,
                    "schedule_verified": False,
                },
                "runtime_identity_certified": False,
            }
        )
    return {
        "rows": rows,
        "dictionary": evidence("metadata.json", "/dota_creep_groups", dictionary),
        "source_trigger_polygons": deepcopy(normalized["trigger_multiple"]),
        "source_landmark_auras": deepcopy(normalized["landmark_aura"]),
        "empty_source_arrays_certify_absence": False,
        "binding": "Exact VolumeName == triggerName == local trigger name; no coordinate matching",
        "composition_semantics": "Dictionary fields do not certify probabilities, type or timers",
    }


def _geometry(documents, local, native_rows):
    world, old_world = documents["worlddata.json"], local["worlddata.json"]
    if any(world[key] != old_world[key] for key in old_world):
        raise ValueError("Registered compatibility grid bounds differ from Workshop grid")
    width = int((world["worldMaxX"] - world["worldMinX"]) / 64) + 1
    height = int((world["worldMaxY"] - world["worldMinY"]) / 64) + 1
    before, after = local["elevationdata.json"]["data"], documents["elevationdata.json"]["data"]
    if any(
        len(array) != width or any(len(column) != height for column in array)
        for array in (before, after)
    ):
        raise ValueError("Elevation dimensions differ from compatibility grid")
    old_blocked = {_point(row) for row in local["gridnavdata.json"]["data"]}
    blocked = {_point(row) for row in documents["gridnavdata.json"]["data"]}
    if len(blocked) != len(documents["gridnavdata.json"]["data"]):
        raise ValueError("Duplicate blocked cell")
    native = documents["metadata.json"]["nativeGrid"]
    differences, padding = [], []
    overlap = 0
    for x in range(width):
        for y in range(height):
            point = world["worldMinX"] + x * 64, world["worldMinY"] + y * 64
            inside = (
                native["worldMinX"] <= point[0] <= native["worldMaxX"]
                and native["worldMinY"] <= point[1] <= native["worldMaxY"]
            )
            overlap += inside
            if not inside:
                padding.append(
                    {
                        "world_xy": list(point),
                        "local_level": before[x][y],
                        "upstream_level": after[x][y],
                        "blocked_in_both": point in old_blocked and point in blocked,
                    }
                )
            if before[x][y] != after[x][y]:
                differences.append(
                    {
                        "world_xy": list(point),
                        "local_level": before[x][y],
                        "upstream_level": after[x][y],
                        "local_blocked": point in old_blocked,
                        "upstream_blocked": point in blocked,
                        "inside_native_overlap": inside,
                    }
                )
    old_trees = local["mapdata.json"]["data"]["ent_dota_tree"]
    trees = documents["mapdata.json"]["data"]["ent_dota_tree"]
    reconcile_tree_identity(old_trees, native_rows)
    a, b, c = (
        Counter(_point(row, ("x", "y", "z")) for row in records)
        for records in (old_trees, trees, native_rows)
    )
    if len(b) != len(trees):
        raise ValueError("Ambiguous upstream tree coordinates")
    old_lanes = {f["properties"]["name"]: f for f in local["lanedata.json"]["features"]}
    lanes = {f["properties"]["name"]: f for f in documents["lanedata.json"]["features"]}
    if set(old_lanes) != set(lanes) or len(lanes) != len(documents["lanedata.json"]["features"]):
        raise ValueError("Lane identity inventories differ")
    lane_results = []
    for name in old_lanes:
        old_points, points = (
            old_lanes[name]["geometry"]["coordinates"],
            lanes[name]["geometry"]["coordinates"],
        )
        same_length = len(old_points) == len(points)
        lane_results.append(
            {
                "name": name,
                "local_point_count": len(old_points),
                "upstream_point_count": len(points),
                "exact_ordered_coordinates_equal": old_points == points,
                "max_paired_axis_difference": max(
                    abs(x - y)
                    for p, q in zip(old_points, points, strict=True)
                    for x, y in zip(p, q, strict=True)
                )
                if same_length
                else None,
            }
        )
    return {
        "compatibility_grid": {"width": width, "height": height, "world": deepcopy(world)},
        "native_grid": deepcopy(native),
        "native_index_offset_from_compatibility": [
            (world["worldMinX"] - native["worldMinX"]) / 64,
            (world["worldMinY"] - native["worldMinY"]) / 64,
        ],
        "overlap_cells": overlap,
        "native_cells_outside_compatibility": native["gridWidth"] * native["gridHeight"] - overlap,
        "padding_cells": padding,
        "navigation": {
            "local_blocked": len(old_blocked),
            "upstream_blocked": len(blocked),
            "only_local": sorted(old_blocked - blocked),
            "only_upstream": sorted(blocked - old_blocked),
        },
        "elevation": {
            "different_cells": len(differences),
            "different_local_walkable_cells": sum(not row["local_blocked"] for row in differences),
            "differences": differences,
            "runtime_replacement_allowed": False,
        },
        "trees": {
            "local_count": len(old_trees),
            "upstream_count": len(trees),
            "native_6999_count": len(native_rows),
            "exact_xyz_local_matches": sum((a & b).values()),
            "exact_xyz_6999_matches": sum((b & c).values()),
            "upstream_native_ids_present": False,
            "native_ids_assigned_from_coordinates_or_array": False,
            "replay_6993_compatibility_certified": False,
        },
        "lanes": lane_results,
    }


def derive_layers(documents, local_documents, native_rows, source_refs):
    """Pure evidence derivation; caller must verify every original source byte."""

    def evidence(name, pointer, value):
        return {
            "source_ref": deepcopy(source_refs[name]),
            "pointer": pointer,
            "value": deepcopy(value),
        }

    camps = _camps(documents, local_documents, evidence)
    entities = documents["mapdata.json"]["data"]
    objectives = []
    for category, objective in (
        ("npc_dota_roshan_spawner", "roshan"),
        ("npc_dota_miniboss_spawner", "tormentor"),
        ("info_player_start_dota", None),
    ):
        for index, record in enumerate(entities[category]):
            name = record.get("name", "")
            if objective is None and not name.startswith(
                ("roshan_location_", "miniboss_location_")
            ):
                continue
            objectives.append(
                {
                    "objective": objective
                    or ("roshan" if name.startswith("roshan_") else "tormentor"),
                    "role": "named_location_marker"
                    if objective is None
                    else "published_spawner_bucket_entry",
                    "name": record.get("name"),
                    "evidence": evidence("mapdata.json", f"/data/{category}/{index}", record),
                    "active_engine_spawner_certified": False,
                    "runtime_identity_certified": False,
                    "phase_or_respawn_rule_inferred": False,
                }
            )
    polygons = documents["tools_no_wards.json"]["data"]
    river = documents["riverflow.json"]["features"]
    metadata = documents["metadata.json"]
    if len(polygons) != metadata["noWardPolygons"] or len(river) != metadata["riverFlowFeatures"]:
        raise ValueError("Published additional layer counts differ from metadata")
    geometry = _geometry(documents, local_documents, native_rows)
    return {
        "schema": "map-upstream-supplement/1",
        "status": "candidate_source_review",
        "patch_series_label": "7.42",
        "camps": camps,
        "objective_locations": objectives,
        "no_ward_regions": {
            "evidence": evidence("tools_no_wards.json", "/data", polygons),
            "status": "published_candidate_regions",
            "placement_rule_certified": False,
        },
        "river_flow": {
            "evidence": evidence("riverflow.json", "/features", river),
            "status": "published_candidate_features",
            "movement_rule_certified": False,
        },
        "geometry": geometry,
        "summary": {
            "camp_rows": len(camps["rows"]),
            "camp_trigger_polygons_retained": len(camps["rows"]),
            "source_trigger_polygons": len(camps["source_trigger_polygons"]),
            "named_objective_locations": sum(
                row["role"] == "named_location_marker" for row in objectives
            ),
            "published_spawner_entries": sum(
                row["role"] == "published_spawner_bucket_entry" for row in objectives
            ),
            "no_ward_polygons": len(polygons),
            "river_flow_features": len(river),
            "elevation_different_cells": geometry["elevation"]["different_cells"],
            "elevation_walkable_different_cells": geometry["elevation"][
                "different_local_walkable_cells"
            ],
            "tree_xyz_matches_6999": geometry["trees"]["exact_xyz_6999_matches"],
        },
        "capabilities": {
            "source_review": True,
            "runtime_map_replacement": False,
            "exact_build_compatibility": False,
            "native_tree_id_transfer": False,
            "camp_upgrade_schedule": False,
            "objective_spawn_schedule": False,
            "formal_use": False,
            "action_review": False,
            "training": False,
        },
        "formal_use_allowed": False,
        "action_review_allowed": False,
        "training_allowed": False,
        "map_replacement_allowed": False,
        "native_tree_id_compatibility_certified": False,
        "limits": [
            "Upstream 7.42 is a commit label, not certification of a client build or VPK hash.",
            "Only data/ assets are current; the upstream root mapdata.json remains historical.",
            "GNV is declared by metadata; its exporter and native source are unavailable.",
            "Dictionary labels and upgrade counts do not certify dynamic behavior or timing.",
            "Named locations and published spawner buckets are never merged by proximity.",
            "Empty polygon or aura arrays do not certify absence; Workshop polygons are retained.",
            "Tree XYZ equality never assigns native IDs or proves 6993 compatibility.",
        ],
    }


def _root(value, repository_root):
    path = Path(value)
    if (
        not path.is_absolute()
        or not path.is_dir()
        or path.resolve() != path
        or not path.is_relative_to(repository_root)
    ):
        raise ValueError("Source root must be a canonical directory inside the repository")
    return path


def _bytes(ref, pins):
    raw = read_source_bytes(validate_ref(ref))
    if hashlib.sha256(raw).hexdigest() != ref["sha256"]:
        raise ValueError("Source SHA-256 mismatch")
    pins.add(ref)
    return raw


def build_supplement(spec, *, repository_root):
    """Read the fixed source inventory, preserve disagreements, return report and pins."""
    if (
        not isinstance(spec, dict)
        or set(spec) != {"schema", "upstream", "local_map", "native_tree_zip"}
        or spec["schema"] != "map-upstream-supplement-spec/1"
    ):
        raise ValueError("Invalid map supplement spec")
    upstream, local, tree = spec["upstream"], spec["local_map"], spec["native_tree_zip"]
    if (
        not all(isinstance(value, dict) for value in (upstream, local, tree))
        or set(upstream) != {"commit", "root"}
        or upstream["commit"] != COMMIT
        or set(local) != {"root", "manifest_sha256"}
        or local["manifest_sha256"] != LOCAL_MANIFEST_SHA256
        or tree.get("sha256") != TREE_ZIP_SHA256
    ):
        raise ValueError("Unregistered map supplement source identity")
    repository_root = Path(repository_root).resolve()
    root, local_root = (
        _root(upstream["root"], repository_root),
        _root(local["root"], repository_root),
    )
    pins, documents, refs = EvidencePins(), {}, {}
    for name, (digest, blob, size) in UPSTREAM_FILES.items():
        ref = {"path": str(root / "data" / name), "sha256": digest}
        raw = _bytes(ref, pins)
        if (
            len(raw) != size
            or hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() != blob
        ):
            raise ValueError("Upstream Git blob identity mismatch")
        documents[name], refs[name] = decode_json(raw), ref
    verified = verify_map_snapshot(
        local_root,
        expected_manifest_sha256=LOCAL_MANIFEST_SHA256,
        expected_patch_series="7.42",
        expected_client_version=6989,
    )
    pins.add({"path": str(local_root / "manifest.json"), "sha256": LOCAL_MANIFEST_SHA256})
    for name, digest in verified.identity["output_sha256"].items():
        pins.add({"path": str(local_root / name), "sha256": digest})
    tree_bytes = _bytes(tree, pins)
    with zipfile.ZipFile(io.BytesIO(tree_bytes)) as archive:
        members = [name for name in archive.namelist() if name.endswith("/tree_identity.txt")]
        if len(members) != 1 or archive.testzip() is not None:
            raise ValueError("Native tree delivery is incomplete or ambiguous")
        raw_tree = archive.read(members[0])
    native = parse_tree_export(raw_tree.decode("utf-8"), exact_patch="7.42a", expected_build=6999)
    result = derive_layers(documents, {name: verified.read(name) for name in FILES}, native, refs)
    result.update(
        upstream={
            "repository": REPOSITORY,
            "commit": COMMIT,
            "source_refs": refs,
            "git_blobs": {name: value[1] for name, value in UPSTREAM_FILES.items()},
        },
        local_map=verified.identity,
        native_tree_export={
            "zip": deepcopy(tree),
            "member": members[0],
            "member_sha256": hashlib.sha256(raw_tree).hexdigest(),
            "declared_patch": "7.42a",
            "declared_build": 6999,
        },
    )
    verified.verify_again()
    pins.verify()
    return result, pins
