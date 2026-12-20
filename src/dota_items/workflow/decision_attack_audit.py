"""Do not silently backfill a single attack into the two original catalogs."""

import json
from collections import Counter
from hashlib import sha256

from dota_items.contracts.decision_attack import RATE, SCHEMA
from dota_items.contracts.decision_match import OFFSETS, SPANS
from dota_items.data.source_io import read_source_bytes

from . import decision_wave_audit as wave
from .decision_attack_examples import exercise

INPUTS = {
    "wave": "a26bf857ed0f9956eb55a2e7783c33f371fcdc7e478b54470df6beb25c78c4e6",
    "plan": "3960abe300a5c19e6c2a2a679600362c085177e3d114f87ac2f62ea108c9bdda",
    "examples": "957b56df62f4f0f6884ddf2ba36e6024f133864b6929bf18560f399df9c238c1",
}
ROOT = wave.ROOT


def _digest(rows):
    body = json.dumps(rows, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return sha256(body.encode("ascii")).hexdigest()


def _register(name):
    path = "wave" if name == "wave" else "attack-" + name
    data = read_source_bytes(ROOT / f"decision-{path}-001.json")
    if sha256(data).hexdigest() != INPUTS[name]:
        raise ValueError(f"Changed attack input: {name}")
    obj = json.loads(data)
    schema = "carry-wave-report/1" if name == "wave" else f"carry-attack-{name}/1"
    if obj["schema"] != schema:
        raise ValueError("Unrecognized attack input")
    return obj


def _original(view):
    # Preserve the exact claims and evidence. Fail closed if the original
    # protocol ever starts to contain attack or damage observations.
    allowed = {
        "close",
        "gap",
        "hold",
        "move",
        "withdraw",
        "pulling",
        "engaged",
        "neutral",
        "join",
        "opposing",
        "position",
        "payment",
    }
    if any(r["kind"] not in allowed for r in view["events"]):
        raise ValueError("Changed original wave protocol")
    window = view["windows"][-1]
    return dict(
        **view,
        receipts=[
            dict(
                id=r["id"],
                target=r["target"],
                amount=r["value"],
                crossing=window["credit"]["reasons"][r["id"]],
                chain=r["id"] in window["chain"]["paid"],
                attack=None,
                reason="no_attack",
            )
            for r in view["events"]
            if r["kind"] == "payment"
        ],
    )


def _totals(cards, offset):
    views = [c["starts"][offset] for c in cards]
    receipts = [r for v in views for r in v["receipts"]]
    return dict(
        chapters=len(views),
        crossings=sum(v["windows"][-1]["crossing"]["status"] == "yes" for v in views),
        paid_chapters=sum(bool(v["receipts"]) for v in views),
        receipts=len(receipts),
        raw=sum(r["amount"] for r in receipts),
        matched=sum(r["crossing"] == "matched" for r in receipts),
        wave_linked=sum(r["chain"] for r in receipts),
        attack_linked=sum(r["attack"] is not None for r in receipts),
        unresolved=dict(Counter(r["reason"] for r in receipts)),
    )


def _checks(examples, offset):
    frames = [c["starts"][offset]["frames"][-1] for c in examples]
    all_targets = [t for f in frames for t in f["targets"]]
    return dict(
        exercises=len(frames),
        targets=len(all_targets),
        sealed=sum(f["seal"] is not None for f in frames),
        payment=dict(Counter(t["payment"]["reason"] for t in all_targets)),
        whole=dict(Counter(t["whole"]["reason"] for t in all_targets)),
    )


def attack_audit(*, details=False):
    """Public synthetic cases only. Keep every original totally separate from drills."""
    _register("wave")
    plan = _register("plan")
    templates = _register("examples")
    if not (
        plan["scope"] == "synthetic-only"
        and plan["steps_per_second"] == RATE
        and tuple(plan["offsets"]) == OFFSETS
        and plan["window_seconds"] == SPANS[-1]
        and plan["wave_report"] == INPUTS["wave"]
    ):
        raise ValueError("Unregistered attack plan")
    archive = wave.wave_audit(details=True)
    wave.verify_report(archive)
    originals = [
        dict(card, starts=[_original(v) for v in card["starts"]]) for card in archive["cards"]
    ]
    index = {c["key"]: c for c in archive["cards"] + archive["examples"]}
    examples = [exercise(index[r["base"]], r, templates["forms"]) for r in templates["examples"]]
    if len({c["key"] for c in originals + examples}) != len(originals) + len(examples):
        raise ValueError("Repeated case ID")
    report = dict(
        schema=SCHEMA,
        scope=plan["scope"],
        inputs=dict(INPUTS),
        totals={key: _totals(originals, i) for i, key in enumerate(("first", "neighbor"))},
        checks={key: _checks(examples, i) for i, key in enumerate(("first", "neighbor"))},
        seals=dict(originals=_digest(originals), examples=_digest(examples)),
    )
    if details:
        report.update(originals=originals, examples=examples)
    return report


def verify_report(report):
    """Only publish the sealed public data, including all intermediate frames."""
    data = read_source_bytes(ROOT / "decision-attack-001.json")
    if (
        sha256(data).hexdigest()
        != "fac41c0b783d90ae5d7f2c2d0865a389ca7d25febd5bb81da8962bca5f74d16b"
    ):
        raise ValueError("Changed public attack register")
    baseline = json.loads(data)
    summary = {k: v for k, v in report.items() if k not in ("originals", "examples")}
    if (
        _digest(summary) != _digest(baseline)
        or report.get("scope") != "synthetic-only"
        or any(_digest(report.get(k)) != baseline["seals"][k] for k in ("originals", "examples"))
    ):
        raise ValueError("Expected the complete synthetic attack report")
