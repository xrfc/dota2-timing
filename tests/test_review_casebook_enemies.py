"""Each enemy dot and visible state must come from that observer's past."""

import copy
import gzip
import json

import pytest

from dota_items.workflow.review_casebook_enemies import read_enemy_contacts

ROSTER = {
    **{f"r{i}": (2, i) for i in range(5)},
    **{f"d{i}": (3, 128 + i) for i in range(5)},
}


def hero(name, flag, *, x=16500, life=0, hp=50):
    team, slot = ROSTER[name]
    view = {"radiant": "visible", "dire": "visible"}
    view["dire" if team == 2 else "radiant"] = flag
    return dict(
        hero=name,
        team=team,
        player_slot=slot,
        visibility=view,
        x=x,
        y=16300,
        health=hp,
        life_state=life,
    )


def frame(t, *rows):
    return dict(t=t, tick=100 + t, status="observed", heroes=rows)


def req(t, team="radiant"):
    return dict(t=t, tick=100 + t, observer_team=team)


def write(path, frames, *, tail=b""):
    with gzip.open(path, "wb") as f:
        for record in frames:
            f.write(json.dumps(record).encode() + b"\n")
        f.write(tail)
    return path


def test_records_only_sampled_observer_evidence_and_stops_at_cutoff(tmp_path):
    frames = [
        frame(4, hero("d0", "visible", x=15000), hero("r0", "visible")),
        frame(14, hero("d1", "hidden"), hero("r1", "unknown")),
        frame(
            70,
            hero("d0", "hidden", life=2, hp=0),
            hero("d1", "visible", life=2, hp=0),
            hero("d2", "visible", x=None),
            hero("d3", "visible", life=1),
            hero("r0", "visible"),
        ),
    ]
    needs = {"early": req(4), "current": req(70), "opposite": req(70, "dire")}
    path = write(tmp_path / "frames.gz", frames, tail=b"malformed future data\n")
    result = read_enemy_contacts(path, ROSTER, needs)
    now = result["current"]
    assert now["window_start"] == 4 and now["tick"] == 170
    old = dict(x=-1384, y=-84, t=4, tick=104, age_seconds=66)
    assert now["enemies"] == [
        dict(hero="d0", visibility="hidden", life="unknown", last_seen=old),
        dict(hero="d1", visibility="visible", life="dead", last_seen=None),
        dict(hero="d2", visibility="visible", life="alive", last_seen=None),
        dict(hero="d3", visibility="visible", life="unknown", last_seen=None),
        dict(hero="d4", visibility="unknown", life="unknown", last_seen=None),
    ]
    assert [c["hero"] for c in result["opposite"]["enemies"]] == [f"r{i}" for i in range(5)]
    for key in ("early", "opposite"):
        assert result[key]["enemies"][0]["last_seen"]["age_seconds"] == 0
    assert result["early"]["enemies"][1]["visibility"] == "unknown"
    # Changing hidden fields, including life, must never affect the published information.
    changed = copy.deepcopy(frames)
    changed[-1]["heroes"][0].update(x=-999, y=0, health=100, life_state=0)
    assert read_enemy_contacts(write(path, changed), ROSTER, needs) == result


def test_visible_without_a_new_position_does_not_refresh_last_location(tmp_path):
    data = [
        frame(1, hero("d1", "visible")),
        frame(2, hero("d1", "visible", x=None)),
        frame(4, hero("d1", "visible", hp=0)),
    ]
    needs = {t: req(t) for t in (1, 2, 4)}
    result = read_enemy_contacts(write(tmp_path / "frames.gz", data), ROSTER, needs)
    one, two, four = [r["enemies"][1] for r in result.values()]
    assert (one["life"], two["life"], four["life"]) == ("alive", "alive", "unknown")
    assert [r["last_seen"]["age_seconds"] for r in (one, two, four)] == [0, 1, 3]
    assert all(r["last_seen"]["t"] == 1 for r in (one, two, four))


@pytest.mark.parametrize(
    ("rows", "requests", "error"),
    [
        ([frame(0), frame(2)], {"x": req(1)}, "missing"),
        ([frame(1)], {"x": {**req(1), "tick": 99}}, "tick"),
        ([frame(1, hero("d0", "hidden"), hero("d0", "hidden"))], {"x": req(1)}, "roster"),
        ([frame(1, dict(hero("d0", "hidden"), team=2))], {"x": req(1)}, "roster"),
        ([frame(1)], {"x": req(1, "omniscient")}, "observer"),
        ([frame(0), frame(0), frame(2)], {"x": req(2)}, "increase"),
        ([dict(frame(1), status="unobserved")], {"x": req(1)}, "decision tick"),
    ],
)
def test_unbound_or_missing_observations_fail(tmp_path, rows, requests, error):
    with pytest.raises(ValueError, match=error):
        read_enemy_contacts(write(tmp_path / "frames.gz", rows), ROSTER, requests)


def test_does_not_treat_incomplete_roster_as_all_enemies_hidden(tmp_path):
    incomplete = dict(ROSTER)
    del incomplete["d1"]
    with pytest.raises(ValueError, match="full teams"):
        read_enemy_contacts(write(tmp_path / "frames.gz", [frame(1)]), incomplete, {"x": req(1)})


def test_missing_earlier_decision_does_not_scan_after_final_cutoff(tmp_path):
    path = write(tmp_path / "frames.gz", [frame(0), frame(2)], tail=b"malformed future data\n")
    with pytest.raises(ValueError, match="missing a registered decision"):
        read_enemy_contacts(path, ROSTER, {"missing": req(1), "last": req(2)})
