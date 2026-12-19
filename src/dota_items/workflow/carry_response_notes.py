"""Chinese reasoning shared by the offline decision desk and the plain-text notebook."""

from .carry_journey_notes import clock, outcome_text, percent, role_text

ADVICE = {
    "unlocated": ("无法估时", "本人此刻无法定位。", "等重新定位后再比较。"),
    "on_site": ("已在附近", "起点已在队友 1200 内。", "改看能否出手和撤退。"),
    "in_transit": ("先核对传送", "此前已有传送类记录，落点未核清。", "先看是否完成或取消。"),
    "unknown": ("先核对能否动身", "位移或行走条件不足。", "确认控制、移速和落点再估时。"),
    "self_risk": ("先保住自己", "本人血量不明、偏低或身边有多名敌人。", "有安全出口再接应。"),
    "far": ("不要为原点硬赶", "可比较的路线已超出余下时段。", "队友回撤或有更近落点时再算。"),
    "competing": ("两处目标要取舍", "本人附近的另一处目标正在掉血。", "先核实谁能接替守塔或推进。"),
    "support": (
        "倾向立即支援",
        "队友承压高，或交战处有紧迫目标。",
        "确认落点安全，若队友已撤就改接应。",
    ),
    "tight": (
        "优先赶路",
        "压力在升高、附近有目标接触，或绕路后余量紧。",
        "压力缓解且余量恢复再补。",
    ),
    "recheck": (
        "边靠近边确认",
        "压力证据不全，或自身附近有风险。",
        "先别预留整波时间，等视野或血量更新。",
    ),
    "brief": (
        "可短收，随时走",
        "身边有兵，队友暂未明显失血，绕路估算仍容得下 2 秒。",
        "一旦两人集火、己方目标掉血或余量收紧就走。",
    ),
    "approach": (
        "先靠近再看",
        "手边没有可确认的敌方兵。",
        "途中碰兵时按新位置重算，不先把整波算成收入。",
    ),
    "interrupted": ("暂停判断", "连续观察已中断。", "从可定位处重新看。"),
}
SEVERITY = {"watch": "暂稳", "partial": "待补证", "raised": "有压力", "high": "高压"}
METHOD = {"walk": "直走", "tower": "传塔再走", "here": "已在附近", None: "待核实"}
FAMILY = {
    "scroll": "传送卷轴",
    "travel": "远行鞋",
    "dagger": "跳刀类",
    "blink": "闪烁类",
    "push": "推移类",
    "target": "指定目标位移",
    "point": "方向或地点位移",
    "global": "远程支援技能",
}
GATES = {
    "blocked": "条件不符",
    "candidate": "字段通过",
    "modifier": "只作修饰",
    "uncertain": "待核",
}
REASON = {
    "travel_upgrade": "不另算一次传送",
    "special_slot": "卷轴栏待核",
    "outside_inventory": "非主栏",
    "level": "等级未知",
    "unlearned": "未学",
    "activated": "未激活",
    "hidden": "隐藏",
    "phase": "施法中",
    "activated_unknown": "激活未知",
    "hidden_unknown": "隐藏状态未知",
    "phase_unknown": "施法阶段未知",
    "cooldown_unknown": "冷却未知",
    "cooldown_positive": "正值未证倒计时",
    "cooling": "正在冷却",
    "mana_unknown": "耗蓝未知",
    "mana": "蓝量不足",
    "count_unknown": "数量未知",
    "empty": "已空",
    "control_unknown": "控制未知",
    "recent_hit": "近期受击",
    "special_target": "落点、方向或目标待核",
    "distance_unknown": "范围未知",
    "muted": "禁用物品",
    "silenced": "沉默",
    "rooted": "缠绕",
    "stunned": "眩晕",
    "hexed": "变形",
    "disarmed": "缴械",
    "attack_immune": "攻击免疫",
    "invulnerable": "无敌",
    "debuff_immune": "减益免疫",
    "invisible": "隐身",
}
PATTERN = {
    "approach_and_farm": "先靠近，途中收线后到达",
    "advance_and_farm_outside": "先靠近，途中收线未见到达",
    "same_second": "收款与靠近同秒",
    "farm_then_close": "先收线再靠近",
    "met_during_farm": "收线后与队友相遇",
    "farm_seen": "有收线，未见到达",
    "outside": "未见明显靠近",
    "advance_no_entry": "有靠近，未见到达",
    "ally_met": "队友先进入附近",
    "jump_entry": "大幅位移后到达",
    "already_heading": "信号前已在靠近",
    "early_advance": "前三秒已靠近",
    "late_advance": "稍后才明显靠近",
    "truncated": "观察窗不足",
    "on_site": "原已在附近",
    "unlocated": "本人无法定位",
    "interrupted": "途中失去定位",
}
JUDGMENT = {
    "window_closed": (
        "先查碰兵前的路线",
        "起点倾向赶路，第一次见兵时预计已赶不上。查此前的走向和落点，不能把晚到都算在收兵上。",
    ),
    "excluded": ("不作赶路比较", "起点缺少可选的两条赶路路线。"),
    "uncertain": ("暂不判定", "先核实当前风险、连续位置或位移条件，再决定能否多停。"),
    "incomplete": ("只看已知片段", "观察时间或连续性不足，不能把未见到场记成放弃。"),
    "far": ("优先考虑接应点", "这次估时超窗。可以往队友撤退方向接应，不能据此断定此前改道合理。"),
    "trade": ("保留两种选择", "身边有另一处受压目标。核实队友能否代守、代推和撤离后再选。"),
    "review_farm": (
        "值得复查停留",
        "接应优先时仍在处理兵线，距直走已有至少 2 秒差额。先试少打一刀。",
    ),
    "review_budget": ("短收可能过长", "靠近速度落后于直走，超过了绕路情景下试过的等待余量。"),
    "fits_brief": (
        "短收有依据",
        "接触时压力可控，未见改判信号，处理时间差在试过的余量内，随后靠近。",
    ),
    "brief_only": (
        "短收有依据，到场待核",
        "当时有短收余量，随后未见到达。下一步要查队友转向和替代目标。",
    ),
    "recheck_release": (
        "短收有条件成立",
        "途中出现改判信号，此秒之后至区间结束未见新兵线伤害。末笔收款不能证明继续等。",
    ),
    "mixed": ("收线与赶路重叠", "能核到收款与兵线伤害，分不清处理这波实际多花了多久。"),
    "met": ("不能归为主动支援", "队友先进入本人附近，未见本人先向原点明显推进。"),
    "early_cast": (
        "及时接应有依据",
        "早段有位移施放记录，随后出现跳变并靠近。无法确认施放与落点的因果。",
    ),
    "fits_early": (
        "尽早靠近有依据",
        "前三秒已明显靠近，随后到达。信号前可能已在路上，无法还原下令时刻。",
    ),
    "review_path": ("值得复查走法", "当时倾向赶路。核实是否能更早靠近、队友是否转向、落点能否用。"),
    "unresolved": ("证据不足", "暂时无法确认继续发育或赶路更有利。"),
}
OPPORTUNITY = {
    "interrupted": "定位或生存中断，停止找兵。",
    "close": "靠近队友或受击点之前没有独立的碰兵机会。",
    "no_lane": "观察期内未见途中碰兵。",
    "truncated": "观察期被边界截断。",
    "lane": "首次碰兵。沿用最初的计时起点，改以队友此刻的位置估时。",
}
GOAL = {"tower": "塔", "barracks": "兵营", "base": "基地", "boss": "肉山"}
SIDE = {"own": "己方", "opposing": "对方", "boss": ""}
FOLLOW = {
    "ally_present": "队友也在原点附近",
    "ally_elsewhere": "队友已在别处",
    "ally_interrupted": "队友定位中断",
}


