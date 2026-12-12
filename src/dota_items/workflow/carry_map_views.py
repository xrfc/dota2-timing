"""Serve corrected assets only for the corresponding verified map publication.

The caller must still verify every archived asset on each request. These
replacements are in memory only and never become part of published receipts.
"""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from dota_items.data.source_io import parse_source_json, read_source_bytes


@dataclass(frozen=True)
class View:
    receipt: str
    folder: Path
    original: str
    current: str
    html: tuple[str, str] | None = None


VIEWS = {
    "single": View(
        "49f427ee516d78cf9b6bd5c301d1e20f69850d06663ccf26fd203aa720a51bf8",
        Path(__file__).with_name("lane_assessment_ui"),
        "2d71483a4cada21450e5b1fccee448fc572f48b456b869c2d2fb1059ce70e709",
        "9e4273a1360a1c0c16b268ffb7b3d22bf6909bc8b630da4f3a87ae24f42d31cf",
    ),
    "whole": View(
        "df3cd35f20cdd7169f634e4f64495ac45a9cd64e0c57da9419c1a3984eecb71b",
        Path(__file__).with_name("whole_wave_ui"),
        "d7954eb2ffc81cb046cbfd4fc7a27fd3d16098cdfbc99d8dc83af5c84b878f3e",
        "316aa595493d99145585af8f15c60f4df14a7e120f6a1374cd4acf7daec79118",
    ),
    "swing": View(
        "2417fb35c064663e06271be0ec66bb34a706a2f73bbf45420bda6624a07b99ba",
        Path(__file__).with_name("last_hit_ui"),
        "07c821a69d66e824ae67a1bf0324f3c7afc8c361f01dc15ba8cd8255596dd631",
        "25dd3bc833e97d5bb6976f6f80fa639736758f9610fd32620160ced7d3c61847",
        (
            "9ca5a7527d4805a7e6df1c344f1a82d2e865407bf7866046f3f24c2adc408e65",
            "42ff2258a21e56acb91a31f6080e1363aaac850dd439230ce6c6ad4cfc03ce96",
        ),
    ),
    "arrival": View(
        "fe3ad4761047bb3417ba9a5c534f68024bb7c2565463e9bef1704069aedd41f6",
        Path(__file__).with_name("attack_arrival_ui"),
        "37d65f2fb07537d8671b88c36c185c630bbe5bdd87cda2a43501e88406737f74",
        "83303ff8741a7cf66ce276e9ea8d0b09249f07c513ba67ed116d5358f65fb768",
    ),
}


def _checked(path, expected):
    content = read_source_bytes(path)
    if sha256(content).hexdigest() != expected:
        raise ValueError("Map fingerprint differs from the registered version")
    return content


def presentation(name, directory, files, *, original=False):
    """Leave other archived maps and fresh publications unchanged."""
    view = VIEWS.get(name)
    if original or view is None or files.get("app.js") != view.original:
        return {}
    receipt = parse_source_json(_checked(directory / "receipt.json", view.receipt))
    if receipt["files"] != files:
        raise ValueError("Map presentation differs from the registered files")
    result = {"app.js": _checked(view.folder / "app.js", view.current)}
    if view.html is not None:
        old, new = view.html
        if files.get("index.html") != old:
            raise ValueError("Map entry differs from the registered publication")
        result["index.html"] = _checked(view.folder / "index.html", new)
    return result
