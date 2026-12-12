"""Freeze a local map edition against the exact original reading pack."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from dota_items.workflow.review_player_selection import CLOSEOUT, CLOSEOUT_SHA256, REPORT_ROOT

UI = Path(__file__).with_name("review_player_ui")
SCHEMA = "carry-player-map-edition/1"
ASSET_TYPES = {
    "index.html": "text/html",
    "player.js": "text/javascript",
    "player.css": "text/css",
    "map.js": "text/javascript",
    "map.css": "text/css",
    "terrain.json": "application/json",
    "terrain.png": "image/png",
}
FILES = {"frames.json", "provenance.json", *ASSET_TYPES}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode()


def bound_bytes(path, expected):
    data = path.read_bytes()
    if sha(data) != expected:
        raise ValueError(f"地图版试读来源摘要不一致：{path.name}")
    return data


@dataclass(frozen=True)
class MapEdition:
    identity: str
    frames: dict
    assets: dict


def open_edition(directory, parent_sha, case_ids):
    manifest = (directory / "freeze.json").read_bytes()
    record = json.loads(manifest)
    if (
        record["schema"] != SCHEMA
        or record["parent_sha256"] != parent_sha
        or set(record["files"]) != FILES
        or record["case_order"] != case_ids
    ):
        raise ValueError("地图版与原试读包、案例顺序或文件清单不符")
    blobs = {
        name: bound_bytes(directory / name, digest) for name, digest in record["files"].items()
    }
    frames = json.loads(blobs["frames.json"])
    if set(frames) != set(case_ids) or len(set(case_ids)) != len(case_ids):
        raise ValueError("地图帧与试读案例不符")
    terrain = json.loads(blobs["terrain.json"])
    if terrain["png_sha256"] != sha(blobs["terrain.png"]):
        raise ValueError("地形标定与地图图片不符")
    routes = {
        ("/" if name == "index.html" else "/" + name): (mime, blobs[name])
        for name, mime in ASSET_TYPES.items()
    }
    return MapEdition(sha(manifest), frames, routes)


def publish_edition(directory, parent_sha, case_ids, files):
    """Publish the complete edition at once. Concurrent identical preparations can reuse it."""
    if set(files) != FILES:
        raise ValueError("待冻结的地图包文件不齐")
    manifest = encoded(
        {
            "schema": SCHEMA,
            "parent_sha256": parent_sha,
            "case_order": case_ids,
            "files": {name: sha(data) for name, data in files.items()},
        }
    )
    directory.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent) as temporary:
        staging = Path(temporary) / "pack"
        staging.mkdir(mode=0o700)
        for name, data in {**files, "freeze.json": manifest}.items():
            (staging / name).write_bytes(data)
        open_edition(staging, parent_sha, case_ids)
        try:
            staging.rename(directory)
        except OSError:
            if not directory.is_dir() or (directory / "freeze.json").read_bytes() != manifest:
                raise
    return open_edition(directory, parent_sha, case_ids)


def map_page():
    # Keep the text edition's entry page intact. The map edition loads its renderer first.
    html = (UI / "index.html").read_text("utf-8")
    player_script = '<script src="player.js" defer></script>'
    if html.count(player_script) != 1:
        raise ValueError("玩家页的脚本入口已变化")
    return html.replace(
        player_script,
        '<link rel="stylesheet" href="map.css">\n  <script src="map.js" defer></script>\n  '
        + player_script,
    ).encode()


def prepare_edition(directory, parent_sha, selection):
    from dota_items.workflow.review_player_map_frames import build_case_maps
    from dota_items.workflow.review_player_map_terrain import build_terrain

    case_ids = [case["clip_id"] for case in selection["cases"]]
    if directory.exists():
        return open_edition(directory, parent_sha, case_ids)
    closeout = json.loads(bound_bytes(CLOSEOUT, CLOSEOUT_SHA256))
    registered = closeout["report"]["public"]["sha256"]
    report = json.loads(bound_bytes(REPORT_ROOT / "review.json", registered))
    frames, sources = build_case_maps(selection, report)
    terrain, image = build_terrain()
    files = {
        name: (UI / name).read_bytes() for name in ("player.js", "player.css", "map.js", "map.css")
    }
    files.update(
        {
            "index.html": map_page(),
            "frames.json": encoded(frames),
            "provenance.json": encoded(sources),
            "terrain.json": encoded(terrain),
            "terrain.png": image,
        }
    )
    return publish_edition(directory, parent_sha, case_ids, files)