def when(t):
    return clock(t) if t is not None else "未见"


def seconds(v):
    return f"{v:g} 秒" if v is not None else "待核"


def _loss(v):
    return f"净降 {v:g} 个百分点" if v >= 0 else f"净回 {-v:g} 个百分点"


def pressure(ally):
    reason = {"capacity": "生命上限变化", "short": "连续样本不足", "missing": "生命字段不全"}
    trend = (
        ("前 4 秒" + _loss(ally["loss"]))
        if ally["loss"] is not None
        else (reason[ally["loss_status"]] + "，净变化未知")
    )
    return (
        f"队友生命 {percent(ally['hp'])}，{trend}。"
        f"前 {ally['seconds']} 秒有 {ally['attackers']} 名对手造成 {ally['hits']} 次可见伤害。"
        f"周围另见 {ally['friends']} 友、{ally['foes']} 敌。"
    )


def goal_rows(snapshot):
    rows = []
    for g in snapshot["objectives"]:
        if g["pressure"] != "losing_hp" and not (
            (g["near_fight"] or g["near_actor"]) and g["pressure"] == "nearby"
        ):
            continue
        scope = "接战处" if g["near_fight"] else "本人附近" if g["near_actor"] else "另一处"
        delta = _loss(g["loss"]) if g["loss"] is not None else "净变化未知"
        threats = "敌方英雄" if g["side"] != "opposing" else "己方英雄"
        rows.append(
            (
                scope,
                SIDE[g["side"]] + GOAL[g["kind"]],
                f"生命 {percent(g['hp'])}，{delta}。"
                f"附近{threats} {g['heroes']}，兵 {g['creeps']}。",
            )
        )
    return rows


