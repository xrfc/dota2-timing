"""Join registered ranged attacks to independently described replay endpoints.

Schema 1 has no damage event that carries the ordinary projectile's identity. A
positive damage proxy requires independent entity and combat evidence. A credited
death remains the 003 endpoint. Neither measurement establishes physical impact.
"""

import math
from bisect import bisect_right
from collections import Counter, defaultdict
from itertools import pairwise
from statistics import mean

from . import carry_arrival as arrival
from .carry_outcomes import _life

ENDPOINTS = ("explicit_hit", "damage_proxy", "credited_death")
GROUPS = ("all", "carry", "competition", "no_competition", "unknown_competition")
WINDOW = arrival.WINDOW
MARGIN = 2
OLD_PROTOCOL = "3c5f82894f670b04808d392897d1f2366ec55669ac8f7ea4d1c3848d8074669f"


class _Packets:
    def __init__(self, packets):
        self.rows = packets
        self.raw = [p["raw"] for p in packets]
        self.index = {p["tick"]: i for i, p in enumerate(packets)}
        self.breaks = [0]
        for a, b in pairwise(packets):
            if b["raw"] < a["raw"] or b["tick"] <= a["tick"]:
                raise ValueError("Unordered evidence packets")
            gap = b["tick"] - a["tick"] > 2 or b["raw"] - a["raw"] > 2
            self.breaks.append(self.breaks[-1] + gap)

    def covered(self, start, end, index):
        if not self.raw or self.raw[0] > start or self.raw[-1] < end:
            return False
        first = bisect_right(self.raw, start) - 1
        return self.breaks[index] == self.breaks[first]


def _validate_events(events):
    known = {
        "native_launch",
        "projectile_end",
        "projectile_dodge",
        "overhead",
        "entity_hurt",
        "combat_damage",
        "blood_impact",
        "unit_blood_impact",
    }
    if not isinstance(events, list) or len({e["event_id"] for e in events}) != len(events):
        raise ValueError("Invalid or repeated native event IDs")
    for event in events:
        if event["kind"] not in known:
            raise ValueError("Unreviewed native signal requires a contact adapter")
        # The current reader emits null record IDs, and only launch / destroy can
        # carry an ordinary projectile handle. New wire support warrants a new
        # semantic and namespace review, not a silent zero in the explicit-hit column.
        keys = {"attack_record_id", "attack_record"}
        if event["kind"] not in ("native_launch", "projectile_end"):
            keys.update(("projectile_handle", "projectile_id"))
        if any(
            mapping.get(k) is not None for mapping in (event, event.get("fields", {})) for k in keys
        ):
            raise ValueError("Unexpected native attack identity requires a contact adapter")


def _checked_population(evidence, native, validation_protocol):
    bound = evidence["binding"]
    if (
        native["schema"] != "carry-native-contact/1"
        or evidence["schema"] != "carry-lane-evidence/1"
    ):
        raise ValueError("Unexpected evidence schema")
    if (
        not bound.get("archive_sha256")
        or native["archive_sha256"] != bound["archive_sha256"]
        or native["identity"] != evidence["identity"]
        or bound["match_id"] != evidence["identity"]["match_id"]
        or native["interval_s"] != evidence["interval_s"]
        or native["start_s"] != evidence["start_s"]
    ):
        raise ValueError("Native and lane evidence identity, event IDs or clock mismatch")
    _validate_events(native["events"])
    if bound["split"] == "development":
        return arrival.observe(evidence)
    if (
        bound["split"] != "validation"
        or not validation_protocol
        or bound["protocol_sha256"] != validation_protocol
        or validation_protocol in {OLD_PROTOCOL, arrival.VALIDATION_PROTOCOL}
        or not bound.get("frozen_model_sha256")
    ):
        raise ValueError("Expected development or the explicitly registered new validation")
    # The caller has separately verified the new validation protocol and model. Reuse
    # the observation algorithm with its pure inputs; retain the original 004 binding.
    fields = ("identity", "interval_s", "start_s", "packets", "heroes", "attacks", "credit")
    return arrival.observe({name: evidence[name] for name in fields})


def _witness(event):
    if event["kind"] == "overhead" and event["alert_type"] == 18:
        return event.get("controller_hero_id"), event.get("controller_hero_name")
    if event["kind"] == "entity_hurt":
        return event.get("source_id"), event.get("source_name")
    return None, None


def _plain(log):
    return (
        log.get("damage_type") == 1
        and log.get("damage_category") == 1
        and log.get("has_inflictor") is False
        and log.get("spell_generated_attack") is not True
        and log.get("attacker_is_hero") is True
        and log.get("attacker_is_illusion") is False
        and log.get("damage_source_name") == log["source_name"]
    )


