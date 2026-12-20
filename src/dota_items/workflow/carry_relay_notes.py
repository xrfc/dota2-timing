"""What was visible, what would change the choice, then what actually happened."""

from dota_items.data.carry_relay_choice import ROUTES, SCALES, _walk

from .carry_journey_notes import clock, percent
from .carry_routes_notes import _batch, payment, seconds

LABEL = dict(exercise="分线练习", prior="接续战后练习", review="工作区匿名复盘")
LANE = dict(top="上路侧", mid="中部", bot="下路侧")
CALL = dict(
    camp="多打一组再回线",
    back="自己接线",
    split="队友接线，自己留在对侧",
    help="先找队友协防",
    watch="先确认分工与资源",
    leave="先脱离危险",
    defend="先处理其他塔压",
    hold="暂缓，先确认自身状态",
)
WHY = dict(
    check_arrival="对侧资源不足。队友预计在本人最晚折返前到位，先核交接，别等完所有余量。",
    spare="绕到另一组再回线仍有余量。临走前再看兵速和队友方向。",
    finish="已打到第二组，只考虑再停留这几秒。用完余量就走。",
    after_camp="第二组已经动手。别把先前的时间再花一次，先朝接线点走。",
    tight="绕野加停留会用光余量。放掉这组，直接回线。",
    late="现在走也可能落后前兵。先朝兵线移动并叫人补位，途中重查。",
    now="敌兵已在己塔附近。别再用下一次刷新时间推算这波。",
    falling="同一座己塔正在掉血，队友尚未站稳。先回防，别等野。",
    contact="本人已在这批兵旁，先看能否处理眼前的兵。",
    cut_off="从野点回线的一段有风险。别把直回能走当成绕路也能走。",
    available="缺少能先收的另一组或可靠交接。现在回线有依据。",
    push="队友能接，这一侧还有兵和队友压塔。留在对侧发育，随时重看接线人。",
    covered="有人已在兵旁或接线位，本人对侧仍有资源。确认交接，避免撞线。",
    handoff="队友正持续靠近且预计赶得上。先确认对方会接，转身就重算。",
    avoid_double="有人在接线位置，自己留对侧的条件不齐。先问分工，别两人同收。",
    visible_camp="只见可接近的野怪，来兵尚未出现。边打边看，暂不排回线时刻。",
    no_wave="当前没有可跟的敌方小兵。先看下一次露线。",
    no_clock="兵可见，进塔时间不明。留意来兵恢复推进的时刻。",
    local="身边还有掉血的己塔。先核能否就近处理。",
    other="另有己塔在掉血。先核队友能否守住，再决定往哪一侧走。",
    multiple="多座己塔同时掉血。先分好谁守哪一座。",
    guards="来兵、接线点或己塔旁有人施压。先确认支援，别把能赶到当成能单收。",
    blocked="直回路线受阻或脚程不明。先核路径、传送和接应。",
    low="本人血量偏低。先保撤出和补给。",
    fire="本人刚受塔伤，先退出塔下。",
    hit="本人近期受到英雄伤害。先看退路。",
    burst="本人近期受击且掉血明显，先拉开距离。",
    foe="有可见敌人靠近本人。先保退路。",
    tower="当前处在敌塔近区，先离开危险位置。",
    fog="附近对手刚消失。先核视野，再安排下一组。",
    life_unknown="生命状态无法核实。先补证据。",
    control="行动受限或状态不明。暂不假设可以直接出发。",
)
BLOCK = dict(
    foe="有可见对手",
    fog="附近有刚消失的对手",
    tower="经过敌塔近区",
    low="低血量",
    life_unknown="血量未知",
    fire="刚受塔伤",
    burst="受击且明显掉血",
    hit="近期受击",
    control="受限或状态未知",
    no_resource="未见可用野怪",
    far="野点超过 1800",
    exit_unknown="退路未知",
    exit="向己方撤出的路有风险",
    speed="脚程未知",
    no_wave="未见敌兵",
    no_clock="进塔时间未知",
    taken="已打过另一组，不再排第三组",
    arrived="兵或本人已到位",
    no_slack="余量不足",
    via="从野区回线有风险",
    side="未能确认分处地图两侧",
    no_ally="无人满足交接条件",
    falling="己塔正在掉血",
    not_yet="塔已掉血，队友仍在路上",
)
STATE = dict(
    working="已在这批兵旁出手",
    beside="已在兵旁",
    stationed="守在接线点",
    approaching="持续靠近",
    leaving="正在远离",
    busy="刚在执行其他任务",
    unavailable="状态不宜接线",
    passing="方向未确认",
    guarded="位置或路线有险",
    unconfirmed="轨迹不连续",
    speed="脚程未知",
    late="预计赶不及",
    no_clock="进塔时间未知",
)
SOURCE = dict(
    creep="打兵", neutral="打野", fight="附近交手", tower="打塔", mixed="多种动作", move="仅见位置"
)
STOP = dict(
    complete="满 30 秒",
    truncated="到观察上限",
    battle="附近重新交手",
    jump="位置跳变",
    alert="新支援信号",
    life="死亡或复活",
    gap="位置中断",
    identity="实体变化",
)
INDEX = dict(
    **STOP,
    ready="开题",
    repeat="同处连续命中",
    local="未见连续换区",
    follow="归入前段",
    busy="还在交手",
    boundary="无后续秒",
    missing="本人位置缺失",
    distant="未见近处野怪",
    ambiguous="附近野群难区分",
)
ROLE = dict(
    incomplete_lane="分路信息不全",
    ambiguous_lane="分路有歧义",
    pair_missing="优势路人数不符",
    hits_missing="正补信息不全",
    small_gap="正补差距不足 25",
)
BASIS = dict(sites="不同营地", apart="相隔较远的另一群，营地待核", started="已动手的第二组")
COURSE = dict(
    back="本人在这批兵旁出手",
    camp="先打另一组，后在这批兵旁出手",
    split="队友在这批兵旁出手，本人在对侧打野并留在那一侧",
    friend="见队友在兵旁出手，本人对侧发育证据不足",
    both="本人和队友都在这批兵旁出手",
    mixed="本人打兵前后还有打野动作，换组先后不明",
    next="打到另一组，未核到这批兵旁的出手",
    unconfirmed="未核到另一组或这批兵旁的出手",
)
ACTIONS = dict(
    **SOURCE,
    moved="离开起点超过 1000",
    tower_in="受到塔伤",
    travel_cast="使用位移或传送",
    extra="打另一组野",
    remote="打野，近处野群未核清",
)
ENTRY = dict(no_tower="无对应己塔", lost="前兵失去连续观察", cut="截断前未见", tower="同塔观察中断")
LIMITS = (
    "只按本方当时可见的兵、队友和塔压试算。直行到目标 650 内，塔旁按 1200 观察。"
    "未计寻路、传送、出手与清完所需时间，不能预测未走路线的收入。"
)
MONEY = (
    "只列本人收到的金币。线野小计要求段内接触、同类命中、收款和对账齐全。"
    "兵旁出手无法锁定受击单位、补刀归属或队内约定。"
)


