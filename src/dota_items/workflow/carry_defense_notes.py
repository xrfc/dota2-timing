"""In order: the old plan, observable facts, the choice, then separate outcome evidence."""

from dota_items.data.carry_defense_choice import key
from dota_items.data.carry_relay_choice import _walk
from dota_items.data.carry_response_mobility import DETOUR

from . import carry_relay_notes as prior
from .carry_journey_notes import clock, percent
from .carry_routes_notes import _batch, payment, seconds

NAMES = dict(exercise="补位练习", prior="上轮分线练习", review="工作区匿名复盘")
CALL = dict(
    tp="交 TP 补位",
    cover="换人接线",
    trade="留在对侧压塔",
    farm="留在对侧发育",
    hold="暂缓，核实信息",
    help="先叫人协防",
    leave="先脱险",
)
WHY = dict(
    falling="己塔近四秒净掉血，没人能稳接。预计能在前兵进圈前到位，优先补这波。",
    threat="有对手在己塔旁。先在落点和路线风险较低的一侧截兵，别直接落到敌人身边。",
    protect="两侧的塔都在掉血。自己还能赶在前兵前到位，先补无人接的线，提醒另一侧队友接续推进。",
    low="己塔余血偏低。当前没有确认动手的对侧资源，能先到就提前接。",
    relief="兵已进圈，己塔正在掉血。直传受压塔比走路快，只考虑立即减压。到场前还要复核塔和视野。",
    uncovered="没人能接，留在对侧也缺少可核的资源。可以用传送争取这一波。",
    present="另一位队友已在接线位或兵旁。确认交接后留 TP，避免两人撞线。",
    moving="另一人连续靠近且预计赶得上。先问清分工，盯住最后的传送余量，转身就重看。",
    pressure="己塔近期没有净掉血。对侧已有我方兵和推进依据，继续施压，随时看两侧血量。",
    exchange="回防缺少可用的及时路线，对侧推进仍成立。提醒队友守塔，保留换塔机会，别单独越塔。",
    engaged="己塔近期没有净掉血，眼前仍能核到刚打过的野。先收当前资源，塔压变化立即重看。",
    visible="己塔压力暂轻，对侧还能接近可见的野怪。先留 TP，盯住下一次掉血。",
    pending="刚用过传送类道具，去向还未核清。别重复安排一次传送。",
    danger="本人正在承压或身边有风险。先保撤出，不能假设能在这里完整读条。",
    state="本人生命或行动能力不明，先核能否安全行动。",
    local="身边还有己塔掉血，离开前先分配两边防守。",
    multiple="另有己塔也在掉血。先分人，别让所有人都去同一处。",
    contested="接线点本身有危险。即使能落地，也先等支援或补视野。",
    missing="原接线人的连续观察中断。先确认人在哪里，避免重复回防。",
    history="同塔生命或连续变化不明，暂时无法比较两侧损失。",
    unsafe="所有落点或后续路线都有风险或缺证。先叫人在安全一侧接应。",
    scroll="卷轴条件没通过，别预支一次传送。尽快找人接替。",
    late="即使按所选条件传塔也赶不上前兵。先叫人处理，在塔旁重新核对是否还值得减压。",
    recheck="暂时没有证据支持立即花 TP 或留在对侧。先核兵线和队友位置。",
)
BLOCK = dict(
    **prior.BLOCK,
    history="塔的连续血量不明",
    fragile="余血不超过近四秒实降",
    path="接近路线有风险",
    landing="落点有风险",
    no_decline="未核到塔掉血",
    no_creeps="塔旁未见我方兵",
    no_support="缺少接应或本人出手依据",
    slot_unknown="卷轴栏未读全",
    absent="未见卷轴",
    ambiguous="卷轴实例不唯一或类型不符",
    special_slot="不在专用栏",
    activated="未激活",
    hidden="隐藏中",
    phase="正在施放",
    activated_unknown="激活状态不明",
    hidden_unknown="隐藏状态不明",
    phase_unknown="施放阶段不明",
    cooldown_unknown="冷却未知",
    cooldown_positive="冷却读数为正，倒计时待核",
    cooling="冷却中",
    mana_unknown="蓝量或消耗不明",
    mana="蓝量不足",
    count_unknown="数量不明",
    empty="已无次数",
    control_unknown="控制状态未知",
    muted="物品禁用",
    rooted="缠绕",
    stunned="眩晕",
    hexed="变形",
    pending="传送去向待核",
)
GATES = dict(
    before="可赶在兵前",
    relief="只试立即减压",
    late="预计晚于前兵",
    unsafe="落点或路线待核",
    scroll="卷轴条件未过",
    pending="施放待核",
    start="起读有风险",
)
RECEIVER = dict(**prior.STATE, missing="位置缺失", not_yet="己塔已掉血，人还在路上")
ATTEMPT = dict(
    received="已有相符的接线出手",
    clock="进圈时限中断",
    tower="目标塔改变",
    cohort="前兵脱离原批次",
    restored="原人恢复接线条件",
    walk="又能步行赶到",
    unknown="本人脚程待核",
    reassigned="分线人选改变",
    end="观察截止",
)
INDEX = dict(
    none="没有明确分线安排",
    clock="分线时无可用的同塔时限",
    unmet="未同时满足两项",
    opened="进入比较",
)
STOP = dict(**prior.STOP, next="进入下一次补位比较")
JUMP = dict(
    cast="缺少段内唯一的近期传送记录",
    step="跳变距离或施放间隔不足",
    moved="读条期间已离开起点",
    competing="同段还有位移或施放记录不符",
    overlap="附近有多座可能的塔",
    distant="未到已知己塔附近",
    changed="塔的连续观察中断",
    unlisted="原先未列出这座塔",
)
LIMITS = (
    "塔心只作假设落点。未见风险不保证安全，也不保证能选中、读完或保住塔。"
    "步行只估到接线点 650 内，进圈按距塔 1200 算。塔血变化是净值。"
)
MONEY = (
    "只算本人的实收。线野收入须在同段内核到接触、同类命中、收款及对账。"
    "打到同类目标不能锁定具体单位。未走路线没有可核收益。"
)