def goal_note(snapshot):
    goals = snapshot["objectives"]
    if not goals:
        return "没有可核实的可见目标，无法排除其他区域受压。"
    nearby = sum(g["near_fight"] for g in goals)
    certain = sum(g["loss"] is not None for g in goals)
    return (
        f"可见 {len(goals)} 处目标，接战处附近 {nearby} 处，能核 4 秒变化的共 {certain} 处。"
        "只列掉血或附近有接触的重点。未见不等于安全。"
    )


def gear(option):
    notes = [REASON[r] for r in option["reasons"]]
    for key, unit in (("cost", "耗蓝"), ("count", "数量"), ("reach", "范围")):
        if option.get(key) is not None:
            notes.append(unit + f" {option[key]:g}")
    if option.get("cooldown") == "zero":
        notes.append("冷却字段为 0")
    elif option.get("seconds") is not None:
        notes.append("冷却字段 " + seconds(option["seconds"]))
    return f"{FAMILY[option['family']]} · {GATES[option['state']]}，" + "、".join(notes)


def travel_notes(m):
    if m is None:
        return ["本人无法定位，未估时。"]
    p = m["trip"]
    s = m["speed"]
    flags = (
        "未知" if m["state"] is None else "、".join(REASON[k] for k in m["state"]) or "未见已知标记"
    )
    text = [
        f"相距 {p['distance']}。直走 {seconds(p['walk'])}，只用移速字段 {seconds(p['native'])}。",
        f"移速字段 {s['field'] or '未知'}，近期 {s['samples']} 段有效位移，"
        f"中位速度 {s['recent'] or '待核'}。",
        f"本人蓝量 {m['mana'] if m['mana'] is not None else '未知'}，状态位{flags}。",
    ]
    if m["recent_scroll"] is not None:
        text.append(f"{clock(m['recent_scroll'])} 已有传送类记录，未见明确落点。")
    text.extend(gear(o) for o in m["options"])
    if m["items_incomplete"]:
        text.append("有物品栏未读全。")
    if not m["options"]:
        text.append("未识别可比较的位移，不能排除其他技能。")
    tower = p["scroll"]
    if tower:
        times = " 至 ".join(map(seconds, tower["times"])) if tower["times"] else "待核"
        state = "条件试算" if tower["eligible"] else "条件未通过，不参与选择"
        text.append(f"最近可见友塔离接应点 {tower['distance']}，传塔再走 {times}。{state}。")
    else:
        text.append("未见符合条件的友塔。")
    if p["blink_floor"] is not None:
        text.append(
            f"若一次位移可走满距离，余程步行按 {seconds(p['blink_floor'])} 试算。未计施法。"
        )
    return text


