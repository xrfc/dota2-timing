"""A release, a credited target and a balanced amount are three distinct facts."""

from dataclasses import replace
from itertools import product

import pytest
from test_decision_service import request, ticket

from dota_items.contracts.decision_case import Target
from dota_items.contracts.decision_trace import DecisionCase, Moment
from dota_items.data.attack_credit import NeutralOrigin, Origin, Stamp, Strike, Unit, review
from dota_items.data.decision_case import action_view, outcome_view
from dota_items.data.decision_income import neutral_income
from dota_items.storage import json_bytes
from dota_items.workflow import decision_demo as demo
from dota_items.workflow.decision_case import DecisionBook

SELECTED = next(s for s in demo.schedule() if s.second == 864)
POINT, ACTION, RESULTS = (
    reader(SELECTED) for reader in (demo.observation, demo.activity, demo.results)
)
FIRST, SECOND, THIRD = ACTION.trace.signals
RECORDS = RESULTS.neutral_records
A, B = FIRST.target, THIRD.target
OTHER = Target((90, 8), 2, "hero")
ENEMY = Target((91, 8), 3, "hero")


def proof(action=ACTION, results=RESULTS):
    return neutral_income(DecisionCase(POINT, action, results))


def changed(records=RECORDS, **kwargs):
    return replace(RESULTS, neutral_records=tuple(records), **kwargs)


def change(key, **updates):
    return changed(replace(r, **updates) if r.id == key else r for r in RECORDS)


def activity(*signals):
    return replace(ACTION, trace=replace(ACTION.trace, signals=signals))


def contested_results():
    # Two players have a local attack number 2. The selected player's shot is
    # the only one we observed directly, and is not the enemy's lethal hit.
    competing = replace(
        RECORDS[1],
        id=30,
        at=replace(RECORDS[1].at, tick=RECORDS[1].at.tick - 1, net_tick=RECORDS[1].at.net_tick - 1),
        elapsed=55,
    )
    rows = [
        replace(r, hero=ENEMY, slot=128 if r.id == 14 else None) if r.id in (12, 14) else r
        for r in RECORDS
        if r.id != 15
    ]
    yield changed([*rows, competing], neutral_intervals=RESULTS.neutral_intervals[1:])
    # Both independent receipts land within one second on different ticks.
    paid = RECORDS[-1]
    for delta in (1, 0):
        stamp = replace(paid.at, tick=paid.at.tick + delta, net_tick=paid.at.net_tick + delta)
        later = RESULTS.neutral_intervals[-1]
        receipt = later.receipts[0]
        receipts = (
            (receipt, replace(receipt, received=stamp, gold=26))
            if delta
            else (replace(receipt, gold=44),)
        )
        ledger = replace(later, gold_before=380, receipts=receipts)
        available = tuple(r for r in RECORDS if r.id != 15)
        full = replace(RECORDS[4], at=stamp, elapsed=paid.elapsed + delta, ordinal=1)
        yield changed((*available, full), neutral_intervals=(ledger,))
        yield changed(available, neutral_intervals=(ledger,))


def test_contested_credit_and_different_receipts_inside_one_second():
    combat, exact, partial, together, incomplete = contested_results()
    victim, other = proof(results=combat)["targets"]
    assert victim["balance"] == "other_player"
    assert victim["lethal_sequence"] is victim["credited_sequence"] is victim["gold"] is None
    assert other["gold"] == 18
    for result in (exact, together):
        assert [t["gold"] for t in proof(results=result)["targets"]] == [26, 18]
    assert [t["gold"] for t in proof(results=partial)["targets"]] == [None, 18]
    assert [t["balance"] for t in proof(results=incomplete)["targets"]] == [
        "missing_payment",
        "packet_mismatch",
    ]
    counter = replace(partial.neutral_intervals[0], gold_before=379)
    assert (
        proof(results=replace(partial, neutral_intervals=(counter,)))["targets"][1]["balance"]
        == "counter_mismatch"
    )