def groups(data):
    for name in ("exercise", "prior", "review"):
        if name in data:
            for code, letter, team in zip("ab", "甲乙", data[name]["teams"], strict=True):
                yield f"{name}-{code}", NAMES[name], letter, team


def summary(team, side):
    if team["role"] != "qualified":
        return f"{side}方{prior.ROLE[team['role']]}，不选替代人。"
    s = team["summary"]
    return (
        f"{side}方核到 {s['rotations']} 个打野命中秒，形成 {s['sources']} 个换区起点。"
        f"其中 {s['states'].get('none', 0)} 个没有明确分线安排，"
        f"{s['states'].get('clock', 0)} 个缺少同塔时限，"
        f"{s['states'].get('unmet', 0)} 个未同时满足失效和步行已晚。"
        f"共 {s['cases']} 次回防比较、{s['seconds']} 个暂停。相邻秒共用同一段证据。"
    )


def _when(t):
    return "未核到" if t is None else clock(t)


def _reasons(items):
    return "、".join(BLOCK[k] for k in items)


def coverage(team):
    lines = []
    for r in team["index"]:
        items = [clock(r["at"]), INDEX[r["status"]]]
        if r["missing"]:
            items.append(f"分线但无时限 {r['missing']} 秒")
        for p in r["attempts"]:
            msg = f"{clock(p['at'])} 交给队友 {p['ally']}"
            if p["lost"] is not None:
                msg += f"，{clock(p['lost'])} {RECEIVER[p['cause']]}，直回{margin(p['margin'])}"
            msg += f"，{clock(p['end'])} {ATTEMPT[p['reason']]}"
            items.append(msg)
        lines.append(" · ".join(items))
    return lines


def margin(n):
    if n is None:
        return "时差未知"
    return "刚好" if n == 0 else ("还余 " if n > 0 else "晚 ") + seconds(abs(n))


def timeline(c):
    rows = []
    p, s = c["plan"], c["support"]
    if s:
        rows.extend(
            [
                (s["signal"], "队友接战"),
                (s["near"], "本人到附近"),
                (s["last"], "最后交手"),
                (c["route"], "交手暂停"),
            ]
        )
    before = c["prior"]
    rows.extend(
        [
            (before["at"], prior.SOURCE[before["kind"]]),
            (c["hit"], "换区打野"),
            (p["at"], f"可交队友 {p['ally']}"),
            (p["lost"], RECEIVER[p["cause"]]),
            (p["late"], "直回已晚"),
        ]
    )
    return [dict(at=t, what=k) for t, k in sorted(rows, key=lambda a: a[0])]


def lead(c):
    p = c["plan"]
    return (
        f"{clock(p['at'])} 队友 {p['ally']} {RECEIVER[p['state']]}。"
        f"{clock(p['lost'])} {RECEIVER[p['cause']]}，当时直回{margin(p['margin'])}。"
        f"{clock(c['at'])} 两项条件同时成立。"
    )


