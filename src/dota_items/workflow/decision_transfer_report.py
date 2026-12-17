"""One self-contained, after-answer export. Never serve this file as a blind route."""

import json
from base64 import b64encode
from hashlib import sha256

from dota_items.contracts.decision_match import TRANSFER_DIRE, TRANSFER_MATCHES
from dota_items.data.source_io import read_source_bytes

from .decision_center import UI


def _asset(path):
    return read_source_bytes(UI / path).decode("utf-8")


def _hash(text):
    return "sha256-" + b64encode(sha256(text.encode()).digest()).decode("ascii")


def _literal(obj):
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")


def _payload(report):
    # The full audit also includes unselected triggers and duplicate sightings.
    # The report uses the actual displayed slots and a single copy of each start.
    if report["schema"] != "carry-transfer-report/1" or report["scope"] != "synthetic-only":
        raise ValueError("Expected a synthetic transfer audit")
    games = report["games"]
    if tuple(r["match_id"] for r in games) != TRANSFER_MATCHES:
        raise ValueError("Incomplete transfer report")
    return dict(
        forecast=report["forecast"],
        review=report["review"],
        seals=report["seals"],
        inputs=report["inputs"],
        games=[
            {k: row[k] for k in ("match_id", "block", "starts", "methods", "common", "references")}
            for row in games
        ],
    )


def render(report):
    """All HTML, CSS and scripts are local. Pin the exact two executable blocks."""
    contract = json.loads(_asset("match-contract-v1.json"))
    contract.update(matches=TRANSFER_MATCHES, dire=sorted(TRANSFER_DIRE))
    libraries = ("outcomes", "review", "checks", "coach", "guide", "coach-view")
    script = "\n".join(
        (
            '"use strict";',
            "const MatchContract=" + _literal(contract) + ";",
            *(_asset(f"match-{key}.js") for key in libraries),
            "const TransferReport=" + _literal(_payload(report)) + ";",
            _asset("transfer-report.js"),
        )
    )
    css = _asset("transfer-report.css")
    if "</script" in script.lower() or "</style" in css.lower():
        raise ValueError("Unexpected end tag in transfer report")
    page = _asset("transfer-report.html")
    for key, value in (
        ("SCRIPT_HASH", _hash(script)),
        ("STYLE_HASH", _hash(css)),
        ("STYLE", css),
        ("SCRIPT", script),
    ):
        marker = "<!--" + key + "-->"
        if page.count(marker) != 1:
            raise ValueError("Missing or ambiguous transfer template field")
        page = page.replace(marker, value)
    return page.encode("utf-8")
