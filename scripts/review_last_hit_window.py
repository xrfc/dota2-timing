"""Open the original carry last-hit windows on a loopback map."""

import argparse
import json
from functools import partial
from pathlib import Path

from dota_items.data.source_io import parse_source_json
from dota_items.workflow.carry_map_views import map_server, presentation
from dota_items.workflow.last_hit_book import (
    DEFAULT,
    PARENT,
    PARENT_SHA,
    ROOT,
    checked,
    freeze,
    grade,
    verified_file,
    verify,
)

# These archived HTML maps fetch their own absolute routes, so keep their original ports.
ARCHIVED_MAPS = {
    "whole": (PARENT, PARENT_SHA, "before", 18776),
    "single": (
        ROOT / "reports/lane-assessment-20261211/published",
        "49f427ee516d78cf9b6bd5c301d1e20f69850d06663ccf26fd203aa720a51bf8",
        "before",
        18774,
    ),
    "trade": (
        ROOT / "reports/lane-trade-20261210/published",
        "9068b1f528e5c86097794c1808ab1541099c9fa990bcc663fd2a8a54d9685afd",
        "case",
        18772,
    ),
}


def make_server(directory, frozen, port, map_name="swing", *, original_view=False):
    if map_name == "swing":
        files, _ = verify(directory, frozen)
        case_folder = "before"
        default_port = 18778
    else:
        directory, receipt_sha, case_folder, default_port = ARCHIVED_MAPS[map_name]
        files = parse_source_json(checked(directory / "receipt.json", receipt_sha))["files"]

    display = presentation(map_name, directory, files, original=original_view)

    return map_server(
        default_port if port is None else port,
        files=files,
        case_folder=case_folder,
        read_verified=partial(verified_file, directory, files),
        display=display,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "grade", "verify", "serve"))
    parser.add_argument("--frozen", type=Path, default=DEFAULT / "frozen")
    parser.add_argument("--directory", type=Path, default=DEFAULT / "published")
    parser.add_argument("--port", type=int)
    parser.add_argument(
        "--map", choices=("swing", *ARCHIVED_MAPS), default="swing", help="map to serve"
    )
    parser.add_argument(
        "--freeze-sha256", help="receipt digest printed by freeze, required to grade"
    )
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument(
        "--original-view",
        action="store_true",
        help="Serve the original published assets without presentation updates",
    )
    args = parser.parse_args()
    if args.original_view and (
        args.command != "serve" or args.map not in ("whole", "swing", "arrival", "single", "trade")
    ):
        parser.error("--original-view applies only to serving a map with display corrections")
    if args.workers < 1:
        parser.error("workers must be positive")
    if args.command == "serve":
        with make_server(
            args.directory, args.frozen, args.port, args.map, original_view=args.original_view
        ) as http:
            print(f"http://127.0.0.1:{http.server_port}/", flush=True)
            try:
                http.serve_forever()
            except KeyboardInterrupt:
                pass
        return
    if args.command == "freeze":
        result = freeze(args.frozen, args.workers)
    elif args.command == "grade":
        if not args.freeze_sha256:
            parser.error("grade requires the receipt digest printed by freeze")
        result = grade(args.frozen, args.directory, args.freeze_sha256, args.workers)
    else:
        result = verify(args.directory, args.frozen)[1]
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
