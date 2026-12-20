"""Local synthetic transition evidence. Never read a study, account or model."""

import gzip
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256

import pytest
from test_transition_player import actor, inputs, list_frame_prefix

from dota_items.contracts.transition_player import SLOTS
from dota_items.data import transition_resources as resources
from dota_items.data.review_study_artifacts import reference
from dota_items.data.transition_receipts import Receipts, count_window, group_receipts
from dota_items.storage import digest, json_bytes
from dota_items.workflow import transition_player
from dota_items.workflow import transition_resources as audit
from dota_items.workflow.transition_player import bound_players

HERO = "npc_dota_hero_synthetic_0"
CREEP = "npc_dota_creep_badguys_melee"
NEUTRAL = "npc_dota_neutral_stacked"
NEUTRAL_CLASS = "CDOTA_BaseNPC_Creep_Neutral"


def payment(second=601, *, offset=1, reason=13, **kw):
    return (
        dict(
            log_type="GOLD",
            t=second,
            tick=second * 30 + offset,
            target_name=HERO,
            value=30,
            gold_reason=reason,
        )
        | kw
    )


def damage(second=601, *, offset=1, **kw):
    return (
        dict(
            log_type="DAMAGE",
            t=second,
            tick=second * 30 + offset,
            value=10,
            attacker_name=HERO,
            attacker_team=2,
            target_team=3,
            target_name=CREEP,
            attacker_is_hero=True,
            attacker_is_illusion=False,
            target_is_hero=False,
            target_is_illusion=False,
            attacker_is_hero_present=True,
            attacker_is_illusion_present=True,
            target_is_illusion_present=True,
            target_is_hero_present=True,
            visible_radiant=True,
            visible_dire=False,
            inflictor_name="",
        )
        | kw
    )


def creep(**kw):
    return (
        dict(
            class_name="CDOTA_BaseNPC_Creep_Lane",
            entity_index=501,
            entity_serial=1,
            unit_name=CREEP,
            team=3,
            x=16384 + 650,
            y=12384,
            health=1,
            life_state=0,
            visibility={"radiant": "visible", "dire": "hidden"},
        )
        | kw
    )


def full(second):
    return dict(
        t=second,
        tick=30 * second + 1,
        net_tick=30 * second + 2985,
        status="observed",
        heroes=[actor(second, i) for i in range(10)],
        units=[],
        camps=[],
    )


def sources(*events):
    src = inputs(extra_events=events)
    del src["player_slot"]
    return src


@pytest.fixture(scope="module")
def players():
    return bound_players(**sources(), slots=SLOTS)


def test_full_anonymous_clock_grid_and_no_cross_boundary(monkeypatch):
    src = sources(
        damage(599),
        payment(599),
        damage(601),
        payment(601, offset=2),
        damage(899),
        payment(899),
        damage(900),
        payment(900),
    )
    frames = list_frame_prefix(900)
    for second in range(600, 900):
        frame = full(second)
        if second in (601, 899):
            frame["units"] = [creep(), creep(entity_index=502)]
        frame["heroes"][0]["counters"]["creep"] = 30 if second >= 602 else 0
        frames[second] = frame

    def generate():
        yield from frames
        pytest.fail("Consumed a 15:00 observation")

    projected = set()

    def watch_views(*args):
        for observations in resources.observe_resources(*args):
            assert len(observations) == 300
            projected.add(observations[0].actor.player.player_slot)
            yield observations

    def only_after_views(*args):
        assert projected == SLOTS
        return group_receipts(*args)

    monkeypatch.setattr(audit, "observe_resources", watch_views)
    monkeypatch.setattr(audit, "group_receipts", only_after_views)
    grid, totals, sides, minutes, packets = audit.measure(**src, frames=generate())
    assert packets["creep_damage"]["qualified"] == packets["creep_gold"]["positive"] == 2
    assert totals["camp"]["seconds"] == 3000
    assert grid["radiant"]["statuses"]["located"] == 1500
    assert totals["creep_contact"]["tail_payment"] == 1
    assert totals["creep_1s"]["windows"] == 2990
    for key in ("creep_1s", "creep_near_6s", "creep_appeared_6s"):
        for part in (totals, sides["radiant"], minutes["10"]):
            assert part[key]["joint"] == part[key]["multiple_candidates"] == 1
            assert part[key]["damage_first"] == part[key]["name_overlap"] == 1
    assert totals["creep_near_6s"]["truncated"] == 2
    assert b"npc_dota" not in json_bytes(totals)
    assert totals["creep_1s"]["slots_with_joint"] == totals["creep_1s"]["matches_with_joint"] == 1


