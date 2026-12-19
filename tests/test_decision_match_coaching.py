"""Audit the synthetic practice extension, including the comparisons it loses."""

import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
from random import Random

import pytest
from test_decision_match_timing import INDICES, boundary

from dota_items.contracts.decision_match import CHAPTERS, MATCHES, PRIMARY
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.decision_match_ranking import CLIP_KEYS, arrange, rank, spread
from dota_items.data.decision_match_scores import (
    blind_metrics,
    compare_guesses,
    score,
    total_scores,
)
from dota_items.data.decision_match_timing import timing
from dota_items.data.decision_metrics import ratio
from dota_items.workflow import decision_match_coaching as audit
from dota_items.workflow import decision_match_world as world
from dota_items.workflow.decision_match import MatchBook

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def games():
    book = MatchBook()
    return {m: book.witnesses(book.freeze(m)) for m in MATCHES}


@pytest.fixture(scope="module")
def report():
    return audit.coaching_audit(details=True)


def test_all_six_predictions_survive_opposite_witnessed_futures(games):
    # Preserve both opening observations of each chapter, life and every
    # action. Omit only selected later events, keeping the usual seals.
    withheld = ("join", "payment", "join", "damage", "clear", "damage", "join", "escape")

    def alternate(s):
        return tuple(
            e
            for e in world.results(s)
            if e.kind != withheld[e.index] or e.occurred[0] <= CHAPTERS[e.index][1] + 1
        )

    book = MatchBook()
    frozen = book.freeze(401)
    predictions = {p["selection_id"]: timing(s.selection, s.state) for s, p in frozen}
    book._read_results = alternate
    changed = book.witnesses(frozen)
    assert [(p, a) for p, a, _ in games[401]] == [(p, a) for p, a, _ in changed]
    assert {p["item"]["topic"] for p, _, _ in changed} == PRIMARY.keys()
    assert blind_metrics([p for _, p in frozen], changed)["primary"]["outcomes"]["no"] == 16
    assert compare_guesses(games[401], predictions)["timing"]["accuracy"] == ratio(16, 16)
    assert compare_guesses(changed, predictions)["timing"]["accuracy"] == ratio(0, 16)
    assert predictions == {p["selection_id"]: timing(s.selection, s.state) for s, p in frozen}


def test_commit_both_before_outcomes_and_both_orders_before_checklist(monkeypatch):
    seen, ranked, locked = set(), [], []
    witness, original, choose, read = MatchBook.witnesses, audit.rank, audit.spread, audit._locked

    def before(start, state):
        assert not locked and start.selection_id not in seen
        seen.add(start.selection_id)
        return timing(start, state)

    def after(book, frozen):
        assert len(seen) == len(frozen) == 160
        locked.append("observations")
        return witness(book, frozen)

    def ranking(rows):
        assert locked == ["observations"]
        ranked.append(rows[0][0]["item"]["match_id"])
        return original(rows)

    def order(rows):
        assert ranked == list(MATCHES) and "reference" not in locked
        locked.append("selection")
        return choose(rows)

    def register(key):
        if key == "reference":
            assert locked == ["observations"] + ["selection"] * 10
            locked.append(key)
        return read(key)

    monkeypatch.setattr(audit, "timing", before)
    monkeypatch.setattr(MatchBook, "witnesses", after)
    monkeypatch.setattr(audit, "rank", ranking)
    monkeypatch.setattr(audit, "spread", order)
    monkeypatch.setattr(audit, "_locked", register)
    audit.coaching_audit()
    assert locked[-1] == "reference"


def test_changed_plan_or_baseline_must_stop_before_score(monkeypatch):
    read = audit.read_source_bytes
    monkeypatch.setattr(audit, "read_source_bytes", lambda path: read(path) + b" ")
    with pytest.raises(ValueError, match="plan"):
        audit.coaching_audit()
    monkeypatch.setattr(audit, "read_source_bytes", read)
    for key in audit._BASE:
        with monkeypatch.context() as patch:
            patch.setitem(audit._BASE, key, "0" * 64)
            patch.setattr(audit, "score", lambda *_a, **_k: pytest.fail("read scores before lock"))
            with pytest.raises(ValueError, match=key):
                audit.coaching_audit()