def label(data, local):
    if set(data) != ({"review"} if local else {"exercise", "prior"}):
        raise ValueError("Report scope changed")
    return "工作区匿名复盘 · 请勿外传" if local else "独立构造练习 · 无真实对局"


def groups(data):
    for key in ("exercise", "prior", "review"):
        if key not in data:
            continue
        for letter, side, team in zip("ab", "甲乙", data[key]["teams"], strict=True):
            yield f"{key}-{letter}", LABEL[key], side, team


def summary(team, side):
    s = team["summary"]
    if team["role"] != "qualified":
        return f"{side}方{ROLE[team['role']]}，不选替代人。"
    return (
        f"{side}方 {s['hits']} 个打野命中秒，确定 {s['points']} 个换区起点，"
        f"其中 {s['linked']} 个可接上战后路线。"
        f"共 {s['seconds']} 个逐秒暂停，{s['waves']} 个能见来兵，{s['timed']} 个可核进圈时间，"
        f"{s['camp']} 个可见另一组或其余野怪，{s['allies']} 个有候选接线人，"
        f"{s['all_three']} 个同时满足三条路的默认条件。相邻暂停不能当作独立样本。"
    )


def coverage(team):
    return [f"{clock(r['at'])} · {INDEX[r['state']]}" for r in team["index"]]


