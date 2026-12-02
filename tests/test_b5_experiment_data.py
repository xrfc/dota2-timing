"""New task semantics retain population while separating labels and historical features."""

from copy import deepcopy

import pytest

from dota_items.contracts.b5_experiment import TASK_NAMES, CaseKey, fold_for
from dota_items.data.awareness_split import is_holdout
from dota_items.data.b5_experiment import build_examples, death_windows


@pytest.fixture
def inputs():
    # Shape and field meanings match the published source, route and income rows.
    key = CaseKey(9080976703, "npc_dota_hero_phantom_assassin", 1156)
    identity = dict(match=key.match, hero=key.hero, t=key.t, fold=fold_for(key.match))
    source = dict(
        **identity,
        action="farm",
        static=[1156, 796, 1, 0.99, 55.48, 2, 0],
        sequence=[
            [0, None, 5487, 3, 17678, 23946, 1787.12],
            [0, None, 5676, 3, 16741, 23860, 1714.61],
            [0, None, 5489, 3, 15728, 22779, 795.93],
        ],
        death=None,
        gold=None,
        xp=None,
        early_death=True,
        behavior_eligible=False,
        outcome_eligible=False,
    )
    route = dict(
        **identity,
        previous="farm",
        action="stay_lane",
        reason="stayed_near_front",
        available={"own_position": True, "own_speed": True},
        state_reaches_20s=True,
        state_reaches_30s=True,
    )
    income = dict(
        **identity,
        action="stay_lane",
        windows={
            "20": {
                "status": "complete",
                "creep": {"counter": 203, "event": 203, "difference": 0},
                "neutral": {"counter": 158, "event": 158, "difference": 0},
            },
            "30": {
                "status": "complete",
                "creep": {"counter": 412, "event": 412, "difference": 0},
                "neutral": {"counter": 166, "event": 162, "difference": 4},
            },
        },
    )
    risk = death_windows(key, key.t + 100, [], {s: 0 for s in range(key.t, key.t + 31)})
    return [[source], [route], [income], [risk]]


def case(inputs):
    row = inputs[0][0]
    return CaseKey(row["match"], row["hero"], row["t"])


def test_projects_real_row_shapes_and_preserves_zero_income(inputs):
    inputs[2][0]["windows"]["30"]["creep"] = {"counter": 0, "event": 0, "difference": 0}
    examples, coverage = build_examples(*inputs)
    assert tuple(examples) == TASK_NAMES
    assert all(len(rows) == 1 for rows in examples.values())
    assert examples["behavior_route"][0].target == 0
    assert examples["income_creep_30"][0].target == 0
    assert examples["income_neutral_30"][0].target == 166  # Counter, not the event sum.
    assert examples["risk_death_30"][0].target == 0
    assert examples["income_creep_30"][0].action == "stay_lane"
    assert examples["risk_death_30"][0].action is None
    assert coverage["opportunities"] == coverage["matches"] == 1
    assert all(item["eligible"] == 1 for item in coverage["tasks"].values())


def test_unknown_route_and_early_death_remain_in_unconditional_risk(inputs):
    key = case(inputs)
    inputs[1][0]["action"] = inputs[2][0]["action"] = "unknown"
    states = {s: int(s >= key.t + 4) for s in range(key.t, key.t + 31)}
    inputs[3] = [death_windows(key, key.t + 100, [key.t + 3], states)]
    examples, coverage = build_examples(*inputs)
    assert examples["behavior_route"][0].target is None
    for name in TASK_NAMES:
        if name.startswith("income_"):
            assert examples[name][0].target is None
            assert coverage["tasks"][name]["missing_reasons"] == {"unknown_action": 1}
    assert examples["risk_death_20"][0].target == examples["risk_death_30"][0].target == 1
    assert coverage["actions"] == {"unknown": 1}


def test_one_missing_income_counter_does_not_mask_other_targets(inputs):
    window = inputs[2][0]["windows"]["30"]
    window["status"] = "missing_counter"
    window["creep"] = {"counter": None, "event": 10, "difference": None}
    examples, coverage = build_examples(*inputs)
    assert examples["income_creep_30"][0].target is None
    assert examples["income_neutral_30"][0].target == 166
    assert examples["income_creep_20"][0].target == 203
    assert examples["risk_death_30"][0].target == 0
    assert coverage["tasks"]["income_creep_30"]["missing_reasons"] == {"missing_counter": 1}


def test_future_outcomes_and_old_eligibility_never_change_features(inputs):
    before, _ = build_examples(*inputs)
    altered = deepcopy(inputs)
    altered[0][0].update(death=1, gold=999, xp=999, early_death=False, outcome_eligible=True)
    for window in altered[2][0]["windows"].values():
        for kind in ("creep", "neutral"):
            window[kind] = {"counter": 999, "event": 999, "difference": 0}
    key = case(altered)
    altered[3] = [
        death_windows(
            key,
            key.t + 100,
            [key.t + 8],
            {s: int(s >= key.t + 9) for s in range(key.t, key.t + 31)},
        )
    ]
    after, _ = build_examples(*altered)
    for name in TASK_NAMES:
        a, b = before[name][0], after[name][0]
        assert (a.key, a.fold, a.static, a.sequence, a.action) == (
            b.key,
            b.fold,
            b.static,
            b.sequence,
            b.action,
        )
    assert before["behavior_route"] == after["behavior_route"]
    assert before["risk_death_30"][0].target != after["risk_death_30"][0].target


