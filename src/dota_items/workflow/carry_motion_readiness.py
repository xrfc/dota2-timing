"""Check the fixed development archive chain without unpacking or scoring games.

"verified" for a row file or lane archive refers to its original bytes. Only
development() decodes both, checks their identities, and reproduces 006 scores.
"""

import re
import stat
from collections import Counter
from hashlib import sha256

from dota_items.data.source_io import MAX_BYTES, AuditInputError
from dota_items.storage import inside
from dota_items.workflow import carry_motion as flow

_MATCHES = 30
_STATES = ("missing", "unverified", "oversized", "mismatch", "verified")


def _attempt(check):
    """Return only a fixed category to the caller, never an exception message."""
    try:
        return "verified", check()
    except FileNotFoundError:
        return "missing", None
    except AuditInputError:
        return "oversized", None
    except (OSError, ImportError):
        return "unverified", None
    except (ValueError, LookupError, TypeError, ArithmeticError, AttributeError, RecursionError):
        return "mismatch", None


def _source():
    source = flow._original()
    for key in ("capture_sha256", "contact_sha256", "code_sha256"):
        if not re.fullmatch("[0-9a-f]{64}", source[key]):
            raise ValueError("Invalid version")
    return source


def _roster():
    ids = flow.cohort.matches(flow.SPLIT)
    if (
        len(ids) != _MATCHES
        or any(type(mid) is not int or mid <= 0 for mid in ids)
        or len(set(ids)) != _MATCHES
    ):
        raise ValueError("Expected the registered 002 development roster")
    return ids


def _decoder():
    # No replay parser, native captures or game data are needed to check this import.
    from zstandard import ZstdDecompressor

    if not callable(ZstdDecompressor):
        raise ImportError("Missing Zstandard decoder")


def _version(source, key, local):
    state, value = _attempt(local)
    if state != "verified":
        return state
    if source is None:
        return "unverified"
    return "verified" if source[key] == value else "mismatch"


def _regular(path):
    """Check a named file even if no upstream digest can be authenticated."""
    root = flow.cohort.REPO
    info = inside(root, path.relative_to(root).as_posix()).stat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Expected a regular file")
    if info.st_size > MAX_BYTES:
        raise AuditInputError("Exceeds the reader limit")


def _bytes(path, expected):
    if sha256(flow.read_source_bytes(path)).hexdigest() != expected:
        raise ValueError("Different development evidence")


def _lane_digest(mid, report):
    digest = flow._receipt(mid, report)["lane_sha256"]
    if not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Invalid lane digest")
    return digest


def preflight():
    """Check 1 + 3 × 30 registered inputs. Never list directories or accept user paths."""
    checks = {}
    checks["public_006"], source = _attempt(_source)
    checks["roster_002"], ids = _attempt(_roster)
    checks["protocol_006"], _ = _attempt(flow.study.protocol)
    checks["code_006"] = _version(source, "code_sha256", flow.study.version)
    checks["capture_002"] = _version(source, "capture_sha256", flow.cohort.capture_version)
    checks["zstandard"], _ = _attempt(_decoder)

    totals = {key: Counter() for key in ("report", "rows", "receipt", "lane")}

    def inspect(key, path, check):
        state, value = _attempt(lambda: _regular(path))
        if state == "verified":
            state, value = _attempt(check) if check else ("unverified", None)
        totals[key][state] += 1
        return value

    # Check independently named paths when the report or an individual receipt is
    # missing. Never obtain a roster, directory or filename from an unbound file.
    required = ("public_006", "roster_002", "protocol_006", "code_006", "capture_002")
    can_bind = all(checks[k] == "verified" for k in required)
    exp = flow.study.ROOT / "experiment"
    report = inspect(
        "report",
        exp / "development.json",
        (lambda: flow._development(source, ids)) if can_bind else None,
    )

    def inspect_match(mid):
        rows = exp / "rows" / flow.SPLIT / f"{mid}.json"
        receipt = flow.calibration.paths(flow.calibration.ROOT, flow.SPLIT, mid)[1]
        inspect(
            "rows",
            rows,
            (lambda: _bytes(rows, report["matches"][str(mid)]["rows_sha256"])) if report else None,
        )
        lane_sha = inspect(
            "receipt", receipt, (lambda: _lane_digest(mid, report)) if report else None
        )
        if source is None:
            totals["lane"]["unverified"] += 1
            return
        # evidence_path() uses today's source fingerprint. Even on code drift,
        # inspect the original path pinned by the published 006 report.
        lane = flow.cohort.ROOT / "evidence" / source["capture_sha256"] / flow.SPLIT
        path = lane / f"{mid}.json.zst"
        inspect("lane", path, (lambda: _bytes(path, lane_sha)) if lane_sha else None)

    if ids is None:
        for key in ("rows", "receipt", "lane"):
            totals[key]["unverified"] = _MATCHES
    else:
        for mid in ids:
            inspect_match(mid)

    files = {
        key: {"expected": 1 if key == "report" else _MATCHES, **{k: counts[k] for k in _STATES}}
        for key, counts in totals.items()
    }
    return {
        "schema": "carry-motion-readiness/1",
        "development_only": True,
        "real_fits": 0,
        "decompressed": False,
        "directions_available": False,
        "ready": all(v == "verified" for v in checks.values())
        and all(v["verified"] == v["expected"] for v in files.values()),
        "checks": checks,
        # The 004 capture code is not executed by this diagnosis. The bound
        # version inside each original receipt is always mandatory.
        "local_contact_004": _version(source, "contact_sha256", flow.calibration.source_version),
        "files": files,
    }
