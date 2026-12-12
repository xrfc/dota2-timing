"""Characterize #87/#89 evidence loss on synthetic records, without changing old labels.

The negative outcomes below describe the frozen name filters. They cannot establish
that an actual person did not deal damage or cast an ability.
"""

from types import SimpleNamespace

import pytest
from test_lane_trade_waves import ACTOR, HIDDEN, OPPONENT, PARTNER, ROSTER, damage, frame

from dota_items.data import lane_decision_assessment as rules
from dota_items.data import lane_forecast, lane_trade_waves
from dota_items.sources.review_study_capture import EVENT_FIELDS
from dota_items.workflow import lane_assessment_inputs as inputs


def _case(*events):
    # Same decision and observed counter interval for every event variant.
    snapshots = [frame(t) for t in range(39)]
    for snap in snapshots:
        for unit in snap["heroes"]:
            unit["abilities"] = []
            if unit["hero"] == ACTOR:
                unit["abilities"] = [{"name": "sample_spell", "level": 1}]
                if snap["t"] >= 35:
                    unit["counters"]["last_hits"] += 1
    [(case, reveal)] = lane_trade_waves.build_lane_trade_waves(snapshots, ROSTER, events)
    assert (case["actor"], case["opponent"], case["t"]) == (ACTOR, OPPONENT, 30)
    key = case["id"] = reveal["id"] = "1-2-30"
    frames = {
        s["t"]: {**s, "heroes": {hero["hero"]: hero for hero in s["heroes"]}} for s in snapshots
    }
    anchor = frames[30]
    context = {"id": key, "t": 30, "tick": anchor["tick"]}
    for role in ("actor", "partner", "opponent"):
        context[role + "_state"] = inputs._state(anchor, case[role], case["team"])
    context["actor_state"]["abilities"] = anchor["heroes"][ACTOR]["abilities"]
    sealed = rules.freeze_decision(case, context)
    obs = inputs._followup(case, frames, events, ROSTER)
    obs["target_state"] = reveal["target_state"]
    review = rules.grade_decision(sealed, reveal, obs)
    # These two independent projections are required to agree before #89 will grade.
    assert obs["damage_uncertain"] == reveal["damage_uncertain"]
    before = {"id": key, "case": case, "context": context, "assessment": sealed}
    after = {"id": key, "review": review, "observations": obs}
    return before, after


def _result(*events):
    before, after = _case(*events)
    obs, review = after["observations"], after["review"]
    label = lane_forecast.labels(before, after)["pressure"]
    assert label["expected"] == 0
    stats = rules.summarize_reviews([review])
    metric = next(m for m in stats["metrics"] if m["key"] == "pressure")
    return (
        (obs["damage_uncertain"], label["observed"], metric["scored"], metric["supported"]),
        obs["casts_uncertain"],
        {a["key"]: a["status"] for a in review["actions"]},
    )


def test_name_filter_can_drop_a_gap_before_damage_uncertainty_is_counted():
    hit = damage(3100)
    partial = {**hit, "target_is_illusion_present": False}
    # Uncertainty, observed damage, scored cases, supported predictions.
    assert _result(hit)[0] == (0, 1, 1, 0)
    assert _result(partial)[0] == (1, None, 0, 0)
    assert _result({**partial, "target_name": ""})[0] == (0, 0, 1, 1)
    assert _result({**partial, "attacker_name": ""})[0] == (0, 0, 1, 1)


def test_window_uncertainty_is_shared_across_the_pair_but_a_focal_hit_still_counts():
    other = damage(
        3100, attacker_name=PARTNER, target_name=HIDDEN, target_is_illusion_present=False
    )
    assert _result()[0] == (0, 0, 1, 1)
    assert _result(other)[0] == (1, None, 0, 0)
    assert _result(other, damage(3200))[0] == (1, 1, 1, 0)


def test_unresolved_caster_also_affects_the_cast_then_farm_record():
    cast = damage(3100, log_type="ABILITY", inflictor_name="sample_spell")
    partial = {**cast, "attacker_is_illusion_present": False}
    for row, gaps, status in (
        (cast, 0, "observed"),
        (partial, 1, "unknown"),
        ({**partial, "attacker_name": ""}, 0, "not_observed"),
    ):
        _, uncertain, actions = _result(row)
        assert uncertain == gaps
        assert actions["farm"] == "observed"
        assert actions["cast"] == actions["cast_then_farm"] == status


def _decode_wire(**fields):
    # The ordinary projection tests above run even when the replay extra is absent.
    shared = pytest.importorskip("gem.proto.dota_shared_enums_pb2")
    combat = pytest.importorskip("gem.combat.log")
    payload = shared.CMsgDOTACombatLogEntry(
        type=shared.DOTA_COMBATLOG_DAMAGE,
        attacker_name=1,
        attacker_team=2,
        target_team=3,
        is_attacker_hero=True,
        is_target_hero=True,
        is_attacker_illusion=False,
        is_visible_radiant=True,
        **fields,
    )
    message = type(payload).FromString(payload.SerializeToString())
    names = SimpleNamespace(items={1: (ACTOR, b""), 2: (OPPONENT, b"")})
    processor = combat.CombatLogProcessor()
    entries = []
    processor.on_combat_log_entry(entries.append)
    processor.process_s2_entry(message, names, tick=3100, game_time_s=31)
    [entry] = entries
    record = {k: getattr(entry, k, None) for k in EVENT_FIELDS}
    return message, {**record, "tick": entry.tick, "t": 31}


def test_gem_unresolved_name_has_the_same_projection_as_an_empty_index():
    _, named = _decode_wire(target_name=2, value=52)
    _, missing = _decode_wire(target_name=99, value=52)
    _, empty = _decode_wire(target_name=0, value=52)
    assert missing == empty == {**named, "target_name": ""}
    assert _result(named)[0] == (1, None, 0, 0)
    assert _result(missing)[0] == (0, 0, 1, 1)


def test_gem_wire_presence_is_lost_for_zero_damage_in_the_legacy_projection():
    absent, left = _decode_wire(target_name=2, is_target_illusion=False)
    zero, right = _decode_wire(target_name=2, is_target_illusion=False, value=0)
    assert not absent.HasField("value") and zero.HasField("value")
    assert left == right and left["value"] == 0
    assert _result(left)[0] == (0, 0, 1, 1)
