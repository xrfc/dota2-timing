"""Shared Chinese evidence language. Prompts do not accept a reveal, payment or gap rank."""

from dota_items.data.carry_pace_intervals import split_totals

from . import carry_defense_notes as defense
from . import carry_exit_notes as exit_notes
from . import carry_relay_notes as relay
from . import carry_response_notes as support
from . import carry_routes_notes as routes
from .carry_journey_notes import clock, percent, role_text
from .carry_relay_notes import label as scope_label
from .carry_routes_notes import seconds

NAMES = dict(exercise="连续发育练习", prior="上轮回防练习", review="本地匿名复盘")
KINDS = dict(creep="兵线", neutral="野怪", other="其他")
ACT = dict(
    creep="兵旁出手",
    neutral="野旁出手",
    mixed="线野同秒",
    walk="移动",
    small="小幅位移",
    support="靠近接战队友",
    battle="本人交战",
    near_fight="附近交战",
    tower="打塔",
    fire="受塔击",
    refill="泉边回补",
    fountain="泉边停留",
    respawn="复活后泉边",
    wait="等兵迹象",
    tp="传塔途中",
    cast="位移施放",
    **{"return": "回防接近"},
    dead="死亡状态",
    gap="位置缺证",
    jump="未解跳变",
    remote="出手位置待核",
    near="资源旁未见出手",
    unknown="去向待核",
)
STAGE = dict(
    support="支援", exit="交战与离场", route="战后选路", relay="换区与交接", defense="回防"
)
MARK = dict(
    joined="到接战队友附近",
    onsite="原已在队友身边",
    site="到原受击点",
    toward_ally="向接战队友和原受击点靠近",
    contact="出现局部交手",
    last="安静前最后一次局部交手",
    quiet="已过五个完整安静秒",
    area="两次出手相隔超过 1000",
    switch="线野出手种类改变",
    rotation="换区后的野旁出手",
    cast="使用传送类道具",
    failed="原接线条件失效且步行已晚",
    transfer="施放到相符落地之间",
    landed="跳变与传塔相符",
    returning="落地后向接线点移动",
    arrive="本人到接线点",
    defended="本人在同批兵旁出手",
    ally_hit="接线候选人在同批兵旁出手",
    original_hit="原接线人在同批兵旁出手",
    other_hit="其他队友在同批兵旁出手",
    wave_wait="停留时同一只兵走近",
    tower_wait="在塔外等待来兵的迹象",
    tower_wave="我方兵到塔旁",
    near_tower="附近唯一相符的敌塔",
    refill="进泉后观察到回复",
    respawn="死亡后回到泉边",
    fountain="抵达泉边",
    chase="有追击迹象",
    cover="有掩护迹象",
)
CUT = dict(identity="身份代际变化", gap="观察断开", life="生死边界", jump="位置跳变")
STATUS = dict(
    task="中途另有任务",
    pressure="仅核到本人受击",
    loop="离开又折返",
    working="很快又出手",
    wave="可核到等兵迹象",
    move="有移动过程",
    unclear="去向仍待核",
    unproven="收款归因不足",
    broken="全程无法接通",
    same="同秒分批",
    edge="窗口边界",
    other="包含非线野端点",
)
REASON = dict(
    left="前一批缺同段出手或对账",
    other="端点含纯其他收入",
    uncertain="后一批缺同段出手或对账",
    mixed="后一批混有此前出手",
    prior="后一批来自此前的出手证据",
    balance="经过未对平或不完整的账期",
    life="死亡或生死记录待核",
    jump="未经衔接的跳变",
    gap="位置或代际不连续",
    same_second="同一秒内没有可独立分配的整秒",
    edge="缺少一侧或两侧收款",
)
PARTS = dict(
    before="其余活动与待核时间",
    task="有任务证据",
    pressure="只见本人受击",
    between="任务中间空隙",
    returning="最后一次任务证据到重新出手前",
    work="线野出手",
    tail="对应命中之后至收款",
)
JOB = dict(
    support="支援接近",
    fight="本人交手",
    attacked="本人受击",
    tower="近塔出手",
    tp="相符传塔与回防接近",
    refill="泉边回补",
)
READINESS = dict(
    unknown="条件待核",
    pressure="低血量、敌情或接战",
    busy="另有动作",
    moving="仍在移动",
    different="其他选路依据",
    recheck="选路指向该资源且未见明显移动",
)
FOLLOW = dict(
    support="核对动身时队友是否仍在承压，到场后何时能重新接线。",
    fight="找最后一次交手。确认之后还在追人，还是已经着手收线或换区。",
    attacked="先核对被迫应战和退路。受击本身不能证明主动参团。",
    tower="核对来到塔下的兵、可见敌人和撤出条件，再看压塔后多久恢复发育。",
    tp="回看原接线人、步行余量和传送落点。分别确认到位、出手和收款。",
    refill="结合进泉时的血蓝与实际回复，看离开泉水后多久接到资源。",
)
LIMITS = (
    "以本人正向收款为准。每秒只计一个主要活动，并发证据另列。"
    "线野每分只用窗口内收到的兵线和野怪金币，未扣花费。"
    "同类命中不能锁定某只兵。任务用时不能直接折算成损失，也不能证明选择错误。"
)
SPLIT = (
    "前一批到账秒归前段，后一批到账秒归本段。同一接收时刻合并，同秒不同批可相隔零秒。"
    "开头和结尾独立保留。右端有实收也要另核接触、命中、账目和连续性。"
)


