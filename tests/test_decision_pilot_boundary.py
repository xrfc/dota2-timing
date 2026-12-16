"""Synthetic-only integrity, projection and all-or-nothing delivery regressions."""

import json
import subprocess
import sys
import traceback
from collections import defaultdict
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import pytest
from test_decision_pilot import REPORT, forbidden
from test_review_casebook import cli

from dota_items.contracts.decision_pilot import require_prefix
from dota_items.data import decision_pilot as data
from dota_items.workflow import decision_pilot as pilot

# Independent normalized window seals for two controlled one-field edits. An
# observation may stay identical, yet the original integrity pin must reject it.
MANA_EDIT = "f595fdb526333c0a628a8d60c0c3f37ebc7cc906f622d7aeb5c760c3aaaef341"
DELAYED_BALANCE = "22ad63475a62c8872a2df68ceec3b4c7c28a7147e360520c56c80a5e687eae4e"


class Guard(dict):
    """Reject reading a forbidden value or copying the whole input."""

    def __init__(self, row, *banned):
        super().__init__(row)
        self.banned = frozenset(banned)

    def __getitem__(self, key):
        if key in self.banned:
            forbidden()
        return super().__getitem__(key)

    def get(self, key, default=None):
        return self[key] if key in self else default

    def items(self):
        forbidden()

    __iter__ = keys = values = copy = items


def fixture():
    c, m, r, frames = pilot.rehearsal_source(100)
    players = pilot.bound_players(c, m, r, pilot.SLOTS)
    return players, list(frames), c["events"], c["parser_evidence"]["post_game_tick"]


@pytest.mark.parametrize("mana", [200, -1, None, object()])
def test_project_before_the_generic_hero_converters(mana):
    players, frames, _, _ = fixture()
    frame = frames[625]
    hero = frame["heroes"][0]
    hero["mana"] = mana
    points = defaultdict(dict)
    (projected,) = data._observations(players, [frame], points)
    assert points[0][625].actor.mana is None
    assert points[0][625].actor.last_hits == 0
    assert "mana" not in projected["heroes"][0]
    assert hero["mana"] is mana


def test_forbidden_nested_fields_and_nonvisible_units_are_never_read():
    players, frames, _, _ = fixture()
    frame = frames[625]
    hero = frame["heroes"][0]
    hero["counters"] = Guard(dict(hero["counters"], private=1), "private")
    hero["observer_evidence"] = Guard(dict(hero["observer_evidence"], private=1), "private")
    hero["visibility"] = Guard(dict(hero["visibility"], private=1), "private")
    frame["heroes"][0] = Guard(
        dict(hero, account=111, readiness={}, equipped_slots=["private"]),
        "mana",
        "account",
        "readiness",
        "equipped_slots",
    )
    frame["heroes"][1] = Guard(
        dict(frame["heroes"][1], visibility=dict(radiant="unknown", dire="hidden")),
        "entity_index",
        "observer_evidence",
        "health",
        "counters",
        "x",
        "y",
    )
    unit = frame["units"][0]
    unit["visibility"]["dire"] = "hidden"
    frame["units"][0] = Guard(dict(unit, observed_wave_member=True), "observed_wave_member")
    frame["units"].append(
        Guard(dict(unit, visibility={}), "team", "class_name", "health", "x", "y")
    )
    points = defaultdict(dict)
    (projected,) = data._observations(players, [frame], points)
    assert points[0][625].focus.entity == (501, 1)
    assert points[128][625].focus is None
    assert not any(u.target.entity == (501, 1) for u in points[128][625].units)
    assert points[1][625].actor.status == "visibility_unknown"
    assert not points[0][625].wave and points[0][625].readiness is None
    out = json.dumps(projected)
    for key in ("private", "readiness", "account", "mana", "equipped_slots", "observed_wave"):
        assert key not in out
    hero["counters"]["last_hits"] = 15
    assert projected["heroes"][0]["counters"]["last_hits"] == 0


