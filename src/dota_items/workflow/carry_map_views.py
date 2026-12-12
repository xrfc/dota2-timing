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
        "b8f8abbff3fbe2d0cb5b7dec70e8a2b35d6b91d51a947aa18dca5afc6b9d5f7d",
    ),
    "whole": View(
        "df3cd35f20cdd7169f634e4f64495ac45a9cd64e0c57da9419c1a3984eecb71b",
        Path(__file__).with_name("whole_wave_ui"),
        "d7954eb2ffc81cb046cbfd4fc7a27fd3d16098cdfbc99d8dc83af5c84b878f3e",
        "7695ae51baae655f2f858fa50b746413fa869f8cbc4d6eb5c49637d3f610a2d7",
    ),
    "swing": View(
        "2417fb35c064663e06271be0ec66bb34a706a2f73bbf45420bda6624a07b99ba",
        Path(__file__).with_name("last_hit_ui"),
        "07c821a69d66e824ae67a1bf0324f3c7afc8c361f01dc15ba8cd8255596dd631",
        "f366e2767f68104c3b8f8701f3b507ad8ab54eb873cbfa8449b9b40225b1e0a6",
        (
            "9ca5a7527d4805a7e6df1c344f1a82d2e865407bf7866046f3f24c2adc408e65",
            "42ff2258a21e56acb91a31f6080e1363aaac850dd439230ce6c6ad4cfc03ce96",
        ),
    ),
    "arrival": View(
        "fe3ad4761047bb3417ba9a5c534f68024bb7c2565463e9bef1704069aedd41f6",
        Path(__file__).with_name("attack_arrival_ui"),
        "37d65f2fb07537d8671b88c36c185c630bbe5bdd87cda2a43501e88406737f74",
        "124a1ab0975aa7118e5c8d17069141f60556e115804eb66c8bd4219ebbf0920a",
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
