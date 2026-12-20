"""Independent, numerical reconstructions of the six synthetic observer problems."""

from dataclasses import replace
from itertools import pairwise

import pytest
from test_decision_match import moment, read, status
from test_decision_match_contract import edit

from dota_items.contracts.decision_match import PRIMARY, clock
from dota_items.data.decision_match import forecast
from dota_items.workflow.decision_match import MatchBook
from dota_items.workflow.decision_match import world as world


def facts_at(m, index, plus=0):
    return world.state(moment(m, index, plus))


def diff(p, q):
    return {k for k in p if k != "source" and p[k] != q[k]}


@pytest.mark.parametrize(
    "index,fields",
    [
        (0, {"units"}),
        (1, {"attack_range"}),
        (2, {"units", "camp_seen"}),
        (3, {"tp"}),
        (4, {"tower"}),
        (5, {"tp"}),
        (6, {"units", "camp_seen"}),
        (7, {"buyback"}),
    ],
)
@pytest.mark.parametrize("plus", [0, 1])
def test_single_premise_matches_precommitted_control(index, fields, plus):
    left, right = [moment(m, index, plus) for m in (401, 402)]
    a, b = world.state(left), world.state(right)
    assert diff(a, b) == fields
    if "units" in fields:
        different = [u for u in a["units"] if u not in b["units"]]
        assert len(different) == 1 and different[0]["kind"] == ("hero" if index == 0 else "neutral")
        assert not [u for u in b["units"] if u not in a["units"]]
    assert forecast(left, a)["prediction"] == "yes"
    assert forecast(right, b)["prediction"] == "no"
    goal, span = PRIMARY[left.topic]
    assert status(left, span)[goal] == status(right, span)[goal] == "yes"
    assert not diff(a, facts_at(405, index, plus))
    assert set(status(moment(403, index, plus)).values()) == {"unknown"}


@pytest.mark.parametrize("index", range(8))
def test_mirror_uses_opposite_coordinates_and_preserves_outcomes(index):
    a, b = facts_at(401, index), facts_at(404, index)
    assert [a["xy"][i] + b["xy"][i] for i in range(2)] == [0, 0]
    for name, pos in a["sites"].items():
        assert [-x for x in pos] == b["sites"][name]
    for u, v in zip(a["units"], b["units"], strict=True):
        assert [-x for x in u["xy"]] == v["xy"]
        assert u["entity"] == v["entity"]
        assert v["team"] == (4 if u["team"] == 4 else 5 - u["team"])
    assert status(moment(index=index)) == status(moment(404, index))


def test_tail_late_credit_and_respawn_cannot_be_combined():
    left = moment(index=4)
    right = moment(index=4, plus=1)
    a = read(left, 20)
    b = read(right, 20)
    assert a["goals"]["catch"]["status"] == "unknown" and a["cash"] == 32 and not a["complete"]
    assert b["goals"]["catch"]["status"] == "yes" and b["cash"] == 73 and b["complete"]
    assert a["receipts"] == b["receipts"][:1]
    assert read(left)["receipts"] == b["receipts"]
    actual = status(moment(408, 4))
    assert actual["fountain"] == "yes" and actual["resupply"] == "no"
    supply = status(moment(409, 4))
    assert supply["fountain"] == "no" and supply["resupply"] == "yes"
    assert status(moment(406, 4))["leave"] == "no"
    assert status(moment(407, 4))["rotate"] == "yes"
    assert status(moment(410, 4))["catch"] == "unknown" and read(moment(410, 4))["cash"] == 73


@pytest.mark.parametrize("index", [3, 5])
def test_arrival_participation_and_money_are_independent(index):
    ordinary = moment(index=index)
    assert diff(facts_at(401, index), facts_at(406, index)) == {"landing"}
    # Channel starts at +2 with a subsample and arrival is at +6.
    assert status(ordinary, 6)["arrive"] == "yes"
    assert status(ordinary, 6)["participate"] == "no"
    assert status(ordinary, 20) == dict(
        channel="yes",
        arrive="yes",
        participate="yes",
        credit="yes",
        ally_left="no",
        objective_end="yes",
    )
    cancelled = status(moment(405, index))
    assert cancelled["channel"] == "yes" and cancelled["arrive"] == cancelled["participate"] == "no"
    for n in (406, 407, 409):
        w = status(moment(n, index), 20)
        assert w["arrive"] == "yes" and w["participate"] == w["credit"] == "no"
    assert status(moment(409, index))["ally_left"] == "yes"
    assert status(moment(408, index))["participate"] == "unknown"
    # Payment alone cannot create a combat contribution.
    kept = tuple(e for e in world.results(ordinary) if e.kind != "damage")
    result = status(ordinary, 20, results=kept)
    assert result["credit"] == "yes" and result["participate"] == "no"


