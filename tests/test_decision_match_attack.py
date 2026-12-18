"""Attribution must survive changed timings, identifiers, witnesses and input order."""

from copy import deepcopy
from dataclasses import replace
from hashlib import sha256

import pytest

from dota_items.contracts.decision_attack import ALLY, HERO, Fact, moment
from dota_items.data.decision_attack_evidence import checked
from dota_items.data.decision_attack_ledger import snapshots
from dota_items.storage import json_bytes
from dota_items.workflow import decision_attack_audit as audit
from dota_items.workflow.decision_attack_examples import background, evidence
from dota_items.workflow.decision_wave_audit import wave_audit


@pytest.fixture(scope="module")
def report():
    return audit.attack_audit(details=True)


@pytest.fixture(scope="module")
def cases(report):
    return {c["key"]: c for c in report["examples"]}


@pytest.fixture(scope="module")
def source():
    originals = wave_audit(details=True)
    register = audit._register("examples")
    return (
        {r["key"]: r for r in originals["cards"] + originals["examples"]},
        {r["key"]: r for r in register["examples"]},
        register["forms"],
    )


def inputs(source, name="finish"):
    cards, examples, forms = source
    recipe = examples[name]
    base = recipe["base"]
    context, _ = background(cards[base]["starts"][1], name, base)
    return context, evidence(context, recipe, forms)


def test_receipts_in_originals_retain_all_009_limits(report, source):
    expected = (audit.ROOT / "decision-attack-001.json").read_bytes()
    assert json_bytes(audit.attack_audit()) == expected
    audit.verify_report(report)
    old, _, _ = source
    assert [c["key"] for c in report["originals"]] == [k for k, c in old.items() if "catalog" in c]
    for card in report["originals"]:
        for view, orig in zip(card["starts"], old[card["key"]]["starts"], strict=True):
            assert {k: v for k, v in view.items() if k != "receipts"} == orig
            assert all(r["attack"] is None for r in view["receipts"])
            assert sum(r["amount"] for r in view["receipts"]) == (
                view["windows"][-1]["credit"]["raw"] or 0
            )
    for key, n in (("first", 56), ("neighbor", 59)):
        assert report["totals"][key] == dict(
            chapters=68,
            crossings=n,
            paid_chapters=12,
            receipts=12,
            raw=456,
            matched=12,
            wave_linked=9,
            attack_linked=0,
            unresolved={"no_attack": 12},
        )


def test_input_and_output_seals(monkeypatch, report):
    actual = audit.read_source_bytes
    for name, digest in audit.INPUTS.items():
        path = "wave" if name == "wave" else "attack-" + name
        path = audit.ROOT / f"decision-{path}-001.json"
        assert sha256(actual(path)).hexdigest() == digest
        with monkeypatch.context() as patch:
            patch.setattr(audit, "read_source_bytes", lambda p: actual(p) + b" ")
            with pytest.raises(ValueError, match="Changed attack input"):
                audit._register(name)
    for k in ("originals", "examples"):
        edited = deepcopy(report)
        edited[k][0]["starts"][0]["events"].pop()
        with pytest.raises(ValueError, match="complete synthetic"):
            audit.verify_report(edited)
    with pytest.raises(ValueError):
        audit.verify_report(dict(report, private="unknown"))


def test_originals_never_gain_a_drill_or_a_different_start(cases, source):
    cards, templates, _ = source
    assert len(cases) == 42 == len(templates)
    assert len({c["binding"] for c in cases.values()}) == 42
    for key, card in cases.items():
        a, b = card["starts"]
        for offset, view in enumerate((a, b)):
            original = cards[card["original"]]["starts"][offset]
            base = cards[templates[key]["base"]]["starts"][offset]
            assert view["wave"]["state"] == original["state"]
            assert view["wave"]["item"]["second"] == original["item"]["second"]
            assert "selection_id" not in view["wave"]["item"]
            assert view["wave"]["events"] == [
                r
                for r in base["events"]
                if r["kind"] not in ("close", "payment") and r["known"] <= view["at"]
            ]
            assert view["wave"]["window"]["credit"]["raw"] is None
            assert all(e["occurred"] > view["at"] for e in view["events"])
        assert a["events"] == [r for r in b["events"] if r["known"][1] <= a["at"][1] + a["end"]]
        assert (a["frames"] == b["frames"]) == (key != "next-start")