def _farm(farm):
    opt = farm["option"]
    if not opt:
        return dict(ready=False, title="打野依据不足", detail=_reasons(farm["blocks"]))
    active = farm["active"]
    title = f"有 {opt['count']} 只可见野怪"
    detail = f"{prior.LANE[opt['lane']]}，相距 {opt['distance']}，接近约 {seconds(opt['walk'])}。"
    if active:
        detail += f"{clock(active[-1])} 刚在同群附近出手，离开会中断这组。"
    else:
        detail += "近期未核到本人仍在打这组。"
    if farm["blocks"]:
        detail += _reasons(farm["blocks"]) + "。"
    return dict(ready=farm["available"], title=title, detail=detail)


def _trade(push):
    if not push:
        return dict(
            ready=False,
            title="未核到近处推塔机会",
            detail="对侧 1800 内未见可比的敌塔，或无法确认分处两侧。",
        )
    title = f"敌塔 {percent(push['hp'])} · {prior._loss(push['loss'])}"
    detail = f"相距 {push['distance']}，塔旁有我方兵 {push['creeps']}、队友 {push['allies']}。"
    if push["active"]:
        detail += f"{clock(push['active'][-1])} 本人有相符打塔动作。"
    if push["blocks"]:
        detail += _reasons(push["blocks"]) + "。"
    else:
        detail += "离开会放下当前推进机会，能否换到塔待核。"
    return dict(ready=push["available"], title=title, detail=detail)


def _gate(kit):
    g = kit["item"]
    state = "卷轴条件通过" if kit["ready"] else _reasons(kit["blocks"])
    details = []
    if g:
        details.append(f"余 {g['count']} 张" if g["count"] is not None else "数量未知")
        if kit["mana"] is not None and g["cost"] is not None:
            details.append(f"蓝量 {kit['mana']}，消耗 {g['cost']:g}")
        if g["cooldown"] == "zero":
            details.append("冷却为零")
        elif g["seconds"] is not None:
            details.append(f"冷却读数 {g['seconds']:g}")
    if kit["boots"]:
        details.append("远行鞋不另计")
    if kit["recent"] is not None:
        details.append(f"{clock(kit['recent'])} 已有传送类记录")
    return dict(ready=kit["ready"], state=state, detail=" · ".join(details))


def _anchor(g):
    title = f"塔 {g['label']} · " + ("目标己塔" if g["goal"] else prior.LANE[g["lane"]])
    land = _reasons(g["risks"]) or "未见近险"
    route = _reasons(g["route"]) or "未见近险"
    return dict(
        label=g["label"],
        name=title,
        walk=g["walk"],
        slow=g["slow"],
        goal=g["goal"],
        clear=not g["blocks"],
        state=_reasons(g["blocks"]) or "可试算",
        health=f"余 {percent(g['hp'])} · {prior._loss(g['loss'])}",
        land=land,
        route=route,
        gap=g["distance"],
    )


def scene(v):
    p, w, a = v["pressure"], v["wave"], v["actor"]
    actor = f"本人血量 {percent(a['hp'])} · " + (
        _reasons(a["warnings"] + a["risks"]) or "起读处未见近险"
    )
    front = _reasons(p["front"]) or "接线点未见近险"
    tower = f"塔旁对手 {p['guards']}、队友 {p['allies']}，另有 {p['other']} 座己塔掉血。{front}。"
    return dict(
        eta=w["eta"],
        lane=prior.LANE[w["lane"]],
        hp=percent(p["hp"]),
        loss=prior._loss(p["loss"]),
        falling=p["falling"],
        low=p["low"],
        inside=p["inside"],
        count=v["tracked"],
        tower=tower,
        walk=v["direct"]["walk"],
        slow=_walk(v["direct"], DETOUR),
        actor=actor,
        depart=not a["warnings"] and not a["risks"],
        speed=a["speed"],
        basis="近期位移" if a["recent"] else "移动速度字段",
        direct=_reasons(v["direct"]["risks"]) or "直路未见近险",
        gate=_gate(v["kit"]),
        anchors=[_anchor(g) for g in v["anchors"]],
        people=[dict(**prior._mate(m), ready=m["ready"]) for m in v["allies"]],
        failure=RECEIVER[v["failure"]],
        farm=_farm(v["farm"]),
        trade=_trade(v["push"]),
    )


