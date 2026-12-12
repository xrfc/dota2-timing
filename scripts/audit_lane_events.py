"""Count retained observations from the registered development books without reading replays."""

import argparse
import sys
from hashlib import sha256
from pathlib import Path

from dota_items.data import lane_event_audit
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.storage import json_bytes
from dota_items.workflow import lane_forecast_inputs as archive

PUBLIC = Path(__file__).resolve().parents[1] / "docs/acceptance"
REFERENCE = "54513d4e1d03081aa5f5768e3e18b8c5e3da6aa234dc6b6ee55d230b1fdeb027"


def audit():
    raw = read_source_bytes(PUBLIC / "lane-trade-review-20261210.json")
    if sha256(raw).hexdigest() != REFERENCE:
        raise ValueError("Unregistered trade report")
    reference = parse_source_json(raw)
    result = lane_event_audit.summarize(archive.knife(followup=True), reference)
    if (result["cases"], result["matches_with_cases"], reference["processed_matches"]) != (
        491,
        137,
        140,
    ):
        raise ValueError("Different development population")
    return {
        "schema": "lane-assessment-events/1",
        "development_only": True,
        "real_fits": 0,
        "registered_matches": reference["processed_matches"],
        "build": reference["build"],
        "sources": {
            "trade_report": REFERENCE,
            "trade_book": archive.KNIFE_ORIGINAL,
            "frozen": archive.KNIFE.frozen_sha256,
            "published": archive.KNIFE.published_sha256,
        },
        **result,
    }


def verify(report):
    content = json_bytes(report)
    if content != read_source_bytes(PUBLIC / "lane-assessment-events-001.json"):
        raise ValueError("Different registered event totals")
    return {
        "sha256": sha256(content).hexdigest(),
        "cases": report["cases"],
        "real_fits": report["real_fits"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    try:
        report = audit()
        sys.stdout.buffer.write(json_bytes(verify(report) if args.verify else report))
    except (ValueError, LookupError, TypeError, OSError, ArithmeticError):
        parser.error("请检查原开发登记、八秒判断发布包和匿名核对表。")


if __name__ == "__main__":
    main()
