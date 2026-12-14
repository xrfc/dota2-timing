"""Research cases keep hidden state/future outcomes out of decision features."""

from copy import deepcopy

import pytest

from dota_items.contracts.review_study import CaseKey as Key
from dota_items.contracts.review_study import Example, task_spec, validate_example
from dota_items.data import review_study_projection as projection
from dota_items.sources.review_study_clock import pass_receipt, seal_clock
from dota_items.sources.review_study_decoder import STRATEGY


def decoder_receipt():
    return {
        "strategy": STRATEGY,
        "schema_game_build": 6999,
        "send_tables_sha256": "c" * 64,
        "server_info_sha256": "d" * 64,
    }


def hero(pid, t):
    team = 2 if pid < 5 else 3
    own_lane = pid % 5 < 2
    point = (0, -4000 if team == 2 else 4000) if own_lane else (0, 0)
    return dict(
        hero=f"hero_{pid}",
        player_slot=pid if pid < 5 else pid + 123,
        team=team,
        x=16384 + point[0],
        y=16384 + point[1],
        entity_index=100 + pid,
        entity_serial=1,
        life_state=0,
        health=500,
        max_health=1000,
        mana=100,
        counters=dict(creep=t * 10, neutral=t * 2, last_hits=100 if pid % 5 == 0 else 10),
        visibility=dict(
            radiant="visible" if team == 2 else "hidden", dire="visible" if team == 3 else "hidden"
        ),
    )


def capture():
    frames = []
    for t in range(931):
        units = [
            dict(
                class_name="CDOTA_BaseNPC_Creep_Lane",
                team=team,
                x=16484 if team == 2 else 16584,
                y=12384,
                entity_index=200 + team,
                entity_serial=1,
                life_state=0,
                visibility=dict(radiant="visible", dire="visible"),
                health=100,
            )
            for team in (2, 3)
        ]
        frames.append(
            dict(
                t=t,
                tick=t * 30 + 1,
                net_tick=t * 30 + 2985,
                heroes=[hero(pid, t) for pid in range(10)],
                units=units,
                camps=[],
            )
        )
    return dict(
        schema="review-study-capture/3",
        match_id=100,
        coordinates=projection.COORDINATES,
        game_build=6999,
        decoder_evidence=decoder_receipt(),
        second_pass_decoder_evidence=decoder_receipt(),
        compat_manifest_sha256="b" * 64,
        event_time_basis="reception_tick",
        sampling="first_tick_start_before_entity_updates",
        omniscient=True,
        parser_evidence=dict(
            match_id=100,
            game_build=6999,
            game_start_tick=1,
            post_game_tick=27901,
            post_game_seconds=930,
            duration_s=930,
            parse_error=None,
            truncated_at_tick=None,
        ),
        frames=frames,
        frame_count=len(frames),
        last_observed_second=frames[-1]["t"],
        roster=[
            {key: row[key] for key in ("hero", "team", "player_slot")}
            for row in frames[0]["heroes"]
        ],
        events=[
            dict(
                log_type="GOLD",
                target_name=f"hero_{pid}",
                gold_reason=reason,
                value=100,
                t=10,
                tick=301,
            )
            for pid in range(10)
            for reason in (13, 14)
        ],
    )


def bind_clock(source):
    """Authenticate generated synthetic events; tests of tampering bypass this factory."""
    ticks = sorted(
        {row["tick"] for row in source["frames"]}
        | {row["tick"] for row in source["events"]}
        | {
            source["parser_evidence"]["game_start_tick"],
            source["parser_evidence"]["post_game_tick"],
        }
    )
    starts = [[tick, tick + 2984] for tick in ticks]
    ends = [[tick, net, [False, 0, 0, 100.0]] for tick, net in starts]
    headers = []
    for event in source["events"]:
        event.setdefault("wire_game_time_s", None)
        event.setdefault("wire_timestamp_s", None)
        event["native_minus_wire_seconds"] = (
            None if event["wire_game_time_s"] is None else event["t"] - event["wire_game_time_s"]
        )
        headers.append(
            [event["log_type"], event["tick"], event["wire_game_time_s"], event["wire_timestamp_s"]]
        )
    source["clock"] = seal_clock(
        starts,
        ends,
        source["parser_evidence"],
        headers,
        replay_sha256="c" * 64,
        compat_manifest_sha256="b" * 64,
    )
    source["second_pass"] = pass_receipt(source["clock"])
    return source


