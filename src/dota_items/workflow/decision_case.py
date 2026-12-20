"""A bounded, per-tab reveal sequence. Only the requested stage calls its reader."""

import re
import secrets
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import asdict, dataclass
from threading import Lock

from dota_items.contracts.decision_case import SCHEMA, DecisionPoint
from dota_items.contracts.decision_trace import Activity, DecisionCase, Results
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.contracts.transition_player import START, STOP, PlayerKey
from dota_items.data.decision_case import action_view, before_view, outcome_view


class OutOfSequence(ValueError):
    """The tab, case or current stage does not match the supplied ticket."""


@dataclass(frozen=True, slots=True)
class Selection:
    """Scheduled before inspecting any outcome or testing whether its source exists."""

    player: PlayerKey
    second: int

    def __post_init__(self):
        if not (
            type(self.player) is PlayerKey
            and type(self.second) is int
            and START <= self.second < STOP
        ):
            raise ValueError("Invalid observation selection")

    @property
    def selection_id(self):
        return protocol_digest([SCHEMA, asdict(self)])


@dataclass(frozen=True, slots=True)
class _View:
    revision: int
    number: int
    point: object | None
    next_stage: str
    ticket: str
    action: object | None = None


class RevealBook:
    """One-use stage tickets shared by independent observation protocols."""

    def __init__(self):
        self._views = OrderedDict()
        self._lock = Lock()

    def _remember(self, tab, view):
        self._views[tab] = view
        self._views.move_to_end(tab)
        if len(self._views) > 64:
            self._views.popitem(last=False)

    def reveal(self, stage: str, request: dict) -> tuple[dict, str | None]:
        fields = {"tab", "revision", "number", "selection_id"}
        if stage in ("action", "outcome"):
            fields.update(("case_id", "ticket"))
        elif stage != "observation":
            raise ValueError("Unrecognized reveal stage")
        if type(request) is not dict or request.keys() != fields:
            raise ValueError("Invalid reveal fields")
        tab, revision, number = (request[k] for k in ("tab", "revision", "number"))
        if not (
            type(tab) is str
            and re.fullmatch("[a-f0-9]{32}", tab)
            and type(revision) is int
            and 0 < revision < 2**53
            and type(number) is int
            and 1 <= number <= len(self._schedule)
        ):
            raise ValueError("Invalid tab or selection")
        selection = self._schedule[number - 1]
        if request["selection_id"] != selection.selection_id:
            raise OutOfSequence("Stale catalog")
        with self._lock:
            current = self._views.get(tab)
            if stage == "observation":
                if current is not None and revision <= current.revision:
                    raise OutOfSequence("Stale navigation")
                # A failed navigation invalidates the last ticket too. Keep a revision
                # tombstone so a delayed earlier request cannot resurrect that case.
                self._remember(tab, _View(revision, number, None, "invalid", ""))
                point, body = self._before(selection)
                next_view = _View(revision, number, point, "action", secrets.token_hex(32))
            else:
                if not (
                    current is not None
                    and current.point is not None
                    and current.next_stage == stage
                    and (current.revision, current.number) == (revision, number)
                    and request["case_id"] == current.point.case_id
                    and type(request["ticket"]) is str
                    and re.fullmatch("[a-f0-9]{64}", request["ticket"])
                    and secrets.compare_digest(current.ticket, request["ticket"])
                ):
                    raise OutOfSequence("Wrong observation or reveal stage")
                if stage == "action":
                    action, body = self._action(selection, current)
                    next_view = _View(
                        revision, number, current.point, "outcome", secrets.token_hex(32), action
                    )
                else:
                    body = self._outcome(selection, current)
                    next_view = _View(revision, number, current.point, "done", "")
            # Rotate the ticket only after validation. A rejected payload can be retried.
            self._remember(tab, next_view)
            return {
                **body,
                "number": number,
                "selection_id": selection.selection_id,
            }, next_view.ticket or None


class DecisionBook(RevealBook):
    """One tab can hold one active case. No participant answers or history are persisted."""

    def __init__(
        self,
        selections: tuple[Selection, ...],
        observe: Callable[[Selection], DecisionPoint],
        read_action: Callable[[Selection], Activity | None],
        read_results: Callable[[Selection], Results | None],
    ):
        if (
            type(selections) is not tuple
            or not selections
            or any(type(s) is not Selection for s in selections)
        ):
            raise ValueError("Expected an explicit predecision schedule")

        def key(s):
            return s.second, s.player.match_id, s.player.player_slot

        if len({key(s) for s in selections}) != len(selections):
            raise ValueError("Ambiguous scheduled player and time")
        self._schedule = tuple(sorted(selections, key=key))
        self._observe = observe
        self._read_action = read_action
        self._read_results = read_results
        super().__init__()

    def catalog(self):
        # No point hashes, other observers' snapshots or future availability in navigation.
        return {
            "schema": SCHEMA,
            "items": [
                {
                    "number": n,
                    "selection_id": s.selection_id,
                    "match_id": s.player.match_id,
                    "player_slot": s.player.player_slot,
                    "second": s.second,
                    "team": s.player.observer_team,
                    "hero_id": s.player.hero_id,
                }
                for n, s in enumerate(self._schedule, 1)
            ],
        }

    def _present(self, case: DecisionCase, body: dict) -> dict:
        """Extend one validated layer before consuming its single-use ticket."""
        return body

    def _before(self, selection):
        point = self._observe(selection)
        if not (
            type(point) is DecisionPoint
            and point.actor.player == selection.player
            and point.actor.second == selection.second
        ):
            raise ValueError("Observation does not match the schedule")
        case = DecisionCase(point)
        body = before_view(point)
        return point, self._present(case, body)

    def _action(self, selection, current):
        action = self._read_action(selection)
        case = DecisionCase(current.point, action)
        body = action_view(case)
        return action, self._present(case, body)

    def _outcome(self, selection, current):
        case = DecisionCase(current.point, current.action, self._read_results(selection))
        body = outcome_view(case)
        return self._present(case, body)
