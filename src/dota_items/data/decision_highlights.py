"""Retrospective clip selection for invented timelines. No prediction or learned ranker."""

from collections import Counter
from dataclasses import asdict, dataclass

from dota_items.contracts.decision_case import Target
from dota_items.contracts.decision_trace import HORIZONS
from dota_items.contracts.review_study_versions import protocol_digest, require_digest
from dota_items.contracts.transition_player import START, STOP, PlayerKey

# Policy and all thresholds are confined to QA examples. The score is not shown as a probability.
POLICY = "synthetic-highlights/1"
_RULES = {
    "survival": (100, "risk"),
    "costly_hit": (94, "result"),
    "clear_and_catch": (92, "positive"),
    "withdraw": (91, "positive"),
    "contest": (88, "result"),
    "late_wave": (86, "result"),
    "tower": (83, "risk"),
    "support": (82, "risk"),
    "no_replacement": (80, "result"),
    "low_creep": (77, "result"),
    "changed": (72, "question"),
    "movement": (65, "question"),
}


@dataclass(frozen=True, slots=True)
class Cue:
    player: PlayerKey
    actor: tuple[int, int]
    second: int
    case_id: str
    kind: str
    target: Target | None
    episode: str | None

    def __post_init__(self):
        require_digest(self.case_id, "Highlighted decision")
        if (
            type(self.player) is not PlayerKey
            or type(self.second) is not int
            or not START <= self.second < STOP
            or type(self.actor) is not tuple
            or len(self.actor) != 2
            or any(type(i) is not int or i < 0 for i in self.actor)
            or self.actor[0] >= 2**14
            or self.actor[1] >= 2**18
            or type(self.kind) is not str
            or self.kind not in _RULES
            or self.target is not None
            and (type(self.target) is not Target or self.target.entity[0] == self.actor[0])
        ):
            raise ValueError("Unbound practice cue")
        if self.episode is not None:
            require_digest(self.episode, "Continuous event")

    @property
    def category(self):
        return _RULES[self.kind][1]


def _episode(player, event):
    # event_id deliberately includes the viewing decision. Here the same source
    # fact can occur in overlapping windows, irrespective of arrival delay.
    return protocol_digest(
        [
            POLICY,
            asdict(player),
            event["entity"],
            event["source"],
            event["kind"],
            event["end"],
            event["target"],
            event["ordinal"],
        ]
    )


