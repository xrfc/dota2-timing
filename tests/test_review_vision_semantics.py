"""Compare one synthetic instant across the frozen sequence, map and enemy memory."""

import gzip
import json
from io import BytesIO

import pytest
from test_review_study_projection import capture, project

from dota_items.workflow.review_casebook_enemies import read_enemy_contacts
from dota_items.workflow.review_player_map_frames import _case_map


def views(source):
    (case,) = project(source)["cases"]
    roster = {r["hero"]: (r["team"], r["player_slot"]) for r in source["roster"]}
    # Give the memory reader the last eleven samples, then fail if it reads ahead.
    frames = [dict(f, status="observed") for f in source["frames"][890:901]]
    data = "".join(json.dumps(f) + "\n" for f in frames).encode()
    stream = BytesIO(gzip.compress(data + b"unreadable future sample\n"))
    scene = _case_map(case, frames[-1], roster)
    request = dict(
        t=scene["t"], tick=case["evidence"]["tick"], observer_team=scene["observer_team"]
    )
    contacts = read_enemy_contacts(stream, roster, {"here": request})["here"]["enemies"]
    return case, scene, contacts


@pytest.mark.parametrize("flag", ["visible", "hidden", "unknown"])
def test_nearest_ally_and_nearest_visible_ally_have_different_inputs(flag):
    source = capture()
    nearest = source["frames"][900]["heroes"][1]
    nearest["visibility"]["radiant"] = flag
    for distance in (25, 750):
        nearest["x"] = 16384 + distance
        case, scene, _ = views(source)
        assert case["sequence"][-1][2] == distance
        allies = {p["hero"]: (p["x"], p["y"]) for p in scene["points"] if p["kind"] == "ally"}
        expected = {f"hero_{i}": (0, 0) for i in (2, 3, 4)}
        if flag == "visible":
            expected["hero_1"] = (distance, -4000)
        assert allies == expected

    # The distance to a known teammate cannot rule out a closer, unlocated one.
    nearest["x"] = None
    case, scene, _ = views(source)
    assert case["sequence"][-1][2] is None
    assert sum(p["kind"] == "ally" for p in scene["points"]) == 3


@pytest.mark.parametrize(
    "flag, state, hp, x, life, count, missing, age",
    [
        ("visible", 0, 500, 22384, "alive", 1, 4, 0),
        ("visible", 0, 500, None, "alive", None, 4, 10),
        ("visible", 0, 0, 22384, "unknown", None, 4, 10),
        ("visible", None, 500, 22384, "unknown", None, 4, 10),
        ("visible", 1, 0, 22384, "unknown", 0, 4, 10),
        ("visible", 2, 0, 22384, "dead", 0, 4, 10),
        ("hidden", 2, 0, 22384, "unknown", 0, 5, 10),
        ("unknown", 0, 500, 22384, "unknown", None, None, 10),
    ],
)
def test_visibility_flag_and_last_living_position_are_distinct(
    flag, state, hp, x, life, count, missing, age
):
    source = capture()
    source["frames"][890]["heroes"][5]["visibility"]["radiant"] = "visible"
    enemy = source["frames"][900]["heroes"][5]
    enemy["visibility"]["radiant"] = flag
    enemy.update(life_state=state, health=hp, x=x)
    case, scene, contacts = views(source)
    # A visible death refreshes missing_10s but cannot move the last living position.
    assert case["sequence"][-1][:4] == [count, 10000 if count else None, 0, missing]
    markers = [p for p in scene["points"] if p["kind"] == "enemy"]
    current = dict(hero="hero_5", kind="enemy", x=6000, y=4000)
    assert markers == ([current] if age == 0 else [])
    last = dict(
        t=900 - age,
        tick=source["frames"][900 - age]["tick"],
        age_seconds=age,
        x=6000 if age == 0 else 0,
        y=4000,
    )
    assert contacts[0] == dict(hero="hero_5", visibility=flag, life=life, last_seen=last)


def test_one_unknown_enemy_preserves_others_and_future_visibility_cannot_fill_a_gap():
    source = capture()
    source["frames"][891]["heroes"][5]["visibility"]["radiant"] = "visible"
    heroes = source["frames"][900]["heroes"]
    heroes[6]["visibility"]["radiant"] = "visible"
    heroes[7]["visibility"]["radiant"] = "visible"
    heroes[7]["x"] = None
    before, scene, contacts = views(source)
    assert before["sequence"][-1][:4] == [None, None, 0, 2]
    assert [p["hero"] for p in scene["points"] if p["kind"] == "enemy"] == ["hero_6"]
    assert contacts[0]["last_seen"]["age_seconds"] == 9
    assert contacts[2]["life"] == "alive" and contacts[2]["last_seen"] is None

    heroes[5].update(x=-99999, life_state=2, health=0)
    for frame in source["frames"][901:]:
        frame["heroes"][7]["visibility"]["radiant"] = "visible"
        frame["heroes"][0]["counters"]["creep"] += 100
    after, changed_scene, changed_contacts = views(source)
    assert (scene, contacts) == (changed_scene, changed_contacts)
    for field in ("key", "sequence", "static", "evidence"):
        assert after[field] == before[field]
    assert after["labels"]["income_creep_30"] == before["labels"]["income_creep_30"] + 100