def test_changed_event_clock_rejected_before_projection():
    src = sources(payment())
    src["capture"]["events"][-1]["t"] += 1
    with pytest.raises(ValueError, match="clock"):
        audit.measure(**src, frames=())


def test_projection_ignores_hidden_state_and_other_players_income(players):
    def view(row):
        frame = full(600)
        frame["units"] = [row, creep(entity_index=999, visibility={"radiant": "hidden"}, x=None)]
        return next(resources.observe_resources(players, [frame]))[0]

    visible = view(creep())
    assert visible.near["creep"] == (CREEP,)
    assert view(creep(x=16384 + 651)).near["creep"] == ()
    private = creep(visibility={"radiant": "hidden", "dire": "hidden"}, x=object(), health=False)
    assert view(private) == view(dict(private, x=16384, health=100))
    assert view(creep(team=2)).near["creep"] == ()
    assert view(creep(life_state=1)).near["creep"] == ()
    assert view(creep(unit_name=None)).near["creep"] == (None,)
    assert view(creep(team=4, class_name=NEUTRAL_CLASS, unit_name=NEUTRAL)).near["neutral"] == (
        NEUTRAL,
    )
    with pytest.raises(ValueError):
        view(creep(entity_serial=False))


@pytest.mark.parametrize(
    ("patch", "reason"),
    [
        ({"visible_radiant": False}, "hidden"),
        ({"visible_radiant": None}, "visibility_unknown"),
        ({"value": 0}, "amount_not_positive_or_unknown"),
        ({"attacker_team": 3}, "attacker_team_unconfirmed"),
        ({"target_team": 4}, "target_team_unconfirmed"),
        ({"attacker_is_illusion": True}, "attacker_is_illusion_conflict"),
        ({"target_is_illusion_present": False}, "target_is_illusion_unknown"),
        ({"attacker_is_hero_present": False}, "attacker_is_hero_unknown"),
        ({"target_is_hero": True}, "target_is_hero_conflict"),
    ],
)
def test_weaker_damage_cannot_satisfy_strict_joint(players, patch, reason):
    boxes, events = group_receipts([damage(**patch)], players, 30000)
    assert events["creep_damage"][reason] == 1
    assert not boxes[0, "creep", 601].damage


@pytest.mark.parametrize(
    ("event", "slot", "kind", "source"),
    [
        (damage(inflictor_name="spell"), 0, "creep", "named"),
        (damage(inflictor_name=None), 0, "creep", "unknown"),
        (damage(target_name="npc_dota_badguys_siege"), 0, "creep", "empty"),
        (
            damage(
                attacker_name="npc_dota_hero_synthetic_5",
                attacker_team=3,
                target_team=2,
                visible_radiant=False,
                visible_dire=True,
                target_name="npc_dota_creep_goodguys_ranged",
            ),
            128,
            "creep",
            "empty",
        ),
        (damage(target_team=4, target_name=NEUTRAL), 0, "neutral", "empty"),
    ],
)
def test_visible_receipt_binds_observer_and_tier(players, event, slot, kind, source):
    boxes, events = group_receipts([event], players, 30000)
    assert events[kind + "_damage"]["qualified"] == 1
    assert boxes[slot, kind, 601].damage == [(event["tick"], event["target_name"], source)]


