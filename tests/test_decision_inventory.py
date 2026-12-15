"""Additional source trust, reconciliation and coverage checks. All inputs are invented."""

import json
import sys
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import replace
from itertools import permutations

import pytest
from test_decision_highlights import evidence, run
from test_decision_pilot import REPORT, forbidden
from test_review_casebook import cli

from dota_items.contracts.decision_pilot import Registration, WindowPin, require_prefix
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data import decision_requirements as matrix
from dota_items.data.decision_highlights import CUE_KINDS
from dota_items.data.decision_pilot import summarize
from dota_items.data.transition_receipts import WINDOW_REASONS
from dota_items.workflow import decision_pilot as pilot

ORDER = pilot.SAMPLE_MATCHES
PINS = pilot.REHEARSAL
# Independent fixture seals. The receipt-only edit leaves the frame bytes intact.
VARIANTS = {
    "decrease": WindowPin(
        100,
        "92b3fb73e548914458e9ee084462db6a734aed106f4c5639368c17e5ec50b9b8",
        "f8f9aecf2685e63ae766f082f72166852cc79ee96ab15dd50cd8b8e301854cb9",
    ),
    "amount": WindowPin(
        100,
        "d041f9bf8f9f0a066e0a8dce655456742f4a39f9faad61cf27f52d621166ad32",
        "f1759e9e3d622d187111f0834c1ebb9bcf4b6bd149f1658a7a1450c2ea077ab0",
    ),
}


def bound(pins=PINS, order=ORDER, registration=pilot.REGISTRATION):
    return require_prefix(pins, sample_matches=order, registration=registration)


def test_precommitted_ordinal_order_and_pins_are_independent():
    assert len(ORDER) == len(set(ORDER)) == 140
    assert tuple(sorted(ORDER))[:3] == (1, 3, 4) != ORDER[:3]
    assert tuple(p.match for p in bound()) == ORDER[:3] == (100, 101, 102)
    a, b, c = PINS
    for pins in permutations(PINS):
        if pins != PINS:
            with pytest.raises(ValueError):
                bound(pins)
            with pytest.raises(ValueError):
                bound(pins, tuple(p.match for p in pins) + ORDER[3:])
    for order in (
        ORDER[::-1],
        tuple(sorted(ORDER)),
        ORDER[:3] + ORDER[3:][::-1],
        ORDER[:-1],
        ORDER + (206,),
        ORDER[:-1] + (ORDER[0],),
        ORDER[:-1] + (109,),
        ORDER[:-1] + (True,),
        ORDER[:-1] + (203.0,),
        list(ORDER),
    ):
        with pytest.raises(ValueError):
            bound(order=order)
    for pins in (
        (a, a, c),
        (a, b),
        (a, b, c, a),
        (a, b, replace(c, match=103)),
        (replace(a, source_sha256=b.source_sha256), b, c),
        (a, replace(b, window_sha256=c.window_sha256), c),
        (replace(a, window_sha256="1" * 64), b, c),
        (a, b, replace(c, source_sha256="9" * 64)),
        (replace(a, window_sha256=b.window_sha256), replace(b, window_sha256=a.window_sha256), c),
        (VARIANTS["amount"], b, c),
        (VARIANTS["decrease"], b, c),
    ):
        with pytest.raises(ValueError):
            bound(pins)
    for change in (
        dict(patch="7.42"),
        dict(build=6993),
        dict(build=6999.0),
        dict(start=599),
        dict(start=600.0),
        dict(stop_exclusive=901),
        dict(capture_schema="review-study-capture/2"),
    ):
        with pytest.raises(ValueError):
            replace(a, **change)
    for change in (dict(order_sha256="0" * 64), dict(prefix_sha256="0" * 64)):
        with pytest.raises(ValueError):
            bound(registration=replace(pilot.REGISTRATION, **change))
    for bad_id in (109, 1, True):
        # A malformed proposal fails even if its order hash is made consistent.
        order = ORDER[:-1] + (bad_id,)
        with pytest.raises(ValueError):
            bound(
                order=order,
                registration=Registration(
                    protocol_digest(["pilot-order/1", order]), pilot.REGISTRATION.prefix_sha256
                ),
            )
    with pytest.raises(ValueError):
        require_prefix(PINS)


