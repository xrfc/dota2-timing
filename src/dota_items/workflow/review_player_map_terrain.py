"""Render a north-up reference map from pinned, co-registered Workshop geometry."""

import hashlib
import io
import zipfile
from pathlib import Path

from dota_items.data.map_snapshot import CELL, verify_map_snapshot
from dota_items.data.source_io import read_source_bytes
from dota_items.data.tree_identity import parse_tree_export, reconcile_tree_identity

ROOT = Path(__file__).resolve().parents[3]
SNAPSHOT = "workshop-map-742-build26825343"
MANIFEST_SHA256 = "35ce2b5e18a20269fc4e8fbbb9d7bb0a5e4133fc9672d392400e98b1d39a0f7d"
TREE_ARCHIVE = "Dota2_TreeIdentity_20261201_191938_279.zip"
TREE_ARCHIVE_SHA256 = "9484f2b04f46b58c2544581ac3f175b6176349b598fd823aac5da920f1b46f93"
MAP_VPK_SHA256 = "7fc24ff13fcbe6840e5b9d76beb23f681368ecd2aa8b32a1e31e3cda959bd304"
CAPTION = (
    "底图按 7.42a 同图地形绘制。浅线为兵线路径，空心菱形为营地刷新点，方块为塔与基地。"
    "树木和建筑按初始位置绘制，营地库存、树木及建筑当秒状态未核实。"
)


def _verify_map_identity(tree_archive, trees):
    payload = read_source_bytes(tree_archive)
    if hashlib.sha256(payload).hexdigest() != TREE_ARCHIVE_SHA256:
        raise ValueError("6999 map provenance archive changed")
    with zipfile.ZipFile(io.BytesIO(payload)) as bundle:
        prefix = Path(TREE_ARCHIVE).stem
        source = bundle.read(f"{prefix}/map-provenance.txt").decode("utf-8-sig")
        records = bundle.read(f"{prefix}/tree_identity.txt").decode("utf-8-sig")
    # This pinned supplier record identifies the original and 6999 official VPKs.
    if MAP_VPK_SHA256 not in source or MANIFEST_SHA256 not in source:
        raise ValueError("6999 map identity does not bind the Workshop export")
    native = parse_tree_export(records, exact_patch="7.42a", expected_build=6999)
    reconcile_tree_identity(trees, native)


def _grid_bounds(world):
    # The export stores cell centres. Using outer cell edges puts the first
    # centre half a pixel inside the image and avoids a half-cell overlay shift.
    return {
        "min_x": world["worldMinX"] - CELL // 2,
        "max_x": world["worldMaxX"] + CELL // 2,
        "min_y": world["worldMinY"] - CELL // 2,
        "max_y": world["worldMaxY"] + CELL // 2,
    }


def _grid_color(level, blocked):
    # Elevation 0 is low ground. Color a height band, not a water classification.
    if level == -128:
        return (25, 34, 34)
    colors = [(41, 73, 81), (67, 89, 71), (82, 97, 74), (105, 107, 78), (104, 104, 82)]
    color = colors[min(max(level, 0), len(colors) - 1)]
    return tuple(channel - 15 for channel in color) if blocked else color


def _render(bounds, elevation, blocked, lanes, landmarks):
    # Pillow is supplied by the existing replay environment. Import here so
    # reading a frozen PNG does not require a replay decoder or image library.
    from PIL import Image, ImageDraw

    nx, ny = len(elevation), len(elevation[0])
    cells = Image.new("RGB", (nx, ny))
    blocked_cells = {
        (
            (p["x"] - bounds["min_x"]) // CELL,
            (p["y"] - bounds["min_y"]) // CELL,
        )
        for p in blocked
    }
    cells.putdata(
        [
            _grid_color(elevation[x][y], (x, y) in blocked_cells)
            for y in reversed(range(ny))
            for x in range(nx)
        ]
    )
    # Supersampling keeps small landmarks visible on both desktop and mobile.
    scale = 3
    image = cells.resize((nx * scale, ny * scale), Image.Resampling.NEAREST)
    draw = ImageDraw.Draw(image)

    def pixel(x, y):
        return (
            (x - bounds["min_x"]) * scale / CELL - 0.5,
            (bounds["max_y"] - y) * scale / CELL - 0.5,
        )

    for tree in landmarks["ent_dota_tree"]:
        x, y = pixel(tree["x"], tree["y"])
        draw.ellipse((x - 4, y - 3, x + 4, y + 5), fill=(38, 58, 49))
        draw.ellipse((x - 4, y - 4, x + 3, y + 2), fill=(54, 78, 60))
    for lane in lanes["features"]:
        points = [pixel(x, y) for x, y in lane["geometry"]["coordinates"]]
        draw.line(points, fill=(115, 123, 100), width=3, joint="curve")
    for camp in landmarks["npc_dota_neutral_spawner"]:
        x, y = pixel(camp["x"], camp["y"])
        draw.polygon(
            [(x - 5, y), (x, y - 5), (x + 5, y), (x, y + 5)], outline=(209, 189, 128), width=2
        )
    for category, radius in (("npc_dota_tower", 4), ("npc_dota_fort", 8)):
        for building in landmarks[category]:
            x, y = pixel(building["x"], building["y"])
            color = (141, 190, 150) if building["team"] == 2 else (195, 145, 132)
            draw.rectangle((x - radius, y - radius, x + radius, y + radius), outline=color, width=2)
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return image.size, stream.getvalue()


def build_terrain(data_root=None):
    """Construct the frozen, static 6999 terrain image and its alignment identity."""
    data_root = ROOT / "data" if data_root is None else Path(data_root)
    snapshot = verify_map_snapshot(
        data_root / SNAPSHOT,
        expected_manifest_sha256=MANIFEST_SHA256,
        expected_patch_series="7.42",
        expected_client_version=6989,
    )
    landmarks = snapshot.read("mapdata.json")["data"]
    _verify_map_identity(data_root / TREE_ARCHIVE, landmarks["ent_dota_tree"])
    bounds = _grid_bounds(snapshot.read("worlddata.json"))
    (width, height), png = _render(
        bounds,
        snapshot.read("elevationdata.json")["data"],
        snapshot.read("gridnavdata.json")["data"],
        snapshot.read("lanedata.json"),
        landmarks,
    )
    manifest = {
        "schema": "carry-review-map-terrain/1",
        "kind": "world_geometry",
        "patch": "7.42a",
        "build": 6999,
        "bounds": bounds,
        "north_up": True,
        "width": width,
        "height": height,
        "caption": CAPTION,
        "png_sha256": hashlib.sha256(png).hexdigest(),
        "source_sha256": {
            "workshop_manifest": MANIFEST_SHA256,
            "6999_tree_archive": TREE_ARCHIVE_SHA256,
            "official_dota_vpk_as_recorded": MAP_VPK_SHA256,
            **snapshot.identity["output_sha256"],
        },
    }
    return manifest, png
