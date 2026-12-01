"""Verify the fixed third-batch 7.42a engineering review packet and source closure."""

import argparse
import json
from pathlib import Path

from dota_items.data.mechanics_review_packet_io import verify_review_packet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", required=True)
    parser.add_argument("--packet-sha256", required=True)
    args = parser.parse_args()
    result = verify_review_packet(
        {"path": str(Path(args.packet).absolute()), "sha256": args.packet_sha256},
        repository_root=Path(__file__).resolve().parents[1],
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