def final(cases, key, offset=0):
    return cases[key]["starts"][offset]["frames"][-1]


def test_amounts_from_independent_hand_checks(cases):
    # Each key occurs once. Do not learn the expected answers from a generated seal.
    groups = [
        ("finish again after late-impact on-limit remade split", 38, 38, 38),
        ("far wrong-enemy", 38, 38, 0),
        ("missing-pull life-two no-position", 38, 38, None),
        ("command air next-start", None, None, None),
        ("cancel miss teammate no-cash", 0, 0, 0),
        ("recipient", 0, None, None),
        ("amount", 37, None, None),
        ("duplicate", 76, None, None),
        ("one-disputed", 117, 41, 41),
        ("both", 79, 79, 79),
        (
            "borrowed switched retimed simultaneous missing-direct missing-lethal zero "
            "missing-hp mismatch between replace lost fallen return same-gold claims batch seal",
            38,
            None,
            None,
        ),
    ]
    checked_keys = []
    for names, *amounts in groups:
        for key in names.split():
            checked_keys.append(key)
            f = final(cases, key)
            assert [f[k] for k in ("raw", "linked", "whole")] == amounts, key
    assert sorted(checked_keys) == sorted(cases)
    assert final(cases, "next-start", 1)["whole"] == 38


@pytest.mark.parametrize(
    ("key", "part", "reason"),
    [
        ("finish", "lethal", "own"),
        ("teammate", "lethal", "ally"),
        ("command", "lethal", "missing_windup"),
        ("air", "lethal", "missing_impact"),
        ("cancel", "lethal", "cancel"),
        ("miss", "lethal", "miss"),
        ("borrowed", "lethal", "missing_release"),
        ("switched", "lethal", "collision"),
        ("retimed", "lethal", "tie"),
        ("simultaneous", "lethal", "simultaneous_damage"),
        ("missing-direct", "lethal", "no_direct_ref"),
        ("missing-lethal", "lethal", "no_lethal_ref"),
        ("zero", "lethal", "missing_kill"),
        ("missing-hp", "lethal", "missing_hp"),
        ("mismatch", "lethal", "bad_hp"),
        ("between", "lethal", "broken_hp"),
        ("replace", "lethal", "replace"),
        ("lost", "lethal", "gap"),
        ("fallen", "lethal", "own"),
        ("fallen", "payment", "fall"),
        ("return", "payment", "fall"),
        ("after", "payment", "linked"),
        ("same-gold", "payment", "no_award_ref"),
        ("duplicate", "payment", "duplicate_payment"),
        ("claims", "award", "duplicate_award"),
        ("no-cash", "award", "own"),
        ("recipient", "payment", "beneficiary"),
        ("batch", "payment", "batch"),
        ("amount", "payment", "amount"),
        ("seal", "payment", "pending"),
        ("wrong-enemy", "whole", "far"),
        ("missing-pull", "whole", "pull"),
    ],
)
def test_diagnoses(cases, key, part, reason):
    assert final(cases, key)["targets"][0][part]["reason"] == reason


def test_projectiles_and_amounts_are_individual(cases):
    a = final(cases, "again")
    assert [(s["seq"], s["phase"]) for s in a["attacks"]] == [(2, "hit"), (3, "hit")]
    assert a["targets"][0]["lethal"]["seq"] == 3
    assert a["attacks"][1]["windup"] == 8 and a["attacks"][1]["flight"] == 7
    assert [(h["expected"], h["overkill"]) for h in a["targets"][0]["health"]] == [(43, 0), (0, 11)]
    b = final(cases, "one-disputed")
    x, y = b["targets"]
    assert x["payment"]["status"] == "conflict"
    assert y["whole"]["amount"] == 41
    assert not set(y["whole"]["refs"]) & set(x["lethal"]["refs"])
    assert y["whole"]["refs"] == [*range(51, 61), 900]
    assert final(cases, "life-two")["attacks"][0]["life"] == 2


