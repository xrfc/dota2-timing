"""Post-reveal identity audit for the four build-6999 opening reports.

The caller authenticates the complete public inventories, the common development
sources and the receipt chain before supplying their (before, after) pairs.
Membership in the zero-gain subset is outcome information. The public
summary stays anonymous. A separate in-memory API is for local review only.
"""

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from . import carry_counters

_FIELDS = ("id", "team", "x", "y", "hp", "max_hp")
_PARENT = ("id", "match", "team", "t", "actor")
_WINDOW = (*_PARENT, "start", "entry", "end")
_STAGES = (
    "wave_anchor_actor",
    "wave_anchor_target",
    "access_actor",
    "access_target_cohort",
    "window_actor",
    "window_target",
    "window_target_after_entry",
    "window_target_in_cohort",
    "arrival_target",
    "arrival_tick",
    "arrival_tick_in_cohort",
    "arrival_tick_contained",
    "arrival_tick_contained_in_cohort",
)


def _key(row, fields):
    return tuple(row[k] for k in fields)


def _point(units, name):
    found = [_key(u, _FIELDS) for u in units if u["id"] == name]
    if len(found) > 1:
        raise ValueError("Duplicate entity in one visible sample")
    return found[0] if found else None


def _identity(mid, team, t):
    if (
        any(type(v) is not int for v in (mid, team, t))
        or mid <= 0
        or team not in (2, 3)
        or not 0 <= t < 600
    ):
        raise ValueError("Invalid development opening anchor")
    return f"{mid}-{team}-{t}"


@dataclass(frozen=True)
class _Knife:
    key: tuple
    actor: tuple
    partner: str
    target: tuple
    tick: int
    last_hits: int
    gain: int | None
    evidence: carry_counters.Evidence


def _knife(before, after, *, require_intervals):
    c, ctx, assessment = (before[k] for k in ("case", "context", "assessment"))
    obs = after["observations"]
    mid, team, t = int(assessment["match"]), c["team"], c["t"]
    key = _identity(mid, team, t)
    frame = c["frames"][-1]
    actor = _point(frame["heroes"], c["actor"])
    target = _point(frame["creeps"], c["target"])
    if (
        not 30 <= t <= 591
        or any(r["id"] != key for r in (before, after, c, ctx, assessment, obs))
        or (ctx["t"], frame["t"], obs["start"], obs["end"]) != (t, t, t, t + 8)
        or (assessment["match"], assessment["actor"], assessment["t"]) != (str(mid), c["actor"], t)
        or not re.fullmatch(r"[0-9]+-[0-9]+", c["target"])
        or any(type(v) is not int for v in (ctx["tick"], obs["start_tick"], obs["end_tick"]))
        or ctx["tick"] != obs["start_tick"]
        or obs["end_tick"] <= ctx["tick"]
        or type(c["actor_lh"]) is not int
        or c["actor_lh"] < 0
        or (
            obs["last_hits"] is not None
            and (type(obs["last_hits"]) is not int or obs["last_hits"] < 0)
        )
        or actor is None
        or actor[1] != team
        or target is None
        or target[1] != 5 - team
        or not 0 < target[4] <= min(110, target[5] * 0.25)
        or not math.hypot(actor[2] - target[2], actor[3] - target[3]) <= 650
    ):
        raise ValueError("Invalid eight-second opening case")
    return _Knife(
        (mid, team, t),
        actor,
        c["partner"],
        target,
        ctx["tick"],
        c["actor_lh"],
        obs["last_hits"],
        carry_counters.evidence(c["actor_lh"], obs, require_intervals=require_intervals),
    )


