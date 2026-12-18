"""Two disjoint readers. Public recomputation cannot discover a replay or load Gem."""

import sys
from hashlib import sha256
from pathlib import Path

from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.storage import inside, json_bytes

ROOT = Path(__file__).absolute().parents[3]
PLAN = "e923bbd85f87babb8812b397a7bfb50650cde1f02b59a11d1b62898daa8e9b8e"
LOCAL = "reports/macro-20261218/private"
RELEASE = "docs/acceptance/carry-macro-20261218-001"
MANIFEST = f"{RELEASE}/manifest-002.json"
PAGE = "learning/exercises/carry-macro.html"


def _published(name, expected):
    path = inside(ROOT, f"docs/acceptance/{name}")
    if not path.is_file():
        raise ValueError("Expected a public aggregate")
    raw = read_source_bytes(path)
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Changed registered aggregate")
    return parse_source_json(raw)


def public():
    from dota_items.data.carry_macro_coverage import summarize

    plan = _published("carry-macro-plan-001.json", PLAN)
    inputs = {name: _published(name, digest) for name, digest in plan["inputs"].items()}
    return {"plan_sha256": PLAN, **summarize(plan, inputs)}


def publication(public_data, html):
    """Record public dependencies only. No fixture references or gameplay data."""
    from dota_items.data.review_study_artifacts import source_closure

    sources = source_closure(
        ["dota_items.workflow.carry_macro", "dota_items.workflow.carry_macro_report"]
    )
    for name in ("learning/assets/carry-macro.css", "scripts/review_carry_macro.py"):
        sources[name] = sha256(read_source_bytes(inside(ROOT, name))).hexdigest()
    plan = _published("carry-macro-plan-001.json", PLAN)
    return dict(
        schema="carry-macro-publication/1",
        scope=plan["scope"],
        plan_sha256=PLAN,
        inputs=plan["inputs"],
        source_sha256=sources,
        outputs={
            f"{RELEASE}/coverage.json": sha256(json_bytes(public_data)).hexdigest(),
            PAGE: sha256(html).hexdigest(),
        },
    )


def verify(public_data):
    from .carry_macro_report import render

    html = render(public_data).encode()
    expected = {
        f"{RELEASE}/coverage.json": json_bytes(public_data),
        PAGE: html,
        MANIFEST: json_bytes(publication(public_data, html)),
    }
    for name, contents in expected.items():
        path = inside(ROOT, name)
        if not path.is_file() or read_source_bytes(path) != contents:
            raise ValueError("Public output or source identity changed")


def _fixture_bytes():
    # The private record was copied from the publisher at acquisition. This guards
    # against local drift. It does not authenticate a user-supplied replacement pair.
    record = inside(ROOT, f"{LOCAL}/fixture.json")
    demo = inside(ROOT, f"{LOCAL}/fixture.dem")
    if not record.is_file() or not demo.is_file():
        raise ValueError("Missing local test fixture")
    meta = parse_source_json(read_source_bytes(record, max_bytes=4096))
    if (
        meta["source"] != "whanyu1212/gem-dota"
        or type(meta["dem_size_bytes"]) is not int
        or not 0 < meta["dem_size_bytes"] <= 128 * 1024**2
        or meta["dem_size_bytes"] != demo.stat().st_size
    ):
        raise ValueError("Unexpected test fixture metadata")
    payload = read_source_bytes(demo, max_bytes=meta["dem_size_bytes"])
    if len(payload) != meta["dem_size_bytes"] or sha256(payload).hexdigest() != meta["dem_sha256"]:
        raise ValueError("Test fixture differs from the local manifest")
    return payload


def local():
    """For the explicitly approved fixture in a fresh process. No directory scanning."""
    from dota_items.data.carry_macro import review
    from dota_items.sources.carry_macro_replay import capture
    from dota_items.sources.gem_camp_evidence import COMPAT_SHA256
    from dota_items.sources.replay_capture_bundle import parser_identity
    from dota_items.workflow.review_study_environment import _dependencies, _resources

    compat = inside(ROOT, f"{LOCAL}/compat-v1")
    manifest = inside(compat, "manifest.json")
    if sha256(read_source_bytes(manifest)).hexdigest() != COMPAT_SHA256:
        raise ValueError("Expected the registered compatibility profile")
    _dependencies()
    _resources(compat / "gem")
    sys.path.insert(0, str(compat))
    try:
        parser_identity(compat, COMPAT_SHA256)
        frames, events = capture(_fixture_bytes())
        parser_identity(compat, COMPAT_SHA256)
        _resources(compat / "gem")
    finally:
        sys.path.pop(0)
    return review(frames, events)
