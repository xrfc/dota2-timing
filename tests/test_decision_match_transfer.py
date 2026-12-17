"""Independent denominators, missing evidence, sealed inputs and negative controls."""

import hashlib
import json
import os
import subprocess
import sys
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

import pytest

from dota_items.contracts.decision_match import CHAPTERS, TRANSFER_MATCHES
from dota_items.data.decision_transfer_metrics import FORECASTS, sensitivity
from dota_items.storage import json_bytes
from dota_items.workflow import decision_transfer_audit as audit
from dota_items.workflow import decision_transfer_cases as cases
from dota_items.workflow.decision_match import MatchBook
from dota_items.workflow.decision_transfer import TransferBook

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / "docs/acceptance"
BLOCKS = json.loads((CHECKS / "decision-transfer-plan-001.json").read_bytes())["blocks"]


@pytest.fixture(scope="module")
def report():
    return audit.transfer_audit(details=True)


def test_all_authored_inputs_stay_in_their_own_catalog(report):
    games = report["games"]
    assert report["schedule"] == {"matches": 24, "starts": 384, "first": 192}
    assert [g["match_id"] for g in games] == list(TRANSFER_MATCHES)
    assert [g["match_id"] for g in games if not g["counts"]["shown"]] == [524]
    original = {i["selection_id"] for i in MatchBook().catalog()["items"]}
    items = TransferBook().catalog()["items"]
    assert len({i["selection_id"] for i in items} - original) == 384
    assert Counter(i["team"] for i in items) == {2: 192, 3: 192}
    for actual, item in zip((r for g in games for r in g["starts"]), items, strict=True):
        assert item == {k: actual[k] for k in item}
        assert actual["offset"] == actual["second"] - CHAPTERS[item["index"]][1]
        assert actual["timing"]["wait"] == 0
        for e in actual["commands"] + actual["witnesses"] + actual["context"] + actual["late"]:
            assert e["index"] == item["index"] and e["known"][0] <= item["second"] + 30
            assert e["id"].startswith(f"{item['match_id']}.{item['player_slot']}.{item['index']}.")
    assert report["records"]["projected_records"] > report["records"]["distinct_records"]
    with pytest.raises(ValueError, match="schedule"):
        MatchBook(cases.TransferSource())


def test_order_is_committed_before_opening_the_next_table(monkeypatch):
    calls = []
    original = cases.register

    def note(name):
        calls.append(name)
        return original(name)

    verify = audit._verify

    def track(name, value):
        verify(name, value)
        calls.append(name)

    collect = audit._cards

    def cards(rows):
        calls.append("cards")
        return collect(rows)

    monkeypatch.setattr(cases, "register", note)
    monkeypatch.setattr(audit, "register", note)
    monkeypatch.setattr(audit, "_verify", track)
    monkeypatch.setattr(audit, "_cards", cards)
    summary = audit.transfer_audit()
    assert calls[:11] == [
        "plan",
        "observations",
        "observations",
        "timing",
        "commands",
        "events",
        "evidence",
        "ranking",
        "spread",
        "cards",
        "reference",
    ]
    assert calls.count("cards") == 2
    assert not {"games", "starts"} & summary.keys()
    assert json_bytes(summary) == (CHECKS / "decision-transfer-001.json").read_bytes()


@pytest.mark.parametrize("name", cases.INPUTS)
def test_even_whitespace_changes_to_each_register_stop_the_reader(monkeypatch, name):
    read = cases.read_source_bytes
    monkeypatch.setattr(cases, "read_source_bytes", lambda path: read(path) + b" ")
    with pytest.raises(ValueError, match="register"):
        cases.register(name)


def test_unregistered_rule_source_cannot_be_scored(monkeypatch):
    read = audit.read_source_bytes

    def changed(path):
        return read(path) + (b" " if path.name == "decision_match_timing.py" else b"")

    monkeypatch.setattr(audit, "read_source_bytes", changed)
    monkeypatch.setattr(audit, "TransferBook", lambda: pytest.fail("Opened a changed comparison"))
    with pytest.raises(ValueError, match="decision_match_timing"):
        audit.transfer_audit()


def test_scoring_cannot_change_the_uniform_order(monkeypatch):
    score = audit.score

    def changed(*args, **kwargs):
        row = score(*args, **kwargs)
        if row["reference_count"]:
            row["methods"]["uniform"]["top3"]["selected"].reverse()
        return row

    monkeypatch.setattr(audit, "score", changed)
    with pytest.raises(ValueError, match="changed a transfer display"):
        audit.transfer_audit()


