"""Independent upstream review cannot replace a map or invent runtime identities."""

import hashlib
import json
import zipfile
from copy import deepcopy

import pytest

from dota_items.data import map_upstream_supplement as module


@pytest.fixture
def layers():
    world = {"worldMinX": 0, "worldMaxX": 64, "worldMinY": 0, "worldMaxY": 64}
    tree = {"x": 64, "y": 64, "z": 128, "team": 0}
    trigger = {
        "name": "camp_one",
        "1": {"x": 0, "y": 0},
        "2": {"x": 0, "y": 64},
        "3": {"x": 64, "y": 64},
        "4": {"x": 64, "y": 0},
    }
    lanes = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"name": f"npc_dota_spawner_{team}_{lane}"},
                "geometry": {"type": "LineString", "coordinates": [[0, 0], [64, 64]]},
            }
            for team in ("good", "bad")
            for lane in ("top", "mid", "bot")
        ],
    }
    local = {
        "worlddata.json": world,
        "elevationdata.json": {"data": [[-128, -128], [1, 2]]},
        "gridnavdata.json": {"data": [{"x": 0, "y": 0}, {"x": 0, "y": 64}]},
        "mapdata.json": {"data": {"ent_dota_tree": [tree], "trigger_multiple": [trigger]}},
        "lanedata.json": lanes,
    }
    dictionary = {
        "neutralTypes": ["Easy", "Moderate", "Hard", "Ancient"],
        "aggroTypes": ["Never", "Always"],
        "pullTypes": ["Normal"],
        "compositions": [None, [{"example_creep": 2}]],
        "spawnTypes": [None, ["Example creeps"]],
    }
    raw_camp = {
        "VolumeName": "camp_one",
        "NeutralType": 0,
        "AggroType": 0,
        "PullType": 0,
        "BatchLimit": 0,
        "MinSpawnType": 1,
        "MaxSpawnType": 1,
        "ForcedSubType": -1,
        "MaxUpgradeCount": 2,
        "x": 32,
        "y": 32,
        "z": 128,
    }
    normalized = {
        "triggerName": "camp_one",
        "neutralType": 0,
        "aggroType": 0,
        "pullType": 0,
        "batchLimit": 0,
        "creepGroups": {"minimumType": 1, "maximumType": 1, "forcedSubType": -1},
        "upgrades": {"maximumCount": 2},
        "x": 32,
        "y": 32,
    }
    upstream = deepcopy(local)
    upstream["elevationdata.json"]["data"][1][0] = 0
    upstream["mapdata.json"] = {
        "data": {
            "ent_dota_tree": [tree],
            "dota_creep_groups": dictionary,
            "npc_dota_neutral_spawner": [raw_camp],
            "npc_dota_roshan_spawner": [{"x": 0, "y": 0, "z": 0}],
            "npc_dota_miniboss_spawner": [{"name": "tormentor_spawn", "x": 64, "y": 64, "z": 0}],
            "info_player_start_dota": [
                {"name": "roshan_location_1", "x": 20, "y": 20, "z": 0},
                {"name": "miniboss_location_1", "x": 64, "y": 64, "z": 0},
            ],
        }
    }
    upstream["metadata.json"] = {
        "dota_creep_groups": dictionary,
        "neutralCamps": 1,
        "noWardPolygons": 1,
        "riverFlowFeatures": 1,
        "nativeGrid": {
            "worldMinX": 64,
            "worldMaxX": 64,
            "worldMinY": 0,
            "worldMaxY": 64,
            "gridWidth": 1,
            "gridHeight": 2,
        },
    }
    upstream["neutral_camps.json"] = {
        "npc_dota_neutral_spawner": [normalized],
        "trigger_multiple": [],
        "landmark_aura": [],
    }
    upstream["tools_no_wards.json"] = {"data": [[[0, 0], [0, 64], [64, 64]]]}
    upstream["riverflow.json"] = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": "flow_one",
                "geometry": {"type": "LineString", "coordinates": [[0, 0], [64, 64]]},
            }
        ],
    }
    native = [{**tree, "native_tree_id": 42, "entity_index": 90, "roundtrip_entity_index": 90}]
    refs = {name: {"path": f"/sources/data/{name}", "sha256": "a" * 64} for name in upstream}
    return upstream, local, native, refs