def test_no_ambiguous_recipient_or_missing_parent_identity():
    def edit(updates, remove=()):
        return changed(replace(r, **updates.get(r.id, {})) for r in RECORDS if r.id not in remove)

    for updates in (
        {
            14: dict(hero=OTHER, slot=1, at=RECORDS[-2].at, elapsed=103, ordinal=1),
            18: dict(hero=replace(OTHER, entity=(92, 9)), slot=1),
        },
        {12: dict(parent=99), 16: dict(parent=99, cause="attack")},
        {13: dict(parent=23), 19: dict(parent=23)},
        {12: dict(hero=replace(OTHER, entity=(POINT.actor.entity[0], 999)))},
    ):
        with pytest.raises(ValueError):
            proof(results=edit(updates, (15, 19) if 14 in updates else ()))
    different = edit({12: dict(parent=99), 16: dict(hero=OTHER, parent=99, cause="attack")})
    assert all(t["lethal_sequence"] is None for t in proof(results=different)["targets"])


def test_distinct_denominators_and_no_double_count_in_old_windows():
    bound = DecisionCase(POINT, ACTION, RESULTS)
    result = outcome_view(bound)
    evidence = result["attack_income"]
    assert evidence["schema"] == "synthetic-attack-income/1"
    assert (
        len([e for e in action_view(DecisionCase(POINT, ACTION))["events"] if "attack" in e]) == 3
    )
    assert evidence["targets"] == [
        dict(
            death_id=13,
            credit_id=14,
            payment_id=15,
            balance="matched",
            gold=26,
            lethal_sequence=2,
            credited_sequence=2,
        ),
        dict(
            death_id=17,
            credit_id=18,
            payment_id=19,
            balance="matched",
            gold=18,
            lethal_sequence=None,
            credited_sequence=None,
        ),
    ]
    assert all(w["amounts"]["neutral_gold"]["value"] is None for w in result["windows"])
    assert not any(e["kind"] in ("camp_clear", "neutral_gold") for e in result["events"])
    assert proof(results=changed(reversed(RECORDS))) == evidence
    assert proof(replace(ACTION, order=None)) == evidence


def test_every_subset_of_independent_witnesses_and_controls():
    # Keep the other victim, last-hit increment, attack order & GOLD balance.
    # Removing a source cannot promote other attacks. Unknown remains distinct from zero.
    for shot, hit, death, award, paid, total, ref in product((False, True), repeat=7):
        action = activity(FIRST, *([SECOND] if shot else []), THIRD)
        include = {12: hit, 13: death, 14: award, 15: paid}
        rows = [
            replace(r, parent=None) if r.id == 12 and not ref else r
            for r in RECORDS
            if include.get(r.id, True)
        ]
        result = changed(rows, neutral_intervals=RESULTS.neutral_intervals if total else ())
        targets = proof(action, result)["targets"]
        assert len(targets) == 1 + int(death)
        assert targets[-1]["credited_sequence"] is targets[-1]["lethal_sequence"] is None
        assert targets[-1]["gold"] == (18 if total else None)
        if death:
            assert targets[0]["lethal_sequence"] == (2 if shot and hit and ref else None)
            assert targets[0]["credited_sequence"] == (
                2 if shot and hit and award and ref else None
            )
            assert targets[0]["gold"] == (26 if award and paid and total else None)


def test_sorted_individually_valid_simulation_stamps_can_conflict_only_at_reveal():
    # The third release needs a phase >= 18. The receipt at elapsed 58 allows at most 1.
    action = activity(
        FIRST,
        replace(SECOND, attack=replace(SECOND.attack, elapsed=39)),
        replace(THIRD, attack=replace(THIRD.attack, elapsed=72)),
    )
    action_view(DecisionCase(POINT, action))
    proof(None)
    with pytest.raises(ValueError, match="game seconds"):
        proof(action)


def test_unsafe_packet_total_rejected_before_rounding_in_browser():
    other = replace(RECORDS[4], id=42, ordinal=1, parent=None, target=None, amount=2**53 - 1)
    with pytest.raises(ValueError, match="packet total"):
        proof(results=changed((*RECORDS, other)))


