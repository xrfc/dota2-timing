"""Observable timing proxy: a visible launch to credited lane-creep death.

The first HP change must itself be a death, and the credited primary hero must have a
unique launch in the fixed lookback. Credit may originate from another action by the
same player. A launch prediction never enters the pairing logic.
"""

import math
from bisect import bisect_left
from collections import Counter, defaultdict
from statistics import mean, median

from .carry_outcomes import _life

WINDOW = 60
TICK_RATE = 30
VALIDATION_PROTOCOL = "7fb8091c6e56b132d72d43346831647be23c7a8f29e4453bce47c1536d771948"
CREEPS = {"CDOTA_BaseNPC_Creep_Lane", "CDOTA_BaseNPC_Creep_Siege"}


def _credited(record, hero, target_team, raw):
    if record is None or record["death_raw_tick"] != raw:
        return "missing_death_receipt"
    if record["status"] != "confirmed":
        return "unconfirmed_credit:" + record["reason"]
    if (
        record["credit_type"] != "player"
        or record["kind"] != "last_hit"
        or record["hero_id"] != hero["id"]
        or record["hero_team"] != hero["team"]
        or record["slot"] != hero["slot"]
        or record["target_team"] != target_team
    ):
        return "other_credit"
    counters = record["counter_evidence"]
    if record["reason"] != "entity_alert_and_player_counter" or len(counters) != 1:
        return "missing_unique_increment"
    c = counters[0]
    if (c["delta"], c["hero_id"], c["team"], c["slot"], c["kind"]) != (
        1,
        hero["id"],
        hero["team"],
        hero["slot"],
        "last_hit",
    ):
        return "conflicting_increment"
    return "paired"


def _pair(packets, index, shot, hero, target_shots, receipts):
    target, team = shot["target_id"], shot["target_team"]
    current = packets[index]
    anchor = current["units"].get(target)
    if index == 0 or current["raw"] != shot["raw"] or _life(anchor) != "alive":
        return {"status": "ambiguous_launch_packet"}
    previous = packets[index - 1]
    before = previous["units"].get(target)
    if (
        _life(before) != "alive"
        or before["hp"] != anchor["hp"]
        or before["team"] != team
        or anchor["team"] != team
        or not 0 < current["tick"] - previous["tick"] <= 2
        or not 0 < current["raw"] - previous["raw"] <= 2
    ):
        return {"status": "ambiguous_launch_packet"}
    last_raw, last_tick = current["raw"], current["tick"]
    for i in range(index + 1, len(packets)):
        p = packets[i]
        raw, tick = p["raw"], p["tick"]
        elapsed = raw - shot["raw"]
        if not (0 < tick - last_tick <= 2 and 0 <= raw - last_raw <= 2):
            return {"status": "packet_gap"}
        if elapsed > WINDOW:
            return {"status": "no_death_within_2s"}
        unit = p["units"].get(target)
        life = _life(unit)
        if life not in ("dead", "alive"):
            return {"status": life}
        if life == "alive" and unit["hp"] != anchor["hp"]:
            return {"status": "first_hp_change_survived"}
        if life == "dead":
            if raw <= last_raw:
                return {"status": "unresolved_pause_order"}
            result = {"status": _credited(receipts.get((target, tick)), hero, team, raw)}
            # Count from all recorded launches, including attacks by other units and
            # launches with no usable speed. The timing prediction is irrelevant here.
            if packets[0]["raw"] > raw - WINDOW:
                return {"status": "incomplete_lookback"}
            for k in range(i, 0, -1):
                later, earlier = packets[k], packets[k - 1]
                if later["raw"] < raw - WINDOW:
                    break
                if not (
                    0 < later["tick"] - earlier["tick"] <= 2
                    and 0 <= later["raw"] - earlier["raw"] <= 2
                ):
                    return {"status": "incomplete_lookback"}
            recent = [
                s for s in target_shots if raw - WINDOW <= s["raw"] <= raw and s["tick"] <= tick
            ]
            if any(s["source_id"] is None for s in recent):
                return {**result, "status": "unknown_competing_source"}
            result["competing_launches"] = sum(s["source_id"] != hero["id"] for s in recent)
            if sum(s["source_id"] == hero["id"] for s in recent) != 1:
                return {**result, "status": "ambiguous_same_source_launches"}
            if result["status"] == "paired":
                result.update(
                    observed_s=elapsed / TICK_RATE,
                    lower_s=(last_raw - shot["raw"]) / TICK_RATE,
                    death_tick=tick,
                )
            return result
        last_raw, last_tick = raw, tick
    return {"status": "capture_ended"}


