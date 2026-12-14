from copy import deepcopy

import pytest
from test_carry_arrival import ACTOR, DEATH, START, TARGET, TICK_OFFSET, evidence, launch

from dota_items.data import carry_arrival, carry_contact

IMPACT = START + 9


def data(*, surviving=True):
    lane = evidence()
    lane.update(
        schema="carry-lane-evidence/1",
        binding={"match_id": 41, "archive_sha256": "synthetic", "split": "development"},
    )
    raw = IMPACT if surviving else DEATH
    if surviving:
        for packet in lane["packets"][raw:DEATH]:
            packet["units"][TARGET]["hp"] = 20
    amount, remaining = (20, 20) if surviving else (40, 0)
    tick = TICK_OFFSET + raw
    native = {
        "schema": "carry-native-contact/1",
        "identity": lane["identity"].copy(),
        "interval_s": lane["interval_s"],
        "start_s": lane["start_s"],
        "archive_sha256": lane["binding"]["archive_sha256"],
        "extractor_sha256": "synthetic-reader",
        "events": [
            {
                "kind": "overhead",
                "event_id": 1,
                "tick": tick,
                "raw": raw,
                "alert_type": 18,
                "amount": amount,
                "target_id": TARGET,
                "controller_hero_id": ACTOR,
                "target_name": "lane_creep",
                "controller_hero_name": "luna",
            },
            {
                "kind": "combat_damage",
                "event_id": 2,
                "tick": tick + 20,
                "raw": raw + 20,
                "wire_s": raw / 30,
                "wire_raw_s": (raw + 100) / 30,
                "source_name": "luna",
                "target_name": "lane_creep",
                "damage_source_name": "luna",
                "amount": amount,
                "health": remaining,
                "attacker_is_hero": True,
                "attacker_is_illusion": False,
                "damage_type": 1,
                "damage_category": 1,
                "has_inflictor": False,
                "spell_generated_attack": None,
            },
        ],
    }
    return lane, native


def shot(lane, native):
    return carry_contact.observe(lane, native)["shots"][0]


def frozen(bias=0.1):
    return {"schema": "carry-arrival-calibration/1", "train_ids": [4, 5], "bias_s": bias}


def test_surviving_damage_proxy_is_separate_from_death_and_true_contact():
    lane, native = data()
    seen = shot(lane, native)
    endpoints = seen["endpoints"]
    damage = endpoints["damage_proxy"]
    assert damage["status"] == "paired" and damage["witness_id"] == 1 and damage["combat_id"] == 2
    assert damage["observed_s"] == pytest.approx((IMPACT - START) / 30)
    assert damage["lower_s"] == pytest.approx((IMPACT - START - 1) / 30)
    assert damage["tick"] == IMPACT + TICK_OFFSET and damage["hp_after"] == 20
    assert endpoints["credited_death"]["status"] == "first_hp_change_survived"
    assert endpoints["explicit_hit"]["observed_s"] is None
    lane["attacks"][0].update(speed=100, distance=600)
    assert shot(lane, native)["endpoints"] == endpoints


def test_death_compatibility_native_damage_optional_and_replay_effects_not_hits():
    lane, native = data(surviving=False)
    old = carry_arrival.observe(lane)["shots"][0]
    death = shot(lane, native)["endpoints"]["credited_death"]
    assert death["status"] == old["status"] == "paired"
    assert (death["tick"], death["observed_s"]) == (old["death_tick"], old["observed_s"])
    native["events"] = [
        {"kind": "blood_impact", "event_id": 3, "target_id": TARGET, "tick": death["tick"]}
    ]
    lane["attacks"].append(
        {"kind": "projectile_end", "launch_id": 7, "tick": death["tick"], "handle": 107}
    )
    endpoints = shot(lane, native)["endpoints"]
    assert endpoints["credited_death"] == death
    assert endpoints["damage_proxy"]["observed_s"] is None
    assert endpoints["explicit_hit"]["observed_s"] is None


@pytest.mark.parametrize(
    ("side", "field", "value"),
    [
        (0, "controller_hero_id", "200-4"),
        (0, "target_id", "40-7"),
        (0, "amount", 19),
        (1, "wire_s", (IMPACT + 3) / 30),
        (1, "attacker_team", 3),
        (1, "target_team", 2),
        (1, "target_is_hero", True),
        (1, "target_is_illusion", True),
        (1, "raw", START - 1),
        (1, "tick", START + TICK_OFFSET - 1),
        (1, "attacker_is_hero", None),
        (1, "attacker_is_illusion", None),
        (1, "has_inflictor", True),
        (1, "spell_generated_attack", True),
        (1, "damage_type", 2),
        (1, "damage_category", 0),
        (1, "health", 19),
        (1, "damage_source_name", "illusion"),
        (1, "amount", 19),
    ],
)
def test_mismatched_damage_witness_is_unknown(side, field, value):
    lane, native = data()
    native["events"][side][field] = value
    assert shot(lane, native)["endpoints"]["damage_proxy"]["observed_s"] is None