def derive(layers):
    return module.derive_layers(*layers)


def test_preserves_raw_camps_polygons_and_dictionaries_without_inventing_upgrade_time(layers):
    original = deepcopy(layers)
    result = derive(layers)
    assert layers == original
    row = result["camps"]["rows"][0]
    assert row["raw"]["value"] == layers[0]["mapdata.json"]["data"]["npc_dota_neutral_spawner"][0]
    assert row["initial_type"]["source_label"] == "Easy"
    assert row["initial_type"]["permanent_type_certified"] is False
    assert row["upgrade_configuration"]["maximum_count"] == 2
    assert row["upgrade_configuration"]["interval_seconds"] is None
    assert row["upgrade_configuration"]["schedule_verified"] is False
    assert row["local_trigger"] == layers[1]["mapdata.json"]["data"]["trigger_multiple"][0]
    assert result["camps"]["source_trigger_polygons"] == []
    assert result["camps"]["empty_source_arrays_certify_absence"] is False


def test_keeps_spawner_and_named_markers_distinct_even_at_identical_coordinates(layers):
    records = derive(layers)["objective_locations"]
    assert len(records) == 4
    assert {r["role"] for r in records} == {
        "named_location_marker",
        "published_spawner_bucket_entry",
    }
    assert len([r for r in records if r["objective"] == "tormentor"]) == 2
    assert not any(
        r["runtime_identity_certified"] or r["phase_or_respawn_rule_inferred"] for r in records
    )


def test_grid_padding_height_disagreement_and_tree_identity_are_separate(layers):
    result = derive(layers)
    geometry = result["geometry"]
    assert geometry["native_index_offset_from_compatibility"] == [-1, 0]
    assert geometry["compatibility_grid"]["width"] == 2
    assert geometry["native_grid"]["gridWidth"] == 1
    assert geometry["overlap_cells"] == 2
    assert len(geometry["padding_cells"]) == 2
    assert geometry["elevation"]["different_cells"] == 1
    assert geometry["elevation"]["different_local_walkable_cells"] == 1
    assert geometry["trees"]["exact_xyz_6999_matches"] == 1
    assert geometry["trees"]["native_ids_assigned_from_coordinates_or_array"] is False
    assert all(
        result[key] is False
        for key in (
            "formal_use_allowed",
            "action_review_allowed",
            "training_allowed",
            "map_replacement_allowed",
            "native_tree_id_compatibility_certified",
        )
    )
    assert result["no_ward_regions"]["placement_rule_certified"] is False
    assert result["river_flow"]["movement_rule_certified"] is False


@pytest.mark.parametrize("change", ["name", "type", "upgrade", "duplicate", "dictionary"])
def test_camp_normalization_cannot_change_names_types_upgrade_or_dictionary(layers, change):
    docs = layers[0]
    raw = docs["mapdata.json"]["data"]["npc_dota_neutral_spawner"]
    normalized = docs["neutral_camps.json"]["npc_dota_neutral_spawner"][0]
    if change == "name":
        normalized["triggerName"] = "nearest_other_camp"
    elif change == "type":
        normalized["neutralType"] = 1
    elif change == "upgrade":
        normalized["upgrades"]["maximumCount"] = 1
    elif change == "duplicate":
        raw.append(deepcopy(raw[0]))
    else:
        docs["metadata.json"]["dota_creep_groups"] = {"neutralTypes": ["Wrong"]}
    with pytest.raises(ValueError):
        derive(layers)


def test_duplicate_or_failed_native_tree_roundtrip_is_rejected(layers):
    layers[2][0]["roundtrip_entity_index"] = 42
    with pytest.raises(ValueError, match="round trip"):
        derive(layers)


def test_missing_lane_cannot_be_repaired_by_order(layers):
    layers[0]["lanedata.json"]["features"][0]["properties"]["name"] = "unknown_lane"
    with pytest.raises(ValueError, match="Lane"):
        derive(layers)