def test_pause_same_packet_and_late_confirmation_do_not_advance_game_time():
    before, after = clock(1142), clock(1143)
    assert tuple(b - a for a, b in zip(before, after, strict=True)) == (1, 30, 120)
    s = moment(index=5)
    damage = next(e for e in world.results(s) if e.kind == "damage")
    assert damage.occurred == clock(1148, 4)
    assert damage.received == clock(1149, 4)
    assert damage.known == clock(1150, 4)
    assert status(s, 8)["participate"] == "no"
    assert status(moment(index=5, plus=1), 8)["participate"] == "unknown"
    assert status(s, 20)["participate"] == "yes"
    # Simultaneous events have no fabricated within-packet order.
    hit = moment(index=1)
    at = clock(44, 3)
    tied = edit(hit, "cast", dict(occurred=at, received=at, known=at), action=True)
    assert status(hit, 8, actions=tied)["cover_first"] == "unknown"


def test_siege_distinguishes_spending_defense_and_escape():
    s = moment(index=7)
    assert facts_at(401, 7)["buyback"] is True
    assert facts_at(402, 7)["buyback"] is False
    assert facts_at(409, 7)["buyback"] is None
    assert facts_at(407, 7)["route"] is False
    assert status(s) == dict(
        contact="yes", defend="no", spend="yes", escape="yes", alive="yes", buyback="unknown"
    )
    assert status(moment(405, 7), 8)["buyback"] == "unknown"
    assert status(moment(405, 7)) == dict(
        contact="yes", defend="no", spend="yes", escape="no", alive="no", buyback="yes"
    )
    assert status(moment(407, 7))["escape"] == "no" and status(moment(407, 7))["alive"] == "yes"
    assert status(moment(409, 7))["alive"] == "unknown"
    assert status(moment(410, 7))["defend"] == "yes" and status(moment(410, 7))["contact"] == "no"
    assert not [u for u in facts_at(410, 7)["units"] if u["kind"] == "lane"]
    assert not [u for u in facts_at(409, 7)["units"] if u["kind"] == "building"]
    assert facts_at(408, 7)["status"] == "dead"
    assert set(status(moment(408, 7)).values()) == {"unknown"}


def test_scheduled_observations_and_confirmed_history_agree():
    book = MatchBook()
    for m in range(401, 411):
        game = book.witnesses(book.freeze(m))
        for (p, a, o), (q, b, r) in pairwise(game):
            t = q["item"]["second"]
            assert p["state"]["source"] == q["state"]["source"]
            if t > p["item"]["second"] + 30 or q["state"]["status"] != "alive":
                continue
            life = p["state"]["life"]
            before = [e for e in o["events"] if e["known"][1] <= clock(t)[1] and e["life"] == life]
            confirmed = {tuple(e["target"]) for e in before if e["kind"] == "lethal"}
            assert not any(tuple(u["entity"]) in confirmed for u in q["state"]["units"])
            for e in before:
                if e["kind"] == "hits" and e["occurred"][0] == t:
                    assert q["state"]["hits"] == e["value"]
            # Shared visible intervals have exactly the same complete source records.
            for earlier, later, span in ((a, b, 10), (o, r, 30)):
                overlap = [e for e in earlier["events"] if e["occurred"][1] > clock(t)[1]]
                assert overlap == [
                    e
                    for e in later["events"]
                    if e["known"][1] <= clock(p["item"]["second"] + span)[1]
                ]