def _unmeasured(reason):
    return {"status": reason, "observed_s": None}


def _collect_events(events, interval):
    logs = defaultdict(list)
    witnesses = []
    for event in events:
        if event["kind"] == "combat_damage":
            wire = event.get("wire_s")
            if type(wire) in (int, float) and math.isfinite(wire):
                logs[event.get("source_name"), event.get("target_name")].append(event)
        elif event["kind"] == "entity_hurt" or (
            event["kind"] == "overhead" and event["alert_type"] == 18
        ):
            witnesses.append(event)

    by_pair, shared = defaultdict(list), Counter()
    for event in witnesses:
        source, name = _witness(event)
        raw, target_name = event.get("raw"), event.get("target_name")
        nearby = []
        if type(raw) is int and name and target_name:
            nearby = [
                c for c in logs[name, target_name] if abs(c["wire_s"] / interval - raw) <= MARGIN
            ]
            for log in nearby:
                shared[log["event_id"]] += 1
        if source and event.get("target_id") and type(raw) is int:
            by_pair[source, event["target_id"]].append((event, nearby))
    return by_pair, shared


def _delta_detail(before, after, amount):
    if type(amount) is not int or amount <= 0:
        return "missing_or_nonpositive_amount"
    drop = before["hp"] - after["hp"]
    if _life(after) == "dead":
        return "death_overkill" if amount > drop else "death_alert_below_hp_drop"
    if drop <= 0:
        return "alive_no_hp_change" if drop == 0 else "alive_hp_increased"
    return "alive_delta_diff_1" if abs(amount - drop) == 1 else "alive_delta_diff_gt_1"


def _proxy(shot, event, nearby, shared, same_target, unresolved_target, interrupted, packets):
    tick, raw = event["tick"], event["raw"]
    i = packets.index.get(tick)
    j = packets.index.get(shot["tick"])
    if (
        i is None
        or j is None
        or not 0 < j < i
        or packets.raw[i] != raw
        or packets.raw[j] != shot["raw"]
    ):
        return _unmeasured("missing_or_unordered_packet")
    if packets.raw[i - 1] >= raw or packets.raw[j - 1] >= shot["raw"]:
        return _unmeasured("unresolved_pause_order")
    if not packets.covered(raw - WINDOW, raw, i):
        return _unmeasured("incomplete_lookback")
    if any(shot["tick"] <= t <= tick for t in interrupted):
        return _unmeasured("projectile_retired_or_target_dodged")
    if event["kind"] == "entity_hurt" and (
        event.get("inflictor_id") is not None
        or (event.get("fields", {}).get("entindex_inflictor") or 0) > 0
    ):
        return _unmeasured("hurt_event_has_inflictor")
    target = shot["target_id"]
    launch_unit = packets.rows[j]["units"].get(target)
    if _life(launch_unit) != "alive":
        return _unmeasured("target_not_alive_at_launch")
    # Require an unbroken target identity up to the packet immediately before the witness.
    if any(_life(p["units"].get(target)) != "alive" for p in packets.rows[j:i]):
        return _unmeasured("target_missing_or_not_alive_before_damage")
    before = packets.rows[i - 1]["units"][target]
    after = packets.rows[i]["units"].get(target)
    if _life(after) not in ("alive", "dead"):
        return _unmeasured("target_missing_at_damage")
    amount = event.get("amount")
    # Legacy entity_hurt encodes the amount as float. Never round fractional damage.
    if event["kind"] == "entity_hurt" and type(amount) is float and amount.is_integer():
        amount = int(amount)
    if type(amount) is not int or amount <= 0 or before["hp"] - after["hp"] != amount:
        return {
            **_unmeasured("target_hp_delta_disagrees"),
            "detail": _delta_detail(before, after, amount),
        }

    def in_lookback(s):
        return raw - WINDOW <= s["raw"] <= raw and s["tick"] <= tick

    if any(in_lookback(s) for s in unresolved_target):
        return _unmeasured("unresolved_competing_target")
    recent = [s for s in same_target if in_lookback(s)]
    if any(not s["source_id"] for s in recent):
        return _unmeasured("unknown_competing_source")
    if sum(s["source_id"] == shot["source_id"] for s in recent) != 1:
        return _unmeasured("ambiguous_same_source_launches")
    if len(nearby) != 1:
        return _unmeasured("multiple_clock_matched_logs" if nearby else "no_clock_matched_log")
    [log] = nearby
    if type(log.get("raw")) is not int:
        return _unmeasured("missing_combat_reception_clock")
    if log["raw"] < shot["raw"] or log["tick"] < shot["tick"]:
        return _unmeasured("combat_reception_precedes_launch")
    team = before.get("team")
    if (
        team not in (2, 3)
        or team != launch_unit.get("team")
        or log.get("attacker_team") not in (None, 5 - team)
        or log.get("target_team") not in (None, team)
        or log.get("target_is_hero") is True
        or log.get("target_is_illusion") is True
    ):
        return _unmeasured("conflicting_damage_identity")
    if shared[log["event_id"]] != 1:
        return _unmeasured("combat_log_shared_between_witnesses")
    if not _plain(log):
        return _unmeasured("not_corroborated_as_ordinary_physical_damage")
    if log.get("amount") != amount or (
        log.get("health") is not None and log["health"] != after["hp"]
    ):
        return _unmeasured("combat_amount_or_remaining_hp_disagrees")
    return {
        "status": "paired",
        "observed_s": (raw - shot["raw"]) / arrival.TICK_RATE,
        "lower_s": (packets.raw[i - 1] - shot["raw"]) / arrival.TICK_RATE,
        "tick": tick,
        "raw": raw,
        "witness_id": event["event_id"],
        "witness_kind": event["kind"],
        "combat_id": log["event_id"],
        "combat_wire_s": log["wire_s"],
        "hp_before": before["hp"],
        "hp_after": after["hp"],
        "amount": amount,
        "competing_launches_in_lookback": sum(s["source_id"] != shot["source_id"] for s in recent),
    }


