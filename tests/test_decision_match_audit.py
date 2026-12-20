"""Public match audit, starting at the schedule and recorded source events."""

import json
import os
import subprocess
import sys
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest

from dota_items.workflow.decision_match import audit as audit
from dota_items.workflow.decision_match import world as world

ROOT = Path(__file__).resolve().parents[1]
MATCHES = list(range(401, 411))
INPUTS = {
    "plan": "5ae02b0908ca1a482ec944ddcedd2540417614a57d9ad0984c1a575253c3178a",
    "reference": "6effb015699f3c147d140dedf7e9e46b2629d14f79884628d479133d442078a5",
}


def _bytes(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False).encode()


def _fraction(pair, n, d):
    assert pair == {"n": n, "d": d, "rate": round(n / d, 6) if d else None}


@pytest.fixture(scope="module")
def run():
    # Observe one real production run. Source readers are not replaced with canned answers.
    inputs, all_rows, points, rankings, locks, scored = {}, [], [], {}, set(), []
    read = audit.read_source_bytes
    digest, blind, rank, score = audit.protocol_digest, audit.blind_metrics, audit.rank, audit.score
    chapter = world._chapter

    def read_register(path):
        kind = "plan" if not inputs else "reference"
        assert path == ROOT / "docs/acceptance" / f"decision-progression-{kind}-001.json"
        if kind == "reference":
            assert list(rankings) == MATCHES and "selection" in locks and not scored
        assert kind not in inputs
        raw = inputs[kind] = read(path)
        assert sha256(raw).hexdigest() == INPUTS[kind]
        return raw

    def seal(value):
        if isinstance(value, list) and value and isinstance(value[0], dict):
            if value[0].get("stage") == "observation":
                assert len(value) == 160
                locks.add("observation")
        if isinstance(value, list) and value and isinstance(value[0], list):
            if value == all_rows:
                locks.add("witnesses")
        if isinstance(value, dict) and list(value) == MATCHES:
            if all(isinstance(r, dict) and "clips" in r for r in value.values()):
                assert list(rankings) == MATCHES
                locks.add("selection")
        return digest(value)

    class Recorded(audit.MatchBook):
        def freeze(self, *args, **kwargs):
            frozen = super().freeze(*args, **kwargs)
            assert list(inputs) == ["plan"] and len(frozen) == 160
            points.extend(deepcopy(p) for _, p in frozen)
            return frozen

        def witnesses(self, frozen):
            assert "observation" in locks
            rows = super().witnesses(frozen)
            all_rows.extend(deepcopy(rows))
            return rows

    def late_reader(*args):
        # Includes even cache hits and the command-only reader.
        assert len(points) == 160 and "observation" in locks
        return chapter(*args)

    def check_blind(before, rows):
        assert points == before and len(rows) == 160
        assert "witnesses" in locks
        for point, (p, _, _) in zip(before, rows, strict=True):
            assert point is not p and point["forecast"] is not p["forecast"]
            assert point["state"] is not p["state"]
        assert list(inputs) == ["plan"] and not rankings
        result = blind(before, rows)
        locks.add("blind")
        return result

    def check_rank(rows):
        assert list(inputs) == ["plan"] and "blind" in locks
        assert len(rows) == 16
        game = rows[0][0]["item"]["match_id"]
        assert game not in rankings
        result = rank(rows)
        rankings[game] = deepcopy(result)
        return result

    def check_score(rows, selection, examples):
        assert "reference" in inputs
        game = rows[0][0]["item"]["match_id"]
        assert rankings[game] == selection
        scored.append(game)
        return score(rows, selection, examples)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(audit, "read_source_bytes", read_register)
        patch.setattr(audit, "protocol_digest", seal)
        patch.setattr(audit, "MatchBook", Recorded)
        patch.setattr(world, "_chapter", late_reader)
        patch.setattr(audit, "blind_metrics", check_blind)
        patch.setattr(audit, "rank", check_rank)
        patch.setattr(audit, "score", check_score)
        body = audit.match_audit(details=True)
    assert scored == MATCHES
    return SimpleNamespace(
        inputs=inputs,
        points=points,
        rows=all_rows,
        rankings=rankings,
        body=body,
    )