def test_paired_counts_follow_first_seconds_even_if_later_clips_have_an_answer(report):
    f = report["forecast"]
    starts = [r for g in report["games"] for r in g["starts"]]
    assert f["gate"]["passed"] is False
    assert [k for k, v in f["gate"]["checks"].items() if not v] == ["without_each_block"]
    assert f["first"]["original"]["evaluable"]["n"] == 165
    assert f["first"]["timing"]["evaluable"]["n"] == 168
    assert f["first"]["timing"]["assessable"]["n"] == 169
    assert f["first"]["common"]["evaluable"]["n"] == 164
    assert f["paired"]["empty"] == [524]
    assert f["paired"]["wins"]["original"] == dict(ahead=12, tied=6, behind=5)
    assert f["paired"]["wins"]["always_yes"] == dict(ahead=6, tied=13, behind=4)
    assert f["paired"]["overall"]["margins"]["original"]["numerator"] == 1333
    assert f["paired"]["without_block"]["premise"]["margins"]["original"]["numerator"] < 0
    assert f["paired"]["without_block"]["visibility"]["margins"]["always_yes"]["numerator"] == 0
    assert f["both"]["timing"]["outcomes"] == dict(yes=199, no=141, unknown=36, conflict=8)
    assert any(
        a["outcome"] == "unknown" and b["outcome"] == "yes"
        for a, b in zip(starts[::2], starts[1::2], strict=True)
    )
    for label, rows in (("first", starts[::2]), ("second", starts[1::2]), ("both", starts)):
        common = [
            r
            for r in rows
            if r["outcome"] in ("yes", "no")
            and "unknown" not in (r["original"], r["timing"]["prediction"])
        ]
        metrics = f[label]["common"]
        assert metrics["evaluable"]["n"] == len(common)
        assert metrics["evaluable"]["d"] == len(rows)
        for key in FORECASTS:
            actual = [
                r["timing"]["prediction"]
                if key == "timing"
                else "yes"
                if key == "always_yes"
                else r["original"]
                for r in common
            ]
            assert metrics[key]["n"] == sum(
                r["outcome"] == g for r, g in zip(common, actual, strict=True)
            )
            assert metrics[key]["d"] == len(common)


def _contrast(game_values, tests, methods):
    def check(sample, row):
        ids = set(sample) & game_values.keys()
        assert len(ids) == row["games"]
        chosen, *benchmarks = methods
        for k in benchmarks:
            v = row["margins"][k]
            if not ids:
                assert v is None
                continue
            exact = sum(game_values[m][chosen] - game_values[m][k] for m in ids) / len(ids)
            assert exact == Fraction(v["numerator"], v["denominator"])

    check(TRANSFER_MATCHES, tests["overall"])
    for m in TRANSFER_MATCHES:
        check(set(TRANSFER_MATCHES) - {m}, tests["without_game"][str(m)])
    for k, b in BLOCKS.items():
        check(b, tests["by_block"][k])
        check(set(TRANSFER_MATCHES) - set(b), tests["without_block"][k])


def test_recompute_each_omission_from_the_individual_first_answers(report):
    rates = {}
    for game in report["games"]:
        group = [
            r
            for r in game["starts"][::2]
            if r["outcome"] in ("yes", "no")
            and "unknown" not in (r["original"], r["timing"]["prediction"])
        ]
        if group:
            rates[game["match_id"]] = dict(
                timing=Fraction(
                    sum(r["timing"]["prediction"] == r["outcome"] for r in group), len(group)
                ),
                original=Fraction(sum(r["original"] == r["outcome"] for r in group), len(group)),
                always_yes=Fraction(sum(r["outcome"] == "yes" for r in group), len(group)),
            )
    _contrast(rates, report["forecast"]["paired"], FORECASTS)