def groups(data):
    for key in ("exercise", "prior", "review"):
        if key not in data:
            continue
        report = data[key]
        for code, side, team in zip("ab", "甲乙", report["teams"], strict=True):
            yield (
                f"{key}-{code}",
                f"{NAMES[key]} · {side}方",
                role_text(team["role"]),
                team["timeline"],
            )


def amount(gold):
    return "、".join(f"{KINDS[k]} +{gold[k]}" for k in KINDS if gold.get(k)) or "未见正向收入"


def allocation(budget):
    return (
        "、".join(
            f"{ACT[k]} {v} 秒"
            for k, v in sorted(budget.items(), key=lambda kv: (-kv[1], kv[0]))
            if v
        )
        or "零整秒"
    )


def snapshot(v):
    if v is None:
        return "本秒无法连续定位，暂不补全周围信息。"
    warnings = []
    if v["fog"]:
        warnings.append("附近刚有对手消失")
    if v["home"]:
        warnings.append("在泉水旁")
    if v["defend"] or v["push"]:
        warnings.append(f"近四秒净掉血的塔有己方 {v['defend']} 座、对侧 {v['push']} 座")
    note = "，".join(warnings)
    return (
        f"生命 {percent(v['hp'])}，魔法 {percent(v['mana'])}。"
        f"身边有敌兵 {v['line']}、野怪 {v['wild']}，附近队友 {v['allies']}、对手 {v['foes']}。"
        + (note + "。" if note else "")
    )


def _why(stage, p):
    call = p["call"]
    if stage == "support":
        name, why, _ = support.ADVICE[call]
        way = support.METHOD[p["via"]]
        return (
            name,
            f"{why}队友{support.SEVERITY[p['severity']]}。{way}，预计到场 {seconds(p['eta'])}。",
        )
    if stage == "exit":
        why = exit_notes._reason(dict(choice=p, actor=dict(disarmed=p["disarmed"])))
        return exit_notes.CALL[call], why
    if stage == "route":
        return routes.CALL[call], routes.WHY[p["reason"]]
    if stage == "relay":
        extra = f"步行余量 {seconds(p['spare'])}。" if p["spare"] is not None else ""
        if p["eta"] is not None:
            extra += f"前兵预计还需 {seconds(p['eta'])}。"
        if p["ally"]:
            extra += f"本次接线候选为队友 {p['ally']}。"
        return relay.CALL[call], relay.WHY[p["reason"]] + extra
    if stage != "defense":
        raise ValueError("Unexpected stage")
    extra = f"步行余量 {seconds(p['margin'])}。"
    if p["spare"] is not None:
        extra += f"传塔试算 {seconds(p['eta'])}，余量 {seconds(p['spare'])}。"
    if p["ally"]:
        extra += f"能接手的是队友 {p['ally']}。"
    extra += f"己塔近四秒{relay._loss(p['loss'])}。"
    return defense.CALL[call], defense.WHY[p["reason"]] + extra


