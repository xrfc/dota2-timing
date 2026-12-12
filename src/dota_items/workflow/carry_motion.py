"""Read-only diagnostics on 006 development rows, with no release or validation loader."""

import math
import stat
from collections import Counter
from hashlib import sha256

from dota_items.data import carry_clock, carry_contact
from dota_items.data import carry_clock_metrics as clock
from dota_items.data import carry_launch_motion as motion
from dota_items.data import carry_motion_scores as scores
from dota_items.data.source_io import (
    MAX_BYTES,
    AuditInputError,
    parse_source_json,
    read_source_bytes,
)
from dota_items.storage import digest, inside
from dota_items.workflow import carry_calibration as calibration
from dota_items.workflow import carry_clock as study
from dota_items.workflow import carry_cohort as cohort

SOURCE = "61a70faf045b3de0b7937dd9549f6d2e5d2cfa61ef4c3199fcf1940ec697857d"
CALIBRATION = "846443023ed0f177c567cd7c92063570ad439e55c95d715a9a80b777c3a9fd9e"
ATTRIBUTION = "e93fd65100323f0e1ef17d065a8733e27096a58688939670381582a1a567a821"
SPLIT = "development"


def _read(path, expected, *, compressed=False):
    raw = read_source_bytes(path)
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Changed development evidence")
    if compressed:
        import zstandard

        try:
            raw = zstandard.ZstdDecompressor().decompress(raw, allow_extra_data=False)
        except zstandard.ZstdError as exc:
            raise ValueError("Invalid compressed development evidence") from exc
    return parse_source_json(raw)


def _regular(path):
    """Check an original before reading it or reporting its availability."""
    root = cohort.REPO
    info = inside(root, path.relative_to(root).as_posix()).stat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Expected a regular file")
    if info.st_size > MAX_BYTES:
        raise AuditInputError("Exceeds the reader limit")


def _read_archive(path, expected, *, compressed=False):
    _regular(path)
    return _read(path, expected, compressed=compressed)


def _original():
    source = _read(cohort.REPO / "docs/acceptance/carry-clock-006.json", SOURCE)
    if source["schema"] != "carry-clock-acceptance/1" or source[SPLIT]["matches"] != 30:
        raise ValueError("Expected the original 006 development report")
    return source


def public():
    """The published table identifies selection rates, not the direction of motion."""
    dev = _original()[SPLIT]
    groups = dev["groups"]
    result = {}
    for key in ("all", "carry", *clock.LAUNCH, "hero_at_launch"):
        group = groups[key]
        total, paired, scored = (group[k] for k in ("count", "paired", "scored"))
        if not 0 <= scored <= paired <= total:
            raise ValueError("Invalid launch population")
        result[key] = {
            "count": total,
            "scored": scored,
            "paired": paired,
            "unpaired": total - paired,
            "coverage": scored / total if total else None,
            "matches": group["measured_matches"],
            "receipt": group["log"]["receipt"] if scored else None,
        }
    for field in ("count", "scored", "paired"):
        if sum(result[k][field] for k in clock.LAUNCH) != result["all"][field]:
            raise ValueError("Competition groups do not partition eligible launches")

    # Launch-weighted diagnostics, kept separate from the match-weighted errors.
    def share(field):
        total = result["all"][field]
        return result["competition"][field] / total if total else None

    competing = result["competition"]["coverage"]
    quiet = result["no_competition"]["coverage"]
    return {
        "schema": "carry-motion-coverage/1",
        "competition_share": {k: share(k) for k in ("count", "scored", "unpaired")},
        "coverage_difference": competing - quiet
        if competing is not None and quiet is not None
        else None,
        "source_sha256": SOURCE,
        "matches": dev["matches"],
        "development_only": True,
        "real_fits": 0,
        "directions_available": False,
        "groups": result,
        "within_match": dev["within_match_competition_minus_alone"]["launch"],
    }


