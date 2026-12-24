"""Anonymous aggregate and synthetic counterexamples only."""

from dataclasses import replace
from fractions import Fraction
from itertools import product

import pytest
from test_wave_access import scene

from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.data.wave import forecast as wave_access
from dota_items.data.wave.forecast import window_bounds as bounds
from dota_items.workflow import wave_geometry as flow


def test_public_denominators_and_signs():
    path = flow.ROOT / "docs" / "acceptance"
    row = parse_source_json(read_source_bytes(path / "wave-access-windows-003.json"))
    assert flow.verify("windows", row)["matches"] == 140
    prior = parse_source_json(read_source_bytes(path / "wave-access-003.json"))
    assert row["access_sha256"] == flow.verify("access", prior)["sha256"]
    result = {
        **row["from_original_counts"],
        "meeting_unknown_excluded": row["meeting_unknown_excluded"],
    }
    assert result["meeting_unknown_excluded"] == 459
    assert result["scored"]["cases"] == 2128
    assert result["scored"]["net_correct_vs_always_reached"] == -345
    outer = result["known_meeting_outer_bounds"]
    assert outer["cases"] == 2268
    assert outer["net_correct_vs_always_reached"] == [-389, -301]
    assert outer["outside_gap_pp"][0] == 0.368363
    assert 56 * 1767 > 191 * 501
    assert outer["matches_still_worse_at_least"] == 80
    full = result["complete_windows_outer_bounds"]
    assert full["cases"] == 1709
    assert full["net_correct_vs_always_reached"] == [-345, 56]
    assert full["outside_gap_pp"][0] == 4.66597


def test_count_envelopes_cover_all_small_allocations():
    def extremes(rows):
        rates, nets = zip(*rows, strict=True)
        return (
            [round(float(x * 100), 6) for x in (min(rates), max(rates))],
            [min(nets), max(nets)],
        )

    for b, d, u, v in product(range(4), repeat=4):
        a, c = 1, 2
        n, m = a + b, c + d
        envelope = extremes(
            (Fraction(a + i, n + u) - Fraction(c + j, m + v), a - b + 2 * i - u)
            for i in range(u + 1)
            for j in range(v + 1)
        )
        for p in range(b + d + 1):
            report = bounds((a, b, u), (c, d, v), p)
            outer = report["known_meeting_outer_bounds"]
            assert (outer["outside_gap_pp"], outer["net_correct_vs_always_reached"]) == envelope
            full = report["complete_windows_outer_bounds"]
            trimmed = extremes(
                (Fraction(a, n - x) - Fraction(c, m - y), a - b + x)
                for x in range(b + 1)
                for y in range(d + 1)
                if x + y == p
            )
            assert (full["outside_gap_pp"], full["net_correct_vs_always_reached"]) == trimmed


def test_same_report_can_hide_opposite_complete_window_score_changes():
    def sample(missing_on_missed):
        rows = []
        for x in (4000, 4100):
            missing = 64 if (x == 4000) == missing_on_missed else None
            arrived = wave_access.measure(*scene(x=x, entry=60, missing=missing))
            absent = wave_access.measure(*scene(x=x, entry=73))
            rows.extend((arrived, arrived, absent))
        rows = [replace(r, key=(1, 2, 40 + 30 * i)) for i, r in enumerate(rows)]
        complete = [r for r in rows if r.complete]
        comparison = wave_access.summarize(complete)["paired_to_always_reached"]["static"]
        gain = comparison["corrected_outside"] - comparison["lost_reached"]
        prior = wave_access.summarize(rows)
        windows = wave_access.summarize_windows(iter(rows), prior)
        real = windows["complete"]["static_vs_always_reached"]
        assert real["corrected_outside"] - real["lost_reached"] == gain
        assert windows["incomplete_reached"]["missed_by_static"]["cases"] == (
            2 if missing_on_missed else 0
        )
        return prior, gain

    left, positive = sample(True)
    right, negative = sample(False)
    assert left == right
    assert (positive, negative) == (1, -1)


@pytest.mark.parametrize("bad", [3.0, True, -1, 7])
def test_invalid_incomplete_counts(bad):
    with pytest.raises(ValueError):
        bounds((1, 2, 3), (4, 4, 5), bad)


@pytest.mark.parametrize(
    "mutation",
    [
        {"complete": 1},
        {"complete": None},
        {"expected": False},
        {"controls": (1,)},
        {"controls": ()},
        {"outcome": "other"},
        {"outcome": "access_unknown"},
        {"outcome": "meeting_unknown"},
    ],
)
def test_invalid_window_flags_cannot_match_original_counts(mutation):
    original = wave_access.measure(*scene())
    with pytest.raises(ValueError, match="window state"):
        wave_access.summarize_windows(
            [replace(original, **mutation)], wave_access.summarize([original])
        )


def test_unverified_original_and_wrong_digest_are_rejected(monkeypatch):
    original = wave_access.measure(*scene())
    with pytest.raises(ValueError, match="original access"):
        wave_access.summarize_windows([original], {"eligible": {}})
    monkeypatch.setattr(flow, "_measure_access", lambda *args: {})
    monkeypatch.setattr(flow, "verify", lambda *args: {"sha256": "0" * 64})
    with pytest.raises(ValueError, match="Original access table"):
        flow.windows()


def test_complete_subgroup_and_static_errors_partition_the_original_comparison():
    path = flow.ROOT / "docs" / "acceptance"
    row = parse_source_json(read_source_bytes(path / "wave-access-windows-003.json"))
    prior = parse_source_json(read_source_bytes(path / "wave-access-003.json"))
    full, partial = row["complete"], row["incomplete_reached"]
    assert partial["missed_by_static"] == {"cases": 101, "matches": 74}
    assert partial["predicted_by_static"] == {"cases": 318, "matches": 125}
    assert (
        partial["cases"]
        == 419
        == partial["missed_by_static"]["cases"] + partial["predicted_by_static"]["cases"]
    )
    assert full["matches"] == 140 == sum(full["static_vs_always_reached"]["better_tied_worse"])
    assert full["cases"] + partial["cases"] == prior["scored"]["cases"]
    assert full["outside"] == prior["observed"]["outside"]
    assert full["reached"]["cases"] + partial["cases"] == prior["observed"]["reached"]["cases"]
    all_rows = prior["paired_to_always_reached"]["static"]
    complete = full["static_vs_always_reached"]
    assert complete["corrected_outside"] == all_rows["corrected_outside"] == 56
    assert (
        complete["lost_reached"] + partial["missed_by_static"]["cases"] == all_rows["lost_reached"]
    )
    assert complete["corrected_outside"] - complete["lost_reached"] == -244