@pytest.mark.parametrize("kind", ("guess", "order"))
def test_changes_after_lock_are_rejected(monkeypatch, kind):
    def edited(rows, predictions, details):
        result = forecasts(rows, predictions, details)
        next(iter(predictions.values()))["wait"] = 1
        return result

    def mutation(rows, ranking, examples, *, alternative):
        result = score(rows, ranking, examples, alternative=alternative)
        alternative["omitted"].append({})
        return result

    forecasts = audit._forecasts
    if kind == "guess":
        monkeypatch.setattr(audit, "_forecasts", edited)
    else:
        monkeypatch.setattr(audit, "score", mutation)
    with pytest.raises(ValueError, match="sealed"):
        audit.coaching_audit()


def test_paired_correctness_coverage_and_unresolved_are_separate(report):
    blind = report["blind"]
    main = blind["all"]
    assert main["original"]["accuracy"] == ratio(74, 116)
    assert main["timing"]["accuracy"] == ratio(84, 114)
    assert main["timing"]["false_yes"] == 26
    assert main["timing"]["false_no"] == 4
    assert main["common"] == dict(
        evaluable=ratio(112, 160),
        original=ratio(72, 112),
        timing=ratio(82, 112),
        always_yes=ratio(76, 112),
        both_right=68,
        both_wrong=26,
        original_only=4,
        timing_only=14,
    )
    starts = blind["starts"]
    assert len(starts) == len({r["number"] for r in starts}) == 160
    assert protocol_digest({r["selection_id"]: r["timing"] for r in starts}) == report["forecasts"]
    assert (
        protocol_digest({g["match_id"]: g["order"] for g in report["games"]})
        == report["selections"]
    )
    for block in [main, blind["first_only"], *blind["by_topic"].values()]:
        common = block["common"]
        both = common["evaluable"]["n"]
        assert both == sum(
            common[k] for k in ("both_right", "both_wrong", "original_only", "timing_only")
        )
        assert both + sum(block["outside_common"].values()) == block["timing"]["assessable"]["n"]
        for name in ("timing", "original"):
            r = block[name]
            assert r["answered"]["n"] == r["evaluable"]["n"] + r["unresolved_predictions"]
            assert r["assessable"]["n"] == r["evaluable"]["n"] + r["abstained_when_assessable"]
            assert common[name] == ratio(common["both_right"] + common[name + "_only"], both)
    for parts in (blind["by_topic"].values(), report["games"]):
        for name in ("original", "timing", "always_yes"):
            assert sum(r["common"][name]["n"] for r in parts) == main["common"][name]["n"]
    one = blind["first_only"]["common"]
    assert one["evaluable"] == ratio(56, 80)
    assert [one[k]["n"] for k in ("original", "timing", "always_yes")] == [36, 41, 38]
    assert compare_guesses([], {})["common"]["timing"] == ratio(0, 0)


def test_the_net_gain_is_concentrated_in_one_game(report):
    # Descriptive check after inspecting the results. This is not a holdout.
    groups = {g["match_id"]: g["common"] for g in report["games"]}
    deltas = {m: g["timing"]["n"] - g["original"]["n"] for m, g in groups.items()}
    assert {m: d for m, d in deltas.items() if d} == {402: 12, 407: -2}
    other = [g for m, g in groups.items() if m != 402]
    assert sum(g["evaluable"]["n"] for g in other) == 96
    assert sum(g["timing"]["n"] for g in other) == 70
    assert sum(g["original"]["n"] for g in other) == 72


def test_identical_predicates_do_not_identify_future_success(report):
    summary = report["blind"]["same_conditions"]
    assert (summary["groups"], summary["mixed_groups"], summary["mixed_starts"]) == (18, 9, 96)
    assert summary["unavoidable_if_answering_all"] == 24
    starts = {r["number"]: r for r in report["blind"]["starts"]}
    covered = set()
    for g in summary["examples"]:
        rows = [starts[n] for n in g["numbers"]]
        assert not covered.intersection(g["numbers"])
        covered.update(g["numbers"])
        assert all(r["signature"] == g["signature"] for r in rows)
        assert all(r["topic"] == g["topic"] and r["timing"] == rows[0]["timing"] for r in rows)
        assert Counter(r["outcome"] for r in rows) == {"yes": g["yes"], "no": g["no"]}
        assert min(g["yes"], g["no"]) > 0
    assert len(covered) == 96