def test_event_access_is_scoped_by_clock_kind_and_observer_before_receipts(monkeypatch):
    players, frames, events, end = fixture()
    hit, gold = events
    sentinels = [
        Guard(dict(hit, t=599), "value", "log_type", "target_name"),
        Guard(dict(hit, t=900), "value", "log_type", "target_name"),
        Guard(dict(hit, tick=end), "value", "log_type", "target_name"),
        Guard(dict(hit, log_type="ABILITY"), "value", "attacker_name", "target_name"),
        Guard(dict(hit, log_type="DEATH"), "value", "attacker_name", "target_name"),
        Guard(dict(hit, visible_radiant=False), "target_name", "value"),
        Guard(
            dict(hit, damage_source_name="private", target_handle=44),
            "inflictor_name",
            "damage_source_name",
            "target_handle",
        ),
        Guard(dict(gold, attacker_name="private"), "attacker_name"),
    ]
    seen = []
    receive = data.group_receipts

    def observe(raw, keys, stop):
        seen.extend(raw)
        return receive(seen, keys, stop)

    monkeypatch.setattr(data, "group_receipts", observe)
    counts = data.measure(players, frames, sentinels, end)
    assert [e["log_type"] for e in seen] == ["DAMAGE", "GOLD"]
    assert "private" not in json.dumps(seen)
    assert "inflictor_name" not in seen[0] and "target_handle" not in seen[0]
    assert counts["creep_6s"]["joint"] == 4


def test_only_clock_fields_are_consulted_before_the_window():
    pin = pilot.REHEARSAL[0]
    c, m, r, raw = pilot.rehearsal_source(pin.match)
    frames = list(raw)
    frames[599] = Guard(
        dict(frames[599], status="observed", heroes=[], units=[], camps=[]),
        "status",
        "heroes",
        "units",
        "camps",
    )

    def scoped():
        yield from frames
        forbidden()

    assert pilot._measure(pin, (c, m, r, scoped()), lambda: None)["creep_6s"]["joint"] == 4


def test_raw_integrity_is_checked_before_observation_even_for_a_discarded_field(monkeypatch):
    pin = pilot.REHEARSAL[0]
    c, m, r, raw = pilot.rehearsal_source(100)
    frames = list(raw)
    frames[625]["heroes"][0]["mana"] = -1
    inputs = (c, m, r, frames)
    with monkeypatch.context() as mp:
        mp.setattr(data, "observe", forbidden)
        with pytest.raises(ValueError, match="in-scope"):
            pilot._measure(pin, inputs, lambda: None)
    changed = pilot._measure(replace(pin, window_sha256=MANA_EDIT), inputs, lambda: None)
    original = pilot._measure(pin, pilot.rehearsal_source(100), lambda: None)
    assert changed == original


def test_full_order_and_prefix_have_separate_scope(monkeypatch):
    # Independent input follows the frozen partition rule, in a deliberately
    # unsorted export order. The fourth identifier is bound, its frames are not.
    head = (100, 101, 102)
    order = head + tuple(
        n
        for n in range(1, 206)
        if n not in head
        and int(sha256(f"review-742a-partition-v1:{n}".encode()).hexdigest(), 16) % 10 < 7
    )
    assert len(order) == len(set(order)) == 140 and order == pilot.SAMPLE_MATCHES
    assert order[:4] == (100, 101, 102, 1) and sorted(order)[:3] == [1, 3, 4]
    with pytest.raises(ValueError, match="sources in order"):
        require_prefix(pilot.REHEARSAL[::-1], sample_matches=order, registration=pilot.REGISTRATION)
    monkeypatch.setattr(pilot, "SAMPLE_MATCHES", head + (206,) + order[4:])
    monkeypatch.setattr(pilot, "rehearsal_source", forbidden)
    with pytest.raises(ValueError):
        pilot.rehearsal()