def test_commands_alone_cannot_attest_a_dead_target_or_a_teleport():
    s = moment(index=5)
    assert set(status(s, results=()).values()) == {"unknown"}
    # An arrival before opening the channel must remain unresolved.
    at = clock(1141, 20)
    changed = edit(s, "arrive", dict(occurred=at, received=at, known=at))
    assert status(s, results=changed)["arrive"] == "unknown"
    assert status(s, results=changed)["participate"] == "unknown"
    # Simultaneous target closure leaves no positive overlap.
    at = clock(1148, 4)
    tied = edit(s, "objective_end", dict(occurred=at, received=at, known=at))
    assert status(s, results=tied)["participate"] == "no"
    valid = world.results(s)
    cancel = next(e for e in world.results(moment(405, 5)) if e.kind == "cancel")
    conflict = (*valid, replace(cancel, player=s.player, ordinal=501))
    assert status(s, results=conflict)["arrive"] == "conflict"


@pytest.mark.parametrize("m", range(401, 411))
def test_early_history_only_refers_to_visible_observations(m):
    records = [e for e in world.results(moment(m, 0)) if e.kind == "spot"]
    for index in (1, 2):
        for shift in (0, 1):
            seen = facts_at(m, index, shift)["seen"]
            if seen:
                last = max(records, key=lambda e: e.occurred)
                assert seen == [
                    dict(entity=list(last.target), at=list(last.occurred), xy=list(last.xy))
                ]
    wave = facts_at(m, 2)
    if wave["status"] == "alive":
        assert wave["target"] in [u["entity"] for u in wave["units"]]
        assert wave["target"] == [341 if m == 406 else 342, 1]


def test_a_seen_camp_cannot_retreat_to_an_earlier_sighting():
    for m in range(401, 411):
        latest = {}
        for s in world.schedule():
            if s.player.match_id == m:
                a = world.state(s)
                key = tuple(a["sites"]["camp"])
                if a["camp_seen"] is not None:
                    assert latest.get(key, -1) <= a["camp_seen"]
                    latest[key] = a["camp_seen"]
                if any(u["kind"] == "neutral" for u in a["units"]):
                    assert a["camp_seen"] == s.second


@pytest.mark.parametrize("topic", ["support", "siege"])
def test_observed_arrivals_respect_the_announced_earliest_times(topic):
    from math import dist

    for s in world.schedule():
        if s.topic != topic:
            continue
        a = world.state(s)
        commands = {e.kind: e for e in world.activity(s)}
        after = {e.kind: e for e in world.results(s)}
        if "arrive" in after and "channel" in after:
            assert after["arrive"].occurred[1] - after["channel"].occurred[1] >= a["tp_min"] * 30
        for action, outcome in (("walk", "arrive"), ("guard", "defend")):
            if action in commands and outcome in after:
                elapsed = (after[outcome].occurred[1] - commands[action].occurred[1]) / 30
                assert dist(a["xy"], after[outcome].xy) <= a["speed"] * elapsed


@pytest.mark.parametrize(
    "second,bad",
    [
        (716, "health"),
        (716, "xy"),
        (716, "hp"),
        (716, "batch"),
        (716, "missing_hostile"),
        (46, "hits"),
        (46, "resurrect"),
        (41, "spot_regresses"),
        (46, "camp_regresses"),
    ],
)
def test_correctly_resigned_observation_can_still_contradict_known_events(monkeypatch, second, bad):
    def changed(s):
        a = world.state(s)
        if s.second == second:
            if bad == "health":
                a["health"] -= 9
            elif bad == "xy":
                a["xy"] = [10, -4200]
            elif bad == "hits":
                a["hits"] += 1
            elif bad == "resurrect":
                a["units"].append(facts_at(401, 1)["units"][0])
            elif bad == "spot_regresses":
                a["seen"][0]["at"] = list(clock(29))
            elif bad == "camp_regresses":
                a["camp_seen"] = 18
                a["units"] = [u for u in a["units"] if u["kind"] != "neutral"]
            else:
                enemy = next(u for u in a["units"] if u["kind"] == "lane" and u["team"] == 3)
                if bad == "missing_hostile":
                    a["units"].remove(enemy)
                else:
                    enemy[bad] += 1
        return a

    book = MatchBook()
    monkeypatch.setattr(book, "_observe", changed)
    with pytest.raises(ValueError):
        book.witnesses(book.freeze(401))


