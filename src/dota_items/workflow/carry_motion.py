"""Read-only diagnostics on 006 development rows, with no release or validation loader."""

import math
from collections import Counter
from hashlib import sha256

from dota_items.data import carry_clock_metrics as clock
from dota_items.data import carry_launch_motion as motion
from dota_items.data import carry_motion_scores as scores
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.storage import digest
from dota_items.workflow import carry_calibration as calibration
from dota_items.workflow import carry_clock as study
from dota_items.workflow import carry_cohort as cohort

SOURCE = "61a70faf045b3de0b7937dd9549f6d2e5d2cfa61ef4c3199fcf1940ec697857d"
SPLIT = "development"


def _read(path, expected, *, compressed=False):
    raw = read_source_bytes(path)
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"Changed development evidence: {path.name}")
    if compressed:
        import zstandard

        raw = zstandard.ZstdDecompressor().decompress(raw)
    return parse_source_json(raw)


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


def _development(source, ids):
    expected = source[SPLIT]
    report = _read(study.ROOT / "experiment/development.json", expected["report_sha256"])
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


def _read_game(mid, report):
    key = str(mid)
    game = report["matches"][key]
    receipt = _read(calibration.paths(calibration.ROOT, SPLIT, mid)[1], report["receipts"][key])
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
    record = _read(study.ROOT / f"experiment/rows/development/{mid}.json", game["rows_sha256"])
    lane = _read(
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
    packets = lane["packets"]
    indices = {p["tick"]: i for i, p in enumerate(packets)}
    for row in rows:
        if row["status"] != "scored":
            continue
        a = attacks[row["launch_id"]]
        i = indices.get(a.get("tick"), 0)
        if (
            i == 0
            or row["launch_previous"] != packets[i - 1]["raw"]
            or row["launch_raw"] != packets[i]["raw"]
            or row["launch_raw"] != a["raw"]
            or row["launch_wire"] != a["wire_launch_tick"]
            or any(
                type(a.get(k)) not in (float, int) or not math.isfinite(a[k])
                for k in ("distance", "speed")
            )
            or a["speed"] <= 0
            or a["distance"] < 0
            or row["predicted_s"] != a["distance"] / a["speed"]
        ):
            raise ValueError("Different launch clocks or travel time")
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
