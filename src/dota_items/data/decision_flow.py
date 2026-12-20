"""Offline accounting for the synthetic sequence selector. No assignment feeds ranking."""

from collections import Counter

from dota_items.contracts.transition_player import START, STOP
from dota_items.storage import digest

from .decision_highlights import CUE_KINDS, selection_steps
from .decision_metrics import assignment, ratio

STAGES = ("raw", "promotable", "representatives", "candidates", "shown")


def contest_probes(action, outcome, facts):
    """Enumerate actual pairs before consulting joins. A crossing requires two endpoints."""
    links = {(p["shot"], p["rival"]): p["joined"] for p in facts["contest_pairs"]}
    if len(links) != len(facts["contest_pairs"]):
        raise ValueError("Duplicate competition witness")
    rivals = [e for e in outcome["events"] if e["kind"] == "competing_damage"]
    counts = Counter()
    for shot in action["events"]:
        if shot["kind"] != "attack_neutral":
            continue
        for row in rivals:
            if shot["target"] != row["target"]:
                continue
            a, b = sorted((shot["end"]["second"], row["end"]["second"]))
            end = action["positions"][-1]
            if (
                b - a > 6
                or b > end["second"]
                or b == end["second"]
                and (end["tick"] is None or row["end"]["tick"] > end["tick"])
            ):
                continue
            joined = links.pop((shot["event_id"], row["event_id"]))
            # Independently inspect samples and visible identities, not the
            # producer's boundary reference. A new life on a different index or
            # after the two hits cannot split this pair.
            samples = [s for s in outcome["samples"] if a <= s["second"] <= b]
            if len(samples) != b - a + 1:
                raise ValueError("Incomplete competition sample grid")
            index, serial = shot["target"]["entity"]
            history = [
                u["target"]["entity"][1]
                for frame in facts["observations"]
                if frame["second"] <= b
                for u in frame["units"]
                if u["target"]["entity"][0] == index
            ]
            if serial not in history:
                raise ValueError("Missing competition target")
            replaced = any(v != serial for v in history[history.index(serial) + 1 :])
            crosses = replaced or any(
                s["position"] is None
                or s["entity"] != shot["entity"]
                or i > 0
                and s["connection"] != "continuous"
                for i, s in enumerate(samples)
            )
            counts["pairs"] += 1
            counts["joined"] += joined
            counts["crossing"] += crosses
            counts["false_join"] += crosses and joined
    if links:
        raise ValueError("Unknown competition witness in the continuous stream")
    return counts


def _identity(c):
    return dict(second=c.second, kind=c.kind)


def _ledger(raw, steps):
    """Every trigger has exactly one first reason for leaving the pipeline."""
    owner = {c: r for r, group in steps.groups for c in group}
    removed = {r: (anchor, why) for r, anchor, why in steps.suppressed}
    rank = {r: i for i, r in enumerate(steps.ranked, 1)}
    for c in raw:
        rep = owner.get(c)
        anchor = None
        if not c.segment.promotable:
            reason = "not_promotable"
        elif rep != c:
            reason = "represented"
        elif c in removed:
            anchor, reason = removed[c]
        else:
            reason = "shown" if c in steps.shown else "display_limit"
        yield dict(
            **_identity(c),
            behaviour=c.segment.family,
            first=c.segment.first,
            last=c.segment.last,
            aim=c.segment.aim,
            direct_event=c.episode,
            representative=_identity(rep) if rep else None,
            merged_into=_identity(anchor) if anchor else None,
            rank=rank.get(rep),
            qualification=c.segment.exclusion,
            reason=reason,
        )


def _reference(r, stages, chosen, waves):
    accepted = [[c for c in stage if r.accepts(c)] for stage in stages]
    counts = [len(row) for row in accepted]
    counts[-1] = int(r.name in chosen)
    reasons = (
        "no_trigger",
        "not_promotable",
        "represented_elsewhere",
        "deduplicated",
        "display_limit",
    )
    reason = next((k for k, n in zip(reasons, counts, strict=True) if not n), "shown")
    if reason == "display_limit" and accepted[-1]:
        reason = "assigned_elsewhere"
    result = dict(
        reference=r.name,
        theme=r.theme,
        role=r.role,
        stage_hits=counts,
        reason=reason,
        representatives=[_identity(c) for c in accepted[2]],
        ranks=[stages[3].index(c) + 1 for c in accepted[3]],
    )
    if reason == "not_promotable":
        result["anchors"] = [
            dict(
                **_identity(c),
                family=c.segment.family,
                second_of_event=c.segment.first,
                exclusion=c.segment.exclusion,
            )
            for c in accepted[0]
        ]
    if reason == "no_trigger" and "changed" in r.primary:
        window = range(r.first, r.last + 1)
        result["current_wave"] = ratio(sum(waves[t] for t in window), len(window))
    return result


