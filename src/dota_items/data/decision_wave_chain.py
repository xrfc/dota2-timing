"""Reconstruct two consecutive lane waves at a confirmation cutoff.

Start with the same validated public events as the existing five questions.
A receipt for enemy A and a nearby enemy B may satisfy two such questions
independently. A full witness has to name the *same* enemy in both places.
"""

from collections import Counter
from itertools import chain

from dota_items.contracts.decision_match import COMMANDS, SPANS, Start

from .decision_match import windows

RATE = 30
LIMIT = SPANS[-1] * RATE


def _ids(records):
    return list(dict.fromkeys(r.id for r in records))


def _squared(a, b):
    return sum((u - v) ** 2 for u, v in zip(a.xy, b.xy, strict=True))


def _check_targets(rows, state, enemies, paid):
    """A slot may be reused between waves, never inside a witness's lifetime."""
    samples = [r for r in rows if r.kind in ("pulling", "engaged", "neutral", "join", "opposing")]
    targets = samples + [r for r in rows if r.kind in ("damage", "taken", "payment")]
    locations = {}
    roles = {
        tuple(u["entity"]): u["kind"] == "neutral"
        for u in state["units"]
        if u["kind"] in ("lane", "neutral")
    }
    first = dict.fromkeys(roles, tuple(state["clock"]))

    def replaced(target, start, end):
        return any(
            r.target[0] == target[0] and r.target != target and start <= r.occurred <= end
            for r in targets
        )

    for r in samples:
        neutral = r.kind == "neutral"
        if roles.setdefault(r.target, neutral) != neutral:
            raise ValueError("One generation cannot be both a lane creep and a neutral")
        where = (r.site, r.xy)
        if locations.setdefault((r.target, r.occurred), where) != where:
            raise ValueError("One unit cannot occupy two sites at the same instant")
        if neutral and r.target == (411, state["batch"]):
            first.setdefault(r.target, r.occurred)
        if r.target in first and replaced(r.target, first[r.target], r.occurred):
            raise ValueError("A replaced pull target returned")
    # Receipts identify a victim, but their coordinates do not locate it.
    # Resolve ambiguous crossings and duplicate receipts before using a pair.
    for r in paid:
        if replaced(r.target, enemies[r.target].occurred, r.occurred):
            raise ValueError("A replaced crossing target returned for payment")


def _passage(rows, visible, batch, breaks, absent):
    """Last lane sighting before the first attested entry for each unit."""
    tracks = [
        r for r in rows if r.kind == "pulling" and r.batch == batch and r.site in ("lane", "camp")
    ]
    lane = {}
    entries = {}
    for r in tracks:
        if r.target not in visible:
            continue
        if r.site == "lane":
            lane[r.target] = r
        elif r.site == "camp" and r.target in lane:
            a = lane[r.target]
            if a.occurred < r.occurred and not any(a.occurred <= t <= r.occurred for t in breaks):
                entries.setdefault(r.target, (a, r))
    # Neither source ordinal nor a move order can tell us which unit fought.
    contacts = [
        r
        for r in rows
        if r.kind in ("neutral", "engaged") and r.site == "camp" and r.batch == batch
    ]
    fights = []
    for hit in contacts:
        if hit.kind != "engaged" or not hit.value or hit.target not in entries:
            continue
        entrance = entries[hit.target][1]
        neutral = next(
            (
                n
                for n in contacts
                if n.kind == "neutral" and n.target == (411, batch) and n.occurred == hit.occurred
            ),
            None,
        )
        if neutral and entrance.occurred <= hit.occurred:
            fights.append((neutral, hit))
    pull = dict(
        status="yes" if len(entries) >= 2 else "unknown" if tracks else absent,
        refs=_ids(tracks),
        routes=[_ids(pair) for pair in entries.values()],
    )
    fight = dict(
        status="yes" if fights else "unknown" if contacts else absent,
        refs=_ids(contacts),
        pairs=[_ids(pair) for pair in fights],
    )
    return pull, fight, entries, fights