def test_controller_alert_needs_unique_combat_record_and_vice_versa():
    lane, native = data()
    copy = dict(native["events"][1], event_id=20)
    native["events"].append(copy)
    assert (
        shot(lane, native)["endpoints"]["damage_proxy"]["status"] == "multiple_clock_matched_logs"
    )
    native["events"][-1] = dict(native["events"][0], event_id=21, target_id="other-creep-serial")
    assert (
        shot(lane, native)["endpoints"]["damage_proxy"]["status"]
        == "combat_log_shared_between_witnesses"
    )
    del native["events"][-1]
    e = native["events"][0]
    e.update(
        kind="entity_hurt", source_name=e["controller_hero_name"], source_id=e["controller_hero_id"]
    )
    assert shot(lane, native)["endpoints"]["damage_proxy"]["witness_kind"] == "entity_hurt"


@pytest.mark.parametrize(
    "failure",
    [
        "second_launch",
        "unknown_source",
        "unknown_target",
        "missing_target",
        "clock_gap",
        "same_clock",
    ],
)
def test_launch_history_and_order_cannot_be_imputed(failure):
    lane, native = data()
    if failure in {"second_launch", "unknown_source", "unknown_target"}:
        event = launch(START + 1, 8)
        if failure == "unknown_source":
            event["source_id"] = None
        if failure == "unknown_target":
            event.update(target_id=None, target_class=None)
        lane["attacks"].append(event)
    elif failure == "missing_target":
        del lane["packets"][START + 1]["units"][TARGET]
    elif failure == "clock_gap":
        del lane["packets"][START - 6 : START - 2]
    else:
        lane["packets"][IMPACT - 1]["raw"] = IMPACT
    assert shot(lane, native)["endpoints"]["damage_proxy"]["observed_s"] is None


def test_held_out_scoring_counts_unknowns_and_uses_equal_game_weights():
    lane, native = data()
    first = carry_contact.observe(lane, native)
    assert first["shots"][0]["competition"] == "no_competition"
    summary = carry_contact.summarize(first, frozen(-0.1))
    first_damage = summary["groups"]["all"]["endpoints"]["damage_proxy"]
    assert (first_damage["launches"], first_damage["paired"], first_damage["scored"]) == (1, 1, 1)
    assert first_damage["metrics"]["corrected"]["mae_s"] == pytest.approx(0)
    assert "raw" not in summary["groups"]["all"]["endpoints"]["explicit_hit"]["metrics"]
    second = deepcopy(first)
    second["match_id"] = 60
    second["shots"][0]["predicted_s"] = 0.2
    second["shots"] *= 4
    second["shots"] += [dict(second["shots"][0], predicted_s=None)]
    other = carry_contact.summarize(second, frozen(-0.1))
    damage = carry_contact.macro({41: summary, 60: other})["groups"]["all"]["endpoints"][
        "damage_proxy"
    ]
    assert (damage["paired"], damage["scored"], damage["scored_matches"]) == (6, 5, 2)
    assert damage["metrics"]["corrected"]["mae_s"] == pytest.approx(0.1)
    assert damage["corrected_mae_wins_over_raw"] == 1
    assert damage["p90_gain_s"] == pytest.approx(0)
    with pytest.raises(ValueError, match="held-out"):
        carry_contact.summarize(first, {**frozen(), "train_ids": [41]})
    with pytest.raises(ValueError, match="identity"):
        carry_contact.macro({42: summary})


def test_competing_prior_source_and_unresolved_coverage():
    lane, native = data()
    lane["attacks"].append(launch(START - 1, 9, source="61-8"))
    observed = shot(lane, native)
    assert observed["competition"] == "competition"
    assert observed["endpoints"]["damage_proxy"]["competing_launches_in_lookback"] == 1
    lane["attacks"][1]["source_id"] = None
    assert shot(lane, native)["competition"] == "unknown_competition"


