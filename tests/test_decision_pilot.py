"""No research inputs. Exercise the capture/3 validators with invented packets."""

import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from test_review_casebook import cli

from dota_items.contracts.decision_pilot import WindowPin, require_prefix
from dota_items.data.decision_pilot import summarize
from dota_items.storage import digest
from dota_items.workflow import decision_pilot as pilot
from dota_items.workflow import transition_coverage, transition_player

REPORT = Path(__file__).parents[1] / "docs/acceptance/decision-feasibility-synthetic-001.json"


def forbidden(*args, **kwargs):
    pytest.fail("An archive, a real roster or an out-of-scope observer was requested")


def test_public_and_archive_entry_points_share_the_same_in_memory_validators():
    assert pilot.bound_players is transition_player.bound_players
    assert pilot.transition_clock is transition_coverage.transition_clock
    assert pilot.aligned_frames is transition_coverage.aligned_frames
    assert (pilot.START, pilot.STOP) == (
        transition_coverage.transition.START,
        transition_coverage.transition.STOP,
    )


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    for module, names in [
        (cli, ("_archive", "_maps_module")),
        (transition_player, ("registered_window", "registered_capture", "development_bindings")),
        (transition_coverage, ("registered_capture", "development_bindings")),
    ]:
        for name in names:
            monkeypatch.setattr(module, name, forbidden)


def test_three_ordered_synthetic_captures_only_and_no_900(monkeypatch, capsysbinary):
    fixture = pilot.rehearsal_source
    order = []

    def scoped(match):
        c, m, r, frames = fixture(match)
        order.append(match)

        def prefix():
            yield from frames
            forbidden()

        return c, m, r, prefix()

    monkeypatch.setattr(pilot, "rehearsal_source", scoped)
    monkeypatch.setattr(sys, "argv", ["review_casebook.py", "feasibility-synthetic"])
    cli.main()
    raw = capsysbinary.readouterr().out
    assert raw == REPORT.read_bytes()
    assert order == [100, 101, 102]
    for key in (
        b"rehearsal_",
        b"match_id",
        b"npc_dota_",
        b"player_slot",
        b"account",
        b"entity_index",
    ):
        assert key not in raw
    x = json.loads(raw)
    assert x["scheduled"] == x["design"]["scheduled"] == 9000
    assert x["real_matches"] == x["real_fits"] == 0 and not x["role_inference"]
    assert sum(x["edges"].values()) == 8970 and x["edges"]["entity_changed"] == 1
    assert x["truncated_by_boundary"] == {"6": 180, "8": 240, "20": 600, "30": 900}
    assert x["statuses"] == dict(
        located=8965, dead=14, missing_entity_manager=20, visibility_unknown=1
    )
    assert [g["independent"] for g in x["matches"]] == [1, 1, 0]
    assert [g["raw"] for g in x["matches"]] == [5, 1, 0]
    assert all(g["teaching_value"] is None for g in x["matches"])
    assert all(
        r["needs"] and r["assessable"]["n"] == 0 and r["triggered"] is None
        for r in x["full_rules"].values()
    )
    assert x["coverage"]["creep_joint_6s"]["n"] == 4
    assert x["coverage"]["creep_positive_matched_6s"]["n"] == 6
    assert x["questions"]["low_lane_counter"]["raw"] == dict(n=5, d=9, rate=5 / 9)
    assert x["questions"]["camp_entry"]["raw"]["rate"] is None


def test_no_sources_no_pseudo_zeros(monkeypatch, capsysbinary):
    monkeypatch.setattr(pilot, "rehearsal_source", forbidden)
    monkeypatch.setattr(sys, "argv", ["review_casebook.py", "feasibility-empty"])
    cli.main()
    out = json.loads(capsysbinary.readouterr().out)
    assert out["scheduled"] == 0 and out["matches"] == [] and out["mode"] == "empty"
    assert all(v == dict(n=0, d=0, rate=None) for v in out["coverage"].values())
    assert all(v["assessable"]["rate"] is None for v in out["full_rules"].values())
    with pytest.raises(ValueError):
        summarize([{}])