def _crossing(rows, batch, absent):
    """Evaluate all contacts at the first qualifying instant before selecting a payer."""
    signals = [r for r in rows if r.kind in ("join", "opposing")]
    lane = [r for r in signals if r.site == "lane" and r.batch == batch]
    pairs = [
        (a, b)
        for a in lane
        if a.kind == "join"
        for b in lane
        if b.kind == "opposing"
        and b.occurred == a.occurred
        and b.target != a.target
        and _squared(a, b) <= 250**2
    ]
    status = absent
    if pairs:
        at = pairs[0][0].occurred
        pairs = sorted(
            ((a, b) for a, b in pairs if a.occurred == at),
            key=lambda p: (p[0].target, p[1].target),
        )
        used = {e.target[0]: e.target for e in chain.from_iterable(pairs)}
        if any(r.target[0] in used and r.target != used[r.target[0]] for r in lane):
            status = "conflict"
        elif any(r.occurred == at and r.site == "lane" and r.batch != batch for r in signals):
            status = "unknown"
        else:
            status = "yes"
    if status != "yes":
        pairs = []
    return dict(status=status, refs=_ids(signals), pairs=[_ids(p) for p in pairs]), pairs


def _distances(rows, enemies, status):
    samples = [r for r in rows if r.kind == "position"]
    here = None
    distances = {}
    if enemies:
        first = next(iter(enemies.values()))
        here = next(
            (
                r
                for r in samples
                if r.batch == first.batch and r.site == "lane" and r.occurred == first.occurred
            ),
            None,
        )
        if here:
            distances = {r.id: _squared(here, r) for r in enemies.values()}
            status = "yes" if min(distances.values()) <= 500**2 else "no"
        else:
            status = "unknown"
    return dict(
        status=status, refs=_ids(samples), here=here.id if here else None, squared=distances
    )


def _reason(r, counts, enemies, batch):
    if counts[r.target] > 1:
        return "duplicate"
    if r.site != "lane":
        return "site"
    if r.batch != batch:
        return "batch"
    if not enemies:
        return "unbound"
    if r.target not in enemies:
        return "generation" if any(t[0] == r.target[0] for t in enemies) else "target"
    if r.occurred < enemies[r.target].occurred:
        return "early"
    return "matched"


def _receipts(rows, enemies, batch, status, absent):
    payments = [r for r in rows if r.kind == "payment"]
    counts = Counter(r.target for r in payments)
    reasons = {r.id: _reason(r, counts, enemies, batch) for r in payments}
    paid = [r for r in payments if reasons[r.id] == "matched"]
    disputed = [r for r in payments if r.target in enemies and counts[r.target] > 1]
    if enemies:
        status = "yes" if paid else "conflict" if disputed else absent
    # A disputed target does not erase a different, undisputed payment.
    # No amount is a terminal balance. A zero requires an exact seal.
    amount = sum(r.value for r in paid) if paid or status == "no" else None
    raw = sum(r.value for r in payments) if payments or absent == "no" else None
    return dict(status=status, reasons=reasons, amount=amount, raw=raw), paid, disputed


def _link(report, entries, fights, pairs, paid, disputed, breaks):
    def stop(stage, reason, status="unknown"):
        return dict(status=status, stage=stage, reason=reason, refs=[], paid=[], amount=None)

    for stage in ("pull", "fight", "crossing"):
        part = report[stage]
        if part["status"] != "yes":
            return stop(stage, stage, part["status"])
    when = pairs[0][0].occurred
    routes = [pair for pair in entries.values() if pair[1].occurred < when]
    combat = next((f for f in fights if f[0].occurred < when), None)
    if len(routes) < 2 or not combat:
        return stop("crossing", "order")
    for stage in ("position", "credit"):
        part = report[stage]
        if part["status"] != "yes":
            return stop(stage, stage, part["status"])
    distances = report["position"]["squared"]
    close = {e.target for _, e in pairs if distances[e.id] <= 500**2}
    nearby = [r for r in paid if r.target in close]
    if not nearby:
        if any(r.target in close for r in disputed):
            return stop("credit", "duplicate", "conflict")
        return stop("credit", "other_enemy", "no" if report["seal"] else "unknown")
    later = [r for r in nearby if r.occurred > when]
    if not later:
        return stop("credit", "simultaneous")
    final = [r for r in later if not any(t <= r.occurred for t in breaks)]
    if not final:
        return stop("credit", "interrupted")
    # Cite a specific witness for every leg.
    # The unit that fought must be one of the two witnesses to the pull.
    neutral, hit = combat
    other = next(p for p in routes if p[0].target != hit.target)
    targets = {r.target for r in final}
    crossing = [p for p in pairs if p[1].target in targets]
    evidence = (*entries[hit.target], *other, neutral, hit, *chain.from_iterable(crossing))
    return dict(
        status="yes",
        stage="credit",
        reason="linked",
        refs=[*_ids(evidence), report["position"]["here"], *_ids(final)],
        paid=_ids(final),
        amount=sum(r.value for r in final),
    )


