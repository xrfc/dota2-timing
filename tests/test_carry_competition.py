"""Competition timing checks on public development summaries and tiny integer tables."""

import json
from itertools import product
from pathlib import Path

import pytest

from dota_items.data import carry_competition as comparison
from dota_items.workflow import carry_motion as flow

ROOT = Path(__file__).resolve().parents[1] / "docs/acceptance"


def public(name):
    return json.loads((ROOT / f"carry-{name}.json").read_bytes())


@pytest.mark.parametrize(("mode", "source"), [("pairing", "004、005、006"), ("public", "006")])
def test_failed_public_checks_only_point_to_required_reports(monkeypatch, capsys, mode, source):
    from test_carry_motion_readiness import _cli

    def broken():
        raise ValueError("PRIVATE-FILENAME")

    monkeypatch.setattr(flow, mode, broken)
    with pytest.raises(SystemExit) as stop:
        _cli(monkeypatch, mode)
    assert stop.value.code == 2
    result = capsys.readouterr()
    assert not result.out and "PRIVATE" not in result.err
    assert source in result.err and "请用 preflight" not in result.err


def test_two_window_bounds_are_exact_for_all_small_tables():
    for total in range(9):
        feasible = {}
        for both, left, right in product(range(total + 1), repeat=3):
            neither = total - both - left - right
            if neither >= 0:
                feasible.setdefault((both + left, both + right), []).append(
                    (both, left, right, neither, left + right)
                )
        assert len(feasible) == (total + 1) ** 2
        for (launch, damage), cells in feasible.items():
            limits = comparison.bounds(total, launch, damage)
            for i, key in enumerate(("both", "launch_only", "damage_only", "neither", "different")):
                counts = {r[i] for r in cells}
                assert limits[key] == [min(counts), max(counts)]
                if key == "different":
                    assert set(range(min(counts), max(counts) + 1, 2)) == counts


@pytest.mark.parametrize("counts", [(True, 0, 0), (3, 1.0, 1), (2, -1, 1), (2, 1, 3), (2, 3, 1)])
def test_impossible_populations_rejected(counts):
    with pytest.raises(ValueError):
        comparison.bounds(*counts)


def test_pairing_reads_only_published_inputs_and_preserves_007(monkeypatch):
    seen = []
    read = flow.read_source_bytes

    def published(path):
        assert path.parent == ROOT
        seen.append(path.name)
        return read(path)

    monkeypatch.setattr(flow, "read_source_bytes", published)
    monkeypatch.setattr(flow.cohort, "matches", lambda _: pytest.fail("No private roster needed"))
    result = flow.pairing()
    assert sorted(seen) == [
        "carry-attribution-005.json",
        "carry-calibration-004.json",
        "carry-clock-006.json",
    ]
    assert result == public("competition-007")
    coverage = public("motion-coverage-007")
    assert result["source_sha256"]["clock"] == coverage["source_sha256"]
    assert (
        result["development_only"]
        and not result["directions_available"]
        and result["real_fits"] == 0
    )
    for group, counts in result["launch_groups"].items():
        assert counts["launches"] == coverage["groups"][group]["count"]
        assert (
            counts["scored"]
            == counts["strict"] + counts["added"]
            == coverage["groups"][group]["scored"]
        )
    differences = result["rate_difference"]
    assert differences["strict"] + differences["added"] == pytest.approx(differences["scored"])
    assert differences["scored"] == coverage["coverage_difference"]
    assert result["competition_bounds"]["combined"] == {
        "total": 1440,
        "launch": 609,
        "damage": 669,
        "both": [194, 605],
        "launch_only": [4, 415],
        "damage_only": [64, 475],
        "neither": [356, 767],
        "different": [68, 890],
    }


@pytest.mark.parametrize(
    "fault",
    [
        "changed_reference",
        "changed_count",
        "changed_match",
        "release",
        "rounding",
        "contact",
        "lost_pair",
        "proxy",
        "different_baseline",
        "added",
        "isolated",
        "damage",
        "partition",
    ],
)
def test_incompatible_public_inputs_never_establish_a_bound(fault):
    original = public("calibration-004")
    pairs = public("attribution-005")
    clock = public("clock-006")
    contact = pairs["development"]["contact"]
    groups = clock["development"]["groups"]
    if fault == "changed_reference":
        original["frozen_sha256"] = "0" * 64
    elif fault == "changed_count":
        groups["competition"]["count"] += 1
    elif fault == "changed_match":
        clock["development"]["matches"] -= 1
    elif fault == "release":
        pairs["frozen_sha256"] = "0" * 64
    elif fault == "rounding":
        contact["groups"]["no_competition"]["endpoints"]["added"]["paired"] += 0.1
    elif fault == "contact":
        pairs["contact_sha256"] = "0" * 64
    elif fault == "lost_pair":
        groups["all"]["scored"] -= 1
    elif fault == "proxy":
        contact["groups"]["carry"]["endpoints"]["damage_proxy"]["paired"] -= 1
    elif fault == "different_baseline":
        groups["carry"]["packet"]["receipt"]["mae_s"] += 0.001
    elif fault == "added":
        contact["diagnostics"]["added_with_competition"] = 0
    elif fault == "isolated":
        groups["isolated"]["scored"] += 1
    elif fault == "damage":
        groups["damage_competition"]["scored"] += 1
    elif fault == "partition":
        statuses = contact["groups"]["competition"]["endpoints"]["extended"]["statuses"]
        statuses["target_hp_delta_disagrees"] -= 1
        statuses["multiple_rejection_reasons"] += 1
    with pytest.raises(ValueError):
        comparison.summarize(original, pairs, clock)


@pytest.mark.parametrize(
    ("offset", "missing", "launch_group", "at_damage", "pair_group"),
    [
        (-61, None, "no_competition", False, "isolated"),
        (-60, None, "competition", False, "isolated"),
        (0, None, "competition", True, "added"),
        (1, None, "no_competition", True, "added"),
        (0, "raw", "no_competition", False, "isolated"),
        (0, "target_id", "unknown_competition", False, "isolated"),
    ],
)
def test_launch_and_damage_use_separate_receipt_windows(
    offset, missing, launch_group, at_damage, pair_group
):
    from test_carry_arrival import START, launch
    from test_carry_clock import game, one

    lane, native = game()
    other = launch(START + offset, 8, "202-4")
    # The competitor can be invisible or sent after our original wire tick.
    other.update(wire_launch_tick=START + offset, visible_to=[])
    if missing:
        other[missing] = None
    lane["attacks"].append(other)
    row = one(lane, native)
    assert row["launch_wire"] == START - 1 and row["status"] == "scored"
    assert row["competition"] == launch_group
    assert row["damage_competition"] is at_damage
    assert row["group"] == pair_group