def project_bound(source, **kwargs):
    return projection.project_capture(
        source, patch="7.42a", build=6999, source_sha256="a" * 64, duration=930, **kwargs
    )


def project(source, **kwargs):
    return project_bound(bind_clock(source), **kwargs)


def test_keyed_cases_use_classified_increments_and_observer_features():
    result = project(capture())
    assert result["coverage"]["position_one"] == 2
    assert len(result["cases"]) == 1
    case = result["cases"][0]
    assert case["key"] == dict(match=100, hero="hero_0", t=900)
    assert case["action"] == "stay_lane"
    assert case["static"] == [900, 100, 1, 0.5, 100, None, 0]
    assert case["sequence"][2] == [0, None, 0, 5, 0, -4000, 100]
    assert case["labels"] == dict(
        behavior_route=0,
        income_creep_30=300,
        income_neutral_30=60,
        income_creep_20=200,
        income_neutral_20=40,
        risk_death_30=0,
        risk_death_20=0,
    )
    for name, target in case["labels"].items():
        example = Example(
            Key(**case["key"]),
            case["fold"],
            tuple(case["static"]),
            tuple(map(tuple, case["sequence"])),
            target,
            case["action"],
        )
        validate_example(example, task_spec(name))
    assert result["training_allowed"] is False
    assert case["evidence"]["history"][-1]["visible_enemies"] == []


def test_hidden_enemy_canary_and_future_outcomes_do_not_change_features():
    original = capture()
    changed = deepcopy(original)
    for frame in changed["frames"][890:]:
        for row in frame["heroes"][5:]:
            row.update(x=999999, y=-999999, health=999999, mana=999999)
    for frame in changed["frames"][901:]:
        frame["heroes"][0]["counters"]["creep"] += 10000
    before, after = project(original)["cases"][0], project(changed)["cases"][0]
    for field in ("key", "fold", "static", "sequence", "evidence"):
        assert before[field] == after[field]
    assert before["labels"]["income_creep_30"] != after["labels"]["income_creep_30"]


def test_later_same_second_event_does_not_veto_opportunity_or_add_recent_damage():
    source = capture()
    source["events"] = [
        dict(
            t=900,
            tick=27002,
            log_type="DEATH",
            attacker_name="hero_0",
            attacker_is_illusion=False,
            target_name="npc_dota_creep_badguys_melee",
        ),
        dict(
            t=900,
            tick=27002,
            log_type="DAMAGE",
            target_name="hero_0",
            target_is_illusion=False,
            attacker_is_hero=True,
            attacker_team=3,
        ),
    ]
    case = project(source)["cases"][0]
    assert case["key"]["t"] == 900
    assert case["static"][-1] == 0


def test_unknown_action_keeps_unconditional_risk_and_actual_income_observation():
    source = capture()
    source["frames"][901]["heroes"][0]["x"] += 1000
    case = project(source)["cases"][0]
    assert case["action"] == "unknown"
    assert case["labels"]["behavior_route"] is None
    assert case["labels"]["income_creep_30"] is None
    assert case["observed"]["income"]["30"]["creep"]["counter"] == 300
    assert case["labels"]["risk_death_30"] == 0
    assert "jump_before_commitment" in case["missing_reasons"].values()


def test_missing_one_income_category_never_invalidates_other_or_becomes_zero():
    source = capture()
    source["frames"][930]["heroes"][0]["counters"]["creep"] = None
    case = project(source)["cases"][0]
    assert case["labels"]["income_creep_30"] is None
    assert case["labels"]["income_neutral_30"] == 60
    assert case["labels"]["income_creep_20"] == 200


