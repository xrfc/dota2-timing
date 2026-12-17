"""Waves have witnesses, not inferred trajectories or transferable receipts."""

import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from dota_items.contracts.decision_match import SPANS, Event, Start, clock, player
from dota_items.data.decision_wave_chain import snapshots
from dota_items.storage import json_bytes
from dota_items.workflow import decision_match_world as world
from dota_items.workflow import decision_wave_audit as audit
from dota_items.workflow.decision_transfer_cases import TransferSource

ROOT = Path(__file__).resolve().parents[1]
FIRST = Start(player(401), 2, 46)


@pytest.fixture(scope="module")
def report():
    return audit.wave_audit(details=True)


def _source(s=FIRST):
    state, actions, results = world.state(s), world.activity(s), world.results(s)
    actions = tuple(e for e in actions if e.index == s.index)
    results = {e.ordinal: e for e in results if e.index == s.index}
    return state, actions, results


def _event(number, kind, at, **fields):
    return Event(FIRST.player, 2, number, 1, kind, at, at, at, **fields)


def _by_key(report, key, offset=0):
    return next(c for c in report["cards"] + report["examples"] if c["key"] == key)["starts"][
        offset
    ]


def _last(report, key, offset=0):
    return _by_key(report, key, offset)["windows"][-1]


def test_registered_summary_and_isolated_cli(report):
    data = (ROOT / "docs/acceptance/decision-wave-001.json").read_bytes()
    compact = {k: v for k, v in report.items() if k not in {"cards", "examples"}}
    assert data == json_bytes(compact)
    for args, expected in [([], compact), (["--details"], report)]:
        raw = subprocess.check_output(
            [sys.executable, "-B", "-S", "scripts/review_casebook.py", "wave-audit", *args],
            cwd=ROOT,
            env={**os.environ, "PYTHONPATH": "src"},
            timeout=30,
        )
        assert json.loads(raw) == expected
        assert raw == json_bytes(expected)


def test_distinct_cases_offsets_and_confirmation_windows(report):
    assert report["schedule"] == dict(
        matches=34, chapters=68, starts=136, examples=25, example_starts=50
    )
    assert len(report["examples"]) == 25 and len(report["cards"]) == 68
    assert len({v["item"]["selection_id"] for c in report["cards"] for v in c["starts"]}) == 136
    for c in report["cards"] + report["examples"]:
        assert [r["offset"] for r in c["starts"]] == [0, 1]
        for v in c["starts"]:
            item, rows = v["item"], v["events"]
            assert ("selection_id" in item) == ("catalog" in c)
            assert all(r["index"] == item["index"] for r in rows)
            assert [r["step"] for r in v["windows"]] == [t * 30 for t in SPANS]
            for w in v["windows"]:
                known = {
                    e["id"]: e for e in rows if e["known"][1] <= v["state"]["clock"][1] + w["step"]
                }
                assert set(w["commands"] + w["barriers"] + w["chain"]["refs"]) <= known.keys()
                for k in ("pull", "fight", "crossing", "position"):
                    assert set(w[k]["refs"]) <= known.keys()
                assert w["credit"]["reasons"].keys() <= known.keys()
                for a, b in w["pull"]["routes"]:
                    assert known[a]["target"] == known[b]["target"]
                    assert known[a]["occurred"] < known[b]["occurred"]
                if w["chain"]["status"] == "yes":
                    assert w["chain"]["paid"] and w["chain"]["amount"] == sum(
                        known[k]["value"] for k in w["chain"]["paid"]
                    )
                    for k in w["chain"]["paid"]:
                        enemy = next(
                            known[j]
                            for j, sq in w["position"]["squared"].items()
                            if sq <= 500**2 and known[j]["target"] == known[k]["target"]
                        )
                        assert known[k]["occurred"] > enemy["occurred"]
                        assert enemy["id"] in w["chain"]["refs"]
                else:
                    assert not w["chain"]["paid"] and w["chain"]["amount"] is None

    t = report["totals"]
    assert t["first"]["20"]["confirmed_receipts"] == 0
    assert t["neighbor"]["20"]["confirmed_receipts"] == 9
    assert t["first"]["30"]["stages"]["credit"] == {"yes": 12, "no": 49, "unknown": 7}
    assert t["first"]["30"]["stages"]["chain"] == {"yes": 9, "no": 49, "unknown": 10}
    assert report["catalogs"]["transfer"]["first"]["30"]["confirmed_receipts"] == 0


