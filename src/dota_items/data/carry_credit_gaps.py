"""Diagnose missing half-second last hits without changing any label or forecast.

The fixed high group is selected only from the 003 projected V6 probabilities.
Death packets, nearby counters and receipts are separate, retrospective diagnostics.
"""

from collections import Counter, defaultdict

from . import carry_calibration as baseline
from . import carry_timing_models as models
from .carry_cumulative import HORIZONS, project
from .carry_outcomes import _life
from .carry_reliability import HIGH_THRESHOLD

NEARBY_TICKS = 2
_CROSSING = "death_interval_crosses_horizon"


def development_probabilities(games):
    """Replay the original five whole-match V6 outer folds with their original ordering."""
    if len(games) < 5 or any(
        row.get("split", "development") != "development" for rows in games.values() for row in rows
    ):
        raise ValueError("Expected five complete development folds")
    batches = models._prepare(games)
    folds = {mid: i % 5 for i, mid in enumerate(sorted(games))}
    result = {}
    for index in range(5):
        held = baseline._predict_excluded(batches, folds, {index})
        for mid, triples in held.items():
            result[mid] = [triple[1] for triple in triples]
    return result


def validation_probabilities(model, rows):
    """Apply the frozen 002 trees, then project all three probabilities before selecting 0.5 s."""
    if any(
        row["match_id"] in model["development_ids"]
        or row.get("split", "validation") != "validation"
        for row in rows
    ):
        raise ValueError("Validation must be disjoint from development")
    fields = ("match_id", "tick", "actor_id", "target_id", "ranged", "features")
    inputs = [{key: row[key] for key in fields} for row in rows]
    return [
        project([prediction[h]["v6"] for h in HORIZONS])[1]
        for prediction in models.predict(model, inputs)
    ]


def _diagnose(row, index, packets, receipts, changes):
    target = row["target_id"]
    form = "unknown" if row["ranged"] is None else "ranged" if row["ranged"] else "melee"
    info = {"form": form}
    reason = row["reasons"]["lh15"]
    # Do not attach an eventual death across a packet gap, missing target or uncertain pause.
    if reason != _CROSSING and row["labels"]["death"] != 1:
        return info
    start = packets[index]["raw"]
    for pos in range(index + 1, len(packets)):
        current = packets[pos]
        if _life(current["units"].get(target)) == "dead":
            break
    else:
        raise ValueError("Missing previously observed death packet")
    # previous_alive_tick in a receipt may denote a much earlier entity update.
    previous = packets[pos - 1]
    before, after = previous["raw"] - start, current["raw"] - start
    if _life(previous["units"].get(target)) != "alive" or (before < 15 < after) != (
        reason == _CROSSING
    ):
        raise ValueError("Inconsistent half-second death interval")
    info["interval"] = f"{before}..{after}"
    tick = current["tick"]
    receipt = receipts.get((target, tick))
    if receipt is None or receipt["death_raw_tick"] != current["raw"]:
        info["death_receipt"] = "missing" if receipt is None else "clock_mismatch"
        return info
    status = receipt["status"]
    slot = row["team"], row["slot"]
    actor = status
    if status == "confirmed":
        if receipt["credit_type"] == "player":
            actor = (
                "same_slot" if (receipt["hero_team"], receipt["slot"]) == slot else "different_slot"
            )
        else:
            actor = receipt["credit_type"]

    # Counter evidence is keyed to demo ticks; the interval above uses unpaused simulation ticks.
    nearby = [c for c in changes if abs(tick - c["tick"]) <= NEARBY_TICKS]
    own = [c for c in nearby if c["kind"] == "last_hit" and (c["team"], c["slot"]) == slot]
    nearby_types = [
        "own_lh" if c in own else "other_lh" if c["kind"] == "last_hit" else "deny" for c in nearby
    ]
    nearby_deaths = [t for _, t in receipts if abs(tick - t) <= NEARBY_TICKS]
    info.update(
        death_receipt=f"{status}:{receipt['reason']}",
        credited_actor=actor,
        event_types="+".join(sorted(s["signal"] for s in receipt["signals"])) or "none",
        nearby_counter_count=str(len(nearby)),
        nearby_counter_type="+".join(sorted(nearby_types)) or "none",
        own_counter_count=str(len(own)),
        own_counter_delta="+".join(str(c["delta"]) for c in own) or "none",
        counter_candidates="+".join(str(c["delta"]) for c in receipt["counter_evidence"]) or "none",
        same_tick_deaths_including_target=str(nearby_deaths.count(tick)),
        nearby_deaths_including_target=str(len(nearby_deaths)),
    )
    return info


def prepare(lane):
    """Return 004 candidate rows and small, aligned context for unknown labels only."""
    mid = lane["identity"]["match_id"]
    binding = lane.get("binding", {})
    if binding.get("match_id", mid) != mid:
        raise ValueError("Inconsistent credit match binding")
    packets, credit = lane["packets"], lane["credit"]
    positions = {p["tick"]: i for i, p in enumerate(packets)}
    if len(positions) != len(packets):
        raise ValueError("Repeated packet tick")
    rows = baseline.samples(lane)
    receipts = {(d["target_id"], d["death_tick"]): d for d in credit["deaths"]}
    context = {"match_id": mid, "unknown": {}}
    for row in rows:
        if "split" in binding:
            row["split"] = binding["split"]
        if row["labels"]["lh15"] is None:
            key = _key(row)
            context["unknown"][key] = (
                row["reasons"]["lh15"],
                _diagnose(
                    row, positions[row["tick"]], packets, receipts, credit["counter_changes"]
                ),
            )
    return rows, context


