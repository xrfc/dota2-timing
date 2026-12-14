"""Only public #89/#90 margins enter these reconstruction tests."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from dota_items.data.lane_forecast_bounds import audit


@pytest.fixture
def protocol():
    path = Path(__file__).parents[1] / "configs/replay/lane-forecast-001.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_same_denominators_and_separate_posthoc_baselines(protocol):
    frozen = deepcopy(protocol)
    result = audit(protocol)
    assert frozen == protocol
    assert json.loads(json.dumps(result, allow_nan=False)) == result
    tasks = result["tasks"]
    expected = {
        "meeting": (2268, 971, 1, 1),
        "access": (2128, 1632, -345, -345),
        "farm": (471, 319, 25, 25),
        "pressure": (439, 238, 49, -12),
        "partner_alive": (491, 412, -22, -22),
        "self_alive": (491, 441, -25, -25),
        "separation": (290, 82, 36, -162),
    }
    assert set(tasks) == set(expected)
    for key, (n, correct, first, second) in expected.items():
        task = tasks[key]
        assert task["scored"] == n
        assert task["rule_accuracy"] == correct / n
        assert task["unknown"] + n == (2727 if key in ("meeting", "access") else 491)
        for comparison, net in (("original", first), ("posthoc", second)):
            pair = task[comparison]
            assert pair["accuracy"] == (correct - net) / n
            assert pair["net"] == net and pair["gain"] == net / n
            assert all(x - y == net for x, y in zip(pair["fixes"], pair["breaks"], strict=True))


def test_every_feasible_meeting_split_has_same_net(protocol):
    meeting = audit(protocol)["tasks"]["meeting"]
    assert meeting["original"] == meeting["posthoc"]
    pair = meeting["original"]
    assert pair["fixes"] == [309, 726] and pair["breaks"] == [308, 725]
    # Enumerate possible numbers of hold-on-hold and retreat-on-retreat calls.
    # Pull and push are both advance predictions, so 42 + 251 hits are forced.
    feasible = {
        (42 + 251 + r, 42 + 266 + 662 - h)
        for h in range(663)
        for r in range(434)
        if 42 + 251 + h + r == 971
    }
    assert feasible == {(i, i - 1) for i in range(309, 727)}


@pytest.mark.parametrize(
    "key", ["access", "farm", "pressure", "partner_alive", "self_alive", "separation"]
)
def test_binary_confusion_extrema_are_attainable(protocol, key):
    task = audit(protocol)["tasks"][key]
    yes = task["posthoc"]["correct"]
    no = task["scored"] - yes
    assert task["posthoc"]["constant"] == "yes"
    feasible = [
        {"tp": tp, "tn": tn, "fp": no - tn, "fn": yes - tp}
        for tp in range(yes + 1)
        for tn in range(no + 1)
        if tp + tn == task["rule_correct"]
    ]
    cells = task["confusion"]
    for name in ("tp", "tn", "fp", "fn"):
        values = [f[name] for f in feasible]
        assert cells[name] == [min(values), max(values)]
    assert task["posthoc"]["fixes"] == cells["tn"]
    assert task["posthoc"]["breaks"] == cells["fn"]
    if key in ("pressure", "separation"):
        assert task["original"]["constant"] == "no"
        assert task["original"]["fixes"] == cells["tp"]
        assert task["original"]["breaks"] == cells["fp"]


def test_unknown_sensitivity_does_not_change_original_access_mask(protocol):
    result = audit(protocol)
    wave = result["wave"]
    assert wave["meeting_unknown"] == 459 and wave["access_only_unknown"] == 140
    assert wave["access_unknown"] == 599
    assert wave["sensitivity"]["scored_meeting"] == {
        "n": 2268,
        "unknown": 140,
        "yes_rate": [1977 / 2268, 2117 / 2268],
        "net": [-485, -205],
    }
    assert wave["sensitivity"]["selected"] == {
        "n": 2727,
        "unknown": 599,
        "yes_rate": [1977 / 2727, 2576 / 2727],
        "net": [-944, 254],
    }
    access = result["tasks"]["access"]
    assert access["scored"] == 2128
    assert access["confusion"] == {
        "tp": [1481, 1632],
        "tn": [0, 151],
        "fp": [0, 151],
        "fn": [345, 496],
    }


@pytest.mark.parametrize(
    "change",
    [
        "wrong_schema",
        "columns",
        "task",
        "table",
        "forced",
        "capacity",
        "class",
        "type",
        "negative",
        "screen",
        "access",
        "matches",
        "denominator",
        "subset",
    ],
)
def test_reject_inconsistent_aggregates(protocol, change):
    wave, rows = protocol["wave"], protocol["totals"]
    if change == "wrong_schema":
        protocol["schema"] = "other"
    elif change == "columns":
        protocol["totals_columns"].reverse()
    elif change == "task":
        del rows["access"]
    elif change == "table":
        wave["action_by_observed"]["pull"][3] -= 1
    elif change == "forced":
        rows["meeting"][2] = 292
    elif change == "capacity":
        rows["meeting"][2] = 293 + 662 + 433 + 1
    elif change == "class":
        rows["separation"][-1] = 46
    elif change == "type":
        rows["access"][1] = True
    elif change == "negative":
        rows["pressure"][2] = -1
    elif change == "screen":
        wave["no_actor"] += 1
    elif change == "access":
        wave.update(access_yes=1978, access_no=150)
    elif change == "matches":
        rows["farm"][1] += 1
    elif change == "denominator":
        rows["partner_alive"][0] += 1
    else:
        wave.update(access_unknown=458, access_no=292)
        rows["access"][0] = 2269
    with pytest.raises(ValueError):
        audit(protocol)