def observe(evidence):
    """Return every recognized member of the declared launch population and its status."""
    binding = evidence.get("binding")
    if (
        binding is not None
        and binding["split"] != "development"
        and (
            binding["split"] != "validation"
            or binding.get("protocol_sha256") != VALIDATION_PROTOCOL
        )
    ):
        raise ValueError("Expected development data or the registered follow-up validation cohort")
    if not math.isclose(evidence["interval_s"], 1 / TICK_RATE, abs_tol=1e-6):
        raise ValueError("Expected a 30 Hz native clock")
    packets, frames = evidence["packets"], evidence["heroes"]
    frame_ticks = [f["tick"] for f in frames]
    indexes = {p["tick"]: i for i, p in enumerate(packets)}
    credits = {(d["target_id"], d["death_tick"]): d for d in evidence["credit"]["deaths"]}
    if len(indexes) != len(packets) or len(credits) != len(evidence["credit"]["deaths"]):
        raise ValueError("Repeated timing or credit identity")
    launches = [
        s
        for s in evidence["attacks"]
        if s["kind"] == "projectile" and s["raw"] is not None and s["target_class"] in CREEPS
    ]
    by_target = defaultdict(list)
    for shot in launches:
        by_target[shot["target_id"]].append(shot)
    result, excluded = [], Counter()
    for s in launches:
        if not 0 <= s["raw"] * evidence["interval_s"] - evidence["start_s"] < 600:
            continue
        if (
            s["source_team"] not in (2, 3)
            or s["source_team"] not in s["visible_to"]
            or (s["target_team"] != 5 - s["source_team"])
        ):
            continue
        j = bisect_left(frame_ticks, s["tick"]) - 1
        if j < 0 or not 0 <= s["raw"] - frames[j]["raw"] <= 6:
            excluded["no_prior_hero_frame"] += 1
            continue
        heroes = [
            h
            for h in frames[j]["heroes"]
            if h["id"] == s["source_id"]
            and h["human"] is True
            and h["team"] == s["source_team"]
            and h["ranged"] is True
            and h["alive"] is True
        ]
        if len(heroes) != 1:
            excluded["not_confirmed_ranged_primary_hero"] += 1
            continue
        h = heroes[0]
        distance, speed = s["distance"], s["speed"]
        pred = None
        if (
            type(distance) in (int, float)
            and math.isfinite(distance)
            and distance >= 0
            and type(speed) in (int, float)
            and math.isfinite(speed)
            and speed > 0
        ):
            pred = distance / speed
        row = {
            "launch_id": s["launch_id"],
            "tick": s["tick"],
            "raw": s["raw"],
            "source_id": s["source_id"],
            "target_id": s["target_id"],
            "carry": h["carry"],
            "competing_launches": None,
            "distance": distance,
            "speed": speed,
            "predicted_s": pred,
            "observed_s": None,
            "lower_s": None,
            "status": "missing_launch_packet",
        }
        if s["tick"] in indexes:
            row.update(_pair(packets, indexes[s["tick"]], s, h, by_target[s["target_id"]], credits))
        result.append(row)
    paired = [r["target_id"] for r in result if r["status"] == "paired"]
    if len(set(paired)) != len(paired):
        raise ValueError("Credited death was assigned to multiple launches")
    return {
        "match_id": evidence["identity"]["match_id"],
        "excluded": dict(excluded),
        "shots": result,
    }


def _errors(predictions, measured):
    signed = [p - y for p, y in zip(predictions, measured, strict=True)]
    absolute = sorted(map(abs, signed))
    return {
        "mae_s": mean(absolute),
        "p90_s": absolute[math.ceil(0.9 * len(absolute)) - 1],
        "mean_signed_error_s": mean(signed),
    }


def _scored(observation):
    return [
        r for r in observation["shots"] if r["status"] == "paired" and r["predicted_s"] is not None
    ]


