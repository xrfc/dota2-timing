"""Reproduce the development-only static camp distance and route coverage diagnostic."""

import json

from dota_items.modeling.review_camp_distance_metrics import summarize
from dota_items.workflow.review_camp_distance_inputs import development_inputs


def main():
    rows, sources = development_inputs()
    result = {
        "schema": "review-neutral-camp-distance/1",
        "patch": "7.42a",
        "build": 6999,
        "sources": sources,
        "metrics": summarize(rows),
        "new_fits": 0,
        "holdout_payloads_read": 0,
    }
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
