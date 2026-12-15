"""The practice center uses the original session, tickets and projections."""

from pathlib import Path

from dota_items.contracts.decision_context import CENTER
from dota_items.contracts.decision_trace import DecisionCase
from dota_items.data.decision_case import action_view, before_view, outcome_view
from dota_items.data.decision_highlights import (
    POLICY,
    cues,
    evaluate,
    shortlist,
    sufficiently_observed,
)
from dota_items.data.decision_options import options
from dota_items.data.decision_review import review_facts
from dota_items.data.decision_sufficiency import assess_thresholds
from dota_items.data.decision_trips import unconfirmed_entry

from . import decision_practice as practice
from .decision_case import DecisionBook, OutOfSequence

UI = Path(__file__).with_name("review_casebook_ui")


def _review(case, outcome, setting):
    point = case.point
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
    if unconfirmed_entry(facts["trips"], action["events"]):
        unknown.append("unconfirmed_attack")
    if facts["attack_observed"] is not None and facts["neutral_damage"] is None:
        unknown.append("no_neutral_damage")
    if outcome.get("attack_income") and any(
        t["credited_sequence"] is None and t["gold"] is not None
        for t in outcome["attack_income"]["targets"]
    ):
        unknown.append("unlinked_shot")
    return facts, signals, unknown


def _figures(facts, outcome):
    """Selected facts for the explicit post-game summary. No inferred totals."""
    short, _, middle, _ = outcome["windows"]
    death = next(
        (
            w["first_confirmed_death"]["second"]
            for w in outcome["windows"]
            if w["death_evidence"] == "confirmed"
        ),
        None,
    )
    paid = outcome.get("attack_income", {}).get("windows", ())
    clear_refs = [
        t[key][index]
        for key, index in (("catch", 4), ("overlap", 2))
        for t in facts["trips"]
        if t[key]
    ]
    # When the window spans multiple visits, do not print an unrelated first clear.
    relevant = next(
        (e for e in outcome["events"] if clear_refs and e["event_id"] == clear_refs[0]), None
    )
    return dict(
        start=short["start"],
        damage_6=short["amounts"]["damage_received"],
        lane_20=middle["amounts"]["lane_gold"],
        neutral_20=middle["amounts"]["neutral_gold"],
        verified_20=next((w["confirmed_gold"] for w in paid if w["span"] == 20), None),
        death=death,
        cleared=relevant["known"]["second"] if relevant else None,
        clear_event=relevant["event_id"] if relevant else None,
        clear_site=relevant["site"] if relevant else None,
        wave=facts["next_wave"]["first"] if facts["next_wave"] else None,
    )


class PracticeBook(DecisionBook):
    def __init__(self, source=practice):
        super().__init__(source.schedule(), source.observation, source.activity, source.results)
        self._source = source

    def topics(self):
        return self._source.topics()

    def _present(self, case, body):
        if body["stage"] == "action":
            return body
        setting = self._source.situation(case.point)
        if body["stage"] == "observation":
            extra = options(case.point, setting)
            if hasattr(self._source, "timeline"):
                extra["timeline"] = self._source.timeline(case.point)
        else:
            facts, signals, unknown = _review(case, body, setting)
            extra = dict(
                facts=facts,
                cues=[c.kind for c in signals],
                unknown=unknown,
                thresholds=assess_thresholds(body),
            )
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
            facts, signals, unknown = _review(case, outcome, self._source.situation(point))
            yield s, case, signals, tuple(unknown), facts, outcome

    def _witnesses(self, selection, case):
        """The summary must reproduce the three actual projections without issuing tickets."""
        before = DecisionCase(case.point)
        motion = DecisionCase(case.point, case.action)
        binding = dict(
            number=self._schedule.index(selection) + 1, selection_id=selection.selection_id
        )
        return [
            {**self._present(before, before_view(case.point)), **binding},
            {**action_view(motion), **binding},
            {**self._present(case, outcome_view(case)), **binding},
        ]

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
        index, summaries = {}, {}
        candidates = []
        for s, case, signals, _, facts, outcome in self._clips(selected.player):
            case_id = case.point.case_id
            candidates.extend(signals)
            index[case_id] = s.selection_id
            if request["purpose"] == "post_game_summary":
                summaries[case_id] = (s, case, _figures(facts, outcome))
        picks, eligible = shortlist(selected.player, tuple(candidates))

        def clip(cue):
            row = dict(selection_id=index[cue.case_id], second=cue.second)
            if request["purpose"] == "post_game_summary":
                s, case, figures = summaries[cue.case_id]
                row.update(
                    kind=cue.kind,
                    category=cue.category,
                    figures=figures,
                    evidence=self._witnesses(s, case),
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
        for s, _, signals, missing, _, outcome in book._clips(player):
            candidates.extend(signals)
            coverage[s.second] = sufficiently_observed(outcome)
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
