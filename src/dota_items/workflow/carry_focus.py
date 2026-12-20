"""Publish only invented inputs. The local path can read a sealed pair, never a replay."""

import os
from hashlib import sha256
from pathlib import Path

from dota_items.data.carry_focus import review
from dota_items.data.carry_recovery import with_pace
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.storage import inside, json_bytes

from . import carry_pace, carry_recovery
from .carry_focus_notes import notebook
from .carry_focus_report import render
from .carry_pace_examples import example as pace_lesson
from .carry_recovery_examples import example as recovery_lesson

ROOT = Path(__file__).absolute().parents[3]
PAGE = "learning/exercises/carry-focus.html"
MANIFEST = "docs/acceptance/carry-focus-20261220-001.json"
OUTPUT = carry_recovery.OUTPUT
RECEIPT = "focus-input.json"
PAIR = (
    "pace.json",
    "pace.md",
    "carry-pace.html",
    "recovery.json",
    "recovery.md",
    "carry-recovery.html",
)


def public():
    """Neither workspace files nor callers can supply a match to the release builder."""
    return {
        "pace": review(*with_pace(*pace_lesson())),
        "recovery": review(*with_pace(*recovery_lesson())),
    }


def _sha(raw):
    return sha256(raw).hexdigest()


def publication():
    from dota_items.data.review_study_artifacts import source_closure

    data = public()
    html = render(data).encode()
    sources = source_closure(["dota_items.workflow.carry_focus"])
    for path in (
        "scripts/review_carry_focus.py",
        "learning/assets/carry-focus.js",
        "learning/assets/carry-focus.css",
        carry_pace.PAGE,
        carry_pace.MANIFEST,
        carry_recovery.PAGE,
        carry_recovery.MANIFEST,
        *(
            f"learning/assets/carry-{name}.{ext}"
            for name in ("pace", "recovery")
            for ext in ("css", "js")
        ),
    ):
        sources[path] = _sha(read_source_bytes(inside(ROOT, path)))
    meta = dict(
        schema="carry-focus/1",
        scope="invented-exercises-only",
        exercise_sha256=_sha(json_bytes(data)),
        notebook_sha256=_sha(notebook(data).encode()),
        source_sha256=sources,
        outputs={PAGE: _sha(html)},
    )
    return {PAGE: html, MANIFEST: json_bytes(meta)}


def verify():
    for path, raw in publication().items():
        if read_source_bytes(inside(ROOT, path)) != raw:
            raise ValueError("Changed focus page, inputs or implementation")


def _path(folder, name):
    p = inside(folder, name)
    if p.exists():
        metadata = p.stat()
        if (
            not p.is_file()
            or metadata.st_mode & 0o077
            or metadata.st_nlink != 1
            or metadata.st_uid != os.getuid()
        ):
            raise ValueError("Private regular file required")
    return p


def _read_pair(folder):
    """The receipt guards against drift. The trusted root remains the original workspace."""
    path = _path(folder, RECEIPT)
    receipt = read_source_bytes(path, max_bytes=4096)
    files = {}
    reports = []
    for name in PAIR:
        raw = read_source_bytes(_path(folder, name))
        files[name] = _sha(raw)
        if name.endswith(".json"):
            payload = parse_source_json(raw)
            if set(payload) != {"review"} or json_bytes(payload) != raw:
                raise ValueError("Unrecognized local projection")
            reports.append(payload["review"])
    expected = dict(
        schema="carry-focus-input/1",
        upstream=_sha(read_source_bytes(inside(ROOT, carry_recovery.MANIFEST))),
        files=files,
    )
    if receipt != json_bytes(expected):
        raise ValueError("Incorrect pair receipt")
    return _sha(receipt), reports


def _save(folder, outputs):
    pending = []
    for name, contents in outputs.items():
        path = _path(folder, name)
        if path.exists():
            if read_source_bytes(path) != contents:
                raise ValueError("Refusing to overwrite a different report")
        else:
            pending.append((path, contents))
    for path, contents in pending:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(contents)


def _folder():
    p = inside(ROOT, OUTPUT)
    if not p.is_dir() or p.stat().st_mode & 0o077 or p.stat().st_uid != os.getuid():
        raise ValueError("Expected the original private directory")
    return p


def local():
    """Derive the briefing from the one-time report pair. No fixture API or path input."""
    verify()
    folder = _folder()
    seal, pair = _read_pair(folder)
    data = {"review": review(*pair)}
    outputs = {
        "focus.json": json_bytes(data),
        "focus.md": notebook(data, local=True).encode(),
        "carry-focus.html": render(data, local=True).encode(),
    }
    outputs["focus-receipt.json"] = json_bytes(
        dict(
            schema="carry-focus-local/1",
            input_sha256=seal,
            implementation=_sha(read_source_bytes(inside(ROOT, MANIFEST))),
            outputs={name: _sha(raw) for name, raw in outputs.items()},
        )
    )
    verify()
    if folder != _folder() or _read_pair(folder)[0] != seal:
        raise ValueError("Review changed during processing")
    _save(folder, outputs)
