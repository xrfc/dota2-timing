"""Cross-check public endpoint counts and separate synthetic launch/death windows."""

import runpy
import sys
from pathlib import Path

import pytest
from test_carry_arrival import launch
from test_carry_contact_evidence import data

from dota_items.data import carry_arrival, carry_contact, carry_endpoint_overlap
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.workflow import carry_motion

ROOT = Path(__file__).resolve().parents[1]
REPORTS = carry_motion.cohort.REPO / "docs/acceptance"
NAMES = (
    "followup-003",
    "calibration-004",
    "attribution-005",
    "clock-006",
    "motion-coverage-007",
    "competition-007",
)
INPUTS = [REPORTS / f"carry-{k}.json" for k in NAMES]


def _cli(monkeypatch):
    script = ROOT / "scripts/diagnose_carry_motion.py"
    monkeypatch.setattr(sys, "argv", [str(script), "endpoints"])
    runpy.run_path(str(script), run_name="__main__")


def test_command_reads_the_six_public_inputs_once(monkeypatch, capsysbinary):
    opened = []

    def read(path):
        assert path in INPUTS
        opened.append(path)
        return read_source_bytes(path)

    monkeypatch.setattr(carry_motion, "read_source_bytes", read)
    monkeypatch.setattr(carry_motion.cohort, "matches", lambda _: pytest.fail("Unexpected roster"))
    _cli(monkeypatch)
    output = capsysbinary.readouterr()
    assert sorted(opened) == sorted(INPUTS)
    assert not output.err
    assert output.out == read_source_bytes(ROOT / "docs/acceptance/carry-endpoints-007.json")
    result = parse_source_json(output.out)
    assert result["development_only"] and result["matches"] == 30
    assert result["real_fits"] == result["explicit_hit_pairs"] == 0
    assert not result["directions_available"]
    assert result["all_launches"] == {
        "both": 10,
        "damage_only": 1430,
        "credited_death_only": 419,
        "neither": 3325,
    }
    assert result["rate_difference"] == {
        "damage_scored": 609 / 3003 - 831 / 2181,
        "credited_death": 347 / 3003 - 82 / 2181,
    }
    window = result["death_window_003"]
    assert window["classified"] == 548 + 186
    assert window["unclassified"] == 3235 + 1211 + 4
    assert window["groups"]["competition"]["credited_death"] == 351
    assert result["launch_groups"]["competition"]["credited_death"] == 347


@pytest.mark.parametrize("name", NAMES)
def test_changed_source_stops_command_without_result(monkeypatch, capsys, name):
    changed = REPORTS / f"carry-{name}.json"

    def read(path):
        return read_source_bytes(path) + (b" " if path == changed else b"")

    monkeypatch.setattr(carry_motion, "read_source_bytes", read)
    with pytest.raises(SystemExit) as stop:
        _cli(monkeypatch)
    output = capsys.readouterr()
    assert stop.value.code == 2 and not output.out
    assert "003" in output.err and "007" in output.err
    assert "请用 preflight" not in output.err and str(changed) not in output.err


@pytest.mark.parametrize("link", [INPUTS[0], REPORTS, REPORTS.parent])
def test_symlink_stops_before_read(monkeypatch, link):
    monkeypatch.setattr(Path, "is_symlink", lambda path: path == link)
    monkeypatch.setattr(carry_motion, "read_source_bytes", lambda _: pytest.fail("Linked source"))
    with pytest.raises(ValueError, match="symlink"):
        carry_motion.endpoints()


