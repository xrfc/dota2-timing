"""Observe the chosen route first. Only then consult the original reception ledger."""

from dota_items.sources.carry_response_replay import START, STOP

from .carry_exit_window import QUIET
from .carry_macro import PERIOD
from .carry_pace_activity import budget
from .carry_pace_clock import proven

# Movement up to the pause was already observed. It is not a response to that pause.
MOTION = ("toward_ally", "joined", "landed", "returning", "arrive")
EVENTS = ("defended", "other_hit", "original_hit", "ally_hit", "near_tower", "cover", "chase")
SPOT = ("support", "exit")


def _limit(f, case):
    if case:
        a = case["actual"]
        conflict = a["cutoff"] in ("death", "travel", "renewed")
        return a["end"] - int(conflict), a["cutoff"]
    return min(STOP, f.at + PERIOD + 1), "truncated" if f.at + PERIOD >= STOP else "horizon"


def _break(f, r, contact, hit, transferring):
    if r["death"] or r["status"] in ("dead", "dying"):
        return "death"
    if r["cut"] and not (r["cut"] == "jump" and transferring and "landed" in r["marks"]):
        return r["cut"]
    if r["view"] is None:
        return "gap"
    t = r["at"]
    if t > f.at:
        for p in r["pauses"]:
            if p["origin"] == t and p["stage"] in ("defense", "support"):
                return "new_task"
            if p["stage"] == f.stage and p["origin"] != f.origin:
                return "new_task"
    if r["local"] and (
        f.stage not in SPOT or hit is not None or (contact is not None and t - contact > QUIET)
    ):
        return "renewed"
    if r["actions"].get("travel_cast") and (
        f.stage != "defense" or hit is not None or transferring
    ):
        return "travel"
    return None


def _signals(row, at):
    marks = row["marks"]
    signs = [k for k in MOTION if k in marks and row["at"] > at]
    signs.extend(k for k in EVENTS if k in marks)
    if row["actions"].get("travel_cast"):
        signs.append("cast")
    if row["outgoing"]:
        signs.append("fight")
    if row["incoming"]:
        signs.append("attacked")
    return signs


def _witness(f, path):
    work = any(r["work"] for r in path)
    signs = {k for r in path for k in r["signs"]}
    if f.stage == "nearby":
        return work
    if f.stage == "support":
        # A teammate walking toward us, or an incoming hit, cannot prove that we went.
        return work or bool(signs & {"toward_ally", "fight", "near_tower"})
    if f.stage == "defense" and "cast" in signs:
        return "landed" in signs
    if f.stage in ("relay", "defense"):
        return work or "near_tower" in signs
    return work or bool(signs & {"fight", "near_tower", "chase", "cover"})


def follow(f, rows, case=None):
    """Return a disjoint decision span and a possibly longer, censored receipt window."""
    end, stop = _limit(f, case)
    contact = hit = resume = last = None
    moved = False
    cast = False
    path = []
    for r in rows[f.at - START : end - START]:
        t = r["at"]
        reason = _break(f, r, contact, resume, cast)
        if reason:
            end, stop = t, reason
            break
        if r["local"]:
            contact = t
        if r["actions"].get("travel_cast"):
            cast = True
        if resume is not None:
            continue
        signs = _signals(r, f.at)
        if "toward_ally" in signs or "fight" in signs:
            moved = True
        if "transfer" in r["marks"] and f.stage != "defense":
            end, stop = t, "travel"
            break
        if signs or r["work"]:
            path.append(dict(at=t, signs=signs, work=r["work"]))
            last = t
        if r["work"]:
            if hit is None:
                hit = t
            # A support decision can contain work before setting out. Preserve it,
            # then also follow an observed approach to the first hit after the turn.
            if f.stage != "support" or moved:
                resume = t
    if not _witness(f, path):
        return None
    if f.stage == "recovery" and (hit is None or hit != case["actual"]["hit"]):
        # An intervening new obligation can censor even a witnessed tower hit.
        # This decision must not inherit a later task's first resource hit.
        return None
    # Seconds strictly before the first local resource hit. A simultaneous action is
    # shown on its own timestamp, and never supplied as evidence at decision time.
    until = hit if hit is not None else last + 1
    return dict(
        hit=hit,
        resume=resume,
        last=last,
        until=until,
        end=end,
        stop=stop,
        path=path,
        budget=budget(rows[f.at - START : until - START]),
    )


def _link(p, at, hit, resume):
    if p["kind"] == "other":
        return "other"
    if not proven(p):
        return "unknown"
    if p["damage"] < at:
        return "earlier"
    if hit is None or p["damage"] < hit:
        return "outside"
    if p["damage"] == hit:
        return "first"
    return "resumed" if p["damage"] == resume else "later"


def receipts(ledger, at, actual, limit):
    """No inference from the amount. Label each line, including ties and earlier hits."""
    batches = []
    before = None
    first = farm = link = resumed = None
    end = min(limit, actual["end"])
    for i, b in enumerate(ledger["batches"]):
        if b["at"] < at:
            if b["farm"]:
                before = dict(number=i, at=b["at"], order=b["batch"], gold=b["farm"])
            continue
        if b["at"] >= end:
            break
        items = [ledger["payments"][j] for j in b["ids"]]
        lines = [
            dict(
                kind=p["kind"],
                gold=p["gold"],
                hit=p["damage"],
                proof=_link(p, at, actual["hit"], actual["resume"]),
            )
            for p in items
        ]
        if first is None:
            first = i
        if farm is None and b["farm"]:
            farm = i
        if link is None and any(p["proof"] == "first" for p in lines):
            link = i
        if resumed is None and any(p["proof"] == "resumed" for p in lines):
            resumed = i
        if i in (first, farm, link, resumed):
            batches.append(dict(number=i, at=b["at"], order=b["batch"], lines=lines))
    return dict(
        before=before, end=end, first=first, farm=farm, link=link, resumed=resumed, batches=batches
    )