@pytest.mark.parametrize("key", ["order", "tail", "pin", "replace_both"])
def test_wrong_order_fails_before_requesting_any_source(key, monkeypatch, capsysbinary):
    monkeypatch.setattr(pilot, "rehearsal_source", forbidden)
    if key in ("order", "tail", "replace_both"):
        order = ORDER[:3] + ORDER[3:][::-1] if key == "tail" else ORDER[:3][::-1] + ORDER[3:]
        monkeypatch.setattr(pilot, "SAMPLE_MATCHES", order)
    if key in ("pin", "replace_both"):
        monkeypatch.setattr(pilot, "REHEARSAL", PINS[::-1])
    monkeypatch.setattr(sys, "argv", ["review_casebook.py", "feasibility-synthetic"])
    with pytest.raises(ValueError):
        cli.main()
    assert capsysbinary.readouterr().out == b""


@pytest.mark.parametrize("name", VARIANTS)
def test_variant_identity_cannot_be_swapped_with_original_or_with_each_other(name):
    pin = VARIANTS[name]
    for wrong in (PINS[0], *[p for p in VARIANTS.values() if p != pin]):
        with pytest.raises(ValueError, match="source order"):
            pilot._measure(wrong, pilot.rehearsal_source(100, variant=name), lambda: None)
    with pytest.raises(ValueError, match="source order"):
        pilot._measure(pin, pilot.rehearsal_source(100), lambda: None)
    c, m, r, it = pilot.rehearsal_source(100, variant=name)
    frames = list(it)
    frames[631]["heroes"][0]["counters"]["creep"] += 1
    with pytest.raises(ValueError, match="in-scope"):
        pilot._measure(pin, (c, m, r, iter(frames)), lambda: None)


@pytest.mark.parametrize("name", VARIANTS)
def test_registered_counter_and_receipt_variants_preserve_distinct_failures(name):
    c, m, r, it = pilot.rehearsal_source(100, variant=name)
    frames = list(it)
    amounts = [frame["heroes"][0]["counters"]["creep"] for frame in frames[629:632]]
    assert amounts == ([32, 1, 32] if name == "decrease" else [32] * 3)
    assert c["events"][1]["value"] == (41 if name == "amount" else 32)
    game = pilot._measure(VARIANTS[name], (c, m, r, iter(frames)), lambda: None)
    ledger = game["creep_6s"]
    assert ledger["windows"] == 3000 and ledger["truncated"] == 60
    assert ledger["joint"] == 0
    if name == "decrease":
        assert ledger["counter_decreased"] == 6
        assert ledger["increase_no_positive_packet"] == 1
        assert ledger["matched"] == 1
        assert ledger["amount_differs"] == 0
        assert game["creep_8s"]["counter_decreased"] == 8
    else:
        assert ledger["amount_differs"] == ledger["counter_below_packets"] == 6
        assert not ledger["matched"] and not ledger["counter_decreased"]
        assert game["creep_8s"]["amount_differs"] == 8
    assert game["neutral_6s"]["zero_no_positive_packet"] == 2940


# Existing single-point positive exercises verify each rule is still reachable.
# These examples have no role in the three-source inventory or selection.
EXAMPLES = {
    "survival": 610,
    "costly_hit": 610,
    "clear_and_catch": 715,
    "withdraw": 615,
    "contest": 750,
    "late_wave": 785,
    "tower": 610,
    "support": 610,
    "no_replacement": 615,
    "low_creep": 645,
    "changed": 820,
    "movement": 645,
}


@pytest.mark.parametrize("kind", CUE_KINDS)
def test_rule_evidence(kind):
    assert kind in {c.kind for c in run(evidence(EXAMPLES[kind]))}
    assert not run(evidence(890))
    schema = matrix.matrix()
    r = schema["rules"][kind]
    assert r["entities"] and r["interval"] and r["fallback"]
    assert r["regression"].endswith(f"test_rule_evidence[{kind}]")
    assert set(schema["bindings"]) == {"bound", "adapter_unbound", "not_provided", "native_review"}
    channels = dict.fromkeys(matrix.BOUND, True)
    for alternative in r["alternatives"]:
        assert "selected_entity" in alternative and "located" in alternative
        assert set(alternative) - channels.keys()
    out = defaultdict(Counter)
    matrix.record(out, channels)
    assert out["partial"][kind] == 1 and out["assessable"][kind] == 0
    matrix.record(out, dict(channels, located=False))
    assert out["partial"][kind] == 1 and out["assessable"][kind] == 0