def cues(point, setting, action, result, facts):
    """Only observed events/conditions may trigger a review, not the example's ID."""
    setting.bind(point)
    if (
        any(p["case_id"] != point.case_id for p in (action, result, facts))
        or (action["stage"], result["stage"]) != ("action", "outcome")
        or tuple(w["span"] for w in result["windows"]) != HORIZONS
        or any(w["start"] != point.actor.second for w in result["windows"])
    ):
        raise ValueError("Mismatched cue sources")
    a = point.actor
    if not a.entity:
        return ()
    activity = action["events"]
    events = result["events"]
    short, eight, middle, _ = result["windows"]
    focus = next((u for u in point.units if u.target == point.focus), None)
    found = []

    def add(kind, target=None, event=None):
        found.append(
            Cue(
                a.player,
                a.entity,
                a.second,
                point.case_id,
                kind,
                target,
                _episode(a.player, event) if event else None,
            )
        )

    damage = short["amounts"]["damage_received"]["value"]
    death = next(
        (
            w["first_confirmed_death"]
            for w in result["windows"]
            if w["death_evidence"] == "confirmed"
        ),
        None,
    )
    if death or (damage is not None and damage >= 300):
        incident = next(
            (
                e
                for e in events
                if (e["kind"] == "death" and e["end"] == death)
                or (not death and e["kind"] == "damage_received")
            ),
            None,
        )
        add("survival", event=incident)
    if focus:
        credit = next(
            (
                e
                for e in events
                if e["kind"] == "lane_gold"
                and tuple(e["target"]["entity"]) == point.focus.entity
                and (
                    e["known"]["second"] < short["end"]
                    or e["known"]["second"] == short["end"]
                    and result["samples"][short["span"]]["tick"] is not None
                    and e["known"]["tick"] <= result["samples"][short["span"]]["tick"]
                )
            ),
            None,
        )
        if (
            focus.health <= 100
            and eight["last_hit_delta"] == 0
            and eight["amounts"]["lane_gold"] == dict(value=0, complete=True)
        ):
            add("low_creep", point.focus)
        if credit and damage is not None and damage >= 200:
            add("costly_hit", point.focus, credit)
    tower = facts["tower"]
    if tower:
        forward = tower["closest"] <= 850 and tower["start"] - tower["closest"] >= 150
        missing = [s for s in point.last_seen if a.second - s.second >= 10]
        if (
            forward
            and setting.support_departed is not None
            and 0 <= a.second - setting.support_departed <= 12
            and not any(
                u.target.kind == "hero" and u.target.team == a.player.observer_team
                for u in point.units
            )
        ):
            add("support")
        if forward and len(missing) >= 2:
            add("tower")
        if (
            tower["start"] <= 850
            and tower["end"] - tower["start"] >= 500
            and eight["death_evidence"] == "none_recorded"
            and eight["continuous_positions"]
            and eight["amounts"]["damage_received"] == dict(value=0, complete=True)
        ):
            add("withdraw")
    departed = next((e for e in activity if e["kind"] == "leave_wave_area"), None)
    if (
        departed
        and departed["end"]["second"] < middle["end"]
        and middle["observation_complete"]
        and "entity_changed" not in middle["missing"]
        and all(
            middle["amounts"][k] == dict(value=0, complete=True)
            for k in ("lane_gold", "neutral_gold")
        )
    ):
        add("no_replacement", event=departed)
    wave, clear = facts["next_wave"], facts["clear_confirmed"]
    if wave and clear is not None:
        cleared = next(e for e in events if e["kind"] == "camp_clear")
        # A receipt can arrive during the passage although the clear was
        # earlier. Require the event and confirmation inside the observed run.
        if (
            wave["close"] is False
            and wave["first"] <= cleared["end"]["second"] <= clear <= wave["last"]
            and wave["last"] <= middle["end"]
            and middle["continuous_positions"]
            and wave["observations"] >= 2
            and cleared["known"]["tick"] <= result["samples"][wave["last"] - a.second]["tick"]
            and middle["amounts"]["lane_gold"] == dict(value=0, complete=True)
        ):
            add("late_wave", event=cleared)
        # A class receipt from before this visit or from after the return
        # cannot establish that both resources were obtained on this trip.
        returned = next((e for e in result["episodes"] if e["phase"] == "return_after_clear"), None)
        entry = next((e for e in activity if e["kind"] == "enter_camp_area"), None)
        if (
            returned
            and returned["evidence"][0] == cleared["event_id"]
            and entry
            and returned["known"]["second"] <= wave["first"]
            and wave["close"] is True
            and wave["credited"]
            and any(
                e["kind"] == "neutral_gold"
                and entry["end"]["tick"] <= e["end"]["tick"] <= cleared["end"]["tick"]
                and e["known"]["tick"] <= returned["known"]["tick"]
                and e["entity"] == a.entity
                and any(
                    shot["kind"] == "attack_neutral"
                    and shot["entity"] == a.entity
                    and shot["target"] == e["target"]
                    and entry["end"]["tick"] <= shot["end"]["tick"] <= e["end"]["tick"]
                    for shot in activity
                )
                for e in events
            )
        ):
            add("clear_and_catch", event=cleared)
    if facts["competition"]:
        shot = next(
            e
            for e in activity
            if e["kind"] == "attack_neutral"
            and list(e["target"]["entity"]) == facts["competition"][0]
        )
        add("contest", Target(**shot["target"]), event=shot)
    if (
        any(e["kind"] == "wave_moved_out" for e in activity)
        or (facts["camp_entered"] is not None and facts["attack_observed"] is None)
        or facts["other_area"] is not None
    ):
        add("movement")
    if (
        point.wave
        and setting.camp_seen == a.second
        and any(e["kind"] == "enemy_visible" and e["end"]["second"] > a.second for e in activity)
    ):
        add("changed")
    return tuple(found)


def _key(cue):
    return (
        -_RULES[cue.kind][0],
        cue.second,
        cue.kind,
        cue.case_id,
        cue.target.entity if cue.target else (),
        cue.episode or "",
    )


