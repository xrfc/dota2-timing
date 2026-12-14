"""Published aggregates can be checked without any archive, account or model."""

import json
import socket
import sys
from collections import Counter
from pathlib import Path

import pytest

from dota_items.data.source_io import read_source_bytes
from dota_items.storage import json_bytes
from dota_items.workflow import transition_resources as audit
from scripts import audit_transition_coverage as private
from scripts import verify_carry_public as public

SCRIPT = audit.ROOT / "scripts" / "verify_carry_public.py"
TABLES = tuple(
    audit.ROOT / "docs" / "acceptance" / (key + ".json") for key in (audit.PLAYERS, audit.REPORT)
)


@pytest.fixture
def guarded(monkeypatch):
    reads = Counter()
    original = Path.open

    def allowed(path, mode="r", *args, **kwargs):
        assert path in TABLES and mode == "rb"
        reads[path] += 1
        return original(path, mode, *args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail("Public checks must work with only the two reports")

    monkeypatch.setattr(Path, "open", allowed)
    monkeypatch.setattr(Path, "iterdir", forbidden)
    monkeypatch.setattr(Path, "glob", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(public, "_checks", forbidden)
    monkeypatch.setattr(audit, "development_bindings", forbidden)
    monkeypatch.setattr(audit, "registered_window", forbidden)
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--resources"])
    return reads


def test_two_anonymous_reports_are_sufficient(guarded, capsysbinary):
    public.main()
    out, err = capsysbinary.readouterr()
    assert not err and guarded == Counter(TABLES)
    result = json.loads(out)
    assert out == json_bytes(audit.public_resources(SCRIPT))
    assert result["player_seconds"] == 420000
    assert result["adjacent_intervals"] == 418600
    assert result["real_fits"] == 0
    assert result["sha256"] == audit.REPORT_SHA256
    rows = result["one_second"]
    assert rows["creep"]["joint"] == 15716
    assert rows["neutral"]["joint"] == 10699
    assert rows["neutral"]["unreconciled_increase"] == 411
    for data in rows.values():
        assert 0 < data["single_name_and_packets"] <= data["name_overlap"] <= data["joint"]
        assert data["matches_with_joint"] == 140
    camp = result["camp_follow_up"]
    assert (camp["entries"], camp["at_entry_joint"], camp["later_joint"]) == (11378, 2940, 302)


def test_unreconciled_increases_do_not_all_have_joint_damage(guarded):
    result = audit.public_resources(SCRIPT)
    for kind, expected in (
        ("creep", ((15717, 1), (473, 0), (1765, 14))),
        ("neutral", ((10841, 142), (497, 185), (748, 84))),
    ):
        groups = result["income_coverage"][kind]
        keys = ("contact_and_damage", "contact_damage_unconfirmed", "contact_unconfirmed")
        actual = tuple((groups[k]["increases"], groups[k]["unresolved"]) for k in keys)
        assert actual == expected
        totals = result["one_second"][kind]
        assert sum(g["matched"] for g in groups.values()) == totals["matched"]
        assert sum(g["increases"] for g in groups.values()) == totals["counter_positive"]
        assert sum(g["unresolved"] for g in groups.values()) == totals["unreconciled_increase"]


def test_no_receipt_fix_can_supply_missing_contact_or_damage(guarded):
    # Each increase belongs to exactly one row. Amount gaps overlap the other
    # three rows, so adding the total number of mismatches would double-count.
    result = audit.public_resources(SCRIPT)
    for kind, expected in (("creep", (1, 473, 900, 865)), ("neutral", (142, 497, 323, 425))):
        counts = result["one_second"][kind]
        both = counts["contact_qualified_damage_increase"]
        nearby = counts["contact_with_increase"]
        damage = counts["damage_and_increase"]
        pending = (
            both - counts["joint"],
            nearby - both,
            damage - both,
            counts["counter_positive"] - nearby - damage + both,
        )
        assert pending == expected
        assert counts["joint"] + sum(pending) == counts["counter_positive"]
        assert (
            pending[2] + pending[3]
            == result["income_coverage"][kind]["contact_unconfirmed"]["increases"]
        )


@pytest.mark.parametrize(
    ("group", "field", "invalid"),
    [
        # Marginal counts can still add up despite a negative intersection.
        ("neutral_1s", "damage_and_increase", 10840),
        ("neutral_1s", "damage_and_increase", 11590),
        # The subset must fit inside each parent cell, even for overlapping windows.
        ("creep_1s", "contact_with_damage", 43962),
        ("camp_entry_6s", "damage_and_increase", 3002),
        ("neutral_near_6s", "damage_and_increase", 37371),
    ],
)
def test_contradictory_income_intersections_are_rejected(group, field, invalid):
    data = json.loads(read_source_bytes(TABLES[1]))
    data["all"][group][field] = invalid
    with pytest.raises(ValueError, match="intersection"):
        audit.check_counts(data)


def test_no_offsetting_excess_in_the_published_interval_totals(guarded):
    # The learning note only rules out redistributing the SAME in-scope packet set.
    # Unresolved counters and surplus packet amounts would invalidate that argument.
    result = audit.public_resources(SCRIPT)
    for kind, expected in (
        ("creep", (400645, 17940, 12, 3)),
        ("neutral", (406514, 11675, 292, 119)),
    ):
        c = result["one_second"][kind]
        disjoint = (
            c["zero_no_positive_packet"],
            c["matched"],
            c["increase_no_positive_packet"],
            c["counter_above_packets"],
        )
        assert disjoint == expected
        assert sum(disjoint) == result["adjacent_intervals"] == c["same_entity"]
        assert c["packet_positive"] == c["matched"] + c["counter_above_packets"]
        assert c["counter_positive"] == sum(disjoint[1:])


@pytest.mark.parametrize("bad", TABLES)
def test_changed_bytes_cannot_be_replaced_with_a_recomputed_total(
    monkeypatch, guarded, bad, capsys
):
    def tamper(path):
        return read_source_bytes(path) + (b" " if path == bad else b"")

    monkeypatch.setattr(audit, "read_source_bytes", tamper)
    with pytest.raises(SystemExit) as exc:
        public.main()
    out, err = capsys.readouterr()
    assert exc.value.code == 2 and not out and "公开资源核对失败" in err


def test_script_and_registration_must_be_in_one_checkout(guarded):
    with pytest.raises(ValueError, match="checkout"):
        audit.public_resources(SCRIPT.with_name("other.py"))
    assert not guarded


@pytest.mark.parametrize(
    ("group", "metric"),
    [
        ("creep_1s", "windows"),
        ("neutral_contact", "near"),
        ("camp", "entered"),
        ("camp_follow_up", "later_joint"),
        ("neutral_1s", "single_same_tick"),
        ("creep_appeared_6s", "joint"),
        ("neutral_1s", "unreconciled_increase"),
    ],
)
def test_independent_denominator_checks(group, metric):
    data = json.loads(read_source_bytes(TABLES[1]))
    audit.check_counts(data)
    data["all"][group][metric] = data["all"][group].get(metric, 0) + 1
    with pytest.raises(ValueError):
        audit.check_counts(data)


def test_cli_separates_public_private_and_role_questions(monkeypatch, guarded, capsys):
    for main, opts in (
        (public.main, ["--metrics"]),
        (private.main, ["--player-slots"]),
        (private.main, ["--retention"]),
        (private.main, ["--root", "other"]),
        (private.main, ["--workers", "5"]),
    ):
        monkeypatch.setattr(sys, "argv", ["test", "--resources", *opts])
        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == 2
    assert not guarded
    assert not capsys.readouterr().out


def test_archive_failures_cannot_print_paths_or_raw_bindings(monkeypatch, capsys):
    def fail(_):
        raise ValueError("unpublished-identity")

    monkeypatch.setattr(audit, "audit_resources", fail)
    monkeypatch.setattr(sys, "argv", ["test", "--resources", "--verify"])
    with pytest.raises(SystemExit):
        private.main()
    out, err = capsys.readouterr()
    assert not out and "unpublished-identity" not in err
