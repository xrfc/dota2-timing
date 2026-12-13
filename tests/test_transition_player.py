"""Synthetic pre-update observations only. No study root, actual player or saved frames."""

from copy import deepcopy
from dataclasses import asdict, replace
from itertools import pairwise

import pytest
from test_review_study_projection import bind_clock, capture, hero

from dota_items.contracts.review_study import experiment_spec
from dota_items.contracts.transition_player import PlayerSample
from dota_items.data.transition_player import compare, coverage
from dota_items.storage import digest
from dota_items.workflow.transition_player import build_timeline


def inputs(end=930, *, extra_events=()):
    header = capture()
    header["events"].extend(extra_events)
    header["parser_evidence"].update(
        post_game_tick=30 * end + 1, post_game_seconds=end, duration_s=end
    )
    bind_clock(header)
    del header["frames"]
    players, registry = [], []
    for pid, row in enumerate(header["roster"]):
        row["hero"] = f"npc_dota_hero_synthetic_{pid}"
        row.update(slot=pid % 5, resource_index=pid + 8)
        identity = dict(hero_id=pid + 1, npc_name=row["hero"])
        registry.append(identity)
        players.append(dict(player_slot=row["player_slot"], **identity))
    return dict(
        capture=header,
        manifest=dict(
            schema="review-study-preparation/1",
            match_id=100,
            patch="7.42a",
            build=6999,
            partition="development",
            protocol_sha256=digest(experiment_spec()),
            identity_check=dict(
                scope="hero_identity_only", mechanics_admitted=False, players=players
            ),
            compat_manifest_sha256=header["compat_manifest_sha256"],
        ),
        hero_registry=dict(
            schema="draft-hero-capability-registry/1", target_patch="7.42a", heroes=registry
        ),
        player_slot=0,
    )


@pytest.fixture(scope="module")
def template():
    return inputs()


def actor(t, pid=0, serial=1):
    row = hero(pid, t)
    name, index = f"npc_dota_hero_synthetic_{pid}", row["entity_index"]
    return {
        **row,
        "hero": name,
        "entity_name": name,
        "slot": pid % 5,
        "resource_index": pid + 8,
        "raw_hero_id": 999,
        "class_name": "CDOTA_Unit_Hero_Synthetic",
        "entity_serial": serial,
        "observer_evidence": dict(
            entity_index=index, entity_serial=serial, selected_handle=(serial << 14) | index
        ),
    }


def frames(stop=900, pid=0):
    for t in range(stop):
        yield dict(
            t=t,
            tick=t * 30 + 1,
            net_tick=t * 30 + 2985,
            status="observed",
            heroes=[actor(t, pid)] if t >= 600 else None,
        )
    pytest.fail("The adapter read beyond the requested prefix")


def test_entire_window_without_an_economic_role_or_even_a_lane(template):
    rows = list_frame_prefix(900)
    for t, status in ((602, 1), (603, 2), (609, None)):
        rows[t]["heroes"][0]["life_state"] = status
    rows[604].update(status="missing_entity_manager", heroes=[])
    rows[605]["heroes"] = []
    rows[606]["heroes"][0]["visibility"] = {}
    rows[607]["heroes"][0].update(visibility={"radiant": "hidden"}, x=object(), counters=object())
    rows[608]["heroes"][0].pop("observer_evidence")
    rows[610]["heroes"][0]["health"] = 0
    rows[611]["heroes"][0]["x"] = None
    for t in range(614, 900):
        rows[t]["heroes"] = [actor(t, serial=2)]
    samples = build_timeline(**template, frames=rows)
    assert [s.second for s in samples] == list(range(600, 900))
    assert len({s.player for s in samples}) == 1
    assert (samples[0].tick, samples[0].net_tick) == (18001, 20985)
    assert (samples[0].position, samples[0].health, samples[0].mana) == ((0, -4000), 500, 100)
    assert samples[0].player.hero_id == 1
    assert (samples[2].status, samples[3].status) == ("dying", "dead")
    assert samples[11].position is None and samples[11].last_hits == 100
    assert all(s.position is s.last_hits is s.mana is s.health is None for s in samples[2:11])
    assert all(s.entity is None for s in samples[4:9])
    assert coverage(samples) == {
        "seconds": 300,
        "statuses": dict(
            located=290,
            dying=1,
            dead=1,
            missing_entity_manager=1,
            missing_player=1,
            visibility_unknown=1,
            hidden=1,
            entity_unknown=1,
            life_unknown=1,
            health_unconfirmed=1,
            position_unknown=1,
        ),
        "adjacent_pairs": dict(continuous=287, gap=11, entity_changed=1),
        "longest_located_run_samples": 286,
    }
    assert asdict(compare(samples[13], samples[14])) == dict(
        status="entity_changed", displacement=None, last_hit_delta=None
    )
    assert compare(samples[11], samples[12]).status == "gap"