def problem(p):
    """A blind learner should also have enough context to weigh the original fork."""
    k = p["stage"]
    if k == "support":
        return (
            f"队友生命 {percent(p['hp'])}，已核到 {p['threats']} 名施压者。"
            f"{support.METHOD[p['via']]}，估时 {seconds(p['eta'])}。"
        )
    if k == "exit":
        points = [
            label
            for code, label in (
                ("hot", "近两秒有交手"),
                ("urgent", "队友仍受压"),
                ("defend", "近处己塔掉血"),
                ("unavailable", "行动能力受限或待核"),
                ("disarmed", "缴械"),
            )
            if p[code]
        ]
        return "、".join(points) + "。" if points else "复查敌情、血量和可接近的资源。"
    if k == "route":
        choices = "、".join(routes.CALL[key] for key in p["options"]) or "暂缺"
        return f"安静前最后一次交手在 {clock(p['since'])}。初筛选项为{choices}。"
    if k == "relay":
        return (
            f"前兵估时 {seconds(p['eta'])}，直接走余量 {seconds(p['spare'])}，"
            f"绕野后余量 {seconds(p['room'])}。初步符合条件的队友有 {p['ready']} 人。"
        )
    if k == "defense":
        return (
            f"原接线条件失效。前兵还需 {seconds(p['wave'])}，步行约 {seconds(p['from_here'])}。"
            f"己塔{relay._loss(p['loss'])}，塔旁对手 {p['guards']} 人。"
            f"其他接线人初筛 {p['candidates']} 人，传塔{defense.GATES[p['tp']]}。"
        )
    raise ValueError("Unknown question")


def prompt(p):
    stage = p["stage"]
    name, why = _why(stage, p)
    return dict(stage=stage, origin=p["origin"], name=name, why=why, scene=problem(p))


def evidence(r):
    facts = []
    if r["cut"]:
        facts.append(CUT[r["cut"]])
    if r["step"] is not None:
        facts.append(f"较上秒移动 {round(r['step'])}")
    for name, label in (
        ("incoming", "本人受击"),
        ("outgoing", "本人打到英雄"),
        ("local", "局部英雄伤害"),
    ):
        if r[name]:
            facts.append(f"{label} {r[name]} 次")
    names = dict(
        creep="对兵", neutral="对野", tower="对塔", tower_in="受塔击", travel_cast="位移施放"
    )
    for k, n in sorted(r["actions"].items()):
        facts.append(f"{names[k]} {n} 次")
    if r["death"]:
        facts.append("出现本人死亡相关记录")
    facts.extend(MARK[k] for k in r["marks"] if k != "transfer")
    return facts


def payment(p):
    title = f"{KINDS[p['kind']]} +{p['gold']}"
    if p["kind"] == "other":
        return title + "，不计入线野"
    if p["status"] == "truncated":
        return title + "，末秒无收账采样"
    if p["status"] == "unlocated":
        return title + "，账平但未核到附近同类资源"
    if p["status"] != "linked":
        return title + "，所在账期未对平"
    contact = clock(p["contact"])
    if p["damage"] is None:
        return title + f"，{contact} 附近有同类资源，命中待核"
    return title + f"，{clock(p['damage'])} 同类命中，{contact} 近处可见，账平"


def batch(b):
    return f"{clock(b['at'])} · 第 {b['batch']} 批 · {amount(b['gold'])}"


def title(s, batches):
    left, right = s["left"], s["right"]
    if left is None and right is None:
        return "整窗没有符合条件的收款"
    if left is None:
        return f"窗口开始 → {clock(batches[right]['at'])}"
    if right is None:
        return f"{clock(batches[left]['at'])} → 窗口结束"
    a, b = batches[left], batches[right]
    if a["at"] == b["at"]:
        return f"{clock(a['at'])} 第 {a['batch']} → {b['batch']} 批"
    return f"{clock(a['at'])} → {clock(b['at'])}"


