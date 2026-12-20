"""Text and offline review use the same language for evidence, uncertainty and outcomes."""

from .carry_journey_notes import clock, percent, role_text
from .carry_pace_notes import ACT, KINDS, allocation, scope_label
from .carry_routes_notes import seconds

NAMES = dict(exercise="留场与回刷", prior="上轮连续发育", review="工作区匿名复盘")
ROLES = dict(acted="本人已出手", attacked="只见本人受击", nearby="只在附近")
CALL = dict(
    creep="回去收线",
    neutral="转去打野",
    tower="跟兵压塔",
    cover="掩护队友",
    leave="先撤到安全处",
    check="先核实",
    observe="再看一秒",
    defend="先查己塔",
)
WHY = dict(
    life_unknown="生命状态不明，先确认自己是否有行动条件。",
    low="血量偏低，先留撤离空间。",
    fire="近四秒本人受到塔击，先脱离塔火。",
    burst="本人近期受击且掉血明显，先脱离危险。",
    exposed="身处敌塔威胁范围，塔旁没看到我方兵。",
    control="状态不明或可能无法自由行动，先核能否移动和出手。",
    home="已在泉边，先核回补与出门路线。",
    hidden="隐身仍在，先核出手会不会暴露位置。",
    travel="刚施放过位移，先核对起点和落点。",
    ally="仍有队友近期受击，先看能否掩护其离开。别为掩护盲目深入。",
    missing_ally="受压队友的连续位置中断，不能假设已经脱险。",
    signal="另有队友受压，先核对是否需要转去支援。",
    enemy="附近仍有可见敌人，先看有没有安全出口。",
    fog="附近刚丢失敌人视野，先核撤离方向。",
    recent="本人刚受过伤，先看还会不会继续受击。",
    quiet="距上次局部交手还没完整度过五秒，先确认交战是否停下。",
    relief="这波兵已进入正在掉血的己塔附近，收线也能缓解眼前的塔压。",
    falling="有己塔持续掉血，附近资源未必能解围。先查兵线和接手人。",
    deadline="现在出发还可能赶到。再留这段时间，按预计路程就赶不上兵进塔。",
    arrived="这波兵已在己塔附近，先看眼前的线。",
    uncertain_clock="推塔已有条件，但没法确认回线来得及。先查己塔和队友。",
    siege="敌塔旁有我方兵，近期本人打过塔，或塔在掉血且有队友跟进。",
    shared="有队友在附近收取同类资源，先查分工和另一条线。",
    no_path="最近的可见目标都缺少可核的接近条件，先查距离、视野和退路。",
    only="两类资源中只有这一类通过了当前的距离、分工和风险检查。",
    tie="到两边的估时相同。练习先看兵线，无法据此比较实收。",
    sooner="按当前目标位置，走到这一类资源附近更快。",
)
BLOCK = dict(
    far="超过 1,800",
    tied="最近目标等距",
    speed="缺移速",
    guarded="前路有敌",
    fog="前路刚丢视野",
    tower="接近敌塔",
    escape="撤离方向未知",
    shared="队友已打同类",
    **{"return": "回程有风险"},
)
STATUS = dict(
    review="有一段值得回看",
    early="很快重新出手",
    walking="仍在靠近",
    nearby="本人仅在附近",
    attacked="只见受击",
    immediate="条件出现时已出手",
    caution="出手时仍有顾虑",
    uncertain="提前出手依据不足",
    mixed="线野同秒",
    together="交战同秒已打资源",
    overlap="新任务与命中同秒",
    travel="施放位移",
    renewed="再次交手",
    death="本人死亡",
    life="存活状态中断",
    identity="实体代际改变",
    gap="位置缺失",
    jump="位置跳变",
    horizon="观察满 30 秒",
    truncated="到达窗口末尾",
)
REASON = dict(
    occupied="另有动作或接战",
    hold="仍需留场、避险或核实",
    unresolved="没有单一命中可核",
    alternative="当时更偏向另一类资源",
    changed="没能追到同一目标",
    toward="下一步正在靠近",
    moving="下一步仍有明显移动",
    drift="连续小步累积已走出一段距离",
    arriving="刚移动到此",
    outside="尚未进入附近",
    ambiguous="附近目标不唯一或刚出现",
    competing="当时还有其他任务判断",
    possible="本秒具备复查条件",
    unknown="连续位移未知",
)
PROOF = dict(
    other="其他来源",
    unknown="缺少对应命中",
    outside="不能接到这次恢复",
    conflict="与新任务或死亡同秒",
    first="与第一下相符",
    later="接到后一次出手",
)
RULES = (
    "从每次局部交手的下一秒开始，先看本方采样和此前收到的动作，最多追 30 秒。"
    "身份按赛后资料筛选。交战段按完整安静五秒分开。"
    "近处按 650 单位观察，估时只算走到附近。进塔按距己塔 1,200 单位估算。"
)
LIMITS = (
    "只把本人参与后、同一可见目标持续在身边、前后移动很小、没有其他已知任务且判断一直吻合的末段列为复查。"
    "没有完整的攻击距离、攻击间隔、地形和语音分工。不能把这些秒当成确定的损失。"
    "命中与同类收入相符也不能证明具体哪一击完成了补刀。"
)