def test_visibility_unknown_is_not_hidden_and_hidden_creep_is_not_opportunity():
    source = capture()
    source["frames"][900]["heroes"][5]["visibility"]["radiant"] = "unknown"
    case = project(source)["cases"][0]
    assert case["sequence"][-1][0] is None
    assert case["sequence"][-1][3] is None
    for frame in source["frames"]:
        frame["units"][1]["visibility"]["radiant"] = "hidden"
    assert project(source)["cases"] == []


def test_death_target_requires_complete_agreeing_state_and_event_evidence():
    source = capture()
    source["events"] = [
        dict(
            t=910,
            tick=27302,
            log_type="DEATH",
            target_name="hero_0",
            target_is_illusion=False,
            target_is_illusion_present=True,
            target_is_hero=True,
            target_is_hero_present=True,
        )
    ]
    assert project(source)["cases"][0]["labels"]["risk_death_30"] is None
    for frame in source["frames"][911:]:
        frame["heroes"][0]["life_state"] = 2
    case = project(source)["cases"][0]
    assert case["labels"]["risk_death_30"] == 1
    assert case["labels"]["risk_death_20"] == 1


def test_death_within_window_is_counted_even_if_alive_at_end():
    source = capture()
    source["events"] = [
        dict(
            t=910,
            tick=27302,
            log_type="DEATH",
            target_name="hero_0",
            target_is_illusion=False,
            target_is_illusion_present=True,
            target_is_hero=True,
            target_is_hero_present=True,
        )
    ]
    for frame in source["frames"][911:913]:
        frame["heroes"][0]["life_state"] = 2
    case = project(source)["cases"][0]
    assert case["labels"]["risk_death_30"] == 1
    assert case["labels"]["risk_death_20"] == 1


@pytest.mark.parametrize(
    "events, dead, duration, gap, expected",
    [
        ((), (), 30, None, (0, 0)),
        ((21,), (22,), 30, None, (0, 1)),
        ((30,), (), 30, None, (0, "event_state_conflict")),
        ((), (), 29, None, (0, "truncated")),
        ((8, 24), (9, 25), 30, None, (1, 1)),
        ((8, 24), (9,), 30, None, (1, "event_state_conflict")),
        ((8,), (9,), 20, None, (1, "truncated")),
        ((20,), (21,), 30, None, ("event_state_conflict", 1)),
        ((8, 20), (9, 21), 30, None, ("event_state_conflict", 1)),
        ((19,), (21,), 30, None, ("event_state_conflict", "event_state_conflict")),
        ((), (20,), 30, None, ("event_state_conflict", "event_state_conflict")),
        ((20,), (), 20, None, ("event_state_conflict", "truncated")),
        ((), (), 19, None, ("truncated", "truncated")),
        ((), (), 30, 7, ("missing_life_state", "missing_life_state")),
        ((), (), 30, 21, (0, "missing_life_state")),
    ],
)
def test_nested_death_windows(events, dead, duration, gap, expected):
    # Offsets from one decision. All other sampled seconds are alive, including after revival.
    frames = {}
    for s in range(duration + 1):
        if s != gap:
            hero = {"health": 0, "life_state": 2} if s in dead else {"health": 1, "life_state": 0}
            frames[900 + s] = {"heroes_by_name": {"hero": hero}}
    log = [
        dict(
            t=900 + s,
            log_type="DEATH",
            target_name="hero",
            target_is_illusion=False,
            target_is_illusion_present=True,
            target_is_hero=True,
            target_is_hero_present=True,
        )
        for s in events
    ]
    results = [projection._death(frames, log, "hero", 900, h, 900 + duration) for h in (20, 30)]
    assert tuple(row["reason"] or row["target"] for row in results) == expected


def test_role_uncertainty_and_external_patch_binding_are_explicit():
    source = capture()
    for frame in source["frames"]:
        frame["heroes"][0]["counters"]["last_hits"] = 20
    result = project(source)
    assert result["cases"] == []
    assert result["coverage"]["position_unknown_reasons"]["hero_0"] == "last_hit_gap_below_25"
    with pytest.raises(ValueError, match="patch/build"):
        project(capture(), map_context=dict(patch="7.41f", build=6999, source_sha256="a" * 64))


