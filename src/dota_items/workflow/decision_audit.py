"""Score the whole invented timeline offline. No import by the practice service."""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from dota_items.contracts.decision_trace import DecisionCase
from dota_items.data.decision_case import action_view
from dota_items.data.decision_flow import STAGES, aggregate, contest_probes, describe
from dota_items.data.decision_highlights import comparison_methods, sufficiently_observed
from dota_items.data.decision_metrics import Reference, comparison, crossings, totals
from dota_items.data.source_io import read_source_bytes

from . import decision_stream
from .decision_center import PracticeBook

REFERENCE = (
    Path(__file__).resolve().parents[3] / "docs/acceptance/decision-continuous-reference-001.json"
)
SHA = "d396b82afd5f996520eb0b6a6c1a9189f0f351d072a3e7e267236352e4f4fe1e"


def _match(book, player, key, *, flow=False, details=False):
    match = str(player.match_id)
    candidates, coverage, unknown = [], {}, {}
    probes, breaks = [], []
    waves, contests, timing = {}, Counter(), Counter()
    for s, case, signals, missing, facts, result in book._clips(player):
        t = s.second
        candidates.extend(signals)
        coverage[t] = sufficiently_observed(result)
        unknown[t] = missing
        for start, stop, kind in key["insufficient"][match]:
            if start <= t <= stop:
                probes.append((t, any(c.kind == kind for c in signals)))
        if flow:
            waves[t] = bool(case.point.wave)
            target = facts["camp_timing"]
            timing[target["status"]] += 1
            for field in ("entry", "clear", "back"):
                timing[field] += target[field] is not None
            if facts["contest_pairs"] or any(
                e["kind"] == "competing_damage" for e in result["events"]
            ):
                action = action_view(DecisionCase(case.point, case.action))
                contests.update(contest_probes(action, result, facts))
            continue
        if facts["trips"]:
            action = action_view(DecisionCase(case.point, case.action))
            log = {e["event_id"]: e for e in (*action["events"], *result["events"])}
        else:
            log = {}
        breaks.extend(
            crossings(t, result["samples"][-1]["second"], key["breaks"][match], facts["trips"], log)
        )
    events = tuple(Reference(*r[:-1], tuple(r[-1])) for r in key["matches"][match])
    if flow:
        return describe(
            player, tuple(candidates), events, coverage, waves, contests, timing, details=details
        )
    methods = comparison_methods(player, tuple(candidates))
    return dict(
        match=player.match_id,
        **comparison(methods, events, coverage, unknown, probes, breaks, candidates),
    )


def _registered():
    data = read_source_bytes(REFERENCE)
    if sha256(data).hexdigest() != SHA:
        raise ValueError("Reference key differs from the original engineering protocol")
    key = json.loads(data)
    book = PracticeBook(decision_stream)
    players = dict.fromkeys(s.player for s in decision_stream.schedule())
    return book, players, key


def continuous_trace(*, details=False):
    book, players, key = _registered()
    rows = [_match(book, p, key, flow=True, details=details) for p in players]
    return dict(
        schema="continuous-selection-trace/1",
        purpose="invented_only",
        reference_sha256=SHA,
        stages=STAGES,
        matches=rows,
        total=aggregate(rows),
    )


def continuous_audit():
    book, players, key = _registered()
    rows = [_match(book, p, key) for p in players]
    return dict(
        schema="continuous-engineering/1",
        purpose="invented_only",
        reference_sha256=SHA,
        matches=rows,
        methods={k: totals([r["methods"][k] for r in rows]) for k in rows[0]["methods"]},
    )
