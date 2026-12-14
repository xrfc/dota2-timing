"""Frozen public totals, synthetic stage joins and missingness mechanics only."""

import json
import runpy
import sys
from collections import Counter
from dataclasses import asdict
from itertools import product
from pathlib import Path

import pytest

from dota_items.contracts.review_conclusion import ACTION_SCHEMA, OUTCOME_SCHEMA, ReviewDecision
from dota_items.contracts.review_study import CaseKey
from dota_items.data import review_route_coverage as audit
from dota_items.data import review_study_projection as projection
from dota_items.data.review_study_conclusions import clip_id
from dota_items.data.review_study_projection import movement
from dota_items.workflow import review_casebook as book

ROOT = Path(__file__).resolve().parents[1]


def public(name):
    return json.loads((ROOT / f"docs/acceptance/{name}.json").read_bytes())


def record(hero="private-hero", route="stay_lane", early=None, late=None):
    key = CaseKey(1, hero, 900)
    decision = ReviewDecision(key, "7.42a", 6999, "b" * 64, "c" * 64)
    ident = clip_id(decision)
    entry = dict(clip_id=ident, hero_label="Display", t=900)
    case = dict(clip_id=ident, hero_label="Display", match=1, decision_key={"t": 900, "hero": hero})
    base = dict(
        clip_id=ident,
        decision_key=asdict(key),
        patch="7.42a",
        build=6999,
        protocol_sha256="b" * 64,
        input_sha256="c" * 64,
    )
    known = route in ("stay_lane", "move_to_jungle")
    action = dict(
        **base,
        schema=ACTION_SCHEMA,
        window_seconds=[0, 6],
        action=route if known else None,
        missing_reason=None if known else route,
    )
    rows = []
    for seconds, state in ((30, late), (20, early)):
        for domain in ("risk_death", "income_neutral", "income_creep"):
            reason = state if state == "truncated" or domain == "risk_death" else None
            rows.append(
                dict(
                    task=f"{domain}_{seconds}",
                    value=0 if reason is None else None,
                    missing_reason=reason,
                )
            )
    outcome = dict(
        **base,
        schema=OUTCOME_SCHEMA,
        window_seconds=[0, 30],
        unchosen_outcomes="unknown",
        observations=rows,
    )
    return 1, entry, case, action, outcome


def pair():
    records = [
        record(early="event_state_conflict"),
        record("second", "ambiguous_geometry", late="truncated"),
    ]
    # This positive fixture keeps both the short conflict and the longer observed death.
    records[0][-1]["observations"][0]["value"] = 1
    coverage = dict(
        matches=1,
        clips=2,
        maps=2,
        routes={"stay_lane": 1, "move_to_jungle": 0, "unknown": 1},
        unknown_routes={r: int(r == "ambiguous_geometry") for r in audit.UNKNOWN},
        known_observations={
            k: 1 if k.endswith("_30") or k == "risk_death_20" else 2 for k in audit.TASKS
        },
        missing_observations={k: {"truncated": 1} for k in audit.TASKS if k.endswith("_30")},
    )
    coverage["missing_observations"]["risk_death_20"] = {"event_state_conflict": 1}
    return records, coverage


def test_same_match_second_different_heroes_do_not_cancel_or_disclose_amounts():
    records, coverage = pair()
    result = audit.summarize(iter(records), coverage)
    assert result["cases_per_match_second"] == {"2": 1}
    assert result["groups"]["all"]["total"] == {"cases": 2, "matches": 1}
    assert result["groups"]["all"]["both_complete"]["cases"] == 0
    assert result["groups"]["unknown_route"]["20"]["income_available"]["cases"] == 1
    assert result["groups"]["unknown_route"]["30"]["truncated"]["cases"] == 1
    assert result["groups"]["known_route"]["30"]["available"]["cases"] == 1
    assert result["availability_20_to_30"]["event_state_conflict_to_available"]["cases"] == 1
    assert "private-hero" not in json.dumps(result)
    records[0][-1]["observations"][1]["value"] = 12345
    assert audit.summarize(reversed(records), coverage) == result


