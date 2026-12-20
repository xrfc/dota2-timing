"""One self-contained, after-answer export. Never serve this file as a blind route."""

import json

from dota_items.contracts.decision_match import TRANSFER_DIRE, TRANSFER_MATCHES

from .decision_report_html import asset, page_bytes
from .decision_report_html import literal as _literal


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
    contract = json.loads(asset("match-contract-v1.json"))
    contract.update(matches=TRANSFER_MATCHES, dire=sorted(TRANSFER_DIRE))
    libraries = ("outcomes", "review", "checks", "coach", "guide", "coach-view")
    script = "\n".join(
        (
            '"use strict";',
            "const MatchContract=" + _literal(contract) + ";",
            *(asset(f"match-{key}.js") for key in libraries),
            "const TransferReport=" + _literal(_payload(report)) + ";",
            asset("transfer-report.js"),
        )
    )
    return page_bytes("transfer-report.html", script, asset("transfer-report.css"))