def timing(view):
    m = view["travel"]
    if m is None or m["trip"]["eta"] is None:
        return "没有可核的到场估计，不把未知时间当成零。"
    p = m["trip"]
    if p["via"] == "here":
        return "已经进入比较范围。"
    left = view["choice"]["remaining"]
    margin = round(left - p["stress"], 1)
    slack = f"余 {seconds(margin)}" if margin >= 0 else f"超出 {seconds(-margin)}"
    return (
        f"按{METHOD[p['via']]}估计 {seconds(p['eta'])}。"
        f"慢速绕行 {seconds(p['stress'])}，相对剩下的 {left} 秒{slack}。"
    )


def advice(view):
    """Name the conditions actually present instead of listing all rule alternatives."""
    choice = view["choice"]
    key = choice["direction"]
    title, fallback, flip = ADVICE[key]
    if key in ("on_site", "unlocated", "unknown", "in_transit"):
        return title, fallback, flip
    a = view["actor"]
    q = view["ally"]
    p = view["travel"]["trip"]
    cues = []
    if key == "self_risk":
        if a["hp"] is None or a["hp"] <= 35:
            cues.append(f"本人生命{percent(a['hp'])}")
        if a["threats"] >= 2:
            cues.append(f"身边有 {a['threats']} 名敌人")
    if q["severity"] == "high":
        if q["hp"] is not None and q["hp"] <= 35:
            cues.append(f"队友只剩 {percent(q['hp'])} 生命")
        if q["loss"] is not None and q["loss"] >= 20:
            cues.append("队友 4 秒" + _loss(q["loss"]))
        if q["attackers"] >= 2:
            cues.append(f"{q['attackers']} 名对手打到队友")
    elif q["severity"] == "partial":
        cues.append("队友血量趋势未核清")
    elif q["severity"] == "raised":
        cues.append("队友周围的可见压力已升高")
    elif key == "brief":
        cues.append(f"身边有 {a['near_line']} 个敌兵，队友生命{percent(q['hp'])}、近期暂稳")
    priorities = {
        "defend": "交战处己方建筑掉血",
        "boss": "交战处肉山掉血",
        "push": "交战处对方建筑掉血",
        "contact_own": "己方建筑旁有敌方单位",
        "local_own": "身边另一处己方建筑掉血",
        "local_opposing": "身边另一处对方建筑掉血",
        "local_boss": "身边的肉山掉血",
    }
    cues.extend(priorities[k] for k in choice["goals"] if k in priorities)
    if key == "recheck" and (a["threats"] or a["last_seen_age"] is not None):
        cues.append("身边有敌人或近期有人消失")
    if key == "tight" and not choice["waits"][-1]["stress"]:
        cues.append("慢速绕行已容不下再停 2 秒")
    if key == "far":
        cues.append("即走也将超出原观察窗")
    if key == "approach":
        cues.append("手边未见敌方兵")
    if p["via"] == "tower":
        flip += " 先确认友塔可传，若不能，直走需 " + seconds(p["walk"]) + "。"
    return title, "，".join(cues) + "。" if cues else fallback, flip


def switch(change):
    title = ADVICE[change["direction"]][0]
    if change["direction"] == "interrupted":
        return f"{clock(change['at'])} 连续观察中断。"
    return (
        f"{clock(change['at'])} 改为“{title}”。"
        f"队友生命 {percent(change['hp'])}，{SEVERITY[change['severity']]}。"
        f"还剩 {change['remaining']} 秒，预计 {seconds(change['eta'])}，"
        f"慢速绕行 {seconds(change['stress'])}。"
        f"改判同秒有 {change['same_hits']} 次兵线伤害，随后至区间结束有 "
        f"{change['later_hits']} 次，另收 {change['later_gold']} 金。"
    )


def _motion_cost(span, label):
    title = f"{clock(span['start'])} 至{label} {clock(span['end'])}"
    if not span["continuous"]:
        return title + "，中间有跳变，不补算行走。"
    lead = span["difference"]
    delta = "没有速度基准" if lead is None else f"相对直走时间差 {lead:+g} 秒"
    return f"{title}，移动约 {span['distance']}，向碰兵时的接应点净靠近 {span['gain']}。{delta}。"


