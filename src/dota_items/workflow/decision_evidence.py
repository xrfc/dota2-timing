"""Denominators for the practice exercises and the separate synthetic inventory."""

from collections import Counter, defaultdict

from dota_items.data.decision_highlights import CUE_KINDS, sufficiently_observed
from dota_items.data.decision_sufficiency import STATES, assess_thresholds

from . import decision_pilot, decision_practice, decision_stream
from .decision_center import PracticeBook


def _checked_states(counts, scheduled):
    result = {k: counts[k] for k in STATES}
    if min(result.values()) < 0 or sum(result.values()) != scheduled:
        raise ValueError("Evidence states did not partition all starts")
    return result


def _exercise(rows):
    conditions = defaultdict(Counter)
    positive = {k: Counter() for k in CUE_KINDS}
    direct = defaultdict(set)
    scheduled = complete = with_cue = 0
    for _, _, signals, _, _, outcome in rows:
        scheduled += 1
        ready = sufficiently_observed(outcome)
        complete += ready
        with_cue += bool(signals)
        if len(signals) != len({s.kind for s in signals}):
            raise ValueError("Duplicate issue on the same practice start")
        for key, claim in assess_thresholds(outcome).items():
            stats = conditions[key]
            stats[claim["status"]] += 1
            stats["complete"] += claim["complete"]
            stats["yes_incomplete"] += claim["status"] == "yes" and not claim["complete"]
        for signal in signals:
            stats = positive[signal.kind]
            stats["triggered"] += 1
            stats["in_complete"] += ready
            if signal.episode:
                direct[signal.kind].add(signal.episode)
                stats["with_origin"] += 1
    return dict(
        scheduled=scheduled,
        complete_20s=complete,
        starts_with_cue=with_cue,
        starts_without_cue=scheduled - with_cue,
        thresholds={
            k: dict(
                states=_checked_states(v, scheduled),
                complete=v["complete"],
                sufficient_without_complete=v["yes_incomplete"],
            )
            for k, v in conditions.items()
        },
        # This is a census of observed prompts, not twelve negative labels when silent.
        cues={
            k: dict(
                triggered=v["triggered"],
                on_complete_20s=v["in_complete"],
                on_incomplete_20s=v["triggered"] - v["in_complete"],
                windows_with_direct_origin=v["with_origin"],
                distinct_direct_origins=len(direct[k]),
            )
            for k, v in positive.items()
        },
    )


def _population(source):
    book = PracticeBook(source)
    by_player = dict.fromkeys(k.player for k in source.schedule())
    return [dict(match=p.match_id, **_exercise(book._clips(p))) for p in by_player]


def _capture(row):
    n = row["scheduled"]
    if row["full_rules"].keys() != set(CUE_KINDS):
        raise ValueError("Missing full rule")
    for rule in row["full_rules"].values():
        count = rule["assessable"]
        if (
            count["d"] != n
            or rule["blocked_by_source"] + rule["missing_in_window"] + count["n"] != n
            or count["n"] != 0
            or rule["triggered"] is not None
        ):
            # The fixture has no full event provenance. Adding new evidence
            # requires scoring it, not silently treating a new label as negative.
            raise ValueError("Unsupported or inconsistent full-rule evidence")
        rule["states"] = _checked_states(Counter(unknown=n), n)
    for probe in row["questions"].values():
        known = probe["assessable"]["n"]
        yes = probe["raw"]["n"]
        if probe["assessable"]["d"] != n or probe["raw"]["d"] != known:
            raise ValueError("Unreconciled weak question")
        probe["states"] = _checked_states(Counter(yes=yes, no=known - yes, unknown=n - known), n)


def evidence_audit():
    capture = decision_pilot.rehearsal_evidence()
    for row in [*capture["matches"], capture]:
        _capture(row)
    return dict(
        schema="synthetic-evidence-audit/1",
        purpose="invented_only",
        contest_limit=dict(basis="occurrence_second_labels", difference_at_most=6, elapsed=None),
        single=_population(decision_practice),
        continuous=_population(decision_stream),
        capture=capture,
    )