def lead(case):
    p = case["prior"]
    text = (
        f"{clock(p['at'])} {SOURCE[p['kind']]}，与打野处相距 {p['distance']}。"
        f"{clock(case['hit'])} 在野怪旁出手。"
    )
    if case["route"] is not None:
        text += f"接续 {clock(case['route'])} 的战后路线。"
    return text


def _loss(n):
    if n is None:
        return "变化未知"
    return "未净掉血" if n <= 0 else f"净掉 {n:g} 个百分点"


def _risks(keys):
    return "、".join(BLOCK[k] for k in keys)


def _pack(r, title):
    if not r:
        return "缺少可见野怪"
    details = [title, f"{LANE[r['lane']]} {r['count']} 只", f"距离 {r['distance']}"]
    if r["risks"]:
        details.append(_risks(r["risks"]))
    if r["back"] is None:
        details.append("退路未知")
    elif r["back"]:
        details.append("退路" + _risks(r["back"]))
    return " · ".join(details)


def _mate(m):
    gain = m["gain"]
    motion = "两秒轨迹未知"
    if gain is not None:
        motion = (
            f"两秒靠近 {gain}" if gain > 0 else f"两秒远离 {-gain}" if gain else "两秒净距离未变"
        )
    text = f"血量 {percent(m['hp'])}"
    if m["previous"] is not None:
        text += f" · {clock(m['previous'])} 有相符的打兵动作"
    if m["warnings"] or m["risks"]:
        text += " · " + _risks(m["warnings"] or m["risks"])
    return dict(
        label=m["label"],
        state=STATE[m["state"]],
        moving=m["state"] == "approaching",
        motion=motion,
        detail=text,
        gap=f"距接线点 {m['distance']} · 距兵 {m['front']}",
        walks={str(f): 0 if m["eta"] == 0 else _walk(m, f) for f in SCALES},
    )


def _trade(v):
    p, wave = v["pressure"], v["wave"]
    if p["local"]:
        return "本人附近还有己塔掉血。离开这侧之前，先确认谁能守。"
    if p["other"]:
        return "还有别处要守。先问谁能处理那座塔，别把两处都交给一个人。"
    if p["guards"]:
        return "对手就在接线区。单人能走到，也可能无法安全收下这波。"
    if wave and wave["tower"] and (wave["tower"]["loss"] or 0) > 0:
        return "己塔近四秒已在掉血。留在野区要先确认接线人已经到位。"
    if p["push"]:
        return "回线会离开本侧的推进机会。兵或接应撤走后，要重新比较留场的价值。"
    if not wave:
        return "没有可靠的接线位置。先看本侧还能收什么，兵线露头就重选。"
    if v["stay"] and v["across"]:
        return "折返会离开眼前的对侧野点。交接落空、兵线加快或对手露面都要重选。"
    return "没有核到对侧可收的野点。野怪重新出现或队友转向时再看。"


