"""Retrospective observations for the pending swings in the pinned 6999 arrival study."""

from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path

from dota_items.data import attack_arrival_order
from dota_items.data.attack_arrival import _is_attack_anim, number
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.workflow import attack_arrival_book as book

AGGREGATE = book.ROOT / "docs/acceptance/attack-arrival-20261211.json"
STAGES = {"frozen": "frozen", "native": "native-evidence", "published": "published"}


def required_inputs(root):
    return [Path(root) / folder / "receipt.json" for folder in STAGES.values()]


def verify_order(root):
    """Recheck the pinned book using conservative rulings, never republish it."""
    registered = parse_source_json(read_source_bytes(AGGREGATE))
    frozen, native, published = (root / STAGES[k] for k in ("frozen", "native", "published"))
    digests = registered["local_book_sha256"]
    book.receipt(published, book.RELEASE, digests["published"])
    sealed, _ = book.receipt(frozen, book.SEALED, digests["frozen"])
    observed, _ = book.receipt(native, book.NATIVE, digests["native"])
    files, stats = book.verify(published, frozen, native)
    if stats["verdict_counts"] != registered["target_seconds_by_verdict"]:
        raise ValueError("baseline verdict counts changed")
    catalog = book.checked_catalog(frozen, sealed)
    counts = Counter()
    changed = ambiguous = 0

    def recheck(anchor, sample):
        # Reverse only ties. Do not change clock order, identity, or source bytes.
        events = sorted(reversed(sample["events"]), key=lambda event: event["tick"])
        original = attack_arrival_order.analyze(anchor, sample)
        alternate = attack_arrival_order.analyze(anchor, {**sample, "events": events})
        for field in ("verdict", "ongoing_attack_or_control", "components"):
            if original[field] != alternate[field]:
                raise ValueError(f"Simultaneous message order changes {field}")
        return original

    for key, result in book.derived_cases(frozen, sealed, catalog, native, observed, recheck):
        release = book.document(published, files, f"after/{key}.json")
        for old, new in zip(release["opportunities"], result["opportunities"], strict=True):
            counts[new["verdict"]] += 1
            changed += new["verdict"] != old["verdict"]
            ambiguous += new["ongoing_attack_or_control"] == attack_arrival_order.AMBIGUOUS_WINDUP
    if counts.total() != stats["opportunities"]:
        raise ValueError("Incomplete same-tick recheck")
    return {
        "schema": "attack-arrival-order/1",
        "release_sha256": digests["published"],
        "rule_sha256": book.module_digest(attack_arrival_order.__file__),
        "checked": counts.total(),
        "ambiguous": ambiguous,
        "changed_verdicts": changed,
        "verdicts": dict(counts),
    }


def pending_animation(native):
    actor = native["actor_id"]
    animation = None
    for event in native["events"]:
        if event["tick"] >= native["anchor_tick"]:
            break
        if event.get("source_id") != actor:
            continue
        if _is_attack_anim(event, actor):
            animation = event
        elif event["kind"] == "animation_end":
            animation = None
    if animation and animation["dt"] + animation["castpoint"] > 0:
        return animation
    return None


def event_reference(event, fields):
    return {k: event.get(k) for k in ("tick", "dt", *fields)}


