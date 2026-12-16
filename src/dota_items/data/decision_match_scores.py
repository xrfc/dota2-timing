"""Offline checks for the frozen journey. Blind questions never consume a shortlist."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import dist

from dota_items.contracts.decision_match import GOALS, PRIMARY, SPANS, clock
from dota_items.contracts.review_study_versions import protocol_digest

from .decision_match_proof import survival
from .decision_match_ranking import (
    CLIP_KEYS,
    LIMIT,
    bind,
    count_trace,
    primary,
    primary_supported,
    same_subject,
    spread,
)
from .decision_metrics import assignment, ratio

_STATUSES = ("yes", "no", "unknown", "conflict")
_KNOWN = ("yes", "no")
_ROLES = ("positive", "risk")


def _bound_answer(p, name, status, rows):
    # The only cross-life question is whether the same observer reappeared
    # at base after dying. This cannot witness a continuous trip or resupply.
    if name == "fountain" and status == "yes":
        if len(rows) != 2:
            return False
        death, spawn = rows
        return (
            p["item"]["topic"] == "exit"
            and same_subject(p, death)
            and death["kind"] == "death"
            and spawn["kind"] == "spawn"
            and spawn["index"] == death["index"]
            and spawn["actor"] == death["actor"]
            and spawn["life"] == death["life"] + 1
            and death["occurred"] < spawn["occurred"]
            and spawn["xy"] is not None
            and dist(spawn["xy"], p["state"]["sites"]["base"]) <= 200
        )
    return all(same_subject(p, e) for e in rows)


def _check_payments(topic, name, evidence, scope):
    """A balanced total alone cannot certify a directed receipt."""
    receipts = [e for e in evidence if e["kind"] == "payment"]
    expected = 2 if name == "catch" else 1
    if len(receipts) != expected or not evidence or evidence[-1] != receipts[-1]:
        raise ValueError("Incomplete payment evidence")
    for receipt in receipts:
        victims = [e for e in scope if e["kind"] == "payment" and e["target"] == receipt["target"]]
        if victims != [receipt]:
            raise ValueError("A disputed payment cannot certify the goal")
    if topic == "hit":
        second = receipts[0]["occurred"][0]
        closures = [e for e in scope if e["kind"] == "close" and e["occurred"][0] > second]
        if not closures or min(closures, key=lambda e: e["known"]) not in evidence:
            raise ValueError("Missing proof that the receipt second was closed")


def _check_windows(p, o, events):
    """Independently check the reference clock at each horizon, not just at +30."""
    item = p["item"]
    for window in o["windows"]:
        deadline = clock(item["second"] + window["span"])[1]
        goals = window["goals"]
        if goals.keys() != set(GOALS[item["topic"]]) or type(window["complete"]) is not bool:
            raise ValueError("Changed assessment scope")
        scope = [e for e in events.values() if same_subject(p, e) and e["known"][1] <= deadline]
        last = [e for e in scope if e["occurred"][1] == deadline]
        sealed = any(e["kind"] == "close" for e in last)
        if window["complete"] != (sealed and not any(e["kind"] == "gap" for e in scope)):
            raise ValueError("Changed window completeness")
        if not primary_supported(p, window, events):
            raise ValueError("Primary verdict contradicts its confirmed evidence")
        for name, answer in goals.items():
            status, refs = answer["status"], answer["refs"]
            if (
                status not in _STATUSES
                or type(refs) is not list
                or len(refs) != len(set(refs))
                or (status in _KNOWN and not refs)
                or any(k not in events or events[k]["known"][1] > deadline for k in refs)
                or not _bound_answer(p, name, status, [events[k] for k in refs])
            ):
                raise ValueError("Unsupported or prematurely confirmed result")
            if name == "alive" and status in _KNOWN:
                seal = next((e for e in last if e["kind"] == "close"), None)
                if not survival(p["state"], answer, scope, seal if window["complete"] else None):
                    raise ValueError("Survival requires a matching death or a closed window")
            if status == "yes" and name in ("credit", "catch"):
                _check_payments(item["topic"], name, [events[k] for k in refs], scope)
        receipts = {e["id"]: e["value"] for e in scope if e["kind"] == "payment" and e["value"]}
        cash = sum(receipts.values()) if receipts or window["complete"] else None
        if sorted(window["receipts"]) != sorted(receipts) or window["cash"] != cash:
            raise ValueError("Incorrect amount or receipt boundary")
        base = p["state"]["hits"]
        hits = [e["value"] for e in last if e["kind"] == "hits" and e["value"] is not None]
        delta = hits[0] - base if len(hits) == 1 and base is not None and hits[0] >= base else None
        if delta != window["hit_delta"]:
            raise ValueError("A mid-window increase cannot establish a final delta")


def _outcomes(statuses):
    counts = Counter(statuses)
    n = counts.total()
    return dict(
        scheduled=n,
        outcomes={k: counts[k] for k in _STATUSES},
        assessable=ratio(counts["yes"] + counts["no"], n),
    )


def _claims(evidence):
    cross = Counter()
    for p, _, o in evidence:
        trial = p["forecast"]
        if (
            (trial["goal"], trial["span"]) != PRIMARY[p["item"]["topic"]]
            or trial["prediction"] not in (*_KNOWN, "unknown")
            or p["state"]["status"] != "alive"
            and trial["prediction"] != "unknown"
        ):
            raise ValueError("Changed primary hypothesis")
        cross[trial["prediction"], primary(p, o)[1]["status"]] += 1

    results = _outcomes(actual for _, actual in cross.elements())
    n = len(evidence)
    evaluable = sum(cross[a, b] for a in _KNOWN for b in _KNOWN)
    correct = sum(cross[k, k] for k in _KNOWN)
    forecasts = {a: sum(cross[a, b] for b in _STATUSES) for a in (*_KNOWN, "unknown")}
    return dict(
        **results,
        forecasts=forecasts,
        answered=ratio(n - forecasts["unknown"], n),
        evaluable=ratio(evaluable, n),
        accuracy=ratio(correct, evaluable),
        false_yes=cross["yes", "no"],
        false_no=cross["no", "yes"],
        abstained_when_assessable=sum(cross["unknown", k] for k in _KNOWN),
        unresolved_predictions=n - forecasts["unknown"] - evaluable,
        always_yes=ratio(results["outcomes"]["yes"], results["assessable"]["n"]),
        always_yes_paired=ratio(sum(cross[k, "yes"] for k in _KNOWN), evaluable),
    )


def _exceptions(evidence):
    """One entry for every start omitted from the accuracy numerator."""
    for p, _, o in sorted(evidence, key=lambda triple: triple[0]["number"]):
        item = p["item"]
        observer = p["state"]["status"]
        forecast = p["forecast"]
        guess = forecast["prediction"]
        actual = primary(p, o)[1]
        status = actual["status"]
        if observer != "alive":
            reason = observer
        elif status not in _KNOWN:
            reason = status
        elif guess == "unknown":
            reason = "abstained"
        elif status != guess:
            reason = "false_" + guess
        else:
            continue
        yield dict(
            **{k: item[k] for k in ("number", "selection_id", "match_id", "second", "topic")},
            **{k: forecast[k] for k in ("goal", "span", "prediction")},
            observer_status=observer,
            status=status,
            refs=list(actual["refs"]),
            reason=reason,
        )


def compare_guesses(evidence, forecasts):
    """Decompose gains on common starts separately from gains in coverage."""
    alternative = []
    pairs = Counter()
    for p, a, o in evidence:
        f = forecasts[p["selection_id"]]
        hypothesis = {k: f[k] for k in ("goal", "span", "prediction")}
        alternative.append(({**p, "forecast": hypothesis}, a, o))
        outcome = primary(p, o)[1]["status"]
        if outcome not in _KNOWN:
            continue
        old, new = p["forecast"]["prediction"], f["prediction"]
        if old in _KNOWN and new in _KNOWN:
            pairs["both_answered"] += 1
            pairs["yes_outcomes"] += outcome == "yes"
            if old == new:
                pairs["both_right" if old == outcome else "both_wrong"] += 1
            else:
                pairs["original_only" if old == outcome else "timing_only"] += 1
        else:
            pairs["only_original_answered"] += old in _KNOWN
            pairs["only_timing_answered"] += new in _KNOWN
            pairs["neither_answered"] += old == new == "unknown"

    common = pairs["both_answered"]
    return dict(
        original=_claims(evidence),
        timing=_claims(alternative),
        common=dict(
            evaluable=ratio(common, len(evidence)),
            original=ratio(pairs["both_right"] + pairs["original_only"], common),
            timing=ratio(pairs["both_right"] + pairs["timing_only"], common),
            always_yes=ratio(pairs["yes_outcomes"], common),
            both_right=pairs["both_right"],
            both_wrong=pairs["both_wrong"],
            original_only=pairs["original_only"],
            timing_only=pairs["timing_only"],
        ),
        outside_common=dict(
            original_only=pairs["only_original_answered"],
            timing_only=pairs["only_timing_answered"],
            neither=pairs["neither_answered"],
        ),
    )


def blind_metrics(points, evidence):
    """Match every precommitted observation, even abstentions and empty clips."""
    frozen = {p["selection_id"]: protocol_digest(p) for p in points}
    pending = frozen.copy()
    groups = defaultdict(list)
    statuses = Counter()
    for triple in evidence:
        p = triple[0]
        if pending.pop(p["selection_id"], None) != protocol_digest(p):
            raise ValueError("Changed or repeated frozen observation")
        groups[p["item"]["topic"]].append(triple)
        statuses[p["state"]["status"]] += 1
    if pending or len(frozen) != len(points):
        raise ValueError("Missing or repeated scheduled observation")
    layers, overlap = bind(evidence)
    delayed = {str(span): 0 for span in SPANS}
    for p, _, o, events in layers:
        _check_windows(p, o, events)
        for span in SPANS:
            end = clock(p["item"]["second"] + span)[1]
            delayed[str(span)] += sum(
                e["occurred"][1] <= end < e["known"][1] and same_subject(p, e) for e in o["events"]
            )
    overlap["pending_in_result_windows"] = delayed
    per_goal = {}
    for topic, subset in groups.items():
        per_goal[topic] = {}
        for i, span in enumerate(SPANS):
            windows = [o["windows"][i] for _, _, o in subset]
            per_goal[topic][str(span)] = dict(
                complete=ratio(sum(w["complete"] for w in windows), len(windows)),
                goals={
                    goal: _outcomes(w["goals"][goal]["status"] for w in windows)
                    for goal in GOALS[topic]
                },
            )
    primary_claims = _claims(evidence)
    exceptions = list(_exceptions(evidence))
    return dict(
        scheduled=len(points),
        matches=len({p["item"]["match_id"] for p in points}),
        statuses=dict(statuses),
        primary=primary_claims,
        exceptions=exceptions,
        exception_counts=dict(Counter(row["reason"] for row in exceptions)),
        by_topic={k: _claims(rows) for k, rows in groups.items()},
        by_goal=per_goal,
        overlap=overlap,
    )


@dataclass(frozen=True)
class _Example:
    name: tuple

    @property
    def aim(self):
        return self.name[1]

    def accepts(self, card):
        return self.name[2:] == (card.topic, card.role) and abs(card.second - self.aim) <= 1


@dataclass(frozen=True)
class _Card:
    second: int
    topic: str
    role: str


def _card(row):
    return _Card(row["second"], row["topic"], row["role"])


def _uniform(candidates, count):
    """Equal exposure. Take chronological quantile midpoints, skipping empty time."""
    ordered = sorted(candidates, key=lambda r: r["second"])
    return [ordered[(2 * i + 1) * len(ordered) // (2 * count)] for i in range(count)]


def _coverage(examples, choices, role):
    refs = {i for i, ref in enumerate(examples) if ref.name[3] == role}
    return ratio(len(refs.intersection(choices.values())), len(refs))


def _score_picks(picks, examples, availability):
    cards = [_card(row) for row in picks]
    choices = assignment(cards, examples)
    matched = set(choices.values())
    repeated = sum(
        i not in choices and any(examples[j].accepts(card) for j in matched)
        for i, card in enumerate(cards)
    )
    n = len(cards)
    errors = [abs(cards[i].second - examples[j].aim) for i, j in choices.items()]
    return dict(
        shown=n,
        selected=[
            dict(
                **{k: row[k] for k in CLIP_KEYS},
                reference=list(examples[choices[i]].name) if i in choices else None,
            )
            for i, row in enumerate(picks)
        ],
        precision=ratio(len(matched), n),
        recall=ratio(len(matched), len(examples)),
        risk_recall=_coverage(examples, choices, "risk"),
        positive_recall=_coverage(examples, choices, "positive"),
        false_positives=[c.second for i, c in enumerate(cards) if i not in choices],
        misses=[list(r.name) for i, r in enumerate(examples) if i not in matched],
        mean_abs_seconds=ratio(sum(errors), len(errors)),
        duplicate_direct=ratio(n - len({p["direct"] for p in picks}), n),
        duplicate_references=ratio(repeated, n),
        evidenced=ratio(sum(availability[p["ordinal"]][0] for p in picks), n),
        primary_window_complete=ratio(sum(availability[p["ordinal"]][1] for p in picks), n),
    )


def _trail(ref, trace, assigned):
    raw = [row for row in trace if ref.accepts(_card(row))]
    eligible = [r for r in raw if r["eligible"]]
    reps = [r for r in eligible if r["ordinal"] == r["representative"]]
    ranks = [r["rank"] for r in reps if r["ordinal"] == r["retained"]]
    hits = [len(raw), len(eligible), len(reps), len(ranks), int(ref.name in assigned)]
    reasons = ("no_trigger", "not_eligible", "represented", "deduplicated", "limit")
    reason = next((r for r, n in zip(reasons, hits, strict=True) if not n), "shown")
    if reason == "limit" and min(ranks) <= LIMIT:
        reason = "assigned_elsewhere"
    return dict(example=list(ref.name), stage_hits=hits, ranks=ranks, reason=reason)


def _availability(evidence, winners):
    by_id = {p["selection_id"]: (p, a, o) for p, a, o in evidence}
    available = {}
    for row in winners:
        if row["selection_id"] not in by_id:
            raise ValueError("Unknown decision in the display")
        p, a, o = by_id[row["selection_id"]]
        item = p["item"]
        command = next((e for e in a["events"] if e["id"] == row["command"]), None)
        direct = next((e for e in o["events"] if e["id"] == row["direct"]), None)
        goal, horizon = PRIMARY[item["topic"]]
        window, verdict = primary(p, o)
        if row["kind"] == goal:
            role = {"yes": "positive", "no": "risk"}.get(verdict["status"])
            linked = row["role"] == role and verdict["refs"][-1:] == [row["direct"]]
        else:
            linked = (
                row["role"] == "risk"
                and row["kind"] in ("death", "buyback", "ally_left", "cancel")
                and direct
                and direct["kind"] == row["kind"]
            )
        if not linked or row["topic"] != item["topic"] or row["second"] != item["second"]:
            raise ValueError("Displayed claim differs from the witness")
        span = horizon if row["kind"] == goal else 30
        supported = bool(
            command
            and direct
            and same_subject(p, command)
            and same_subject(p, direct)
            and command["occurred"] <= direct["occurred"]
            and direct["known"][1] <= clock(item["second"] + span)[1]
        )
        available[row["ordinal"]] = supported, window["complete"]
    return available


def score(evidence, ranking, examples, *, alternative=None):
    """Only this evaluation step accepts an externally locked reference subset."""
    matches = {p["item"]["match_id"] for p, _, _ in evidence}
    if len(matches) != 1 or ranking["counts"]["scheduled"] != len(evidence):
        raise ValueError("Wrong match or changed scoring denominator")
    match = matches.pop()
    refs = [_Example(tuple(row)) for row in examples]
    if len(set(refs)) != len(refs) or any(
        len(r.name) != 4
        or r.name[0] != match
        or type(r.aim) is not int
        or r.name[2] not in GOALS
        or r.name[3] not in _ROLES
        for r in refs
    ):
        raise ValueError("Unregistered or repeated engineering example")
    refs.sort(key=lambda r: r.name)
    trace = ranking["trace"]
    candidates = [r for r in trace if r["ordinal"] == r["retained"]]
    shown = [{k: r[k] for k in CLIP_KEYS} for r in candidates[:LIMIT]]
    if (
        ranking["clips"] != shown
        or ranking["counts"] != count_trace(len(evidence), trace)
        or any(r["ordinal"] != i for i, r in enumerate(trace, 1))
        or len(shown) != ranking["counts"]["shown"]
        or [r["rank"] for r in candidates] != list(range(1, len(candidates) + 1))
    ):
        raise ValueError("Displayed shortlist differs from the selection ledger")
    availability = _availability(evidence, candidates)
    methods = {"ranked": {}, "uniform": {}}
    if alternative is not None:
        if protocol_digest(alternative) != protocol_digest(spread(ranking)):
            raise ValueError("Alternate order differs from the frozen selection")
        alternate = [candidates[c["prior"] - 1] for c in alternative["selected"]]
        methods["spread"] = {}
    for size in (3, LIMIT):
        choices = candidates[:size]
        cutoff = "top" + str(size)
        methods["ranked"][cutoff] = _score_picks(choices, refs, availability)
        methods["uniform"][cutoff] = _score_picks(
            _uniform(candidates, len(choices)), refs, availability
        )
        if alternative is not None:
            methods["spread"][cutoff] = _score_picks(alternate[:size], refs, availability)
    assigned = {
        tuple(row["reference"]) for row in methods["ranked"]["top5"]["selected"] if row["reference"]
    }
    return dict(
        match_id=match,
        counts=ranking["counts"],
        reference_count=len(refs),
        references=[_trail(ref, trace, assigned) for ref in refs],
        methods=methods,
    )


def _pool(rows):
    result = dict(
        shown=sum(r["shown"] for r in rows),
        false_positives=sum(len(r["false_positives"]) for r in rows),
        misses=sum(len(r["misses"]) for r in rows),
    )
    for key in (
        "precision",
        "recall",
        "risk_recall",
        "positive_recall",
        "mean_abs_seconds",
        "duplicate_direct",
        "duplicate_references",
        "evidenced",
        "primary_window_complete",
    ):
        result[key] = ratio(sum(r[key]["n"] for r in rows), sum(r[key]["d"] for r in rows))
    return result


def total_scores(rows):
    """Pool actual slots and references. An empty match adds no precision trials."""
    if len({r["match_id"] for r in rows}) != len(rows):
        raise ValueError("Repeated scoring match")
    methods = ("ranked", "uniform")
    if rows and "spread" in rows[0]["methods"]:
        methods = (*methods, "spread")
    counts, reasons = Counter(), Counter()
    for row in rows:
        if row["methods"].keys() != set(methods):
            raise ValueError("Mixed scoring protocols")
        counts.update({k: v for k, v in row["counts"].items() if k != "reasons"})
        reasons.update(row["counts"]["reasons"])
    return dict(
        matches=len(rows),
        empty_matches=sorted(r["match_id"] for r in rows if not r["counts"]["shown"]),
        counts=dict(**counts, reasons=dict(reasons)),
        reference_count=sum(r["reference_count"] for r in rows),
        reference_disposition=dict(Counter(r["reason"] for row in rows for r in row["references"])),
        methods={
            method: {
                size: _pool([r["methods"][method][size] for r in rows]) for size in ("top3", "top5")
            }
            for method in methods
        },
    )