def test_gold_is_scoped_by_receiver_class_and_clock(players):
    boxes, events = group_receipts(
        [
            payment(value=0),
            payment(value=False),
            payment(target_name="unknown", reason=14),
            payment(602, reason=14),
            payment(603, reason=14),
            damage(603),
        ],
        players,
        30 * 603 + 1,
    )
    assert events["creep_gold"] == {"rows": 2, "invalid_amount": 1, "zero": 1}
    assert boxes[0, "creep", 601].invalid_gold and not boxes[1, "creep", 601].invalid_gold
    assert all(boxes[slot, "neutral", 601].invalid_gold for slot in SLOTS)
    assert boxes[0, "neutral", 602].payments == [(30 * 602 + 1, 30)]
    assert not boxes[0, "neutral", 602].invalid_gold
    assert all(t < 603 for _, _, t in boxes)


@pytest.fixture(scope="module")
def samples(players):
    return next(resources.observe_resources(players, [full(t) for t in range(600, 607)]))[:7]


@pytest.mark.parametrize(
    ("values", "money", "status"),
    [
        ([0, 0], 0, "zero_no_positive_packet"),
        ([30, 20], 10, "counter_decreased"),
        ([0, None], 30, "missing_counter"),
        ([0, 0], 30, "positive_packet_only"),
        ([0, 30], 0, "increase_no_positive_packet"),
        ([0, 30], 28, "amount_differs"),
        ([0, 30], 30, "matched"),
    ],
)
def test_post_observation_balance_is_not_an_attack_label(samples, values, money, status):
    pair = [
        replace(row, counters={"creep": v}, near={"creep": (CREEP,)})
        for row, v in zip(samples[:2], values, strict=True)
    ]
    box = Receipts(
        visible_positive=1,
        damage=[(18001, CREEP, "empty")],
        payments=[(18001, money)] if money else [],
    )
    out = Counter()
    count_window(out, pair, [box], "creep", 1)
    assert out[status] == 1
    assert out["joint"] == out["same_tick"] == int(status == "matched")
    box.invalid_gold = True
    result = Counter()
    count_window(result, pair, [box], "creep", 1)
    assert not result["matched"]


def test_increases_are_partitioned_by_evidence_not_by_assumed_player_actions(samples):
    totals = Counter()
    for names, hit, amount, increase in (
        ((NEUTRAL,), True, 10, 10),
        ((NEUTRAL,), True, 0, 0),  # visible damage with no increase
        ((NEUTRAL,), False, 0, 10),
        ((NEUTRAL,), False, 10, 10),
        ((), True, 5, 10),
        (None, False, 10, 10),  # missing unit channel, valid counters
    ):
        rows = [
            replace(row, counters={"neutral": i * increase}, near={"neutral": names})
            for i, row in enumerate(samples[:2])
        ]
        receipts = Receipts(
            visible_positive=int(hit),
            damage=[(18001, NEUTRAL, "named")] if hit else [],
            payments=[(18002, amount)] if amount else [],
        )
        count_window(totals, rows, [receipts], "neutral", 1)
    assert totals["windows"] == 6 and totals["counter_positive"] == 5
    assert audit.income_coverage(totals) == {
        "contact_and_damage": dict(increases=1, matched=1, unresolved=0),
        "contact_damage_unconfirmed": dict(increases=2, matched=1, unresolved=1),
        "contact_unconfirmed": dict(increases=2, matched=1, unresolved=1),
    }
    assert audit.income_coverage({})["contact_and_damage"]["increases"] == 0
    with pytest.raises(ValueError, match="Impossible breakdown"):
        audit.income_coverage(dict(totals, contact_with_matched=0))
    with pytest.raises(ValueError, match="gaps"):
        audit.income_coverage(dict(totals, unreconciled_increase=0))