def test_every_full_payment_cites_only_its_own_enemy_and_the_fighting_creep(cases, source):
    for c in cases.values():
        for v in c["starts"]:
            wave = v["wave"]
            events = {r["id"]: r for r in wave["events"]}
            for refs, target in zip(wave["witnesses"], v["frames"][-1]["targets"], strict=True):
                assert bool(refs) == (target["upstream"] == "ready")
                assert refs or target["whole"]["status"] != "yes"
                if not refs:
                    continue
                assert len(refs) == len(set(refs))
                rows = [events[k] for k in refs]
                assert all(r["known"] <= v["at"] for r in rows)
                (enemy,) = [r for r in rows if r["kind"] == "opposing"]
                assert enemy["target"] == target["target"]
                assert len([r for r in rows if r["kind"] == "position"]) == 1
                entrants = [
                    r["target"] for r in rows if r["kind"] == "pulling" and r["site"] == "camp"
                ]
                assert len(entrants) == 2 and entrants[0] != entrants[1]
                (contact,) = [r for r in rows if r["kind"] == "engaged"]
                assert contact["target"] in entrants
    first = cases["finish"]["starts"][0]["wave"]["witnesses"][0]
    window = source[0]["401-46"]["starts"][0]["windows"][-1]
    assert [*first, *window["chain"]["paid"]] == window["chain"]["refs"]


def test_only_known_events_even_when_dependent_facts_come_first(source):
    for key in source[1]:
        context, facts = inputs(source, key)
        points = {t[1] - context.at[1] for r in facts for t in (r.occurred, r.received, r.known)}
        steps = sorted({s + d for s in points for d in (-1, 0, 1) if 0 <= s + d <= context.limit})
        for step, f in zip(steps, snapshots(context, facts[::-1], steps), strict=True):
            seen = tuple(r for r in facts if r.known[1] <= context.at[1] + step)
            assert [f] == snapshots(context, seen, [step])
            assert f["visible"] == [r.id for r in seen]
            for target in f["targets"]:
                for k in ("lethal", "award", "payment", "whole"):
                    assert set(target[k].get("refs", ())) <= set(f["visible"])
    context, facts = inputs(source, "late-impact")
    early, late = snapshots(context, facts, [90, 91])
    assert early["raw"] == 38 and early["linked"] is None and 15 not in early["visible"]
    assert late["linked"] == 38 and 15 in late["visible"]


def change(rows, n, **fields):
    return tuple(replace(r, **fields) if r.id == n else r for r in rows)


def at(context, step):
    when = moment(context.at[1] + step)
    return dict(occurred=when, received=when, known=when)


def test_one_tick_boundaries_do_not_compare_confirmation_to_death(source):
    ctx, facts = inputs(source)
    for kind, fields in (("fall", dict(actor=HERO, life=1)), ("replace", dict(target=(352, 3)))):
        for step in range(1, 91):
            event = Fact(ctx.binding, 99, kind, **at(ctx, step), **fields)
            (f,) = snapshots(ctx, (*facts, event), [90])
            assert f["raw"] == 38
            assert (f["whole"] == 38) == (step > 30)
            if kind == "fall":
                assert (f["targets"][0]["lethal"]["status"] == "yes") == (step > 13)
            else:
                assert (f["targets"][0]["lethal"]["status"] == "yes") == (step > 20)


def test_removing_any_chain_fact_except_an_optional_sample_breaks_linkage(source):
    ctx, facts = inputs(source)
    for r in facts:
        (f,) = snapshots(ctx, tuple(a for a in facts if r != a), [90])
        assert (f["linked"] == 38) == (r.kind == "flight")
    for n in (16, 17, 18, 19, 20):
        (f,) = snapshots(ctx, change(facts, n, ref=888), [90])
        assert f["linked"] is None and f["raw"] == 38
    (f,) = snapshots(ctx, change(facts, 20, life=2), [90])
    assert f["targets"][0]["payment"]["reason"] == "life"
    for step in (-1, 0.5, True, ctx.limit + 1):
        with pytest.raises(ValueError, match="Outside"):
            snapshots(ctx, facts, [step])