def test_original_bindings_preserved_and_new_validation_requires_explicit_registration():
    lane, native = data()
    native["archive_sha256"] = "unrelated"
    with pytest.raises(ValueError, match="identity"):
        carry_contact.observe(lane, native)
    native["archive_sha256"] = lane["binding"]["archive_sha256"]
    native["events"][0]["event_id"] = 2
    with pytest.raises(ValueError, match="event IDs"):
        carry_contact.observe(lane, native)
    native["events"][0]["event_id"] = 1
    lane["binding"].update(split="validation", protocol_sha256="new", frozen_model_sha256="lock")
    unchanged = deepcopy(lane["binding"])
    with pytest.raises(ValueError, match="validation"):
        carry_contact.observe(lane, native)
    answer = carry_contact.observe(lane, native, validation_protocol="new")
    assert answer["binding"] == lane["binding"] == unchanged
    lane["binding"]["protocol_sha256"] = carry_arrival.VALIDATION_PROTOCOL
    with pytest.raises(ValueError, match="validation"):
        carry_contact.observe(lane, native, validation_protocol=carry_arrival.VALIDATION_PROTOCOL)


@pytest.mark.parametrize("kind", ["projectile_reuse", "projectile_end", "projectile_dodge"])
def test_explicit_retirement_and_dodge_are_not_positive_damage_evidence(kind):
    lane, native = data()
    lane["attacks"].append(
        {"kind": kind, "launch_id": 7, "target_id": TARGET, "tick": START + TICK_OFFSET + 3}
    )
    assert (
        shot(lane, native)["endpoints"]["damage_proxy"]["status"]
        == "projectile_retired_or_target_dodged"
    )


@pytest.mark.parametrize("amount, paired", [(20.0, True), (20.1, False), (19.99, False)])
def test_hurt_amount_supports_only_lossless_conversion(amount, paired):
    lane, native = data()
    native["events"][0].update(
        kind="entity_hurt", source_name="luna", source_id=ACTOR, amount=amount
    )
    result = shot(lane, native)["endpoints"]["damage_proxy"]
    assert (result["status"] == "paired") == paired


def test_hurt_spell_is_not_an_ordinary_attack():
    lane, native = data()
    native["events"][0].update(
        kind="entity_hurt", source_name="luna", source_id=ACTOR, fields={"entindex_inflictor": 11}
    )
    assert shot(lane, native)["endpoints"]["damage_proxy"]["status"] == "hurt_event_has_inflictor"


@pytest.mark.parametrize(
    ("kind", "changes"),
    [
        ("overhead", {"projectile_handle": 0}),
        ("combat_damage", {"attack_record_id": 741}),
        ("entity_hurt", {"fields": {"attack_record": 123}}),
        ("entity_hurt", {"fields": {"projectile_handle": 654}}),
        ("projectile_hit_confirmed", {}),
    ],
)
def test_unreviewed_native_identity_cannot_be_silently_scored_as_missing(kind, changes):
    lane, native = data()
    native["events"].append({"kind": kind, "event_id": 17, **changes})
    with pytest.raises(ValueError, match="requires a contact adapter"):
        carry_contact.observe(lane, native)


@pytest.mark.parametrize(
    ("surviving", "amount", "extra_hp", "detail"),
    [
        (False, 42, 0, "death_overkill"),
        (False, 35, 0, "death_alert_below_hp_drop"),
        (True, 19, 0, "alive_delta_diff_1"),
        (True, 18, 0, "alive_delta_diff_gt_1"),
        (True, 18, 20, "alive_no_hp_change"),
        (True, 18, 22, "alive_hp_increased"),
        (True, None, 0, "missing_or_nonpositive_amount"),
    ],
)
def test_conflicting_amount_details_deduplicate_native_witnesses(
    surviving, amount, extra_hp, detail
):
    lane, native = data(surviving=surviving)
    native["events"][0]["amount"] = amount
    lane["packets"][IMPACT]["units"][TARGET]["hp"] += extra_hp
    lane["attacks"].append(launch(START + 1, 8))
    observed = carry_contact.observe(lane, native)
    assert len(observed["shots"]) == 2
    assert all(
        s["endpoints"]["damage_proxy"]["status"] == "target_hp_delta_disagrees"
        for s in observed["shots"]
    )
    assert all(s["proxy_candidates"][0]["detail"] == detail for s in observed["shots"])
    assert observed["delta_mismatches"] == {detail: 1}
    scored = carry_contact.summarize(observed, frozen())
    other = dict(scored, match_id=81)
    assert carry_contact.macro({41: scored, 81: other})["delta_mismatches"] == {detail: 2}
