"""Read the original #89 and #90 packets in separate blind and grading passes."""

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from itertools import islice

from dota_items.contracts.review_study import LIMITS, partition_for
from dota_items.data import lane_decision_assessment as lane
from dota_items.data import whole_wave_review as waves
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.storage import inside
from dota_items.workflow import whole_wave_inputs as native
from dota_items.workflow.review_study_processing import _frames


@dataclass(frozen=True)
class _Book:
    directory: str
    frozen_schema: str
    published_schema: str
    frozen_sha256: str
    published_sha256: str
    cases: int


# Receipts recorded in lane-decision-assessment.md and whole-wave-review.md.
KNIFE = _Book(
    "reports/lane-assessment-20261211",
    "opening-lane-frozen/1",
    "opening-lane-graded/1",
    "f5831e78cc2dac12a6e53d6cbda416ab7f25256695cc9e7b94dc21b79778fbb8",
    "49f427ee516d78cf9b6bd5c301d1e20f69850d06663ccf26fd203aa720a51bf8",
    491,
)
WAVE = _Book(
    "reports/whole-wave-20261211",
    "whole-wave-freeze/1",
    "whole-wave-review/1",
    "50d6a2b2afd4ed71b4b82761520a677c2ee8410a416f94dad161ad2851bb688b",
    "df3cd35f20cdd7169f634e4f64495ac45a9cd64e0c57da9419c1a3984eecb71b",
    2727,
)
KNIFE_ORIGINAL = "9068b1f528e5c86097794c1808ab1541099c9fa990bcc663fd2a8a54d9685afd"
KNIFE_MATCHES = 137


def status():
    """Check receipt presence only. Authenticity is checked separately on use."""
    present = {"study": inside(native.ROOT, native.RECEIPT).is_file()}
    for name, book in (("wave", WAVE), ("knife", KNIFE)):
        for stage in ("frozen", "published"):
            path = inside(native.ROOT, f"{book.directory}/{stage}/receipt.json")
            present[f"{name}_{stage}"] = path.is_file()
    return present


def _bindings():
    # The historical reader authenticates both the closeout and its study receipt.
    rows = native.load_development_sources()
    bindings = {row["match_id"]: row for row in rows}
    if (
        len(bindings) != len(rows)
        or len(rows) != LIMITS["development_matches"]
        or any(
            row["build"] != 6999
            or row["partition"] != "development"
            or partition_for(mid) != "development"
            for mid, row in bindings.items()
        )
    ):
        raise ValueError("Expected the original build 6999 development cohort")
    return bindings


def historical_matches() -> list[int]:
    return sorted(_bindings())


def _read(path, digest):
    data = read_source_bytes(path)
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Historical artifact SHA-256 mismatch at {path}")
    return parse_source_json(data)


def _packet(folder, receipt, name):
    return _read(inside(folder, f"public/{name}"), receipt["files"][name])


def _index(book, matches, followup):
    if type(followup) is not bool:
        raise ValueError("Expected a boolean follow-up phase")
    frozen = inside(native.ROOT, f"{book.directory}/frozen/receipt.json")
    path = inside(native.ROOT, f"{book.directory}/published/receipt.json") if followup else frozen
    catalog = inside(path.parent, "public/catalog.json")
    # Reuse verified indexes across matches. A replaced file invalidates its cache key.
    stamps = tuple(
        (s.st_ino, s.st_ctime_ns, s.st_size) for s in (p.stat() for p in (frozen, path, catalog))
    )
    return _verified_index(book, tuple(sorted(matches)), frozen, path, catalog, stamps)