def pairing():
    """Use only published, development-side endpoint and clock marginals."""
    from dota_items.data import carry_competition

    folder = cohort.REPO / "docs/acceptance"
    earlier = _read(folder / "carry-calibration-004.json", CALIBRATION)
    pairs = _read(folder / "carry-attribution-005.json", ATTRIBUTION)
    source = _original()
    return {
        "schema": "carry-competition-coverage/1",
        "development_only": True,
        "matches": source[SPLIT]["matches"],
        "real_fits": 0,
        "directions_available": False,
        "source_sha256": {
            "calibration": CALIBRATION,
            "attribution": ATTRIBUTION,
            "clock": SOURCE,
        },
        **carry_competition.summarize(earlier, pairs, source),
    }


def endpoints():
    """Use only the original public aggregates, including both 007 checks."""
    from dota_items.data import carry_endpoint_overlap

    files = {
        "followup": (
            "followup-003",
            "841a098009c64b499fb07dcc9d61179e3d063263480266d0ce182671e1e15956",
        ),
        "calibration": ("calibration-004", CALIBRATION),
        "attribution": ("attribution-005", ATTRIBUTION),
        "clock": ("clock-006", SOURCE),
        "coverage": (
            "motion-coverage-007",
            "d84fb7460da9d289504a5a892c646b93c7b8b15c46e19e2286b5ee643f16810b",
        ),
        "pairing": (
            "competition-007",
            "cf00b7c7fd4bc61634acf2a6d68c265b4f19412b9e04a3c04476b606a688875c",
        ),
    }
    folder = cohort.REPO / "docs/acceptance"
    reports = {
        k: _read_archive(folder / f"carry-{name}.json", sha) for k, (name, sha) in files.items()
    }
    sources = {k: sha for k, (_, sha) in files.items()}
    if reports["coverage"]["source_sha256"] != SOURCE or reports["pairing"]["source_sha256"] != {
        k: sources[k] for k in ("calibration", "attribution", "clock")
    }:
        raise ValueError("Unexpected 007 source reports")
    return {
        "schema": "carry-endpoint-overlap/1",
        "development_only": True,
        "matches": reports["clock"][SPLIT]["matches"],
        "real_fits": 0,
        "directions_available": False,
        "source_sha256": sources,
        **carry_endpoint_overlap.summarize(**reports),
    }


def _development(source, ids):
    expected = source[SPLIT]
    report = _read_archive(study.ROOT / "experiment/development.json", expected["report_sha256"])
    binding = report["binding"]
    games = report["matches"]
    keys = {str(m) for m in ids}
    if (
        len(ids) != len(keys)
        or len(ids) != expected["matches"]
        or set(games) != keys
        or set(report["receipts"]) != keys
        or report["schema"] != "carry-clock-evaluation/1"
        or report["split"] != SPLIT
        or report["frozen_sha256"] is not None
        or binding["development"] != report["receipts"]
        or binding["code_sha256"] != source["code_sha256"]
        or study.version() != source["code_sha256"]
        or binding["capture_sha256"] != source["capture_sha256"]
        or cohort.capture_version() != source["capture_sha256"]
        or binding["contact_sha256"] != source["contact_sha256"]
        or binding["protocol_sha256"] != study.PROTOCOL
        or dict(Counter(str(g["build"]) for g in games.values())) != expected["builds"]
    ):
        raise ValueError("Expected original development roster, code and receipts")
    recomputed = clock.aggregate(study.protocol(), SPLIT, games)
    if digest(recomputed) != digest(report["summary"]) or any(
        v != expected[k] for k, v in recomputed.items()
    ):
        raise ValueError("Changed development totals")
    return report


def _receipt(mid, report):
    key = str(mid)
    game = report["matches"][key]
    receipt = _read_archive(
        calibration.paths(calibration.ROOT, SPLIT, mid)[1], report["receipts"][key]
    )
    binding = receipt["binding"]
    if (
        game["match_id"] != mid
        or binding["match_id"] != mid
        or binding["split"] != SPLIT
        or binding["frozen_model_sha256"] is not None
        or binding["protocol_sha256"] != cohort.PROTOCOL
        or binding["capture_version"] != report["binding"]["capture_sha256"]
        or receipt["protocol_sha256"] != calibration.PROTOCOL
        or receipt["contact_version"] != report["binding"]["contact_sha256"]
    ):
        raise ValueError("Wrong capture or development receipt")
    return receipt