def test_same_tick_clocks_are_not_sorted_by_id(source):
    ctx, facts = inputs(source)
    renumbered = tuple(replace(r, id=999 - r.id, ref=999 - r.ref if r.ref else None) for r in facts)
    (result,) = snapshots(ctx, renumbered[::-1], [90])
    assert result["linked"] == 38 and result["targets"][0]["lethal"]["seq"] == 1
    for step, reason in ((4, "reversed"), (5, "tie"), (6, "own"), (17, "tie"), (18, "reversed")):
        (f,) = snapshots(ctx, change(facts, 13, **at(ctx, step)), [90])
        assert f["targets"][0]["lethal"]["reason"] == reason


def test_reject_invalid_provenance_and_references_before_clipping(source):
    ctx, facts = inputs(source)
    other, foreign = inputs(source, "after")
    assert ctx.binding != other.binding
    for rows in (
        (*facts, foreign[0]),
        (*facts, facts[0]),
        change(facts, 11, target=(352, 3)),
        change(facts, 17, ref=15),
        change(facts, 16, actor=ALLY),
        change(facts, 19, slot=1),
        change(facts, 16, **at(ctx, 19)),
        change(facts, 20, known=moment(ctx.at[1] + 91)),
        change(facts, 11, **at(ctx, 0)),
        change(facts, 20, known=moment(ctx.at[1] + ctx.limit + 1)),
        (*facts, Fact(ctx.binding, 51, "gap", **at(ctx, 8))),
    ):
        with pytest.raises(ValueError):
            snapshots(ctx, rows, [0])
    (_, double) = inputs(source, "both")
    with pytest.raises(ValueError):
        checked(inputs(source, "both")[0], change(double, 60, ref=19))


def test_no_shot_can_hit_an_already_dead_creep(source):
    ctx, facts = inputs(source)
    for k in ("order", "windup", "release", "impact"):
        e = next(r for r in facts if r.kind == k)
        extra = replace(e, id=98, seq=2, projectile=82 if e.projectile else None, **at(ctx, 21))
        (f,) = snapshots(ctx, (*facts, extra), [90])
        assert f["targets"][0]["lethal"]["reason"] == "dead_target"
        assert f["raw"] == 38 and f["linked"] is None


def test_collisions_are_not_resolved_by_filtering_first(source):
    ctx, facts = inputs(source, "both")
    for rows in (
        change(change(change(facts, 53, projectile=81), 54, projectile=81), 55, projectile=81),
        tuple(replace(r, seq=1) if r.seq == 2 else r for r in facts),
    ):
        assert all(
            t["lethal"]["reason"] == "collision" for t in snapshots(ctx, rows)[-1]["targets"]
        )
    baseline = {r.id: r for r in facts}
    for n in (13, 15, 16, 17, 18, 19, 20):
        f = snapshots(ctx, (*facts, replace(baseline[n], id=213)))[-1]
        assert f["linked"] == 41 and f["targets"][1]["whole"]["amount"] == 41
        assert f["targets"][0]["payment"]["status"] == "conflict"


@pytest.mark.parametrize(
    ("n", "bad"),
    [
        (11, dict(seq=True)),
        (12, dict(seq=0)),
        (13, dict(projectile=None)),
        (17, dict(value=-1)),
        (17, dict(before=False)),
        (18, dict(ref=18)),
        (20, dict(slot=True)),
        (20, dict(site="wrong")),
        (20, dict(value=0)),
        (20, dict(known=(67, 2011, 0))),
        (19, dict(actor=(101, True))),
        (20, dict(received=moment(1))),
        (11, dict(id=True)),
        (13, dict(binding="foreign")),
    ],
)
def test_strict_fields(source, n, bad):
    with pytest.raises(ValueError):
        change(inputs(source)[1], n, **bad)