def _competition(shot, candidates, unresolved, packets):
    # Launch-time context, independent of all future endpoints. Include same-packet
    # launches because the replay supplies no within-packet ordering for this comparison.
    recent = [
        s
        for s in candidates
        if shot["raw"] - WINDOW <= s["raw"] <= shot["raw"] and s["tick"] <= shot["tick"]
    ]
    if any(s["source_id"] and s["source_id"] != shot["source_id"] for s in recent):
        return "competition"
    i = packets.index.get(shot["tick"])
    if (
        i is None
        or packets.raw[i] != shot["raw"]
        or not packets.covered(shot["raw"] - WINDOW, shot["raw"], i)
        or any(not s["source_id"] for s in recent)
        or any(
            s["tick"] <= shot["tick"] and 0 <= shot["raw"] - s["raw"] <= WINDOW for s in unresolved
        )
    ):
        return "unknown_competition"
    return "no_competition"


def observe(evidence, native, *, validation_protocol=None):
    """Retain all 003-eligible launches; measure each endpoint independently."""
    population = _checked_population(evidence, native, validation_protocol)
    packets = _Packets(evidence["packets"])
    witnesses, shared = _collect_events(native["events"], evidence["interval_s"])
    launches, unresolved = defaultdict(list), defaultdict(list)
    retired, dodged = defaultdict(list), defaultdict(list)
    for attack in evidence["attacks"]:
        if attack["kind"] in ("projectile_reuse", "projectile_end"):
            retired[attack["launch_id"]].append(attack["tick"])
        elif attack["kind"] == "projectile_dodge":
            dodged[attack["target_id"]].append(attack["tick"])
        if attack["kind"] != "projectile" or attack["raw"] is None:
            continue
        launches[attack["target_id"]].append(attack)
        if attack["target_id"] is None:
            unresolved[attack["source_id"]].append(attack)
    shots = []
    mismatch_by_witness = {}
    for row in population["shots"]:
        same_target = launches[row["target_id"]]
        missing_target = unresolved[row["source_id"]] + unresolved[None]
        interrupted = retired[row["launch_id"]] + dodged[row["target_id"]]
        possible = []
        for event, nearby in witnesses[row["source_id"], row["target_id"]]:
            if not 0 < event["raw"] - row["raw"] <= WINDOW:
                continue
            probe = _proxy(
                row, event, nearby, shared, same_target, missing_target, interrupted, packets
            )
            possible.append({**probe, "witness_id": event["event_id"]})
            if probe["status"] == "target_hp_delta_disagrees":
                mismatch_by_witness[event["event_id"]] = probe["detail"]
        supported = [p for p in possible if p["status"] == "paired"]
        if len(supported) == 1:
            proxy = supported[0]
        elif supported:
            proxy = _unmeasured("multiple_supported_damage_endpoints")
        elif possible and len({p["status"] for p in possible}) == 1:
            proxy = _unmeasured(possible[0]["status"])
        else:
            proxy = _unmeasured(
                "multiple_rejection_reasons" if possible else "no_source_target_damage_witness"
            )
        credited = {
            "status": row["status"],
            "observed_s": row["observed_s"],
            "lower_s": row["lower_s"],
        }
        if row["status"] == "paired":
            credited["tick"] = row["death_tick"]
        shots.append(
            {
                **{
                    k: row[k]
                    for k in (
                        "launch_id",
                        "tick",
                        "raw",
                        "source_id",
                        "target_id",
                        "distance",
                        "speed",
                        "predicted_s",
                        "carry",
                    )
                },
                "competition": _competition(row, same_target, launches[None], packets),
                "proxy_candidates": possible,
                "endpoints": {
                    "explicit_hit": _unmeasured("no_projectile_identity_on_confirmed_damage"),
                    "damage_proxy": proxy,
                    "credited_death": credited,
                },
            }
        )
    if len({s["launch_id"] for s in shots}) != len(shots):
        raise ValueError("Duplicate eligible launch identity")
    paired_ids = [
        s["endpoints"]["damage_proxy"]["witness_id"]
        for s in shots
        if s["endpoints"]["damage_proxy"]["status"] == "paired"
    ]
    if len(set(paired_ids)) != len(paired_ids):
        raise ValueError("A damage witness was reused for multiple launches")
    return {
        "match_id": population["match_id"],
        "binding": evidence["binding"],
        "extractor_sha256": native["extractor_sha256"],
        "excluded": population["excluded"],
        "native_event_counts": dict(Counter(e["kind"] for e in native["events"])),
        "delta_mismatches": dict(Counter(mismatch_by_witness.values())),
        "shots": shots,
    }


