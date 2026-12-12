import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/review_carry_maps.py"
spec = importlib.util.spec_from_file_location("review_carry_maps", SCRIPT)
maps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(maps)


def test_three_catalogs_require_exact_parent_and_prefer_nominated_entity():
    case = {"id": "42-2-30", "actor": "carry", "t": 30, "team": 2, "match": 42}
    pair = [37, "18-1"]
    opening = {"id": case["id"], "second": 37, "target": "18-1"}
    layers = {
        "wave": {"cases": [case]},
        "window": {"cases": [{**case, "entry": 35}]},
        "arrival": {"opening": opening, "cases": [{**case, "targets": [[36, "18-2"], pair]}]},
    }
    assert maps.link_catalog(layers)[case["id"]]["preferred"] == pair
    opening["target"] = "18-3"
    with pytest.raises(ValueError, match="Opening target"):
        maps.link_catalog(layers)
    layers["window"]["cases"][0]["actor"] = "other"
    with pytest.raises(ValueError, match="matching parent"):
        maps.link_catalog(layers)
