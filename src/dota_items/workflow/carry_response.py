"""Disjoint, pinned synthetic publication and opt-in workspace-only replay review."""

import os
import sys
from hashlib import sha256
from pathlib import Path

from dota_items.data.carry_journey import review as previous_journey
from dota_items.data.carry_response import review
from dota_items.data.source_io import read_source_bytes
from dota_items.storage import inside, json_bytes

from . import carry_journey as prior
from .carry_response_examples import example
from .carry_response_notes import notebook
from .carry_response_report import render

ROOT = Path(__file__).absolute().parents[3]
MANIFEST = "docs/acceptance/carry-response-20261218-001.json"
PAGE = "learning/exercises/carry-response.html"
OUTPUT = "reports/response-20261218/anonymous"


def public():
    """The only input is the invented classroom exercise."""
    return review(*example())


def publication(data, html):
    from dota_items.data.review_study_artifacts import source_closure

    if json_bytes(data) != json_bytes(public()) or html != render(data).encode():
        raise ValueError("Only the invented exercise can be published")
    sources = source_closure(["dota_items.workflow.carry_response"])
    for asset in (
        "learning/assets/carry-response.css",
        "learning/assets/carry-response.js",
        "scripts/review_carry_response.py",
    ):
        sources[asset] = sha256(read_source_bytes(inside(ROOT, asset))).hexdigest()
    return dict(
        schema="carry-response/1",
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

    compat = inside(ROOT, f"{prior.LOCAL}/compat-v1")
    if sha256(read_source_bytes(inside(compat, "manifest.json"))).hexdigest() != COMPAT_SHA256:
        raise ValueError("Incompatible parser")
    _dependencies()
    _resources(compat / "gem")
    path = sys.path[:]
    sys.path.insert(0, str(compat))
    try:
        parser_identity(compat, COMPAT_SHA256)
        history, frames, events = capture(prior._pinned())
        parser_identity(compat, COMPAT_SHA256)
        _resources(compat / "gem")
    finally:
        sys.path[:] = path
    reference = inside(ROOT, (Path(prior.LOCAL).parent / "sequence-replay.json").as_posix())
    if json_bytes(previous_review(frames, events)) != read_source_bytes(reference):
        raise ValueError("Overlapping observations changed")
    saved = inside(ROOT, f"{prior.OUTPUT}/journey.json")
    previous = previous_journey(history, frames, events)
    if json_bytes(previous) != read_source_bytes(saved):
        raise ValueError("Original role, route or ledger changed")
    return review(history, frames, events)


def _save(data):
    outputs = {
        "response.json": json_bytes(data),
        "carry-response.html": render(data, local=True).encode(),
        "response.md": notebook(data).encode(),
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


def local():
    """Fresh process only. Verify both source chains before opening the local archive."""
    verify()
    prior.verify()
    prior.verify_previous(prior.previous_public())
    data = _decode()
    verify()
    prior.verify()
    _save(data)