def test_prior_counterexamples_retain_local_evidence(report):
    w = _last(report, "401-46")
    assert w["chain"]["amount"] == 38 and len(w["chain"]["refs"]) == 10
    assert w["position"]["squared"] == {"401.0.2.1.0107": 29200}
    assert _last(report, "404-46")["position"]["squared"] == {"404.128.2.1.0107": 29200}
    for k in ("408-46", "408-2140", "410-2140"):
        w = _last(report, k)
        assert w["chain"]["reason"] == "pull" and w["credit"]["amount"] == 38
    for k, distance in (("502-46", 610), ("510-2140", 274), ("514-46", 245)):
        w = _last(report, k)
        assert list(w["position"]["squared"].values()) == [distance**2]
        assert w["credit"]["amount"] == 0 and w["seal"]
    assert _last(report, "409-46")["crossing"]["status"] == "unknown"
    assert _last(report, "406-46")["crossing"]["status"] == "no"
    assert _last(report, "516-46")["position"]["status"] == "unknown"
    assert _last(report, "516-46")["crossing"]["status"] == "yes"
    assert _last(report, "517-2140")["crossing"]["status"] == "no"
    assert _last(report, "517-2140", 1)["crossing"]["status"] == "yes"
    assert _last(report, "524-46")["chain"]["reason"] == "start"


@pytest.mark.parametrize(
    ("key", "reason", "credit", "amount"),
    [
        ("exact", "linked", "yes", 38),
        ("one-step", "linked", "yes", 38),
        ("next-start", "credit", "unknown", None),
        ("different-enemy", "other_enemy", "yes", None),
        ("two-payments", "linked", "yes", 79),
        ("duplicate", "credit", "conflict", None),
        ("reused", "credit", "no", None),
        ("unrelated", "credit", "no", None),
        ("other-lane", "credit", "no", None),
        ("old-batch", "credit", "no", None),
        ("early", "credit", "no", None),
        ("same-step", "simultaneous", "yes", None),
        ("one-creep", "pull", "yes", None),
        ("no-contact", "fight", "yes", None),
        ("late-fight", "order", "yes", None),
        ("one-tick", "position", "yes", None),
        ("mixed", "crossing", "unknown", None),
        ("conflict", "crossing", "conflict", None),
        ("gap", "interrupted", "yes", None),
        ("boundary", "linked", "yes", 38),
        ("outside", "position", "yes", None),
        ("far-paid", "position", "yes", None),
        ("late-window", "linked", "yes", 46),
        ("dire", "linked", "yes", 42),
        ("absent-position", "pull", "yes", None),
    ],
)
def test_hand_worked_cases_do_not_enter_the_original_catalog(report, key, reason, credit, amount):
    w = _last(report, "example-" + key)
    assert w["chain"]["reason"] == reason and w["credit"]["status"] == credit
    assert w["chain"]["amount"] == amount
    assert _last(report, "401-46")["chain"]["amount"] == 38


def test_clock_boundary_and_repeated_target(report):
    exact = _by_key(report, "example-exact")["windows"][2]
    late = _by_key(report, "example-one-step")["windows"][2]
    assert exact["chain"]["amount"] == 38 and exact["seal"]
    assert late["credit"]["amount"] is None and not late["seal"]
    assert not any(r["kind"] == "payment" for r in _by_key(report, "example-next-start")["events"])
    assert _last(report, "example-next-start", 1)["chain"]["amount"] == 38
    two = _last(report, "example-two-payments")
    assert len(two["crossing"]["pairs"]) == 4 and len(two["chain"]["paid"]) == 2
    duplicate = _last(report, "example-duplicate")
    assert duplicate["credit"]["amount"] is None and duplicate["credit"]["raw"] == 76
    assert set(duplicate["credit"]["reasons"].values()) == {"duplicate"}
    assert _last(report, "example-absent-position")["position"]["here"] is None