def parts(values):
    return "、".join(f"{label} {values[k]} 秒" for k, label in PARTS.items() if values.get(k))


def breakdown(a):
    if not a["split"]:
        return ""
    return parts(split_totals(a["split"])) + "。"


def reentry_note(b):
    resource = b["resource"]
    if resource is None:
        return ""
    start = resource["since"]
    outcome = "、".join(
        f"{name} {resource['states'].count(k)} 秒"
        for k, name in READINESS.items()
        if k in resource["states"]
    )
    name = "敌兵" if resource["kind"] == "creep" else "野怪"
    body = f"{clock(start)} 起，身边持续能看到同一只{name}。{outcome}。"
    if resource["recheck"]:
        scales = "、".join(
            f"{n} 单位时为 {u} 秒"
            for n, u in sorted(resource["scales"].items(), key=lambda x: int(x[0]))
        )
        body += f"改用不同移动尺度复查，每秒 {scales}。可回看出手时机，不能据此判定漏钱。"
    return body


def _detail(b):
    work = "、".join(
        f"{JOB[k]} {len(v)} 秒" for k, v in sorted(b["jobs"].items(), key=lambda item: item[1][0])
    )
    body = (
        f"{clock(b['start'])} 起，{work}。"
        f"{clock(b['resume'])} 重新在线野旁出手，距任务开始 {b['until']} 秒。"
    )
    if b["pressure_only"]:
        body += "只见受击，不能据此认定本人主动改道。"
    if b["recovery"]:
        body += (
            f"最后一次任务证据在 {clock(b['last'])}。恢复出手前另有{allocation(b['recovery'])}。"
        )
    if b["after"]:
        body += f"重新出手到下一批入账还隔 {b['after']} 秒。"
    else:
        body += "重新出手与下一批收款在同一秒。"
    return body + reentry_note(b)


def diagnosis(s):
    a = s["audit"]
    if a["reasons"]:
        facts = "、".join(REASON[k] for k in a["reasons"])
        return [facts + "。保留能核实的活动与收款，不据此归因整段。"]
    if a["blocks"]:
        return [_detail(b) for b in a["blocks"]]
    if a["loop"]:
        r = a["loop"]
        return [
            f"{clock(r['turn'])} 距起点最远约 {r['distance']}。又在起点附近动手。"
            "核对绕路时的敌情、队友和下一波线，不能直接断定白走。"
        ]
    if a["status"] == "working":
        msg = "上一批到账后首秒已有线野出手，后续仍要看是否持续。"
        if all(k in ("creep", "neutral", "mixed") for k in s["budget"]):
            msg = "每秒都能核到线野旁出手。仅凭收款间隔无法判断清线或打野快慢。"
    elif a["status"] == "wave":
        msg = "有等兵迹象。只计核实兵线持续推进与本人停留重合的秒数。"
    elif a["status"] == "move":
        msg = "可见位移。只凭行走无法判断是换区、躲人还是别的目的。"
    else:
        msg = "已核到两端，但中间没有充分证据把停留归到某次改道。"
    return [msg, f"{clock(a['first'])} 首次在线野旁出手，{clock(a['hit'])} 有与下一批相符的命中。"]


def question(s):
    a = s["audit"]
    if a["blocks"]:
        pivot = max(a["blocks"], key=lambda b: (not b["pressure_only"], b["seconds"], b["until"]))[
            "pivot"
        ]
        return FOLLOW[pivot["kind"]]
    return dict(
        loop="回到原处前，原资源还在吗？沿途有什么必须处理的威胁？",
        wave="兵何时接近？自己是否已经在兵旁？",
        move="第一处新资源在哪里出现？从出发到第一下用了多久？",
        working="第一下和收款隔了多久？还有多少没到账的出手？",
        broken="先定位断点，再分段回看，避免沿跳变猜方向。",
        unproven="先检查接触、同类命中和对账，再判断发育有没有恢复。",
        other="切回线野收款，核对其他收入是否插在一次改道中间。",
        same="看接收批次，不给同一秒的先后两批各算一秒。",
        edge="保留边缘时间，不向窗口外补造另一端。",
        unclear="优先核对身边资源、生命和队友状态。缺少信息就保留未知。",
    )[a["status"]]