def _validate_match_ids(games):
    if any(
        type(mid) is not int or mid <= 0 or game["match_id"] != mid for mid, game in games.items()
    ):
        raise ValueError("Match key does not match its evidence identity")


def fit(games):
    """Fit two scalar parameters with equal weight for every contributing training match."""
    _validate_match_ids(games)
    ids = sorted(games)
    bias, constant = [], []
    for mid in ids:
        rows = _scored(games[mid])
        if rows:
            bias.append(median(r["observed_s"] - r["predicted_s"] for r in rows))
            constant.append(median(r["observed_s"] for r in rows))
    return {
        "schema": "carry-arrival-calibration/1",
        "train_ids": ids,
        "scored_matches": len(bias),
        "bias_s": median(bias) if bias else None,
        "constant_s": median(constant) if constant else None,
    }


GROUPS = ("all", "carry", "competition", "no_competition")


def summarize(observation, frozen):
    """Apply frozen parameters on a disjoint match. Competition is a post-hoc subgroup."""
    mid = observation["match_id"]
    if mid in frozen["train_ids"]:
        raise ValueError("Cannot score a training match as held out")
    if frozen["schema"] != "carry-arrival-calibration/1":
        raise ValueError("Unexpected arrival model schema")
    groups = {group: [] for group in GROUPS}
    for row in observation["shots"]:
        groups["all"].append(row)
        if row["carry"] is True:
            groups["carry"].append(row)
        if row["competing_launches"] is not None:
            groups["competition" if row["competing_launches"] else "no_competition"].append(row)

    summaries = {}
    for group, population in groups.items():
        rows = [r for r in population if r["status"] == "paired" and r["predicted_s"] is not None]
        metrics = {}
        if rows:
            base = [r["predicted_s"] for r in rows]
            actual = [r["observed_s"] for r in rows]
            metrics["raw"] = _errors(base, actual)
            if frozen["bias_s"] is not None and frozen["constant_s"] is not None:
                metrics["corrected"] = _errors([max(0, p + frozen["bias_s"]) for p in base], actual)
                metrics["constant"] = _errors([frozen["constant_s"]] * len(rows), actual)
        summaries[group] = {
            "launches": len(population),
            "n": len(rows),
            "statuses": dict(Counter(r["status"] for r in population)),
            "metrics": metrics,
        }
    return {"match_id": mid, "groups": summaries}


def macro(by_match):
    """Compare models on common measurable matches, including those below support floors."""
    _validate_match_ids(by_match)
    by_group = {}
    for group in GROUPS:
        rows = [s["groups"][group] for s in by_match.values()]
        measured = [r["metrics"] for r in rows if "corrected" in r["metrics"]]
        metrics = {
            model: {key: mean(v[model][key] for v in measured) for key in measured[0][model]}
            for model in (measured[0] if measured else {})
        }
        statuses = Counter()
        for row in rows:
            statuses.update(row["statuses"])
        by_group[group] = {
            "statuses": dict(statuses),
            "n": sum(r["n"] for r in rows),
            "launches": sum(r["launches"] for r in rows),
            "scored_matches": len(measured),
            "metrics": metrics,
            **{
                "corrected_mae_wins_over_" + baseline: sum(
                    v["corrected"]["mae_s"] < v[baseline]["mae_s"] for v in measured
                )
                for baseline in ("raw", "constant")
            },
        }
    return {"groups": by_group}


def evaluate(matches):
    """Convenience five-fold driver using the same fit, summarize and macro as validation."""
    ordered = sorted(matches, key=lambda m: m["match_id"])
    games = {m["match_id"]: m for m in ordered}
    if len(games) != len(ordered):
        raise ValueError("Duplicate development match")
    held, summaries = {key: [] for key in GROUPS}, {}
    for fold in range(5):
        training = {mid: games[mid] for i, mid in enumerate(games) if i % 5 != fold}
        frozen = fit(training)
        for i, (mid, game) in enumerate(games.items()):
            if i % 5 != fold:
                continue
            summary = summarize(game, frozen)
            summaries[mid] = summary
            for key, data in summary["groups"].items():
                held[key].append({"match_id": mid, "fold": fold, **frozen, **data})
    result = macro(summaries)
    for key, rows in held.items():
        group = result["groups"][key]
        group.update(matches=sorted(rows, key=lambda r: r["match_id"]), macro=group["metrics"])
    return result
