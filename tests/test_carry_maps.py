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


def test_audit_authenticates_whole_population_and_does_not_call_server(monkeypatch):
    from dataclasses import replace

    from test_carry_case_links import MID, _chain, _knife

    from dota_items.workflow import lane_forecast_inputs as books

    def cases(*, followup):
        assert followup
        sample = _knife(t=64)
        sample[1]["observations"]["last_hit_increases"] = []
        return [sample]

    monkeypatch.setattr(books, "historical_matches", lambda: list(range(MID, MID + 140)))
    monkeypatch.setattr(books, "knife", cases)
    for key in ("KNIFE", "WAVE"):
        monkeypatch.setattr(books, key, replace(getattr(books, key), cases=1))
    monkeypatch.setattr(maps.arrival, "POPULATION", (1, 1, 1, 1))
    monkeypatch.setattr(maps.arrival, "document", lambda root, files, path: files[path])
    monkeypatch.setattr(maps, "make_server", lambda *args: pytest.fail("Unexpected HTTP service"))
    docs, catalogs = {}, {}
    for layer, pairs in zip(maps.RELEASES, _chain(entry=64, sample=64), strict=True):
        [(before, after)] = pairs
        key = before["id"]
        docs[layer] = (None, {f"before/{key}.json": before, f"after/{key}.json": after})
        catalogs[layer] = {"cases": [{k: before[k] for k in ("id", "match", "team", "actor", "t")}]}

    result = maps.audit_cases(docs, catalogs)
    assert result["coverage"]["arrival_tick"]["unique"] == 1
    assert not result["contradictions"]
    details = maps.audit_cases(docs, catalogs, counters=True)
    assert "counter_overlap" not in result
    assert details["schema"] == "carry-case-links/2"
    assert details["published_sha256"] == result["published_sha256"]
    assert details["counter_overlap"]["points"]["bounded_agreement"] == 7
    monkeypatch.setattr(maps.arrival, "POPULATION", (1, 1, 1, 2))
    with pytest.raises(ValueError, match="population"):
        maps.audit_cases(docs, catalogs)
    monkeypatch.setattr(books, "historical_matches", lambda: list(range(140)))
    with pytest.raises(ValueError, match="outside"):
        maps.audit_cases(docs, catalogs)