def _snapshot(s, state, events, step):
    if type(step) is not int or not 0 <= step <= LIMIT:
        raise ValueError("Outside the wave window")
    end = state["clock"][1] + step
    known = [r for r in events if r.known[1] <= end]
    rows = [r for r in known if r.life == state["life"] and list(r.actor) == state["actor"]]
    barriers = [
        r
        for r in known
        if r.kind in ("gap", "death", "spawn")
        and (r.life == state["life"] or r.kind == "spawn" and r.life == state["life"] + 1)
    ]
    breaks = [r.occurred for r in barriers]
    seal = next((r.id for r in rows if r.kind == "close" and r.occurred[1] == end), None)
    batch = state["batch"]
    alive = state["status"] == "alive" and batch is not None
    if not alive:
        rows, seal = [], None
    absent = "no" if seal else "unknown"
    own = {
        tuple(u["entity"])
        for u in state["units"]
        if u["team"] == s.player.observer_team and u["kind"] == "lane" and u["batch"] == batch
    }
    pull, fight, entries, fights = _passage(rows, own, batch, breaks, absent)
    following = batch + 1 if alive else None
    crossing, pairs = _crossing(rows, following, absent)
    enemies = {r.target: r for _, r in pairs}
    position = _distances(rows, enemies, crossing["status"])
    credit, paid, disputed = _receipts(rows, enemies, following, crossing["status"], absent)
    _check_targets(rows, state, enemies, paid)
    report = dict(
        step=step,
        seal=seal,
        barriers=_ids(barriers),
        commands=_ids(r for r in rows if r.kind in COMMANDS),
        pull=pull,
        fight=fight,
        crossing=crossing,
        position=position,
        credit=credit,
    )
    report["chain"] = _link(report, entries, fights, pairs, paid, disputed, breaks)
    if not alive:
        report["chain"].update(stage="start", reason="start")
    return report


def snapshots(s, state, actions, results, steps=None):
    """Validate once. Return only facts known in each requested 1/30-second prefix."""
    if type(s) is not Start or s.topic != "wave":
        raise ValueError("Expected a registered wave start")
    # Reuse the frozen input and consistency checks. Keep public goal definitions
    # independent and fail loudly if shared observations cease to agree.
    sheets = windows(s, state, actions, results)
    if any(
        r.index == s.index
        and (
            r.life != state["life"] or list(r.actor) != state["actor"] or state["status"] != "alive"
        )
        for r in actions
    ):
        raise ValueError("Unbound wave command")
    events = sorted(
        (r for r in (*actions, *results) if r.index == s.index),
        key=lambda r: (r.occurred, r.id),
    )
    if steps is None:
        steps = [span * RATE for span in SPANS]
    reports = [_snapshot(s, state, events, step) for step in steps]
    prior = {w["span"] * RATE: w["goals"] for w in sheets}
    for r in reports:
        if goals := prior.get(r["step"]):
            for key, old in (("pull", "pull"), ("position", "reach"), ("credit", "credit")):
                if r[key]["status"] != goals[old]["status"]:
                    raise ValueError("Shared wave evidence disagrees with the original question")
    return reports