def test_permutation_reversed_receipts_old_serial_and_different_target(samples):
    pair = [
        replace(r, counters={"creep": 10 * i}, near={"creep": (CREEP,)})
        for i, r in enumerate(samples[:2])
    ]
    box = Receipts(
        visible_positive=2,
        damage=[
            (18026, "npc_dota_creep_badguys_ranged", "named"),
            (18022, "npc_dota_creep_badguys_ranged", "empty"),
        ],
        payments=[(18025, 5), (18002, 5)],
    )
    totals = []
    for _ in range(2):
        box.damage.reverse()
        box.payments.reverse()
        totals.append(Counter())
        count_window(totals[-1], pair, [box], "creep", 1)
    assert totals[0] == totals[1]
    assert totals[0]["joint"] == totals[0]["gold_first"] == 1
    assert not totals[0]["name_overlap"] and not totals[0]["one_damage_one_payment"]
    pair[1] = replace(pair[1], actor=replace(pair[1].actor, entity=(100, 2)))
    out = Counter()
    count_window(out, pair, [box], "creep", 1)
    assert out["entity_gap_or_change"] and not out["joint"]


def test_native_centres_reject_substitutions(monkeypatch):
    frame = full(600)
    assert resources.camp_centres(frame) is None
    points = [(float(i), 0.0) for i in range(28)]
    frame["camps"] = [
        dict(
            class_name="CDOTA_NeutralSpawner",
            source="replay_native_spawner",
            build=6999,
            tick=frame["tick"],
            x=x + 16384,
            y=16384,
        )
        for x, _ in reversed(points)
    ]
    digest = sha256(json.dumps(points, separators=(",", ":")).encode()).hexdigest()
    monkeypatch.setattr(resources, "NATIVE_CENTRES_SHA256", digest)
    assert resources.camp_centres(frame) == points
    for field, value in (("tick", 18000), ("source", "wrong"), ("build", 6989), ("x", 16384.125)):
        corrupt = deepcopy(frame)
        corrupt["camps"][0][field] = value
        with pytest.raises(ValueError):
            resources.camp_centres(corrupt)


def test_camp_entry_does_not_require_existing_stock_or_future_damage(players):
    frames = [full(t) for t in range(600, 608)]
    rows = next(resources.observe_resources(players, frames))

    def observe_prefix(mode):
        view = list(rows)
        for i, row in enumerate(rows[:8]):
            x = -651 if i == 0 else (800 if i == 2 and mode == "jump" else 0)
            actor_at = replace(row.actor, position=(x, -4000))
            if mode == "swap" and i == 2:
                actor_at = replace(actor_at, entity=(100, 2))
            units = {"neutral": [((0, -4000), NEUTRAL)] if i >= 3 else [], "creep": []}
            if mode == "missing" and i == 2:
                units = None
            view[i] = resources.snapshot(
                actor_at, {"neutral": 0 if i < 4 else 30}, units, [(0, -4000)]
            )
        return view

    packets, _ = group_receipts(
        [
            damage(603, target_team=4, target_name=NEUTRAL),
            payment(603, offset=2, reason=14),
        ],
        players,
        30000,
    )
    for mode in ("normal", "jump", "missing", "swap"):
        view = observe_prefix(mode)
        assert view[1].in_area and not view[1].neutral_in_area and view[3].neutral_in_area
        report = resources.measure_slot(view, packets)["10"]
        assert report["camp"]["entered"] == 1
        assert report["camp_entry_6s"]["contact"] == 0
        if mode == "normal":
            assert report["camp_follow_up"]["later"] == 1
            assert report["camp_first_contact_6s"]["joint"] == 1
            assert report["camp_first_contact_6s"]["damage_first"] == 1
            assert resources.measure_slot(view, {})["10"]["camp"] == report["camp"]
        else:
            assert report["camp_follow_up"]["interrupted"] == 1
            assert "camp_first_contact_6s" not in report


