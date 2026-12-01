"""Compare a registered engineering replay's raw viewer cells and spatial anchors."""

import argparse
import json

from dota_items.experiments.awareness.viewer_grid import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--match-id", required=True, type=int)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.match_id, args.output)))


if __name__ == "__main__":
    main()