def describe_swing(native, animation):
    """Describe observations, without treating an order as a release or a clock as a target."""
    actor, target = native["actor_id"], native["target"]
    start, anchor = animation["tick"], native["anchor_tick"]
    own = [e for e in native["events"] if e.get("source_id") == actor]
    prior_orders = [e for e in own if e["kind"] == "order" and e["tick"] <= start]
    # Orders in the animation's packet do not establish an earlier target. Keep ties.
    order_fields = ("order_type", "target_id", "queue", "actor_order")
    prior_tick = max((e["tick"] for e in prior_orders if e["tick"] < start), default=None)
    orders = [e for e in prior_orders if e["tick"] in (prior_tick, start)]
    later_animation = [
        e for e in own if e["tick"] > start and e["kind"] in ("animation", "animation_end")
    ]
    boundary = min((e["tick"] for e in later_animation), default=None)
    # Boundary packet is retained explicitly as ambiguous. Do not attach a later swing's shot.
    selected = [
        e for e in own if e["tick"] >= start and (boundary is None or e["tick"] <= boundary)
    ]
    shots = []
    for e in selected:
        if e["kind"] != "projectile" or e.get("is_attack") is not True:
            continue
        shots.append(
            {
                **event_reference(e, ("source_id", "target_id", "handle", "launch_tick")),
                "same_target": e["target_id"] == target if e.get("target_id") else None,
                "relative_to_anchor": "pre_snapshot" if e["tick"] < anchor else "post_snapshot",
                "shares_animation_boundary_packet": e["tick"] in (start, boundary),
            }
        )
    changes = []
    for a, b in pairwise(native["frames"]):
        if a["tick"] < start or (boundary is not None and a["tick"] > boundary):
            continue
        old = (a["actor"] or {}).get("last_attack_time")
        new = (b["actor"] or {}).get("last_attack_time")
        if number(old) and number(new) and new > old:
            changes.append(
                {
                    "from_tick": a["tick"],
                    "to_tick": b["tick"],
                    "previous": old,
                    "current": new,
                    "spans_animation_boundary": (
                        boundary is not None and a["tick"] <= boundary < b["tick"]
                    ),
                }
            )
    return {
        "expected_castpoint_relative_seconds": animation["dt"] + animation["castpoint"],
        "last_recorded_tick": native["frames"][-1]["tick"],
        "windup_start": event_reference(animation, ("source_id", "activity", "castpoint")),
        "last_orders_before_and_at_start": [event_reference(e, order_fields) for e in orders],
        "subsequent_orders": [
            event_reference(e, order_fields)
            for e in selected
            if e["kind"] == "order" and e["tick"] > start
        ],
        "next_animation_packet": [
            event_reference(e, ("kind", "activity"))
            for e in later_animation
            if e["tick"] == boundary
        ],
        "own_attack_projectiles": shots,
        "own_attack_clock_advances": changes,
        "same_target_release_seen_inside_animation_interval": any(
            s["same_target"] is True and not s["shares_animation_boundary_packet"] for s in shots
        ),
        "outcome_of_reissuing_order": "unknown",
    }


def audit(root):
    registered = parse_source_json(read_source_bytes(AGGREGATE))
    digests = registered["local_book_sha256"]
    frozen, native, published = (root / STAGES[k] for k in ("frozen", "native", "published"))
    for folder, schema, key in (
        (frozen, book.SEALED, "frozen"),
        (native, book.NATIVE, "native"),
        (published, book.RELEASE, "published"),
    ):
        book.receipt(folder, schema, digests[key])
    # Verifies the authority chain and recomputes every released result from native samples.
    files, stats = book.verify(published, frozen, native)
    if stats["verdict_counts"] != registered["target_seconds_by_verdict"]:
        raise ValueError("baseline verdict counts changed")
    observed, _ = book.receipt(native, book.NATIVE, digests["native"])
    catalog = book.document(published, files, "catalog.json")
    grouped = defaultdict(list)
    for row in catalog["cases"]:
        grouped[row["match"]].append(row["id"])
    details, controls = [], []
    for mid, case_ids in grouped.items():
        samples = book.document(native, observed["files"], f"matches/{mid}.json")
        indexed = {(n["case_id"], n["t"], n["target"]): n for n in samples}
        for case_id in case_ids:
            for result in book.document(published, files, f"after/{case_id}.json")["opportunities"]:
                key = (case_id, result["t"], result["target"])
                record = indexed.pop(key)
                row = {
                    "case_id": case_id,
                    "second": key[1],
                    "target": key[2],
                    "anchor_tick": record["anchor_tick"],
                    "baseline_verdict": result["verdict"],
                    "verified_result_sha256": book.sha(book.encode(result)),
                }
                # This string is the stored discriminator in the immutable /1 release.
                if (result["ongoing_attack_or_control"] or "").startswith("锚点前本人已起手"):
                    anim = pending_animation(record)
                    if anim is None or result["verdict"] != "unknown":
                        raise ValueError("published windup has no matching native animation")
                    details.append(
                        {
                            **row,
                            "actor_id": record["actor_id"],
                            "observed_death_tick": result["components"]["death"]["tick"],
                            **describe_swing(record, anim),
                        }
                    )
                else:
                    controls.append(row)
        if indexed:
            raise ValueError("unexpected native anchor")
    if (len(details), len(controls)) != (20, 68):
        raise ValueError("registered 20 windups / 68 regression anchors changed")
    return {
        "schema": "attack-windup-audit/1",
        "source_receipts": digests,
        "audit_source_sha256": book.module_digest(__file__),
        "scope": "actual recorded sequence, indexed by full entity identity",
        "limits": [
            "Animation messages carry no target. Orders indicate intent and can be queued.",
            "Attack clocks have no target. Bound attack projectiles identify both entities.",
            "A later animation end does not establish why it ended or that reissuing would cancel.",
            "Same-packet messages have no established order. No causal or hit verdict is inferred.",
        ],
        "summary": {
            "windups": len(details),
            "regressions": len(controls),
            "same_target_release_observed": sum(
                r["same_target_release_seen_inside_animation_interval"] for r in details
            ),
            "regression_verdicts": dict(Counter(r["baseline_verdict"] for r in controls)),
        },
        "windups": details,
        "regression": controls,
    }