def groups(data):
    for key, name in NAMES.items():
        if key not in data:
            continue
        for letter, side, team in zip("ab", "甲乙", data[key]["teams"], strict=True):
            yield f"{key}-{letter}", f"{name} · {side}方", role_text(team["role"]), team


def overview(summary):
    return (
        f"局部交手 {summary['contacts']} 秒，分为 {summary['bouts']} 段。"
        f"其中 {summary['participated']} 段见本人出手。"
        f"从交手后逐秒看了 {summary['pauses']} 次，"
        f"追到 {summary['first_hits']} 次恢复命中，{summary['with_receipt']} 次有对应实收。"
        f"有 {summary['opportunity']} 处共 {summary['seconds_to_review']} 秒值得回看。"
    )


def safety(v):
    """Decision time only. No choice, future action or income is available here."""
    a = v["actor"]
    speed = "缺移速" if a["speed"] is None else f"移速参考 {a['speed']:g}"
    source = "近期位移" if a["recent"] else "状态字段"
    who = f"生命 {percent(a['hp'])}，{speed}（{source}）。"
    risk = [*a["warnings"]]
    if v["invulnerable"] and "control" not in risk:
        risk.append("control")
    for key, flag in (
        ("concealed", "hidden"),
        ("exposed", "exposed"),
        ("home", "home"),
        ("travel", "travel"),
    ):
        if v[key]:
            risk.append(flag)
    who += "".join(WHY["recent" if k == "hit" else k] for k in risk)
    nearby = f"局部已静 {v['since']} 秒，近处可见敌人 {v['enemy']} 人。"
    if v["fog"]:
        nearby += "近四秒在附近丢失敌人视野。"
    help_needed = []
    for p in v["ally"]["pressure"]:
        movement = "，朝泉水撤" if p["back"] else ""
        help_needed.append(
            f"队友相距 {p['distance']}，生命 {percent(p['hp'])}，"
            f"{p['age']} 秒前受击，近四秒见 {p['attackers']} 名攻击者{movement}。"
        )
    if v["ally"]["lost"]:
        help_needed.append("受压队友位置不连续。")
    if v["ally"]["distant"] or v["arrival"]:
        help_needed.append("还有新的支援信号或远处队友受击。")
    ally = "".join(help_needed) or "近四秒未见队友受击。"
    tower = f"己方掉血塔 {v['defending']} 座。"
    g = v["push"]
    if g:
        loss = "掉血待核" if g["loss"] is None else f"近四秒净掉血 {g['loss']:g}%"
        tower += (
            f"敌塔相距 {g['distance']}，{loss}，塔旁我方兵 {g['wave']} 个、队友 {g['allies']} 人。"
        )
        if g["hit"]:
            tower += "本人近期打过塔。"
        if g["threat"]:
            tower += "塔区有敌情。"
    else:
        tower += "近处没看到敌塔。"
    return [who, nearby, ally, tower]


def option(o):
    if o is None:
        return "本方视野内未见"
    facts = [f"身边同类 {o['near']} 个", f"目标旁队友 {o['allies']} 人"]
    if not o["continuous"]:
        facts.append("缺连续观察")
    if o["active"]:
        facts.append(f"其中 {o['active']} 人近两秒打过同类")
    if o["relief"]:
        facts.append("已进掉血己塔附近")
    facts.extend(BLOCK[k] for k in o["blocks"])
    return " · ".join(facts)


def siege(v):
    g = v["push"]
    if not g:
        return "近处没看到可以继续压的敌塔。"
    if not g["wave"]:
        return "敌塔附近没有可见我方兵。"
    if g["threat"]:
        return "塔区仍有敌情，先看退路。"
    if not g["ready"]:
        return "只看到了兵，缺少本人打塔或队友协同压塔的证据。"
    return "有兵和打塔依据。还需比较赶回兵线的时间。"


def turns(case):
    """Compress reasons only after reveal. Preserve the exact pause for each change."""
    previous = None
    for p in case["pauses"]:
        choice = p["choice"]
        key = choice["call"], choice["reason"]
        if key != previous:
            yield dict(at=p["view"]["at"], call=key[0], reason=key[1])
            previous = key


def payment(b):
    lines = []
    for p in b["lines"]:
        anchor = "" if p["hit"] is None else f"，命中 {clock(p['hit'])}"
        lines.append(f"{KINDS[p['kind']]} +{p['gold']}（{PROOF[p['proof']]}{anchor}）")
    return f"{clock(b['at'])} 第 {b['order']} 批　" + "、".join(lines)


