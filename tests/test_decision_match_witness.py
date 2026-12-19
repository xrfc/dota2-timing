"""A witness must belong to the correct entity and answer the actual question."""

import json
import shutil
import subprocess
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from dota_items.contracts.decision_match import clock
from dota_items.data.decision_match import windows
from dota_items.data.decision_match_continuity import history
from dota_items.workflow import decision_match_world as world
from dota_items.workflow.decision_match import MatchBook


def _start(t, match=401):
    return next(s for s in world.schedule() if s.player.match_id == match and s.second == t)


def _event(s, kind):
    return next(e for e in world.results(s) if e.index == s.index and e.kind == kind)


def _extra(s, kind, at, *, step=0, **fields):
    time = clock(at, step)
    return replace(_event(s, kind), ordinal=777, occurred=time, received=time, known=time, **fields)


def _report(s, rows):
    return windows(s, world.state(s), world.activity(s), tuple(rows))


def _proof(s, rows, span=30):
    return next(w["goals"] for w in _report(s, rows) if w["span"] == span)


def _invalid():
    opening = _start(18)
    wave = _start(46)
    hit = _start(41)
    for s, kinds, target in (
        (opening, {"opposing"}, (210, 5)),
        (wave, {"opposing", "payment"}, (342, 1)),  # the surviving first-wave enemy
        (wave, {"pulling"}, (200, 3)),
        (hit, {"impact"}, (210, 5)),
        (wave, {"join"}, (352, 2)),  # one soldier on both sides
    ):
        yield (
            s,
            tuple(
                replace(e, target=target) if e.kind in kinds and e.index == s.index else e
                for e in world.results(s)
            ),
        )
    prior = _extra(hit, "lethal", 45, step=1, value=15)
    yield hit, (*world.results(hit), prior)
    # A simultaneous new generation for the same slot must not leave a
    # confident single-target verdict just because another projectile ID fits.
    for kind in ("launch", "impact", "payment"):
        extra = replace(_event(hit, kind), ordinal=442, target=(341, 2), value=17)
        yield hit, (*world.results(hit), extra)


@pytest.mark.parametrize("s,rows", list(_invalid()))
def test_bind_creep_type_side_group_and_one_death(s, rows):
    with pytest.raises(ValueError):
        _report(s, rows)


def test_different_creeps_and_successors_remain_distinct():
    s = _start(41)
    second = _extra(s, "lethal", 45, step=1, value=15, target=(342, 1))
    assert _proof(s, (*world.results(s), second), 8)["credit"]["status"] == "yes"
    s = _start(46)
    replacement = [
        replace(e, target=(342, 2)) if e.kind in ("opposing", "payment") and e.index == 2 else e
        for e in world.results(s)
    ]
    assert _proof(s, replacement)["credit"]["status"] == "yes"


def test_spot_in_the_shared_ledger_survives_fog_without_revealing_current_position():
    book = MatchBook()
    rows = book.witnesses(book.freeze(409))
    latest = max(
        (e for e in rows[0][2]["events"] if e["kind"] == "spot"), key=lambda e: e["occurred"]
    )
    assert latest["occurred"] == latest["known"] == list(clock(30))
    for p, _, _ in rows[2:6]:
        assert p["state"]["seen"] == [
            dict(entity=latest["target"], at=latest["occurred"], xy=latest["xy"])
        ]
        assert not any(u["entity"] == latest["target"] for u in p["state"]["units"])
    assert not rows[6][0]["state"]["seen"]  # the gap before support is not reconstructed
    history(rows)


def test_previous_sighting_replaced_only_by_a_current_observation_or_later_record():
    book = MatchBook()
    rows = book.witnesses(book.freeze(401))
    visible = deepcopy(rows[:3])
    a = visible[-1][0]["state"]
    record = a["seen"].pop()
    with pytest.raises(ValueError):
        history(visible)
    a["units"].append(
        dict(entity=record["entity"], kind="hero", team=3, xy=record["xy"], hp=80, batch=None)
    )
    history(visible)
    distant = deepcopy(rows[6])
    distant[0]["state"]["seen"].clear()
    history([rows[0], distant])


def _meeting(s, ordinal, *, mixed=False):
    sign = 1 if s.player.observer_team == 2 else -1
    opening = s.topic == "opening"
    actor = "station" if opening else "position"
    x, y = (-440, -4300) if opening else (-250, -4260)
    extra = (20, -4300) if opening else (-290, -4200) if mixed else (-810, -4250)
    rows = []
    for e in world.results(s):
        if e.kind == actor and e.index == s.index:
            e = replace(e, xy=(x * sign, y * sign))
        if mixed and e.kind == "join" and e.index == s.index:
            e = replace(e, xy=(-450 * sign, -4200 * sign))
        rows.append(e)
    rows.append(
        replace(
            _event(s, "opposing"),
            ordinal=ordinal,
            target=(342, 1) if opening else (354, 2),
            xy=tuple(n * sign for n in extra),
        )
    )
    return tuple(reversed(rows))