def conclusion(d):
    title = CALL[d["call"]]
    if d["call"] == "tp":
        title += f" · 塔 {d['best']['via']}"
    elif d["call"] == "cover":
        title += f" · 队友 {d['ally']}"
        if d["local"]:
            title += f"，{CALL[d['local']]}"
    return title


def variants(p):
    d = p["decision"]
    for args, msg in (
        ((3, 0, False, "moving"), "改用 3 秒读条"),
        ((5, 2, False, "moving"), "本人再等 2 秒"),
        ((5, 0, True, "moving"), "多走两成"),
        ((5, 0, False, "present"), "只认已到场"),
        ((5, 0, False, "none"), "撤掉替补假设"),
    ):
        a = d["choices"][d["trials"][key(*args)]]
        if conclusion(a) != conclusion(d) or a["reason"] != d["reason"]:
            yield f"{msg} → {conclusion(a)}。{WHY[a['reason']]}"


def _ledger(c, ids):
    return _batch([r for r in c["actual"]["money"]["rows"] if r["id"] in ids])


def _shift(z):
    if not z or z["net"] is None:
        return "缺少连续的血量记录。"
    text = f"跟到 {clock(z['through'])}，{prior._loss(z['net'])}"
    if z["first"] is not None:
        text += f"，{clock(z['first'])} 首次低于暂停时"
    return text + "。"


def _visit(r):
    name = "本人" if not r["label"] else f"队友 {r['label']}"
    items = [name]
    for k, desc in (
        ("catch", "到接线点"),
        ("near", "靠近同批兵"),
        ("hit", "有相符出手"),
        ("ambiguous", "附近另有兵群"),
    ):
        if r[k] is not None:
            items.append(f"{clock(r[k])} {desc}")
    if len(items) == 1:
        items.append("缺少到位记录")
    return " · ".join(items)


def _compare(c, p, z):
    """Only compare a measured arrival with the clock for the same anchor."""
    t = z["at"]
    a, d = c["actual"], p["decision"]
    j = a["jump"]
    if a["landed"] and j["cast"] >= t:
        match = next((g for g in p["view"]["anchors"] if g["label"] == j["anchor"]), None)
        arrived = z["visits"][0]["catch"]
        if match and match["walk"] is not None and arrived is not None:
            estimate = 5 + match["walk"]
            yield (
                f"从暂停算，按 5 秒读条经塔 {match['label']} 到接线点约 {seconds(estimate)}，"
                f"实际用时 {seconds(arrived - t)}，其中施放前等了 {seconds(j['cast'] - t)}。"
            )
    if d["ally"]:
        peer = next(r for r in z["visits"] if r["label"] == d["ally"])
        action = _when(peer["hit"])
        yield f"默认候选队友 {d['ally']} 靠近同批兵 {_when(peer['near'])}，相符出手 {action}。"


def following(c, i):
    z = c["actual"]["later"][i]
    p = c["pauses"][i]
    if z["at"] != p["view"]["at"]:
        raise ValueError("Mismatched pause and evidence")
    brief = f"同批兵进圈 {_when(z['entry'])} · 原前兵进圈 {_when(z['lead'])}"
    if z["lost"] is not None:
        noun = "同批兵" if z["status"] == "wave" else "目标塔"
        brief += f" · {clock(z['lost'])} {noun}失去连续观察"
    ids = {0, c["plan"]["ally"]}
    visits = [
        _visit(r)
        for r in z["visits"]
        if r["label"] in ids or r["near"] is not None or r["catch"] is not None
    ]
    home = "己塔" + _shift(z["own"])
    opposite = "敌塔" + _shift(z["enemy"]) if z["enemy"] else "未跟到可比的对侧敌塔。"
    if z["enemy"]:
        opposite += f"本人相符的打塔动作 {_when(z['enemy']['hit'])}。"
    farm = f"本人接着打这组野的时间 · {_when(z['farm'])}。"
    if not p["view"]["farm"]["option"]:
        farm = "暂停时未核到可跟踪的野群。"
    return dict(
        wave=brief,
        compare=list(_compare(c, p, z)),
        visits=visits,
        home=home,
        opposite=opposite,
        farm=farm,
        first=_ledger(c, z["first"]),
        earned=_ledger(c, z["earned"]),
    )


