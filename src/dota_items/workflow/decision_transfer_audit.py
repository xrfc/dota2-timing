"""Run unchanged questions and shortlists on the separately sealed exercises."""

from copy import deepcopy
from hashlib import sha256

from dota_items.contracts.decision_match import (
    CHAPTERS,
    OFFSETS,
    SCHEMA,
    TRANSFER_DIRE,
    TRANSFER_MATCHES,
    clock,
)
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.decision_match_ranking import CLIP_KEYS, primary, rank, spread
from dota_items.data.decision_match_scores import blind_metrics, score
from dota_items.data.decision_match_timing import timing
from dota_items.data.decision_transfer_metrics import forecast_metrics, review_metrics
from dota_items.data.source_io import read_source_bytes

from .decision_transfer import TransferBook
from .decision_transfer_cases import INPUTS, ROOT, register

AUTHOR = {
    "src/dota_items/workflow/decision_transfer_cases.py": (
        "0f91dc6d5b0ddc9f580ec0f12b8ceb72f43ffb001166f9b2d632ad196b2327a3"
    ),
    "src/dota_items/workflow/decision_transfer_events.py": (
        "fa7a7a418dea02400fe34d3fae072f7ce5124fdc9544202da64c60755e5199e4"
    ),
    "src/dota_items/contracts/decision_match.py": (
        "2da8fc462dddc1748871b212d3e9b1f64e4ef4c8fe980064da753dd7f138da41"
    ),
}
# First expansion at b5fbef69, before writing any new aggregate metrics.
_SEALED = {
    "observations": "452343688abd3fbff1f8b7d761784c4b597498f0d55f9d3fd06535379f1242fd",
    "timing": "a407dac944ffbfa8446b88e7e2feb93a3868ef8ccf79a8a97e39de2013c2757c",
    "evidence": "b2f5a0680bf4a2a8d37965c46a3aa2d99b90e26cca952a114f51b4e843aa4331",
    "ranking": "98951a47e521cb41b2466241ebf06f4bc0c5387c089a66b19385a8a426b5fadb",
    "spread": "d03624a549ea3b6c431eff54337efe958f29ebaa595948f5032e641b8f32827b",
    "scored": "f0d20c2cb4b3e9a4e6537ea90893e2719bde084c4ba1111caae63d324524b7f2",
}


def _verify(name, value):
    if protocol_digest(value) != _SEALED[name]:
        raise ValueError(f"Transfer seal changed: {name}")


def _protocol():
    plan = register("plan")
    if (
        plan["source"] != SCHEMA
        or plan["scope"] != "synthetic-only"
        or tuple(map(tuple, plan["schedule"])) != CHAPTERS
        or tuple(plan["offsets"]) != OFFSETS
        or frozenset(plan["dire"]) != TRANSFER_DIRE
        or tuple(sorted(m for b in plan["blocks"].values() for m in b)) != TRANSFER_MATCHES
    ):
        raise ValueError("Unregistered transfer schedule")
    for name, expected in {**plan["frozen"], **AUTHOR}.items():
        if sha256(read_source_bytes(ROOT / name)).hexdigest() != expected:
            raise ValueError(f"Changed frozen transfer source: {name}")
    return plan


def _cards(rows):
    return {
        row["match_id"]: {
            k: {
                size: [{f: c[f] for f in CLIP_KEYS} for c in batch["selected"]]
                for size, batch in method.items()
            }
            for k, method in row["methods"].items()
        }
        for row in rows
    }


def _retrospective(games):
    rankings = {m: rank(rows) for m, rows in games.items()}
    orders = {m: spread(r) for m, r in rankings.items()}
    _verify("ranking", rankings)
    _verify("spread", orders)

    def apply(examples):
        return [
            score(rows, rankings[m], [e for e in examples if e[0] == m], alternative=orders[m])
            for m, rows in games.items()
        ]

    # This first pass freezes even the two *different* uniform samples.
    # No reference or hit count is an input to any of the three displays.
    display = protocol_digest(_cards(apply([])))
    examples = register("reference")["examples"]
    if any(m not in games or (t, at) not in CHAPTERS for m, at, t, _ in examples):
        raise ValueError("Reference outside transfer catalog")
    scored = apply(examples)
    if protocol_digest(_cards(scored)) != display:
        raise ValueError("Reference changed a transfer display")
    _verify("ranking", rankings)
    _verify("spread", orders)
    _verify("scored", scored)
    return scored, rankings, orders, display


