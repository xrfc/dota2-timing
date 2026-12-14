"""Exercise the 002 → 004 → 006 development chain with synthetic, hashed archives."""

from hashlib import sha256

import pytest
from test_carry_clock_metrics import shot
from test_carry_launch_motion import game

from dota_items.data import carry_clock_metrics as clock
from dota_items.storage import digest, json_bytes
from dota_items.workflow import carry_motion as flow


def test_public_only_reads_the_published_aggregate(monkeypatch):
    published = flow.cohort.REPO / "docs/acceptance/carry-clock-006.json"
    read = flow.read_source_bytes
    opened = []

    def public_only(path):
        assert path == published
        opened.append(path)
        return read(path)

    monkeypatch.setattr(flow, "read_source_bytes", public_only)
    monkeypatch.setattr(flow.cohort, "matches", lambda _: pytest.fail("Unexpected roster read"))
    report = flow.public()
    assert opened == [published]
    assert report["development_only"] and report["real_fits"] == 0
    assert report["directions_available"] is False
    assert report["matches"] == 30
    assert report["competition_share"] == {
        "count": 3003 / 5184,
        "scored": 609 / 1440,
        "unpaired": 2394 / 3744,
    }
    assert report["coverage_difference"] == 609 / 3003 - 831 / 2181
    for group, total, scored in (
        ("all", 5184, 1440),
        ("carry", 1490, 397),
        ("competition", 3003, 609),
        ("no_competition", 2181, 831),
    ):
        entry = report["groups"][group]
        assert entry["count"] == total and entry["paired"] == entry["scored"] == scored
        assert entry["coverage"] == scored / total


def _archive(monkeypatch, *, fault=None):
    """Only the byte store and the registration are synthetic. All transforms run."""
    zstd = pytest.importorskip("zstandard")
    files = {}
    paths = {}
    ids = list(range(101, 131))
    capture = flow.cohort.capture_version()
    contact = flow.calibration.source_version()
    producer = flow.study.version()
    exp = flow.study.ROOT / "experiment"

    def put(name, path, data, *, compress=False):
        raw = json_bytes(data)
        if compress:
            raw = zstd.ZstdCompressor().compress(raw)
        files[path] = raw
        paths.setdefault(name, path)
        return sha256(raw).hexdigest()

    def registered(split):
        assert split == "development"
        return ids.copy()

    monkeypatch.setattr(flow.cohort, "matches", registered)
    receipts, matches = {}, {}
    for mid in ids:
        # Repeated local IDs in different games require a joint game/launch identity.
        lane = game(start=(411 if mid % 2 else 409, 0))
        lane["identity"].update(match_id=mid, game_build=7011)
        lane["binding"].update(
            match_id=mid,
            archive_sha256=digest(mid),
            capture_version=capture,
            protocol_sha256=flow.cohort.PROTOCOL,
            frozen_model_sha256=None,
        )
        attack = lane["attacks"][0]
        attack.update(speed=1000, travel_s=0.4, source_class="CDOTA_Unit_Hero_Luna")
        lane["attacks"].append(dict(attack, launch_id=8, target_id="40-8"))
        # Include the adjacent 110 -> 112 packet pair referenced by the scored clock.
        lane["packets"].extend(
            dict(tick=200 + raw, raw=raw, units={}) for raw in (105, 107, 109, 110, 112)
        )
        rows = [
            shot(
                7,
                launch_previous=99,
                launch_raw=101,
                launch_wire=100,
                damage_previous=110,
                damage_wire=111,
                damage_raw=112,
                competition="competition" if mid % 2 else "no_competition",
            ),
            dict(
                launch_id=8,
                group="unpaired",
                status="unpaired",
                carry=False,
                competition="unknown_competition",
                other_hero_launch=False,
                direct=False,
            ),
        ]
        record = dict(
            match_id=mid, build=7011, bias_s=-0.05, endpoints_sha256=digest(mid), rows=rows
        )
        metrics = clock.score(rows, record["bias_s"])
        # These faults are deliberately re-hashed all the way to the acceptance
        # record. Passing byte integrity must never replace semantic checks.
        if mid == ids[0]:
            if fault == "validation":
                lane["binding"]["split"] = "validation"
            elif fault == "wrong_lane":
                lane["identity"]["match_id"] = mid + 1
            elif fault == "wrong_clock":
                record["match_id"] = mid + 1
            elif fault == "previous":
                rows[0]["launch_previous"] = 98
            elif fault == "missing_speed":
                attack["speed"] = None
            elif fault == "wrong_speed":
                attack["speed"] = 800
            elif fault == "wrong_bias":
                record["bias_s"] = 0.02
        lane_sha = put(
            "lane",
            flow.cohort.ROOT / f"evidence/{capture}/development/{mid}.json.zst",
            lane,
            compress=True,
        )
        receipt = {
            "binding": lane["binding"],
            "lane_sha256": lane_sha,
            "contact_sha256": digest(mid),
            "contact_version": contact,
            "protocol_sha256": flow.calibration.PROTOCOL,
        }
        receipts[str(mid)] = put(
            "receipt",
            flow.calibration.ROOT / f"evidence/development/{mid}.receipt.json",
            receipt,
        )
        matches[str(mid)] = {
            "match_id": mid,
            "build": 7011,
            "rows_sha256": put("rows", exp / f"rows/development/{mid}.json", record),
            "metrics": metrics,
        }

    versions = dict(code_sha256=producer, contact_sha256=contact, capture_sha256=capture)
    summary = clock.aggregate(flow.study.protocol(), "development", matches)
    report = dict(
        schema="carry-clock-evaluation/1",
        split="development",
        frozen_sha256=None,
        receipts=receipts,
        matches=matches,
        summary=summary,
        binding=dict(**versions, development=receipts, protocol_sha256=flow.study.PROTOCOL),
    )
    report_sha = put("report", exp / "development.json", report)
    source = dict(
        schema="carry-clock-acceptance/1",
        **versions,
        development=dict(**summary, builds={"7011": len(ids)}, report_sha256=report_sha),
    )
    source_sha = put("source", flow.cohort.REPO / "docs/acceptance/carry-clock-006.json", source)
    monkeypatch.setattr(flow, "SOURCE", source_sha)

    # Any request for validation, a real development file or an extra input fails.
    def regular(path):
        assert path != paths["source"]
        if path not in files:
            raise FileNotFoundError("Synthetic missing original")

    monkeypatch.setattr(flow, "_regular", regular)
    monkeypatch.setattr(flow, "read_source_bytes", files.__getitem__)
    return files, paths