def test_authoritative_seals_and_order(run):
    report = run.body
    assert report["schema"] == "carry-journey-report/1"
    assert report["source"] == "carry-journey/1"
    assert report["scope"] == "synthetic-only"
    assert report["inputs"] == INPUTS
    assert report["observations"] == sha256(_bytes(run.points)).hexdigest()
    assert report["witnesses"] == sha256(_bytes(run.rows)).hexdigest()
    assert report["selections"] == sha256(_bytes(run.rankings)).hexdigest()
    starts = [
        (m, t + d)
        for m in MATCHES
        for t in (18, 41, 46, 188, 715, 1140, 2140, 2290)
        for d in (0, 1)
    ]
    assert [(s["match_id"], s["second"]) for s in report["schedule"]] == starts
    for i, (point, row, slot) in enumerate(
        zip(run.points, run.rows, report["schedule"], strict=True), 1
    ):
        assert point == row[0]
        assert slot["number"] == i
        assert slot["unchosen"] == "unknown"
        assert slot["windows"] == row[2]["windows"]
        assert slot["status"] == point["state"]["status"]
        for k in ("forecast", "case_id", "selection_id"):
            assert slot[k] == point[k]
        assert slot["commands"] == [
            cmd["id"] for cmd in row[1]["events"] if cmd["index"] == slot["index"]
        ]


def _command(*flags, seed="12"):
    return subprocess.run(
        [sys.executable, "-B", "-S", "scripts/review_casebook.py", "match-audit", *flags],
        cwd=ROOT,
        capture_output=True,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONHASHSEED": seed},
        timeout=60,
    )


def test_public_cli_recomputes_the_frozen_run_without_third_party_packages(run):
    detail = _command("--details")
    assert detail.returncode == 0 and not detail.stderr
    assert detail.stdout == _bytes(run.body) + b"\n"
    assert sha256(detail.stdout).hexdigest() == (
        "4bd0749025c56177c7a3b9261321f38a3ad28810bb8e30d81fcc2a3d96ba1de3"
    )
    assert str(ROOT).encode() not in detail.stdout
    summary = _command(seed="95")
    assert summary.returncode == 0 and not summary.stderr
    assert summary.stdout == (ROOT / "docs/acceptance/decision-progression-001.json").read_bytes()
    report = json.loads(summary.stdout)
    assert "schedule" not in report and "trace" not in report
    assert report["blind"] == {k: v for k, v in run.body["blind"].items() if k != "exceptions"}
    for k in ("observations", "witnesses", "selections", "inputs", "retrospective"):
        assert report[k] == run.body[k]
    for brief, full in zip(report["matches"], run.body["matches"], strict=True):
        expected = full["methods"]["ranked"]["top5"]["selected"]
        assert brief["shown"] == [
            {k: v for k, v in r.items() if k != "selection_id"} for r in expected
        ]
        for k in ("counts", "references", "reference_count", "match_id"):
            assert brief[k] == full[k]
        for method, sizes in brief["methods"].items():
            for cut, fields in sizes.items():
                expanded = full["methods"][method][cut]
                assert fields == {k: v for k, v in expanded.items() if k != "selected"}


@pytest.mark.parametrize(
    "flags", [("--directory", "made-up-example"), ("--with-local",), ("--open-windows",)]
)
def test_command_rejects_local_options_before_output(flags):
    result = _command("--details", *flags)
    assert result.returncode == 2 and not result.stdout


@pytest.mark.parametrize("kind", ["plan", "reference"])
def test_even_semantically_equivalent_register_with_wrong_digest_is_rejected(
    run, monkeypatch, kind
):
    monkeypatch.setattr(audit, "read_source_bytes", lambda _: run.inputs[kind] + b"\n")
    with pytest.raises(ValueError):
        audit._locked(kind)


def test_wrong_version_or_reordered_schedule_cannot_change_the_denominator(run):
    plan = json.loads(run.inputs["plan"])
    with pytest.raises(ValueError):
        audit._scope(dict(plan, source="carry-journey/2"), run.points)
    with pytest.raises(ValueError):
        audit._scope(dict(plan, windows=[6, 8, 19, 30]), run.points)
    with pytest.raises(ValueError):
        audit._scope(plan, run.points[:-1])
    with pytest.raises(ValueError):
        audit._scope(plan, run.points[::-1])


@pytest.mark.parametrize("fault", ["order", "foreign", "clock"])
def test_late_projection_error_stops_before_the_checklist(run, monkeypatch, fault):
    def damaged(_, frozen):
        rows = deepcopy(run.rows)
        if fault == "order":
            rows[:2] = rows[1::-1]
        elif fault == "foreign":
            rows[0][1] = rows[16][1]
        else:
            rows[0][2]["events"][0]["known"][2] += 1
        return rows

    def read(path):
        assert path.name == "decision-progression-plan-001.json"
        return run.inputs["plan"]

    monkeypatch.setattr(audit.MatchBook, "witnesses", damaged)
    monkeypatch.setattr(audit, "read_source_bytes", read)
    with pytest.raises(ValueError):
        audit.match_audit(details=True)