def _same_event(a, b):
    if a.player != b.player or a.actor != b.actor:
        return False
    return (
        a.case_id == b.case_id
        or (a.episode is not None and a.episode == b.episode)
        or (a.target is not None and a.target == b.target and abs(a.second - b.second) <= 8)
    )


def shortlist(player, candidates):
    """Keep one clip per decision, direct event or short same-target sequence.

    Use the best anchor, never a chain of adjacent rows that could span minutes.
    Reserve a positive review in the first three if the evidence permits.
    """
    if type(player) is not PlayerKey or type(candidates) is not tuple:
        raise ValueError("Expected one player's immutable candidate list")
    bindings, times, by_case = {}, {}, {}
    for c in candidates:
        if (
            type(c) is not Cue
            or c.player != player
            or bindings.setdefault(c.case_id, (c.actor, c.second)) != (c.actor, c.second)
            or times.setdefault(c.second, c.case_id) != c.case_id
        ):
            raise ValueError("Mixed player or conflicting decision identity")
        by_case.setdefault(c.case_id, []).append(c)
    # Keep every original target and episode on the selected anchor, including
    # lower-priority signals. Do not transitively join events via a discarded clip.
    anchors = []
    groups = [sorted(group, key=_key) for group in by_case.values()]
    for group in sorted(groups, key=lambda group: _key(group[0])):
        if not any(_same_event(c, o) for prior in anchors for o in prior for c in group):
            anchors.append(group)
    unique = [group[0] for group in anchors]
    good = next((c for c in unique if c.category == "positive"), None)
    if good and good not in unique[:3]:
        unique.remove(good)
        unique.insert(2, good)
    return tuple(unique[:5]), len(unique)


def _fraction(n, d):
    return dict(n=n, d=d, rate=n / d if d else None)


def sufficiently_observed(outcome):
    """Coverage of a common audit horizon, independent of cue category and rank."""
    window = next(w for w in outcome["windows"] if w["span"] == 20)
    return (
        outcome["source_present"]
        and window["observation_complete"]
        and all(amount["complete"] for amount in window["amounts"].values())
        and window["death_log_complete"]
        and window["death_evidence"] in {"confirmed", "none_recorded"}
        and not {"unknown_life", "entity_changed"}.intersection(window["missing"])
    )


def evaluate(player, candidates, *, reference, risks, coverage, unknown):
    """Compare a complete scheduled practice timeline to a separate scenario key.

    Coverage and missing reasons include unselected times. Risk recall counts
    risky *moments* shown for any reason, independent of the top cue's category.
    """
    picks, unique = shortlist(player, candidates)
    if (
        type(reference) is not frozenset
        or type(risks) is not frozenset
        or type(coverage) is not dict
        or type(unknown) is not dict
        or unknown.keys() != coverage.keys()
        or not risks <= reference <= coverage.keys()
        or not {c.second for c in candidates} <= coverage.keys()
        or any(
            type(t) is not int or not START <= t < STOP
            for rows in (coverage, unknown, reference, risks)
            for t in rows
        )
        or any(type(v) is not bool for v in coverage.values())
        or any(
            type(row) is not tuple
            or not all(type(k) is str and k for k in row)
            or len(set(row)) != len(row)
            for row in unknown.values()
        )
    ):
        raise ValueError("Incomplete or inconsistent practice audit")
    chosen = {c.second for c in picks}
    if len(chosen) != len(picks):
        raise ValueError("Ambiguous practice key")

    def precision(n):
        window = picks[:n]
        return _fraction(sum(c.second in reference for c in window), len(window))

    return dict(
        match=player.match_id,
        hero=player.hero_id,
        scheduled=len(coverage),
        raw=len(candidates),
        reviewable=unique,
        duplicate=len(candidates) - unique,
        shown=len(picks),
        precision_at_3=precision(3),
        precision_at_5=precision(5),
        risk_recall=_fraction(len(chosen & risks), len(risks)),
        false_positives=sorted(chosen - reference),
        misses=sorted(reference - chosen),
        sufficient=_fraction(sum(coverage[t] for t in chosen), len(picks)),
        coverage_all=_fraction(sum(coverage.values()), len(coverage)),
        unknown=dict(sorted(Counter(k for row in unknown.values() for k in row).items())),
    )