def list_frame_prefix(stop):
    stream = frames(stop)
    return [next(stream) for _ in range(stop)]


@pytest.mark.parametrize("pid,slot", [(0, 0), (4, 4), (5, 128), (9, 132)])
def test_both_sides_and_a_reused_parser_buffer(template, pid, slot):
    def reuse():
        frame, row = {}, {}
        for original in frames(603, pid):
            frame.update(original)
            if frame["t"] >= 600:
                row.update(original["heroes"][0])
                delta = frame["t"] - 600
                row.update(
                    x=16384 + 1000 * delta, y=16584 - 20 * delta, counters={"last_hits": 5 + delta}
                )
                if delta == 2:
                    row.update(mana=None, counters={})
                frame["heroes"] = [row]
            yield frame

    a, b, c = build_timeline(
        **{**template, "player_slot": slot}, frames=reuse(), stop_exclusive=603
    )
    assert (a.player.player_slot, a.player.observer_team) == (slot, 2 if pid < 5 else 3)
    assert a.position == (0, 200) and b.last_hits == 6 and c.mana is c.last_hits is None
    assert asdict(compare(a, b)) == dict(
        status="continuous", displacement=(1000, -20), last_hit_delta=1
    )
    assert compare(b, c).last_hit_delta is None
    assert compare(a, replace(b, entity=(123, 1))).status == "entity_changed"


def test_no_future_selection_or_hidden_or_other_hero_state(template):
    expected = build_timeline(**template, frames=frames(601), stop_exclusive=601)
    changed = deepcopy(template)
    changed["capture"]["events"] = object()
    rows = list_frame_prefix(900)
    enemy = actor(600, 5)
    enemy.update(x=float("nan"), y=object(), health=-1, counters=False)
    rows[600]["heroes"].insert(0, enemy)
    ally = actor(600, 1)
    ally.update(visibility={"radiant": "hidden"}, x=16384 + 50)
    rows[600]["heroes"].append(ally)
    rows[600].update(events=object(), units=object())
    rows[600]["heroes"][1].update(raw_hero_id=False, abilities=object(), items=object())
    rows[601]["heroes"][0].update(life_state=2)
    assert build_timeline(**changed, frames=rows)[:1] == expected
    ally.update(visibility={"radiant": "unknown"}, x=16384 + 750)
    rows[601]["heroes"] = None
    assert build_timeline(**changed, frames=rows, stop_exclusive=601) == expected
    rows[600]["heroes"].reverse()
    assert build_timeline(**changed, frames=rows[:601], stop_exclusive=601) == expected


def test_postgame_callbacks_do_not_supply_locations_or_disqualify_earlier_seconds(template):
    shortened = build_timeline(**inputs(end=602), frames=frames(602))
    assert shortened[:2] == build_timeline(**template, frames=frames(602), stop_exclusive=602)
    assert all(s.status == "missing_frame" and s.tick is s.net_tick is None for s in shortened[2:])
    assert coverage(shortened)["longest_located_run_samples"] == 2
    assert coverage(shortened)["adjacent_pairs"] == {"continuous": 1, "gap": 298}