def _comparison(view, entry):
    p = view["travel"]
    if p is None or p["trip"]["via"] in (None, "here"):
        return None
    eta = p["trip"]["eta"]
    target = "到这一固定位置附近"
    if entry is None:
        return f"{clock(view['at'])} 估计 {seconds(eta)}，观察内未见{target}。"
    duration = entry - view["at"]
    return (
        f"{clock(view['at'])} 估计 {seconds(eta)}，实际{target}用 {duration} 秒，"
        f"相差 {duration - eta:+g} 秒。"
    )


def evidence(case):
    a = case["actual"]
    m, b, line = a["motion"], a["ally"], a["line"]
    if a["pattern"] in ("unlocated", "on_site"):
        return [PATTERN[a["pattern"]] + "，保留信号，不评价改道。"]
    prior = "未知" if m["prior"] is None else f"{m['prior']:+g}"
    gain = "未知" if a["opening_gain"] is None else f"{a['opening_gain']:+g}"
    lines = [
        f"朝原点净靠近，信号前 2 秒 {prior}，后 3 秒 {gain}。首次明显靠近 {when(m['progress'])}。"
    ]
    if line["casts"]:
        lines.append(
            "位移记录有 "
            + "、".join(clock(c["at"]) + " " + FAMILY[c["family"]] for c in line["casts"])
            + "。"
        )
    if any(r["jump"] for r in m["samples"]):
        lines.append("观察中存在单秒大幅位移，不能从距离跳变确认使用了哪项技能。")
    if case["contact"]:
        c = line["cohort"]
        lines.append(
            f"碰兵时可见 {c['initial']} 个敌兵，后来其中 {c['seen_dead']} 个可见死亡。"
            "离开视野不计死，死亡不等于本人补到。"
        )
        n = len(line["payments"])
        gold = sum(p["gold"] for p in line["payments"])
        ev = {
            "struck": "有同类伤害与对账支持",
            "proximity": "接近与收款仍不足以认定在收兵",
            "none": "没有核实的关联付款",
        }[line["evidence"]]
        lines.append(
            f"到 {clock(line['stop'])} 之前，兵线伤害 {len(line['hits'])} 次，同类死亡记录 "
            f"{len(line['deaths'])} 条，关联收款 {n} 笔共 {gold} 金。{ev}，整波归属未知。"
        )
        if line["balance"] and line["balance"]["status"] != "balanced":
            lines.append("该区间未对平，不能将未关联的款项视为零。")
        if a["during"] and a["during"] == a["until_hit"]:
            lines.append(_motion_cost(a["during"], "末次兵线伤害与付款"))
        else:
            for key, label in (("until_hit", "末次兵线伤害"), ("during", "末笔关联付款")):
                if a[key]:
                    lines.append(_motion_cost(a[key], label))
    lines.extend(switch(c) for c in case["changes"])
    lines.append(
        f"靠近移动中的队友 {when(m['moving'])}，进入原受击范围 {when(m['fixed'])}。"
        f"队友首次离开该范围 {when(b['left'])}，最低可核生命 {percent(b['low'])}。"
    )
    if line["lost"] is not None:
        lines.append(f"{clock(line['lost'])} 队友跟踪中断，之后不再推测双方距离。")
    if b["fallen"] is not None:
        lines.append(
            f"{clock(b['fallen'])} 队友进入死亡状态。"
            + ("有阵亡记录互证。" if b["life"] == "death" else "阵亡记录未核准。")
        )
    if b["follow_up"]:
        lines.append("队友随后仍有可见受击，窗内末次为 " + clock(b["follow_up"][-1]) + "。")
    if a["shared"]:
        info = a["shared"]
        lines.append(
            f"进入原范围时{FOLLOW[info['ally']]}。共同在场期间本人首次打到原对手"
            f" {when(info['first_hit'])}。"
        )
    else:
        lines.append("缺少原范围共同在场的完整核查，不能确认参战。")
    for pause, at in ((case["alert"], m["fixed"]), (case["contact"], a["contact_entry"])):
        if pause and (message := _comparison(pause, at)) and message not in lines:
            lines.append(message)
    if m["state"] == "truncated":
        lines.append("观察不足 20 秒。")
    elif m["state"] == "interrupted":
        lines.append("本人定位中断，停止追踪。")
    lines.append(
        "信号前 20 秒"
        + outcome_text(a["prior_income"])
        + "。后 20 秒"
        + outcome_text(a["income"])
        + "。"
    )
    return lines