@pytest.mark.parametrize("match", [401, 404])
@pytest.mark.parametrize("ordinal", [50, 801])
def test_same_tick_pairing_cannot_depend_on_ordinal_or_orientation(match, ordinal):
    first = _start(18, match)
    rows = _meeting(first, ordinal)
    contact = _proof(first, rows, 20)["contact"]
    # Only the newly observed enemy is within reach: distances 460 vs >535.
    assert contact["status"] == "yes" and rows[0].id in contact["refs"]
    assert contact["refs"][-1] == _event(first, "station").id
    wave = _start(46, match)
    rows = _meeting(wave, ordinal)
    proof = _proof(wave, rows)
    for name in ("reach", "credit"):
        assert proof[name]["status"] == "yes"
        assert _event(wave, "opposing").id in proof[name]["refs"]
    assert proof["reach"]["refs"][-1] == _event(wave, "position").id
    assert proof["credit"]["refs"][-1] == _event(wave, "payment").id
    mixed = _proof(wave, _meeting(wave, ordinal, mixed=True))
    assert mixed["shift"]["status"] == "unknown"
    assert mixed["reach"]["status"] == mixed["credit"]["status"] == "yes"


def test_same_frame_other_generation_still_conflicts():
    s = _start(46)
    rows = _meeting(s, 50)
    reused = replace(rows[0], target=(352, 3))
    for goal in ("reach", "shift", "credit"):
        assert _proof(s, (reused, *rows[1:]))[goal]["status"] == "conflict"


@pytest.mark.parametrize("ordinal", [50, 801])
def test_two_members_two_payments_and_dispute_on_only_one_member(ordinal):
    s = _start(46)
    extra, *rows = _meeting(s, ordinal)
    income = _event(s, "payment")
    another = replace(income, target=extra.target, ordinal=441)
    rows.extend((extra, another))
    assert _proof(s, rows)["credit"]["status"] == "yes"
    rows.append(replace(income, ordinal=442))
    paid = _proof(s, rows)["credit"]
    assert paid["status"] == "yes" and paid["refs"][-1] == another.id
    rows.append(replace(another, ordinal=443))
    assert _proof(s, rows)["credit"]["status"] == "conflict"


def _shared(ordinal):
    # A single pair of new facts enters every overlapping window, including
    # those whose own primary question is the earlier bow shot.
    edits = {}
    additions = []
    for t in (18, 46):
        s = _start(t)
        extra, *rows = _meeting(s, ordinal)
        edits.update((e.id, e) for e in rows if e.index == s.index)
        additions.append(extra)

    def read(start):
        rows = [edits.get(e.id, e) for e in world.results(start)]
        for e in additions:
            if clock(start.second) < e.occurred <= e.known <= clock(start.second + 30):
                rows.append(e)
        return tuple(rows)

    book = MatchBook(
        SimpleNamespace(
            schedule=world.schedule, state=world.state, activity=world.activity, results=read
        )
    )
    return book.witnesses(book.freeze(401))


def test_overlapping_views_share_results_despite_ordinal_permutation():
    for ordinal in (50, 801):
        shared = _shared(ordinal)
        for p, _, o in shared[:6]:
            outcomes = o["windows"][-1]["goals"]
            goals = {
                "opening": ("contact",),
                "hit": ("credit",),
                "wave": ("reach", "credit"),
            }[p["item"]["topic"]]
            assert all(outcomes[k]["status"] == "yes" for k in goals)
            assert any(e["id"].endswith(f".{ordinal:04}") for e in o["events"])


CASES = [
    (401, 188, "damage", 7, 0, "participate"),
    (401, 1140, "damage", 5, 12, "participate"),
    (401, 188, "channel", 1, None, "channel"),
    (401, 1140, "arrive", 3, None, "arrive"),
    (401, 2290, "contact", 4, 0, "contact"),
    (410, 2290, "defend", 7, 0, "defend"),
    (401, 2290, "spend", 5, 0, "spend"),
    (401, 2290, "escape", 6, None, "escape"),
    (401, 41, "launch", 3, 18, "credit"),
    (401, 46, "neutral", 5, None, "fight"),
]


@pytest.mark.parametrize("match,t,kind,offset,value,goal", CASES)
def test_earlier_nonqualifying_observation_does_not_mask_a_later_witness(
    match, t, kind, offset, value, goal
):
    s = _start(t, match)
    first = _extra(s, kind, t + offset, value=value)
    rows = (*world.results(s), first)
    proof = _proof(s, rows)[goal]
    assert proof["status"] == "yes"
    assert _event(s, kind).id in proof["refs"]
    assert first.id not in proof["refs"]
    without = [e for e in rows if e.id != _event(s, kind).id]
    assert _proof(s, without)[goal]["status"] != "yes"


