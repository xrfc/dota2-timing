"""Independent contradictions in the public journey, outside the transition reader."""

from dataclasses import replace

import pytest
from test_decision_match import moment, read, status
from test_decision_match_contract import edit

from dota_items.contracts.decision_match import Event, clock
from dota_items.data.decision_match_ranking import rank
from dota_items.data.decision_match_state import validate
from dota_items.workflow import decision_match_world as world
from dota_items.workflow.decision_match import MatchBook


def _at(t, step=0):
    return dict.fromkeys(("occurred", "received", "known"), clock(t, step))


def _death(s, offset, step=0, *, chapter=None):
    index = s.index if chapter is None else chapter
    at = clock(s.second + offset, step)
    return Event(s.player, index, 771, 1, "death", at, at, at, batch=world.state(s)["batch"])


def _results(s, kind):
    return next(e for e in world.results(s) if e.index == s.index and e.kind == kind)


@pytest.mark.parametrize(
    "index,offset,step",
    [
        (0, 1, 0),  # Cannot issue the move order in a finished life.
        (0, 6, 0),  # ... or occupy the station with the first wave.
        (1, 1, 0),  # ... or cast before the shot.
        (1, 3, 1),  # Attack order already issued, but no release yet.
        (2, 17, 0),  # Cannot reach the new cohort.
        (3, 5, 0),  # Early support, before arrival.
        (5, 7, 0),  # Later support, after arrival but before damage.
        (7, 1, 0),  # Before the push.
        (7, 10, 0),  # After withdrawing, before the actual escape.
    ],
)
def test_one_life_cannot_continue_to_act_after_death(index, offset, step):
    s = moment(index=index)
    with pytest.raises(ValueError):
        read(s, results=(*world.results(s), _death(s, offset, step)))


def test_overlap_does_not_reset_a_dead_player_at_the_next_question():
    s = moment(index=2)
    # Second 47 is in both the previous shot's window and this wave's window.
    with pytest.raises(ValueError):
        read(s, results=(*world.results(s), _death(s, 1, 1, chapter=1)))


def test_a_consistently_replayed_death_before_the_order_cannot_yield_a_positive_clip(monkeypatch):
    book = MatchBook()
    frozen = book.freeze(401)
    assert any(c["kind"] == "credit" for c in rank(book.witnesses(frozen))["clips"])
    loss = _death(moment(index=1), 1, 1)

    def changed(s):
        rows = world.results(s)
        if clock(s.second) < loss.occurred <= clock(s.second + 30):
            return (*rows, loss)
        return rows

    monkeypatch.setattr(book, "_read_results", changed)
    with pytest.raises(ValueError):
        rank(book.witnesses(frozen))


def test_isolated_payment_after_death_has_no_prior_projectile():
    s = moment(index=1)
    with pytest.raises(ValueError):
        read(s, actions=(), results=(_death(s, 1), _results(s, "payment")))


def test_later_confirmation_is_not_a_second_action_while_dead():
    s = moment(index=1)
    payment = _results(s, "payment")
    loss = _death(s, 5, 2)
    assert payment.occurred < loss.occurred < payment.known
    # No commands from a later wave. The first seal certifies that no other
    # payment in the shot second is still pending at the earlier cutoff.
    commands = tuple(e for e in world.activity(s) if e.index == 1)
    rows = tuple(e for e in world.results(s) if e.index == 1 and e.occurred < loss.occurred)
    partial = status(s, 8, actions=commands, results=(*rows, loss))
    assert partial["arrival"] == "yes" and partial["credit"] == "unknown"
    first_seal = _results(s, "close")
    observed = status(s, 8, actions=commands, results=(*rows, loss, first_seal))
    assert observed["credit"] == "yes" and observed["alive"] == "no"


def test_death_after_impact_before_payment_breaks_only_the_remaining_link():
    s = moment(index=1)
    loss = _death(s, 4, 4)
    assert _results(s, "impact").occurred < loss.occurred < _results(s, "payment").occurred
    commands = tuple(e for e in world.activity(s) if e.index == s.index)
    rows = tuple(e for e in world.results(s) if e.index == s.index and e.kind != "damage")
    assert status(s, 8, actions=commands, results=rows)["credit"] == "yes"
    observed = status(s, 8, actions=commands, results=(*rows, loss))
    assert observed["launch"] == observed["arrival"] == "yes"
    assert observed["alive"] == "no" and observed["credit"] == "unknown"


