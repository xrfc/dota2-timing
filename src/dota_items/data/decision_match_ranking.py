"""Retrospective selection for one invented journey. No forecasts or reference answers."""

from collections import Counter, defaultdict

from dota_items.contracts.decision_match import (
    ACTION_SECONDS,
    COMMANDS,
    PRIMARY,
    SCHEMA,
    SPANS,
    Start,
    clock,
    permits,
    player,
)
from dota_items.contracts.review_study_versions import protocol_digest

from .decision_match_continuity import cumulative_hits
from .decision_match_proof import active_channel, supported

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


def spread(ranking):
    """Make a second study list from the *same* pre-cap candidates.

    Only clip keys survive. No score, target checklist, cash, or forecasts.
    Retain the original tie order and account for every candidate, even at cap.
    """
    trace = ranking["trace"]
    if ranking["counts"] != count_trace(ranking["counts"]["scheduled"], trace):
        raise ValueError("Changed practice candidate counts")
    pool = []
    for i, row in enumerate(trace, 1):
        if row["ordinal"] != i or (i > 1 and _order(trace[i - 2]) > _order(row)):
            raise ValueError("Changed practice candidate order")
        if row["ordinal"] != row["retained"]:
            continue
        if (
            row["eligible"] is not True
            or row["representative"] != row["ordinal"]
            or row["rank"] != len(pool) + 1
            or row["reason"] != ("shown" if len(pool) < LIMIT else "limit")
            or not all(row[key] for key in ("command", "direct", "selection_id"))
            or row["role"] not in ("risk", "positive")
            or row["topic"] not in PRIMARY
        ):
            raise ValueError("Invalid retained practice candidate")
        pool.append({k: row[k] for k in CLIP_KEYS})
    if ranking["clips"] != pool[:LIMIT] or any(
        len({c[key] for c in pool}) != len(pool) for key in ("command", "direct", "selection_id")
    ):
        raise ValueError("Mismatched or repeated practice candidate")
    return arrange(pool)


def arrange(candidates):
    """Stable alternate order. Prefer distinct questions, then temporal separation."""
    remaining = list(enumerate(candidates, 1))
    selected = []
    topics = set()
    while remaining and len(selected) < LIMIT:
        slot = len(selected) + 1
        role = None
        if slot == 2:
            role = "risk"
        if slot == 3 and all(c["role"] != "positive" for c in selected):
            role = "positive"
        eligible = [pair for pair in remaining if pair[1]["role"] == role]
        if not eligible:
            role, eligible = None, remaining

        def separation(row):
            return min((abs(row["second"] - c["second"]) for c in selected), default=0)

        old, chosen = max(
            eligible,
            key=lambda pair: (pair[1]["topic"] not in topics, separation(pair[1]), -pair[0]),
        )
        remaining.remove((old, chosen))
        selected.append(
            dict(
                **chosen,
                prior=old,
                rank=slot,
                rule="first" if slot == 1 else role or "spread",
                fresh=chosen["topic"] not in topics,
                gap=separation(chosen) if selected else None,
            )
        )
        topics.add(chosen["topic"])
    omitted = [dict(**c, prior=i, rank=None, rule="limit") for i, c in remaining]
    return dict(selected=selected, omitted=omitted)