@pytest.mark.parametrize(
    "fault",
    [
        "duplicate",
        "case",
        "wrong_clip",
        "wrong_hero",
        "source",
        "clock",
        "counterfactual",
        "future",
        "schema",
        "unknown",
        "route",
        "amount",
        "invalid_risk",
        "risk_conflict",
        "missing",
        "repeated",
        "unexpected",
        "income_conflict",
        "unbalanced",
        "shorter",
        "totals",
        "reasons",
    ],
)
def test_no_silent_case_loss_or_inferred_values(fault):
    records, coverage = pair()
    _, entry, case, action, outcome = records[0]
    rows = outcome["observations"]
    if fault == "duplicate":
        records[1] = records[0]
    elif fault == "case":
        case["match"] = 3
    elif fault == "wrong_clip":
        entry["clip_id"] = records[1][1]["clip_id"]
    elif fault == "wrong_hero":
        records[0] = (*records[0][:-1], records[1][-1])
    elif fault == "source":
        action["input_sha256"] = "d" * 64
    elif fault == "clock":
        entry["t"] = 901
    elif fault == "counterfactual":
        outcome["unchosen_outcomes"] = "observed"
    elif fault == "future":
        action["window_seconds"] = [0, 30]
    elif fault == "schema":
        outcome["schema"] = ACTION_SCHEMA
    elif fault == "unknown":
        action.update(action=None, missing_reason="made_up")
    elif fault == "route":
        action["missing_reason"] = "ambiguous_geometry"
    elif fault == "amount":
        rows[1]["value"] = float("inf")
    elif fault == "invalid_risk":
        rows[0]["value"] = 2
    elif fault == "risk_conflict":
        rows[0]["missing_reason"] = "event_state_conflict"
    elif fault == "missing":
        rows.pop()
    elif fault == "repeated":
        rows.append(rows[0])
    elif fault == "unexpected":
        rows[0].update(value=None, missing_reason="unknown_action")
    elif fault == "income_conflict":
        for row in rows[1:3]:
            row.update(value=None, missing_reason="event_state_conflict")
    elif fault == "unbalanced":
        rows[1].update(value=None, missing_reason="truncated")
    elif fault == "shorter":
        records[0] = record(early="truncated")
    elif fault == "totals":
        coverage["clips"] += 1
    elif fault == "reasons":
        coverage["missing_observations"]["risk_death_20"] = {"truncated": 1}
    with pytest.raises(ValueError):
        audit.summarize(records, coverage)


def test_cli_pins_the_original_receipt_before_reading_any_case(tmp_path, monkeypatch, capsys):
    directory = tmp_path / "PRIVATE-PATH"
    directory.mkdir()
    (directory / "receipt.json").write_bytes(b"{}")
    calls = []
    read = book.read_source_bytes

    def tracked(path):
        calls.append(path.name)
        return read(path)

    monkeypatch.setattr(book, "read_source_bytes", tracked)
    tool = ROOT / "scripts/review_casebook.py"
    monkeypatch.setattr(sys, "argv", [str(tool), "audit-coverage", "--directory", str(directory)])
    with pytest.raises(SystemExit) as error:
        runpy.run_path(str(tool), run_name="__main__")
    result = capsys.readouterr()
    assert error.value.code == 2 and not result.out and "PRIVATE" not in result.err
    assert "book-v2" in result.err and calls == ["receipt.json"]


def test_workflow_joins_exactly_the_authenticated_files(monkeypatch):
    records, coverage = pair()
    entries = [r[1] for r in records]
    catalog = {"matches": [{"match": 1, "clips": entries}], "start": entries[0]["clip_id"]}
    files = {"/catalog.json": book.encoded(catalog)}
    for _, entry, *stages in records:
        for layer, stage in zip(book.LAYERS, stages, strict=True):
            files[f"/{layer}/{entry['clip_id']}.json"] = book.encoded(stage)

    def read(directory, *, publication_sha256):
        assert publication_sha256 == book.PUBLICATION_SHA256
        return files, coverage

    monkeypatch.setattr(book, "read_book", read)
    assert book.audit_coverage(None)["groups"] == audit.summarize(records, coverage)["groups"]