def _summary(shots, endpoint, correction):
    statuses = Counter(s["endpoints"][endpoint]["status"] for s in shots)
    rows = [
        s
        for s in shots
        if s["endpoints"][endpoint]["status"] == "paired" and s["predicted_s"] is not None
    ]
    observed = [s["endpoints"][endpoint]["observed_s"] for s in rows]
    raw = [s["predicted_s"] for s in rows]
    metrics = {}
    if rows:
        metrics["raw"] = arrival._errors(raw, observed)
        if correction is not None:
            metrics["corrected"] = arrival._errors(
                [max(0.0, v + correction) for v in raw], observed
            )
    return {
        "launches": len(shots),
        "paired": statuses["paired"],
        "unknown": len(shots) - statuses["paired"],
        "scored": len(rows),
        "coverage": statuses["paired"] / len(shots) if shots else None,
        "statuses": dict(statuses),
        "metrics": metrics,
    }


def summarize(observation, frozen):
    """Apply the externally fitted 003 correction on a disjoint match, without refitting."""
    mid = observation["match_id"]
    if frozen["schema"] != "carry-arrival-calibration/1" or mid in frozen["train_ids"]:
        raise ValueError("Expected a held-out match and the registered 003 correction")
    correction = frozen["bias_s"]
    if correction is not None and not math.isfinite(correction):
        raise ValueError("Invalid frozen correction")
    groups = {key: [] for key in GROUPS}
    for shot in observation["shots"]:
        groups["all"].append(shot)
        if shot["carry"] is True:
            groups["carry"].append(shot)
        groups[shot["competition"]].append(shot)
    return {
        "match_id": mid,
        "delta_mismatches": observation["delta_mismatches"].copy(),
        "groups": {
            k: {"endpoints": {name: _summary(shots, name, correction) for name in ENDPOINTS}}
            for k, shots in groups.items()
        },
    }


def _aggregate(sections):
    totals = {k: sum(s[k] for s in sections) for k in ("launches", "paired", "unknown", "scored")}
    statuses = Counter()
    for section in sections:
        statuses.update(section["statuses"])
    paired = [s["metrics"] for s in sections if "corrected" in s["metrics"]]
    metrics = {
        model: {key: mean(m[model][key] for m in paired) for key in paired[0][model]}
        for model in (("raw", "corrected") if paired else ())
    }
    return {
        **totals,
        "coverage": totals["paired"] / totals["launches"] if totals["launches"] else None,
        "statuses": dict(statuses),
        "scored_matches": len(paired),
        "metrics": metrics,
        "corrected_mae_wins_over_raw": sum(
            m["corrected"]["mae_s"] < m["raw"]["mae_s"] for m in paired
        ),
        **{
            key + "_gain_s": metrics["raw"][key + "_s"] - metrics["corrected"][key + "_s"]
            if paired
            else None
            for key in ("mae", "p90")
        },
    }


def macro(by_match):
    """Equal weight per commonly measurable match; P90 is the mean of match P90s."""
    arrival._validate_match_ids(by_match)
    mismatches = Counter()
    for game in by_match.values():
        mismatches.update(game["delta_mismatches"])
    return {
        "delta_mismatches": dict(mismatches),
        "groups": {
            group: {
                "endpoints": {
                    name: _aggregate(
                        [m["groups"][group]["endpoints"][name] for m in by_match.values()]
                    )
                    for name in ENDPOINTS
                }
            }
            for group in GROUPS
        },
    }
