"""One shared observation for the original pace and the new post-fight review."""

import os
from hashlib import sha256
from pathlib import Path

from dota_items.data.carry_recovery import reconcile, review, with_pace
from dota_items.data.source_io import read_source_bytes
from dota_items.storage import inside, json_bytes

from . import carry_pace as previous
from .carry_pace_examples import example as earlier_exercise
from .carry_recovery_examples import example

ROOT = Path(__file__).absolute().parents[3]
PAGE = "learning/exercises/carry-recovery.html"
MANIFEST = "docs/acceptance/carry-recovery-20261220-001.json"
OUTPUT = "reports/recovery-20261220/anonymous"


def public():
    return {"exercise": review(*example()), "prior": review(*earlier_exercise())}


def publication():
    """Generate from the two invented inputs only. There is no caller-supplied payload."""
    from dota_items.data.review_study_artifacts import source_closure

    from .carry_recovery_notes import notebook
    from .carry_recovery_report import render

    data = public()
    html = render(data).encode()
    sources = source_closure(["dota_items.workflow.carry_recovery"])
    for asset in (
        "learning/assets/carry-recovery.css",
        "learning/assets/carry-recovery.js",
        "scripts/review_carry_recovery.py",
        previous.PAGE,  # Retain the link to the corresponding earlier classroom timeline.
    ):
        sources[asset] = sha256(read_source_bytes(inside(ROOT, asset))).hexdigest()
    manifest = dict(
        schema="carry-recovery/1",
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


def _outputs(pace, result):
    from . import carry_pace_notes, carry_pace_report
    from .carry_recovery_notes import notebook
    from .carry_recovery_report import render

    reconcile(pace["review"], result["review"])
    return {
        "pace.json": json_bytes(pace),
        "pace.md": carry_pace_notes.notebook(pace, local=True).encode(),
        "carry-pace.html": carry_pace_report.render(pace, local=True).encode(),
        "recovery.json": json_bytes(result),
        "recovery.md": notebook(result, local=True).encode(),
        "carry-recovery.html": render(result, local=True).encode(),
    }


def _save(pace, result):
    """Check all six paths before creating any file. Never replace an existing report."""
    outputs = _outputs(pace, result)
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
    defense, history, frames, events = previous._observations()
    pace, result = with_pace(history, frames, events, require_defense=defense)
    _chain()
    _save({"review": pace}, {"review": result})
