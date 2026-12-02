"""Inspect selected build6999 VPK members, or verify an explicitly pinned local bundle."""

import argparse
import json
from pathlib import Path

from dota_items.data.resource_identity_io import publish_identity, verify_identity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installation", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path)
    mode.add_argument("--verify", type=Path)
    parser.add_argument("--packet-sha256")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.output:
        if not args.installation or args.packet_sha256:
            parser.error("Capture requires --installation and no --packet-sha256")
        result = publish_identity(args.installation, args.output, repository_root=root)
    else:
        if not args.packet_sha256:
            parser.error("Verification requires --packet-sha256")
        result = verify_identity(
            args.verify, args.packet_sha256, repository_root=root, installation=args.installation
        )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