def overview(t):
    n = t["coverage"]
    total = t["total"]
    counts = t["clocks"]["farm"]["summary"]
    gross, certain, task = (counts[k] for k in ("all", "located", "switched"))
    facts = [
        f"定位 {total['located']} 秒，能对账 {total['balanced']} 秒。"
        f"线野实收 {total['farm']}，其中能核到同段接触、命中与收款 {total['linked']}。"
        f"每分钟实收 {total['per_minute']:g}，其他正向收入 {total['gold'].get('other', 0)}。",
        f"队友受击信号 {n['alerts']} 次，到队友附近 {n['arrivals']} 次，"
        f"战后选路 {n['routes']} 次，换区起点 {n['rotations']} 个，"
        f"有接线安排的暂停 {n['splits']} 秒，回防比较 {n['defenses']} 次。各项可重叠。",
        f"相邻线野间隔 {gross['count']} 段，共 {gross['seconds']} 秒。"
        f"窗口首尾另计 {counts['edges']} 秒。能继续查中断的有 {certain['count']} 段，"
        f"其中 {task['count']} 段在重新出手前核到其他任务，"
        f"另有 {counts['pressure']['count']} 段只核到本人受击。",
    ]
    if counts["parts"]:
        facts.append(f"上述可追踪的 {certain['seconds']} 秒中，{parts(counts['parts'])}。")
    if counts["jobs"]:
        details = "、".join(
            f"{JOB[k]} {v} 秒"
            for k, v in sorted(counts["jobs"].items(), key=lambda x: (-x[1], x[0]))
        )
        facts.append(
            f"这些间隔总长 {task['seconds']} 秒，实际核到的任务时间中有{details}。其余时间另查。"
        )
    else:
        facts.append("未找到证据完整的任务中断。不能据此推定全程没有改道。")
    if counts["nearby"]:
        conditions = "、".join(
            f"{name} {counts['nearby'][k]} 秒"
            for k, name in READINESS.items()
            if k in counts["nearby"]
        )
        facts.append(f"任务后重新出手前，身边有同一兵或野持续可见的时段中，{conditions}。")
    return facts


# Change points compress the full review for reading, never for accounting.
MILESTONES = {
    "support": ("onsite", "site", "joined"),
    "exit": ("contact", "last", "quiet", "cover", "chase"),
    "route": ("tower_wait", "tower_wave", "near_tower", "area", "switch", "wave_wait"),
    "relay": ("rotation", "ally_hit"),
    "defense": ("failed", "cast", "landed", "arrive", "defended", "original_hit", "other_hit"),
    "life": ("refill", "fountain", "respawn"),
}
TOPICS = dict(**STAGE, life="回补与断点", money="实收")
TOPICS["route"] = "战后、收线与转野"


def milestones(t):
    """Only show new decision states. Meeting a threshold is not a personal action."""
    from collections import defaultdict

    receipts = defaultdict(list)
    for b in t["ledger"]["batches"]:
        receipts[b["at"]].append(f"第 {b['batch']} 批 · {amount(b['gold'])}")
    previous = {}
    marks = set()
    work = []
    for r in t["rows"]:
        u = r["at"]
        topics = set()
        options = []
        changes = []
        current = {}
        for p in sorted(r["pauses"], key=lambda p: p["origin"], reverse=True):
            k = p["stage"]
            current[k] = (p["origin"], p["call"], p.get("risk"), p.get("reason"), p.get("ally"))
            if previous.get(k) != current[k]:
                topics.add(k)
                options.append(f"{STAGE[k]} · {prompt(p)['name']}")
        previous = current
        new = set(r["marks"]) - marks
        marks = set(r["marks"])
        for k, keys in MILESTONES.items():
            for clue in keys:
                if clue in new:
                    topics.add(k)
                    changes.append(MARK[clue])
        if r["work"] and (r["work"] != work or r["cut"]):
            topics.add("route")
            changes.append("、".join(KINDS[k] for k in r["work"]) + "旁出手")
        work = r["work"]
        if r["cut"] or r["death"]:
            topics.add("life")
            if r["cut"]:
                changes.append(CUT[r["cut"]])
            if r["death"]:
                changes.append("出现死亡相关记录")
        money = receipts.get(u, [])
        if money:
            topics.add("money")
        if topics:
            yield dict(at=u, topics=sorted(topics), plans=options, facts=changes, receipts=money)