def test_committed_jungle_route_survives_later_missing_positions():
    path = [(0, 0), (200, 0), (400, 0), (600, 0), None, None, None]
    assert projection.movement(path, (-300, 0), [(1100, 0)]) == (
        "move_to_jungle",
        "committed_departure",
    )
    assert projection.movement(path, (-300, 0), [])[0] == "unknown"


def test_duplicate_and_clock_changes_are_rejected():
    source = capture()
    source["frames"][900]["heroes"].append(source["frames"][900]["heroes"][0])
    with pytest.raises(ValueError, match="duplicate"):
        project(source)
    source = bind_clock(capture())
    source["frames"][900]["tick"] = source["frames"][899]["tick"]
    with pytest.raises(ValueError, match="strictly increase"):
        project_bound(source)


def test_observed_build_and_complete_end_cannot_be_overridden_by_caller():
    source = capture()
    source["parser_evidence"]["game_build"] = 6989
    with pytest.raises(ValueError, match="Observed parser"):
        project(source)
    source = capture()
    source["parser_evidence"]["post_game_seconds"] = 900
    with pytest.raises(ValueError, match="Observed parser"):
        project(source)


def test_alive_bit_with_zero_health_is_unknown_not_a_reliable_survivor():
    source = capture()
    source["frames"][910]["heroes"][0]["health"] = 0
    case = project(source)["cases"][0]
    assert case["labels"]["risk_death_30"] is None
    assert case["missing_reasons"]["risk_death_30"] == "missing_life_state"


def test_missing_gold_stream_masks_income_but_retains_counter_observations_and_cases():
    source = capture()
    source["events"] = []
    case = project(source)["cases"][0]
    assert case["labels"]["income_creep_30"] is None
    assert case["missing_reasons"]["income_creep_30"] == "missing_recipient_gold_stream"
    assert case["observed"]["income"]["30"]["creep"]["counter"] == 300
    assert case["observed"]["income"]["30"]["creep"]["event"] is None
    assert case["labels"]["risk_death_30"] == 0


@pytest.mark.parametrize("target", ["npc_dota_creep_goodguys_melee", "npc_dota_creep_neutral"])
def test_denies_and_neutral_kills_do_not_suppress_lane_opportunities(target):
    source = capture()
    source["events"].append(
        dict(
            t=899,
            tick=26999,
            log_type="DEATH",
            attacker_name="hero_0",
            attacker_is_illusion=False,
            attacker_is_illusion_present=True,
            target_name=target,
        )
    )
    assert project(source)["cases"][0]["key"]["t"] == 900
    source["events"][-1]["target_name"] = "npc_dota_creep_badguys_melee"
    assert project(source)["cases"][0]["key"]["t"] > 900


def test_absent_identity_flags_cannot_create_known_death_or_damage_labels():
    source = capture()
    source["events"].append(
        dict(
            t=899,
            tick=26999,
            log_type="DAMAGE",
            target_name="hero_0",
            target_is_illusion=False,
            attacker_is_hero=True,
            attacker_team=3,
        )
    )
    source["events"].append(
        dict(
            t=910,
            tick=27302,
            log_type="DEATH",
            target_name="hero_0",
            target_is_illusion=False,
            target_is_hero=True,
        )
    )
    case = project(source)["cases"][0]
    assert case["static"][-1] is None
    assert case["missing_reasons"]["risk_death_30"] == "ambiguous_death_identity"


def test_gold_invalid_recipient_or_amount_masks_only_affected_category():
    source = capture()
    source["events"][0]["value"] = -1
    case = project(source)["cases"][0]
    assert case["missing_reasons"]["income_creep_30"] == "invalid_gold_amount"
    assert case["labels"]["income_neutral_30"] == 60
    source["events"][0].update(value=100, target_name="unregistered_recipient")
    assert project(source)["cases"][0]["missing_reasons"]["income_creep_30"] == (
        "unknown_gold_recipient"
    )