def test_ordinal_links_survive_pauses_and_repeated_targeting():
    early = replace(
        FIRST,
        occurred=SECOND.occurred,
        known=SECOND.known,
        attack=replace(FIRST.attack, elapsed=SECOND.attack.elapsed),
    )
    late = replace(SECOND, ordinal=1)
    # Earlier damage is not a witness in this deliberately simultaneous example.
    variant = changed(RECORDS[1:])
    assert proof(activity(early, late, THIRD), variant)["targets"][0]["credited_sequence"] == 2
    paused = change(13, elapsed=56)
    assert proof(results=paused)["targets"][0]["credited_sequence"] == 2
    # A network tick is not a simulation clock.
    frozen = changed(replace(r, elapsed=47) if 12 <= r.id <= 15 else r for r in RECORDS)
    assert proof(results=frozen)["targets"][0]["credited_sequence"] == 2
    assert proof(results=change(12, parent=1))["targets"][0]["credited_sequence"] == 1


def test_release_alone_spell_different_attacker_and_different_credit():
    assert "attack_income" not in outcome_view(DecisionCase(POINT, ACTION, None))
    for source in (None, activity(FIRST), activity(replace(SECOND, attack=None))):
        first = proof(source)["targets"][0]
        assert first["gold"] == 26 and first["credited_sequence"] is None
    for result in (
        change(12, cause="spell", parent=None),
        change(12, hero=OTHER),
        change(12, parent=99),
        change(13, parent=None),
        change(13, parent=999),
        change(12, parent=None, cause=None),
    ):
        first = proof(results=result)["targets"][0]
        assert first["credited_sequence"] is None and first["gold"] == 26
    ally = changed(
        replace(r, hero=OTHER, slot=1) if r.id == 14 else r for r in RECORDS if r.id != 15
    )
    first = proof(results=ally)["targets"][0]
    assert first["credited_sequence"] is first["gold"] is None
    assert first["balance"] == "other_player"
    assert first["lethal_sequence"] == 2
    assert all(w["linked_gold"] is None for w in proof(results=ally)["windows"])
    # A receipt naming a missing credit is insufficient even though its amount
    # agrees and the damage log identifies exactly which of two attacks killed A.
    missing = proof(results=changed(r for r in RECORDS if r.id != 14))
    victim = missing["targets"][0]
    assert victim["lethal_sequence"] == 2 and victim["balance"] == "missing_credit"
    assert victim["credited_sequence"] is victim["gold"] is None
    assert missing["windows"][0] == dict(span=6, confirmed_gold=18, linked_gold=None)


def test_two_independent_payments_in_one_tick_must_balance_in_full():
    initial, later = RESULTS.neutral_intervals
    extra = replace(RECORDS[4], id=28, ordinal=1, amount=6, parent=None, target=None)
    split = changed((*RECORDS, extra))
    assert proof(results=split)["targets"][0]["balance"] == "packet_mismatch"
    total = replace(initial, gold_before=374, receipts=(replace(initial.receipts[0], gold=32),))
    result = replace(split, neutral_intervals=(total, later))
    first = proof(results=result)["targets"][0]
    assert first["gold"] == 26 and first["credited_sequence"] == 2
    for before, reason in [(None, "missing_counter"), (375, "counter_mismatch")]:
        late = replace(result, neutral_intervals=(replace(total, gold_before=before), later))
        row = proof(results=late)["targets"][0]
        assert row["credited_sequence"] == 2 and row["gold"] is None and row["balance"] == reason
    same_gold = change(15, parent=None, target=None)
    assert proof(results=same_gold)["targets"][0]["balance"] == "missing_payment"
    assert proof(results=change(15, parent=77))["targets"][0]["balance"] == "missing_payment"
    wrong_at = change(
        15, at=replace(extra.at, tick=extra.at.tick + 1, net_tick=extra.at.net_tick + 1)
    )
    assert proof(results=wrong_at)["targets"][0]["balance"] == "packet_mismatch"


def delayed_payment():
    # The next tick-start is required even when the GOLD receipt arrives exactly at 14:30.
    left, right = (Moment.at(RESULTS.trace.frames[i].actor) for i in (6, 7))
    old, end = RESULTS.neutral_intervals
    later = replace(end, start=left, end=right, receipts=(replace(end.receipts[0], received=left),))
    records = (*RECORDS[:-1], replace(RECORDS[-1], at=left, elapsed=180))
    return changed(records, neutral_intervals=(old, later))