@pytest.mark.parametrize(
    "kind,target",
    [
        ("join", (342, 1)),  # Opponent posed as allied.
        ("opposing", (346, 1)),  # Allied posed as opponent.
        ("opposing", (100, 7)),  # Observer posed as a lane unit.
    ],
)
def test_first_contact_cannot_use_the_wrong_side_or_the_observer(kind, target):
    s = moment()
    with pytest.raises(ValueError):
        read(s, results=edit(s, kind, dict(target=target)))


@pytest.mark.parametrize("match", [401, 404])
def test_a_current_last_hit_target_cannot_be_an_allied_unit(match):
    s = moment(match, 1)
    state = world.state(s)
    validate(s, state)
    unit = next(u for u in state["units"] if u["entity"] == state["target"])
    assert unit["team"] == 5 - s.player.observer_team
    unit["team"] = s.player.observer_team
    with pytest.raises(ValueError):
        validate(s, state)


@pytest.mark.parametrize("match", [401, 404])
@pytest.mark.parametrize("index", range(8))
def test_visible_target_must_be_the_registered_kind_and_cohort(match, index):
    s = moment(match, index)
    state = world.state(s)
    u = next(u for u in state["units"] if u["entity"] == state["target"])
    if u["kind"] == "lane":
        u["batch"] += 1
        with pytest.raises(ValueError):
            validate(s, state)
        u["batch"] -= 1
    u["kind"] = "lane" if u["kind"] == "building" else "building"
    with pytest.raises(ValueError):
        validate(s, state)


@pytest.mark.parametrize(
    "section,key,value",
    [
        ("observer", "life", 100),
        ("observer", "batch", 10000),
        ("unit", "batch", 10000),
        ("unit", "hp", 1000000),
    ],
)
def test_observation_numeric_domain_matches_the_consumer(section, key, value):
    s = moment(index=1)
    state = world.state(s)
    target = state["units"][1] if section == "unit" else state
    target[key] = value
    with pytest.raises(ValueError):
        validate(s, state)


@pytest.mark.parametrize("index,kind", [(0, "station"), (0, "join"), (2, "position")])
@pytest.mark.parametrize("ordinal", [11, 750])
def test_a_second_location_cannot_win_by_source_order(index, kind, ordinal):
    s = moment(index=index)
    other = replace(_results(s, kind), ordinal=ordinal, xy=(5000, 5000))
    with pytest.raises(ValueError):
        read(s, results=(*world.results(s), other))


def test_new_serial_between_release_and_arrival_cannot_revive_the_target():
    s = moment(index=1)
    other = replace(_results(s, "impact"), ordinal=765, target=(341, 2), value=12, **_at(44, 8))
    assert _results(s, "launch").occurred < other.occurred < _results(s, "impact").occurred
    with pytest.raises(ValueError):
        read(s, 8, results=(*world.results(s), other))


def test_one_shot_cannot_be_the_lethal_witness_for_another_creep_too():
    s = moment(index=1)
    other = replace(_results(s, "lethal"), ordinal=765, target=(342, 1))
    with pytest.raises(ValueError):
        read(s, 8, results=(*world.results(s), other))


@pytest.mark.parametrize(
    "match,index,kind,action",
    [
        (401, 0, "close", False),
        (407, 0, "ally_left", False),
        (401, 1, "escape", False),
        (409, 3, "ally_left", False),
        (409, 5, "ally_left", False),
        (401, 7, "spend", False),
        (401, 7, "withdraw", True),
        (401, 7, "escape", False),
        (405, 7, "buyback", False),
    ],
)
def test_foreign_batch_cannot_certify_an_action_result_or_absence(match, index, kind, action):
    s = moment(match, index)
    changed = edit(s, kind, dict(batch=999), action=action)
    with pytest.raises(ValueError):
        read(s, **{"actions" if action else "results": changed})


def test_a_result_seal_does_not_close_the_command_log():
    s = moment(index=1)
    observed = status(s, 8, actions=())
    assert observed["cover_first"] == "unknown"
    assert observed["launch"] == observed["arrival"] == observed["credit"] == "yes"