def scene(v):
    """A blind prompt can be prepared without any decision or future row."""
    w, actor, p = v["wave"], v["actor"], v["pressure"]
    speed = actor["speed"]
    basis = ("近期脚程" if actor["recent"] else "移速字段") + f" {speed:g}" if speed else "脚程未知"
    life = f"本人在{LANE[actor['lane']]} · 血量 {percent(actor['hp'])} · {basis}"
    if actor["warnings"] or actor["risks"]:
        life += " · " + _risks(actor["warnings"] + actor["risks"])
    line = "未见敌方来兵"
    tower = "缺少可靠进塔轨迹"
    eta = w and w["eta"]
    if w:
        line = (
            f"第 {w['number']} 批 · {LANE[w['lane']]} {w['count']} 只 · "
            f"本人距前兵 {w['distance']}，距接线点 {w['catch']}"
        )
        g = w["tower"]
        if g:
            tower = (
                f"前兵距塔 {g['distance']} · 己塔血量 {percent(g['hp'])} · 近四秒{_loss(g['loss'])}"
            )
    pressure = (f"接线区可见对手 {p['guards']} · " if w else "") + f"身边队友 {p['support']}"
    if p["other"]:
        pressure += f" · 另有 {p['other']} 座己塔掉血，其中 {p['local']} 座在本人附近"
    elif not p["visible_towers"]:
        pressure += " · 未见己塔"
    else:
        pressure += " · 未见其他己塔净掉血"
    if p["push"]:
        pressure += f" · 本侧有兵和队友压制 {p['push']} 座敌塔"
    camp = _pack(v["camp"], BASIS.get(v["basis"]))
    if v["started"] is not None:
        camp = f"{clock(v['started'])} 已打到另一组 · " + camp
    if v["onward"] and v["onward"]["risks"]:
        camp += " · 转线时" + _risks(v["onward"]["risks"])
    stay = _pack(v["stay"], "仍在这一组" if v["stay"] and v["stay"]["current"] else "对侧的另一组")
    if not v["across"]:
        stay = "未见本人与接线点分处地图上下两侧"
    direct = "未见接线点"
    if v["direct"]:
        direct = "本人已在这批兵旁" if v["direct"]["already"] else f"本人距接线点 {w['catch']}"
        direct += " · " + (_risks(v["direct"]["risks"]) or "直路上未见明确威胁")
    return dict(
        actor=life,
        wave=line,
        tower=tower,
        eta=eta,
        pressure=pressure,
        trade=_trade(v),
        camp=camp,
        stay=stay,
        back=direct,
        started=v["started"] is not None,
        allies=[_mate(m) for m in v["allies"]],
        wave_no=w and w["number"],
    )


def margin(value):
    if value is None:
        return "未知"
    if value < 0:
        return f"差 {-value:g} 秒"
    return f"余 {value:g} 秒" if value else "刚好用尽"


def budget(clocks, dwell=4):
    room = clocks["room"]
    after = None if room is None else round(room - dwell, 1)
    return (
        f"直回步行 {seconds(clocks['direct'])}，{margin(clocks['leave'])}。"
        f"去野 {seconds(clocks['out'])}，再到线 {seconds(clocks['via'])}，"
        f"停留前{margin(room)}，再停 {dwell} 秒后{margin(after)}。"
    )


def _target(result, eta):
    lines = []
    if not result:
        return ["这秒没有可冻结的兵群，后来露出的兵另起一批。"]
    lead = result["lead"]
    if lead is None:
        lines.append(f"前兵进圈未核到 · {ENTRY[result['status']]}。")
    else:
        note = ""
        if eta is not None:
            delta = round(lead - eta, 1)
            if delta:
                note = f"，比估计{'晚' if delta > 0 else '早'} {abs(delta):g} 秒"
            else:
                note = "，与估计一致"
        lines.append(f"{clock(lead)} 这只前兵进入同一座己塔的压力圈{note}。")
    if result["entry"] is not None and result["entry"] != lead:
        lines.append(f"{clock(result['entry'])} 同批其他兵先进入压力圈。")
    if result["lost"] is not None:
        lines.append(f"{clock(result['lost'])} 起这批兵不再连续可见，后来出现的兵不接算。")
    tower = result["tower"]
    if tower:
        first = tower["first"]
        start = f"{clock(first)} 首次低于暂停时血量，" if first is not None else ""
        lines.append(f"己塔{start}截至 {clock(tower['through'])} {_loss(tower['net'])}。")
    return lines


def _window(plan):
    if not plan:
        return ""
    n = plan["teammate"]
    text = f"默认条件下，{clock(plan['at'])} "
    if n:
        text += f"队友 {n} {STATE.get(plan['state'], '无法定位')}，"
    text += f"建议本人回线，直回{margin(plan['leave'])}。"
    if plan["moving"]:
        return text + "此前已开始接近。"
    if plan["late"] is not None:
        if plan["last_fit"] is not None:
            text += f"{clock(plan['last_fit'])} 尚能赶到，"
        text += f"{clock(plan['late'])} 首次预计赶不上前兵。"
    if start := plan["began"]:
        offset = "同秒" if not start["lag"] else f"{start['lag']} 秒后"
        text += f"本人{offset}开始连续靠近，按起步当时的来兵与脚程，{margin(start['leave'])}。"
    else:
        text += "这段持续建议内未核到同目标起步。"
    return text