def test_income_subtotals_are_available_only_after_the_right_boundary():
    assert proof()["windows"] == [
        dict(span=h, confirmed_gold=44, linked_gold=26) for h in (6, 8, 20, 30)
    ]
    late = delayed_payment()
    short, longer = proof(results=late)["windows"][:2]
    assert short == dict(span=6, confirmed_gold=26, linked_gold=26)
    assert longer == dict(span=8, confirmed_gold=44, linked_gold=26)
    assert proof(None)["windows"][0] == dict(span=6, confirmed_gold=44, linked_gold=None)
    previous = proof(results=changed(RECORDS[:-1]))["windows"][0]
    assert previous == short
    end = Moment.at(RESULTS.trace.frames[6].actor)
    later = replace(end, tick=end.tick + 1, net_tick=end.net_tick + 1)
    on_time = activity(FIRST, THIRD, replace(SECOND, known=end))
    delayed = activity(FIRST, THIRD, replace(SECOND, known=later))
    assert proof(on_time)["windows"][0]["linked_gold"] == 26
    assert proof(delayed)["windows"][0]["linked_gold"] is None
    assert proof(delayed)["windows"][1]["linked_gold"] == 26


def test_carrying_receipt_to_next_sample_cannot_borrow_previous_balance():
    later = RESULTS.neutral_intervals[0].end
    row = proof(results=change(15, at=later, elapsed=60))["targets"][0]
    assert (
        row["balance"] == "missing_interval"
        and row["gold"] is None
        and row["credited_sequence"] == 2
    )


def with_sighting(trace, index, target):
    visible = next(u for u in POINT.units if u.target == A)
    sample = trace.frames[index]
    units = tuple(
        sorted((*sample.units, replace(visible, target=target)), key=lambda u: u.target.entity)
    )
    after = replace(sample, units=units)
    return replace(trace, frames=trace.frames[:index] + (after,) + trace.frames[index + 1 :])


def test_living_target_after_its_death_is_a_conflict_even_in_the_longer_layer():
    # Only compare independent layers on reveal. The activity alone has no death evidence.
    extra = replace(ACTION, trace=with_sighting(ACTION.trace, 7, A))
    action_view(DecisionCase(POINT, extra))
    short = replace(RESULTS, trace=replace(RESULTS.trace, frames=RESULTS.trace.frames[:5]))
    with pytest.raises(ValueError, match="living"):
        proof(extra, short)
    with pytest.raises(ValueError, match="living"):
        replace(RESULTS, trace=with_sighting(RESULTS.trace, 15, A))
    next_one = replace(A, entity=(A.entity[0], A.entity[1] + 1))
    valid = replace(RESULTS, trace=with_sighting(RESULTS.trace, 15, next_one))
    assert proof(results=valid) == proof()


def test_tick_start_observation_can_precede_death_in_the_same_receive_tick():
    frame = RESULTS.trace.frames[2]
    death = replace(RECORDS[2], at=Moment.at(frame.actor), elapsed=60)
    result = changed((*RECORDS[:2], death), trace=with_sighting(RESULTS.trace, 2, A))
    assert proof(None, result)["targets"][0]["balance"] == "missing_credit"


def test_unseen_at_release_or_conflicting_credit_identity():
    hidden = replace(THIRD, target=replace(B, entity=(899, 8)))
    with pytest.raises(ValueError):
        activity(FIRST, SECOND, hidden)
    # An observed second neutral cannot act as a hero, even when all
    # independent records of its own death are missing.
    with pytest.raises(ValueError, match="observed unit"):
        impersonator = replace(OTHER, entity=B.entity)
        proof(None, changed((replace(RECORDS[0], hero=impersonator),)))
    # Different serials cannot turn one live index into a hero and a neutral on the same record.
    with pytest.raises(ValueError):
        hero = replace(OTHER, entity=(A.entity[0], 92))
        award = replace(RECORDS[3], hero=hero, slot=1)
        proof(results=changed((*RECORDS[:3], award)))


def test_different_generation_is_not_the_old_victim():
    other = replace(A, entity=(A.entity[0], A.entity[1] + 1))
    unpaired = changed(
        replace(r, target=other) if 13 <= r.id <= 15 else r for r in RECORDS if r.id != 12
    )
    first = proof(results=unpaired)["targets"][0]
    assert first["credited_sequence"] is None and first["gold"] == 26
    with pytest.raises(ValueError):
        proof(results=change(12, target=other))


