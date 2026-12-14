import hashlib

import pytest

from dota_items.workflow import review_player_selection as selection


def test_selection_preserves_pools_and_uses_distinct_matches():
    keys = {str(i): i // 2 for i in range(20)}
    pools = {name: set(keys) for name in selection.RULES}
    unknown = pools["action_unknown"] = {"2", "3", "4"}
    cases, coverage = selection._choose(pools, keys, unknown)
    assert len(cases) == len({row["match"] for row in cases}) == 8
    assert len({row["clip_id"] for row in cases}) == 8
    assert all((r["clip_id"] in unknown) == (r["category"] == "action_unknown") for r in cases)
    assert coverage["action_unknown"]["eligible_matches"] == 2
    assert cases == selection._choose(dict(reversed(list(pools.items()))), keys, unknown)[0]


def test_selection_reports_a_shortfall_without_substituting_other_categories():
    keys = {"a": 1, "b": 1, "c": 2}
    pools = {name: set() for name in selection.RULES}
    pools["conditional_income"] = set(keys)
    pools["action_unknown"] = {"c"}
    cases, coverage = selection._choose(pools, keys, {"c"})
    assert len(cases) == 3
    assert coverage["conditional_income"]["selected"] == 2
    assert coverage["action_unknown"]["shortfall"] == 1
    assert coverage["insufficient_route_support"]["shortfall"] == 2


def test_uncertified_route_comparability_differs_from_an_absent_route_reading():
    readings = [
        dict(task="income_creep_30", value=value, action_condition=route, missing_reason=None)
        for route, value in zip(("stay_lane", "move_to_jungle"), (0, 20), strict=True)
    ]
    clip = {"model_readings": readings}
    action = {"action": "stay_lane", "missing_reason": None}
    categories, missing = selection._pool_membership(clip, action, True)
    assert categories == {"conditional_income", "insufficient_route_support", "model_not_qualified"}
    assert not missing
    assert "insufficient_route_support" not in selection._pool_membership(clip, action, False)[0]
    readings[1].update(value=None, missing_reason="support")
    categories, missing = selection._pool_membership(clip, action, True)
    assert categories == {"model_not_qualified"}
    assert missing


def test_verified_read_detects_a_changed_export(tmp_path):
    target = tmp_path / "example.json"
    target.write_bytes(b"[]")
    original = hashlib.sha256(target.read_bytes()).hexdigest()
    assert selection._bound_json(target, original) == []
    target.write_bytes(b"{}")
    with pytest.raises(ValueError, match="differs"):
        selection._bound_json(target, original)