@pytest.mark.parametrize(
    "args",
    [
        ["feasibility-synthetic", "--directory", "."],
        ["feasibility-empty", "--with-local"],
        ["feasibility-real"],
        ["feasibility-synthetic", "--open-windows"],
    ],
)
def test_cli_no_real_mode_or_external_input(monkeypatch, args):
    monkeypatch.setattr(sys, "argv", ["review_casebook.py", *args])
    with pytest.raises(SystemExit) as e:
        cli.main()
    assert e.value.code == 2


def test_identity_scope_and_order():
    a, b, c = pilot.REHEARSAL
    for bad in ((a, a, c), (a, b), (a, b, c, c), (a, b, replace(c, source_sha256=a.source_sha256))):
        with pytest.raises(ValueError):
            require_prefix(bad)
    for key in (True, 109):
        with pytest.raises(ValueError):
            WindowPin(key, "a" * 64, "b" * 64)
    with pytest.raises(ValueError, match="source order"):
        pilot._measure(a, pilot.rehearsal_source(b.match), lambda: None)
    with pytest.raises(ValueError, match="in-scope"):
        pilot._measure(
            replace(a, window_sha256="0" * 64), pilot.rehearsal_source(a.match), lambda: None
        )


@pytest.mark.parametrize(
    "fault",
    [
        "hero",
        "event",
        "tick",
        "wrong_basis",
        "partition",
        "wave",
        "serial",
        "index",
        "duplicate",
        "slot",
        "truncated",
        "body",
        "holding",
    ],
)
def test_even_resealed_headers_cannot_bypass_observer_or_timing_checks(fault):
    a = pilot.REHEARSAL[0]
    c, m, r, it = pilot.rehearsal_source(a.match)
    frames = list(it)
    row = frames[625]["heroes"][0]
    if fault == "hero":
        c["roster"][0]["hero"] = "npc_dota_hero_swapped"
    elif fault == "event":
        c["events"][0]["t"] += 1
    elif fault == "tick":
        frames[625]["net_tick"] += 1
    elif fault == "wrong_basis":
        c["event_time_basis"] = "occurrence_tick"
    elif fault == "partition":
        m["partition"] = "evaluation"
    elif fault == "wave":
        frames[625]["units"][0]["observed_wave_member"] = True
    elif fault == "serial":
        row["entity_serial"] += 1
    elif fault == "index":
        row["resource_index"] += 1
    elif fault == "duplicate":
        frames[625]["heroes"].append(row.copy())
    elif fault == "slot":
        row["player_slot"] = 42
    elif fault == "truncated":
        frames.pop()
    elif fault == "body":
        c["events"][0]["value"] += 1
    else:
        frames[625]["heroes"][0]["counters"]["last_hits"] = 100
    if fault != "body":
        a = replace(a, source_sha256=digest([c, m, r]))
    with pytest.raises(ValueError):
        pilot._measure(a, (c, m, r, iter(frames)), lambda: None)


def test_stopped_budget_never_publishes_partial_output(monkeypatch, capsysbinary):
    monkeypatch.setattr(sys, "argv", ["review_casebook.py", "feasibility-synthetic"])
    with monkeypatch.context() as mp:
        times = iter([0, 0, 1, 3600])
        mp.setattr(pilot, "monotonic", lambda: next(times))
        with pytest.raises(TimeoutError):
            cli.main()
    monkeypatch.setattr(pilot, "MAX_BYTES", 4)
    monkeypatch.setattr(sys, "argv", ["review_casebook.py", "feasibility-empty"])
    with pytest.raises(ValueError, match="output limit"):
        cli.main()
    assert capsysbinary.readouterr().out == b""