@pytest.mark.parametrize(
    "field,value",
    [
        ("team", 3),
        ("resource_index", 0),
        ("slot", 1),
        ("slot", False),
        ("player_slot", False),
        ("hero", "npc_dota_hero_synthetic_1"),
        ("entity_name", "npc_dota_hero_other"),
        ("class_name", "CDOTA_BaseNPC_Creep_Lane"),
        ("entity_index", 101),
        ("entity_serial", True),
        ("observer_evidence", dict(selected_handle=99, entity_index=100, entity_serial=1)),
        ("observer_evidence", dict(selected_handle=0xFFFFFF)),
        ("observer_evidence", dict(entity_serial=2)),
        ("life_state", False),
        ("life_state", 0.0),
        ("life_state", 4),
        ("visibility", None),
        ("visibility", {"radiant": "maybe"}),
        ("x", float("inf")),
        ("y", True),
        ("health", False),
        ("mana", float("nan")),
        ("counters", dict(last_hits=True)),
        ("counters", dict(last_hits=-1)),
        ("counters", None),
    ],
)
def test_contradictions_do_not_pass_as_unknown_or_a_valid_sample(template, field, value):
    rows = list_frame_prefix(601)
    rows[600]["heroes"][0][field] = value
    with pytest.raises(ValueError):
        build_timeline(**template, frames=rows, stop_exclusive=601)


@pytest.mark.parametrize(
    "change",
    [
        lambda frame: frame.update(heroes=None),
        lambda frame: frame.update(status="not_observed"),
        lambda frame: frame["heroes"].append(actor(600)),
        lambda frame: frame["heroes"].append({**actor(600, 1), "entity_index": 100}),
        lambda frame: frame["heroes"].append({**actor(600, 1), "player_slot": 0}),
        lambda frame: frame.update(t=599),
        lambda frame: frame.update(tick=18002),
        lambda frame: frame.update(net_tick=20985.0),
        lambda frame: frame["heroes"][0]["counters"].update(last_hits=200),
    ],
)
def test_no_partial_return_on_corrupt_or_misaligned_stream(template, change):
    rows = list_frame_prefix(602)
    change(rows[600])
    with pytest.raises(ValueError):
        build_timeline(**template, frames=rows, stop_exclusive=602)


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.update(player_slot=True),
        lambda d: d.update(player_slot=5),
        lambda d: d["manifest"].update(match_id=101),
        lambda d: d["manifest"].update(partition="evaluation"),
        lambda d: d["manifest"].update(partition="pilot"),
        lambda d: d["manifest"].update(protocol_sha256="f" * 64),
        lambda d: d["manifest"].update(compat_manifest_sha256="f" * 64),
        lambda d: d["manifest"].update(patch="7.42"),
        lambda d: d["manifest"].update(build=6993),
        lambda d: d["manifest"]["identity_check"].update(mechanics_admitted=0),
        lambda d: d["capture"].update(schema="review-study-capture/2"),
        lambda d: d["capture"].update(game_build=7011),
        lambda d: d["capture"].update(frame_count=900),
        lambda d: d["capture"]["roster"][0].update(team=2.0),
        lambda d: d["capture"]["roster"][1].update(player_slot=0),
        lambda d: d["capture"]["roster"][1].update(resource_index=8),
        lambda d: d["capture"]["roster"][1].update(slot=2),
        lambda d: d["capture"]["clock"]["tick_starts"][0].__setitem__(1, 30),
        lambda d: d["capture"]["second_pass_decoder_evidence"].update(server_info_sha256="e" * 64),
        lambda d: d["hero_registry"].update(target_patch="7.42"),
        lambda d: d["hero_registry"]["heroes"][1].update(hero_id=1),
        lambda d: d["manifest"]["identity_check"]["players"][0].update(
            npc_name="npc_dota_hero_other"
        ),
    ],
)
def test_source_and_identity_conflicts_fail_before_reading_any_frame(template, change):
    data = deepcopy(template)
    change(data)
    with pytest.raises(ValueError):
        build_timeline(**data, frames=frames(0))