def _waves(pairs, knives, links, facts, issues):
    seen, parents = set(), {}
    for before, after in pairs:
        mid, team, t = _key(before, ("match", "team", "t"))
        key = _identity(mid, team, t)
        if (
            key in seen
            or t not in range(40, 551, 30)
            or before["id"] != key
            or _key(after, ("id", "match", "team", "start", "end")) != (key, mid, team, t, t + 49)
            or after["before_sha256"] != before["fingerprint"]
        ):
            raise ValueError("Invalid or duplicated whole-wave pair")
        seen.add(key)
        actor = before["actor"]
        k = knives.get((mid, team, t))
        if k is not None and actor == k.actor[0]:
            links["wave_anchor_actor"][k.key] += 1
            frame = before["frames"][-1]
            # Both front units are <=1800 from the actor. The knife target is
            # <=650 away, so the 2700 snapshot must contain it, even off-front.
            if (
                frame["t"] != t
                or _point(frame["heroes"], actor) != k.actor
                or _point(frame["creeps"], k.target[0]) != k.target
                or before["actor_lh"] != k.last_hits
            ):
                issues["anchor_snapshot"] += 1
            else:
                links.hit("wave_anchor_target", k, before)
                facts["front_target"] += int(before["front"]["enemy_id"] == k.target[0])
        check = after["checks"][1]
        access = after["access"]
        if check["key"] != "access" or (check["observed"] == "接到兵线") != (
            access["t"] is not None
        ):
            raise ValueError("Inconsistent published access check")
        if after["meeting"] is None:
            if access["t"] is not None:
                raise ValueError("Touch without an observed meeting")
            continue
        start, entry, end = _key(access, ("start", "t", "end"))
        enemies = set(after["cohorts"]["enemy"])
        if (
            type(start) is not int
            or type(end) is not int
            or (entry is not None and type(entry) is not int)
            or not t < start == after["meeting"]["t"] <= t + 48
            or end != min(start + 12, t + 49)
            or (entry is not None and not (start <= entry <= end and access["enemy_id"] in enemies))
        ):
            raise ValueError("Invalid access window")
        if entry is not None and type(access["last_hits"]) is int and access["last_hits"] == 0:
            parents[key] = (_key(before, _PARENT) + (start, entry, end), enemies)
        for second in range(start, end + 1):
            k = knives.get((mid, team, second))
            if k is None or actor != k.actor[0]:
                continue
            links.hit("access_actor", k, before)
            if k.target[0] not in enemies:
                # Nearby remnants of a different cohort are legitimate.
                facts["target_outside_cohort"] += 1
                continue
            links["access_target_cohort"][k.key] += 1
            if entry is None or entry > second:
                issues["first_touch_missing_or_late"] += 1
            else:
                facts["first_touch_by_decision"] += 1
                facts["first_touch_same_target"] += int(access["enemy_id"] == k.target[0])
    return len(seen), parents


def _counter(k, follow, start, end, facts, issues, totals):
    second = k.key[2]
    stop = min(second + 8, end)
    counters = [follow[t - start]["lh"] for t in range(second, stop + 1)]
    conflict = carry_counters.inspect(k.evidence, counters, end, totals)
    if second + 8 > end:
        if conflict:
            issues["overlap_counter"] += 1
        facts["counter_window_overrun"] += 1
        state = "unknown" if k.gain is None else "positive" if k.gain else "zero"
        facts[f"overrun_{state}_increment"] += 1
        return
    if conflict:
        issues["contained_counter"] += 1
    elif any(v is None for v in counters) or k.gain is None:
        facts["counter_unobserved"] += 1
    else:
        facts["contained_counter_zero"] += 1


def _windows(pairs, parents, knives, links, facts, issues, totals):
    expected = {}
    for before, after in pairs:
        key = before["id"]
        parent, enemies = parents.pop(key)
        _, mid, team, _, actor, start, entry, end = parent
        times = list(range(start, end + 1))
        if (
            _key(before, _WINDOW) != parent
            or any(after[k] != before[k] for k in ("id", "match", "team", "start", "entry", "end"))
            or after["before_sha256"] != before["fingerprint"]
            or after["cohort_ids"] != sorted(enemies)
            or after["last_hits"] != 0
            or any([s["t"] for s in r["seconds"]] != times for r in (before, after))
        ):
            raise ValueError("Window differs from its registered parent")
        for s in before["seconds"]:
            t = s["t"]
            if t >= entry:
                for u in s["targets"]:
                    if u["status"] == "in_range" and u["hp_band"] in ("within_low", "within_roll"):
                        point = (key, t, u["id"])
                        if point in expected:
                            raise ValueError("Repeated eligible target")
                        expected[point] = (parent, s["actor"], u, u["id"] in enemies)
            k = knives.get((mid, team, t))
            if k is None or actor != k.actor[0]:
                continue
            links["window_actor"][k.key] += 1
            if not s["observed"] or s["actor"] is None:
                facts["snapshot_unobserved"] += 1
            elif (
                _key(s["actor"], _FIELDS) != k.actor
                or _point(s["creeps"], k.target[0]) != k.target
                or _point(s["targets"], k.target[0]) != k.target
            ):
                issues["window_snapshot"] += 1
            else:
                links.hit("window_target", k, before)
                _counter(k, after["seconds"], start, end, facts, issues, totals)
                if t + 8 <= end and k.target[0] in enemies:
                    facts["contained_in_cohort"] += 1
                if t >= entry:
                    links["window_target_after_entry"][k.key] += 1
                    if k.target[0] in enemies:
                        links["window_target_in_cohort"][k.key] += 1
                if s["ally"] is None:
                    facts["partner_unresolved"] += 1
                elif s["ally"]["id"] == k.partner:
                    facts["partner_same"] += 1
                else:
                    facts["partner_other"] += 1
    if parents:
        raise ValueError("Incomplete zero-gain window inventory")
    return expected


