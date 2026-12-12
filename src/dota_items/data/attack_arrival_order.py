"""Conservative wind-up check for unordered messages in the frozen arrival review."""

from collections import defaultdict

from dota_items.data import attack_arrival as frozen

AMBIGUOUS_WINDUP = "锚点前同一 tick 的本人动画消息无法排定先后，可能仍在抬手。此时换令的影响未知。"


def _ambiguous_windup(native):
    """Only the last relevant tick can leave the attack pending at the anchor."""
    actor = native["actor_id"]
    pending = defaultdict(set)
    for event in native["events"]:
        tick = event["tick"]
        if tick >= native["anchor_tick"] or event.get("source_id") != actor:
            continue
        if frozen._is_attack_anim(event, actor):
            pending[tick].add(event["dt"] + event["castpoint"] > 0)
        elif event["kind"] == "animation_end":
            pending[tick].add(False)
    return bool(pending and len(pending[max(pending)]) > 1)


def analyze(anchor, native):
    """Keep the existing timing references, withholding a ruling on an ambiguous start."""
    result = frozen.analyze(anchor, native)
    if not _ambiguous_windup(native):
        return result

    here = next(f for f in native["frames"] if f["tick"] == native["anchor_tick"])
    # Ask the frozen rule about control alone. It takes precedence over any animation.
    if frozen._ongoing({**native, "events": []}, here):
        return result

    timeline = result["timeline"]
    mark = next(row for row in timeline if row["kind"] == "anchor")
    previous = result["ongoing_attack_or_control"] or ""
    mark["detail"] = mark["detail"].removesuffix(previous) + AMBIGUOUS_WINDUP

    # Replace both copies and move the untimed event out of the old arrival interval.
    arrival = frozen._unknown("arrival", "假设新起一刀的到达时间未知", AMBIGUOUS_WINDUP)
    timeline.remove(result["components"]["arrival"])
    timeline.append(arrival)
    result["components"]["arrival"] = arrival
    result.update(
        verdict="unknown",
        headline="现有证据不足以排定假设到达和死亡的先后",
        detail=AMBIGUOUS_WINDUP,
        ongoing_attack_or_control=AMBIGUOUS_WINDUP,
    )
    return result