def test_read_only_prefix_does_not_depend_on_later_revelations():
    state, commands, log = _source()
    steps = [0, 90, 180, 210, 540, 570, 600, 629, 630, 900]
    full = snapshots(FIRST, state, commands, tuple(log.values()), steps)
    for row in full:
        stop = state["clock"][1] + row["step"]
        early = tuple(r for r in log.values() if r.known[1] <= stop)
        orders = tuple(r for r in commands if r.known[1] <= stop)
        assert snapshots(FIRST, state, orders, early, [row["step"]]) == [row]
    assert full[2]["pull"]["status"] == "yes" and full[2]["fight"]["status"] == "no"
    assert full[3]["fight"]["status"] == "yes"
    assert not any(r["credit"]["reasons"] for r in full[:8])
    assert full[8]["chain"]["amount"] == 38
    log[200] = replace(
        log[109], ordinal=200, occurred=clock(68), received=clock(68), known=clock(69)
    )
    later = snapshots(FIRST, state, commands, tuple(reversed(log.values())), steps)
    assert later[:-1] == full[:-1] and later[-1]["chain"]["status"] == "conflict"


def test_source_overlap_permutation_and_other_questions_cannot_supply_payment():
    source = TransferSource()
    for src in (world, source):
        for s in src.schedule():
            if s.topic != "wave":
                continue
            state, orders, rows = src.state(s), src.activity(s), src.results(s)
            overlap = snapshots(s, state, orders, rows)
            core = snapshots(
                s,
                state,
                tuple(r for r in reversed(orders) if r.index == s.index),
                tuple(r for r in reversed(rows) if r.index == s.index),
            )
            assert overlap == core


@pytest.mark.parametrize(
    ("at", "linked"), [(49, False), (51, False), (63, False), (65, False), (66, True)]
)
def test_gap_does_not_erase_direct_facts_or_bridge_a_break(at, linked):
    state, orders, log = _source()
    gap = _event(500, "gap", clock(at), value=1)
    rows = tuple(e for e in log.values() if e.kind != "close") + (gap,)
    w = snapshots(FIRST, state, orders, rows)[-1]
    assert (w["chain"]["status"] == "yes") is linked
    assert w["credit"]["amount"] == 38 and w["barriers"] == [gap.id]


def test_death_boundaries_foreign_life_and_unrelated_receipts():
    state, orders, log = _source()
    death = _event(501, "death", clock(65), batch=1)
    w = snapshots(FIRST, state, orders, (*log.values(), death))[-1]
    assert w["chain"]["reason"] == "interrupted" and w["credit"]["amount"] == 38
    log[109] = replace(log[109], life=2)
    assert snapshots(FIRST, state, orders, tuple(log.values()))[-1]["credit"]["amount"] == 0
    log[109] = replace(log[109], life=1)
    pay = replace(log[109], ordinal=601, target=(777, 1))
    w = snapshots(FIRST, state, orders, (*log.values(), pay, replace(pay, ordinal=602)))[-1]
    assert w["chain"]["amount"] == 38 and w["credit"]["raw"] == 114


def test_first_crossing_beats_a_later_convenient_pair_and_both_axes_matter():
    state, orders, log = _source()
    log[107] = replace(log[107], xy=(-460, -4070))  # 150 by 200 from the allied unit.
    assert snapshots(FIRST, state, orders, tuple(log.values()))[-1]["crossing"]["status"] == "yes"
    log[107] = replace(log[107], xy=(-460, -4069))
    assert snapshots(FIRST, state, orders, tuple(log.values()))[-1]["crossing"]["status"] == "no"
    t = clock(62)
    log[107] = replace(log[107], xy=(-460, -4070))
    first = [
        replace(log[i], ordinal=i + 300, occurred=t, received=t, known=t, target=(i + 300, 2))
        for i in (106, 107)
    ]
    w = snapshots(FIRST, state, orders, (*log.values(), *first))[-1]
    assert w["crossing"]["pairs"] == [[r.id for r in first]]
    assert w["position"]["status"] == "unknown" and w["credit"]["amount"] == 0


def test_last_lane_sample_and_target_match_are_recorded_without_interpolating():
    state, orders, log = _source()
    later = replace(log[100], ordinal=312, occurred=clock(51), received=clock(51), known=clock(51))
    w = snapshots(FIRST, state, orders, (*log.values(), later))[-1]
    assert [later.id, log[101].id] in w["pull"]["routes"]
    assert log[100].id not in w["chain"]["refs"] and later.id in w["chain"]["refs"]
    assert snapshots(FIRST, state, (), tuple(log.values()))[-1]["chain"]["status"] == "yes"
    assert snapshots(FIRST, state, orders, ())[-1]["pull"]["status"] == "unknown"
    for bad in (dict(value=0), dict(target=(346, 2)), dict(site="lane", xy=(1, 1))):
        tampered = {**log, 105: replace(log[105], **bad)}
        w = snapshots(FIRST, state, orders, tuple(tampered.values()))[-1]
        assert w["fight"]["status"] != "yes" and w["chain"]["reason"] == "fight"


