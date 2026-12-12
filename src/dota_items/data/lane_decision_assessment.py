"""Falsifiable, zero-fit claims about the next eight seconds of a carry's lane.

The rules compare currently visible distances and extrapolate the most recent
two seconds. They describe expectations about the recorded continuation, without
assuming the chosen move or attributing the result to a particular move.
"""

import hashlib
import json
import math
from collections import Counter, defaultdict

VERSION = "opening-lane-assessment/1"
WINDOW = 8
LOOKBACK = 2
CLAIMS = {
    "farm": "本人补刀数增加",
    "pressure": "本人对队友身旁的这名对手造成可核实的伤害",
    "partner_alive": "窗末同路队友存活",
    "self_alive": "窗末本人存活",
    "separation": "窗末队友与这名对手的距离大于决策秒",
}
# Fixed before opening future evidence. Baseline means farm, expect no verified
# pressure, both allies live and the gap does not increase. These are guesses
# and use the exact same scorable cases as the corresponding rule.
BASELINE = {
    "farm": True,
    "pressure": False,
    "partner_alive": True,
    "self_alive": True,
    "separation": False,
}
RULES = {
    "farm": "当前本人距观察兵不超过距这名对手，预期窗口内至少增加一个补刀。",
    "pressure": "本人和这名对手的距离比两秒前缩短，预期本人将在窗口内对其造成可核实的伤害。",
    "partner_alive": "将队友过去两秒的净生命变化速度延续八秒，外推生命仍大于零时预期窗末存活。",
    "self_alive": "将本人过去两秒的净生命变化速度延续八秒，外推生命仍大于零时预期窗末存活。",
    "separation": "队友与这名对手过去两秒的距离已经拉开，预期八秒末的距离比现在更大。",
}


def _digest(value):
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _unit(frame, kind, name):
    found = [unit for unit in frame.get(kind, ()) if unit["id"] == name]
    if len(found) > 1:
        raise ValueError("duplicate visible unit")
    return found[0] if found else {}


def _distance(a, b):
    coords = [a.get("x"), a.get("y"), b.get("x"), b.get("y")]
    return math.dist(coords[:2], coords[2:]) if all(map(_number, coords)) else None


def _show(value):
    return f"{value:.0f}" if _number(value) else "未知"


def _compare(a, b, op):
    return op(a, b) if _number(a) and _number(b) else None


def _survival(current, prior):
    now, then = current.get("hp"), prior.get("hp")
    if not (_number(now) and _number(then)) or min(now, then) < 0:
        return None, "缺少本人方视角的两次生命读数。"
    projection = now + (now - then) * WINDOW / LOOKBACK
    return (
        projection > 0,
        f"两秒前生命 {_show(then)}，当前 {_show(now)}，按净变化外推至窗末为 {_show(projection)}。",
    )


def _net_reach(state, distance):
    # Only this ground-targeted cover spell has an explicitly bound range here.
    # A cast towards a visible opponent does not establish its eventual landing.
    skills = state.get("abilities")
    if not isinstance(skills, list):
        return None, "缺少当秒技能槽。"
    net = next((s for s in skills if s.get("name") == "medusa_gorgon_grasp"), None)
    if net is None:
        return None, "没有已核定射程的封路技能。"
    status = [
        net.get("level"),
        net.get("cd"),
        net.get("mana_cost"),
        state.get("mana"),
        net.get("base_cast_range"),
        distance,
    ]
    if (
        not all(map(_number, status))
        or type(net.get("hidden")) is not bool
        or type(net.get("activated")) is not bool
    ):
        return None, "箭网的学习、冷却、蓝量、激活状态或基础施法距离缺证。"
    level, cd, cost, mana, reach, gap = status
    if min(cd, cost, mana, gap) < 0 or reach <= 0:
        return None, "箭网状态或施法距离缺证。"
    ready = level > 0 and not net["hidden"] and net["activated"] and cd == 0 and mana >= cost
    return ready and gap <= reach, (
        f"箭网等级 {_show(level)}，冷却 {_show(cd)} 秒，"
        f"当前蓝量 {_show(mana)}，耗蓝 {_show(cost)}，"
        f"基础施法距离 {_show(reach)}，距对手 {_show(gap)}。"
    )