def _coverage(references):
    return [sum(r["stage_hits"][i] > 0 for r in references) for i in range(len(STAGES))]


def _themes(refs):
    grouped = {}
    for theme in sorted({r["theme"] for r in refs}):
        examples = [r for r in refs if r["theme"] == theme]
        grouped[theme] = dict(
            denominator=len(examples),
            covered=_coverage(examples),
            hits=[sum(r["stage_hits"][i] for r in examples) for i in range(len(STAGES))],
        )
    return grouped


def describe(player, raw, events, coverage, waves, probes, timing, *, details):
    """Stage hits before display are possibilities, not independent true positives."""
    if set(coverage) != set(range(START, STOP)) or waves.keys() != coverage.keys():
        raise ValueError("Expected every exercise, including the quiet and incomplete ones")
    steps = selection_steps(player, raw)
    stages = (
        raw,
        tuple(c for c in raw if c.segment.promotable),
        tuple(r for r, _ in steps.groups),
        steps.ranked,
        steps.shown,
    )
    chosen = {events[j].name for j in assignment(steps.shown, events).values()}
    refs = [_reference(r, stages, chosen, waves) for r in events]
    ledger = list(_ledger(raw, steps))
    counts = [len(stage) for stage in stages]
    reasons = Counter(row["reason"] for row in ledger)
    if (
        counts
        != [
            sum(reasons.values()),
            counts[0] - reasons["not_promotable"],
            counts[1] - reasons["represented"],
            counts[2] - reasons["same_second"] - reasons["same_source"],
            counts[3] - reasons["display_limit"],
        ]
        or counts[-1] != reasons["shown"]
    ):
        raise ValueError("Unreconciled selection stages")
    trigger_seconds = {c.second for c in raw}
    report = dict(
        match=player.match_id,
        scheduled=len(coverage),
        triggers_by_stage=counts,
        reference_coverage=_coverage(refs),
        independent_references=len(events),
        direct_events=len({(c.actor, c.episode) for c in raw if c.episode}),
        triggers_without_direct_event=sum(c.episode is None for c in raw),
        trigger_seconds=len(trigger_seconds),
        no_trigger_complete_20s=sum(coverage[t] for t in coverage.keys() - trigger_seconds),
        no_trigger_incomplete_20s=sum(not coverage[t] for t in coverage.keys() - trigger_seconds),
        by_rule={k: [sum(c.kind == k for c in stage) for stage in stages] for k in CUE_KINDS},
        by_theme=_themes(refs),
        qualification_failures=dict(
            Counter(c.segment.exclusion for c in raw if not c.segment.promotable)
        ),
        trigger_disposition=dict(reasons),
        references=refs,
        contest_pairs=dict(
            pairs=probes["pairs"],
            joined=probes["joined"],
            false_join_over_gap=ratio(probes["false_join"], probes["crossing"]),
        ),
        timing=dict(timing),
        ledger_sha256=digest(ledger),
    )
    if details:
        report["ledger"] = ledger
    return report


def aggregate(rows):
    def add(key):
        return [sum(r[key][i] for r in rows) for i in range(len(STAGES))]

    refs = [ref for r in rows for ref in r["references"]]
    pairs = [r["contest_pairs"] for r in rows]
    gaps = [p["false_join_over_gap"] for p in pairs]
    return dict(
        triggers_by_stage=add("triggers_by_stage"),
        reference_coverage=add("reference_coverage"),
        independent_references=len(refs),
        direct_events=sum(r["direct_events"] for r in rows),
        triggers_without_direct_event=sum(r["triggers_without_direct_event"] for r in rows),
        trigger_seconds=sum(r["trigger_seconds"] for r in rows),
        no_trigger_complete_20s=sum(r["no_trigger_complete_20s"] for r in rows),
        no_trigger_incomplete_20s=sum(r["no_trigger_incomplete_20s"] for r in rows),
        by_rule={
            rule: [sum(r["by_rule"][rule][i] for r in rows) for i in range(len(STAGES))]
            for rule in CUE_KINDS
        },
        by_theme=_themes(refs),
        scheduled=sum(r["scheduled"] for r in rows),
        qualification_failures=dict(
            sum((Counter(r["qualification_failures"]) for r in rows), Counter())
        ),
        trigger_disposition=dict(sum((Counter(r["trigger_disposition"]) for r in rows), Counter())),
        reference_disposition=dict(Counter(r["reason"] for r in refs)),
        contest_pairs=dict(
            pairs=sum(p["pairs"] for p in pairs),
            joined=sum(p["joined"] for p in pairs),
            false_join_over_gap=ratio(sum(g["n"] for g in gaps), sum(g["d"] for g in gaps)),
        ),
        timing=dict(sum((Counter(r["timing"]) for r in rows), Counter())),
    )
