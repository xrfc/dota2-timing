import pytest

from dota_items.data.carry_outcomes import outcomes

TARGET = "42-7"
ACTOR = "1-17"
SLOT = (2, 1)


def packets(times, dead_at=None):
    rows = []
    for i, t in enumerate(times):
        unit = {"hp": 30, "life": 0, "maximum": 120, "team": 3}
        if dead_at is not None and t >= dead_at:
            unit = {"hp": 0, "life": 2}
        rows.append({"tick": 50 + 2 * i, "raw": 1000 + t, "units": {TARGET: unit}})
    return rows


def credit(p, **update):
    row = dict(
        target_id=TARGET,
        target_team=3,
        death_tick=p["tick"],
        death_raw_tick=p["raw"],
        credit_type="player",
        slot=1,
        hero_team=2,
        hero_id=ACTOR,
        kind="last_hit",
        reason="entity_alert_and_player_counter",
        status="confirmed",
    )
    return {(TARGET, p["tick"]): {**row, **update}}


def run(rows, credits=None):
    return outcomes(rows, 0, TARGET, ACTOR, credits or {}, actor_team_slot=SLOT)


def test_alive_supports_all_horizons_and_exact_hp():
    rows = packets(range(31))
    labels, reasons = run(rows)
    assert labels == dict(death=0, hp=0.25, lh9=0, lh15=0, lh30=0)
    assert reasons["hp"] == "exact_horizon_hp"


def test_death_after_nine_before_fifteen_and_replaced_main_hero_same_player_credit():
    rows = packets(range(0, 32, 2), 12)
    labels, r = run(rows, credit(rows[6], hero_id="1-19"))
    assert labels == dict(death=1, hp=0, lh9=0, lh15=1, lh30=1)
    assert r["lh15"] == "actor_slot_credit"


@pytest.mark.parametrize(
    "extra,expected",
    [
        (dict(hero_id="8-3", hero_team=3, slot=1, kind="deny"), 0),
        (dict(hero_id="8-3", hero_team=2, slot=4), 0),
        (dict(hero_id=None, hero_team=None, slot=None, kind=None, credit_type="tower"), 0),
        (dict(status="conflict", reason="mismatch"), None),
        (dict(hero_team=3), None),
        (dict(slot=4), None),
        (dict(death_raw_tick=5001), None),
        (dict(target_id="42-8"), None),
    ],
)
def test_death_label_is_independent_of_ownership(extra, expected):
    rows = packets(range(31), 7)
    labels, _ = run(rows, credit(rows[7], **extra))
    assert labels["death"] == 1 and labels["hp"] == 0
    assert (labels["lh9"], labels["lh15"], labels["lh30"]) == (expected,) * 3


def test_unassigned_death_is_not_a_failed_last_hit():
    rows = packets(range(31), 15)
    assert run(rows)[0] == dict(death=1, hp=0, lh9=0, lh15=None, lh30=None)


def test_death_interval_crossing_one_horizon_can_be_resolved_at_the_next():
    rows = packets(range(0, 32, 2), 16)
    labels, r = run(rows, credit(rows[8]))
    assert labels == dict(death=None, hp=None, lh9=0, lh15=None, lh30=1)
    assert r["death"] == "death_interval_crosses_horizon"


def test_bracketed_hp_requires_identical_amount_and_max_and_valid_fraction():
    rows = packets(range(0, 32, 2))
    assert run(rows)[1]["hp"] == "unchanged_bracketing_hp"
    for values in (dict(hp=29), dict(maximum=121), dict(maximum=0), dict(maximum=20)):
        rows[8]["units"][TARGET] = dict(hp=30, life=0, maximum=120, team=3) | values
        labels, r = run(rows)
        assert (
            labels["hp"] is None
            and labels["death"] == 0
            and r["hp"] == "hp_not_observed_at_horizon"
        )


@pytest.mark.parametrize(
    "fault", ["absent", "serial", "packet_gap", "raw_gap", "raw_reversal", "life"]
)
def test_temporarily_broken_sequence_does_not_turn_into_survival(fault):
    rows = packets(range(0, 32, 2))
    p = rows[6]
    if fault in ("absent", "serial"):
        old = p["units"].pop(TARGET)
        if fault == "serial":
            p["units"]["42-8"] = old
    elif fault == "packet_gap":
        p["tick"] += 3
    elif fault == "raw_gap":
        p["raw"] += 2
    elif fault == "raw_reversal":
        p["raw"] -= 4
    else:
        p["units"][TARGET]["hp"] = 0
    assert run(rows)[0] == dict(death=None, hp=None, lh9=0, lh15=None, lh30=None)


def test_pause_consumes_no_horizon_and_unordered_death_at_anchor_unknown():
    rows = packets([0, 0, 0, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23, 25, 27, 29, 30])
    assert run(rows)[0]["lh30"] == 0
    rows[1]["units"][TARGET].update(hp=0, life=2)
    labels, r = run(rows)
    assert set(labels.values()) == {None} and set(r.values()) == {"death_at_anchor_clock"}


def test_truncated_tail_and_missing_player_slot():
    rows = packets(range(14))
    assert run(rows)[0] == dict(death=None, hp=None, lh9=0, lh15=None, lh30=None)
    rows = packets(range(10), 6)
    labels, r = outcomes(rows, 0, TARGET, ACTOR, credit(rows[6], hero_id="1-18"))
    assert labels["lh9"] is None and r["lh9"] == "actor_slot_unavailable"


@pytest.mark.parametrize("state", ["death", "hp_change", "unchanged"])
def test_different_life_or_health_observations_at_the_same_paused_boundary(state):
    rows = packets([*range(16), 15, *range(16, 31)])
    if state == "death":
        rows[16]["units"][TARGET].update(life=2, hp=0)
        labels, reasons = run(rows, credit(rows[16]))
        assert labels == dict(death=None, hp=None, lh9=0, lh15=None, lh30=1)
        assert reasons["lh15"] == "ambiguous_paused_horizon"
    elif state == "hp_change":
        rows[16]["units"][TARGET]["hp"] = 29
        labels, reasons = run(rows)
        assert labels["death"] == 0 and labels["hp"] is None
        assert reasons["hp"] == "hp_changes_at_paused_horizon"
    else:
        labels, _ = run(rows)
        assert labels["hp"] == 0.25 and labels["lh15"] == 0