def _row(key, label, status, text):
    return {"key": key, "label": label, "status": status, "text": text}


def _plans(state, creep_dist, enemy_dist):
    reach = state.get("attack_range")
    if (
        state.get("attack_range_basis") != "build_6999_hero_base"
        or not _number(reach)
        or reach <= 0
    ):
        reach = None
    farm_reach = _compare(creep_dist, reach, lambda a, b: a <= b)
    hit_reach = _compare(enemy_dist, reach, lambda a, b: a <= b)
    net_reach, net_detail = _net_reach(state, enemy_dist)
    dual = farm_reach is True and (hit_reach is True or net_reach is True)
    reach_detail = (
        f"距观察兵 {_show(creep_dist)}，距对手 {_show(enemy_dist)}，"
        f"该英雄基础普攻距离 {_show(reach)}。"
    )
    farm_status = "unknown" if farm_reach is None else "available" if farm_reach else "conditional"
    cover_status = (
        "available"
        if net_reach or hit_reach
        else ("unknown" if net_reach is None and hit_reach is None else "conditional")
    )
    combo_status = (
        "available"
        if dual
        else ("unknown" if farm_status == "unknown" or cover_status == "unknown" else "conditional")
    )
    plans = [
        _row(
            "farm",
            "保留补刀位置",
            farm_status,
            reach_detail
            + (
                "从当前位置可按基础射程准备出手，仍需等到致死血量。"
                if farm_reach
                else "如被迫走位，等重新够得到兵再判断这一刀。"
            ),
        ),
        _row(
            "cover",
            "从兵旁掩护同路队友",
            cover_status,
            net_detail
            + (
                "可先朝对手接近队友的方向放箭网，能否命中取决于施法点与对手移动。"
                if net_reach
                else "对手处在基础普攻距离内，可以考虑点人。"
                if hit_reach
                else "需要确认实际施法范围、方向或靠近的代价。"
            ),
        ),
        _row(
            "dual",
            "先掩护，留在兵旁准备补刀",
            combo_status,
            reach_detail
            + (
                "两项目标的基础距离都够，可以安排先后手。兵何时可补、转身和出手耗时仍需判断。"
                if dual
                else "需要确认能否在兵死前完成掩护并回到可补位置。"
            ),
        ),
        _row(
            "self",
            "停止追击并保留退路",
            "conditional",
            "可以放弃向前追击。退路上的未见对手、控制及之后的伤害仍可能改变结果。",
        ),
    ]
    return plans, dual, net_reach is True