def test_lookahead_never_affects_contact(players):
    a, b = full(600), full(601)
    a["units"] = [creep()]
    one = next(resources.observe_resources(players, [a, b]))[0]
    b["units"] = []
    b["heroes"][0]["counters"]["creep"] += 30
    b["heroes"][0]["life_state"] = 2
    assert one == next(resources.observe_resources(players, [a, b]))[0]
    assert one == next(resources.observe_resources(players, [a]))[0]


def test_cannot_attach_a_later_payment_or_reuse_same_entity_across_players(samples):
    first, second = samples[:2]
    for event in (first.actor.tick - 1, second.actor.tick):
        with pytest.raises(ValueError, match="interval"):
            count_window(Counter(), samples[:2], [Receipts(payments=[(event, 30)])], "creep", 1)
    other = replace(second.actor.player, match_id=111)
    wrong = replace(second, actor=replace(second.actor, player=other))
    for pair in ((first, wrong), (first, samples[2])):
        with pytest.raises(ValueError, match="player"):
            count_window(Counter(), pair, [Receipts()], "creep", 1)


def test_synthetic_archive_total_breakdowns_and_both_receipts(tmp_path, monkeypatch):
    src = sources(damage(), payment())
    manifest = src["manifest"]
    registry = tmp_path / "heroes.json"
    registry.write_bytes(json_bytes(src["hero_registry"]))
    path = tmp_path / "frames.gz"
    with gzip.open(path, "wb") as out:
        for t in range(900):
            if t < 600:
                out.write(
                    f'{{"t":{t},"tick":{30 * t + 1},"net_tick":{30 * t + 2985},invalid\n'.encode()
                )
                continue
            frame = full(t)
            frame["heroes"][0]["counters"]["creep"] = 30 if t >= 602 else 0
            if t == 601:
                frame["units"] = [creep()]
            out.write(json.dumps(frame, separators=(",", ":")).encode() + b"\n")
        out.write(b"forbidden future\n")
    manifest.update(frames=reference(path), hero_identity_source=reference(registry))
    monkeypatch.setattr(transition_player, "ROOT", tmp_path)
    monkeypatch.setattr(
        transition_player, "registered_capture", lambda _: (tmp_path, manifest, src["capture"])
    )
    for module in (transition_player, audit):
        monkeypatch.setattr(module, "development_bindings", lambda _: [{"match_id": 100}])
        monkeypatch.setattr(module, "ProcessPoolExecutor", ThreadPoolExecutor)
    old = transition_player.audit_player_slots()
    old_path = tmp_path / "docs/acceptance/carry-transition-players-001.json"
    old_path.parent.mkdir(parents=True)
    old_path.write_bytes(json_bytes(old))
    monkeypatch.setattr(audit, "PINS", {"carry-transition-players-001": digest(old)})
    result = audit.audit_resources()
    assert result["matches"] == 1 and result["real_fits"] == 0 and not result["role_inference"]
    assert result["by_side"]["radiant"]["creep_1s"]["joint"] == 1
    assert result["by_side"]["dire"]["creep_1s"]["joint"] == 0
    assert result["by_start_minute"]["10"]["creep_1s"]["joint"] == 1
    public = old_path.with_name(audit.REPORT + ".json")
    monkeypatch.setattr(audit, "ROOT", tmp_path)
    monkeypatch.setattr(audit, "REPORT_SHA256", digest(result))
    public.write_bytes(json_bytes(result))
    assert audit.verify_resources(result)["player_seconds"] == 3000
    for field in (b"npc_dota", b"match_id", b"player_slot", b"account", b"entity_serial"):
        assert field not in json_bytes(result)
    result["by_start_minute"]["10"]["creep_1s"]["joint"] += 1
    with pytest.raises(ValueError, match="breakdown"):
        audit.check_counts(result)
    with pytest.raises(ValueError, match="summary"):
        audit.verify_resources(result)
    old_path.write_bytes(b"{}")
    with pytest.raises(ValueError, match="published"):
        audit.audit_resources()
    path.write_bytes(b"different archive")
    with pytest.raises(ValueError):
        audit.audit_resources()


