"""Evidence register for the two public wave prompts, excluding adjacent chapters."""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from dota_items.contracts.decision_match import (
    ACTION_SECONDS,
    CHAPTERS,
    COMMANDS,
    MATCHES,
    OFFSETS,
    SPANS,
    TRANSFER_MATCHES,
    Start,
    clock,
    player,
)
from dota_items.data.decision_wave_chain import RATE, snapshots
from dota_items.data.source_io import read_source_bytes

from . import decision_match_world as world
from .decision_transfer_cases import TransferSource
from .decision_wave_examples import variation

INPUTS = {
    "plan": "6f7bac878a6743644bd94047964b2bf6ce2bfa118774235a4c71b6c79d0653ba",
    "examples": "1687a3f5783506af13d26fe24c464008e9bb348610f39f4595f8a80de5adf751",
}
ROOT = Path(__file__).resolve().parents[3] / "docs/acceptance"
STAGES = ("pull", "fight", "crossing", "position", "credit", "chain")


def _register(name):
    data = read_source_bytes(ROOT / f"decision-wave-{name}-001.json")
    if sha256(data).hexdigest() != INPUTS[name]:
        raise ValueError(f"Changed wave register: {name}")
    parsed = json.loads(data)
    if parsed["schema"] != f"carry-wave-{name}/1":
        raise ValueError("Wrong wave schema")
    return parsed


def _digest(records):
    data = json.dumps(records, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return sha256(data.encode("ascii")).hexdigest()


def _chapter(source, s):
    return tuple(r for r in source(s) if r.index == s.index)


def verify_report(report):
    """Refuse an edited, partial or foreign report before embedding it as public HTML."""
    summary = {k: v for k, v in report.items() if k not in ("cards", "examples")}
    baseline = json.loads(read_source_bytes(ROOT / "decision-wave-001.json"))
    if (
        _digest(summary) != _digest(baseline)
        or report.get("scope") != "synthetic-only"
        or any(_digest(report.get(k)) != baseline["seals"][k] for k in ("cards", "examples"))
    ):
        raise ValueError("Expected the complete synthetic wave report")


def _card(source, starts, exercise=None):
    start = starts[0][0]
    key = f"{start.player.match_id}-{start.anchor}"
    changed = None
    if exercise:
        key = "example-" + exercise["key"]
        last = starts[-1][0]
        changed = variation(last, _chapter(source.results, last), exercise)

    views = []
    for s, number in starts:
        state = source.state(s)
        actions = _chapter(source.activity, s)
        if changed is not None:
            stop = clock(s.second + SPANS[-1])
            results = tuple(r for r in changed if r.known <= stop)
        else:
            results = _chapter(source.results, s)
        reports = snapshots(s, state, actions, results)
        item = s.item(number)
        if exercise:
            # The copied events are local to this card. They have neither a
            # ticket nor a registered selection of their own.
            del item["number"], item["selection_id"]
        views.append(
            dict(
                item=item,
                state=state,
                offset=s.second - s.anchor,
                events=[r.wire() for r in (*actions, *results)],
                windows=reports,
            )
        )
    a, b = views

    # Compare only the shared evidence, never borrow from the next start.
    def overlap(view):
        shared = {}
        for r in view["events"]:
            limit = ACTION_SECONDS if r["kind"] in COMMANDS else SPANS[-1]
            if (
                b["state"]["clock"] < r["occurred"]
                and r["known"][1] <= a["state"]["clock"][1] + RATE * limit
            ):
                shared[r["id"]] = r
        return shared

    if overlap(a) != overlap(b):
        raise ValueError("Inconsistent wave evidence across adjacent starts")
    card = dict(key=key, starts=views)
    if exercise:
        card.update(title=exercise["title"], note=exercise["note"])
    return card


def _totals(cards, offset, window):
    rows = [c["starts"][offset]["windows"][window] for c in cards]
    return dict(
        n=len(rows),
        sealed=sum(r["seal"] is not None for r in rows),
        stages={k: dict(Counter(r[k]["status"] for r in rows)) for k in STAGES},
        reasons=dict(Counter(r["chain"]["reason"] for r in rows)),
        confirmed_receipts=sum(len(r["chain"]["paid"]) for r in rows),
        linked_gold=sum(r["chain"]["amount"] or 0 for r in rows),
    )


def _group(cards):
    return {
        key: {str(span): _totals(cards, offset, i) for i, span in enumerate(SPANS)}
        for offset, key in enumerate(("first", "neighbor"))
    }


def wave_audit(*, details=False):
    """One record per chapter, with two independent cutoffs. Never fit or rescore."""
    plan = _register("plan")
    anchors = [at for topic, at in CHAPTERS if topic == "wave"]
    ids = list(MATCHES + TRANSFER_MATCHES)
    if not (
        plan["scope"] == "synthetic-only"
        and ids == [i for a, b in plan["catalogs"] for i in range(a, b + 1)]
        and anchors == plan["anchors"]
        and OFFSETS == tuple(plan["offsets"])
        and SPANS == tuple(plan["windows"])
        and RATE == plan["steps_per_second"]
    ):
        raise ValueError("Unregistered wave review schedule")
    index = {}
    for catalog, source, games in (
        ("match", world, MATCHES),
        ("transfer", TransferSource(), TRANSFER_MATCHES),
    ):
        numbers = {s: n for n, s in enumerate(source.schedule(), 1)}
        if [s for s in numbers if s.topic == "wave"] != [
            Start(player(m), i, at + offset)
            for m in games
            for i, (topic, at) in enumerate(CHAPTERS)
            if topic == "wave"
            for offset in OFFSETS
        ]:
            raise ValueError("Changed wave catalog")
        for s, n in numbers.items():
            if s.topic == "wave":
                key = (s.player.match_id, s.anchor)
                index.setdefault(key, (catalog, source, []))[2].append((s, n))

    cards = [dict(_card(source, starts), catalog=kind) for kind, source, starts in index.values()]
    examples = []
    for recipe in _register("examples")["examples"]:
        _, source, starts = index[tuple(recipe["base"])]
        examples.append(_card(source, starts, recipe))
    if len({c["key"] for c in [*cards, *examples]}) != len(cards) + len(examples):
        raise ValueError("Duplicate wave card")
    summary = dict(
        schema="carry-wave-report/1",
        scope=plan["scope"],
        inputs=dict(INPUTS),
        schedule=dict(
            matches=len(ids),
            chapters=len(cards),
            starts=len(cards) * len(OFFSETS),
            examples=len(examples),
            example_starts=len(examples) * len(OFFSETS),
        ),
        totals=_group(cards),
        catalogs={
            k: _group([r for r in cards if r["catalog"] == k]) for k in ("match", "transfer")
        },
        seals=dict(cards=_digest(cards), examples=_digest(examples)),
    )
    if details:
        summary.update(cards=cards, examples=examples)
    return summary
