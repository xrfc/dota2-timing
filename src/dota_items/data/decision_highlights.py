"""Retrospective clip selection for invented timelines. No prediction or learned ranker."""

from collections import Counter
from dataclasses import asdict, dataclass

from dota_items.contracts.decision_case import Target
from dota_items.contracts.decision_trace import HORIZONS
from dota_items.contracts.review_study_versions import protocol_digest, require_digest
from dota_items.contracts.transition_player import START, STOP, PlayerKey

from .decision_segments import Segment, behaviour_groups, segment
from .decision_sufficiency import assess_thresholds
from .decision_trips import payment_witnesses, unconfirmed_entry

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
CUE_KINDS = tuple(_RULES)


@dataclass(frozen=True, slots=True)
class Cue:
    player: PlayerKey
    actor: tuple[int, int]
    second: int
    case_id: str
    kind: str
    target: Target | None
    episode: str | None
    segment: Segment | None = None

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
            or self.segment is not None
            and type(self.segment) is not Segment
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
    if not a.entity or not a.position:
        return ()
    activity = action["events"]
    events = result["events"]
    short, eight, middle, _ = result["windows"]
    focus = next((u for u in point.units if u.target == point.focus), None)
    found = []

    def add(kind, target=None, event=None):
        span = segment(point, setting, action, result, facts, kind, target, event)
        if span is None:  # No single continuous motion met the distance conditions.
            return
        found.append(
            Cue(
                a.player,
                a.entity,
                a.second,
                point.case_id,
                kind,
                target,
                _episode(a.player, event) if event else None,
                span,
            )
        )

    claims = assess_thresholds(result)
    death = next(
        (
            w["first_confirmed_death"]
            for w in result["windows"]
            if w["death_evidence"] == "confirmed"
            and all(
                r["connection"] == "continuous"
                for r in result["samples"][1 : w["first_confirmed_death"]["second"] - a.second]
            )
        ),
        None,
    )
    if death or claims["received_300"]["status"] == "yes":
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
        payments = payment_witnesses(events, facts.get("observations", ()))
        credit = next(
            (
                e
                for e in events
                if e["kind"] == "lane_gold"
                and e["event_id"] in payments
                and e["entity"] == a.entity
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
            and claims["zero_hits"]["status"] == "yes"
            and eight["amounts"]["lane_gold"] == dict(value=0, complete=True)
        ):
            add("low_creep", point.focus)
        if credit and claims["received_200"]["status"] == "yes":
            add("costly_hit", point.focus, credit)
    if facts["tower"]:
        missing = [s for s in point.last_seen if a.second - s.second >= 10]
        if (
            setting.support_departed is not None
            and 0 <= a.second - setting.support_departed <= 12
            and not any(
                u.target.kind == "hero" and u.target.team == a.player.observer_team
                for u in point.units
            )
        ):
            add("support")
        if len(missing) >= 2:
            add("tower")
        if (
            eight["death_evidence"] == "none_recorded"
            and eight["continuous_positions"]
            and eight["amounts"]["damage_received"] == dict(value=0, complete=True)
        ):
            add("withdraw")
    departed = next((e for e in activity if e["kind"] == "leave_wave_area"), None)
    if (
        departed
        and departed["end"]["second"] < middle["end"]
        and middle["continuous_positions"]
        and all(
            middle["amounts"][k] == dict(value=0, complete=True)
            for k in ("lane_gold", "neutral_gold")
        )
    ):
        add("no_replacement", event=departed)
    by_id = {e["event_id"]: e for e in events}
    for kind, key, index in (("clear_and_catch", "catch", 4), ("late_wave", "overlap", 2)):
        proof = next((trip[key] for trip in facts["trips"] if trip[key]), None)
        if proof:
            add(kind, event=by_id[proof[index]])
    if facts["competition"]:
        shot = next(e for e in activity if e["event_id"] == facts["contest_shots"][0])
        add("contest", Target(**shot["target"]), event=shot)
    if (
        any(e["kind"] == "wave_moved_out" for e in activity)
        or unconfirmed_entry(facts["trips"], activity)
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


def _groups(player, candidates):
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
    return [sorted(group, key=_key) for group in by_case.values()]


def legacy_shortlist(player, candidates):
    """Version 1 comparison. Group only by case, direct event or short same target."""
    groups = _groups(player, candidates)
    # Keep every original target and episode on the selected anchor, including
    # lower-priority signals. Do not transitively join events via a discarded clip.
    anchors = []
    for group in sorted(groups, key=lambda group: _key(group[0])):
        if not any(_same_event(c, o) for prior in anchors for o in prior for c in group):
            anchors.append(group)
    return _quota([group[0] for group in anchors])


def _quota(unique):
    good = next((c for c in unique if c.category == "positive"), None)
    if good and good not in unique[:3]:
        unique.remove(good)
        unique.insert(2, good)
    return tuple(unique[:5]), len(unique)


@dataclass(frozen=True, slots=True)
class SelectionSteps:
    groups: tuple[tuple[Cue, tuple[Cue, ...]], ...]
    suppressed: tuple[tuple[Cue, Cue, str], ...]
    ranked: tuple[Cue, ...]
    shown: tuple[Cue, ...]


def selection_steps(player, candidates):
    """Keep each suppression witness without consulting any scoring references."""
    originals = _groups(player, candidates)
    if any(c.segment is None for c in candidates):
        raise ValueError("Incompatible cue sources")
    groups = tuple(sorted(behaviour_groups(candidates, _key), key=lambda g: _key(g[0])))
    unique, suppressed = [], []
    evidence = {g[0].case_id: {c.episode for c in g if c.episode} for g in originals}
    for c, _ in groups:
        for a in unique:
            if c.case_id == a.case_id:
                suppressed.append((c, a, "same_second"))
                break
            if (
                c.actor == a.actor
                and c.episode
                and (
                    c.episode == a.episode
                    or c.episode in evidence[a.case_id]
                    and abs(a.segment.first - c.segment.first) <= 6
                )
            ):
                suppressed.append((c, a, "same_source"))
                break
        else:
            unique.append(c)
    shown, _ = _quota(unique)
    return SelectionSteps(groups, tuple(suppressed), tuple(unique), shown)


def shortlist(player, candidates):
    """Rank independent behaviour segments. Preserve v1 for unannotated external cues."""
    if type(candidates) is tuple and all(type(c) is Cue and c.segment is None for c in candidates):
        return legacy_shortlist(player, candidates)
    steps = selection_steps(player, candidates)
    return steps.shown, len(steps.ranked)


def _fraction(n, d):
    return dict(n=n, d=d, rate=n / d if d else None)


def comparison_methods(player, candidates):
    """Same trigger table, observation range and five display slots for each method."""
    by_second = sorted((g[0] for g in _groups(player, candidates)), key=_key)
    remaining = by_second.copy()
    uniform = []
    width = (STOP - START) // 5
    for center in range(START + width // 2, STOP, width):
        if not remaining:
            break
        pick = min(remaining, key=lambda c: (abs(c.second - center), c.second))
        remaining.remove(pick)
        uniform.append(pick)
    apart = []
    for c in by_second:
        if all(abs(other.second - c.second) >= 12 for other in apart):
            apart.append(c)
    return dict(
        uniform=(tuple(uniform), len(by_second)),
        cooldown=_quota(apart),
        legacy=legacy_shortlist(player, candidates),
        continuous=shortlist(player, candidates),
    )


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