@pytest.fixture
def publication(tmp_path, monkeypatch, layers):
    upstream, local, _, _ = layers
    root, local_root = tmp_path / "upstream", tmp_path / "local"
    (root / "data").mkdir(parents=True)
    local_root.mkdir()
    registrations = {}

    def save(path, document):
        raw = json.dumps(document).encode()
        path.write_bytes(raw)
        return (
            hashlib.sha256(raw).hexdigest(),
            hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest(),
            len(raw),
        )

    for name, document in upstream.items():
        registrations[name] = save(root / "data" / name, document)
    output_sha = {name: save(local_root / name, document)[0] for name, document in local.items()}
    manifest = {
        "map": "dota",
        "patch_series": "7.42",
        "client_version": 6989,
        "steam_build_id": 26825343,
        "collected_local_date": "2026-11-23",
        "grid_shape": [2, 2],
        "total_blocked": 2,
        "lane_count": 6,
        "entity_counts": {"ent_dota_tree": 1, "trigger_multiple": 1},
        "engine_bounds": local["worlddata.json"],
        "runtime_extractor_sha256": "a" * 64,
        "upstream_extractor_commit": "b" * 40,
        "inputs_sha256": {"game/dota/maps/dota.vpk": "c" * 64},
        "capture_notes": ["Synthetic map source."],
        "validation": {
            "entity_indices_counts_and_bounds_verified": True,
            "two_runtime_reads_identical": ["world_bounds"],
        },
        "outside_grid_test": {"sampled": 0, "traversable": 0},
        "output_sha256": output_sha,
    }
    manifest_sha = save(local_root / "manifest.json", manifest)[0]
    tree_zip = tmp_path / "tree.zip"
    with zipfile.ZipFile(tree_zip, "w") as archive:
        archive.writestr(
            "export/tree_identity.txt",
            "DOTA_TREE_IDENTITY_BEGIN\t1\t7.42a\t6999\tdota\nDOTA_TREE_IDENTITY_ROW\t42\t90\t90\t64\t64\t128\nDOTA_TREE_IDENTITY_END\t1\n",
        )
    tree_sha = hashlib.sha256(tree_zip.read_bytes()).hexdigest()
    monkeypatch.setattr(module, "UPSTREAM_FILES", registrations)
    monkeypatch.setattr(module, "LOCAL_MANIFEST_SHA256", manifest_sha)
    monkeypatch.setattr(module, "TREE_ZIP_SHA256", tree_sha)
    spec = {
        "schema": "map-upstream-supplement-spec/1",
        "upstream": {"commit": module.COMMIT, "root": str(root)},
        "local_map": {"root": str(local_root), "manifest_sha256": manifest_sha},
        "native_tree_zip": {"path": str(tree_zip), "sha256": tree_sha},
    }
    return tmp_path, spec


def test_registered_builder_pins_every_input_and_ignores_historical_root_table(publication):
    root, spec = publication
    (root / "upstream/mapdata.json").write_text('{"old": "must never be read"}')
    result, pins = module.build_supplement(spec, repository_root=root)
    assert result["summary"]["camp_rows"] == 1
    assert len(pins.inventory) == 16  # nine upstream files, six local files, one ZIP
    assert str(root / "upstream/mapdata.json") not in pins.inventory
    assert result["upstream"]["commit"] == module.COMMIT


def test_root_only_table_is_rejected_instead_of_falling_back(publication):
    root, spec = publication
    (root / "upstream/data/mapdata.json").rename(root / "upstream/mapdata.json")
    with pytest.raises(ValueError, match="regular canonical"):
        module.build_supplement(spec, repository_root=root)


@pytest.mark.parametrize("change", ["bytes", "blob", "commit", "spec_path_override", "zip"])
def test_no_reregistration_or_unpinned_path_override(publication, monkeypatch, change):
    root, spec = publication
    if change == "bytes":
        (root / "upstream/data/mapdata.json").write_text("{}")
    elif change == "blob":
        digest, _, size = module.UPSTREAM_FILES["mapdata.json"]
        monkeypatch.setitem(module.UPSTREAM_FILES, "mapdata.json", (digest, "0" * 40, size))
    elif change == "commit":
        spec["upstream"]["commit"] = "f793787ecf402f52c9e698da260b02f041256898"
    elif change == "spec_path_override":
        spec["upstream"]["files"] = {"mapdata.json": "mapdata.json"}
    else:
        spec["native_tree_zip"]["sha256"] = "0" * 64
    with pytest.raises(ValueError):
        module.build_supplement(spec, repository_root=root)
