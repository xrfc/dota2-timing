"""Decision-match post-game highlight ranking and offline scorecards."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import dist

from dota_items.contracts.decision_match import (
    ACTION_SECONDS,
    COMMANDS,
    GOALS,
    PRIMARY,
    SCHEMA,
    SPANS,
    Start,
    clock,
    permits,
    player,
)
from dota_items.contracts.review_study_versions import protocol_digest

from ..decision_metrics import assignment, ratio
from .proof import active_channel, supported, survival
from .state import cumulative_hits

# --- from decision_match_ranking.py ---

CLIP_KEYS = ("selection_id", "second", "topic", "role", "kind", "direct", "command")
LIMIT = 5


def _tick(moment):
    if (
        type(moment) is not list
        or len(moment) != 3
        or any(type(t) is not int for t in moment)
        or tuple(moment) != clock(moment[0], moment[1] - clock(moment[0])[1])
    ):
        raise ValueError("Uncalibrated practice clock")
    return moment[1]


def bound_events(p, a, o):
    """Require each projection to bind one observer, decision and reveal boundary."""
    item = p["item"]
    start = Start(player(item["match_id"]), item["index"], item["second"])
    now = clock(start.second)[1]
    if (
        type(item["number"]) is not int
        or item != start.item(item["number"])
        or p["state"]["source"] != start.player.source_identity
        or _tick(p["state"]["clock"]) != now
        or p["case_id"] != protocol_digest([SCHEMA, item, p["state"]])
        or tuple(w["span"] for w in o["windows"]) != SPANS
    ):
        raise ValueError("Mismatched practice observation or windows")
    for stage, row in zip(("observation", "action", "outcome"), (p, a, o), strict=True):
        if not (
            row["schema"] == SCHEMA
            and row["stage"] == stage
            and row["selection_id"] == item["selection_id"]
            and row["number"] == item["number"]
            and row["case_id"] == p["case_id"]
        ):
            raise ValueError("Mismatched practice layer")
    result = {}
    for layer, span in ((a, ACTION_SECONDS), (o, SPANS[-1])):
        end = clock(start.second + span)[1]
        for e in layer["events"]:
            if not permits(e["index"], e["kind"], commands=layer is a):
                raise ValueError("Event kind not permitted in this chapter or layer")
            key = e["id"]
            owner = f"{item['match_id']}.{item['player_slot']}.{e['index']}.{e['life']}."
            if not (
                type(key) is str
                and key[:-4] == owner
                and key[-4:].isascii()
                and key[-4:].isdigit()
                and key not in result
                and e["actor"] == [100, 7]
                and type(e["index"]) is int
                and type(e["life"]) is int
                and now < _tick(e["occurred"]) <= _tick(e["received"]) <= _tick(e["known"]) <= end
            ):
                raise ValueError("Repeated or out-of-window practice evidence")
            result[key] = e
    return result


def same_subject(p, e):
    return (
        e["index"] == p["item"]["index"]
        and e["life"] == p["state"]["life"]
        and e["actor"] == p["state"]["actor"]
    )


def primary(p, o):
    goal, span = PRIMARY[p["item"]["topic"]]
    window = next(w for w in o["windows"] if w["span"] == span)
    return window, window["goals"][goal]


def primary_supported(p, window, events):
    """Recheck the outcome using the whole known prefix, not only the cited IDs."""
    goal, _ = PRIMARY[p["item"]["topic"]]
    verdict = window["goals"][goal]
    if verdict["status"] in ("unknown", "conflict"):
        return True
    deadline = clock(p["item"]["second"] + window["span"])[1]
    scope = [e for e in events.values() if same_subject(p, e) and e["known"][1] <= deadline]
    return supported(p["state"], goal, window, scope, deadline)


def bind(evidence):
    """Reconstruct each local slice from the union of all observed slices."""
    evidence = tuple(evidence)
    timeline = defaultdict(dict)
    projected = Counter()
    starts = set()
    layers = []
    for p, a, o in evidence:
        events = bound_events(p, a, o)
        if p["selection_id"] in starts:
            raise ValueError("Repeated practice observation")
        starts.add(p["selection_id"])
        layers.append((p, a, o, events))
        rows = timeline[p["item"]["match_id"]]
        for k, e in events.items():
            if rows.setdefault(k, e) != e:
                raise ValueError("Shared source event changed in another window")
    # The union can expose inconsistent views. It cannot prove that an event
    # absent from every view exists in the first place.
    for p, a, o in evidence:
        item = p["item"]
        rows = timeline[item["match_id"]]
        now = clock(item["second"])[1]
        for layer, duration in ((a, ACTION_SECONDS), (o, SPANS[-1])):
            end = clock(item["second"] + duration)[1]
            possible = {
                k: e["known"][1]
                for k, e in rows.items()
                if (e["kind"] in COMMANDS) == (layer is a) and now < e["occurred"][1] <= end
            }
            required = {k for k, confirmed in possible.items() if confirmed <= end}
            if required != {e["id"] for e in layer["events"]}:
                raise ValueError("Inconsistent views of an overlapping window")
            projected[layer["stage"]] += len(required)
            projected["withheld"] += len(possible) - len(required)
    cumulative_hits(evidence)
    kinds = Counter(e["kind"] for rows in timeline.values() for e in rows.values())
    commands = sum(kinds[k] for k in COMMANDS)
    results = kinds.total() - commands
    return layers, dict(
        projected_records=projected["action"] + projected["outcome"],
        distinct_records=kinds.total(),
        distinct_commands=commands,
        distinct_results=results,
        distinct_seals=kinds["close"],
        distinct_gaps=kinds["gap"],
        distinct_observations=results - kinds["close"] - kinds["gap"],
        withheld_until_confirmed=projected["withheld"],
    )


def _risks(topic, state, facts):
    def at_support(e):
        return (
            topic == "support"
            and e["site"] == "support"
            and e["target"] == state["target"] is not None
            and e["batch"] == state["batch"] is not None
        )

    first = min(
        (e["occurred"] for e in facts if e["kind"] == "arrive" and at_support(e)),
        default=None,
    )
    for e in facts:
        kind = e["kind"]
        if (
            kind == "death"
            or kind == "cancel"
            and at_support(e)
            or kind == "buyback"
            and topic == "siege"
            and e["target"] == [210, 5]
            or kind == "ally_left"
            and topic in ("opening", "support")
            and e["target"] == [200, 3]
            and (first is None or e["occurred"] < first)
        ):
            yield e


def _cues(p, o, facts):
    item, state = p["item"], p["state"]
    goal, span = PRIMARY[item["topic"]]
    _, verdict = primary(p, o)
    if verdict["status"] in ("yes", "no"):
        role = "positive" if verdict["status"] == "yes" else "risk"
        yield goal, role, verdict["refs"], span
    for e in _risks(item["topic"], state, facts):
        yield e["kind"], "risk", [e["id"]], SPANS[-1]
    for e in o["events"]:
        if e["kind"] == "gap" and e["index"] == item["index"] and e["life"] == state["life"]:
            # Include the source's observation failure even if no actor was located.
            yield "gap", "unknown", [e["id"]], SPANS[-1]


_ORDER_SITES = {
    "opening": {"move": ("front", "tower")},
    "hit": {"cast": ("lane",), "attack": ("front", "lane")},
    "wave": {"hold": ("lane",), "withdraw": ("lane",), "move": ("camp", "retreat")},
    "exit": {"move": ("camp", "base", "other", "lane"), "attack": ("camp", "lane")},
    "support": {"walk": ("support",), "teleport": ("support",)},
    "siege": {"guard": ("home",), "push": ("high",), "withdraw": ("retreat",)},
}


def _related(p, e):
    """Only an order for this question can group its adjacent views."""
    state, topic = p["state"], p["item"]["topic"]
    kind, site = e["kind"], e["site"]
    if site not in _ORDER_SITES[topic].get(kind, ()):
        return False
    camp = topic == "exit" and site == "camp"
    if e["batch"] != (9 if camp else state["batch"]):
        return False
    # Targeted attacks can follow a unit away from the marked point.
    if kind == "attack":
        return e["target"] is not None and (camp or e["target"] == state["target"])
    if e["xy"] != state["sites"][site]:
        return False
    if kind == "cast":
        return e["target"] == [200, 3]
    if kind in ("push", "walk", "teleport"):
        return e["target"] == state["target"] is not None
    return e["target"] is None


def _action_chain(state, orders, facts, kind, refs):
    """The first order groups a decision. Its actual follow-up needs its own evidence."""
    direct = refs[-1]

    def focused(e):
        return e["target"] == state["target"] and e["batch"] == state["batch"]

    def support(e):
        return focused(e) and e["site"] == "support" and e["xy"] == state["sites"]["support"]

    def channel_before(last):
        return any(
            e["kind"] == "channel"
            and support(e)
            and e["occurred"] < last
            and any(r["kind"] == "teleport" and r["occurred"] < e["occurred"] for r in orders)
            for e in facts
        )

    if kind == "cancel":
        local = [e for e in (*orders, *facts) if support(e)]
        return support(direct) and any(
            e["kind"] == "channel" and active_channel(state, local, e, direct) for e in local
        )
    if direct["kind"] == "payment":
        for row in refs:
            if (
                row["kind"] == "payment"
                and sum(e["kind"] == "payment" and e["target"] == row["target"] for e in facts) != 1
            ):
                return False
    if kind == "credit":
        # A negative may cite the impact, lethal packet and seal, so find
        # the matching release in the confirmed prefix even if not cited.
        hits = [e for e in refs if e["kind"] == "impact" and focused(e)]
        deaths = [e for e in refs if e["kind"] == "lethal" and focused(e)]
        if len(hits) != 1 or len(deaths) != 1:
            return False
        hit, death = hits[0], deaths[0]
        if hit["value"] != death["value"] or hit["occurred"] > death["occurred"]:
            return False
        if direct["kind"] == "payment" and not (
            focused(direct)
            and direct["value"]
            and any(
                e["kind"] == "close"
                and e["batch"] == state["batch"]
                and e["occurred"][0] > direct["occurred"][0]
                for e in refs
            )
            and death["occurred"] <= direct["occurred"]
            and hit["occurred"][0] == death["occurred"][0] == direct["occurred"][0]
        ):
            return False
        return any(
            focused(shot)
            and shot["kind"] == "launch"
            and shot["value"] == hit["value"]
            and shot["occurred"] < hit["occurred"]
            and any(r["kind"] == "attack" and r["occurred"] <= shot["occurred"] for r in orders)
            for shot in facts
        )
    if direct["kind"] == "close":
        # A different recorded choice (e.g. defending at home) can accompany
        # a closed negative. It need not imitate the unchosen positive route.
        return True
    if kind == "participate":
        if not (
            focused(direct)
            and direct["site"] == "support"
            and direct["value"]
            and any(
                e["kind"] == "close"
                and e["batch"] == state["batch"]
                and e["occurred"] >= direct["occurred"]
                for e in refs
            )
        ):
            return False
        return any(
            e["kind"] == "arrive"
            and support(e)
            and e["occurred"] <= direct["occurred"]
            and (
                channel_before(e["occurred"])
                or any(r["kind"] == "walk" and r["occurred"] < e["occurred"] for r in orders)
            )
            for e in refs
        )
    if kind == "catch":
        return any(
            r["kind"] == "attack"
            and r["site"] == "camp"
            and r in refs
            and any(
                e["kind"] == "payment"
                and e["site"] == "camp"
                and e["batch"] == r["batch"]
                and e["target"] == r["target"]
                and r["occurred"] < e["occurred"] < direct["occurred"]
                for e in refs
            )
            for r in orders
        )
    if kind == "escape":
        return any(
            r["kind"] == "withdraw" and r in refs and r["occurred"] < direct["occurred"]
            for r in orders
        )
    return True


def _exclusion(p, o, orders, facts, events, kind, refs, end):
    if kind == "gap":
        return "observation_gap"
    if p["state"]["status"] != "alive" or not orders:
        return "no_command"
    if not refs or refs[-1] not in facts:
        return "no_direct_result"
    if any(
        key not in events or not same_subject(p, events[key]) or events[key]["known"][1] > end
        for key in refs
    ):
        return "unbound_evidence"
    goal, _ = PRIMARY[p["item"]["topic"]]
    first, last = orders[0]["occurred"], facts[refs[-1]]["occurred"]
    if last < first or kind != goal and last == first:
        return "before_command"
    if kind == goal and not primary_supported(p, primary(p, o)[0], events):
        return "wrong_witness"
    if any(
        e["kind"] in ("death", "gap", "spawn")
        and e["id"] != refs[-1]
        and first <= e["occurred"] <= last
        for e in facts.values()
    ):
        return "interrupted"
    known = [e for e in facts.values() if e["known"][1] <= end]
    if not _action_chain(p["state"], orders, known, kind, [events[key] for key in refs]):
        return "unbound_evidence"
    return None


def _raw(evidence):
    layers, _ = bind(evidence)
    if len({p["item"]["match_id"] for p, _, _, _ in layers}) > 1:
        raise ValueError("A ranking requires distinct starts from one match")
    for p, a, o, events in layers:
        item = p["item"]
        related = sorted(
            (e for e in a["events"] if same_subject(p, e) and _related(p, e)),
            key=lambda e: (e["occurred"], e["id"]),
        )
        facts = {e["id"]: e for e in o["events"] if same_subject(p, e)}
        for kind, role, refs, span in _cues(p, o, facts.values()):
            end = clock(item["second"] + span)[1]
            orders = [e for e in related if e["known"][1] <= end]
            reason = _exclusion(p, o, orders, facts, events, kind, refs, end)
            yield dict(
                selection_id=p["selection_id"],
                second=item["second"],
                topic=item["topic"],
                role=role,
                kind=kind,
                direct=refs[-1] if refs else None,
                command=orders[0]["id"] if orders else None,
                eligible=reason is None,
                reason=reason,
                representative=None,
                retained=None,
                rank=None,
            )


def _order(row):
    return row["role"] != "risk", row["second"], row["kind"], row["direct"] or ""


def count_trace(scheduled, trace):
    triggered = len({r["selection_id"] for r in trace})
    return dict(
        scheduled=scheduled,
        trigger_seconds=triggered,
        no_trigger=scheduled - triggered,
        raw=len(trace),
        eligible=sum(r["eligible"] for r in trace),
        representatives=sum(r["ordinal"] == r["representative"] for r in trace),
        candidates=sum(r["ordinal"] == r["retained"] for r in trace),
        shown=sum(r["reason"] == "shown" for r in trace),
        direct_events=len({r["direct"] for r in trace if r["direct"]}),
        reasons=dict(Counter(r["reason"] for r in trace)),
    )


def rank(evidence):
    """Track the first exit and surviving representative of every raw cue.

    Source IDs are shared across neighboring windows and bound to the match,
    observer, chapter and life. Ranks start at one, including after the cap.
    """
    trace = sorted(_raw(evidence), key=_order)
    commands, results, decisions = {}, {}, {}
    clips = []
    for ordinal, row in enumerate(trace, 1):
        row["ordinal"] = ordinal
        if not row["eligible"]:
            continue
        rep = commands.setdefault(row["command"], row)
        row["representative"] = rep["ordinal"]
        if row is not rep:
            row.update(reason="represented", retained=rep["retained"], rank=rep["rank"])
            continue
        direct, selection = row["direct"], row["selection_id"]
        prior = results.get(direct) or decisions.get(selection)
        if prior:
            reason = "same_result" if direct in results else "same_decision"
            row.update(reason=reason, retained=prior["ordinal"], rank=prior["rank"])
            continue
        decisions[selection] = results[direct] = row
        show = len(decisions) <= LIMIT
        row.update(retained=ordinal, rank=len(decisions), reason="shown" if show else "limit")
        if show:
            clips.append({k: row[k] for k in CLIP_KEYS})
    return dict(clips=clips, trace=trace, counts=count_trace(len(evidence), trace))


# --- from decision_match_scores.py ---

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


def score(evidence, ranking, examples):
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
    for size in (3, LIMIT):
        choices = candidates[:size]
        cutoff = "top" + str(size)
        methods["ranked"][cutoff] = _score_picks(choices, refs, availability)
        methods["uniform"][cutoff] = _score_picks(
            _uniform(candidates, len(choices)), refs, availability
        )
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
    counts, reasons = Counter(), Counter()
    for row in rows:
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
            for method in ("ranked", "uniform")
        },
    )
