"""Score every scheduled observation before opening the post-game checklist."""

import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from dota_items.contracts.decision_match import (
    CHAPTERS,
    GOALS,
    MATCHES,
    PRIMARY,
    ROUTE,
    SCHEMA,
    SPANS,
)
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.decision_match_ranking import rank
from dota_items.data.decision_match_scores import blind_metrics, score, total_scores
from dota_items.data.source_io import read_source_bytes

from .decision_match import MatchBook

_ROOT = Path(__file__).resolve().parents[3] / "docs/acceptance"
_INPUTS = {
    "plan": "5ae02b0908ca1a482ec944ddcedd2540417614a57d9ad0984c1a575253c3178a",
    "reference": "6effb015699f3c147d140dedf7e9e46b2629d14f79884628d479133d442078a5",
}


def _locked(kind):
    data = read_source_bytes(_ROOT / f"decision-progression-{kind}-001.json")
    if sha256(data).hexdigest() != _INPUTS[kind]:
        raise ValueError("Changed public exercise register")
    return json.loads(data)


def _scope(plan, points):
    if not (
        plan["schema"] == "carry-journey-plan/1"
        and plan["source"] == SCHEMA
        and tuple(plan["matches"]) == MATCHES
        and tuple(map(tuple, plan["schedule"])) == CHAPTERS
        and tuple(plan["primary_indices"]) == ROUTE
        and tuple(plan["windows"]) == SPANS
        and {k: tuple(v) for k, v in plan["goals"].items()} == GOALS
        and {k: tuple(v[:2]) for k, v in plan["primary"].items()} == PRIMARY
    ):
        raise ValueError("Changed public goals or observation settings")
    expected = [
        (m, i, topic, t + d)
        for m in plan["matches"]
        for i, (topic, t) in enumerate(plan["schedule"])
        for d in plan["starts"]
    ]
    actual = [tuple(p["item"][k] for k in ("match_id", "index", "topic", "second")) for p in points]
    if expected != actual or len({p["selection_id"] for p in points}) != len(expected):
        raise ValueError("Missing, repeated or reordered observation")


def _brief(row):
    return dict(
        match_id=row["match_id"],
        counts=row["counts"],
        reference_count=row["reference_count"],
        references=row["references"],
        shown=[
            {k: v for k, v in card.items() if k != "selection_id"}
            for card in row["methods"]["ranked"]["top5"]["selected"]
        ],
        methods={
            method: {
                n: {key: v for key, v in result.items() if key != "selected"}
                for n, result in sizes.items()
            }
            for method, sizes in row["methods"].items()
        },
    )


def match_audit(*, details=False):
    plan = _locked("plan")
    book = MatchBook()
    frozen = book.freeze()
    # No shared objects between the scoring side and the locked blind side.
    points = deepcopy([p for _, p in frozen])
    _scope(plan, points)
    lock = protocol_digest(points)
    evidence = book.witnesses(frozen)
    if protocol_digest([p for p, _, _ in evidence]) != lock:
        raise ValueError("Later observations disagree with the locked schedule")
    evidence_lock = protocol_digest(evidence)
    claims = blind_metrics(points, evidence)
    if lock != protocol_digest(points):
        raise ValueError("A later reader altered the frozen claims")
    matches = {m: [row for row in evidence if row[0]["item"]["match_id"] == m] for m in MATCHES}
    rankings = {m: rank(rows) for m, rows in matches.items()}
    ranking_lock = protocol_digest(rankings)
    # Only after all winners (and the empty game) are fixed may answers enter.
    checklist = _locked("reference")
    examples = checklist["examples"]
    if checklist["schema"] != "carry-journey-checklist/1" or any(
        m not in matches for m, *_ in examples
    ):
        raise ValueError("Unregistered synthetic checklist")
    report = [
        score(rows, rankings[m], [r for r in examples if r[0] == m]) for m, rows in matches.items()
    ]
    if protocol_digest(rankings) != ranking_lock:
        raise ValueError("Checklist changed the candidates")
    result = dict(
        schema="carry-journey-report/1",
        source=SCHEMA,
        scope="synthetic-only",
        inputs=_INPUTS.copy(),
        observations=lock,
        witnesses=evidence_lock,
        selections=ranking_lock,
        blind=claims,
        retrospective=total_scores(report),
        matches=report if details else [_brief(row) for row in report],
    )
    if details:
        result["trace"] = {str(m): row["trace"] for m, row in rankings.items()}
        result["schedule"] = [
            dict(
                **p["item"],
                forecast=p["forecast"],
                status=p["state"]["status"],
                unchosen="unknown",
                windows=o["windows"],
                case_id=p["case_id"],
                commands=[e["id"] for e in a["events"] if e["index"] == p["item"]["index"]],
            )
            for p, a, o in evidence
        ]
    else:
        claims.pop("exceptions")
    if (
        protocol_digest(points) != lock
        or protocol_digest(evidence) != evidence_lock
        or protocol_digest(rankings) != ranking_lock
    ):
        raise ValueError("Scoring altered the original evidence or decisions")
    return result
