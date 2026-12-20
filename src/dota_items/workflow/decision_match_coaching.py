"""Paired, synthetic-only comparison. Never feed later evidence back into guesses."""

from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256

from dota_items.contracts.decision_match import CHAPTERS, MATCHES, PRIMARY, SCHEMA
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.decision_match_ranking import primary, rank, spread
from dota_items.data.decision_match_scores import (
    blind_metrics,
    compare_guesses,
    score,
    total_scores,
)
from dota_items.data.decision_match_timing import timing
from dota_items.data.decision_metrics import ratio
from dota_items.data.source_io import read_source_bytes

from .decision_match import MatchBook
from .decision_match_audit import _INPUTS, _ROOT, _locked, _scope

PLAN = "c6c9025edb5132409fcadd22af2e3be895a5c3f708ea98544fd180c5853aa7a3"
# These three values bind this comparison to the original public 006 trial.
_BASE = {
    "observations": "7b344538159df62f49eb636d6499081da4e8c230bb706e0ef4d767e2a0cc4d08",
    "witnesses": "3781131ea158edc72a964cf5a4eafbd7e4591e27535b9304e66e3d90a3faa634",
    "selections": "31a2175035e6f5ab49cddb20115ee13a4dbec431035902219ed44a95eaecdd4b",
}


def _verify(group, value):
    if protocol_digest(value) != _BASE[group]:
        raise ValueError(f"Changed original journey {group}")


def _collisions(rows, details):
    # This partition excludes match numbers, side, time labels and all future
    # facts. Equal timing inputs do not imply identical game situations.
    groups = defaultdict(list)
    for row in rows:
        if row["outcome"] in ("yes", "no") and row["timing"]["prediction"] != "unknown":
            groups[row["signature"]].append(row)
    mixed = []
    for key, group in sorted(groups.items()):
        counts = Counter(r["outcome"] for r in group)
        if len(counts) != 2:
            continue
        mixed.append(
            dict(
                topic=group[0]["topic"],
                signature=key,
                yes=counts["yes"],
                no=counts["no"],
                numbers=[r["number"] for r in group],
            )
        )
    summary = dict(
        answered_and_known=sum(map(len, groups.values())),
        groups=len(groups),
        mixed_groups=len(mixed),
        mixed_starts=sum(g["yes"] + g["no"] for g in mixed),
        unavoidable_if_answering_all=sum(min(g["yes"], g["no"]) for g in mixed),
    )
    if details:
        summary["examples"] = mixed
    return summary


def _forecasts(evidence, forecasts, details):
    rows = []
    by_topic = defaultdict(list)
    first = []
    for triple in evidence:
        p, _, o = triple
        item, key = p["item"], p["selection_id"]
        trial = forecasts[key]
        topic = item["topic"]
        window, answer = primary(p, o)
        by_topic[topic].append(triple)
        if item["second"] == CHAPTERS[item["index"]][1]:
            first.append(triple)
        rows.append(
            dict(
                **item,
                case_id=p["case_id"],
                observer=p["state"]["status"],
                original=p["forecast"]["prediction"],
                timing=trial,
                signature=protocol_digest([topic, trial["budget"], trial["paths"]]),
                outcome=answer["status"],
                complete=window["complete"],
                refs=list(answer["refs"]),
            )
        )
    result = dict(
        all=compare_guesses(evidence, forecasts),
        first_only=compare_guesses(first, forecasts),
        by_topic={t: compare_guesses(by_topic[t], forecasts) for t in PRIMARY},
        same_conditions=_collisions(rows, details),
    )
    if details:
        result["starts"] = rows
    return result


def _topics(rows, examples, method, cutoff):
    shown, hits = Counter(), Counter()
    for row in rows:
        for choice in row["methods"][method][cutoff]["selected"]:
            topic = choice["topic"]
            shown[topic] += 1
            hits[topic] += choice["reference"] is not None
    totals = Counter(r[2] for r in examples)
    return {
        t: dict(precision=ratio(hits[t], shown[t]), recall=ratio(hits[t], totals[t]))
        for t in PRIMARY
    }


