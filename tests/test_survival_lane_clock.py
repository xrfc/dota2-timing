import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/bind_survival_lane_clock.py"
spec = importlib.util.spec_from_file_location("bind_survival_lane_clock", SCRIPT)
clock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(clock)


def test_fractional_game_start_and_exact_exclusive_end():
    interval = 0.03333333507180214  # actual 30-Hz ServerInfo float32
    for start in (0.0, 600.0, 900.114):
        lo, hi = clock.lane_bounds(start, interval)
        for raw, expected in [(lo - 1, False), (lo, True), (hi - 1, True), (hi, False)]:
            assert (0 <= raw * interval - start < 600) is expected


def test_each_shot_rebinds_via_packet_and_pause_adjusted_axis():
    survival = {
        "shots": [
            {"shot_id": 1, "launch_tick": 201, "anchor_clock_tick": 110},
            {"shot_id": 2, "launch_tick": 202, "anchor_clock_tick": 110},
            {"shot_id": 3, "launch_tick": 220, "anchor_clock_tick": 120},
        ]
    }
    mapping = {201: (0, 710, 110), 202: (0, 711, 110), 220: (0, 729, 120)}
    bound, count = clock.bind_shots(survival, mapping, (110, 120))
    assert count == 2 and [r["shot_id"] for r in bound] == [1, 2, 3]
    survival["shots"][0]["anchor_clock_tick"] = 710
    with pytest.raises(ValueError, match="pause-adjusted"):
        clock.bind_shots(survival, mapping, (110, 120))


def test_bad_interval_missing_duplicates_and_development_time_disagreement():
    with pytest.raises(ValueError, match="tick interval"):
        clock.lane_bounds(100, 0.5)
    row = {"shot_id": 0, "launch_tick": 104, "anchor_clock_tick": 18000}
    with pytest.raises(ValueError, match="duplicate"):
        clock.bind_shots({"shots": [row, row]}, {104: (0, 19000, 18000)}, (0, 18000))
    with pytest.raises(ValueError, match="Missing"):
        clock.bind_shots({"shots": [row]}, {}, (0, 18000))
    source = {"shots": [{**row, "launch_game_s": 599.99}]}
    with pytest.raises(ValueError, match="classification"):
        clock.compare_development(source, [row], 0, 1 / 30, (0, 18000))


def test_reference_digest_checked_even_when_source_has_same_times(tmp_path):
    import hashlib
    import json

    path = tmp_path / "v1.json"
    source = {"match_id": 42, "archive_sha256": "archive", "shots": []}
    path.write_text(json.dumps(source))
    survival = {**source, "observations_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    assert clock.compare_original(path, survival, [], 0, 1 / 30, (0, 18000))["compared_shots"] == 0
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="registered SHA-256"):
        clock.compare_original(path, survival, [], 0, 1 / 30, (0, 18000))