@pytest.mark.parametrize(
    ("names", "visible", "source", "expected"),
    [
        ((CREEP,), 1, "", 1),
        ((CREEP, CREEP), 1, "", 0),
        ((CREEP, None), 1, "", 0),
        ((CREEP,), 2, "", 0),
        ((CREEP,), 1, "named", 0),
        (("other",), 1, "", 0),
    ],
)
def test_single_name_and_packet_intersection(players, samples, names, visible, source, expected):
    pair = [
        replace(s, near={"creep": names}, counters={"creep": 10 * i})
        for i, s in enumerate(samples[:2])
    ]
    out = Counter()
    events = [payment(600, value=10), damage(600, offset=2, inflictor_name=source)]
    if visible == 2:
        events.append(damage(600, offset=3, attacker_is_illusion=True))
    boxes, _ = group_receipts(events, players, 30000)
    box = boxes[0, "creep", 600]
    assert count_window(out, pair, [box], "creep", 1)
    assert out["single_name_and_packets"] == out["single_gold_first"] == expected
    assert out["gold_first"] == 1
    assert out["single_name_and_packets"] <= out["overlap_empty_inflictor"]


@pytest.mark.parametrize(
    ("actor_x", "neutral_x", "case"),
    [
        (100, 200, "entry_both"),
        (600, -600, "entry_same_circle_only"),
        (600, 1200, "entry_near_only"),
        (600, -1200, "entry_neither_confirmed"),
    ],
)
def test_camp_and_player_are_different_origins(samples, actor_x, neutral_x, case):
    def make_sample(s, x):
        unit = {"neutral": [((neutral_x, 0), NEUTRAL)], "creep": []}
        return resources.snapshot(replace(s.actor, position=(x, 0)), {}, unit, [(0, 0)])

    view = (make_sample(samples[0], 651), make_sample(samples[1], actor_x))
    groups = resources.measure_slot(view, {})["10"]
    assert groups["camp"][case] == groups["camp"]["entered"] == 1
    assert groups["camp_follow_up"]["truncated"] == 1
    assert groups["camp_entry_6s"]["truncated"] == 1


@pytest.mark.parametrize(
    "change",
    [
        {"target_team": 3},
        {"target_team": False},
        {"target_is_illusion_present": True, "target_is_illusion": True},
        {"target_is_hero_present": True, "target_is_hero": False},
    ],
)
def test_explicit_recipient_conflicts_stay_unconfirmed(players, change):
    boxes, events = group_receipts([payment(**change)], players, 30000)
    assert events["creep_gold"]["recipient_conflict"] == 1
    assert boxes[0, "creep", 601].invalid_gold


def test_frame_and_entity_integrity(players):
    frame = full(600)
    with pytest.raises(ValueError, match="Repeated"):
        next(resources.observe_resources(players, [frame, frame]))
    frame["units"] = [creep(), creep(entity_serial=2)]
    with pytest.raises(ValueError, match="Duplicate"):
        next(resources.observe_resources(players, [frame]))
    frame["units"] = [creep(entity_index=100)]
    with pytest.raises(ValueError, match="Duplicate"):
        next(resources.observe_resources(players, [frame]))


@pytest.mark.parametrize(
    ("section", "key", "value"),
    [
        ("capture", "schema", "review-study-capture/4"),
        ("capture", "game_build", 7016),
        ("capture", "event_time_basis", "wire"),
        ("manifest", "partition", "evaluation"),
        ("manifest", "protocol_sha256", "e" * 64),
        ("manifest", "patch", "7.42"),
    ],
)
def test_foreign_sources_fail_before_resource_projection(section, key, value):
    src = sources()
    src[section][key] = value

    def prohibited():
        pytest.fail("Refused source must not access any frame")
        yield

    with pytest.raises(ValueError):
        audit.measure(**src, frames=prohibited())