def test_observations_on_different_seconds_cannot_be_pooled_to_make_an_intersection():
    out = defaultdict(Counter)
    channels = dict.fromkeys(matrix.BOUND, True)
    matrix.record(out, dict(channels, focus=False))
    matrix.record(out, dict(channels, last_hits_8s=False))
    assert out["bindings"]["focus"] == out["bindings"]["last_hits_8s"] == 1
    assert out["partial"]["low_creep"] == 0
    assert out["partial"]["costly_hit"] == 1
    assert out["partial"]["survival"] == 2
    for bad in ({}, dict(channels, wave=True), dict(channels, located=1)):
        with pytest.raises(ValueError):
            matrix.record(out, bad)


@pytest.fixture(scope="module")
def games():
    return [pilot._measure(pin, pilot.rehearsal_source(pin.match), lambda: None) for pin in PINS]


def test_ledger_and_rule_totals_are_anonymous_and_close_per_game(games):
    report = summarize(games, details=True)
    for row in [*report["matches"], report]:
        n = row["scheduled"]
        assert sum(row["statuses"].values()) == n
        assert sum(row["edges"].values()) == row["adjacent_pairs"] == n - n // 300
        for b in row["bound_channels"].values():
            assert b["present"]["d"] == n == b["present"]["n"] + b["missing_in_window"]
        for r in row["full_rules"].values():
            assert r["triggered"] is None and r["assessable"]["n"] == 0
            assert r["assessable"]["d"] == r["partial_basis"]["d"] == n
            assert r["missing_in_window"] + r["blocked_by_source"] + r["assessable"]["n"] == n
        for k, ledger in row["receipts"].items():
            reasons = ledger["reasons"]
            assert reasons.keys() == set(WINDOW_REASONS)
            assert ledger["windows"] == sum(reasons.values()) == n
            assert reasons["truncated"] == row["truncated_by_boundary"][k[-2]]
            assert ledger["joint"] == sum(ledger["first_reception"].values()) <= reasons["matched"]
            if k.endswith("6s"):
                assert row["coverage"][k.replace("_6s", "_joint_6s")]["n"] == ledger["joint"]
        for v in row["questions"].values():
            assert v["assessable"]["n"] == v["raw"]["d"]
            assert v["independent"] <= v["raw"]["n"]
    assert report["receipts"]["creep_6s"]["first_reception"] == dict(
        damage_first=4, gold_first=0, same_tick=0
    )
    assert report["receipts"]["creep_6s"]["reasons"]["matched"] == 6
    assert report["bound_channels"]["camp_geometry"]["missing_in_window"] == 9000
    assert report["full_rules"]["low_creep"]["partial_basis"]["n"] == 45
    assert report["questions"]["low_lane_counter"]["raw"]["d"] == 9
    for name, ledger in report["receipts"].items():
        for reason in WINDOW_REASONS:
            assert ledger["reasons"][reason] == sum(
                m["receipts"][name]["reasons"][reason] for m in report["matches"]
            )


@pytest.mark.parametrize(
    "section,key,value",
    [
        ("features", "located", 2999),
        ("bindings", "selected_entity", True),
        ("flags", "camp_entry", 1),
        ("edges", "unexpected", 0),
        ("bindings", "focus", -1),
        ("partial", "tower", 3001),
        ("assessable", "low_creep", 1),
        ("creep_6s", "gold_first", 1),
        ("creep_8s", "truncated", 60),
        ("creep_6s", "counter_above_packets", 1),
        ("neutral_6s", "matched", 1),
        ("neutral_6s", "windows", 2999),
        ("creep_6s", "zero_no_positive_packet", 2934.0),
        ("statuses", "personal_data", 0),
        ("features", "continuous_30s", 3000),
    ],
)
def test_bad_inventory_is_rejected_before_returning_a_report(games, section, key, value):
    proposed = deepcopy(games)
    proposed[0][section][key] = value
    with pytest.raises(ValueError):
        summarize(proposed, details=True)