LIMITS = (
    "到场取 1200 内，等待从同一个受击信号计时。20 秒是观察边界，不能预测队友能撑多久。",
    "假定条件不变，传塔按读条 3 秒和 5 秒试算。慢速绕行采用较慢速度、步行距离增加两成。",
    "时间差包含绕行、停顿、估速误差和技能影响。无法从金钱、进圈或事后阵亡推断最佳操作。",
)


def _arrival(result):
    if result is None:
        return "无移速"
    if result["invalid"]:
        return "落点中断"
    marker = {None: "", True: " · 圈内", False: " · 圈外"}[result["inside"]]
    return when(result["first"]) + marker


def chase(trial):
    """Highlight how a later damage timestamp changes the comparison, never the advice."""
    title = f"{clock(trial['at'])} 起按{METHOD[trial['via']]}逐秒接应，核到 {clock(trial['end'])}"
    if trial["hit"] is None:
        note = "这段没有后续可核的队友受击。表内只列首次靠近。"
    else:
        state = "圈内" if trial["inside"] else "圈外"
        note = (
            f"窗内队友末次可见受击 {clock(trial['hit'])}，实距约 {trial['gap']}，在{state}。"
            "表中时刻为首次靠近，圈内外按该次受击时另查。"
        )
    rows = [
        [seconds(r["wait"]), *(_arrival(r.get(k)) for k in ("normal", "field", "slow"))]
        for r in trial["rows"]
    ]
    return dict(title=title, note=note, rows=rows)


FOLLOW_NOTE = (
    "事后对照固定队友实际路线，每秒朝当秒位置走一步。先停指定秒数，传塔另用 5 秒。"
    "没有地形、转身、控制或出手模拟，进入 1200 内不保证来得及救人。"
)


def notebook(data):
    lines = ["# 一号位 · 收兵与接应", "", *LIMITS]
    for index, team in enumerate(data["teams"]):
        lines.extend(["", "## " + "甲乙"[index] + "方", "", role_text(team["role"])])
        for c in team["cases"]:
            start = c["alert"]["at"]
            lines.extend(["", f"### {clock(start)} 接战", ""])
            views = [c["alert"]]
            if c["contact"] and c["contact"]["at"] > start:
                views.append(c["contact"])
            for view in views:
                title, why, until = advice(view)
                lines.extend(
                    [f"**{clock(view['at'])}　{title}**　{why}{until}", "", pressure(view["ally"])]
                )
                if p := view["actor"]:
                    lines.append(
                        f"本人生命 {percent(p['hp'])}，附近 {p['near_line']} 个敌兵、"
                        f"{p['threats']} 名敌人。"
                    )
                lines.extend(["", timing(view), *("- " + v for v in travel_notes(view["travel"]))])
                if view["travel"]:
                    lines.extend(["", "| 额外等待 | 预计用时 | 慢速绕行 |", "|---|---|---|"])
                    for row in view["travel"]["trip"]["delays"]:
                        lines.append(
                            f"| {row['wait']} 秒 | {seconds(row['arrival'])} | "
                            f"{seconds(row['stress'])} |"
                        )
                lines.extend(
                    ["", goal_note(view), *("- " + " · ".join(r) for r in goal_rows(view)), ""]
                )
            label, note = JUDGMENT[c["assessment"]]
            lines.extend(
                [
                    OPPORTUNITY[c["opportunity"]],
                    "",
                    f"**{PATTERN[c['actual']['pattern']]} · {label}**　{note}",
                    "",
                    *("- " + v for v in evidence(c)),
                ]
            )
            if c["pursuit"]:
                lines.extend(["", FOLLOW_NOTE])
            for trial in c["pursuit"]:
                v = chase(trial)
                lines.extend(
                    [
                        "",
                        v["title"] + "。" + v["note"],
                        "",
                        "| 等待 | 参考移速 | 字段移速 | 慢速绕行 |",
                        "|---|---|---|---|",
                        *("| " + " | ".join(row) + " |" for row in v["rows"]),
                    ]
                )
    return "\n".join(lines) + "\n"