def _handoff(label, target):
    if not label or not target:
        return ""
    helper = next((v for v in target["visits"] if v["label"] == label), None)
    text = f"原候选队友 {label} "
    if not helper:
        return text + "未核到与这批兵接近。"
    if helper["hit"] is None:
        return text + "只核到接近，未单独核到出手。"
    return text + f"在 {clock(helper['hit'])} 有相符的兵旁出手。"


def following(c, i):
    """Only the reveal reads the matched cohort, movements, and payments."""
    p = c["pauses"][i]
    at, w = p["view"]["at"], p["view"]["wave"]
    result = c["actual"]["later"][i]
    if result["at"] != at:
        raise ValueError("Mismatched reveal")
    target = result["wave"]
    eta = at + w["eta"] if w and w["eta"] is not None else None
    who = []
    for v in target["visits"] if target else []:
        person = f"队友 {v['label']}" if v["label"] else "本人"
        strike = (
            f"{clock(v['hit'])} 在兵旁出手" if v["hit"] is not None else "未核到单一兵群旁的出手"
        )
        if v["ambiguous"] is not None:
            strike += f" · {clock(v['ambiguous'])} 附近还有别的兵"
        who.append(f"{person} · {clock(v['near'])} 靠近 · {strike}")
    turn = target and target["turn"]
    motion = []
    if turn:
        motion.append(
            f"{clock(turn['at'])} 起向原接线点连续靠近，两秒缩短 {turn['gain']}。"
            f"{clock(turn['confirmed'])} 才能确认。按起步时脚程与原预测，{margin(turn['margin'])}。"
        )
    elif target:
        motion.append("未核到向原接线点连续两秒靠近的起步。")
    x, y = result["extra"], result["across"]
    if x:
        matched = "与暂停时的候选群有连续重合" if x["matched"] else "不能确认就是暂停时的候选群"
        motion.append(f"{clock(x['at'])} 在另一组旁打野 · {BASIS[x['basis']]} · {matched}。")
    elif result["wild"] is not None:
        motion.append(f"{clock(result['wild'])} 首次见打野，换组未核清。")
    if y:
        matched = "能追到先前可见的野怪" if y["matched"] else "不能连到先前可见的野怪"
        motion.append(
            f"{clock(y['at'])} 在对侧打野，{matched}。本人留在该侧至 {clock(y['through'])}。"
        )
    rows = c["actual"]["money"]["rows"]
    return dict(
        title=COURSE[result["course"]],
        window=_window(result["return_window"]),
        handoff=_handoff(p["decision"]["ally"], target),
        wave=_target(target, eta),
        movement=motion,
        visits=who,
        first=_batch([p for p in rows if p["id"] in result["first"]]),
        earned=_batch([p for p in rows if p["id"] in result["earned"]]),
    )


def _step(event):
    last = event.get("last", event["at"])
    end = f" 至 {clock(last)}" if last != event["at"] else ""
    amount = f" · 可核 +{event['gold']}" if event.get("gold") else ""
    return dict(at=event["at"], text=ACTIONS[event["kind"]] + end + amount)


def changes(case):
    """Explain changes on the default clock. Every entry can be re-opened as a blind prompt."""
    result, last = [], None
    for p in case["pauses"]:
        v, d = p["view"], p["decision"]
        w = v["wave"]
        wave = w and w["number"]
        key = (wave, d["call"], d["reason"], d["ally"])
        if key == last:
            continue
        cues = []
        if last and wave != last[0]:
            cues.append("来兵已换" if wave else "来兵未见")
        if d["ally"]:
            cues.append(
                f"队友 {d['ally']} "
                + STATE[next(m["state"] for m in v["allies"] if m["label"] == d["ally"])]
            )
        elif last and last[-1]:
            prev = next((m for m in v["allies"] if m["label"] == last[-1]), None)
            cues.append(f"队友 {last[-1]} " + (STATE[prev["state"]] if prev else "交接未核到"))
        if w and w["eta"] is not None:
            cues.append("直回" + margin(d["clocks"]["1"]["leave"]))
        result.append(
            dict(at=v["at"], text=" · ".join([CALL[d["call"]], *cues]), note=WHY[d["reason"]])
        )
        last = key
    return result