def test_three_orders_share_the_same_handwritten_references_at_each_cutoff(report):
    examples = json.loads((CHECKS / "decision-transfer-reference-001.json").read_bytes())[
        "examples"
    ]
    assert len(examples) == 103 and report["review"]["references"] == len(examples)
    methods = ("spread", "ranked", "uniform")
    for size in ("top3", "top5"):
        values = {"recall": {}, "risk_recall": {}, "positive_recall": {}}
        for game in report["games"]:
            m = game["match_id"]
            refs = [tuple(r) for r in examples if r[0] == m]
            hits = {}
            capacity = min(int(size[-1]), game["counts"]["candidates"])
            for k in methods:
                choices = game["methods"][k][size]["selected"]
                assert len(choices) == capacity
                assert len({c["direct"] for c in choices}) == capacity
                # One unique aim per chapter in this register. Match from
                # timestamp and direction, without using score() or its IDs.
                hits[k] = {
                    r
                    for c in choices
                    for r in refs
                    if abs(c["second"] - r[1]) <= 1 and (c["topic"], c["role"]) == r[2:]
                }
                assert hits[k] == {tuple(c["reference"]) for c in choices if c["reference"]}
            for title, measure in values.items():
                group = {r for r in refs if title == "recall" or title.startswith(r[3])}
                if group:
                    measure[m] = {k: Fraction(len(group & hits[k]), len(group)) for k in methods}
        comp = report["review"]["comparisons"][size]
        for label, measure in values.items():
            _contrast(measure, comp[label], methods)
    review = report["review"]
    assert review["gate"]["passed"] is False
    assert review["gate"]["checks"]["retained_support"] is False
    for k, total, risk, pos in (
        ("ranked", 74, 51, 23),
        ("spread", 67, 42, 25),
        ("uniform", 69, 39, 30),
    ):
        selection = review["pooled"][k]["top5"]
        assert selection["precision"]["n"] == total and selection["precision"]["d"] == 112
        assert selection["risk_recall"]["n"] == risk and selection["risk_recall"]["d"] == 55
        assert selection["positive_recall"]["n"] == pos and selection["positive_recall"]["d"] == 48
    top = review["comparisons"]["top5"]
    assert top["support"]["hits"] == dict(ranked=11, uniform=11, spread=9)
    assert top["support"]["dropped"] == top["pressure_support"]["dropped"] == [511, 523]
    assert top["pressure_support"]["references"] == 6
    assert [
        top["changes"][k]["count"] for k in ("both", "ranked_only", "spread_only", "neither")
    ] == [47, 27, 20, 9]


def test_zero_question_group_and_exact_tie_are_not_positive():
    def row(n, d):
        return {k: dict(n=n if k == "timing" else 0, d=d) for k in FORECASTS}

    games = {1: row(1, 10**8), 2: row(0, 0)}
    outcome = sensitivity(games, FORECASTS, {"one": [1], "two": [2]})
    assert outcome["overall"]["margins"]["original"]["rate"] == 0
    assert outcome["checks"]["overall"] is True
    assert outcome["checks"]["without_each_game"] is False
    assert outcome["by_block"]["two"]["margins"]["original"] is None
    assert outcome["by_block"]["two"]["rates"]["timing"] is None
    assert not sensitivity({1: row(0, 1)}, FORECASTS, {"a": [1]})["checks"]["overall"]
    with pytest.raises(ValueError, match="blocks"):
        sensitivity(games, FORECASTS, {"one": [1], "two": [1]})
    for invalid in (dict(n=0, d=2), dict(n=True, d=0), dict(n=2, d=1)):
        changed = deepcopy(games)
        changed[1]["timing"] = invalid
        with pytest.raises(ValueError, match="denominator"):
            sensitivity(changed, FORECASTS, {"a": [1, 2]})


@pytest.mark.parametrize(
    "option", [["--with-local"], ["--directory", "somewhere"], ["--open-windows"]]
)
def test_synthetic_transfer_command_refuses_private_options(option):
    p = subprocess.run(
        [sys.executable, "-B", "-S", "scripts/review_casebook.py", "transfer-audit", *option],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": "src"},
        capture_output=True,
        timeout=30,
    )
    assert p.returncode == 2 and p.stdout == b""


def test_late_payments_are_context_only_and_never_confirm_the_first_clip(report):
    clips = [r for g in report["games"] for r in g["starts"]]
    late = [(p, q) for p, q in zip(clips[::2], clips[1::2], strict=True) if p["late"]]
    assert [p["match_id"] for p, _ in late] == [508, 520]
    for p, q in late:
        (payment,) = p["late"]
        assert p["outcome"] == "unknown" and q["outcome"] == "yes"
        assert payment["kind"] == "payment" and payment["known"][1] == (41 + 8) * 30 + 1 + 3
        assert payment not in p["witnesses"] + p["context"] and payment in q["witnesses"]
    assert len(late) == sum(len(p["late"]) for p in clips)


def test_registered_report_exact_bytes(report):
    assert hashlib.sha256(json_bytes(report)).hexdigest() == (
        "14a380d736db41d6a16f52679ad10b843e64b0c66b54a9d199a4d4376585ea15"
    )
