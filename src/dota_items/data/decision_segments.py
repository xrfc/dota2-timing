"""Evidence spans for retrospective selection. No example keys, labels or scores."""

from dataclasses import dataclass
from math import isfinite, sqrt


@dataclass(frozen=True, slots=True)
class Segment:
    family: str
    subject: tuple
    first: int
    last: int
    aim: int
    promotable: bool = True
    exclusion: str | None = None

    def __post_init__(self):
        if (
            type(self.family) is not str
            or not self.family
            or type(self.subject) is not tuple
            or any(type(x) is not int for x in (self.first, self.last, self.aim))
            or self.last < self.first
            or type(self.promotable) is not bool
            or self.exclusion not in (None, "open_visit", "interrupted")
            or self.promotable
            and self.exclusion is not None
        ):
            raise ValueError("Invalid behaviour span")


def tower_path(tower, rows):
    """Distances at continuous samples from the decision through at most +4s."""
    path = []
    for row in rows[:5]:
        if not tower or not row["position"] or row["connection"] not in ("initial", "continuous"):
            break
        # Use the same binary64 operations as the browser at threshold ties.
        x, y = row["position"]
        dx, dy = float(x) - tower[0], float(y) - tower[1]
        distance = sqrt(dx * dx + dy * dy)
        if not isfinite(distance):
            raise ValueError("Unrepresentable tower distance")
        path.append(distance)
    return path


def _advance(kind, setting, rows, context):
    """Choose the largest qualifying continuous run, breaking ties by onset."""
    direction, required = (-1, 500) if kind == "withdraw" else (1, 150)
    path = tower_path(setting.tower, rows)
    left = best = 0
    for right in range(1, len(path)):
        if direction * (path[right - 1] - path[right]) <= 0:
            left = right
            continue
        change = direction * (path[left] - path[right])
        if change >= required and min(path[left], path[right]) <= 850 and change > best:
            best = change
            begin, end = rows[left]["second"], rows[right]["second"]
    if not best:
        return None
    if direction < 0:
        # A newly visible threat during a retreat is useful context. Only a
        # change of motion, not another second still pulling away, reopens it.
        context = ()
    return Segment(
        "withdraw" if direction < 0 else "advance", (setting.tower, *context), begin, end, begin
    )


def _trip(kind, facts, events):
    for t in facts["trips"]:
        if kind == "clear_and_catch" and t["catch"] or kind == "late_wave" and t["overlap"]:
            return events[t["depart"]], True
        if kind == "movement":
            for v in t["visits"]:
                if events[v["enter"]]["kind"] == "camp_at_start":
                    continue
                if not v["approach"] and not any(
                    events[k]["kind"] == "attack_neutral" for k in v["events"]
                ):
                    # An open window ending at entry is not enough to promote
                    # a missing attack to a standalone teaching example.
                    closed = bool(
                        v["exit"]
                        or any(
                            events[k]["kind"] in ("camp_empty", "camp_clear") for k in v["events"]
                        )
                    )
                    return events[t["depart"] or v["enter"]], closed
    return None, True


def _seconds(event):
    return event["end"]["second"]