@pytest.mark.parametrize("invalid", [0, 1, "synthetic", None, object()])
def test_mode_is_an_explicit_boolean_before_opening_a_fixture(invalid, monkeypatch):
    monkeypatch.setattr(pilot, "rehearsal_source", forbidden)
    with pytest.raises(ValueError):
        pilot.rehearsal(empty=invalid)
    with pytest.raises(ValueError):
        pilot.rehearsal_evidence(empty=invalid)


def test_joint_windows_are_distinct_from_the_original_payments_and_damage():
    evidence = pilot.rehearsal_evidence()
    old = json.loads(REPORT.with_name("decision-feasibility-synthetic-002.json").read_bytes())
    assert evidence.keys() == {
        "mode",
        "matches",
        "scheduled",
        "sources",
        "full_rules",
        "questions",
        "receipts",
    }
    assert evidence["mode"] == "synthetic"
    assert [r["ordinal"] for r in evidence["matches"]] == [1, 2, 3]
    for actual, reference in zip(
        [evidence, *evidence["matches"]], [old, *old["matches"]], strict=True
    ):
        for key in ("scheduled", "receipts", "questions", "full_rules"):
            assert actual[key] == reference[key]
        zero = dict(qualified_damage=0, positive_payments=0)
        one = dict(qualified_damage=1, positive_payments=1)
        lane = one if actual.get("ordinal", 1) == 1 else zero
        assert actual["sources"] == dict(
            creep=lane, neutral=zero, joint=dict(creep_6s=lane, creep_8s=lane, neutral_6s=zero)
        )
    assert evidence["receipts"]["creep_6s"]["joint"] == 4
    assert evidence["receipts"]["creep_8s"]["joint"] == 4


def test_empty_evidence_does_not_read_any_sources(monkeypatch):
    monkeypatch.setattr(pilot, "rehearsal_source", forbidden)
    x = pilot.rehearsal_evidence(empty=True)
    assert x["mode"] == "empty" and x["matches"] == [] and x["scheduled"] == 0
    assert all(v["assessable"]["rate"] is None for v in x["full_rules"].values())
    assert all(v["raw"]["rate"] is None for v in x["questions"].values())
    assert not any(x["sources"]["creep"].values())


def test_identical_receipt_ticks_are_not_duplicate_source_ids_and_age_out_separately():
    players, frames, events, end = fixture()
    hit, gold = events
    # Both credits have the same tick and amount. The third qualified damage
    # falls outside every joint window, but still belongs to the source.
    half = dict(gold, value=16)
    out = data.measure(players, frames, [hit, hit, half, half, dict(hit, t=880, tick=26402)], end)
    assert out["creep_6s"]["joint"] == 4
    assert out["sources"]["creep_qualified_damage"] == 3
    assert out["sources"]["creep_positive_payments"] == 2
    for prefix in ("creep_6s", "creep_8s"):
        assert out["sources"][prefix + "_qualified_damage"] == 2
        assert out["sources"][prefix + "_positive_payments"] == 2


def test_delayed_counter_does_not_move_or_multiply_a_receipt():
    c, m, r, raw = pilot.rehearsal_source(100)
    frames = list(raw)
    for t in (629, 630):
        frames[t]["heroes"][0]["counters"]["creep"] = 0
    pin = replace(pilot.REHEARSAL[0], window_sha256=DELAYED_BALANCE)
    out = pilot._measure(pin, (c, m, r, frames), lambda: None)
    for key, span in (("creep_6s", 6), ("creep_8s", 8)):
        assert out[key]["matched"] == span - 2
        assert out[key]["positive_packet_only"] == 2
        assert out[key]["increase_no_positive_packet"] == 2
        assert out[key]["joint"] == 4
        assert out["sources"][key + "_positive_payments"] == 1