def test_roster_matches_exact_slots_and_names_without_using_raw_hero_id():
    registry = dict(
        schema="draft-hero-capability-registry/1",
        target_patch="7.42a",
        patch_verified=False,
        heroes=[dict(hero_id=i + 1, npc_name=f"npc_dota_hero_test_{i}") for i in range(10)],
    )
    slots = [*range(5), *range(128, 133)]
    metadata = [dict(player_slot=slot, hero_id=i + 1) for i, slot in enumerate(slots)]
    roster = [
        dict(
            player_slot=slot,
            hero=f"npc_dota_hero_test_{i}",
            team=2 if slot < 5 else 3,
            raw_hero_id=2 * (i + 1),
        )
        for i, slot in enumerate(slots)
    ]
    receipt = projection.validate_hero_roster(roster, metadata, registry)
    assert receipt["mechanics_admitted"] is False
    assert receipt["players"][0] == dict(player_slot=0, hero_id=1, npc_name="npc_dota_hero_test_0")
    roster[0]["hero"], roster[1]["hero"] = roster[1]["hero"], roster[0]["hero"]
    with pytest.raises(ValueError, match="disagrees"):
        projection.validate_hero_roster(roster, metadata, registry)


@pytest.mark.parametrize("field", ["x", "life_state", "health"])
def test_visible_enemy_missing_state_does_not_become_known_absence(field):
    source = capture()
    enemy = source["frames"][900]["heroes"][5]
    enemy["visibility"]["radiant"] = "visible"
    enemy[field] = None
    case = project(source)["cases"][0]
    assert case["sequence"][-1][0] is None
    assert case["sequence"][-1][1] is None
    # Visibility itself is observed even when its position/life is unavailable.
    assert case["sequence"][-1][3] == 4
    assert case["evidence"]["history"][-1]["visible_enemies"] == []


def test_missing_allied_position_cannot_overstate_nearest_support_distance():
    source = capture()
    source["frames"][900]["heroes"][1]["x"] = None
    case = project(source)["cases"][0]
    assert case["sequence"][-1][2] is None


def test_capture_channel_count_and_roster_cannot_be_silently_misjoined():
    source = capture()
    source["frame_count"] += 1
    with pytest.raises(ValueError, match="frame count"):
        project(source)
    source = capture()
    source["last_observed_second"] -= 1
    with pytest.raises(ValueError, match="final second"):
        project(source)
    source = capture()
    source["roster"][0]["hero"] = "other_hero"
    with pytest.raises(ValueError, match="roster disagrees"):
        project(source)


@pytest.mark.parametrize("old_schema", ["review-study-capture/1", "review-study-capture/2"])
def test_old_capture_schema_cannot_be_reprojected_as_native_clock_evidence(old_schema):
    source = bind_clock(capture())
    source["schema"] = old_schema
    with pytest.raises(ValueError, match="capture identity"):
        project_bound(source)
    source["schema"] = "review-study-capture/3"
    del source["clock"]
    with pytest.raises(ValueError, match="clock strategy"):
        project_bound(source)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda source: source.pop("decoder_evidence"),
        lambda source: source["decoder_evidence"].update(schema_game_build=0),
        lambda source: source["second_pass_decoder_evidence"].update(send_tables_sha256="e" * 64),
    ],
)
def test_terminal_build_cannot_replace_matching_schema_decoder_evidence(mutation):
    source = bind_clock(capture())
    mutation(source)
    with pytest.raises(ValueError, match="[Dd]ecoder|schema"):
        project_bound(source)


def test_frame_and_event_clocks_must_match_the_retained_callback_inventory():
    source = bind_clock(capture())
    source["frames"][900]["tick"] += 1
    source["frames"][900]["net_tick"] += 1
    with pytest.raises(ValueError, match="first native tick-start"):
        project_bound(source)
    source = bind_clock(capture())
    source["events"][0]["t"] += 1
    with pytest.raises(ValueError, match="native reception clock"):
        project_bound(source)
    source = bind_clock(capture())
    source["events"].pop()
    with pytest.raises(ValueError, match="clock-pass callbacks"):
        project_bound(source)


def test_second_pass_and_compatibility_cannot_claim_another_native_clock():
    source = bind_clock(capture())
    source["second_pass"]["map_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="matching complete"):
        project_bound(source)
    source = bind_clock(capture())
    source["compat_manifest_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="matching complete"):
        project_bound(source)
