"""Disjoint, pinned synthetic publication and opt-in workspace-only replay review."""

import os
import sys
from hashlib import sha256
from pathlib import Path

from dota_items.data.carry_journey import review
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.storage import inside, json_bytes
from dota_items.workflow.carry_macro import LOCAL, _fixture_bytes
from dota_items.workflow.carry_macro import public as previous_public
from dota_items.workflow.carry_macro import verify as verify_previous

from .carry_journey_examples import example
from .carry_journey_notes import notebook
from .carry_journey_report import render

ROOT = Path(__file__).absolute().parents[3]
MANIFEST = "docs/acceptance/carry-journey-20261218-001.json"
PAGE = "learning/exercises/carry-journey.html"
OUTPUT = "reports/route-20261218/anonymous"


def public():
    """The only input is the invented classroom exercise."""
    return review(*example())


def publication(data, html):
    from dota_items.data.review_study_artifacts import source_closure

    if json_bytes(data) != json_bytes(public()) or html != render(data).encode():
        raise ValueError("Only the invented exercise can be published")
    sources = source_closure(["dota_items.workflow.carry_journey"])
    for asset in (
        "learning/assets/carry-journey.css",
        "learning/assets/carry-journey.js",
        "scripts/review_carry_journey.py",
    ):
        sources[asset] = sha256(read_source_bytes(inside(ROOT, asset))).hexdigest()
    return dict(
        schema="carry-journey/1",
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


def _pinned():
    """Recheck the previous local receipt. It is a drift check, not a new trust root."""
    original = inside(ROOT, f"{LOCAL}/manifest.json")
    pins = parse_source_json(read_source_bytes(original))["inputs"]
    record = read_source_bytes(inside(ROOT, f"{LOCAL}/fixture.json"), max_bytes=4096)
    if sha256(record).hexdigest() != pins["fixture.json"]:
        raise ValueError("Fixture metadata changed")
    payload = _fixture_bytes()
    if sha256(payload).hexdigest() != pins["fixture.dem"]:
        raise ValueError("Unexpected fixture identity")
    return payload


def _decode():
    from dota_items.data.carry_macro import review as previous_review
    from dota_items.sources.carry_journey_replay import capture
    from dota_items.sources.gem_camp_evidence import COMPAT_SHA256
    from dota_items.sources.replay_capture_bundle import parser_identity
    from dota_items.workflow.review_study_environment import _dependencies, _resources

    compat = inside(ROOT, f"{LOCAL}/compat-v1")
    if sha256(read_source_bytes(inside(compat, "manifest.json"))).hexdigest() != COMPAT_SHA256:
        raise ValueError("Incompatible parser")
    _dependencies()
    _resources(compat / "gem")
    path = sys.path[:]
    sys.path.insert(0, str(compat))
    try:
        parser_identity(compat, COMPAT_SHA256)
        history, frames, events = capture(_pinned())
        parser_identity(compat, COMPAT_SHA256)
        _resources(compat / "gem")
    finally:
        sys.path[:] = path
    reference = inside(ROOT, (Path(LOCAL).parent / "sequence-replay.json").as_posix())
    if json_bytes(previous_review(frames, events)) != read_source_bytes(reference):
        raise ValueError("Overlapping observations changed")
    return review(history, frames, events)


def _save(data):
    outputs = {
        "journey.json": json_bytes(data),
        "carry-journey.html": render(data, local=True).encode(),
        "journey.md": notebook(data).encode(),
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
    verify_previous(previous_public())
    _save(_decode())
