"""Only the constructed lessons can reach the publication. Private input is pinned locally."""

import os
from hashlib import sha256
from pathlib import Path

from dota_items.data.carry_defense import from_relay, review
from dota_items.data.source_io import read_source_bytes
from dota_items.storage import inside, json_bytes

from . import carry_relay as previous
from .carry_defense_examples import example
from .carry_relay_examples import example as earlier_exercise

ROOT = Path(__file__).absolute().parents[3]
PAGE = "learning/exercises/carry-defense.html"
MANIFEST = "docs/acceptance/carry-defense-20261219-001.json"
OUTPUT = "reports/defense-20261219/anonymous"


def public():
    return {"exercise": review(*example()), "prior": review(*earlier_exercise())}


def publication():
    """Generate from the two invented inputs only. There is no caller-supplied payload."""
    from dota_items.data.review_study_artifacts import source_closure

    from .carry_defense_notes import notebook
    from .carry_defense_report import render

    data = public()
    html = render(data).encode()
    sources = source_closure(["dota_items.workflow.carry_defense"])
    for asset in (
        "learning/assets/carry-defense.css",
        "learning/assets/carry-defense.js",
        "scripts/review_carry_defense.py",
    ):
        sources[asset] = sha256(read_source_bytes(inside(ROOT, asset))).hexdigest()
    manifest = dict(
        schema="carry-defense/1",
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
    """One capture, with all earlier projections verified before making a new one."""
    args = previous._observations()
    relay = previous.from_routes(*args)
    path = inside(ROOT, f"{previous.OUTPUT}/relay.json")
    if json_bytes({"review": relay}) != read_source_bytes(path):
        raise ValueError("A prior review changed")
    return relay, *args[1:]


def _save(data):
    from .carry_defense_notes import notebook
    from .carry_defense_report import render

    outputs = {
        "defense.json": json_bytes(data),
        "defense.md": notebook(data, local=True).encode(),
        "carry-defense.html": render(data, local=True).encode(),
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
    data = {"review": from_relay(*_observations())}
    _chain()
    _save(data)
