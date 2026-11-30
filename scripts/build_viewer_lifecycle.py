"""Build protocol slot segments; does not certify source identity or sight radius."""

import argparse
import json

from dota_items.experiments.awareness.viewer_lifecycle import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("capture", "capture-sha256", "receipt", "receipt-sha256", "output"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            run(
                {"path": args.capture, "sha256": args.capture_sha256},
                {"path": args.receipt, "sha256": args.receipt_sha256},
                args.output,
            )
        )
    )


if __name__ == "__main__":
    main()