def turn_lines(t):
    for v in milestones(t):
        out = [clock(v["at"])]
        for key, label in (("plans", "当时比较"), ("facts", "观察"), ("receipts", "到账")):
            if v[key]:
                out.append(label + " · " + "，".join(v[key]))
        yield "- " + "　".join(out)


def _body(t):
    ledger = t["ledger"]
    batches = ledger["batches"]
    yield from overview(t)
    yield ""
    yield "### 每五分钟的去向"
    for p in t["periods"]:
        yield (
            f"- {clock(p['start'])} 至 {clock(p['end'] - 1)}　线野 {p['farm']}，"
            f"每分钟 {p['per_minute']:g}，核到接触与命中 {p['linked']}。{allocation(p['budget'])}。"
        )
    yield ""
    yield "### 先回看哪些决定"
    spans = t["clocks"]["farm"]["spans"]
    summary = t["clocks"]["farm"]["summary"]
    if not summary["review"]:
        yield "没有证据完整的任务段，不强行选题。"
    for pick in summary["review"]:
        s = spans[pick["index"]]
        b = s["audit"]["blocks"][pick["block"]]
        yield f"- 从 {clock(pick['at'])} 回看。{_detail(b)}{question(s)}"
    for item in summary["reentry"]:
        s = spans[item["index"]]
        b = s["audit"]["blocks"][item["block"]]
        period = f"{clock(item['at'])} 至 {clock(b['resume'])}"
        yield f"- {period} 可核对重新出手的时机。{reentry_note(b)}"
    if summary["longest"] is not None:
        longest = spans[summary["longest"]]
        detail = "".join(diagnosis(longest))
        yield f"- 最长间隔 {title(longest, batches)}，{longest['elapsed']} 秒。{detail}"
    yield ""
    yield "### 依次看改道与实收"
    yield ""
    yield from turn_lines(t)
    for kind, caption in (("farm", "按线野实收"), ("all", "按全部正向收入")):
        yield ""
        yield "### " + caption
        for i, s in enumerate(t["clocks"][kind]["spans"], 1):
            yield ""
            status = STATUS[s["audit"]["status"]]
            yield f"#### {i}　{title(s, batches)}　{s['elapsed']} 秒 · {status}"
            yield ""
            yield allocation(s["budget"]) + "。" + "".join(diagnosis(s))
            if detail := breakdown(s["audit"]):
                yield "- 分段计时　" + detail
            for j in s["received"]:
                yield "- " + batch(batches[j])
    yield ""
    yield "### 接收顺序"
    for b in batches:
        for i in b["ids"]:
            yield f"- {clock(b['at'])} 第 {b['batch']} 批　{payment(ledger['payments'][i])}"
    yield ""
    yield "### 逐秒活动与决策"
    for r in t["rows"]:
        yield f"- {clock(r['at'])}　{ACT[r['primary']]}　" + "、".join(evidence(r))
        for p in r["pauses"]:
            detail = prompt(p)
            title_line = f"{STAGE[p['stage']]}（起点 {clock(p['origin'])}）"
            yield f"  - {title_line}　{detail['name']}。{detail['why']}"


def notebook(data, *, local=False):
    scope = scope_label(data, local)
    lines = ["# 两笔实际收入之间", "", scope, "", LIMITS, "", SPLIT]
    for _, name, role, timeline in groups(data):
        lines.extend(["", "## " + name, "", role, ""])
        if timeline is not None:
            lines.extend(_body(timeline))
    return "\n".join(line.rstrip() for line in lines).strip() + "\n"