@lru_cache(maxsize=4)
def _verified_index(book, matches, frozen, path, catalog, _stamps):
    receipt = _read(frozen, book.frozen_sha256)
    if receipt["schema"] != book.frozen_schema:
        raise ValueError("Unexpected historical freeze schema")
    if path != frozen:
        release = _read(path, book.published_sha256)
        if (
            release["schema"] != book.published_schema
            or release["frozen_sha256"] != book.frozen_sha256
            or release.get("sources") != receipt.get("sources")
            or any(release["files"].get(k) != v for k, v in receipt["files"].items())
        ):
            raise ValueError("Published inventory differs from frozen packets")
        receipt = release
    rows = _read(catalog, receipt["files"]["catalog.json"])["cases"]
    if len(rows) != book.cases or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Incomplete historical case inventory")
    registered = set(matches)
    if book == WAVE:
        if set(receipt["sources"]) != {str(mid) for mid in registered}:
            raise ValueError("Historical wave sources differ from the development cohort")
    elif receipt["original"] != KNIFE_ORIGINAL or len({r["match"] for r in rows}) != KNIFE_MATCHES:
        raise ValueError("Unexpected historical lane assessment cohort")
    for row in rows:
        mid, t = row["match"], row["t"]
        team = row["team" if book == WAVE else "side"]
        if (
            type(mid) is not int
            or mid not in registered
            or type(team) is not int
            or team not in native.SIDES
            or type(t) is not int
            or t not in (waves.ANCHORS if book == WAVE else range(native.STOP - lane.WINDOW))
            or row["id"] != f"{mid}-{team}-{t}"
        ):
            raise ValueError("Unregistered or invalid historical decision anchor")
    return path.parent, receipt, rows


def _pair(folder, receipt, row, followup, *, wave):
    key, mid, t = row["id"], row["match"], row["t"]
    before = _packet(folder, receipt, f"before/{key}.json")
    anchor = before if wave else before["case"]
    forecast = before if wave else before["assessment"]
    team, hero = (row["team"], row["actor"]) if wave else (row["side"], row["hero"])
    end = t + (waves.HORIZON if wave else lane.WINDOW)
    match = mid if wave else str(mid)
    fingerprint = forecast["fingerprint"]
    digest = waves._sha if wave else lane._digest
    if (
        not before["id"] == anchor["id"] == forecast["id"] == key
        or (anchor["team"], anchor["actor"], anchor["t"]) != (team, hero, t)
        or (forecast["match"], forecast["actor"], forecast["t"]) != (match, hero, t)
        or fingerprint != digest({k: v for k, v in forecast.items() if k != "fingerprint"})
    ):
        raise ValueError("Historical forecast differs from its frozen anchor")
    if not followup:
        return before, None
    after = _packet(folder, receipt, f"after/{key}.json")
    review = after if wave else after["review"]
    if (
        not after["id"] == review["id"] == key
        or (review["match"], review["start"], review["end"]) != (match, t, end)
        or review["fingerprint"] != fingerprint
        or wave
        and (after["team"] != team or after["before_sha256"] != fingerprint)
    ):
        raise ValueError("Historical follow-up differs from its frozen forecast")
    return before, after


def knife(*, followup: bool):
    """Load #89 without requiring the raw replay archive or the wave book."""
    folder, receipt, rows = _index(KNIFE, historical_matches(), followup)
    return [_pair(folder, receipt, row, followup, wave=False) for row in rows]


def _deaths(binding, evidence, opening):
    # #90 removes dead heroes during projection. Revisit the same authenticated
    # frames only for follow-up diagnostics. Never infer death from missing HP.
    base, manifest = native._registered(binding)
    if manifest["frames"]["sha256"] != evidence["frames_sha256"]:
        raise ValueError("Historical death evidence differs from the registered frames")
    path = verified_reference(manifest["frames"], base)
    deaths = set()
    for view, raw in zip(opening, islice(_frames(path), len(opening)), strict=True):
        if (raw["t"], raw["tick"], raw["status"]) != (view["t"], view["tick"], "observed"):
            raise ValueError("Death evidence differs from the historical opening clock")
        for hero in raw["heroes"]:
            life = hero.get("life_state")
            if (
                type(life) is int
                and life in (1, 2)
                and native._visible(hero, hero["team"]) == "visible"
            ):
                deaths.add((raw["t"], hero["hero"]))
    return deaths


def wave(mid: int, *, followup: bool):
    """Read one registered opening. Callers must slice each side at its own anchor."""
    if type(mid) is not int or partition_for(mid) != "development":
        raise ValueError("Expected a development match")
    bindings = _bindings()
    if mid not in bindings:
        raise ValueError("Unregistered historical development match")
    folder, receipt, rows = _index(WAVE, bindings, followup)
    cases = {
        row["id"]: _pair(folder, receipt, row, followup, wave=True)
        for row in rows
        if row["match"] == mid
    }
    binding = bindings[mid]
    views, evidence = native.read_match(binding, followup=followup)
    if evidence != receipt["sources"][str(mid)]:
        raise ValueError("Native wave evidence differs from the historical receipt")
    deaths = _deaths(binding, evidence, views[2]) if followup else None
    return views, evidence, cases, deaths
