"""Check aggregate-only retreat diagnostics against small, fully paired populations."""

import json
from collections import defaultdict
from itertools import combinations, permutations, product
from pathlib import Path

import pytest

from dota_items.modeling.awareness import wave_retreat_bounds as bounds


@pytest.fixture
def summary():
    path = Path(__file__).resolve().parents[1] / "docs/acceptance/wave-state-ablation-001.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_published_retreat_counts_and_bounds(summary):
    result = bounds.diagnose(summary)
    assert json.loads(json.dumps(result, allow_nan=False)) == result
    overall = result["overall"]
    assert (overall["candidates"], overall["excluded"], overall["selected"]) == (1080, 513, 567)
    assert (overall["scored"], overall["unknown"], overall["true_retreat"]) == (455, 112, 124)
    assert overall["comparisons"]["A3_vs_A0"]["both_correct"] == [32, 44]
    assert overall["comparisons"]["A3_vs_A0"]["net_missed"] == 4
    radiant, dire = (result["sides"][name] for name in ("radiant", "dire"))
    assert radiant["models"]["simple"]["recall"] == 34 / 65
    assert radiant["models"]["A0"]["recall"] == 27 / 65
    assert radiant["models"]["A3"]["recall"] == 16 / 65
    assert radiant["comparisons"]["A3_vs_A0"] == {
        "net_missed": 11,
        "both_correct": [8, 16],
        "both_wrong": [30, 38],
        "broken": [11, 19],
        "fixed": [0, 8],
        "correct_to_hold": [10, 19],
        "hold_to_correct": [0, 8],
        "both_hold": [27, 36],
    }
    assert dire["comparisons"]["A3_vs_A0"]["net_missed"] == -7
    assert dire["comparisons"]["A3_vs_A0"]["fixed"] == [7, 11]
    ahead = radiant["bands"]["ahead"]
    assert ahead["unknown"] == 37
    assert ahead["models"]["A0"]["missed"] == [33, 38]
    assert ahead["models"]["A3"]["missed"] == [44, 49]
    assert ahead["comparisons"]["A3_vs_A0"]["net_missed"] == [6, 16]
    assert ahead["comparisons"]["A0_vs_simple"]["net_missed"] == [2, 12]
    assert dire["bands"]["ahead"]["comparisons"]["A3_vs_A0"]["net_missed"] == [-11, 2]
    assert overall["bands"]["behind"]["comparisons"]["A3_vs_A0"]["net_missed"] == [0, 0]


def _observed(events):
    broken = sum(x == 2 and y != 2 for x, y in events)
    fixed = sum(x != 2 and y == 2 for x, y in events)
    return {
        "net_missed": broken - fixed,
        "both_correct": events.count((2, 2)),
        "both_wrong": sum(x != 2 and y != 2 for x, y in events),
        "broken": broken,
        "fixed": fixed,
        "correct_to_hold": events.count((2, 0)),
        "hold_to_correct": events.count((0, 2)),
        "both_hold": events.count((0, 0)),
    }


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ([(0, 1), (0, 1), (0, 1, 2, 2)], [(0, 2), (1, 2), (0, 0, 1, 2)]),
        ([(0,), (), (0, 0, 1, 2)], [(1,), (), (0, 1, 2, 2)]),
        ([(), (), (0, 0, 2, 2)], [(), (), (0, 0, 2, 2)]),
        ([(1,), (2,), ()], [(2,), (0,), ()]),
    ],
)
def test_exact_extrema_for_all_pairings_and_position_assignments(before, after):
    # Within each true class, permute the candidate predictions against a
    # fixed reference. Group by the only published all-class pairing statistic.
    samples = defaultdict(list)
    n = len(before[2])
    for order in product(*(set(permutations(row)) for row in after)):
        rows = [list(zip(x, y, strict=True)) for x, y in zip(before, order, strict=True)]
        joint = sum(row.count((i, i)) for i, row in enumerate(rows))
        for m in range(n + 1):
            for band in combinations(rows[2], m):
                samples[joint, m].append(_observed(band))
    a, b = (sum(row.count(i) for i, row in enumerate(r)) for r in (before, after))
    matrices = [[[row.count(i) for i in range(3)] for row in r] for r in (before, after)]
    for (joint, m), sample in samples.items():
        paired = {
            "both_correct": joint,
            "both_wrong": sum(map(len, before)) - a - b + joint,
            "broken": a - joint,
            "fixed": b - joint,
        }
        pair = bounds._transitions(*matrices, paired)
        got = bounds._band_transitions(pair, n, m)
        assert got == {
            key: [min(s[key] for s in sample), max(s[key] for s in sample)] for key in sample[0]
        }


def test_reject_infeasible_joint_count_even_when_binary_totals_reconcile():
    base = [[1, 0, 0], [0, 0, 1], [0, 0, 0]]
    candidate = [[0, 1, 0], [0, 1, 0], [0, 0, 0]]
    paired = dict(both_correct=1, both_wrong=1, broken=0, fixed=0)
    with pytest.raises(ValueError, match="Impossible paired overlap"):
        bounds._transitions(base, candidate, paired)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("development_only",), 1),
        (("diagnostics", "classes"), ["push", "hold", "retreat"]),
        (("diagnostics", "sides", "radiant", "bands", "near", "actual"), [27, 30, 5]),
        (("diagnostics", "sides", "dire", "unknown"), 56),
        (("arms", "A3", "overall", "confusion", 2), [69, 4, 51]),
        (("arms", "A0", "dire", "vs_simple", "paired", "fixed"), 43),
        (("arms", "A3", "radiant", "confusion", 2), [48, True, 16]),
        (("arms", "A3", "overall", "vs_A0", "paired", "both_correct"), 229),
    ],
)
def test_inconsistent_public_inputs_rejected(summary, path, value):
    dest = summary
    for key in path[:-1]:
        dest = dest[key]
    dest[path[-1]] = value
    with pytest.raises(ValueError):
        bounds.diagnose(summary)
