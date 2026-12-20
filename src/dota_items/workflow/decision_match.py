"""A public journey, with the same single-use reveal sequence as PracticeBook."""

import json
from dataclasses import dataclass

from dota_items.contracts.decision_match import SCHEMA, Start
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data.decision_match import forecast, windows
from dota_items.data.decision_match_continuity import history, provenance
from dota_items.data.decision_match_ledger import checked
from dota_items.data.decision_match_state import validate

from . import decision_match_world as world
from .decision_case import OutOfSequence, RevealBook


@dataclass(frozen=True, slots=True)
class _Moment:
    selection: Start
    case_id: str
    frozen: str

    @property
    def state(self):
        return json.loads(self.frozen)


def _layer(point, stage, **extra):
    return dict(schema=SCHEMA, stage=stage, case_id=point.case_id, **extra)


class MatchBook(RevealBook):
    """The point and the commands are immutable until the next ticket is consumed."""

    _registered = staticmethod(world.schedule)

    def __init__(self, source=world):
        self._schedule = source.schedule()
        if self._schedule != self._registered():
            raise ValueError("Changed observation schedule")
        self._number = {s: i for i, s in enumerate(self._schedule, 1)}
        self._observe = source.state
        self._read_action = source.activity
        self._read_results = source.results
        super().__init__()

    def catalog(self):
        return dict(schema=SCHEMA, items=[s.item(n) for s, n in self._number.items()])

    def _before(self, s):
        state = self._observe(s)
        validate(s, state)
        item = s.item(self._number[s])
        point = _Moment(
            s, protocol_digest([SCHEMA, item, state]), json.dumps(state, allow_nan=False)
        )
        return point, _layer(
            point, "observation", item=item, state=point.state, forecast=forecast(s, state)
        )

    def _action(self, s, current, *, overlap=False):
        events = checked(s, self._read_action(s), commands=True)
        if not overlap:
            events = tuple(e for e in events if e.index == s.index)
        state = current.point.state
        for event in events:
            provenance(state, event)
        if any(
            e.index == s.index and (state["status"] != "alive" or e.life != state["life"])
            for e in events
        ):
            raise ValueError("Command not attributed to the observed life")
        return events, _layer(current.point, "action", events=[r.wire() for r in events])

    def _outcome(self, s, current, *, overlap=False):
        outcome = checked(s, self._read_results(s), commands=False)
        if not overlap:
            outcome = tuple(e for e in outcome if e.index == s.index)
        report = windows(s, current.point.state, current.action, outcome)
        return _layer(current.point, "outcome", events=[r.wire() for r in outcome], windows=report)

    def attacks(self, request):
        """Only the current completed tab may request its same-start supplement."""
        from .decision_attack_report import revealed

        if not (
            type(request) is dict
            and request.keys() == {"tab", "revision", "number", "selection_id", "case_id"}
            and type(request["tab"]) is str
            and type(request["number"]) is type(request["revision"]) is int
        ):
            raise ValueError("Invalid attack review request")
        tab = request["tab"]
        with self._lock:
            view = self._views.get(tab)
            if not (
                view
                and view.next_stage == "done"
                and view.number == request["number"]
                and view.revision == request["revision"]
                and view.point.case_id == request["case_id"]
                and view.point.selection.topic == "wave"
                and view.point.selection.selection_id == request["selection_id"]
            ):
                raise OutOfSequence("No completed wave in this tab")
        sheet = revealed(view.point.case_id)
        with self._lock:
            if self._views.get(tab) is not view:
                raise OutOfSequence("Superseded attack review")
        return sheet

    def freeze(self, match=None):
        """Seal all scheduled claims before any command, result or selector runs."""
        frozen = []
        for s, n in self._number.items():
            if match is not None and s.player.match_id != match:
                continue
            point, body = self._before(s)
            frozen.append((point, dict(**body, number=n, selection_id=s.selection_id)))
        return frozen

    def witnesses(self, frozen):
        """Offline or explicitly requested retrospective projections, no ticket state."""
        rows = []
        starting_pairs = {}
        for point, p in frozen:
            s = point.selection
            binding = dict(number=self._number[s], selection_id=s.selection_id)
            expected = _layer(
                point,
                "observation",
                item=s.item(self._number[s]),
                state=point.state,
                forecast=forecast(s, point.state),
            )
            if protocol_digest(p) != protocol_digest({**expected, **binding}):
                raise ValueError("Changed precommitted hypothesis")
            pair = p["state"]["starting_pair"]
            if pair and starting_pairs.setdefault(s.player, pair) != pair:
                raise ValueError("Inconsistent opening history")
            partial = _Review(point)
            # Only explicit post-game summaries and offline evaluation need
            # the shared ledger. A ticketed reveal never delivers other prompts.
            events, a = self._action(s, partial, overlap=True)
            o = self._outcome(s, _Review(point, events), overlap=True)
            rows.append([p, {**a, **binding}, {**o, **binding}])
        history(rows)
        return rows

    def retrospective(self, request):
        from dota_items.data.decision_match_ranking import rank

        if not (
            type(request) is dict
            and request.keys() == {"purpose", "selection_id"}
            and request["purpose"] in ("post_game_highlights", "post_game_summary")
        ):
            raise ValueError("Retrospective request requires an explicit purpose")
        key = request["selection_id"]
        selected = next((s for s in self._schedule if s.selection_id == key), None)
        if not selected:
            raise OutOfSequence("Unknown practice selection")
        m = selected.player.match_id
        evidence = self.witnesses(self.freeze(m))
        ranking = rank(evidence)
        clips = ranking["clips"]
        body = dict(schema=SCHEMA, match_id=m, scheduled=len(evidence), **request)
        if request["purpose"] == "post_game_summary":
            # All witnesses allow independent verification of winners and omissions.
            return dict(**body, clips=clips, evidence=evidence)
        # The location-only view has no future evidence. Reconcile the
        # displayed order against the trace in public schedule order, so a
        # truncated or shuffled list is detectable even on the first visit.
        positions = {
            r["selection_id"]: r["rank"] for r in ranking["trace"] if r["reason"] == "shown"
        }
        if len(positions) != len(clips) or any(
            positions.get(c["selection_id"]) != i for i, c in enumerate(clips, 1)
        ):
            raise ValueError("Post-game locations disagree with the selected trace")
        return dict(
            **body,
            positions=[positions.get(p["selection_id"], 0) for p, _, _ in evidence],
            clips=[{k: clip[k] for k in ("selection_id", "second")} for clip in clips],
        )


@dataclass(frozen=True, slots=True)
class _Review:
    point: _Moment
    action: tuple = ()