def test_public_distance_gap_uses_all_decisions_and_partitions_missingness():
    groups = public("carry-route-coverage-001")["groups"]
    distance = public("review-camp-distance-20261210")
    assert distance["holdout_payloads_read"] == distance["new_fits"] == 0
    coverage = distance["metrics"]["coverage"]
    population, near, far = (coverage[k] for k in ("all", "near", "far"))
    assert population["distance_missing"]["cases"] == 0
    assert near["cases"] + far["cases"] == population["cases"] == groups["all"]["total"]["cases"]
    assert population["recognized"] == groups["known_route"]["total"]
    assert population["known_income"] == groups["known_route"]["30"]["income_available"]
    assert population["routes"]["unknown"] == groups["unknown_route"]["total"]
    assert (
        population["income_missing"]["unknown_action"]
        == groups["unknown_route"]["30"]["income_available"]
    )
    assert population["truncated"] == groups["all"]["30"]["truncated"]
    gap = 100 * (near["route_recognition_rate"] - far["route_recognition_rate"])
    differences = {}
    for reason in audit.UNKNOWN:
        assert population["unknown_route_reasons"][reason] == groups[reason]["total"]
        n, f = (g["unknown_route_reasons"][reason]["cases"] for g in (near, far))
        assert n + f == groups[reason]["total"]["cases"]
        differences[reason] = 100 * (f / far["cases"] - n / near["cases"])
    # The identity follows from exhaustive reasons. It says nothing causal.
    assert sum(differences.values()) == pytest.approx(gap)
    assert round(gap, 4) == 7.9101
    assert {k: round(v, 4) for k, v in differences.items()} == {
        "ambiguous_geometry": 7.5427,
        "jump_before_commitment": 0.0115,
        "interrupted_before_commitment": 0.3558,
    }


def test_public_casebook_and_two_experiments_reconcile_without_local_data():
    result = public("carry-route-coverage-001")
    anchor = public("review-casebook-enemy-context-20261210")
    old = public("review-casebook-20261210")
    study = public("review-study-development-20261203")
    q17 = public("review-q17-20261208")
    assert anchor["publication_sha256"] == result["publication_sha256"] == book.PUBLICATION_SHA256
    assert (
        anchor["source_report_sha256"]
        == old["origin_report_sha256"]
        == study["report"]["public"]["sha256"]
    )
    assert result["development_only"] and not result["real_fits"]
    assert result["match_seconds"] == old["match_seconds"] == 2067
    assert result["cases_per_match_second"] == {"1": 2060, "2": 7}
    groups = result["groups"]
    audit._check_totals(groups, old["coverage"])
    assert (
        groups["known_route"]["total"]["cases"]
        == study["tasks"]["behavior_route"]["counts"]["eligible"]
    )
    assert groups["all"]["both_complete"] == {"cases": 2041, "matches": 139}
    assert groups["interrupted_before_commitment"]["both_complete"] == {"cases": 21, "matches": 20}
    for task in audit.TASKS:
        length = task[-2:]
        risk = task.startswith("risk_")
        all_rows = groups["all"][length]
        known = all_rows["available"] if risk else groups["known_route"][length]["income_available"]
        assert known["cases"] == study["tasks"][task]["counts"]["eligible"]
        if length == "30":
            base = q17["denominators"][task]
            assert known == {"cases": base["known"], "matches": base["known_matches"]}
            reasons = {"truncated": all_rows["truncated"]["cases"]}
            if risk:
                reasons["event_state_conflict"] = all_rows["event_state_conflict"]["cases"]
            else:
                reasons["unknown_action"] = groups["unknown_route"][length]["income_available"][
                    "cases"
                ]
            assert base["missing_reasons"] == reasons


@pytest.mark.parametrize("mode", ["death", "position", "jump", "exact_700", "ambiguous"])
def test_frozen_route_reasons_are_not_synonyms_for_missing_frames(mode):
    from test_review_study_projection import capture, project

    source = capture()
    frames = source["frames"]
    hero = frames[901]["heroes"][0]
    if mode == "death":
        hero.update(life_state=2, health=0)
    elif mode == "position":
        hero["x"] = None
    elif mode in ("jump", "exact_700"):
        hero["x"] += 701 if mode == "jump" else 700
    else:
        frames[900]["camps"].append(
            dict(
                x=10000,
                y=12000,
                class_name="CDOTA_NeutralSpawner",
                source="replay_native_spawner",
                tick=frames[900]["tick"],
                build=6999,
            )
        )
        for dt in range(1, 7):
            frames[900 + dt]["heroes"][0]["x"] += dt * 300
    observed = project(source)["cases"][0]["observed"]
    assert (
        observed["route_reason"]
        == {
            "death": "interrupted_before_commitment",
            "position": "interrupted_before_commitment",
            "jump": "jump_before_commitment",
            "exact_700": "stayed_near_front",
            "ambiguous": "ambiguous_geometry",
        }[mode]
    )
    assert observed["income"]["30"]["neutral"]["counter"] == 60
    assert movement(
        [(0, 0), (300, 0), (600, 0), (900, 0), None, None, None], (0, 0), [(1300, 0)]
    ) == ("move_to_jungle", "committed_departure")