def freeze_decision(case, before):
    """Freeze a deterministic player-facing assessment using decision-time inputs only."""
    case_id, t = case["id"], case["t"]
    if (
        before.get("id") != case_id
        or before.get("t") != t
        or type(t) is not int
        or not 0 <= t < 600 - WINDOW
    ):
        raise ValueError("predecision identity or second mismatch")
    case_fields = {
        "id",
        "t",
        "team",
        "lane",
        "actor",
        "partner",
        "opponent",
        "target",
        "actor_lh",
        "partner_lh",
        "frames",
    }
    before_fields = {"id", "t", "tick", "actor_state", "partner_state", "opponent_state", "gap"}
    if set(case) - case_fields or set(before) - before_fields:
        raise ValueError("future evidence in predecision input")
    frames = {}
    for frame in case["frames"]:
        second = frame["t"]
        if type(second) is not int or second > t or second in frames:
            raise ValueError("future or duplicate predecision snapshot")
        frames[second] = frame
    if t not in frames:
        raise ValueError("decision snapshot required")
    actor, partner, enemy = (case[name] for name in ("actor", "partner", "opponent"))
    for role in ("actor", "partner", "opponent"):
        hero = (before.get(role + "_state") or {}).get("hero")
        if hero is not None and hero != case[role]:
            raise ValueError("predecision hero identity mismatch")
    if len({actor, partner, enemy}) != 3:
        raise ValueError("decision hero identities must be distinct")
    current, prior = frames[t], frames.get(t - LOOKBACK, {})
    now = [_unit(current, "heroes", name) for name in (actor, partner, enemy)]
    then = [_unit(prior, "heroes", name) for name in (actor, partner, enemy)]
    creep_dist = _distance(now[0], _unit(current, "creeps", case["target"]))
    enemy_dist, old_enemy_dist = _distance(now[0], now[2]), _distance(then[0], then[2])
    gap, old_gap = _distance(now[1], now[2]), _distance(then[1], then[2])
    evidence = {
        "farm": (
            _compare(creep_dist, enemy_dist, lambda a, b: a <= b),
            f"距观察兵 {_show(creep_dist)}，距这名对手 {_show(enemy_dist)}。",
        ),
        "pressure": (
            _compare(enemy_dist, old_enemy_dist, lambda a, b: a < b),
            f"距这名对手从 {_show(old_enemy_dist)} 变为 {_show(enemy_dist)}。",
        ),
        "partner_alive": _survival(now[1], then[1]),
        "self_alive": _survival(now[0], then[0]),
        "separation": (
            _compare(gap, old_gap, lambda a, b: a > b),
            f"队友与这名对手的可见距离从 {_show(old_gap)} 变为 {_show(gap)}。",
        ),
    }
    plans, dual, net_available = _plans(before.get("actor_state") or {}, creep_dist, enemy_dist)
    if evidence["self_alive"][0] is False:
        focus = (
            "self_alive",
            "眼前先保自己",
            "本人生命按最近两秒净变化外推将见底，核对本人窗末存活。",
        )
    elif evidence["partner_alive"][0] is False:
        focus = (
            "cover_goal",
            "队友能否活着拉开距离",
            "队友生命按最近两秒净变化外推将见底，核对其存活和间距。",
        )
    elif dual:
        focus = (
            "dual_goal",
            "能否在补刀和压制上都有记录",
            "当前位置有两项目标的距离依据，核对补刀和对这名敌人的伤害。",
        )
    elif evidence["farm"][0] is True:
        focus = ("farm", "能否保住补刀机会", "观察兵相比敌人更接近或同距，核对本人补刀数是否增加。")
    elif evidence["farm"][0] is False:
        focus = (
            "pressure",
            "能否给到近处对手压力",
            "这名对手比观察兵更近，核对本人对其造成的伤害。",
        )
    else:
        focus = ("undetermined", "当前缺证", "缺少比较当前目标所需的可见位置。")
    focus_action = {
        "self_alive": None,
        "cover_goal": "grasp" if net_available else "pressure",
        "dual_goal": "grasp_then_farm" if net_available else "damage_then_farm",
        "farm": "farm",
        "pressure": "pressure",
        "undetermined": None,
    }[focus[0]]
    result = {
        "id": case_id,
        "match": str(case_id).split("-")[0],
        "t": t,
        "end": t + WINDOW,
        "version": VERSION,
        "actor": actor,
        "partner": partner,
        "opponent": enemy,
        "gap": gap,
        "net_in_slots": any(
            s.get("name") == "medusa_gorgon_grasp"
            for s in (before.get("actor_state") or {}).get("abilities") or []
        ),
        "plans": plans,
        "focus": {
            **dict(zip(("key", "label", "text"), focus, strict=True)),
            "action_key": focus_action,
        },
        "claims": [
            {
                "key": k,
                "label": label,
                "expected": evidence[k][0],
                "baseline": BASELINE[k],
                "text": RULES[k] + evidence[k][1],
            }
            for k, label in CLAIMS.items()
        ],
        "source_sha256": {"case": _digest(case), "before": _digest(before)},
    }
    return {**result, "fingerprint": _digest(result)}


