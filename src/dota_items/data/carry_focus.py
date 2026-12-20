"""One to three reviewable decisions for one observer. No monetary scoring or imputation."""

from collections import Counter
from dataclasses import asdict, dataclass

from dota_items.sources.carry_response_replay import START, STOP

from .carry_focus_audit import audit
from .carry_focus_choices import Fork, crossroads, ordinary, returning, tier
from .carry_focus_trail import follow, receipts
from .carry_macro import PERIOD

MAX_PICKS = 3


@dataclass(frozen=True, slots=True)
class _Choice:
    fork: Fork
    actual: dict
    ties: frozenset
    recovery: dict | None

    @property
    def confirmed(self):
        return bool(self.recovery and self.recovery["assessment"]["review_from"] == self.fork.at)

    def key(self):
        q = self.fork
        # A confirmed review tail can promote this question but its length cannot.
        level = min(tier(q.cue), 1) if self.confirmed else tier(q.cue)
        return level, not self.confirmed, q.at, q.stage, q.origin

    def distinct(self, other):
        separated = self.actual["last"] < other.fork.at or other.actual["last"] < self.fork.at
        return separated and self.ties.isdisjoint(other.ties)


def _bindings(f, rows, contacts, actual):
    """A contact refresh, a post-fight prompt and its receipt are not three decisions."""
    ties = set()
    if f.stage in ("exit", "support"):
        ties.add(("signal", f.origin))
    if f.stage in ("relay", "defense"):
        ties.add(("wave", f.origin))
        # The original assignment may still appear next to the new defence.
        for p in rows[f.at - START]["pauses"]:
            if p["stage"] in ("relay", "defense"):
                ties.add(("wave", p["origin"]))
    if f.stage == "recovery":
        ties.add(("fight", contacts[f.origin]["bout"]))
    if f.stage == "route":
        ties.add(("route", f.origin))
        if c := contacts.get(f.prompt["since"]):
            ties.add(("fight", c["bout"]))
    case = None
    for t in range(f.at, actual["last"] + 1):
        if entry := contacts.get(t):
            ties.add(("fight", entry["bout"]))
            case = entry
    if f.stage == "recovery":
        case = contacts[f.origin]
    elif f.stage == "route":
        case = contacts.get(f.prompt["since"])
    elif f.stage == "exit" and case is None and actual["resume"] is not None:
        # Exit decisions can start *after* the hit that opened recovery.
        # Require membership in that contact's uninterrupted trace, not just proximity.
        case = next(
            (
                c
                for c in contacts.values()
                if c["at"] < f.at
                and c["actual"]["stop"] == "hit"
                and c["actual"]["hit"] == actual["resume"]
            ),
            None,
        )
        if case:
            ties.add(("fight", case["bout"]))
    if case and (actual["resume"] is None or case["actual"]["hit"] != actual["resume"]):
        case = None
    return frozenset(ties), case


def _forks(rows, cases):
    for c in cases:
        if c["involvement"] != "acted" or c["actual"]["stop"] != "hit":
            continue
        for p in c["pauses"]:
            v = p["view"]
            if v["at"] >= c["actual"]["hit"]:
                break
            row = rows[v["at"] - START]
            if not any(d["stage"] == "defense" for d in row["pauses"]):
                if q := returning(c["at"], row["view"], v):
                    yield q
    for i, r in enumerate(rows):
        view = r["view"]
        if not view or r["cut"] or view["home"] or r["status"] != "located":
            continue
        ps = r["pauses"]
        defense = [p for p in ps if p["stage"] == "defense"]
        if defense:
            yield from ordinary(r["at"], view, defense)
            continue
        yield from ordinary(r["at"], view, ps)
        if not ps and i:
            if q := crossroads(r["at"], view, rows[i - 1]["view"]):
                yield q


def _rank(pool):
    """Greedy, deterministic coverage of different questions before repeating a theme."""
    chosen = []
    remaining = sorted(pool, key=lambda c: c.key())
    while remaining and len(chosen) < MAX_PICKS:
        themes = {c.fork.theme for c in chosen}
        pick = next((c for c in remaining if c.fork.theme not in themes), remaining[0])
        chosen.append(pick)
        remaining = [c for c in remaining if c.distinct(pick)]
    return chosen


def _revision(q, rows, last, case):
    if q.stage == "recovery":
        for p in case["pauses"]:
            t = p["view"]["at"]
            if q.at < t <= last and p["choice"]["call"] != q.call:
                return dict(at=t, stage=q.stage, prompt=p)
    else:
        for r in rows[q.at + 1 - START : last + 1 - START]:
            for p in r["pauses"]:
                if p.get("reason") == "pending":
                    continue
                if p["stage"] == q.stage and p["origin"] == q.origin and p["call"] != q.call:
                    return dict(at=r["at"], stage=q.stage, prompt=p)
    return None