MATRIX = json.loads((ROOT / "tests/fixtures/review_death_windows.json").read_bytes())
INCOME = json.loads((ROOT / "tests/fixtures/review_income_windows.json").read_bytes())


def _synthetic_rows(short, long):
    rows = record()[-1]["observations"]
    for row in rows:
        status = short if row["task"].endswith("_20") else long
        if status == audit.TRUNCATED or row["task"].startswith("risk_"):
            row.update(
                value=status if type(status) is int else None,
                missing_reason=status if type(status) is str else None,
            )
    return rows


@pytest.mark.parametrize("name,a,b,c,d,accepted", INCOME["cases"])
def test_joint_income_contract_uses_the_original_counters(name, a, b, c, d, accepted):
    sample = record(route="ambiguous_geometry")
    rows = sample[-1]["observations"]
    values = dict(zip(INCOME["columns"][1:-1], (a, b, c, d), strict=True))
    for row in rows:
        key = row["task"].removeprefix("income_")
        h = key.split("_")[-1]
        cut = all(values[f"{kind}_{h}"] is None for kind in ("creep", "neutral"))
        value = values.get(key, None if cut else 0)
        row.update(value=value, missing_reason="truncated" if value is None else None)
    original = json.dumps(rows)
    if accepted:
        expected = tuple(audit.TRUNCATED if x is None else audit.AVAILABLE for x in (a, c))
        assert audit.validate_outcome(sample[-1]) == expected, name
        assert audit._record(*sample)[1] == ("ambiguous_geometry", *expected)
    else:
        with pytest.raises(ValueError):
            audit.validate_outcome(sample[-1])
    assert json.dumps(rows) == original


def test_every_adjacent_cumulative_pair_is_checked_in_duration_order():
    rows = _synthetic_rows(0, audit.CONFLICT)
    extension = [dict(r, task=r["task"][:-2] + "40") for r in rows if r["task"].endswith("_30")]
    next(row for row in rows if row["task"] == "income_neutral_30")["value"] = 1
    with pytest.raises(ValueError, match="income"):
        audit.observation_windows(extension + rows, horizons=(20, 30, 40))


def test_matrix_covers_decisions_for_all_pairs():
    domain = (0, 1, audit.CONFLICT, audit.TRUNCATED)
    assert MATRIX["horizons"] == [20, 30]
    assert MATRIX["columns"] == ["short", "long", "accepted"]
    assert len(MATRIX["cases"]) == 16
    assert {(a, b) for a, b, _ in MATRIX["cases"]} == set(product(domain, repeat=2))
    assert sum(row[2] for row in MATRIX["cases"]) == 11


@pytest.mark.parametrize(("short", "long", "accepted"), MATRIX["cases"])
def test_validate_before_aggregation_and_never_repair_prefix(short, long, accepted, monkeypatch):
    rows = _synthetic_rows(short, long)
    original = json.dumps(rows)
    sample = record()
    sample[-1]["observations"] = rows
    if accepted:
        assert audit.observation_windows(rows) == (short, long)
        assert audit.observation_windows(rows[::-1]) == (short, long)
        _, (_, *states) = audit._record(*sample)
        assert states == [audit.AVAILABLE if type(x) is int else x for x in (short, long)]
    else:
        monkeypatch.setattr(audit, "_section", lambda _: pytest.fail("counted before validation"))
        with pytest.raises(ValueError, match="truncated|Cumulative"):
            audit.summarize([sample], {})
    assert json.dumps(rows) == original