def _read_game(mid, report):
    receipt = _receipt(mid, report)
    game = report["matches"][str(mid)]
    binding = receipt["binding"]
    record = _read_archive(
        study.ROOT / f"experiment/rows/development/{mid}.json", game["rows_sha256"]
    )
    lane = _read_archive(
        cohort.evidence_path(cohort.ROOT, SPLIT, mid), receipt["lane_sha256"], compressed=True
    )
    if (
        record["match_id"] != mid
        or record["build"] != game["build"]
        or lane["identity"]["game_build"] != game["build"]
        or lane["identity"]["match_id"] != mid
        or lane["binding"] != binding
    ):
        raise ValueError("Mismatched development launch archive")
    return record, lane


def _game(record, lane, expected):
    rows = record["rows"]
    moves = motion.rows(lane, [row["launch_id"] for row in rows])
    # The motion pass receives no 006 rows, endpoint fields, or fitted offsets.
    attacks = {a["launch_id"]: a for a in lane["attacks"] if a["kind"] == "projectile"}
    # 006 saved damage times in raw ticks, not the replay tick of the event.
    # Check an adjacent bracket exists without selecting a new damage event.
    packets = carry_contact._Packets(lane["packets"])
    brackets = {
        (previous, p["raw"])
        for p in packets.rows
        if (previous := carry_clock._previous(packets, p)) is not None
    }
    for row in rows:
        if row["status"] != "scored":
            continue
        a = attacks[row["launch_id"]]
        rounding = row.get("rounding_error_ticks")
        if (
            any(
                type(row.get(f"{event}_{field}")) is not int
                for event in ("launch", "damage")
                for field in ("previous", "wire", "raw")
            )
            or any(type(a.get(k)) is not int for k in ("tick", "raw", "wire_launch_tick"))
            or row["launch_previous"] != carry_clock._previous(packets, a)
            or row["launch_raw"] != a["raw"]
            or row["launch_wire"] != a["wire_launch_tick"]
            or not row["launch_previous"] < row["launch_wire"] <= row["launch_raw"]
            or row["damage_previous"] < row["launch_raw"]
            or not row["damage_previous"] < row["damage_wire"] <= row["damage_raw"]
            or (row["damage_previous"], row["damage_raw"]) not in brackets
            or type(rounding) not in (float, int)
            or not 0 <= rounding <= carry_clock.LOG_TOLERANCE
            or any(
                type(a.get(k)) not in (float, int) or not math.isfinite(a[k])
                for k in ("distance", "speed")
            )
            or a["speed"] <= 0
            or a["distance"] < 0
            or row["predicted_s"] != a["distance"] / a["speed"]
        ):
            raise ValueError("Different launch clocks, damage bracket or travel time")
    if digest(clock.score(rows, record["bias_s"])) != digest(expected):
        raise ValueError("Original 006 receipt baseline does not reproduce")
    return scores.score(record, {"match_id": lane["identity"]["match_id"], "rows": moves})


def development():
    source = _original()
    ids = sorted(cohort.matches(SPLIT))
    report = _development(source, ids)
    games = {}
    for mid in ids:
        games[str(mid)] = _game(*_read_game(mid, report), report["matches"][str(mid)]["metrics"])
    result = scores.aggregate(games)
    for key in ("all", "carry", *clock.LAUNCH):
        ref = source[SPLIT]["groups"][key]
        got = result["groups"]["carry" if key == "carry" else "all"]["all"][
            key if key in clock.LAUNCH else "all"
        ]
        if any(
            got[k] != ref[k]
            for k in (
                "count",
                "paired",
                "scored",
                "statuses",
                "measured_matches",
                "supported_matches",
            )
        ) or any(
            got[k] != (ref["log"]["receipt"][k] if ref["scored"] else None)
            for k in ("signed_s", "mae_s")
        ):
            raise ValueError("Motion breakdown differs from the 006 population or baseline")
    return {
        "schema": "carry-motion-diagnostic/1",
        "source_sha256": SOURCE,
        "report_sha256": source[SPLIT]["report_sha256"],
        "development_only": True,
        "real_fits": 0,
        **result,
    }