def test_development_recomputes_the_frozen_residual_and_retains_missing_targets(monkeypatch):
    files, _ = _archive(monkeypatch)
    reads = []

    def read(path):
        reads.append(path)
        return files[path]

    monkeypatch.setattr(flow, "read_source_bytes", read)
    result = flow.development()
    assert set(reads) == set(files) and len(reads) == 92
    assert result["development_only"] and result["matches"] == 30 and result["real_fits"] == 0
    groups = result["groups"]["all"]
    overall = groups["all"]["all"]
    assert overall["count"] == 60 and overall["paired"] == overall["scored"] == 30
    assert overall["coverage"] == 0.5
    assert overall["signed_s"] == pytest.approx(0.4 - 0.05 - 10 / 30)
    assert groups["approaching"]["competition"]["scored"] == 15
    assert groups["receding"]["no_competition"]["scored"] == 15
    assert groups["unknown"]["unknown_competition"]["unpaired"] == 30
    assert result["unknown_direction_reasons"] == {"missing_target_entity": 30}
    assert result["groups"]["carry"]["all"]["all"]["count"] == 30
    assert result["within_match"]["all"]["receding_minus_approaching"]["all"]["matches"] == 0


@pytest.mark.parametrize("component", ["source", "report", "rows", "receipt", "lane"])
def test_development_rejects_changed_bytes_at_every_link(monkeypatch, component):
    files, paths = _archive(monkeypatch)
    files[paths[component]] += b" "
    with pytest.raises(ValueError, match="Changed development evidence"):
        flow.development()


@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        ("validation", "development receipt"),
        ("wrong_clock", "development launch archive"),
        ("wrong_lane", "development launch archive"),
        ("wrong_speed", "travel time"),
        ("missing_speed", "travel time"),
        ("previous", "launch clocks"),
        ("wrong_bias", "baseline"),
    ],
)
def test_consistent_hashes_do_not_admit_inconsistent_inputs(monkeypatch, fault, reason):
    _archive(monkeypatch, fault=fault)
    with pytest.raises(ValueError, match=reason):
        flow.development()


def _score(lane, **updates):
    row = (
        shot(
            7,
            launch_previous=99,
            launch_raw=101,
            launch_wire=100,
            damage_previous=101,
            damage_wire=102,
            damage_raw=103,
        )
        | updates
    )
    lane["attacks"][0].update(speed=1000, wire_launch_tick=row["launch_wire"])
    record = dict(match_id=12, rows=[row], bias_s=-0.05)
    # Even the recomputed 006 metric summary agrees with the modified values.
    return flow._game(record, lane, clock.score([row], record["bias_s"]))


@pytest.mark.parametrize(
    "updates",
    [
        dict(launch_wire=99),
        dict(launch_wire=102),
        dict(damage_previous=99, damage_wire=101, damage_raw=101),
        dict(damage_wire=101),
        dict(damage_wire=104),
        dict(damage_wire=102.0),
        dict(damage_previous=102, damage_wire=103),
        dict(rounding_error_ticks=-0.001),
        dict(rounding_error_ticks=0.011),
    ],
)
def test_reject_impossible_scored_packet_clock_even_with_matching_metrics(updates):
    with pytest.raises(ValueError, match="damage bracket"):
        _score(game(), **updates)


def test_reject_wide_replay_gap_despite_valid_simulation_times():
    lane = game()
    lane["packets"][-1]["tick"] += 1
    with pytest.raises(ValueError, match="damage bracket"):
        _score(lane)


def test_right_endpoints_and_pause_do_not_require_extra_motion_history():
    lane = game()
    lane["packets"].pop(0)
    lane["packets"].insert(-1, dict(tick=302, raw=101, units={}))
    result = _score(lane, launch_wire=101, damage_wire=103, rounding_error_ticks=0.01)
    assert result["unknown_direction_reasons"] == {"insufficient_history": 1}
    assert result["groups"]["all"]["unknown"]["all"]["scored"] == 1


@pytest.mark.parametrize("suffix", ["invalid", "truncated", "extra", "second"])
def test_single_complete_compressed_frame_required(monkeypatch, suffix):
    zstd = pytest.importorskip("zstandard")
    frame = zstd.ZstdCompressor().compress(b"{}")
    raw = {
        "invalid": b"not a frame",
        "truncated": frame[:-1],
        "extra": frame + b"trailing data",
        "second": frame + frame,
    }[suffix]
    monkeypatch.setattr(flow, "read_source_bytes", lambda _: raw)
    with pytest.raises(ValueError, match="Invalid compressed"):
        flow._read(None, sha256(raw).hexdigest(), compressed=True)