def test_neutral_scope_cannot_change_the_old_lane_protocol():
    hero = Unit(100, 7, 2, "hero")
    lane = Origin(POINT.case_id, SELECTED.player, hero, Stamp(1, 0))
    neutral = NeutralOrigin(POINT.case_id, SELECTED.player, hero, Stamp(1, 0))
    assert lane.binding != neutral.binding
    target = Unit(411, 5, 4, "neutral")
    strike = Strike(neutral.binding, hero, target, 21, "melee", start=Stamp(2, 1))
    assert review(neutral, strikes=(strike,))["counts"]["player_projectile_releases"] == 0
    for origin, shot in (
        (lane, strike),
        (lane, replace(strike, binding=lane.binding)),
        (neutral, replace(strike, target=Unit(411, 5, 3, "lane"))),
    ):
        with pytest.raises(ValueError):
            review(origin, strikes=(shot,))


@pytest.mark.parametrize(
    "key, updates",
    [
        (12, dict(parent=True)),
        (12, dict(ordinal=-1)),
        (12, dict(elapsed=False)),
        (12, dict(id=15)),
        (12, dict(id=2**53)),
        (12, dict(case_id="a" * 64)),
        (12, dict(hero=None)),
        (12, dict(target=B)),
        (12, dict(hero=A)),
        (12, dict(amount=0)),
        (12, dict(amount=3.5)),
        (12, dict(amount=2**53)),
        (12, dict(cause="spell")),
        (12, dict(cause=None)),
        (12, dict(cause="normal")),
        (12, dict(at=Moment.at(POINT.actor))),
        (12, dict(at=SECOND.occurred, elapsed=47)),
        (12, dict(at=replace(RECORDS[1].at, net_tick=RECORDS[1].at.net_tick + 1))),
        (13, dict(elapsed=57)),
        (13, dict(ordinal=0)),
        (13, dict(hero=OTHER)),
        (13, dict(amount=5)),
        (13, dict(parent=11)),
        (13, dict(parent=14)),
        (13, dict(parent=16)),
        (13, dict(target=None)),
        (13, dict(target=B)),
        (14, dict(parent=None)),
        (14, dict(parent=15)),
        (14, dict(slot=128)),
        (14, dict(slot=1)),
        (14, dict(slot=True)),
        (14, dict(hero=OTHER)),
        (14, dict(cause="attack")),
        (15, dict(parent=18)),
        (15, dict(parent=13)),
        (15, dict(target=B)),
        (15, dict(target=None)),
        (15, dict(parent=None)),
        (15, dict(slot=1)),
        (15, dict(hero=OTHER, slot=1)),
        (15, dict(at=RECORDS[3].at, ordinal=1, elapsed=57, amount=False)),
        (15, dict(elapsed=56)),
        (15, dict(kind="benefit")),
    ],
)
def test_refuse_inconsistent_chain(key, updates):
    with pytest.raises(ValueError):
        proof(results=change(key, **updates))


@pytest.mark.parametrize(
    "updates",
    [
        dict(case_id="c" * 64),
        dict(sequence=1),
        dict(sequence=True),
        dict(sequence=2**53),
        dict(elapsed=-1),
        dict(elapsed=1),
        dict(elapsed=57),
        dict(method="animation"),
    ],
)
def test_invalid_attack_identity_or_time(updates):
    with pytest.raises(ValueError):
        proof(activity(FIRST, replace(SECOND, attack=replace(SECOND.attack, **updates)), THIRD))


def test_duplicate_payment_and_unknown_parent_never_claim_the_same_credit():
    extra = replace(RECORDS[4], id=466, ordinal=1)
    with pytest.raises(ValueError):
        proof(results=changed((*RECORDS, extra)))
    with pytest.raises(ValueError):
        proof(results=changed((*RECORDS, replace(RECORDS[3], id=456, ordinal=1))))
    with pytest.raises(ValueError):
        proof(results=changed((*RECORDS, replace(RECORDS[2], id=453, ordinal=2, parent=None))))
    with pytest.raises(ValueError):
        change(13, target=Target(POINT.actor.entity, 4, "neutral"))