@pytest.mark.parametrize(
    "error", [RuntimeError, ValueError, OSError, SystemExit, KeyboardInterrupt]
)
def test_interrupted_fixture_does_not_print_or_chain_private_details(
    error, monkeypatch, capsysbinary
):
    original = pilot.rehearsal_source
    opened = []

    def interrupted(match):
        opened.append(match)
        if len(opened) == 2:
            raise error("fictional-private-marker")
        return original(match)

    monkeypatch.setattr(pilot, "rehearsal_source", interrupted)
    monkeypatch.setattr(sys, "argv", ["review_casebook.py", "feasibility-synthetic", "--details"])
    with pytest.raises(error if error in (KeyboardInterrupt, SystemExit) else ValueError) as caught:
        cli.main()
    assert opened == [100, 101]
    assert capsysbinary.readouterr() == (b"", b"")
    assert "fictional-private-marker" not in "".join(traceback.format_exception(caught.value))


def test_a_partial_staging_buffer_is_not_written_to_stdout(monkeypatch, capsysbinary):
    encode = pilot.json_bytes
    monkeypatch.setattr(pilot, "json_bytes", lambda payload: encode(payload)[:-5])
    monkeypatch.setattr(sys, "argv", ["review_casebook.py", "feasibility-empty", "--details"])
    with pytest.raises(ValueError):
        cli.main()
    assert capsysbinary.readouterr() == (b"", b"")


@pytest.mark.parametrize("swap_alias", [False, True])
def test_a_frame_iterator_cannot_replace_an_already_verified_payment(swap_alias):
    pin = pilot.REHEARSAL[0]
    c, m, r, frames = pilot.rehearsal_source(100)
    original_events = c["events"]

    def edited():
        for frame in frames:
            if frame["t"] == 620:
                if swap_alias:
                    c["events"] = [row.copy() for row in original_events]
                original_events[1]["value"] += 1
            yield frame

    if swap_alias:
        # The authenticated source is still intact, only a detached reference
        # changed. The consumer must read the authenticated source.
        result = pilot._measure(pin, (c, m, r, edited()), lambda: None)
        assert result["creep_6s"]["joint"] == 4
    else:
        with pytest.raises(ValueError, match="source"):
            pilot._measure(pin, (c, m, r, edited()), lambda: None)


def test_no_read_of_ineligible_receipt_payloads():
    players, frames, events, end = fixture()
    hit, gold = events
    hidden = Guard(
        dict(hit, visible_radiant=False, visible_dire=False),
        "target_name",
        "attacker_name",
        "value",
    )
    unrelated = Guard(dict(gold, gold_reason=200), "target_name", "target_team", "value")
    result = data.measure(players, frames, [hidden, unrelated], end)
    assert not any(result["sources"].values())
    assert result["creep_6s"]["increase_no_positive_packet"] == 6
    assert result["creep_8s"]["increase_no_positive_packet"] == 8


@pytest.mark.parametrize("changed_generation", [False, True])
def test_shared_neutral_and_identical_ticks_keep_slots_and_generations_separate(changed_generation):
    players, frames, events, end = fixture()
    hit, gold = events
    target = "npc_dota_neutral_invented"
    for frame in frames[625:629]:
        frame["units"].append(
            dict(
                frame["units"][0],
                team=4,
                class_name="CDOTA_BaseNPC_Creep_Neutral",
                entity_index=502,
                unit_name=target,
                x=16384 + 625,
            )
        )
    for frame in frames[629:]:
        for hero in frame["heroes"][:2]:
            hero["counters"]["neutral"] = 29
        if changed_generation:
            owner = frame["heroes"][0]
            owner["entity_serial"] = 2
            owner["observer_evidence"].update(entity_serial=2, selected_handle=(2 << 14) | 100)
    hits, payments = [], []
    for slot in (0, 1):
        name = players[slot][0].npc_name
        hits.append(dict(hit, attacker_name=name, target_name=target, target_team=4))
        payments.append(dict(gold, target_name=name, gold_reason=14, value=29))
    result = data.measure(players, frames, [*hits, *payments], end)
    eligible = 1 if changed_generation else 2
    assert result["neutral_6s"]["matched"] == 6 * eligible
    assert result["neutral_6s"]["joint"] == 4 * eligible
    assert result["neutral_6s"]["entity_gap_or_change"] == (6 if changed_generation else 0)
    assert result["creep_6s"]["joint"] == 0
    for suffix in ("positive_payments", "qualified_damage"):
        assert result["sources"]["neutral_" + suffix] == 2
        assert result["sources"]["neutral_6s_" + suffix] == eligible