@pytest.mark.parametrize(
    "fault",
    [
        "release",
        "003_group",
        "003_all",
        "003_exits",
        "004_credit",
        "005_added",
        "005_both",
        "005_group_overlap",
        "006_damage",
        "007_coverage",
        "007_competition",
    ],
)
def test_inconsistent_aggregates_are_rejected(fault):
    reports = [parse_source_json(read_source_bytes(path)) for path in INPUTS]
    followup, calibration, attribution, clock, coverage, pairing = reports
    prior = followup["development"]["summary"]["arrival"]["groups"]
    contact = attribution["development"]["contact"]
    if fault == "release":
        followup["frozen_sha256"] = "0" * 64
    elif fault == "003_group":
        prior["competition"]["launches"] += 1
    elif fault == "003_all":
        prior["all"]["n"] -= 1
    elif fault == "003_exits":
        # Keep group sizes and paired counts unchanged but move an excluded reason inside.
        statuses = prior["competition"]["statuses"]
        statuses["other_credit"] -= 1
        statuses["first_hp_change_survived"] = 1
    elif fault == "004_credit":
        old = calibration["development"]["summary"]["contact"]["groups"]
        old["carry"]["endpoints"]["credited_death"]["paired"] += 1
    elif fault == "005_added":
        contact["diagnostics"]["added_also_credited_death"] = 1
    elif fault == "005_both":
        # Within the two marginals, but impossible with only 324 strict pairs.
        contact["diagnostics"]["also_credited_death"] = 325
    elif fault == "005_group_overlap":
        # At most 102 strict pairs with competition and 82 credited deaths without.
        contact["diagnostics"]["also_credited_death"] = 185
    elif fault == "006_damage":
        clock["development"]["groups"]["all"]["scored"] -= 1
    elif fault == "007_coverage":
        coverage["groups"]["competition"]["count"] = prior["competition"]["launches"]
    elif fault == "007_competition":
        pairing["launch_groups"]["all"]["scored"] -= 1
    with pytest.raises(ValueError):
        carry_endpoint_overlap.summarize(*reports)


@pytest.mark.parametrize("both", [False, 1.0, -1, 0, 3])
def test_overlap_must_fit_both_marginals(both):
    with pytest.raises(ValueError):
        carry_endpoint_overlap.cross(3, 2, 2, both)


@pytest.mark.parametrize(
    "other_tick, at_launch, before_death",
    [
        (2, "competition", 0),
        (30, "competition", 1),
        (68, "no_competition", 1),
        (None, "no_competition", 0),
    ],
)
def test_different_lookbacks_on_one_launch(other_tick, at_launch, before_death):
    # Launch at simulation tick 62, death at 74. Closed windows [2, 62] and [14, 74].
    lane, native = data(surviving=False)
    if other_tick is not None:
        lane["attacks"].append(launch(other_tick, 8, source="201-3"))
        lane["attacks"].sort(key=lambda row: row["tick"])
    (old,) = carry_arrival.observe(lane)["shots"]
    (new,) = carry_contact.observe(lane, native)["shots"]
    assert old["launch_id"] == new["launch_id"]
    assert old["competing_launches"] == before_death
    assert new["competition"] == at_launch
    assert old["status"] == new["endpoints"]["credited_death"]["status"] == "paired"


@pytest.mark.parametrize(
    "survives_first_change, keep_damage, expected",
    [
        (True, True, "damage_only"),
        (False, False, "credited_death_only"),
        (True, False, "neither"),
        (False, True, "both"),
    ],
)
def test_endpoint_cross_does_not_relabel_last_hit(survives_first_change, keep_damage, expected):
    lane, native = data(surviving=survives_first_change)
    if not keep_damage:
        native["events"] = []
    (old,) = carry_arrival.observe(lane)["shots"]
    (new,) = carry_contact.observe(lane, native)["shots"]
    assert lane["credit"]["deaths"][0]["status"] == "confirmed"
    if survives_first_change:
        assert old["status"] == "first_hp_change_survived"
        assert old["competing_launches"] is None
    else:
        assert old["competing_launches"] == 0
    assert new["competition"] == "no_competition"
    damage = int(new["endpoints"]["damage_proxy"]["status"] == "paired")
    credit = int(new["endpoints"]["credited_death"]["status"] == "paired")
    assert carry_endpoint_overlap.cross(1, damage, credit, damage * credit)[expected] == 1