def _validate_after(assessment, reveal, after):
    identity = assessment["id"], assessment["t"], assessment["end"]
    for record in (reveal, after):
        if tuple(record.get(k) for k in ("id", "start", "end")) != identity:
            raise ValueError("follow-up anchor does not match assessment")
    for role in ("actor", "partner", "opponent"):
        state = after.get(role + "_state") or {}
        if "hero" in state and state["hero"] != assessment[role]:
            raise ValueError("follow-up hero identity mismatch")
    if after.get("last_hits") != reveal.get("last_hits"):
        raise ValueError("last-hit sources disagree")
    if "damage" in after:
        tickless = [
            {k: e[k] for k in ("t", "attacker", "target", "value")} for e in after["damage"]
        ]
        if tickless != reveal["damage"] or after.get("damage_uncertain") != reveal.get(
            "damage_uncertain"
        ):
            raise ValueError("damage sources disagree")
    first, stop = after.get("start_tick"), after.get("end_tick")
    if type(first) is not int or type(stop) is not int or stop <= first:
        raise ValueError("invalid follow-up ticks")
    for event in [*after.get("damage", ()), *after.get("casts", ())]:
        if type(event.get("tick")) is not int or not first <= event["tick"] < stop:
            raise ValueError("event outside follow-up ticks")
    prior = first
    for counter in after.get("last_hit_increases", ()):
        if (
            type(counter.get("increase")) is not int
            or counter["increase"] <= 0
            or type(counter.get("from_tick")) is not int
            or type(counter.get("to_tick")) is not int
            or not prior <= counter["from_tick"] < counter["to_tick"] <= stop
        ):
            raise ValueError("invalid last-hit observation interval")
        prior = counter["to_tick"]
    change = after.get("last_hits")
    if change is not None and (type(change) is not int or change < 0):
        raise ValueError("invalid last-hit change")
    if change is not None and "last_hit_increases" in after:
        if sum(interval["increase"] for interval in after["last_hit_increases"]) != change:
            raise ValueError("last-hit intervals disagree with endpoint counter")
    gap = after.get("gap_start")
    if _number(gap) and _number(assessment["gap"]) and not math.isclose(gap, assessment["gap"]):
        raise ValueError("predecision distance disagrees with follow-up anchor")


def _alive(after, role):
    state = after.get(role + "_state") or {}
    alive = state.get("alive")
    if type(alive) is not bool:
        return None, "窗末缺少己方可见的生命状态。"
    life = "存活" if alive else "死亡"
    return alive, f"窗末可见生命状态为{life}，生命值 {_show(state.get('hp'))}。"


def _observations(assessment, reveal, after):
    actor, enemy = assessment["actor"], assessment["opponent"]
    count = reveal["last_hits"]
    increments = sum(interval["increase"] for interval in after.get("last_hit_increases", ()))
    if count is not None:
        farm = count > 0, f"本人窗口补刀数增加 {count}。补刀计数没有标出具体小兵。"
    elif increments:
        farm = True, f"中间可见帧至少增加 {increments} 个补刀，窗末累计值缺失。"
    else:
        farm = None, "窗末缺少本人补刀累计值，中间帧也未能证实补刀数增加。"
    hits = [
        e
        for e in reveal["damage"]
        if e["attacker"] == actor
        and e["target"] == enemy
        and _number(e.get("value"))
        and e["value"] > 0
    ]
    if hits:
        total_damage = sum(row["value"] for row in hits)
        pressure = (
            True,
            f"本人对这名对手有 {len(hits)} 条可归属的正伤害，共 {_show(total_damage)}。",
        )
    elif reveal.get("damage_window_known") is True and reveal.get("damage_uncertain") == 0:
        pressure = False, "完整窗口内没有检出本人对这名对手的正伤害。"
    else:
        pressure = None, "伤害窗口或事件归属有缺口，无法排除本人对这名对手造成了伤害。"
    gap = assessment["gap"]
    endpoint = after.get("gap_end")
    separation = _compare(endpoint, gap, lambda a, b: a > b)
    sep_text = f"决策秒距离 {_show(gap)}，窗末距离 {_show(endpoint)}。"
    if separation is None:
        sep_text += "两端均需有队友和对手的可见存活坐标。"
    return {
        "farm": farm,
        "pressure": pressure,
        "partner_alive": _alive(after, "partner"),
        "self_alive": _alive(after, "actor"),
        "separation": (separation, sep_text),
    }


def _joint(a, b):
    if a is False or b is False:
        return False
    return True if a is True and b is True else None


def _action(key, label, value, text):
    return _row(key, label, {True: "observed", False: "not_observed", None: "unknown"}[value], text)


