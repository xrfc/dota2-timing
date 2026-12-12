"""Retrospective evidence must keep command, entity release and counterfactual separate."""

from pathlib import Path

import pytest

from dota_items.workflow import attack_arrival_book as book
from dota_items.workflow.attack_windup import audit, describe_swing, pending_animation


def event(kind, tick, **fields):
    return dict(kind=kind, tick=tick, dt=(tick - 100) / 30, source_id="1-9", **fields)


def anim(tick):
    return event("animation", tick, activity=1503, castpoint=0.4, playbackrate=1)


def native(events):
    return {
        "actor_id": "1-9",
        "target": "2-8",
        "anchor_tick": 100,
        "events": sorted(events, key=lambda e: e["tick"]),
        "frames": [
            dict(tick=99, actor={"last_attack_time": 2}),
            dict(tick=102, actor={"last_attack_time": 3}),
        ],
    }


def test_reception_during_anchor_packet_is_after_snapshot():
    n = native(
        [
            anim(95),
            event("order", 96, target_id="2-8", order_type=4, queue=False),
            event("projectile", 100, target_id="2-8", is_attack=True),
            event("animation_end", 101),
            event("projectile", 102, target_id="2-8", is_attack=True),
        ]
    )
    out = describe_swing(n, pending_animation(n))
    assert out["same_target_release_seen_inside_animation_interval"]
    assert [s["relative_to_anchor"] for s in out["own_attack_projectiles"]] == ["post_snapshot"]
    assert out["next_animation_packet"][0]["tick"] == 101
    assert out["outcome_of_reissuing_order"] == "unknown"


@pytest.mark.parametrize(
    "shot",
    [
        event("projectile", 101, target_id="2-8", is_attack=True),  # shares animation end
        event("projectile", 95, target_id="2-8", is_attack=True),  # shares animation start
        event("projectile", 99, target_id="2-18", is_attack=True),
        event("projectile", 99, target_id="2-8", is_attack=False),
        {**event("projectile", 99, target_id="2-8", is_attack=True), "source_id": "1-10"},
    ],
)
def test_no_target_assignment_from_orders_clock_or_ambiguous_projectiles(shot):
    n = native(
        [
            event("order", 91, target_id="2-8", order_type=4, queue=True),
            anim(95),
            shot,
            event("animation_end", 101),
        ]
    )
    out = describe_swing(n, pending_animation(n))
    assert not out["same_target_release_seen_inside_animation_interval"]
    assert out["last_orders_before_and_at_start"][0]["queue"]
    assert len(out["own_attack_clock_advances"]) == 1


def test_missing_or_finished_pre_anchor_windup():
    assert pending_animation(native([anim(80)])) is None
    assert pending_animation(native([anim(95), event("animation_end", 97)])) is None
    assert pending_animation(native([anim(100)])) is None


def test_audit_rejects_substitute_receipt_before_match_files(tmp_path: Path):
    f = tmp_path / "frozen"
    f.mkdir()
    book.seal(f, book.SEALED, {})
    with pytest.raises(ValueError, match="receipt digest"):
        audit(tmp_path)


def test_join_and_report_all_88_comparison_and_windup_anchors(tmp_path, monkeypatch):
    from dota_items.workflow import attack_windup

    public, evidence, frozen = [tmp_path / k for k in ("published", "native-evidence", "frozen")]
    frozen.mkdir()
    digests = {"frozen": book.seal(frozen, book.SEALED, {})}
    files, native_files = {}, {}
    case = "42-2-0"
    book.put(public, files, "catalog.json", book.encode({"cases": [{"match": 42, "id": case}]}))
    rows, samples = [], []
    for t in range(88):
        key = dict(t=t, target="2-8", case_id=case)
        rows.append(
            {
                **key,
                "verdict": "unknown" if t < 20 else "conditional_late",
                "ongoing_attack_or_control": "锚点前本人已起手。" if t < 20 else None,
                "components": {"death": {"tick": 110}},
            }
        )
        samples.append({**native([anim(95)] if t < 20 else []), **key})
    book.put(evidence, native_files, "matches/42.json", book.encode(list(reversed(samples))))
    book.put(public, files, f"after/{case}.json", book.encode({"opportunities": rows}))
    digests["native"] = book.seal(evidence, book.NATIVE, native_files)
    digests["published"] = book.seal(public, book.RELEASE, files)
    counts = {"unknown": 20, "conditional_late": 68}
    index = tmp_path / "index.json"
    index.write_bytes(
        book.encode({"local_book_sha256": digests, "target_seconds_by_verdict": counts})
    )
    monkeypatch.setattr(attack_windup, "AGGREGATE", index)
    # The original verify procedure's native reconstruction is exercised by the book tests.
    monkeypatch.setattr(book, "verify", lambda *args: (files, {"verdict_counts": counts}))

    result = audit(tmp_path)
    assert result["summary"]["regression_verdicts"] == {"conditional_late": 68}
    assert [(r["second"], r["observed_death_tick"]) for r in result["windups"]] == [
        (t, 110) for t in range(20)
    ]
    assert [r["verified_result_sha256"] for r in result["regression"]] == [
        book.sha(book.encode(row)) for row in rows[20:]
    ]


def test_order_check_rebuilds_only_the_pinned_anchors_and_detects_instability(
    tmp_path, monkeypatch
):
    from dota_items.workflow import attack_windup as windup

    folders = [tmp_path / k for k in ("frozen", "native-evidence", "published")]
    for folder in folders:
        folder.mkdir()
    digests = {
        k: book.seal(path, schema, {})
        for k, path, schema in zip(
            windup.STAGES, folders, (book.SEALED, book.NATIVE, book.RELEASE), strict=True
        )
    }
    counts = {"conditional_before": 1}
    index = tmp_path / "index.json"
    index.write_bytes(
        book.encode({"local_book_sha256": digests, "target_seconds_by_verdict": counts})
    )
    monkeypatch.setattr(windup, "AGGREGATE", index)
    monkeypatch.setattr(
        book, "verify", lambda *args: ({}, {"verdict_counts": counts, "opportunities": 1})
    )
    monkeypatch.setattr(book, "checked_catalog", lambda *_: {})
    previous = {"opportunities": [{"verdict": "conditional_before"}]}
    monkeypatch.setattr(book, "document", lambda *_: previous)
    received = []

    def rebuild(frozen, sealed, catalog, evidence, observed, analyze):
        sample = native([anim(92), anim(99), event("animation_end", 99)])
        yield "synthetic", {"opportunities": [analyze({}, sample)]}

    def compare(_, record):
        received.append([(e["tick"], e["kind"]) for e in record["events"]])
        return {
            "verdict": "unknown",
            "ongoing_attack_or_control": windup.attack_arrival_order.AMBIGUOUS_WINDUP,
            "components": {},
        }

    monkeypatch.setattr(book, "derived_cases", rebuild)
    monkeypatch.setattr(windup.attack_arrival_order, "analyze", compare)
    result = windup.verify_order(tmp_path)
    assert result["checked"] == result["changed_verdicts"] == result["ambiguous"] == 1
    assert received[0][:1] == received[1][:1] == [(92, "animation")]
    assert received[0][1:] == list(reversed(received[1][1:]))

    def unstable(anchor, sample):
        return {**compare(anchor, sample), "components": sample["events"]}

    monkeypatch.setattr(windup.attack_arrival_order, "analyze", unstable)
    with pytest.raises(ValueError, match="Simultaneous"):
        windup.verify_order(tmp_path)
