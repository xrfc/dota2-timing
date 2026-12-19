"""Disjoint, pinned synthetic publication and opt-in workspace-only replay review."""

import os
import sys
from hashlib import sha256
from pathlib import Path

from dota_items.data.carry_exit import from_response, review
from dota_items.data.carry_journey import review as previous_journey
from dota_items.data.carry_response import review as previous_response
from dota_items.data.source_io import read_source_bytes
from dota_items.storage import inside, json_bytes

from . import carry_journey as original
from . import carry_response as prior
from .carry_exit_examples import example
from .carry_exit_report import render
from .carry_exit_story import notebook

ROOT = Path(__file__).absolute().parents[3]
MANIFEST = "docs/acceptance/carry-exit-20261218-001.json"
PAGE = "learning/exercises/carry-exit.html"
OUTPUT = "reports/exit-20261218/anonymous"


def public():
    """The only input is the invented classroom exercise."""
    return review(*example())


def publication(data, html):
    from dota_items.data.review_study_artifacts import source_closure

    if json_bytes(data) != json_bytes(public()) or html != render(data).encode():
        raise ValueError("Only the invented exercise can be published")
    sources = source_closure(["dota_items.workflow.carry_exit"])
    for asset in (
        "learning/assets/carry-exit.css",
        "learning/assets/carry-exit.js",
        "scripts/review_carry_exit.py",
    ):
        sources[asset] = sha256(read_source_bytes(inside(ROOT, asset))).hexdigest()
    return dict(
        schema="carry-exit/1",
        scope="invented-exercise-only",
        source_sha256=sources,
        exercise_sha256=sha256(json_bytes(data)).hexdigest(),
        notebook_sha256=sha256(notebook(data).encode()).hexdigest(),
        outputs={PAGE: sha256(html).hexdigest()},
    )


def verify():
    data = public()
    html = render(data).encode()
    for name, raw in ((PAGE, html), (MANIFEST, json_bytes(publication(data, html)))):
        path = inside(ROOT, name)
        if not path.is_file() or read_source_bytes(path) != raw:
            raise ValueError("Source, synthetic exercise or page changed")


def _decode():
    from dota_items.data.carry_macro import review as previous_review
    from dota_items.sources.carry_response_replay import capture
    from dota_items.sources.gem_camp_evidence import COMPAT_SHA256
    from dota_items.sources.replay_capture_bundle import parser_identity
    from dota_items.workflow.review_study_environment import _dependencies, _resources

    compat = inside(ROOT, f"{original.LOCAL}/compat-v1")
    if sha256(read_source_bytes(inside(compat, "manifest.json"))).hexdigest() != COMPAT_SHA256:
        raise ValueError("Incompatible parser")
    _dependencies()
    _resources(compat / "gem")
    path = sys.path[:]
    sys.path.insert(0, str(compat))
    try:
        parser_identity(compat, COMPAT_SHA256)
        history, frames, events = capture(original._pinned())
        parser_identity(compat, COMPAT_SHA256)
        _resources(compat / "gem")
    finally:
        sys.path[:] = path
    reference = inside(ROOT, (Path(original.LOCAL).parent / "sequence-replay.json").as_posix())
    if json_bytes(previous_review(frames, events)) != read_source_bytes(reference):
        raise ValueError("Overlapping observations changed")
    saved = inside(ROOT, f"{original.OUTPUT}/journey.json")
    previous = previous_journey(history, frames, events)
    if json_bytes(previous) != read_source_bytes(saved):
        raise ValueError("Original role, route or ledger changed")
    earlier = previous_response(history, frames, events)
    reference = inside(ROOT, f"{prior.OUTPUT}/response.json")
    if json_bytes(earlier) != read_source_bytes(reference):
        raise ValueError("Earlier support signals or evidence changed")
    return from_response(history, frames, events, earlier)


def _save(data):
    outputs = {
        "exit.json": json_bytes(data),
        "carry-exit.html": render(data, local=True).encode(),
        "exit.md": notebook(data).encode(),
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
                raise ValueError("Refusing to replace an existing review")
        else:
            pending.append((destination, contents))
    for destination, contents in pending:
        fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(contents)


def _chain():
    verify()
    prior.verify()
    original.verify()
    original.verify_previous(original.previous_public())


def local():
    """Fresh process only. Check every earlier projection before and after replay."""
    _chain()
    data = _decode()
    _chain()
    _save(data)