def _ordered(events, event_seen, event_known, farm, after, label):
    counters = after.get("last_hit_increases", ())
    for event in events:
        for interval in counters:
            if event["tick"] < interval["from_tick"]:
                return True, (
                    f"{event['t']} 秒记录到{label}，随后 {interval['from_t']} 至"
                    f" {interval['to_t']} 秒间补刀数增加 {interval['increase']}。具体小兵缺证。"
                )
    if farm is False or event_seen is False:
        return False, f"窗口内至少一项没有检出可核实的记录（{label}、补刀增加）。"
    if (
        events
        and event_known
        and after.get("last_hits") is not None
        and counters
        and all(n["to_tick"] <= e["tick"] for e in events for n in counters)
    ):
        return False, f"观察到的补刀增加区间均已在{label}前结束。"
    return None, "缺少独立的顺序证据，或两种记录落在同一个采样间隔。"


def _actions(assessment, observed, after):
    actor, enemy = assessment["actor"], assessment["opponent"]
    casts = [e for e in after.get("casts", ()) if e["actor"] == actor]
    cast_known = after.get("casts_window_known") is True and after.get("casts_uncertain") == 0
    cast_seen = True if casts else False if cast_known else None
    nets = [e for e in casts if e["ability"] == "medusa_gorgon_grasp"]
    net_seen = True if nets else False if cast_known else None
    events = "，".join(f"{e['t']} 秒 {e['ability']}" for e in casts)
    cast_text = (
        f"本人施法记录为 {events}。记录没有落点、命中与意图。"
        if events
        else "窗口内没有检出可归属本人的施法。"
        if cast_known
        else "施法记录归属或覆盖不全。"
    )
    damage = [
        e
        for e in after.get("damage", ())
        if e["attacker"] == actor
        and e["target"] == enemy
        and _number(e.get("value"))
        and e["value"] > 0
    ]
    farm, farm_text = observed["farm"]
    pressure, pressure_text = observed["pressure"]
    actions = [
        _action("farm", "本人补刀数增加", farm, farm_text),
        _action("pressure", "本人对这名敌人造成伤害", pressure, pressure_text),
        _action("cast", "本人施法", cast_seen, cast_text),
    ]
    skill_known = assessment["net_in_slots"]
    if skill_known:
        net_detail = {
            True: "检出本人施放箭网。录像事件没有给出施法落点、能否封路或命中。",
            False: "在有完整归属的窗口内没有检出本人施放箭网。",
            None: "缺少可归属的本人箭网记录，施法来源仍有缺口。",
        }[net_seen]
        actions.append(_action("grasp", "本人施放箭网", net_seen, net_detail))
    probes = [
        ("cast_then_farm", "本人施法", casts, cast_seen, cast_known),
        (
            "damage_then_farm",
            "本人对这名敌人造成伤害",
            damage,
            pressure,
            after.get("damage_uncertain") == 0 and pressure is not None,
        ),
    ]
    if skill_known:
        probes.append(("grasp_then_farm", "本人施放箭网", nets, net_seen, cast_known))
    for key, label, entries, seen, known in probes:
        value, text = _ordered(entries, seen, known, farm, after, label)
        actions.append(_action(key, label + "，随后补刀数增加", value, text))
    return actions


GOAL_LABELS = {
    **CLAIMS,
    "dual_goal": "补到兵且本人对这名敌人造成伤害",
    "cover_goal": "同路队友窗末存活且与这名敌人拉开距离",
}
GOAL_STATUS = {True: "met", False: "missed", None: "unknown"}


def _focus_review(focus, goals, actions):
    key = focus["key"]
    goal = next((g for g in goals if g["key"] == key), None)
    action = {a["key"]: a for a in actions}
    proof = action.get(focus["action_key"])
    if proof is not None:
        act, detail = proof["status"], proof["text"]
        if key == "cover_goal":
            detail += "缺少施法落点或意图证据，不能把队友的生死归因于这一步。"
        elif key == "dual_goal":
            detail += "只核对先后顺序，无法确认是否有意回头补这一刀。"
    else:
        act, detail = "unknown", "缺少移动指令与意图证据，无法认定主动撤退。"
    return {
        "key": key,
        "label": focus["label"],
        "status": goal["status"] if goal else "unknown",
        "text": goal["text"] if goal else "没有可预先选定的核对目标。",
        "action_status": act,
        "action_text": detail,
    }