def hit_text(case):
    a = case["actual"]
    hit = a["hit"]
    if hit is None:
        return f"{STATUS[a['stop']]}，不另推恢复出手时间。"
    kinds = "、".join(KINDS[k] for k in a["trace"][-1]["work"])
    text = f"{clock(hit)} 在{kinds}附近首次打到同类目标。"
    money = a["money"]
    if money["first_link"] is None:
        return text + "截至本次结算边界，没有能接到这一下的实收。"
    b = money["items"][money["first_link"]]
    value = sum(p["gold"] for p in b["lines"] if p["proof"] == "first")
    return text + f"{clock(b['at'])} 首批相符收入 +{value}。"


def diagnosis(case):
    a = case["assessment"]
    first = a["first"]
    parts = []
    if first is not None:
        parts.append(f"{clock(first)} 首次出现{CALL[a['selected']]}的条件。")
    else:
        parts.append("本段未核到可以先转向资源的一秒。")
    if q := a["arrival"]:
        parts.append(
            f"从 {clock(q['at'])} 可追到命中时身边的同一目标。"
            f"当时估计直走 {seconds(q['direct'])}、绕行 {seconds(q['detour'])}，"
            f"{clock(q['contact'])} 已在附近。"
        )
    if q := a["previous"]:
        parts.append(f"整段发育初筛从 {clock(q['at'])} 起圈出了 {q['seconds']} 秒。")
    if a["status"] == "review":
        parts.append(
            f"逐秒复核后，出手前连续 {a['tail']} 秒值得回看，从 {clock(a['review_from'])} 开始。"
        )
    elif a["status"] in ROLES:
        parts.append("没有看到本人主动交手，不将附近停留算作本人退出交战的决策。")
    elif a["status"] == "early":
        parts.append("等不到五秒安静就已重新出手，保留这次命中。")
    elif a["status"] in ("uncertain", "walking", "caution", "mixed"):
        why = [f"{REASON[k]} {v} 秒" for k, v in sorted(a["counts"].items()) if k != "possible"]
        parts.append(("、".join(why) + "。") if why else "")
        parts.append("未核到一直延续至命中的可提前出手时段。")
    return "".join(parts)


def entry_text(entry):
    if entry is None:
        return ""
    if entry["at"] is None:
        return f"追到 {clock(entry['through'])} 为止，没核到这只兵进塔区。"
    proximity = "在本人身边" if entry["near"] else "尚在本人 650 范围外"
    return f"{clock(entry['at'])} 看到同一只兵已在己塔附近，当时{proximity}。"


def _case(case):
    a, r = case["actual"], case["assessment"]
    info = f"{ROLES[case['involvement']]} · {STATUS[r['status']]}"
    yield f"### {clock(case['at'])} · 第 {case['bout']} 段 · {info}"
    yield hit_text(case) + diagnosis(case)
    changes = [f"{clock(q['at'])} {CALL[q['call']]}" for q in turns(case)]
    if len(changes) > 1:
        yield "按默认条件看判断变化　" + " → ".join(changes)
    yield "出手前的整秒按原时间线分配为" + allocation(a["budget"]) + "。"
    for i, p in enumerate(case["pauses"]):
        v, c = p["view"], p["choice"]
        row = a["trace"][i]
        reason = "恢复命中" if row["at"] == a["hit"] else REASON[r["reasons"][i]]
        before = f"{CALL[c['call']]}。{WHY[c['reason']]}"
        yield f"- {clock(v['at'])}　{before}随后见{ACT[row['activity']]}。{reason}。"
        if row["entry"]:
            yield "  - " + entry_text(row["entry"])
        if c["variant"]:
            for trial in c["trials"]:
                how = "直走" if trial["path"] == "direct" else "绕行"
                spare = trial["margin"]
                gap = "未知" if spare is None else f"{spare:g} 秒"
                scene = f"{how}再留 {trial['delay']} 秒"
                yield f"  - {scene}，预计进塔余量 {gap}。{CALL[trial['call']]}。"
    if last := a["money"]["previous"]:
        yield f"此前最近一批线野实收在 {clock(last['at'])}，共 +{last['farm']}。只供定位。"
    for b in a["money"]["items"]:
        yield "- " + payment(b)
    yield f"追款到 {clock(a['end'])} 之前。结束条件为{STATUS[a['cutoff']]}。"


def notebook(data, *, local=False):
    result = [f"# 交战后何时回去发育 · {scope_label(data, local)}", RULES, LIMITS]
    for _, name, role, team in groups(data):
        result.extend([f"## {name}", role])
        if team["summary"] is None:
            continue
        result.append(overview(team["summary"]))
        for case in team["cases"]:
            result.extend(_case(case))
    return "\n\n".join(result) + "\n"