def test_all_claims_and_missed_predictions_can_be_rebuilt_from_unfiltered_schedule(run):
    plan = json.loads(run.inputs["plan"])
    counts = Counter()
    missed = set()
    for s in run.body["schedule"]:
        goal, span, _ = plan["primary"][s["topic"]]
        forecast = s["forecast"]
        assert forecast["goal"] == goal and forecast["span"] == span
        guess = forecast["prediction"]
        window = next(w for w in s["windows"] if w["span"] == span)
        actual = window["goals"][goal]["status"]
        counts[guess, actual] += 1
        if guess == "unknown" or guess != actual:
            missed.add(s["number"])
    assert counts["yes", "yes"] == 58
    assert counts["no", "no"] == 16
    assert counts["yes", "no"] == 22
    assert counts["no", "yes"] == 20
    blind = run.body["blind"]
    assert {r["number"] for r in blind["exceptions"]} == missed
    assert len(blind["exceptions"]) == len(missed) == 86
    assert blind["exception_counts"] == Counter(r["reason"] for r in blind["exceptions"])
    primary = blind["primary"]
    assert primary["scheduled"] == 160
    assert primary["outcomes"] == {"yes": 80, "no": 42, "unknown": 34, "conflict": 4}
    _fraction(primary["answered"], 130, 160)
    _fraction(primary["assessable"], 122, 160)
    _fraction(primary["accuracy"], 74, 116)
    _fraction(primary["always_yes_paired"], 78, 116)
    _fraction(primary["always_yes"], 80, 122)


def test_overlapping_projections_and_repeated_starts_are_counted_separately(run):
    seen = {}
    projections = 0
    commands = set()
    pending = Counter()
    for p, a, o in run.rows:
        item = p["item"]
        for e in a["events"] + o["events"]:
            assert e["id"].startswith(f"{item['match_id']}.{item['player_slot']}.")
            assert seen.setdefault(e["id"], e) == e
            projections += 1
        commands.update(e["id"] for e in a["events"])
        for e in o["events"]:
            if (e["index"], e["life"], e["actor"]) != (
                item["index"],
                p["state"]["life"],
                p["state"]["actor"],
            ):
                continue
            for span in (6, 8, 20, 30):
                end = (item["second"] + span) * 30 + 1
                pending[str(span)] += e["occurred"][1] <= end < e["known"][1]
    audit_counts = run.body["blind"]["overlap"]
    assert projections == audit_counts["projected_records"] > len(seen)
    assert len(seen) == audit_counts["distinct_records"]
    assert len(commands) == audit_counts["distinct_commands"]
    assert len(seen) - len(commands) == audit_counts["distinct_results"]
    kinds = Counter(r["kind"] for r in seen.values())
    assert kinds["close"] == audit_counts["distinct_seals"]
    assert kinds["gap"] == audit_counts["distinct_gaps"]
    assert (
        len(seen) - len(commands) - kinds["close"] - kinds["gap"]
        == audit_counts["distinct_observations"]
    )
    assert pending == audit_counts["pending_in_result_windows"]
    assert pending["6"] > 0 and pending["8"] > 0 and pending["30"] == 0
    trace = [row for rows in run.body["trace"].values() for row in rows]
    for r in trace:
        if not r["eligible"]:
            continue
        a, o = seen[r["command"]], seen[r["direct"]]
        assert a["id"] in commands and o["id"] not in commands
        assert a["occurred"] <= o["occurred"]
        assert a["id"].split(".")[:-1] == o["id"].split(".")[:-1]
        assert a["actor"] == o["actor"]
    funnel = run.body["retrospective"]["counts"]
    assert len({r["selection_id"] for r in trace}) == funnel["trigger_seconds"] == 144
    assert len(trace) == funnel["raw"] == 160
    assert len({r["direct"] for r in trace}) == funnel["direct_events"] == 99
    assert sum(r["eligible"] for r in trace) == funnel["eligible"] == 134
    assert funnel["reasons"] == Counter(r["reason"] for r in trace)
    assert funnel["representatives"] == funnel["candidates"] == 61
    assert len({r["direct"] for r in trace if r["reason"] == "shown"}) == funnel["shown"] == 43


def test_scorer_cannot_change_observations_or_results_after_blind_scoring(monkeypatch):
    original = audit.score
    touched = []

    def edit(rows, ranking, examples):
        result = original(rows, ranking, examples)
        if result["match_id"] == 401:
            rows[0][0]["forecast"]["prediction"] = "no"
            rows[0][2]["windows"][0]["cash"] = 991
            touched.append(401)
        return result

    monkeypatch.setattr(audit, "score", edit)
    with pytest.raises(ValueError):
        audit.match_audit(details=True)
    assert touched == [401]