def _recovery(q, c):
    if not c:
        return None
    a = c["assessment"]
    when = q.at if q.stage == "recovery" else (a["first"] or c["actual"]["hit"])
    impact = next(p for p in c["pauses"] if p["view"]["at"] == when)
    step = next(r for r in c["actual"]["trace"] if r["at"] == when)
    return dict(
        origin=c["at"],
        at=when,
        involvement=c["involvement"],
        call=impact["choice"]["call"],
        reason=impact["choice"]["reason"],
        assessment=a,
        entry=step["entry"],
        budget=c["actual"]["budget"],
    )


def lead_in(rows, at):
    """Last two different resource actions before t. Do not infer continuity from money."""
    prior = []
    for r in reversed(rows[max(0, at - START - PERIOD) : at - START]):
        if r["cut"] or r["death"] or not r["view"] or r["actions"].get("travel_cast"):
            break
        if r["work"] and (not prior or prior[-1]["work"] != r["work"]):
            prior.append(dict(at=r["at"], work=r["work"]))
            if len(prior) == 2:
                break
    return prior[::-1]


def _pick(candidate, timeline, limit, rank):
    q = candidate.fork
    action = candidate.actual
    rows = timeline["rows"]
    at = q.at
    note = _recovery(q, candidate.recovery)
    return dict(
        rank=rank,
        question=asdict(q),
        prior=lead_in(rows, at),
        actual=action,
        revision=_revision(q, rows, action["last"], candidate.recovery),
        recovery=note,
        money=receipts(timeline["ledger"], at, action, limit),
        trace=[
            dict(
                at=r["at"],
                activity=r["primary"],
                step=r["step"],
                work=r["work"],
                marks=r["marks"],
                actions=r["actions"],
                incoming=r["incoming"],
                outgoing=r["outgoing"],
            )
            for r in rows[at - START : action["last"] + 1 - START]
        ],
    )


def _sequence(timeline):
    """Retain every sample even where no decision or payment could be linked."""
    runs = []
    for row in timeline["rows"]:
        if not runs or row["cut"] or row["primary"] != runs[-1]["activity"]:
            runs.append(dict(start=row["at"], activity=row["primary"], cut=row["cut"]))
        runs[-1]["end"] = row["at"] + 1
    if sum(r["end"] - r["start"] for r in runs) != STOP - START:
        raise ValueError("Incomplete timeline")
    batches = [
        dict(at=b["at"], order=b["batch"], gold=b["gold"]) for b in timeline["ledger"]["batches"]
    ]
    return dict(runs=runs, batches=batches)


def _team(timeline, cases, checks):
    rows = timeline["rows"]
    contacts = {c["at"]: c for c in cases}
    pool = []
    missing = Counter()
    for q in _forks(rows, cases):
        src = contacts[q.origin] if q.stage == "recovery" else None
        action = follow(q, rows, src)
        if not action:
            missing[q.stage] += 1
            continue
        ties, case = _bindings(q, rows, contacts, action)
        pool.append(_Choice(q, action, ties, case))
    chosen = _rank(pool)
    ordered = sorted(enumerate(chosen, 1), key=lambda pair: pair[1].fork.at)
    limits = [c.fork.at for _, c in ordered[1:]] + ([STOP] if ordered else [])
    picks = [_pick(c, timeline, end, i) for (i, c), end in zip(ordered, limits, strict=True)]
    credited = [b["number"] for pick in picks for b in pick["money"]["batches"]]
    if credited != sorted(set(credited)):
        raise ValueError("A receipt entered more than one decision")
    separate = [p for p in pool if all(p.distinct(q) for q in chosen)]
    for c in checks:
        contact = ("fight", c["bout"])
        c["included"] = next((rank for rank, p in ordered if contact in p.ties), None)
        if c["included"]:
            c["disposition"] = "chosen"
        elif any(contact in p.ties for p in separate):
            c["disposition"] = "limit"
        elif any(contact in p.ties for p in pool):
            c["disposition"] = "overlap"
        elif c["involvement"] != "acted":
            c["disposition"] = "passive"
        elif c["hit"] is None:
            c["disposition"] = "open"
        else:
            c["disposition"] = "weak"
    counts = dict(
        eligible=len(pool),
        unobserved=dict(missing),
        overlap=len(pool) - len(chosen) - len(separate),
        overflow=len(separate),
        selected=len(picks),
        coverage=timeline["coverage"],
        contacts=len(checks),
        bouts=len({c["bout"] for c in checks}),
    )
    return dict(picks=picks, counts=counts, contacts=checks, sequence=_sequence(timeline))


def review(pace, recovery):
    """Derive each side in isolation. Never concatenate two perspectives or two games."""
    checks = audit(pace, recovery)
    teams = []
    for a, b, entries in zip(pace["teams"], recovery["teams"], checks, strict=True):
        t = a["timeline"]
        report = _team(t, b["cases"], entries) if t is not None else None
        teams.append(dict(role=a["role"], report=report))
    return dict(version=1, start=START, stop=STOP, teams=teams)
