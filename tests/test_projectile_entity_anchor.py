import pytest

from dota_items.data.projectile_entity_anchor import compare_entity_anchors


def _inputs():
    hero = dict(
        entity_index=88,
        entity_serial=212,
        class_name="CDOTA_Unit_Hero_Luna",
        player_id=3,
        team=2,
        active=True,
        canonical_for_slot=True,
        life_state=0,
        x=-64.0,
        y=128.0,
        cell_x=127,
        vec_x=64.0,
        cell_y=129,
        vec_y=0.0,
    )
    visibility = dict(
        match_id=42,
        patch="7.42",
        game_build=6993,
        schema="map-visibility-capture/1",
        coordinate_space="world",
        coordinate_formula="cell*128+vec-16384",
        omniscient=True,
        training_allowed=False,
        action_review_allowed=False,
        parse_error=None,
        truncated_at_tick=None,
        post_game_tick=900,
        frames=[dict(tick=600, game_time=0.0, heroes=[hero])],
    )
    p = dict(tick=600, packet_ordinal=5, inner_ordinal=2, x=-1.5, y=128.0, entindex=88)
    return p, visibility


def test_anchor_is_index_based_and_reports_all_denominators():
    p, v = _inputs()
    created = [
        dict(p, inner_ordinal=i + 1, **delta)
        for i, delta in enumerate(
            [{}, {"x": -64.001}, {"entindex": 89}, {"entindex": None}, {"x": None}, {"tick": 601}]
        )
    ]
    out = compare_entity_anchors(created, v)
    assert [r["classification"] for r in out["rows"]] == [
        "same_cell",
        "different_cell",
        "no_matching_hero",
        "missing_entindex",
        "missing_projectile_origin",
        "no_nonnegative_tick",
    ]
    assert [r["same_candidate_cell"] for r in out["rows"]] == [True, False, None, None, None, None]
    assert out["projectile_creates"] == sum(out["counts"].values()) == 6
    assert out["counts"]["ambiguous_tick"] == out["counts"]["ambiguous_hero"] == 0
    assert out["rows"][1]["hero"] == dict(
        entity_index=88,
        entity_serial=212,
        class_name="CDOTA_Unit_Hero_Luna",
        player_id=3,
        team=2,
        x=-64.0,
        y=128.0,
    )
    assert out["rows"][2]["hero"] is None
    assert out["skill_identity_verified"] is out["viewer_source_verified"] is False


@pytest.mark.parametrize(
    "delta",
    [
        {"active": False},
        {"life_state": 1},
        {"canonical_for_slot": False},
        {"team": 4},
        {"entity_index": 90},
    ],
)
def test_no_eligible_hero_at_the_referenced_entity_index(delta):
    p, v = _inputs()
    v["frames"][0]["heroes"][0].update(delta)
    assert compare_entity_anchors([p], v)["rows"][0]["classification"] == "no_matching_hero"


def test_does_not_choose_between_ticks_or_between_heroes():
    p, v = _inputs()
    f = v["frames"][0]
    v["frames"].append(f.copy())
    assert compare_entity_anchors([p], v)["counts"]["ambiguous_tick"] == 1
    v["frames"].pop()
    f["heroes"].append({**f["heroes"][0], "entity_serial": 900})
    assert compare_entity_anchors([p], v)["counts"]["ambiguous_hero"] == 1
    f["game_time"] = -0.01
    assert compare_entity_anchors([p], v)["counts"]["no_nonnegative_tick"] == 1


def test_missing_world_point_stays_unknown_but_valid_entity_identity_retained():
    p, v = _inputs()
    h = v["frames"][0]["heroes"][0]
    h["x"] = None
    h["cell_x"] = None
    r = compare_entity_anchors([p], v)["rows"][0]
    assert r["classification"] == "missing_hero_coordinates"
    assert r["hero"]["entity_serial"] == 212 and r["hero"]["x"] is None and r["hero"]["y"] == 128
    assert r["same_candidate_cell"] is None


@pytest.mark.parametrize(
    "delta", [{"x": 1}, {"cell_y": True}, {"vec_x": float("nan")}, {"player_id": None}]
)
def test_rejects_corrupt_redundant_evidence(delta):
    p, v = _inputs()
    v["frames"][0]["heroes"][0].update(delta)
    with pytest.raises(ValueError):
        compare_entity_anchors([p], v)


@pytest.mark.parametrize(
    "delta",
    [
        {"training_allowed": True},
        {"patch": "7.42a"},
        {"game_build": 6989},
        {"coordinate_formula": "unknown"},
        {"truncated_at_tick": 10},
    ],
)
def test_rejects_other_build_or_use(delta):
    p, v = _inputs()
    v.update(delta)
    with pytest.raises(ValueError):
        compare_entity_anchors([p], v)


def test_horizon_and_order():
    p, v = _inputs()
    with pytest.raises(ValueError, match="order or horizon"):
        compare_entity_anchors([p, p], v)
    with pytest.raises(ValueError, match="order or horizon"):
        compare_entity_anchors([dict(p, tick=901)], v)
