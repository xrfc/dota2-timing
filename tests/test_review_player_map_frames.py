import copy
import gzip
import hashlib
import json

import pytest

from dota_items.workflow.review_player_map_frames import _case_map, _decision_frame, _read_case_map


def setup_frame():
    observer = {
        "hero": "self",
        "team": 3,
        "player_slot": 128,
        "x": 17384,
        "y": 14384,
        "health": 100,
        "life_state": 0,
        "visibility": {"radiant": "hidden", "dire": "visible"},
    }
    ally = dict(observer, hero="ally", player_slot=129, x=16884)
    enemy = dict(observer, hero="enemy", player_slot=0, team=2, x=16384)
    unseen = dict(
        enemy, hero="hidden", player_slot=1, visibility={"radiant": "visible", "dire": "hidden"}
    )
    unit = {
        "class_name": "CDOTA_BaseNPC_Creep_Lane",
        "entity_index": 20,
        "entity_serial": 10,
        "team": 2,
        "health": 50,
        "life_state": 0,
        "x": 15384,
        "y": 16384,
        "visibility": {"radiant": "hidden", "dire": "visible"},
    }
    frame = {
        "t": 900,
        "tick": 2310,
        "status": "observed",
        "heroes": [observer, ally, enemy, unseen],
        "units": [unit, dict(unit, class_name="CDOTA_BaseNPC_Creep_Neutral")],
        "camps": [{"x": 999, "y": 999}],
    }
    case = {
        "key": {"match": 23, "hero": "self", "t": 900},
        "evidence": {
            "t": 900,
            "tick": 2310,
            "coordinate_space": "world",
            "observer_team": 3,
            "history": [
                {
                    "t": 900,
                    "visible_enemies": [dict(hero="enemy", tick=2310, pos=[0, -2000])],
                }
            ],
            "visible_creeps": [dict(entity_index=20, entity_serial=10, pos=[-1000, 0])],
        },
        "sequence": [[None, None, None, None, 1000, -2000, None]],
    }
    roster = {r["hero"]: (r["team"], r["player_slot"]) for r in frame["heroes"]}
    return case, frame, roster


def test_project_authenticated_decision_with_unsigned_to_world_coordinates():
    case, frame, roster = setup_frame()
    assert _case_map(case, frame, roster) == {
        "t": 900,
        "observer_team": "dire",
        "points": [
            {"kind": "self", "hero": "self", "x": 1000, "y": -2000},
            {"kind": "ally", "hero": "ally", "x": 500, "y": -2000},
            {"kind": "enemy", "hero": "enemy", "x": 0, "y": -2000},
            {"kind": "enemy_creep", "x": -1000, "y": 0},
        ],
    }


@pytest.mark.parametrize("state", ["hidden", "unknown", None])
def test_hidden_values_have_no_effect_on_payload(state):
    case, before, roster = setup_frame()
    after = copy.deepcopy(before)
    after["heroes"][-1].update(
        x=111111, y=-999999, life_state=False, visibility={"radiant": "visible", "dire": state}
    )
    after["units"].extend(
        [
            dict(before["units"][0], visibility={"radiant": "visible", "dire": state}),
            dict(before["units"][0], health=0),
            dict(before["units"][0], life_state=2),
            dict(before["units"][0], x=None),
        ]
    )
    assert _case_map(case, before, roster) == _case_map(case, after, roster)


@pytest.mark.parametrize(
    ("target", "field", "bad"),
    [
        ("frame", "tick", 2311),
        ("frame", "t", 899),
        ("frame", "status", "missing_entity_manager"),
        ("self", "x", 17383),
        ("self", "player_slot", 131),
        ("enemy", "life_state", 2),
        ("enemy", "x", 16383),
        ("enemy", "visibility", {"dire": "hidden", "radiant": "visible"}),
        ("creep", "entity_serial", 11),
    ],
)
def test_mismatch_to_bound_projection_fails_closed(target, field, bad):
    case, frame, roster = setup_frame()
    rows = {
        "frame": frame,
        "self": frame["heroes"][0],
        "enemy": frame["heroes"][2],
        "creep": frame["units"][0],
    }
    rows[target][field] = bad
    with pytest.raises(ValueError):
        _case_map(case, frame, roster)


