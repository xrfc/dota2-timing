import io

import pytest

from dota_items.workflow import review_player_map_terrain as terrain


def test_raster_registers_north_east_and_blocked_cell_to_their_world_centres():
    from PIL import Image

    # Array order is x, then y. Standalone landmarks and route strokes are absent.
    bounds = terrain._grid_bounds(
        {"worldMinX": -64, "worldMaxX": 0, "worldMinY": 0, "worldMaxY": 64}
    )
    assert bounds == {"min_x": -96, "max_x": 32, "min_y": -32, "max_y": 96}
    landmarks = {
        key: []
        for key in ("npc_dota_tower", "npc_dota_fort", "npc_dota_neutral_spawner", "ent_dota_tree")
    }
    size, png = terrain._render(
        bounds, [[-128, 0], [1, 2]], [{"x": 0, "y": 64}], {"features": []}, landmarks
    )
    with Image.open(io.BytesIO(png)) as image:
        assert image.format == "PNG"
        assert size == image.size == (6, 6)
        assert image.getpixel((1, 1)) == terrain._grid_color(0, False)
        assert image.getpixel((4, 1)) == terrain._grid_color(2, True)
        assert image.getpixel((1, 4)) == terrain._grid_color(-128, False)
        assert image.getpixel((4, 4)) == terrain._grid_color(1, False)


def test_rejects_wrong_workshop_and_wrong_native_build_source(tmp_path):
    directory = tmp_path / terrain.SNAPSHOT
    directory.mkdir()
    (directory / "manifest.json").write_text("{}")
    with pytest.raises(ValueError, match="SHA-256"):
        terrain.build_terrain(tmp_path)
    wrong = tmp_path / terrain.TREE_ARCHIVE
    wrong.write_bytes(b"other build")
    with pytest.raises(ValueError, match="6999 map provenance"):
        terrain._verify_map_identity(wrong, [])