@pytest.mark.parametrize("index", [3, 5])
@pytest.mark.parametrize("change", ["too_early", "wrong_place", "fast_walk"])
def test_impossible_arrivals_cannot_certify_participation(index, change):
    s = moment(406 if change == "fast_walk" else 401, index)
    if change == "wrong_place":
        fields = dict(xy=tuple(world.state(s)["xy"]))
    elif change == "fast_walk":
        fields = _at(s.second + 3)
    else:
        fields = _at(s.second + 2, 3)
    observed = status(s, 20, results=edit(s, "arrive", fields))
    assert observed["arrive"] == observed["participate"] == "unknown"


@pytest.mark.parametrize("index", [3, 5])
@pytest.mark.parametrize("left,expected", [(4, "no"), (12, "yes")])
def test_ally_exit_is_observed_even_when_it_does_not_precede_participation(index, left, expected):
    s = moment(index=index)
    other = _results(moment(409, index), "ally_left")
    record = replace(other, player=s.player, ordinal=701, **_at(s.second + left))
    observed = status(s, 20, results=(*world.results(s), record))
    assert observed["ally_left"] == observed["arrive"] == "yes"
    assert observed["participate"] == expected


@pytest.mark.parametrize("index", [3, 5])
@pytest.mark.parametrize(
    "example,kind", [(409, "ally_left"), (401, "objective_end"), (406, "fight_end")]
)
def test_a_pending_stop_cannot_be_treated_as_proof_of_a_live_fight(index, example, kind):
    s = moment(index=index)
    t = s.second
    late = replace(
        _results(moment(example, index), kind),
        player=s.player,
        ordinal=702,
        occurred=clock(t + 4),
        received=clock(t + 21),
        known=clock(t + 22),
    )
    rows = tuple(
        e
        for e in world.results(s)
        if e.kind != kind and (e.kind != "close" or e.occurred >= late.known)
    )
    first = read(s, 20, results=(*rows, late))
    last = read(s, 30, results=(*rows, late))
    assert not first["complete"] and last["complete"]
    assert late.id not in first["goals"]["participate"]["refs"]
    assert first["goals"]["participate"]["status"] == "unknown"
    assert last["goals"]["participate"]["status"] == "no"
    for window in (first, last):
        assert window["goals"]["arrive"]["status"] == "yes"
        assert window["goals"]["credit"]["status"] == "yes"


@pytest.mark.parametrize("index", [3, 5])
def test_interruption_after_an_already_closed_fight_does_not_erase_it(index):
    s = moment(index=index)
    t = s.second
    rows = tuple(e for e in world.results(s) if e.kind != "close" or e.occurred <= clock(t + 20))
    gap = Event(s.player, index, 703, 1, "gap", value=1, **_at(t + 22))
    early = read(s, 20, results=(*rows, gap))
    later = read(s, 30, results=(*rows, gap))
    assert early["complete"] and not later["complete"]
    assert early["goals"]["participate"]["status"] == "yes"
    assert later["goals"]["participate"]["status"] == "yes"


@pytest.mark.parametrize("target", [(290, 160), (291, 161)])
def test_home_defense_requires_the_designated_structure_and_generation(target):
    s = moment(410, 7)
    assert _results(s, "defend").target == (291, world.state(s)["batch"])
    assert status(s)["defend"] == "yes"
    with pytest.raises(ValueError):
        read(s, results=edit(s, "defend", dict(target=target)))


@pytest.mark.parametrize("change", ["site", "xy", "both"])
def test_a_siege_withdrawal_requires_the_marked_retreat_point(change):
    s = moment(index=7)
    assert status(s)["escape"] == "yes"
    changes = {}
    if change in ("site", "both"):
        changes["site"] = "high"
    if change in ("xy", "both"):
        changes["xy"] = tuple(world.state(s)["sites"]["high"])
    with pytest.raises(ValueError):
        read(s, actions=edit(s, "withdraw", changes, action=True))


def test_one_enemy_cannot_buy_back_twice_during_the_same_siege():
    s = moment(405, 7)
    first = _results(s, "buyback")
    assert first.target == (210, 5) and status(s)["buyback"] == "yes"
    second = replace(first, ordinal=704, **_at(first.occurred[0] + 1))
    with pytest.raises(ValueError):
        read(s, results=(*world.results(s), second))