def test_detailed_rows_link_to_their_own_original_answer(report, games):
    for claim in report["blind"]["starts"]:
        game = games[claim["match_id"]]
        p, _, o = next(row for row in game if row[0]["selection_id"] == claim["selection_id"])
        assert p["case_id"] == claim["case_id"] == o["case_id"]
        assert claim["observer"] == p["state"]["status"]
        goal, span = PRIMARY[p["item"]["topic"]]
        w = next(w for w in o["windows"] if w["span"] == span)
        assert claim["complete"] == w["complete"]
        assert w["goals"][goal] == dict(status=claim["outcome"], refs=claim["refs"])


def test_same_number_of_slots_and_matching_budgets_including_the_empty_game(report):
    methods = report["retrospective"]["methods"]
    expected = {
        "ranked": [(14, 8, 6), (22, 10, 12)],
        "uniform": [(10, 3, 7), (25, 10, 15)],
        "spread": [(15, 6, 9), (22, 8, 14)],
    }
    for name, (short, long) in expected.items():
        for key, (hits, risks, positives), shown in (("top3", short, 27), ("top5", long, 43)):
            stats = methods[name][key]
            assert stats["precision"] == ratio(hits, shown)
            assert stats["recall"] == ratio(hits, 31)
            assert stats["risk_recall"] == ratio(risks, 11)
            assert stats["positive_recall"] == ratio(positives, 20)
            assert stats["duplicate_direct"] == ratio(0, shown)
            assert stats["misses"] == 31 - hits
            topics = stats["by_topic"]
            assert topics.keys() == PRIMARY.keys()
            assert sum(t["precision"]["d"] for t in topics.values()) == shown
            assert sum(t["recall"]["d"] for t in topics.values()) == 31
            assert sum(t["precision"]["n"] for t in topics.values()) == hits
            for game in report["games"]:
                rows = game["methods"][name][key]
                refs = [tuple(r["reference"]) for r in rows["selected"] if r["reference"]]
                assert len(set(refs)) == len(refs) == rows["precision"]["n"]
                assert not set(refs).intersection(map(tuple, rows["misses"]))
                assert rows["shown"] == game["methods"]["ranked"][key]["shown"]
                if game["match_id"] == 403:
                    assert rows["precision"] == ratio(0, 0)


def test_equal_totals_can_hide_exchanged_examples(report):
    changes = report["retrospective"]["reference_changes"]
    refs = set(map(tuple, audit._locked("reference")["examples"]))
    for key, counts in (("top3", [6, 8, 9, 8]), ("top5", [13, 9, 9, 0])):
        rows = changes[key]
        assert [
            rows[k]["count"] for k in ("both", "ranked_only", "spread_only", "neither")
        ] == counts
        all_refs = []
        for group in rows.values():
            examples = group["examples"]
            assert group["count"] == group["positive"] + group["risk"] == len(examples)
            assert group["risk"] == sum(r[3] == "risk" for r in examples)
            all_refs.extend(map(tuple, examples))
        assert len(all_refs) == len(refs) and set(all_refs) == refs
    assert changes["top5"]["ranked_only"]["risk"] == 3
    assert changes["top5"]["spread_only"]["risk"] == 1


def test_order_follows_direction_then_topic_then_minimum_gap_then_prior():
    rows = [
        ("hit", "risk", 50),
        ("hit", "risk", 3),
        ("exit", "risk", 40),
        ("wave", "risk", 60),
        ("siege", "positive", 52),
        ("hit", "positive", 140),
        ("exit", "positive", 45),
    ]
    pool = [dict(topic=t, role=r, second=s) for t, r, s in rows]
    order = arrange(pool)
    picks = order["selected"]
    assert [r["prior"] for r in picks] == [1, 3, 5, 4, 6]
    assert [r["rule"] for r in picks] == ["first", "risk", "positive", "spread", "spread"]
    assert [r["gap"] for r in picks] == [None, 10, 2, 8, 80]
    assert [r["prior"] for r in order["omitted"]] == [2, 7]
    assert arrange([]) == dict(selected=[], omitted=[])
    for role in ("risk", "positive"):
        only = [dict(topic="hit", role=role, second=t) for t in (4, 7, 8, 9)]
        assert [c["prior"] for c in arrange(only)["selected"]] == [1, 4, 2, 3]


