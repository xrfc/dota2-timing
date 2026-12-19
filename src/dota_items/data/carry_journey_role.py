"""Reapply the registered U8 rule, with independent lane counts and explicit abstentions."""

from collections import Counter

from dota_items.sources.carry_journey_replay import HISTORY, ROLE_AT, START

from .carry_macro_evidence import Player
from .review_study_projection import infer_position_one, world_position

SAFE = {2: "bot", 3: "top"}


def _lane_vote(row):
    if row is None:
        return "unknown"
    life = row["life_state"]
    if type(life) is not int or life not in (0, 1, 2):
        return "unknown"
    if life:
        return "inactive"
    xy, hp = world_position(row), row["health"]
    if xy is None or type(hp) not in (int, float) or not hp > 0:
        return "unknown"
    delta = xy[0] - xy[1]
    if abs(delta) <= 3000:
        return "mid"
    return "bot" if delta > 0 else "top"


def _counts(samples):
    counts = Counter(_lane_vote(r) for r in samples)
    lanes = {k: counts[k] for k in ("bot", "mid", "top")}
    winners = [k for k, n in lanes.items() if n and n == max(lanes.values())]
    if counts["unknown"]:
        return counts, "incomplete"
    if len(winners) != 1:
        return counts, "ambiguous"
    return counts, winners[0]


def identify(history, frames, roster):
    """Return per-team anonymous proofs separately from the in-memory tracking keys."""
    if list(history) != list(range(HISTORY, START)):
        raise ValueError("Unexpected role history")
    if len(roster) != 10 or len({p.player_slot for p in roster.values()}) != 10:
        raise ValueError("Incomplete observer roster")
    evidence = {**history, START: frames[START]["heroes"], ROLE_AT: frames[ROLE_AT]["heroes"]}
    for rows in evidence.values():
        for name, row in rows.items():
            if name not in roster or Player.identify(row) != roster[name]:
                raise ValueError("Inconsistent lane or last-hit identity")
    projection = {t: {"heroes_by_name": rows} for t, rows in evidence.items()}
    positions, _ = infer_position_one(
        projection, {k: {"team": p.observer_team} for k, p in roster.items()}
    )
    proofs, tracks = [], []
    for team in (2, 3):
        members = [n for n, p in roster.items() if p.observer_team == team]
        if len(members) != 5:
            raise ValueError("Invalid side roster")
        votes = {n: _counts(evidence[t].get(n) for t in range(HISTORY, START + 1)) for n in members}
        candidates = [n for n in members if votes[n][1] == SAFE[team]]
        uncertain = sum(votes[n][1] in ("incomplete", "ambiguous") for n in members)
        proof = dict(candidates=len(candidates), uncertain=uncertain, available_at=ROLE_AT)
        choice = None
        if uncertain:
            proof["status"] = (
                "incomplete_lane"
                if any(v[1] == "incomplete" for v in votes.values())
                else "ambiguous_lane"
            )
        elif len(candidates) != 2:
            proof["status"] = "pair_missing"
        else:
            hits = {
                n: evidence[ROLE_AT].get(n, {}).get("counters", {}).get("last_hits")
                for n in candidates
            }
            if any(type(v) is not int or v < 0 for v in hits.values()):
                proof["status"] = "hits_missing"
            else:
                low, high = sorted(candidates, key=hits.get)
                proof["gap"] = hits[high] - hits[low]
                if proof["gap"] < 25:
                    proof["status"] = "small_gap"
                else:
                    choice = high
                    counts = votes[choice][0]
                    proof.update(
                        status="qualified",
                        lane_seconds=counts[SAFE[team]],
                        alive_seconds=sum(counts[k] for k in ("bot", "mid", "top")),
                    )
        if [n for n in members if positions[n] == 1] != ([] if choice is None else [choice]):
            raise ValueError("Role recount disagrees with the registered projection")
        proofs.append(proof)
        tracks.append(choice)
    return proofs, tracks