def _cast(a):
    casts = "、".join(map(clock, a["casts"])) or "未见"
    head = f"传送类施放 {casts}。"
    j = a["jump"]
    if not j:
        return head + (
            "未核到相符跳变，无法区分取消、中断与缺证。" if a["casts"] else "未见可核的传塔轨迹。"
        )
    text = head + f"{clock(j['at'])} 跳变 {j['distance']}。"
    if not j["linked"]:
        return text + JUMP[j["reason"]] + "，不跨段归因。"
    text += f"距塔 {j['anchor']} 的塔心 {j['gap']}，轨迹与传塔相符，不能证明具体机制。"
    if a["landed"] is None:
        text += "到达时已触发截止。"
    return text


def story(c):
    a = c["actual"]
    changes = []
    last = None
    for p in c["pauses"]:
        d = p["decision"]
        tag = (conclusion(d), d["reason"])
        if last != tag:
            changes.append(f"{clock(p['view']['at'])}　{tag[0]}。{WHY[tag[1]]}")
            last = tag
    actions = [
        clock(row["at"]) + "　" + "、".join(prior.ACTIONS[k] for k in row["kinds"])
        for row in a["actions"]
    ]
    m = a["money"]
    return dict(
        cast=_cast(a),
        changes=changes,
        actions=actions or ["观察内未见可核动作"],
        received=[payment(r) for r in m["rows"]] or ["观察内未见本人正向收款"],
        after=None if m["after_landing"] is None else _ledger(c, m["after_landing"]),
        stop=f"{clock(a['end'])} 截止 · {STOP[a['reason']]}，截止秒的动作和钱不计。",
        next=[following(c, i) for i in range(len(a["later"]))],
    )


def _section(c):
    p = c["pauses"][0]
    d = p["decision"]
    f = scene(p["view"])
    text = story(c)
    z = text["next"][0]
    yield "### " + clock(c["at"]) + "　" + conclusion(d)
    yield " → ".join(clock(q["at"]) + " " + q["what"] for q in timeline(c))
    yield lead(c)
    yield (
        f"{f['lane']}同批兵 {f['count']} 只，{f['inside']} 只已进圈。"
        f"前兵还需 {seconds(f['eta'])}，直接走 {seconds(f['walk'])}。{f['direct']}。"
        f"己塔 {f['hp']}，近四秒{f['loss']}。{f['tower']}"
    )
    yield "#### 三条路"
    yield f"1. **传塔**　{f['actor']}。{f['gate']['state']}。{f['gate']['detail']}"
    for a in f["anchors"]:
        yield (
            f"   - {a['name']} · {a['health']}。落点{a['land']}，后段{a['route']}。"
            f"落地后还走 {a['gap']}，约 {seconds(a['walk'])}。{a['state']}。"
        )
    yield "2. **交接**　队友编号仅在本段内有效。"
    for m in f["people"]:
        yield (
            f"   - 队友 {m['label']} · {m['state']} · {m['motion']} · {m['detail']} · "
            f"只算脚程 {seconds(m['walks']['1'])}"
        )
    yield (
        "3. **留在对侧**　"
        + f["trade"]["title"]
        + "。"
        + f["trade"]["detail"]
        + f["farm"]["title"]
        + "。"
        + f["farm"]["detail"]
    )
    yield "#### 先选，再改一个条件"
    if d["best"]:
        b = d["best"]
        yield (
            f"按 5 秒读条，经塔 {b['via']} 需 {seconds(b['time'])}，相对前兵{margin(b['spare'])}。"
            f"含落地步行，只是时间试算。{GATES[d['tp']]}。"
        )
    yield f"**{conclusion(d)}**　{WHY[d['reason']]}"
    yield from variants(p)
    yield "#### 再看实际发生了什么"
    yield text["cast"]
    yield z["wave"]
    yield from z["visits"]
    yield from z["compare"]
    yield z["home"] + z["opposite"] + z["farm"]
    yield "本人动作　" + " → ".join(text["actions"])
    yield "首批收款　" + z["first"]
    yield "首批新发育　" + z["earned"]
    if text["after"]:
        yield "相符跳变后首批新发育　" + text["after"]
    yield from text["received"]
    yield text["stop"]
    if len(text["changes"]) > 1:
        yield "默认条件下各次改判"
        yield from text["changes"]


def notebook(data, *, local=False):
    label = prior.label(data, local)
    lines = [
        "# 步行已晚，值得交 TP 吗",
        label,
        "先确认上一拍确实能交线，再比较传塔、换人、留在对侧。允许暂缓三选一。",
        LIMITS,
        MONEY,
    ]
    for _, name, side, team in groups(data):
        lines.extend([f"## {name} · {side}方", summary(team, side)])
        lines.extend(coverage(team))
        for c in team["cases"]:
            lines.extend(_section(c))
    return "\n\n".join(lines) + "\n"