def test_exact_second_stops_before_any_later_observations(tmp_path):
    path = tmp_path / "frames.jsonl.gz"
    first = b'{"tick":2310,"t":900}\n'
    with gzip.open(path, "wb") as out:
        out.write(first + b'{"t":901,not valid JSON; future frame should never be consumed}\n')
    assert _decision_frame(path, 900) == (json.loads(first), hashlib.sha256(first).hexdigest())
    with pytest.raises(ValueError, match="Missing"):
        _decision_frame(path, 899)


def test_reject_sealed_partition_before_any_file_open(tmp_path):
    clip = {"decision_key": {"match": 23}}
    with pytest.raises(ValueError, match="development"):
        _read_case_map(
            {"match_id": 23, "partition": "evaluation", "build": 6999}, clip, "", tmp_path
        )


def test_streaming_all_decisions_reuses_a_same_second_for_different_heroes(tmp_path, monkeypatch):
    from dota_items.workflow import review_player_map_frames as frames

    case, frame, roster = setup_frame()
    ally_case = copy.deepcopy(case)
    ally_case["key"]["hero"] = "ally"
    ally_case["sequence"][-1][4:6] = [500, -2000]
    raw = json.dumps(frame).encode() + b"\n"
    path = tmp_path / "frames.gz"
    with gzip.open(path, "wb") as out:
        out.write(raw + b'{"t":901,invalid future frame}\n')
    manifest = {field: {"sha256": field} for field in ("capture", "prepared", "frames")}
    inputs = (manifest, {"cases": [case, ally_case]}, roster, path, {})
    monkeypatch.setattr(frames, "_match_inputs", lambda *args: inputs)
    monkeypatch.setattr(frames, "_decision_identity", lambda *args: "identity")
    clips = [{"clip_id": x["key"]["hero"], "decision_key": x["key"]} for x in [case, ally_case]]
    original_reader = frames._decision_frames
    requested = []

    def counted(path, seconds):
        requested.append(list(seconds))
        yield from original_reader(path, seconds)

    monkeypatch.setattr(frames, "_decision_frames", counted)
    binding = {"parsed": {"sha256": "manifest"}}
    maps, sources = frames._read_match_maps(binding, 23, clips, "protocol", tmp_path, complete=True)
    assert requested == [[900]]
    for ident in ("self", "ally"):
        markers = maps[ident]["points"]
        assert [p["hero"] for p in markers if p["kind"] == "self"] == [ident]
        assert sources[ident]["raw_frame_sha256"] == hashlib.sha256(raw).hexdigest()
    with pytest.raises(ValueError, match="omits"):
        frames._read_match_maps(binding, 23, clips[:1], "protocol", tmp_path, complete=True)
    with pytest.raises(ValueError, match="Duplicate"):
        frames._read_match_maps(binding, 23, clips * 2, "protocol", tmp_path, complete=True)


def test_full_map_population_rejects_duplicate_unknown_and_missing_matches():
    from dota_items.contracts.review_study import partition_for
    from dota_items.workflow.review_player_map_frames import _complete_groups

    matches = [mid for mid in range(1, 50) if partition_for(mid) == "development"][:2]
    bindings = [dict(partition="development", match_id=mid) for mid in matches]
    clips = [dict(clip_id=str(mid), decision_key={"match": mid}) for mid in matches]
    source = dict(matches=2, cases=2)
    receipt = dict(sample_matches=matches, prepared=bindings, **source)
    assert set(_complete_groups({"clips": clips}, source, receipt)[1]) == set(matches)
    for bad_clips in (
        [clips[0], clips[0]],
        [clips[0], dict(clips[1], decision_key={"match": 99})],
        [clips[0], dict(clips[1], decision_key=clips[0]["decision_key"])],
    ):
        with pytest.raises(ValueError):
            _complete_groups({"clips": bad_clips}, source, receipt)
    with pytest.raises(ValueError):
        _complete_groups({"clips": clips}, source, dict(receipt, prepared=bindings + bindings[:1]))
    with pytest.raises(ValueError):
        _complete_groups({"clips": clips}, dict(source, cases=3), receipt)