def test_rejected_extra_ranks_and_crossed_protocols(games):
    evidence = games[401]
    original = rank(evidence)
    alt = spread(original)
    assert len(alt["omitted"]) == 3
    assert alt["selected"][0]["selection_id"] == original["clips"][0]["selection_id"]
    wrong = deepcopy(alt)
    wrong["selected"].reverse()
    with pytest.raises(ValueError, match="Alternate"):
        score(evidence, original, [], alternative=wrong)
    for field in ("selection_id", "direct", "command", "rank"):
        altered = deepcopy(original)
        last = next(r for r in altered["trace"] if r["rank"] == 8)
        last[field] = 1 if field == "rank" else original["clips"][0][field]
        with pytest.raises(ValueError, match="candidate"):
            spread(altered)
    old = score(games[402], rank(games[402]), [])
    new = score(evidence, original, [], alternative=alt)
    for rows in ([old, new], [new, old]):
        with pytest.raises(ValueError, match="Mixed"):
            total_scores(rows)


def _extra_pools():
    rng = Random(216)
    for n in range(17):
        for roles in (["risk"], ["positive"], ["risk", "positive"]):
            yield [
                dict(
                    topic=rng.choice(list(PRIMARY)),
                    role=rng.choice(roles),
                    second=rng.randrange(18),
                )
                for _ in range(n)
            ]


def test_two_runtimes_agree_on_every_wait_mirrors_new_boundaries_and_order(games):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Practice parity checks require Node.js")
    samples = [(s.selection, s.state) for s, _ in MatchBook().freeze()]
    items = {s: s.item(n) for n, (s, _) in enumerate(samples, 1)}
    for i, m, delta in product(INDICES, (401, 404), (-1, 0, 1)):
        s, a = boundary(i, delta, m)
        samples.extend([(s, a), (s, dict(a, speed=None)), (s, dict(a, speed=0))])
        if i == 7:
            samples.append((s, dict(a, route=None)))
        if i == 5:
            samples.append((s, dict(a, tp=None, tp_min=a["ally_eta"])))
    points = [dict(item=items[s], state=a) for s, a in samples]
    pools = list(_extra_pools())
    completed = subprocess.run(
        [node, Path(__file__).with_name("decision_match_coaching.cjs")],
        input=json.dumps(dict(points=points, games=list(games.values()), pools=pools)).encode(),
        stdout=subprocess.PIPE,
        check=True,
        timeout=30,
    )
    results = json.loads(completed.stdout)
    assert sum(map(len, results["results"][:160])) == 3920
    for (s, a), actual in zip(samples, results["results"], strict=True):
        assert actual == [timing(s, a, wait=t) for t in range(PRIMARY[s.topic][1] + 1)]
    for rows, item in zip(games.values(), results["orders"], strict=True):
        ledger = rank(rows)
        expected = [
            {k: r[k] for k in CLIP_KEYS} for r in ledger["trace"] if r["retained"] == r["ordinal"]
        ]
        assert item == dict(retained=expected, order=spread(ledger))
    assert results["arrangements"] == [arrange(pool) for pool in pools]


@pytest.mark.parametrize("flags", [["--directory", "."], ["--open-windows"], ["--with-local"]])
def test_cli_refuses_archives_and_browser_flags(flags):
    run = subprocess.run(
        [sys.executable, "-B", "-S", "scripts/review_casebook.py", "coaching-audit", *flags],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": "src"},
        capture_output=True,
        timeout=10,
    )
    assert run.returncode == 2 and not run.stdout


def test_public_summary_reproduces_exactly_and_keeps_case_lists_in_details_only():
    run = subprocess.run(
        [sys.executable, "-B", "-S", "scripts/review_casebook.py", "coaching-audit"],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": "src"},
        capture_output=True,
        check=True,
        timeout=30,
    )
    assert run.stdout == (ROOT / "docs/acceptance/decision-coaching-001.json").read_bytes()
    data = json.loads(run.stdout)
    assert data["scope"] == "synthetic-only"
    assert "starts" not in data["blind"]
    assert all("order" not in g for g in data["games"])
    assert "examples" not in data["retrospective"]["reference_changes"]["top5"]["both"]