def _changes(rows, examples, cutoff, details):
    """Partition the same checklist, including hits exchanged at equal totals."""

    def hits(method):
        return {
            tuple(pick["reference"])
            for row in rows
            for pick in row["methods"][method][cutoff]["selected"]
            if pick["reference"] is not None
        }

    before, after = hits("ranked"), hits("spread")
    groups = {
        "both": before & after,
        "ranked_only": before - after,
        "spread_only": after - before,
        "neither": set(map(tuple, examples)) - before - after,
    }
    result = {}
    for key, refs in groups.items():
        counts = Counter(r[3] for r in refs)
        result[key] = dict(count=len(refs), risk=counts["risk"], positive=counts["positive"])
        if details:
            result[key]["examples"] = [list(r) for r in sorted(refs)]
    return result


def _brief(report):
    return {
        k: {
            size: {key: row[key] for key in ("precision", "positive_recall", "risk_recall")}
            for size, row in block.items()
        }
        for k, block in report["methods"].items()
    }


def coaching_audit(*, details=False):
    """Freeze both hypotheses, then both shortlists, before evaluating either."""
    plan = read_source_bytes(_ROOT / "decision-coaching-plan-001.json")
    if sha256(plan).hexdigest() != PLAN:
        raise ValueError("Changed coaching plan")
    spec = _locked("plan")
    book = MatchBook()
    frozen = book.freeze()
    points = deepcopy([p for _, p in frozen])
    _scope(spec, points)
    _verify("observations", points)
    forecasts = {p["selection_id"]: timing(point.selection, point.state) for point, p in frozen}
    forecast_lock = protocol_digest(forecasts)
    evidence = book.witnesses(frozen)
    _verify("witnesses", evidence)
    original = blind_metrics(points, evidence)
    claims = _forecasts(evidence, forecasts, details)
    if claims["all"]["original"] != original["primary"]:
        raise ValueError("Original question counts changed")

    matches = {m: [r for r in evidence if r[0]["item"]["match_id"] == m] for m in MATCHES}
    rankings = {m: rank(rows) for m, rows in matches.items()}
    _verify("selections", rankings)
    study = {m: spread(row) for m, row in rankings.items()}
    order_lock = protocol_digest(study)

    # Neither selector can access this checklist until both orders are fixed.
    checklist = _locked("reference")
    examples = checklist["examples"]
    if checklist["schema"] != "carry-journey-checklist/1" or any(
        m not in matches for m, *_ in examples
    ):
        raise ValueError("Unregistered synthetic checklist")
    rows = []
    games = []
    for m, batch in matches.items():
        row = score(batch, rankings[m], [r for r in examples if r[0] == m], alternative=study[m])
        rows.append(row)
        game = dict(
            match_id=m,
            common=compare_guesses(batch, forecasts)["common"],
            methods=row["methods"] if details else _brief(row),
        )
        if details:
            game["order"] = study[m]
        games.append(game)
    retrospective = total_scores(rows)
    # The old trace describes departures from the old order only.
    retrospective["original_counts"] = retrospective.pop("counts")
    retrospective["original_disposition"] = retrospective.pop("reference_disposition")
    retrospective["reference_changes"] = {
        size: _changes(rows, examples, size, details) for size in ("top3", "top5")
    }
    for name, sizes in retrospective["methods"].items():
        for size, value in sizes.items():
            value["by_topic"] = _topics(rows, examples, name, size)

    _verify("observations", points)
    _verify("witnesses", evidence)
    _verify("selections", rankings)
    if forecast_lock != protocol_digest(forecasts) or order_lock != protocol_digest(study):
        raise ValueError("Scoring changed a sealed comparison")
    return dict(
        schema="carry-coaching-report/1",
        source=SCHEMA,
        scope="synthetic-only",
        inputs=dict(**_INPUTS, coaching=PLAN),
        original=_BASE.copy(),
        forecasts=forecast_lock,
        selections=order_lock,
        blind=claims,
        retrospective=retrospective,
        games=games,
    )