def test_partial_window_requires_explicit_cutoff_and_complete_registered_prefix(template):
    for stop in (True, 600, 601.0, 901):
        with pytest.raises(ValueError, match="prefix"):
            build_timeline(**template, frames=frames(0), stop_exclusive=stop)
    rows = list_frame_prefix(601)
    with pytest.raises(ValueError):
        build_timeline(**template, frames=rows, stop_exclusive=602)
    partial = build_timeline(**template, frames=rows, stop_exclusive=601)
    with pytest.raises(ValueError, match="complete"):
        coverage(partial)


def test_public_sample_and_pair_boundaries(template):
    first, second = build_timeline(**template, frames=frames(602), stop_exclusive=602)
    player = first.player
    for invalid in (
        dict(match_id=False),
        dict(hero_id=True),
        dict(observer_team=3),
        dict(build=7011),
        dict(patch="7.42"),
        dict(source_identity="invalid"),
    ):
        with pytest.raises(ValueError):
            replace(player, **invalid)
    for invalid in (
        dict(second=599),
        dict(second=900),
        dict(tick=False),
        dict(status="hidden"),
        dict(status="position_unknown"),
        dict(entity=(1, True)),
        dict(health=0),
        dict(position=(0, float("nan"))),
    ):
        with pytest.raises(ValueError):
            replace(first, **invalid)
    with pytest.raises(ValueError):
        PlayerSample(player, 600, 1, None, "missing_frame")
    for invalid in (
        dict(second=603),
        dict(tick=first.tick),
        dict(net_tick=first.net_tick - 1),
        dict(last_hits=1),
        dict(player=replace(player, match_id=101)),
        dict(player=replace(player, source_identity="b" * 64)),
    ):
        with pytest.raises(ValueError):
            compare(first, replace(second, **invalid))


def test_counter_is_checked_across_missing_values_without_assigning_a_delta(template):
    rows = list_frame_prefix(603)
    rows[601]["heroes"][0]["counters"] = {}
    rows[602]["heroes"][0]["counters"] = {"last_hits": 103}
    left, gap, right = build_timeline(**template, frames=rows, stop_exclusive=603)
    assert compare(left, gap).last_hit_delta is compare(gap, right).last_hit_delta is None
    rows[602]["heroes"][0]["counters"] = {"last_hits": 99}
    with pytest.raises(ValueError, match="Decreasing"):
        build_timeline(**template, frames=rows, stop_exclusive=603)


def test_hidden_and_swapped_entities_cannot_bridge_across_a_missing_second(template):
    rows = list_frame_prefix(604)
    rows[601]["heroes"][0].update(visibility={"radiant": "hidden"})
    rows[602]["heroes"] = [actor(602, serial=2)]
    rows[603]["heroes"] = [actor(603, serial=2)]
    expected = build_timeline(**template, frames=rows, stop_exclusive=604)
    rows[601]["heroes"][0].update(x=object(), life_state=2, entity_index=False, counters=False)
    assert build_timeline(**template, frames=rows, stop_exclusive=604) == expected
    assert [compare(a, b).status for a, b in pairwise(expected)] == [
        "gap",
        "gap",
        "continuous",
    ]


def test_end_before_transition_has_no_phantom_samples():
    result = build_timeline(**inputs(end=599), frames=frames(599))
    assert coverage(result) == {
        "seconds": 300,
        "statuses": {"missing_frame": 300},
        "adjacent_pairs": {"gap": 299},
        "longest_located_run_samples": 0,
    }


def test_same_second_post_observation_events_cannot_change_the_bound_player_or_observation(
    template,
):
    expected = build_timeline(**template, frames=frames(601), stop_exclusive=601)
    for order in (("GOLD", "DEATH"), ("DEATH", "GOLD")):
        data = inputs(extra_events=[dict(t=600, tick=18002, log_type=name) for name in order])
        assert data["capture"]["second_pass"] != template["capture"]["second_pass"]
        assert build_timeline(**data, frames=frames(601), stop_exclusive=601) == expected