def _start(triple, predictions):
    p, a, o = triple
    item = p["item"]
    trial = predictions[p["selection_id"]]
    window, answer = primary(p, o)
    # The detailed, after-answer export includes the full primary chain, even
    # when the reason for "no" was a seal or a position beyond the radius.
    events = {r["id"]: r for r in a["events"] + o["events"]}
    end = clock(item["second"] + trial["span"])[1]
    # Include the contemporaneous context separately. For example, a
    # payment may occur before the cutoff and be confirmed only afterward.
    other = [
        r
        for r in o["events"]
        if r["index"] == item["index"]
        and r["kind"] != "close"
        and r["id"] not in answer["refs"]
        and r["occurred"][1] <= end
    ]
    return dict(
        **item,
        case_id=p["case_id"],
        offset=item["second"] - CHAPTERS[item["index"]][1],
        observer=p["state"]["status"],
        state=p["state"],
        original=p["forecast"]["prediction"],
        timing=trial,
        outcome=answer["status"],
        complete=window["complete"],
        commands=[r for r in a["events"] if r["index"] == item["index"]],
        witnesses=[events[key] for key in answer["refs"]],
        context=[r for r in other if r["known"][1] <= end],
        late=[r for r in other if r["known"][1] > end],
    )


def _brief(claims, review):
    selected = {}
    for size, body in review["comparisons"].items():
        selected[size] = dict(
            **{k: body[k]["overall"] for k in ("recall", "risk_recall", "positive_recall")},
            changes={
                k: {f: n for f, n in v.items() if f != "examples"}
                for k, v in body["changes"].items()
            },
            **{
                k: {f: n for f, n in body[k].items() if f != "cases"}
                for k in ("support", "pressure_support")
            },
        )
    return dict(
        first=claims["first"],
        second=claims["second"]["common"],
        both=claims["both"]["common"],
        paired={k: v for k, v in claims["paired"].items() if k != "without_game"},
        gate=claims["gate"],
    ), dict(
        pooled={
            m: {
                cut: {k: row[k] for k in ("precision", "recall", "risk_recall", "positive_recall")}
                for cut, row in sizes.items()
            }
            for m, sizes in review["pooled"].items()
        },
        empty_matches=review["empty_matches"],
        references=review["references"],
        comparisons=selected,
        gate=review["gate"],
    )


def transfer_audit(*, details=False):
    plan = _protocol()
    book = TransferBook()
    frozen = book.freeze()
    points = deepcopy([p for _, p in frozen])
    _verify("observations", points)
    predictions = {p["selection_id"]: timing(point.selection, point.state) for point, p in frozen}
    _verify("timing", predictions)

    evidence = book.witnesses(frozen)
    _verify("evidence", evidence)
    baseline = blind_metrics(points, evidence)
    games = {m: [r for r in evidence if r[0]["item"]["match_id"] == m] for m in TRANSFER_MATCHES}
    scored, ranks, orders, display = _retrospective(games)
    claims, common = forecast_metrics(games, predictions, plan)
    if claims["both"]["original"] != baseline["primary"]:
        raise ValueError("Original transfer denominator changed")
    review = review_metrics(scored, plan["blocks"])
    detail = {}
    if details:
        grouped = {m: k for k, ids in plan["blocks"].items() for m in ids}
        detail["games"] = [
            dict(
                **row,
                block=grouped[m],
                common=common[m],
                trace=ranks[m]["trace"],
                order=orders[m],
                starts=[_start(r, predictions) for r in games[m]],
            )
            for m, row in zip(TRANSFER_MATCHES, scored, strict=True)
        ]
    else:
        claims, review = _brief(claims, review)

    for name, obj in (
        ("observations", points),
        ("timing", predictions),
        ("evidence", evidence),
        ("ranking", ranks),
        ("spread", orders),
        ("scored", scored),
    ):
        _verify(name, obj)
    return dict(
        schema="carry-transfer-report/1",
        scope=plan["scope"],
        source=SCHEMA,
        inputs=INPUTS.copy(),
        seals=dict(**_SEALED, displays=display),
        schedule=dict(matches=len(games), starts=len(points), first=len(points) // len(OFFSETS)),
        records=baseline["overlap"],
        forecast=claims,
        review=review,
        **detail,
    )