def _arrivals(pairs, expected, knives, links, facts, issues):
    targets = defaultdict(set)
    for k in knives.values():
        targets[(*k.key[:2], k.actor[0], k.target[0])].add(k.key[2])
    seen = set()
    for before, after in pairs:
        key = before["id"]
        if (
            key in seen
            or _key(before, _WINDOW) != _key(after, _WINDOW)
            or after["before_sha256"] != before["fingerprint"]
            or not after["opportunities"]
        ):
            raise ValueError("Invalid or duplicated arrival case")
        seen.add(key)
        items = [(s, u) for s in before["seconds"] for u in s["targets"]]
        for (s, u), result in zip(items, after["opportunities"], strict=True):
            t, uid = s["t"], u["id"]
            parent, actor, target, in_cohort = expected.pop((key, t, uid))
            _, mid, team, _, hero, *_ = parent
            if (
                _key(before, _WINDOW) != parent
                or s["actor"] != actor
                or u != target
                or _key(result, ("case_id", "match", "team", "actor", "t", "target"))
                != (key, mid, team, hero, t, uid)
            ):
                raise ValueError("Arrival differs from its eligible target")
            if targets.get((mid, team, hero, uid), set()) - {t}:
                facts["arrival_same_target_other_second"] += 1
            k = knives.get((mid, team, t))
            if k is None or hero != k.actor[0]:
                continue
            if uid != k.target[0]:
                facts["arrival_same_second_other_target"] += 1
            elif _key(actor, _FIELDS) == k.actor and _key(u, _FIELDS) == k.target:
                links["arrival_target"][k.key] += 1
                if result["anchor_tick"] is None:
                    facts["arrival_tick_unobserved"] += 1
                elif type(result["anchor_tick"]) is not int or result["anchor_tick"] != k.tick:
                    issues["arrival_tick"] += 1
                else:
                    links.hit("arrival_tick", k, before)
                    verdict = result["verdict"]
                    if verdict not in ("conditional_before", "conditional_late", "unknown"):
                        raise ValueError("Unknown conditional arrival verdict")
                    facts["matched_" + verdict] += 1
                    if in_cohort:
                        links["arrival_tick_in_cohort"][k.key] += 1
                    # Use this exact parent. Two overlapping parents can cover
                    # different properties of one decision without covering both.
                    if t + 8 <= before["end"]:
                        links["arrival_tick_contained"][k.key] += 1
                        if in_cohort:
                            links["arrival_tick_contained_in_cohort"][k.key] += 1
            else:
                issues["arrival_snapshot"] += 1
    if expected:
        raise ValueError("Incomplete eligible arrival inventory")
    return len(seen)


class _Stages(dict):
    """Use the exact four original count sites. Keep different parents separate."""

    def __init__(self, edges=None):
        super().__init__((name, Counter()) for name in _STAGES)
        self.edges = edges

    def hit(self, stage, knife, parent):
        self[stage][knife.key] += 1
        if self.edges is not None:
            key = (_identity(*knife.key), parent["id"], parent["t"], knife.key[2], knife.target[0])
            self.edges[key].add(stage)


def local_review(knives, waves, windows, arrivals):
    """Only after authenticating all books. Never store or publish the second return."""
    edges = defaultdict(set)
    report = _audit(knives, waves, windows, arrivals, True, _Stages(edges))
    if report["contradictions"]:
        raise ValueError("Opening evidence conflicts")
    return report, tuple((*key, frozenset(events)) for key, events in edges.items())


def summarize(knives, waves, windows, arrivals, *, counters=False):
    """Audit complete verified #89/#90/#91/#92 (before, after) iterables.

    Each coverage row partitions the #89 cases. Pair counts can exceed case
    counts. Facts and contradictions count comparisons, not unique cases.
    Malformed inventories raise. Missing evidence is never called a mismatch.
    """
    return _audit(knives, waves, windows, arrivals, counters, _Stages())


def _audit(knives, waves, windows, arrivals, counters, links):
    index, facts, issues = {}, Counter(), Counter()
    totals = carry_counters.empty_totals() if counters else None
    try:
        for before, after in knives:
            k = _knife(before, after, require_intervals=counters)
            if k.key in index:
                raise ValueError("Duplicate eight-second anchor")
            index[k.key] = k
        nw, parents = _waves(waves, index, links, facts, issues)
        windows_count = len(parents)
        expected = _windows(windows, parents, index, links, facts, issues, totals)
        target_count = len(expected)
        na = _arrivals(arrivals, expected, index, links, facts, issues)
    except (KeyError, TypeError, IndexError, OverflowError) as exc:
        raise ValueError("Incomplete or invalid released opening pair") from exc
    return {
        "schema": "carry-case-links/2" if counters else "carry-case-links/1",
        **({"counter_overlap": totals} if counters else {}),
        "counts": {
            "knives": len(index),
            "waves": nw,
            "windows": windows_count,
            "arrivals": na,
            "arrival_targets": target_count,
        },
        "coverage": {
            name: {
                "none": len(index) - len(totals),
                "unique": sum(n == 1 for n in totals.values()),
                "multiple": sum(n > 1 for n in totals.values()),
                "pairs": totals.total(),
                "matches": len({key[0] for key in totals}),
            }
            for name, totals in links.items()
        },
        "facts": dict(facts),
        "contradictions": dict(issues),
    }