def test_missing_camp_geometry_preserves_nearby_neutral_and_checks_other_rows(players):
    f = full(600)
    f["units"] = [creep(team=4, class_name=NEUTRAL_CLASS, unit_name=NEUTRAL)]
    entry = dict(
        class_name="CDOTA_NeutralSpawner",
        source="replay_native_spawner",
        tick=f["tick"],
        build=6999,
        x=16384,
        y=None,
    )
    f["camps"] = [entry]
    row = next(resources.observe_resources(players, [f]))[0]
    assert row.in_area is None and row.near["neutral"] == (NEUTRAL,)
    for corrupt in (dict(entry, source="wrong"), dict(entry, y=False)):
        f["camps"] = [entry, corrupt]
        with pytest.raises(ValueError):
            next(resources.observe_resources(players, [f]))


@pytest.mark.parametrize(
    ("hit_tick", "gold_tick", "order"),
    [(1, 2, "damage_first"), (29, 1, "gold_first"), (4, 4, "same_tick")],
)
def test_joint_is_a_category_intersection_even_when_same_named_creep_is_replaced(
    players, hit_tick, gold_tick, order
):
    frames = [full(t) for t in range(600, 608)]
    for f in frames:
        # One name, two independently identifiable units and then a new generation.
        second = f["t"]
        f["units"] = [creep(entity_index=501, entity_serial=1 + int(second >= 604))]
        if second == 601:
            f["units"].append(creep(entity_index=502))
        f["heroes"][0]["counters"]["creep"] = 32 * int(second >= 606)
    samples = next(resources.observe_resources(players, frames))
    events = [damage(605, offset=hit_tick), payment(605, offset=gold_tick, value=32)]
    boxes, _ = group_receipts(events, players, post_game_tick=30 * 900 + 1)
    # Both adjacent windows include the same pair of receipts. No handle or
    # timestamp establishes that they concern either initial unit.
    totals = Counter()
    for start in (0, 1):
        rows = samples[start : start + 7]
        receipts = [boxes.get((0, "creep", r.actor.second), Receipts()) for r in rows[:-1]]
        assert count_window(totals, rows, receipts, "creep", 6)
    assert totals["joint"] == totals[order] == totals["matched"] == totals["name_overlap"] == 2
    assert totals["multiple_candidates"] == 1
    assert totals["single_name_and_packets"] == 1
    assert totals["one_damage_one_payment"] == 2
    assert sum(totals[k] for k in ("gold_first", "damage_first", "same_tick")) == 2


def test_receipt_right_boundary_is_excluded_but_left_boundary_is_included(players):
    frames = [full(t) for t in range(600, 608)]
    for f in frames:
        f["units"] = [creep()]
        f["heroes"][0]["counters"]["creep"] = 32 * int(f["t"] == 607)
    samples = next(resources.observe_resources(players, frames))
    boxes, _ = group_receipts(
        [damage(606), payment(606, value=32)], players, post_game_tick=30 * 900 + 1
    )
    box = boxes[0, "creep", 606]
    boundary = samples[6].actor.tick
    assert box.damage[0][0] == box.payments[0][0] == boundary
    out = Counter()
    assert not count_window(out, samples[:7], [Receipts() for _ in range(6)], "creep", 6)
    assert out["zero_no_positive_packet"] == 1
    with pytest.raises(ValueError, match="interval"):
        count_window(Counter(), samples[:7], [Receipts() for _ in range(5)] + [box], "creep", 6)
    assert count_window(out, samples[6:8], [box], "creep", 1)
    assert out["same_tick"] == out["matched"] == 1
