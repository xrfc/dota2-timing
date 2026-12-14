"""Run the registered historical studies or the separate development-only wave pilot."""

import argparse
import json

from dota_items.workflow import lane_forecast_study as study
from dota_items.workflow.lane_forecast_summary import summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode in ("public", "status", "freeze", "evaluate", "summary"):
        sub = modes.add_parser(mode)
        if mode in ("freeze", "evaluate", "summary"):
            sub.add_argument("scope", choices=study.SCOPES)
            sub.add_argument("run")
        if mode in ("evaluate", "summary"):
            sub.add_argument("sha256")
    args = vars(parser.parse_args())
    mode = args.pop("mode")
    command = summary if mode == "summary" else getattr(study, mode)
    try:
        result = command(**args)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
