"""Only the constructed lessons can reach the publication. Private input is pinned locally."""

import os
import sys
from hashlib import sha256
from pathlib import Path

from dota_items.data.carry_exit import from_response
from dota_items.data.carry_routes import review, with_map
from dota_items.data.source_io import read_source_bytes
from dota_items.storage import inside, json_bytes

from . import carry_exit as previous
from . import carry_journey as original
from . import carry_response
from .carry_exit_examples import example as earlier_exercise
from .carry_routes_examples import example

ROOT = Path(__file__).absolute().parents[3]
PAGE = "learning/exercises/carry-routes.html"
MANIFEST = "docs/acceptance/carry-routes-20261219-001.json"
OUTPUT = "reports/routes-20261219/anonymous"


def public():
    return {"forks": review(*example()), "practice": review(*earlier_exercise())}


def publication():
    """Generate from the two invented inputs only. There is no caller-supplied payload."""
    from dota_items.data.review_study_artifacts import source_closure

    from .carry_routes_notes import notebook
    from .carry_routes_report import render

    data = public()
    html = render(data).encode()
    sources = source_closure(["dota_items.workflow.carry_routes"])
    for asset in (
        "learning/assets/carry-routes.css",
        "learning/assets/carry-routes.js",
        "scripts/review_carry_routes.py",
    ):
        sources[asset] = sha256(read_source_bytes(inside(ROOT, asset))).hexdigest()
    manifest = dict(
        schema="carry-routes/1",
        scope="invented-exercises-only",
        source_sha256=sources,
        exercise_sha256=sha256(json_bytes(data)).hexdigest(),
        notebook_sha256=sha256(notebook(data).encode()).hexdigest(),
        outputs={PAGE: sha256(html).hexdigest()},
    )
    return {PAGE: html, MANIFEST: json_bytes(manifest)}


def verify():
    for name, raw in publication().items():
        if read_source_bytes(inside(ROOT, name)) != raw:
            raise ValueError("Source, exercise or offline report changed")


def _observations():
    """Use the existing capture as-is. A single parse must reproduce every prior projection."""
    from dota_items.data.carry_journey import review as journey
    from dota_items.data.carry_macro import review as macro
    from dota_items.data.carry_response import review as response
    from dota_items.sources.carry_response_replay import capture
    from dota_items.sources.gem_camp_evidence import COMPAT_SHA256
    from dota_items.sources.replay_capture_bundle import parser_identity

    from .review_study_environment import _dependencies, _resources

    compat = inside(ROOT, f"{original.LOCAL}/compat-v1")
    if sha256(read_source_bytes(inside(compat, "manifest.json"))).hexdigest() != COMPAT_SHA256:
        raise ValueError("Incompatible parser")
    _dependencies()
    _resources(compat / "gem")
    before = sys.path[:]
    sys.path.insert(0, str(compat))
    try:
        parser_identity(compat, COMPAT_SHA256)
        history, frames, events = capture(original._pinned())
        parser_identity(compat, COMPAT_SHA256)
        _resources(compat / "gem")
    finally:
        sys.path[:] = before

    def require(path, projection):
        if json_bytes(projection) != read_source_bytes(inside(ROOT, path)):
            raise ValueError("A prior review changed")

    require(
        (Path(original.LOCAL).parent / "sequence-replay.json").as_posix(), macro(frames, events)
    )
    require(f"{original.OUTPUT}/journey.json", journey(history, frames, events))
    earlier = response(history, frames, events)
    require(f"{carry_response.OUTPUT}/response.json", earlier)
    arrivals = from_response(history, frames, events, earlier)
    require(f"{previous.OUTPUT}/exit.json", arrivals)
    return arrivals, history, frames, events


def _save(data):
    from .carry_routes_notes import notebook
    from .carry_routes_report import render

    outputs = {
        "routes.json": json_bytes(data),
        "routes.md": notebook(data, local=True).encode(),
        "carry-routes.html": render(data, local=True).encode(),
    }
    folder = inside(ROOT, OUTPUT)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if folder.stat().st_mode & 0o077:
        raise ValueError("Private output directory required")
    pending = []
    for name, contents in outputs.items():
        destination = inside(folder, name)
        if destination.exists():
            if (
                not destination.is_file()
                or destination.stat().st_mode & 0o077
                or destination.stat().st_nlink != 1
                or read_source_bytes(destination) != contents
            ):
                raise ValueError("Existing review must stay unchanged")
        else:
            pending.append((destination, contents))
    for destination, contents in pending:
        fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(contents)


def _chain():
    verify()
    previous._chain()


def local():
    """Fresh process only. Authorization to use this registered replay is separate."""
    _chain()
    data = {"review": with_map(*_observations())}
    _chain()
    _save(data)