def test_independent_consumer_checks_raw_witnesses_without_a_service():
    node = shutil.which("node")
    if node is None:
        pytest.skip("JS consumer requires Node.js")
    book = MatchBook()
    valid = []
    invalid = []

    def example(s, rows, expected=None):
        frozen = [r for r in book.freeze(s.player.match_id) if r[0].selection == s]
        p, a, o = book.witnesses(frozen)[0]
        o["events"] = [e.wire() for e in sorted(rows, key=lambda e: (e.known, e.occurred, e.id))]
        if expected is None:
            invalid.append([p, a, o])
        else:
            o["windows"] = _report(s, rows)
            valid.append([p, a, o, expected])

    for s, rows in _invalid():
        example(s, rows)
    for m in (401, 404):
        for ordinal in (50, 801):
            s = _start(18, m)
            example(s, _meeting(s, ordinal), dict(contact="yes"))
            s = _start(46, m)
            example(s, _meeting(s, ordinal), dict(credit="yes", reach="yes"))
            example(
                s,
                _meeting(s, ordinal, mixed=True),
                dict(credit="yes", reach="yes", shift="unknown"),
            )
    for m, t, kind, offset, value, goal in CASES:
        s = _start(t, m)
        example(s, (*world.results(s), _extra(s, kind, t + offset, value=value)), {goal: "yes"})
    wave = _start(46)
    extra, *rows = _meeting(wave, 801)
    paid = _event(wave, "payment")
    rows.extend(
        (extra, replace(paid, target=extra.target, ordinal=441), replace(paid, ordinal=442))
    )
    example(wave, rows, dict(credit="yes"))
    example(wave, (*rows, replace(paid, target=extra.target, ordinal=443)), dict(credit="conflict"))
    for s, rows, goal, _, _ in _relabelled_payments():
        example(s, rows, {goal: "conflict"})
    hit = _start(41)
    visible, pending = _payment_delay(hit)
    example(hit, visible, dict(credit="yes"))
    example(hit, (*visible, pending), dict(credit="conflict"))
    groups = [_shared(50), _shared(801), book.witnesses(book.freeze(409))]
    subprocess.run(
        [node, Path(__file__).with_name("decision_match_witness.cjs")],
        input=json.dumps(dict(valid=valid, invalid=invalid, groups=groups)).encode(),
        check=True,
        timeout=30,
    )


def _relabelled_payments():
    # Amounts stay on the ledger. Changing an attached site, cohort or time
    # cannot turn two payments for one victim into a unique attribution.
    for second, where, changed in (
        (41, "front", {"batch": 22}),
        (46, "lane", {"site": "front"}),
        (46, "lane", {"occurred": clock(63)}),
        (715, "camp", {"batch": 10}),
        (715, "lane", {"batch": 102}),
        (1140, "support", {"site": "objective"}),
    ):
        s = _start(second)
        original = world.results(s)
        payment = next(e for e in original if e.kind == "payment" and e.site == where)
        extra = replace(payment, value=12, ordinal=919, **changed)
        yield s, (*original, extra), "catch" if second == 715 else "credit", payment, extra


@pytest.mark.parametrize("s,rows,goal,payment,extra", list(_relabelled_payments()))
def test_one_victim_cannot_be_paid_twice_under_different_labels(s, rows, goal, payment, extra):
    original = _report(s, world.results(s))[-1]
    assert original["goals"][goal]["status"] == "yes"
    for order in (rows, reversed(rows)):
        final = _report(s, order)[-1]
        assert final["cash"] == original["cash"] + 12
        proof = final["goals"][goal]
        assert proof["status"] == "conflict"
        assert set(proof["refs"]) == {payment.id, extra.id}


def _payment_delay(s):
    original = _event(s, "payment")
    duplicate = replace(original, value=12, ordinal=918, known=clock(s.second + 8, 1))
    visible = tuple(
        e
        for e in world.results(s)
        if e.kind != "close" or e.index != s.index or e.occurred > duplicate.known
    )
    return visible, duplicate


def test_late_duplicate_requires_evidence_covering_the_shot_before_claiming_uniqueness():
    s = _start(41)
    visible, duplicate = _payment_delay(s)
    delayed = _report(s, (*visible, duplicate))
    early = delayed[1]
    assert early == _report(s, visible)[1]  # No hindsight from the late duplicate.
    assert early["span"] == 8 and not early["complete"] and early["cash"] == 41
    assert early["goals"]["arrival"]["status"] == "yes"
    assert early["goals"]["credit"]["status"] == "unknown"
    assert delayed[2]["goals"]["credit"]["status"] == "conflict" and delayed[2]["cash"] == 53
    assert _report(s, visible)[2]["goals"]["credit"]["status"] == "yes"