@pytest.mark.parametrize(("short", "long"), [(a, b) for a, b, ok in MATRIX["cases"] if ok])
def test_every_accepted_pair_has_a_witness_under_the_original_projection(short, long):
    hero, t = "synthetic", 900
    events, states = [], {}

    def death(offset, state_offset):
        events.append(
            dict(
                log_type="DEATH",
                target_name=hero,
                t=t + offset,
                target_is_hero_present=True,
                target_is_hero=True,
                target_is_illusion_present=True,
                target_is_illusion=False,
            )
        )
        if state_offset is not None:
            states[state_offset] = 1
            states[state_offset + 1] = 2  # Subsequently respawns.

    if short == 1:
        death(4, 4)
    elif short == audit.CONFLICT:
        death(20, 21 if long == 1 else None)
    if short == 0 and long == 1:
        death(24, 24)
    if long == audit.CONFLICT and short != audit.CONFLICT:
        death(30, None)
    duration = 19 if short == audit.TRUNCATED else 25 if long == audit.TRUNCATED else 30
    frames = {
        t + offset: {"heroes_by_name": {hero: {"life_state": states.get(offset, 0), "health": 300}}}
        for offset in range(duration + 1)
    }
    for h, expected in zip(MATRIX["horizons"], (short, long), strict=True):
        result = projection._death(frames, events, hero, t, h, t + duration)
        assert (result["reason"] or result["target"]) == expected


def test_another_horizon_must_obey_the_same_prefix_rule():
    rows = _synthetic_rows(0, 1)
    extension = [dict(r, task=r["task"][:-2] + "40") for r in rows if r["task"].endswith("_30")]
    assert audit.observation_windows(rows + extension, horizons=(20, 30, 40)) == (0, 1, 1)
    extension[0]["value"] = 0
    with pytest.raises(ValueError, match="Cumulative"):
        audit.observation_windows(rows + extension, horizons=(20, 30, 40))
    for invalid in ((), (30, 20), (20, 20), (20, True), (0, 30), (20.0, 30)):
        with pytest.raises(ValueError, match="horizons"):
            audit.observation_windows(rows, horizons=invalid)


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        {"task": []},
        {"value": True},
        {"value": 0.5},
        {"value": "0"},
        {"value": 10**500},
        {"value": float("nan")},
        {"status": "available"},
        {"missing_reason": []},
        {"value": None, "missing_reason": None},
    ],
)
def test_invalid_observation_shape_or_type_fails_closed(bad):
    rows = _synthetic_rows(0, 1)
    if bad:
        rows[0].update(bad)
    else:
        rows[0] = bad
    with pytest.raises(ValueError):
        audit.observation_windows(rows)


def test_early_geometric_commitment_does_not_require_a_complete_six_second_tail():
    # Reference points stay fixed. Moving away from one and toward the other
    # says nothing about a neutral attack, a clear, or a cause of the movement.
    path = [(x, 0) for x in (100, 350, 600, 900)]
    for tail in ([None] * 3, [(4000, 0)] * 3, path[2::-1]):
        assert movement(path + tail, (0, 0), [(1700, 0)]) == (
            "move_to_jungle",
            "committed_departure",
        )
    assert movement(path[:3] + [None] * 4, (0, 0), [(1700, 0)]) == (
        "unknown",
        "interrupted_before_commitment",
    )


def test_public_four_way_table_collapses_to_exact_registered_coverage():
    # This is a regression on the published table, not a replay of 2,074 private cases.
    text = (ROOT / "docs/review-q17.md").read_text()
    table = text.split("| 20 秒判断 | 30 秒未死亡 |", 1)[1].split("\n\n", 1)[0]
    lines = table.splitlines()[2:]
    assert len(lines) == 4
    labels = ("未死亡", "死亡", "事件与状态冲突", "截断")
    domain = (0, 1, audit.CONFLICT, audit.TRUNCATED)
    counts = Counter()
    for label, short, line in zip(labels, domain, lines, strict=True):
        name, *values = (v.strip() for v in line.strip("|").split("|"))
        assert name == label
        for long, number in zip(domain, map(int, values), strict=True):
            assert number >= 0
            if number:
                a, b = audit._observations(_synthetic_rows(short, long))
                counts[f"{a}_to_{b}"] += number
    original = public("carry-route-coverage-001")["availability_20_to_30"]
    assert counts == {k: v["cases"] for k, v in original.items()}
    assert sum(counts.values()) == 2074


@pytest.mark.parametrize(
    "field, value",
    [
        ("window_seconds", [False, 30]),
        ("window_seconds", [0, 30.0]),
        ("window_seconds", [1, 31]),
        ("schema", "experimental"),
        ("unchosen_outcomes", "known"),
        ("observations", None),
    ],
)
def test_semantic_window_check_requires_the_v2_contract(field, value):
    outcome = record()[-1]
    outcome[field] = value
    with pytest.raises(ValueError):
        audit.validate_outcome(outcome)
