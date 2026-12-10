"""Build and time checks using synthetic replay frames and camp coordinates."""

import gzip
import hashlib
import json

import pytest

from dota_items.data import review_camp_distance as geometry


def camp(tick):
    return {
        "class_name": "CDOTA_NeutralSpawner",
        "source": "replay_native_spawner",
        "tick": tick,
        "build": 6999,
        "x": 16384.125,
        "y": 16384.25,
    }


def frame(t):
    tick = t * 30 + 120
    return {
        "t": t,
        "tick": tick,
        "camps": [camp(tick)],
        "heroes": [{"hero": "carry", "x": 16387.125, "y": 16388.25}],
    }


def write_frames(path, rows):
    with gzip.open(path, "wt", encoding="utf-8") as writer:
        for row in rows:
            writer.write(json.dumps(row) + "\n")


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    data = b"[[0.125,0.25]]"
    monkeypatch.setattr(geometry, "NATIVE_CENTRES_SHA256", hashlib.sha256(data).hexdigest())
    case = {
        "key": {"match": 8, "hero": "carry", "t": 27},
        "evidence": {
            "coordinate_space": "world",
            "camps_are_geometry_only": True,
            "t": 27,
            "tick": 930,
            "history": [{"t": t} for t in (17, 22, 27)],
        },
        "sequence": [[None] * 7, [None] * 7, [0, 0, 0, 0, 3.125, 4.25, 0]],
    }
    path = tmp_path / "frames.gz"
    write_frames(path, [frame(0), frame(27)])
    projection = {"match_id": 8, "patch": "7.42a", "build": 6999, "cases": [case]}
    return projection, path, {(0, 0)}


def test_native_world_distance_unchanged_with_future_deleted(inputs):
    projection, path, reference = inputs
    truncated = geometry.match_distances(projection, path, reference)
    future = frame(28)
    future["heroes"][0]["x"] = 18000
    future["camps"].clear()
    write_frames(path, [frame(0), frame(27), future])
    assert geometry.match_distances(projection, path, reference) == truncated
    assert truncated[0] == {(8, "carry", 27): 5.0}
    assert truncated[1]["checked_cases"] == 1


def test_distance_missing_position_stays_unknown(inputs):
    projection, path, reference = inputs
    decision = frame(27)
    decision["heroes"][0]["x"] = None
    write_frames(path, [frame(0), decision])
    distances, receipt = geometry.match_distances(projection, path, reference)
    assert distances == {(8, "carry", 27): None}
    assert receipt["missing_positions"] == 1


def test_pinned_reference_file_refuses_changed_bytes(tmp_path, monkeypatch):
    path = tmp_path / "mapdata.json"
    path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(geometry, "REFERENCE_PATH", path)
    with pytest.raises(ValueError, match="digest differs"):
        geometry.load_reference_map()


@pytest.mark.parametrize(
    ("problem", "error"),
    [
        ("wrong_projection_build", "build 6999"),
        ("wrong_native_build", "different build"),
        ("different_tick", "different build, source or tick"),
        ("no_centres", "roster differs"),
        ("duplicate_centres", "roster differs"),
        ("missing_coordinate", "coordinates missing"),
        ("mutated_precise_centre", "full-precision native geometry differs"),
        ("moved_after_opening", "geometry differs from opening"),
        ("opening_too_late", "postdates the decision"),
        ("missing_second", "missing from native capture"),
        ("wrong_projected_position", "differs from decision-second native"),
        ("wrong_decision_tick", "coordinate identity differs"),
        ("duplicate_key", "Duplicate decision key"),
    ],
)
def test_mismatched_geometry_and_cases_fail_closed(inputs, problem, error):
    projection, path, reference = inputs
    opening, decision = frame(0), frame(27)
    case = projection["cases"][0]
    if problem == "wrong_projection_build":
        projection["build"] = 6989
    elif problem == "wrong_native_build":
        decision["camps"][0]["build"] = 6989
    elif problem == "different_tick":
        decision["camps"][0]["tick"] += 1
    elif problem == "no_centres":
        opening["camps"].clear()
    elif problem == "duplicate_centres":
        opening["camps"] *= 2
    elif problem == "missing_coordinate":
        opening["camps"][0]["y"] = None
    elif problem == "mutated_precise_centre":
        opening["camps"][0]["x"] += 0.125
    elif problem == "moved_after_opening":
        decision["camps"][0]["x"] += 0.125
    elif problem == "opening_too_late":
        opening = frame(28)
    elif problem == "missing_second":
        decision = frame(26)
    elif problem == "wrong_projected_position":
        case["sequence"][-1][4] += 16384
    elif problem == "wrong_decision_tick":
        case["evidence"]["tick"] += 1
    elif problem == "duplicate_key":
        projection["cases"].append(case)
    write_frames(path, [opening, decision])
    with pytest.raises(ValueError, match=error):
        geometry.match_distances(projection, path, reference)


def test_physical_prefix_keeps_all_original_frames_through_decision(inputs, monkeypatch):
    projection, path, reference = inputs
    original = [frame(t) for t in (0, 4, 19, 27, 28, 30)]
    write_frames(path, original)
    full, _ = geometry.match_distances(projection, path, reference)
    calculate = geometry.match_distances

    def inspect_prefix(selected, prefix, centres):
        assert json.loads(gzip.decompress(prefix.getvalue()).splitlines()[-1])["t"] == 27
        assert [json.loads(row) for row in gzip.decompress(prefix.getvalue()).splitlines()] == (
            original[:4]
        )
        return calculate(selected, prefix, centres)

    monkeypatch.setattr(geometry, "match_distances", inspect_prefix)
    assert geometry.check_prefix(projection, path, reference, full) == {
        "checked_cases": 1,
        "max_absolute_difference": 0.0,
        "frames": 4,
        "decision_second": 27,
    }
    full[8, "carry", 27] = 4.9
    with pytest.raises(ValueError, match="Distance changed"):
        geometry.check_prefix(projection, path, reference, full)