def test_reject_bad_schedule_clock_identity_seal_and_locations():
    state, orders, log = _source()
    for step in (True, -1, 901, 2.5):
        with pytest.raises(ValueError):
            snapshots(FIRST, state, orders, tuple(log.values()), [step])
    with pytest.raises(ValueError):
        snapshots(Start(player(401), 1, 41), state, orders, tuple(log.values()))
    with pytest.raises(ValueError):
        snapshots(FIRST, state, (replace(orders[0], life=2),), tuple(log.values()))
    for change in (
        dict(batch=3),
        dict(player=player(402)),
        dict(actor=(999, 7)),
        dict(known=clock(77)),
    ):
        with pytest.raises(ValueError):
            snapshots(
                FIRST, state, orders, tuple({**log, 109: replace(log[109], **change)}.values())
            )
    for extra in (
        log[101],
        _event(501, "close", clock(66), batch=1),
        replace(log[100], ordinal=550, site="camp", xy=(-840, -3970)),
        replace(log[108], ordinal=560),
        _event(510, "death", clock(60), batch=1),
    ):
        with pytest.raises(ValueError):
            snapshots(FIRST, state, orders, (*log.values(), extra))


@pytest.mark.parametrize(("at", "ordinal"), [(50, 199), (52, 9), (52, 299)])
def test_pull_cannot_resume_after_the_slot_changes_generation(at, ordinal):
    state, orders, log = _source()
    t = clock(at)
    reused = replace(log[100], ordinal=ordinal, occurred=t, received=t, known=t, target=(345, 4))
    with pytest.raises(ValueError, match="replaced pull target"):
        snapshots(FIRST, state, orders, (*log.values(), reused))
    early = snapshots(FIRST, state, orders, (*log.values(), reused), steps=[90])
    assert early[0]["pull"]["status"] == "unknown"


@pytest.mark.parametrize("name", ["examples", "plan"])
def test_input_changes_rejected_even_if_json_still_valid(name, monkeypatch):
    read = audit.read_source_bytes
    monkeypatch.setattr(audit, "read_source_bytes", lambda path: read(path) + b" ")
    with pytest.raises(ValueError, match="Changed wave register"):
        audit._register(name)


@pytest.mark.parametrize(
    ("source", "target", "when", "message"),
    [
        (101, (345, 4), clock(52, 1), "replaced pull target"),
        (105, (345, 4), clock(53), "replaced pull target"),
        (106, (345, 2), clock(52, 1), "replaced pull target"),
        (104, (411, 2), clock(53), "replaced pull target"),
        (100, (345, 1), clock(53), "two sites"),
        (104, (345, 1), clock(53), "lane creep and a neutral"),
        (101, (352, 3), clock(64), "replaced crossing target"),
        (105, (352, 3), clock(64, 1), "replaced crossing target"),
        (104, (352, 3), clock(65), "replaced crossing target"),
    ],
)
def test_cannot_bridge_reuse_across_kinds_even_at_either_endpoint(source, target, when, message):
    state, orders, log = _source()
    extra = replace(
        log[source], ordinal=500, target=target, occurred=when, received=when, known=when
    )
    rows = (*log.values(), extra)
    with pytest.raises(ValueError, match=message):
        snapshots(FIRST, state, orders, rows)
    with pytest.raises(ValueError, match=message):
        snapshots(FIRST, state, orders, tuple(reversed(rows)), [900])
    early = snapshots(FIRST, state, orders, rows, [180])
    assert early == snapshots(FIRST, state, orders, tuple(log.values()), [180])


def test_slot_changes_outside_the_witness_interval_are_allowed():
    state, orders, log = _source()
    expected = snapshots(FIRST, state, orders, tuple(log.values()))[-1]["chain"]
    for i, (source, target, when) in enumerate(
        [
            (106, (345, 2), clock(53, 1)),
            (104, (411, 2), clock(53, 1)),
            (101, (352, 1), clock(63, 29)),
            (105, (352, 3), clock(65, 1)),  # Receipt occurred but has not yet been confirmed.
        ],
        500,
    ):
        log[i] = replace(
            log[source], ordinal=i, target=target, occurred=when, received=when, known=when
        )
    assert snapshots(FIRST, state, orders, tuple(log.values()))[-1]["chain"] == expected