def test_tail_receipts_are_counted_but_never_complete_a_window():
    players, frames, events, end = fixture()
    hit, gold = events
    late = [dict(hit, t=899, tick=26972), dict(gold, t=899, tick=26973)]
    result = data.measure(players, frames, late, end)
    for suffix in ("positive_payments", "qualified_damage"):
        assert result["sources"]["creep_" + suffix] == 1
        assert result["sources"]["creep_6s_" + suffix] == 0
        assert result["sources"]["creep_8s_" + suffix] == 0
    for ledger, tail in (("creep_6s", 60), ("creep_8s", 80)):
        assert result[ledger]["joint"] == 0
        assert result[ledger]["truncated"] == tail


@pytest.mark.parametrize("invalid", [False, 0.0])
def test_observer_slot_types_cannot_alias_an_integer(invalid):
    players, frames, events, end = fixture()
    players[invalid] = players.pop(0)
    with pytest.raises(ValueError):
        data.measure(players, frames, events, end)


@pytest.mark.parametrize("now", [0.99, float("inf"), float("nan"), 3601])
def test_invalid_or_exhausted_timer_stops_before_release(now, monkeypatch):
    times = iter([1, now])
    monkeypatch.setattr(pilot, "monotonic", lambda: next(times))
    with pytest.raises(TimeoutError):
        pilot.rehearsal_evidence(empty=True)


@pytest.mark.parametrize("stage", ["monotonic", "summarize", "json_bytes"])
def test_stage_errors_are_redacted_before_any_publication(stage, monkeypatch, capsysbinary):
    def interrupted(*args, **kwargs):
        raise OSError("fictional-private-marker")

    monkeypatch.setattr(pilot, stage, interrupted)
    monkeypatch.setattr(sys, "argv", ["review_casebook.py", "feasibility-empty"])
    with pytest.raises(ValueError) as caught:
        cli.main()
    assert capsysbinary.readouterr() == (b"", b"")
    assert caught.value.__context__ is None
    assert "fictional-private-marker" not in "".join(traceback.format_exception(caught.value))


@pytest.mark.parametrize("halt", ["error", "exit"])
def test_process_stopped_after_one_match_has_no_partial_stdout_or_private_log(halt):
    program = """
import os, runpy, sys
sys.path.insert(0, "src")
from dota_items.workflow import decision_pilot as pilot
original = pilot.rehearsal_source
halt = sys.argv[1]
def interrupted(match):
    if match == 101:
        if halt == 'exit':
            os._exit(17)
        raise OSError("fictional-private-marker")
    return original(match)
pilot.rehearsal_source = interrupted
sys.argv = ["scripts/review_casebook.py", "feasibility-synthetic", "--details"]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
    result = subprocess.run(
        [sys.executable, "-B", "-S", "-c", program, halt],
        cwd=Path(__file__).parents[1],
        capture_output=True,
        timeout=60,
    )
    assert result.returncode == (17 if halt == "exit" else 1)
    assert result.stdout == b""
    assert b"fictional-private-marker" not in result.stderr
    if halt == "error":
        assert b"Pilot stopped at fixture" in result.stderr


def test_excessive_or_missing_source_counts_block_publication():
    game = pilot._measure(pilot.REHEARSAL[0], pilot.rehearsal_source(100), lambda: None)
    data._check_game(game)
    for key, wrong in (
        ("creep_qualified_damage", 0),
        ("creep_6s_qualified_damage", 2),
        ("creep_8s_positive_payments", 0),
        ("neutral_6s_positive_payments", 1),
        ("neutral_qualified_damage", False),
        ("player_slot", 0),
    ):
        edited = game["sources"].copy()
        edited[key] = wrong
        with pytest.raises(ValueError):
            data._check_game(dict(game, sources=edited))
