"""Preflight, fit the registered pilot ablations, or verify them without refitting."""

import argparse
import json

from dota_items.workflow import wave_ablation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    for action in (wave_ablation.preflight, wave_ablation.run, wave_ablation.verify):
        sub = commands.add_parser(action.__name__)
        sub.set_defaults(action=action)
        if action != wave_ablation.preflight:
            sub.add_argument("name")
        if action == wave_ablation.verify:
            sub.add_argument("sha256")
    args = vars(parser.parse_args())
    action = args.pop("action")
    try:
        result = action(**args)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