def grade_decision(assessment, reveal, after):
    """Check the sealed assessment against the matching original reveal and native window."""
    if assessment.get("version") != VERSION or assessment.get("fingerprint") != _digest(
        {k: v for k, v in assessment.items() if k != "fingerprint"}
    ):
        raise ValueError("frozen assessment fingerprint mismatch")
    _validate_after(assessment, reveal, after)
    observed = _observations(assessment, reveal, after)
    checks = []
    for claim in assessment["claims"]:
        key = claim["key"]
        actual, detail = observed[key]
        expected = claim["expected"]
        verdict = (
            "unknown"
            if expected is None or actual is None
            else "supported"
            if expected == actual
            else "contradicted"
        )
        checks.append(
            {
                "key": key,
                "label": claim["label"],
                "expected": expected,
                "observed": actual,
                "verdict": verdict,
                "text": detail,
            }
        )
    actions = _actions(assessment, observed, after)
    for key, first, second in (
        ("dual_goal", "farm", "pressure"),
        ("cover_goal", "partner_alive", "separation"),
    ):
        a, b = observed[first], observed[second]
        observed[key] = _joint(a[0], b[0]), a[1] + b[1]
    goals = [
        _row(k, label, GOAL_STATUS[observed[k][0]], observed[k][1])
        for k, label in GOAL_LABELS.items()
    ]
    return {
        "id": assessment["id"],
        "match": assessment["match"],
        "start": assessment["t"],
        "end": assessment["end"],
        "fingerprint": assessment["fingerprint"],
        "checks": checks,
        "actions": actions,
        "goals": goals,
        "focus": _focus_review(assessment["focus"], goals, actions),
        "limit": "录像只能核对已出现的动作和后果。救人因果、未走方案和哪一步更优仍缺反事实证据。",
    }


def _metric(key, paired):
    matched = defaultdict(list)
    verdicts, missing = Counter(), Counter()
    for mid, check in paired:
        expected, actual = check["expected"], check["observed"]
        verdicts[check["verdict"]] += 1
        missing["no_prediction"] += expected is None
        missing["no_observation"] += actual is None
        missing["both_missing"] += expected is None and actual is None
        if expected is not None and actual is not None:
            matched[mid].append((expected == actual, BASELINE[key] == actual))
    scored = sum(map(len, matched.values()))
    baseline_correct = sum(b for group in matched.values() for _, b in group)

    def match_rate(index):
        if not matched:
            return None
        return sum(sum(s[index] for s in v) / len(v) for v in matched.values()) / len(matched)

    return {
        "key": key,
        "label": CLAIMS[key],
        "cases": len(paired),
        "matches": len({mid for mid, _ in paired}),
        "scored": scored,
        "scored_matches": len(matched),
        "supported": verdicts["supported"],
        "contradicted": verdicts["contradicted"],
        "unknown": verdicts["unknown"],
        "no_prediction": missing["no_prediction"],
        "no_observation": missing["no_observation"],
        "both_missing": missing["both_missing"],
        "baseline_correct": baseline_correct,
        "baseline_expected": BASELINE[key],
        "accuracy": verdicts["supported"] / scored if scored else None,
        "baseline_accuracy": baseline_correct / scored if scored else None,
        "match_accuracy": match_rate(0),
        "match_baseline_accuracy": match_rate(1),
    }


def _status_counts(reviews, field, statuses):
    bins = {}
    for review in reviews:
        for row in review[field]:
            key = row["key"]
            if key not in bins:
                bins[key] = {"key": key, "label": row["label"], **dict.fromkeys(statuses, 0)}
            bins[key][row["status"]] += 1
    return list(bins.values())


def summarize_reviews(reviews):
    """Report paired case and match-balanced performance, including honest abstentions."""
    reviews = list(reviews)
    if len({r["id"] for r in reviews}) != len(reviews):
        raise ValueError("duplicate case in summary")
    paired = defaultdict(list)
    for review in reviews:
        if [row["key"] for row in review["checks"]] != list(CLAIMS):
            raise ValueError("unexpected claim inventory")
        for check in review["checks"]:
            paired[check["key"]].append((review["match"], check))
    return {
        "cases": len(reviews),
        "matches": len({r["match"] for r in reviews}),
        "metrics": [_metric(k, paired[k]) for k in CLAIMS],
        "goals": _status_counts(reviews, "goals", GOAL_STATUS.values()),
        "actions": _status_counts(reviews, "actions", ("observed", "not_observed", "unknown")),
    }
