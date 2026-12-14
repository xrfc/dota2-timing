"""Synthetic packets only. Never enumerate replay directories."""

import json
from hashlib import sha256

import pytest

from dota_items.workflow import lane_forecast_pilot as pilot


def capture(*raw):
    return {
        "start_s": 100,
        "interval_s": 1 / 30,
        "heroes": [{"tick": 500 + r, "raw": 3000 + r, "heroes": []} for r in raw],
        "packets": [{"tick": 500 + r, "raw": 3000 + r, "units": {}} for r in raw],
    }


def unit(team, visible_to, **extra):
    return dict(team=team, visible_to=visible_to, xy=[1, 2], hp=400, **extra)


def hero(name, team=2, visible=(2, 3), **extra):
    return {
        **unit(team, list(visible)),
        "hero": name,
        "human": True,
        "alive": True,
        "max_hp": 550,
        "visibility_unknown_for": [],
        "lh": 20,
        **extra,
    }


def test_aligned_cutoff_no_future_fill_or_stale_carryover():
    source = capture(25, 29, 31, 61, 89)
    for h in source["heroes"]:
        h["heroes"].append(hero("core", lh=h["tick"]))
    for p in source["packets"]:
        p["units"]["3-4"] = unit(2, [2], life=0, maximum=p["tick"])
    views, deaths = pilot._project(source)
    assert deaths == set()
    assert [
        (v["t"], v["tick"], v["heroes"][0]["lh"], v["creeps"][0]["max_hp"]) for v in views[2]
    ] == [(1, 529, 529, 529), (3, 589, 589, 589)]
    assert all(v["heroes"][0]["lh"] is None and v["creeps"] == [] for v in views[3])


def test_views_exclude_hidden_and_confine_counters_and_death_evidence():
    source = capture(29, 59)
    source["heroes"][0]["heroes"] = [
        hero("core"),
        hero("bot", human=False),
        hero("other", team=3, visible=[3]),
        hero("unconfirmed", alive=None),
        hero("dead", alive=False),
        hero("hidden_dead", visible=[3], alive=False),
        hero("missing", xy=None),
    ]
    source["heroes"][1]["heroes"] = [
        hero("core", visible=[2], xy=[7, 9], visibility_unknown_for=[3]),
        hero("other", team=3),
    ]
    source["packets"][0]["units"] = {
        "1-2": unit(2, [2], life=0, maximum=0),
        "2-3": unit(3, [3], life=0, maximum=500),
        "3-4": {"life": 2, "hp": 0},
        "4-5": unit(2, [2], life=0, maximum=None) | {"xy": [float("inf"), 1]},
    }
    views, deaths = pilot._project(source)
    assert deaths == {(1, "dead")}
    frame = views[2][0]
    assert [h["id"] for h in frame["heroes"]] == ["core"]
    assert frame["heroes"][0]["lh"] == 20
    assert frame["creeps"] == [
        dict(id="1-2", kind="lane", name=None, x=1, y=2, team=2, hp=400, max_hp=None)
    ]
    assert frame["events"] == frame["neutrals"] == []
    assert frame["enemies"] == [dict(id="other", status="hidden", last=None)]
    assert views[3][1]["enemies"] == [dict(id="core", status="unknown", last=dict(t=1, x=1, y=2))]
    assert [h["id"] for h in views[3][1]["heroes"]] == ["other"]


@pytest.mark.parametrize("field", ("tick", "raw", "interval_s", "time", "hero"))
def test_ambiguous_samples_fail(field):
    source = capture(29, 59)
    if field in ("tick", "raw"):
        source["packets"][1][field] -= 1
    elif field == "interval_s":
        source[field] = 1 / 15
    elif field == "time":
        source["packets"].reverse()
    else:
        source["heroes"][0]["heroes"] = [hero("dup"), hero("dup")]
    with pytest.raises(ValueError):
        pilot._project(source)


def register(tmp_path, monkeypatch, blob=b"unused"):
    monkeypatch.setattr(pilot, "ROOT", tmp_path)
    manifest = {
        "capture_version": "capture",
        "protocol_sha256": "protocol",
        "development_evidence": {str(i): sha256(blob).hexdigest() for i in range(30, 0, -1)},
    }
    raw = json.dumps(manifest).encode()
    path = tmp_path / "experiment/frozen.json"
    path.parent.mkdir()
    path.write_bytes(raw)
    monkeypatch.setattr(pilot, "FROZEN_SHA256", sha256(raw).hexdigest())
    return path


def test_reject_unknown_before_file_lookup_and_verify_manifest(tmp_path, monkeypatch):
    path = register(tmp_path, monkeypatch)
    assert pilot.matches() == list(range(1, 31))
    for mid in (31, True, "1", "../1"):
        with pytest.raises(ValueError, match="registered development"):
            pilot.read(mid)
    path.write_bytes(b"{}")
    with pytest.raises(ValueError, match="Changed"):
        pilot.matches()


@pytest.mark.parametrize("alter", ("valid", "split", "build", "id", "digest", "short"))
def test_read_bound_capture_only(tmp_path, monkeypatch, alter):
    zstd = pytest.importorskip("zstandard")
    source = capture(29, 598 * 30 + 29 if alter != "short" else 59)
    source.update(
        schema="carry-lane-evidence/1",
        identity=dict(
            match_id=1,
            game_build=6999 if alter == "build" else 7014,
            parse_error=None,
            truncated_at_tick=None,
        ),
        binding=dict(
            match_id=2 if alter == "id" else 1,
            split="other" if alter == "split" else "development",
            protocol_sha256="protocol",
            capture_version="capture",
            frozen_model_sha256=None,
        ),
    )
    blob = zstd.ZstdCompressor().compress(json.dumps(source).encode())
    register(tmp_path, monkeypatch, blob)
    path = tmp_path / "evidence/capture/development/1.json.zst"
    path.parent.mkdir(parents=True)
    path.write_bytes(blob if alter != "digest" else b"tampered")
    if alter != "valid":
        with pytest.raises(ValueError):
            pilot.read(1)
        return
    views, evidence, deaths = pilot.read(1)
    assert views[2][-1]["t"] == views[3][-1]["t"] == 599
    assert deaths == set()
    assert evidence["capture_sha256"] == sha256(blob).hexdigest()
    assert evidence["build"] == 7014