def test_cancelling_denominator_errors_still_fail_by_game(games):
    proposed = deepcopy(games)
    proposed[0]["creep_6s"]["zero_no_positive_packet"] -= 1
    proposed[1]["creep_6s"]["zero_no_positive_packet"] += 1
    with pytest.raises(ValueError):
        summarize(proposed, details=True)


@pytest.mark.parametrize("empty", [True, False])
def test_inventory_cli_reads_no_out_of_scope_frames_and_emits_only_counters(
    empty, monkeypatch, capsysbinary
):
    source = pilot.rehearsal_source

    def bounded(match):
        c, m, r, it = source(match)

        def frames():
            yield from it
            forbidden()

        return c, m, r, frames()

    monkeypatch.setattr(pilot, "rehearsal_source", forbidden if empty else bounded)
    command = "feasibility-empty" if empty else "feasibility-synthetic"
    monkeypatch.setattr(sys, "argv", ["review_casebook.py", command, "--details"])
    cli.main()
    raw = capsysbinary.readouterr().out
    for part in (
        b"match_id",
        b"npc_dota_",
        b"player_slot",
        b"rehearsal_",
        b"account",
        b"entity_index",
        b"sha256",
        b"serial_number",
        b'positions":',
    ):
        assert part not in raw
    report = json.loads(raw)
    assert report["schema"].endswith("/2") and report["real_matches"] == report["real_fits"] == 0
    assert report["design"]["workers"] == 1
    assert report["design"]["max_elapsed_seconds"] == 3600
    assert len(raw) <= report["design"]["max_output_bytes"] == 250 * 1024**2
    if empty:
        assert not any(report["verified"].values())
        assert report["scheduled"] == report["adjacent_pairs"] == 0 and report["matches"] == []
        assert all(v["present"]["rate"] is None for v in report["bound_channels"].values())
        assert all(
            v["assessable"]["rate"] is None and v["raw"]["rate"] is None
            for v in report["questions"].values()
        )
        assert all(v["windows"] == 0 for v in report["receipts"].values())
    else:
        assert report["verified"] == dict(
            ordered_roster_size=140,
            pinned_sources=3,
            validated_clocks=3,
            window_digests=3,
            bound_observers=30,
        )
        assert raw == REPORT.with_name("decision-feasibility-synthetic-002.json").read_bytes()


@pytest.mark.parametrize("fault", ["clock", "last_frame", "timeout", "volume"])
def test_last_source_or_budget_error_cannot_publish_two_valid_games(
    fault, monkeypatch, capsysbinary
):
    opened = []
    make = pilot.rehearsal_source

    def source(match):
        opened.append(match)
        c, m, r, frames = make(match)
        if len(opened) == 3:
            if fault == "clock":
                c["clock"]["event_count"] += 1
            if fault == "last_frame":
                rows = list(frames)
                rows[-1]["heroes"][0]["x"] += 1
                frames = iter(rows)
        return c, m, r, frames

    monkeypatch.setattr(pilot, "rehearsal_source", source)
    if fault == "timeout":
        monkeypatch.setattr(pilot, "monotonic", lambda: 3600 if len(opened) == 3 else 0)
    elif fault == "volume":
        monkeypatch.setattr(pilot, "MAX_BYTES", 128)
    monkeypatch.setattr(sys, "argv", ["review_casebook.py", "feasibility-synthetic", "--details"])
    with pytest.raises(TimeoutError if fault == "timeout" else ValueError):
        cli.main()
    assert opened == list(ORDER[:3])
    assert capsysbinary.readouterr().out == b""


@pytest.mark.parametrize("command", ["feasibility-empty", "feasibility-synthetic"])
@pytest.mark.parametrize("option", [["--directory", "."], ["--with-local"], ["--open-windows"]])
def test_no_file_inputs_even_with_explicit_details(command, option, monkeypatch, capsysbinary):
    monkeypatch.setattr(pilot, "rehearsal_source", forbidden)
    monkeypatch.setattr(sys, "argv", ["review_casebook.py", command, "--details", *option])
    with pytest.raises(SystemExit) as e:
        cli.main()
    assert e.value.code == 2 and capsysbinary.readouterr().out == b""