@pytest.mark.parametrize(
    "method,k,slots,hits,risk,positive",
    [
        ("ranked", 3, 27, 14, 8, 6),
        ("uniform", 3, 27, 10, 3, 7),
        ("ranked", 5, 43, 22, 10, 12),
        ("uniform", 5, 43, 25, 10, 15),
    ],
)
def test_displays_against_the_frozen_checklist(run, method, k, slots, hits, risk, positive):
    # This register has no overlapping claims for a selected start. Count
    # eligible pairs directly, without the production assignment routine.
    register = json.loads(run.inputs["reference"])["examples"]
    all_refs = {tuple(r) for r in register}
    assert len(register) == len(all_refs) == 31
    assert sum(r[3] == "risk" for r in all_refs) == 11
    games = run.body["matches"]
    taken = []
    used = []
    for game in games:
        m = game["match_id"]
        refs = {ref for ref in all_refs if ref[0] == m}
        assert len(refs) == game["reference_count"]
        trace = run.body["trace"][str(m)]
        available = [r for r in trace if r["reason"] in {"shown", "limit"}]
        if method == "ranked":
            wanted = available[:k]
        else:
            ordered = sorted(available, key=lambda c: c["second"])
            n = len(ordered)
            step = n / min(n, k) if n else 0
            wanted = [ordered[int((i + 0.5) * step)] for i in range(min(n, k))]
        result = game["methods"][method][f"top{k}"]
        shown = result["selected"]
        assert result["shown"] == len(shown) == (0 if m == 403 else min(3 if m == 408 else 5, k))
        matched = set()
        unlisted = []
        for card, expected in zip(shown, wanted, strict=True):
            assert all(card[field] == expected[field] for field in card if field != "reference")
            candidates = {
                ref
                for ref in refs
                if ref[2:] == (card["topic"], card["role"]) and abs(ref[1] - card["second"]) <= 1
            }
            assert len(candidates) <= 1 and not candidates.intersection(matched)
            if candidates:
                assert tuple(card["reference"]) in candidates
                matched.update(candidates)
            else:
                assert card["reference"] is None
                unlisted.append(card["second"])
            taken.append(card["direct"])
        assert result["false_positives"] == unlisted
        assert {tuple(r) for r in result["misses"]} == refs - matched
        _fraction(result["precision"], len(matched), len(shown))
        _fraction(result["recall"], len(matched), len(refs))
        used.extend(matched)
    summary = run.body["retrospective"]
    assert summary["empty_matches"] == [403]
    assert len(used) == len(set(used)) == hits
    assert sum(ref[3] == "risk" for ref in used) == risk
    assert sum(ref[3] == "positive" for ref in used) == positive
    assert len(taken) == len(set(taken)) == slots
    totals = summary["methods"][method][f"top{k}"]
    _fraction(totals["precision"], hits, slots)
    _fraction(totals["recall"], hits, 31)
    _fraction(totals["positive_recall"], positive, 20)
    _fraction(totals["risk_recall"], risk, 11)
    _fraction(totals["mean_abs_seconds"], 0, hits)
    _fraction(totals["duplicate_direct"], 0, slots)
    _fraction(totals["duplicate_references"], 0, slots)
    _fraction(totals["evidenced"], slots, slots)
    _fraction(totals["primary_window_complete"], slots, slots)
    assert totals["false_positives"] == slots - hits and totals["misses"] == 31 - hits


def test_late_support_and_defense_misses_trace_to_display_limit(run):
    missed = {}
    for game in run.body["matches"]:
        for row in game["references"]:
            if row["reason"] == "shown":
                continue
            m, t, topic, role = row["example"]
            assert row["reason"] == "limit" and row["stage_hits"] == [2, 2, 1, 1, 0]
            assert len(row["ranks"]) == 1
            missed[m, t] = row["ranks"][0]
            witness = next(
                r
                for r in run.body["trace"][str(m)]
                if r["ordinal"] == r["retained"] and r["rank"] == missed[m, t]
            )
            assert (witness["second"], witness["topic"], witness["role"]) == (t, topic, role)
    assert missed == {
        (401, 1140): 6,
        (401, 2140): 7,
        (401, 2290): 8,
        (402, 1140): 6,
        (402, 2290): 8,
        (404, 1140): 6,
        (404, 2290): 8,
        (407, 2290): 7,
        (410, 1140): 6,
    }
    assert run.body["retrospective"]["reference_disposition"] == {"shown": 22, "limit": 9}