def story(c):
    a = c["actual"]
    m = a["money"]
    cut = f"{clock(a['end'])} 截止 · {STOP[a['reason']]}。"
    if a["cut"]:
        cut += f"边界秒的 {a['cut']['packets']} 笔入账与 {a['cut']['strikes']} 条动作均不计入。"
    return dict(
        cut=cut,
        changes=changes(c),
        actions=[_step(e) for e in a["actions"]],
        packets=[payment(row) for row in m["rows"]],
        total=f"野区 +{m['total'].get('neutral', 0)} · 兵线 +{m['total'].get('creep', 0)}",
    )


def _section(c):
    p = c["pauses"][0]
    v = scene(p["view"])
    d = p["decision"]
    lines = [
        f"### {clock(c['at'])} 暂停",
        lead(c),
        v["actor"],
        v["wave"] + " · 预计进圈 " + seconds(v["eta"]),
        v["tower"],
        v["pressure"],
        "绕野 · " + v["camp"],
        "直回 · " + v["back"],
        "留在对侧 · " + v["stay"],
    ]
    for m in v["allies"]:
        lines.append(
            f"- 队友 {m['label']} · {m['gap']} · {m['motion']} · {m['state']} · "
            f"{m['detail']} · 接近 {seconds(m['walks']['1'])}"
        )
    lines.extend(
        [
            "#### 选好后对照",
            budget(d["clocks"]["1"]),
            f"**{CALL[d['call']]}**。{WHY[d['reason']]}",
            v["trade"],
        ]
    )
    if fallback := d["fallback"]:
        lines.append(
            f"若交接落空，其他条件不变，建议{CALL[fallback['call']]}。{WHY[fallback['reason']]}"
        )
    for key in ROUTES:
        if d["blocks"][key]:
            lines.append(f"- {CALL[key]} · {_risks(d['blocks'][key])}")
    lines.append(
        "步行多用两成时，"
        + budget(d["clocks"]["1.2"])
        + "建议"
        + CALL[d["trials"]["4/1.2/0"]["call"]]
        + "。"
    )
    lines.append("只接受已在位的接线人时，建议" + CALL[d["trials"]["4/1/1"]["call"]] + "。")
    a, r = story(c), following(c, 0)
    lines.append("#### 何时重选")
    lines.extend(f"- {clock(e['at'])} {e['text']}。{e['note']}" for e in a["changes"])
    lines.extend(["#### 实际走法与收款", r["title"]])
    lines.extend(x for x in [r["window"], r["handoff"]] if x)
    lines.extend([*r["movement"], *r["wave"], *r["visits"]])
    lines.extend([f"本人首批入账 · {r['first']}", f"本人首批可核新线野钱 · {r['earned']}"])
    lines.extend(f"- {clock(e['at'])} {e['text']}" for e in a["actions"])
    lines.extend([a["total"], *a["packets"], a["cut"]])
    return lines


def notebook(data, *, local=False):
    lines = [
        "# 换区打野后，谁来接下一波",
        label(data, local),
        LIMITS,
        "换区后首次在野怪旁出手，次秒开题。按原规则赛后选人，10 至 25 分钟逐秒复查。"
        "默认再停 4 秒。本人绕野后须有余量。已在位或持续向落点接近的队友才可暂列为接线人。"
        "后来掉塔血与接线动作分别核对，不能从时间相近推断原因。",
        MONEY,
    ]
    for _, name, side, team in groups(data):
        lines.extend([f"## {name} · {side}方", summary(team, side)])
        if team["index"]:
            lines.append("\n".join("- " + s for s in coverage(team)))
        for c in team["cases"]:
            lines.extend(_section(c))
    return "\n\n".join(lines) + "\n"