@pytest.mark.parametrize("index", range(4))
def test_duplicate_identity_rejected_in_every_input(inputs, index):
    inputs[index].append(deepcopy(inputs[index][0]))
    with pytest.raises(ValueError, match="duplicate opportunity"):
        build_examples(*inputs)


@pytest.mark.parametrize("index", range(4))
def test_missing_and_foreign_identity_rejected_in_every_input(inputs, index):
    missing = deepcopy(inputs)
    missing[index] = []
    with pytest.raises(ValueError, match="population|empty"):
        build_examples(*missing)
    inputs[index][0]["hero"] = "npc_dota_hero_slark"
    with pytest.raises(ValueError, match="population mismatch"):
        build_examples(*inputs)


@pytest.mark.parametrize("index", range(4))
def test_wrong_fold_or_holdout_rejected_in_every_input(inputs, index):
    changed = deepcopy(inputs)
    changed[index][0]["fold"] = (changed[index][0]["fold"] + 1) % 5
    with pytest.raises(ValueError, match="wrong development fold"):
        build_examples(*changed)
    reserved = next(mid for mid in range(1, 100) if is_holdout(mid))
    inputs[index][0].update(match=reserved, fold=fold_for(reserved))
    with pytest.raises(ValueError, match="reserved holdout"):
        build_examples(*inputs)


def test_income_route_disagreement_rejected(inputs):
    inputs[2][0]["action"] = "move_to_jungle"
    with pytest.raises(ValueError, match="action differs"):
        build_examples(*inputs)


@pytest.mark.parametrize("change", ["nan", "boolean", "short_frame", "wrong_time"])
def test_malformed_features_rejected(inputs, change):
    source = inputs[0][0]
    if change == "nan":
        source["sequence"][1][2] = float("nan")
    elif change == "boolean":
        source["static"][3] = True
    elif change == "short_frame":
        source["sequence"][0].pop()
    else:
        source["static"][0] += 1
    with pytest.raises(ValueError, match="features|frame|time"):
        build_examples(*inputs)


def test_risk_truncation_and_missing_state_are_not_survival(inputs):
    key = case(inputs)
    states = {s: 0 for s in range(key.t, key.t + 31)}
    risk = death_windows(key, key.t + 25, [], states)
    assert risk["windows"]["20"]["target"] == 0
    assert risk["windows"]["30"]["target"] is None
    assert risk["windows"]["30"]["reason"] == "truncated"
    del states[key.t + 4]
    risk = death_windows(key, key.t + 100, [], states)
    assert all(w["reason"] == "missing_life_state" for w in risk["windows"].values())
    assert all(w["target"] is None for w in risk["windows"].values())


def test_risk_never_invents_death_events_from_non_alive_state(inputs):
    key = case(inputs)
    states = {s: int(s >= key.t + 4) for s in range(key.t, key.t + 31)}
    risk = death_windows(key, key.t + 100, [], states)
    assert all(w["reason"] == "event_state_conflict" for w in risk["windows"].values())
    states[key.t] = 2
    risk = death_windows(key, key.t + 100, [], states)
    assert all(w["reason"] == "not_alive_at_decision" for w in risk["windows"].values())


def test_risk_event_and_first_tick_state_boundaries_remain_explicit(inputs):
    key = case(inputs)
    states = {s: int(s >= key.t + 21) for s in range(key.t, key.t + 32)}
    risk = death_windows(key, key.t + 100, [key.t + 20], states)
    assert risk["windows"]["20"]["target"] is None
    assert risk["windows"]["20"]["reason"] == "event_state_conflict"
    assert risk["windows"]["30"]["target"] == 1
    # An event at the decision second is excluded by (t,t+n], not silently moved.
    states = {s: int(s > key.t) for s in range(key.t, key.t + 31)}
    risk = death_windows(key, key.t + 100, [key.t], states)
    assert all(w["reason"] == "event_state_conflict" for w in risk["windows"].values())


def test_incomplete_income_and_unknown_route_retain_window_status_counts(inputs):
    inputs[1][0]["action"] = inputs[2][0]["action"] = "unknown"
    inputs[2][0]["windows"]["30"] = {
        "status": "truncated",
        "creep": {"counter": None, "event": None, "difference": None},
        "neutral": {"counter": None, "event": None, "difference": None},
    }
    _, coverage = build_examples(*inputs)
    assert coverage["income_window_statuses"]["30"] == {"truncated": 1}
    assert coverage["tasks"]["income_creep_30"]["missing_reasons"] == {"unknown_action": 1}


@pytest.mark.parametrize("part", ["income", "risk"])
def test_internally_inconsistent_targets_are_rejected(inputs, part):
    if part == "income":
        inputs[2][0]["windows"]["30"]["neutral"]["difference"] = 0
    else:
        inputs[3][0]["windows"]["30"]["target"] = 1
    with pytest.raises(ValueError, match="difference mismatch|target contradicts"):
        build_examples(*inputs)