@pytest.mark.parametrize("index", [3, 5])
def test_participation_points_back_to_first_proof_of_no_earlier_end(index):
    s = moment(index=index)
    evidence = {e.id: e for e in world.results(s)}
    for span in (20, 30):
        act = read(s, span)["goals"]["participate"]
        refs = [evidence[k] for k in act["refs"]]
        assert [e.kind for e in refs] == ["arrive", "close", "damage"]
        assert max(e.known for e in refs) == clock(s.second + 20)
        assert refs[-1].occurred == clock(s.second + 8, 4)
        assert refs[-1].known == clock(s.second + 10, 4)


def test_generation_cannot_substitute_another_participant_at_meeting():
    start, wave = moment(), moment(index=2)
    with pytest.raises(ValueError):
        read(start, results=edit(start, "opposing", dict(target=(341, 99))))
    row = next(e for e in world.results(wave) if e.kind == "position")
    at = clock(64, 8)
    stray = replace(
        row,
        ordinal=501,
        kind="damage",
        occurred=at,
        received=at,
        known=at,
        target=(352, 3),
        value=8,
    )
    with pytest.raises(ValueError):
        read(wave, results=(*world.results(wave), stray))


def test_an_unrelated_release_cannot_justify_a_later_payment():
    s = moment(index=1)
    launch, payment = (
        next(e for e in world.results(s) if e.kind == k) for k in ("launch", "payment")
    )
    at = clock(44, 20)
    death = replace(
        launch,
        ordinal=552,
        kind="death",
        occurred=at,
        received=at,
        known=at,
        target=None,
        value=None,
        site=None,
        xy=None,
    )
    with pytest.raises(ValueError):
        read(s, actions=(), results=(launch, death, replace(payment, target=(342, 1))))


def test_known_death_before_another_moment_requires_a_new_life(monkeypatch):
    book = MatchBook()

    def early(s):
        rows = world.results(s)
        if s.index != 0:
            return rows
        x = next(e for e in rows if e.kind == "spot")
        at = clock(37)
        d = replace(
            x,
            ordinal=555,
            kind="death",
            target=None,
            site=None,
            xy=None,
            occurred=at,
            received=at,
            known=at,
        )
        return (*(e for e in rows if e.index == 0), d)

    monkeypatch.setattr(book, "_read_results", early)
    with pytest.raises(ValueError):
        book.witnesses(book.freeze(401))


@pytest.mark.parametrize("shift", [0, 1])
def test_swapped_opening_requires_two_earlier_positions_and_the_current_pair(shift):
    from math import dist

    a = facts_at(406, 0, shift)
    teammate = next(u for u in a["units"] if u["entity"] == [200, 3])
    first = a["starting_pair"]
    assert first["clock"] == list(clock(0))
    assert first["actor"] == a["actor"] and first["life"] == a["life"]
    assert first["ally"] == teammate["entity"]
    assert first["actor_xy"] == teammate["xy"] == a["sites"]["other"]
    assert first["ally_xy"] == a["xy"] == a["sites"]["lane"]
    assert dist(*[first[k] for k in ("actor_xy", "ally_xy")]) <= a["speed"] * a["clock"][0]
    assert facts_at(401, 0, shift)["starting_pair"]["actor_xy"] == a["xy"]
    assert facts_at(403, 0, shift)["starting_pair"] is None
    assert facts_at(401, 1, shift)["starting_pair"] is None


@pytest.mark.parametrize("bad", ["clock", "actor", "ally", "life", "position", "changed"])
def test_first_station_history_cannot_borrow_an_identity_or_change_at_next_start(monkeypatch, bad):
    def changed(s):
        a = world.state(s)
        if s.index == 0 and s.second == 19:
            previous = a["starting_pair"]
            if bad == "clock":
                previous["clock"] = list(clock(22))
            elif bad in ("actor", "ally"):
                previous[bad][1] += 1
            elif bad == "life":
                previous["life"] += 1
            elif bad == "changed":
                previous["ally_xy"][0] += 10
            else:
                previous["ally_xy"][0] = False
        return a

    book = MatchBook()
    monkeypatch.setattr(book, "_observe", changed)
    with pytest.raises(ValueError):
        book.witnesses(book.freeze(406))