def test_different_sources_and_absent_payload_cannot_modify_blind_or_action_bytes():
    def read(results):
        book = DecisionBook((SELECTED,), demo.observation, demo.activity, lambda _: results)
        req = request(book)
        point, token = book.reveal("observation", req)
        action, token = book.reveal("action", ticket(point, token, req))
        end, _ = book.reveal("outcome", ticket(action, token, req))
        return json_bytes([book.catalog(), point, action]), end

    raw, main = read(RESULTS)
    for variation in (
        None,
        changed(()),
        change(12, cause="spell", parent=None),
        change(15, amount=1),
    ):
        layers, after = read(variation)
        assert raw == layers and after != main
    assert b'"attack_income"' not in raw and b'"neutral_records"' not in raw
    before = demo.observation(SELECTED)
    assert before.case_id == POINT.case_id
    with pytest.raises(ValueError):
        replace(SELECTED.player, build=7011)
    changed_player = replace(SELECTED.player, source_identity="a" * 64)
    foreign = replace(SELECTED, player=changed_player)
    with pytest.raises(ValueError):
        DecisionCase(demo.observation(foreign), ACTION, RESULTS)


def test_failed_final_proof_cannot_spend_ticket_or_replace_action():
    callbacks = iter((change(13, parent=15), RESULTS))
    book = DecisionBook((SELECTED,), demo.observation, demo.activity, lambda _: next(callbacks))
    req = request(book)
    obs, t = book.reveal("observation", req)
    stage, t = book.reveal("action", ticket(obs, t, req))
    req = ticket(stage, t, req)
    with pytest.raises(ValueError):
        book.reveal("outcome", req)
    result, t = book.reveal("outcome", req)
    assert t is None and result["attack_income"] == proof()


def conflicting_payment(delta=1, *, target=A):
    original = RECORDS[4]
    at = replace(
        original.at,
        second=original.at.second + (delta >= 2),
        tick=original.at.tick + delta,
        net_tick=original.at.net_tick + delta,
    )
    extra = replace(
        original,
        id=640,
        parent=650,
        target=target,
        at=at,
        elapsed=original.elapsed + delta,
        ordinal=1,
    )
    return changed((*RECORDS, extra))


@pytest.mark.parametrize("delta", [0, 1, 2])
def test_orphan_payment_to_the_same_target_prevents_any_per_victim_amount(delta):
    conflict = conflicting_payment(delta)
    actual = proof(results=conflict)
    assert len(actual["records"]) == len(RECORDS) + 1
    a, b = actual["targets"]
    assert a == dict(
        credited_sequence=2,
        lethal_sequence=2,
        credit_id=14,
        death_id=13,
        payment_id=None,
        gold=None,
        balance="ambiguous_payment",
    )
    assert b["gold"] == 18 and b["balance"] == "matched"
    assert all(w["confirmed_gold"] == 18 and w["linked_gold"] is None for w in actual["windows"])
    assert proof(results=changed(reversed(conflict.neutral_records))) == actual


def test_independent_incarnation_is_not_a_second_claim_on_this_victim():
    separate = conflicting_payment(target=replace(A, entity=(A.entity[0], A.entity[1] + 1)))
    assert proof(results=separate)["targets"] == proof()["targets"]


def conflicting_credit(*, parent=13, claimant=OTHER, slot=1):
    extra = replace(RECORDS[3], id=538, ordinal=1, parent=parent, hero=claimant, slot=slot)
    return changed((*RECORDS, extra))


@pytest.mark.parametrize("parent", [13, 997])
def test_mutually_exclusive_owners_leave_the_lethal_hit_but_no_credited_shot(parent):
    result = conflicting_credit(parent=parent)
    rows = proof(results=result)
    assert rows["targets"][0] == dict(
        death_id=13,
        lethal_sequence=2,
        credit_id=None,
        credited_sequence=None,
        payment_id=None,
        gold=None,
        balance="ambiguous_credit",
    )
    assert rows["targets"][1]["gold"] == 18
    assert len(rows["records"]) == len(RECORDS) + 1
    assert rows == proof(results=changed(reversed(result.neutral_records)))
    assert all(w["confirmed_gold"] == 18 and w["linked_gold"] is None for w in rows["windows"])
    with pytest.raises(ValueError):
        proof(results=conflicting_credit(slot=0))
    with pytest.raises(ValueError):
        proof(results=conflicting_credit(parent=17))