def segment(point, setting, action, outcome, facts, kind, target, incident):
    """Anchor each question to its own change, rather than the start of every window."""
    now = point.actor.second
    context = (
        tuple(sorted(u.target.entity for u in point.units if u.target.kind == "hero")),
        setting.support_departed,
    )
    if kind in ("tower", "support", "withdraw"):
        return _advance(kind, setting, action["positions"], context)
    if kind in ("low_creep", "costly_hit"):
        # A continuing wave can lose members. The same group may survive
        # several last hits, even when the current focus moves to a new creep.
        group = tuple(sorted(u.entity for u in point.wave)) or (target.entity,)
        sample = outcome["samples"][1:2]
        following = int(bool(sample and sample[0]["connection"] == "continuous"))
        return Segment("lane", (group, context), now, now + following, now)
    if kind == "survival":
        t = _seconds(incident)
        if incident["kind"] == "death":
            return Segment("life", (incident["end"]["tick"],), t, t, t - 3)
        # Concurrent damage records form one exchange until a quiet interval,
        # a death or a break. Never let a 30-second horizon link two fights.
        end = t
        samples = outcome["samples"]
        for row in sorted(outcome["events"], key=_seconds):
            if _seconds(row) < t:
                continue
            if row["kind"] in ("death", "dead_observed", "dying_observed", "respawn_observed"):
                break
            if row["kind"] == "damage_received":
                if _seconds(row) > end + 2 or any(
                    s["connection"] != "continuous"
                    for s in samples[end - now + 1 : _seconds(row) - now + 1]
                ):
                    break
                end = _seconds(row)
        return Segment("exchange", (), t, end, t - 3)
    if kind == "contest":
        first = end = _seconds(incident)
        for row in sorted(action["events"], key=_seconds):
            if _seconds(row) < first:
                continue
            if row["kind"] in (
                "leave_camp_area",
                "attack_cancelled",
                "position_lost",
                "entity_changed",
                "displacement_jump",
            ):
                break
            if row["kind"].startswith("attack_"):
                if row["target"] != incident["target"] or _seconds(row) > end + 4:
                    break
                end = _seconds(row)
        return Segment("contest", (target.entity,), first, end, first - 1)
    if kind == "changed":
        incident = min(
            (e for e in action["events"] if e["kind"] == "enemy_visible" and _seconds(e) > now),
            key=_seconds,
        )
    family = kind
    promotable = True
    if kind in ("movement", "late_wave", "clear_and_catch", "no_replacement"):
        events = {e["event_id"]: e for e in (*action["events"], *outcome["events"])}
        if kind != "no_replacement":
            incident, promotable = _trip(kind, facts, events)
        if incident:
            family = "departure" if incident["kind"] == "leave_wave_area" else "entry"
        else:
            incident = next((e for e in action["events"] if e["kind"] == "wave_moved_out"), None)
    if incident is None:
        t = facts["other_area"]
        return Segment("relocation", (), t, t, t - 1)
    t = _seconds(incident)
    key = (incident["kind"], incident["end"]["tick"], incident.get("site"))
    uninterrupted = all(
        r["connection"] == "continuous" for r in action["positions"][1 : t - now + 1]
    )
    reason = "interrupted" if not uninterrupted else None if promotable else "open_visit"
    return Segment(family, key, t, t, t - 1, promotable and uninterrupted, reason)


def behaviour_groups(candidates, priority):
    """Merge only actual overlapping spans of one behaviour with the same subject.

    Never chain overlapping *review windows*. Reversals, different enemies,
    new serials and stationary seconds all end a movement run.
    """
    grouped = {}
    for c in candidates:
        s = c.segment
        if not s.promotable:
            continue
        subject = s.subject[1] if s.family == "lane" else s.subject
        grouped.setdefault((c.actor, s.family, subject), []).append(c)
    for items in grouped.values():
        pending = []
        through = -1
        shared = set()
        for c in sorted(items, key=lambda c: (c.segment.first, priority(c))):
            span = c.segment
            # A changing focus is not by itself a new wave. Require at least
            # one common (index, serial) throughout, not a chain of overlaps.
            members = set(span.subject[0]) if span.family == "lane" else set()
            if pending and (span.first > through or members and shared.isdisjoint(members)):
                yield _represent(pending, priority), tuple(pending)
                pending = []
                through = -1
            shared = shared & members if pending else members
            pending.append(c)
            through = max(through, span.last)
        if pending:
            yield _represent(pending, priority), tuple(pending)


def representatives(candidates, priority):
    for representative, _ in behaviour_groups(candidates, priority):
        yield representative


def _represent(items, priority):
    aim = min(c.segment.aim for c in items)
    # Name the more specific change (loss of nearby support) on the card
    # when both descriptions refer to the very same forward run.
    if items[0].segment.family == "advance" and any(
        c.kind == "support" and c.second == aim for c in items
    ):
        return min((c for c in items if c.kind == "support" and c.second == aim), key=priority)
    # Prefer the more informative question, then the nearest supported anchor.
    return min(items, key=lambda c: (priority(c)[0], abs(c.second - aim), priority(c)))