def _key(row):
    return row["tick"], row["actor_id"], row["target_id"]


def _counts(targets):
    """Count serial-bound entities inside one match before summing match totals."""
    counts = Counter(targets)
    return {
        "rows": counts.total(),
        "matches": int(bool(counts)),
        "targets": len(counts),
        "targets_with_multiple_rows": sum(n > 1 for n in counts.values()),
        "rows_on_repeated_targets": sum(n for n in counts.values() if n > 1),
        "target_observation_multiplicity": dict(Counter(map(str, counts.values()))),
    }


def _bounds(positive, unknown, total):
    return [positive / total, (positive + unknown) / total] if total else None


def summarize(rows, context, probabilities):
    """Select the same fixed high group regardless of eventual label or evidence availability."""
    mid = context["match_id"]
    seen, known = set(), set()
    high, unknown = [], []
    reasons = defaultdict(list)
    hist = defaultdict(lambda: defaultdict(Counter))
    missing = positive = 0
    for row, probability in zip(rows, probabilities, strict=True):
        key = _key(row)
        if row["match_id"] != mid or key in seen:
            raise ValueError("Mixed matches or repeated observation")
        seen.add(key)
        label = row["labels"]["lh15"]
        detail = context["unknown"].get(key)
        if (
            label not in (None, 0, 1)
            or (detail is None) != (label is not None)
            or (detail and detail[0] != row["reasons"]["lh15"])
        ):
            raise ValueError("Credit diagnostics and original labels disagree")
        if probability is None:
            missing += 1
            continue
        if type(probability) not in (int, float) or not 0 <= probability <= 1:
            raise ValueError("Invalid half-second probability")
        if probability < HIGH_THRESHOLD:
            continue
        target = row["target_id"]
        high.append(target)
        if label is not None:
            known.add(target)
            positive += int(label)
            continue
        unknown.append(target)
        reason, fields = detail
        reasons[reason].append(target)
        for name, value in fields.items():
            hist[reason][name][value] += 1
    if not seen.issuperset(context["unknown"]):
        raise ValueError("Unexpected unresolved credit evidence")
    return {
        "match_id": mid,
        "rows": len(rows),
        "missing_probability": missing,
        "all_high": {
            **_counts(high),
            "known": len(high) - len(unknown),
            "positive": positive,
            "frequency_bounds": _bounds(positive, len(unknown), len(high)),
        },
        "unknown": {
            **_counts(unknown),
            "targets_also_seen_among_known_high": len(known.intersection(unknown)),
        },
        "by_reason": {
            reason: {
                **_counts(targets),
                "diagnostics": {k: dict(v) for k, v in hist[reason].items()},
            }
            for reason, targets in reasons.items()
        },
    }


def _pool(summaries):
    result = _counts([])
    multiplicity = Counter()
    for section in summaries:
        multiplicity.update(section["target_observation_multiplicity"])
        for key in result.keys() - {"target_observation_multiplicity"}:
            result[key] += section[key]
    result["target_observation_multiplicity"] = dict(multiplicity)
    return result


def aggregate(by_match):
    """Pool frequencies by observation and sum per-game target counts without merging entities."""
    ids = set()
    reports = list(by_match.values())
    reasons = defaultdict(list)
    for key, report in by_match.items():
        mid = report["match_id"]
        if type(mid) is not int or mid <= 0 or str(mid) != str(key) or mid in ids:
            raise ValueError("Repeated or mismatched credit report")
        ids.add(mid)
        hi, gaps = report["all_high"], report["unknown"]
        if (
            hi["rows"] != hi["known"] + gaps["rows"]
            or hi["rows"] + report["missing_probability"] > report["rows"]
            or not 0 <= hi["positive"] <= hi["known"]
            or sum(r["rows"] for r in report["by_reason"].values()) != gaps["rows"]
        ):
            raise ValueError("Inconsistent credit totals")
        for reason, data in report["by_reason"].items():
            reasons[reason].append(data)
    details = {}
    for reason, group in reasons.items():
        fields = defaultdict(Counter)
        for stats in group:
            for name, counts in stats["diagnostics"].items():
                fields[name].update(counts)
        details[reason] = {
            **_pool(group),
            "diagnostics": {name: dict(counts) for name, counts in fields.items()},
        }
    high = _pool([r["all_high"] for r in reports])
    unknown = _pool([r["unknown"] for r in reports])
    positive = sum(r["all_high"]["positive"] for r in reports)
    high.update(
        known=high["rows"] - unknown["rows"],
        positive=positive,
        frequency_bounds=_bounds(positive, unknown["rows"], high["rows"]),
    )
    unknown["targets_also_seen_among_known_high"] = sum(
        r["unknown"]["targets_also_seen_among_known_high"] for r in reports
    )
    return {
        "rows": sum(r["rows"] for r in reports),
        "missing_probability": sum(r["missing_probability"] for r in reports),
        "all_high": high,
        "unknown": unknown,
        "by_reason": details,
    }
