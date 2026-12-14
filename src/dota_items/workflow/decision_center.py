"""The practice center uses the original session, tickets and projections."""

from pathlib import Path

from dota_items.contracts.decision_context import CENTER
from dota_items.contracts.decision_trace import DecisionCase
from dota_items.data.decision_case import action_view, outcome_view
from dota_items.data.decision_highlights import (
    POLICY,
    cues,
    evaluate,
    shortlist,
    sufficiently_observed,
)
from dota_items.data.decision_options import options
from dota_items.data.decision_review import review_facts

from . import decision_practice as practice
from .decision_case import DecisionBook, OutOfSequence

UI = Path(__file__).with_name("review_casebook_ui")


def _review(case, outcome):
    point = case.point
    setting = practice.situation(point)
    action = action_view(DecisionCase(point, case.action))
    facts = review_facts(case, setting, action, outcome)
    signals = cues(point, setting, action, outcome, facts)
    unknown = []
    if not case.action:
        unknown.append("no_activity")
    if not case.results:
        unknown.append("no_outcome")
    else:
        for key in outcome["windows"][-1]["missing"]:
            unknown.append(key)
    if facts["camp_entered"] is not None and not facts["attack_observed"]:
        unknown.append("unconfirmed_attack")
    if facts["attack_observed"] is not None and facts["neutral_damage"] is None:
        unknown.append("no_neutral_damage")
    if outcome.get("attack_income") and any(
        t["credited_sequence"] is None and t["gold"] is not None
        for t in outcome["attack_income"]["targets"]
    ):
        unknown.append("unlinked_shot")
    return facts, signals, unknown


class PracticeBook(DecisionBook):
    def __init__(self):
        super().__init__(
            practice.schedule(), practice.observation, practice.activity, practice.results
        )

    def topics(self):
        return practice.topics()

    def _present(self, case, body):
        if body["stage"] == "action":
            return body
        if body["stage"] == "observation":
            extra = options(case.point, practice.situation(case.point))
        else:
            facts, signals, unknown = _review(case, body)
            extra = dict(facts=facts, cues=[c.kind for c in signals], unknown=unknown)
        return {**body, "practice": dict(schema=CENTER, case_id=case.point.case_id, **extra)}

    def _clips(self, player):
        """Read exactly one invented match, only for an explicitly post-game use."""
        for s in self._schedule:
            if s.player != player:
                continue
            point = self._observe(s)
            if point.actor.player != s.player or point.actor.second != s.second:
                raise ValueError("Mismatched scheduled case")
            case = DecisionCase(point, self._read_action(s), self._read_results(s))
            outcome = outcome_view(case)
            _, signals, unknown = _review(case, outcome)
            yield s, point, signals, tuple(unknown), sufficiently_observed(outcome)

    def retrospective(self, request):
        if (
            type(request) is not dict
            or request.keys() != {"purpose", "selection_id"}
            or request["purpose"] not in ("post_game_highlights", "post_game_summary")
        ):
            raise ValueError("Retrospective selection requires an explicit purpose")
        selected = next(
            (s for s in self._schedule if s.selection_id == request["selection_id"]), None
        )
        if selected is None:
            raise OutOfSequence("Unknown practice selection")
        index = {}
        candidates = []
        for s, point, signals, _, _ in self._clips(selected.player):
            candidates.extend(signals)
            index[point.case_id] = s.selection_id
        picks, eligible = shortlist(selected.player, tuple(candidates))

        def clip(cue):
            row = dict(selection_id=index[cue.case_id], second=cue.second)
            if request["purpose"] == "post_game_summary":
                row.update(
                    kind=cue.kind,
                    category=cue.category,
                    also=[
                        other.kind
                        for other in candidates
                        if other.case_id == cue.case_id and other.kind != cue.kind
                    ],
                )
            return row

        return dict(
            schema=POLICY,
            purpose=request["purpose"],
            selection_id=selected.selection_id,
            match_id=selected.player.match_id,
            scheduled=len(index),
            eligible=eligible,
            merged=len(candidates) - eligible,
            clips=[clip(c) for c in picks],
        )


def practice_audit():
    """Reproducible QA expectations only. Never read by ranking or the HTTP service."""
    # Useful to discuss, safety situation. This is a hand-authored scenario key,
    # not blinded judgments, user answers or an estimate for a player population.
    expectations = {
        201: ((610, 680, 715, 750, 785, 820, 855), (610, 820, 855)),
        202: ((615, 687), (615,)),
    }
    book = PracticeBook()
    report = []
    for player in dict.fromkeys(s.player for s in practice.schedule()):
        reference, risks = expectations[player.match_id]
        candidates, coverage, unknown = [], {}, {}
        for s, _, signals, missing, sufficient in book._clips(player):
            candidates.extend(signals)
            coverage[s.second] = sufficient
            unknown[s.second] = missing
        rows = tuple(candidates)
        metrics = evaluate(
            player,
            rows,
            reference=frozenset(reference),
            risks=frozenset(risks),
            coverage=coverage,
            unknown=unknown,
        )
        picks, _ = shortlist(player, rows)
        report.append(
            dict(
                **metrics,
                reference=reference,
                risks=risks,
                selected=[dict(second=c.second, kind=c.kind) for c in picks],
            )
        )
    return dict(schema=CENTER, policy=POLICY, purpose="synthetic_qa_only", matches=report)
