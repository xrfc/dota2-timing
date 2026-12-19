"""Chinese coaching copy. A blind prompt never receives a later action or a receipt."""

from dota_items.data.carry_routes_choice import PRIORITIES, ROUTES

from .carry_exit_notes import ENTRY
from .carry_exit_notes import KINDS as EXIT_KINDS
from .carry_journey_notes import clock, percent

KINDS = {**EXIT_KINDS, "other": "其他收入"}

CALL = dict(
    tower="等兵推塔",
    creep="清线再走",
    neutral="直接转野换区",
    defend="先核对守塔",
    hold="先稳住看信息",
    retreat="先脱离危险",
)
FOCUS = dict(balanced="兼顾两边", map="压塔优先", farm="发育优先")
WHY = dict(
    uncovered="已经在敌塔近区，塔旁还没见到我方兵。先退到外沿，别在塔下等。",
    missing="本人的生命读数不完整，无法判断还能停留多久。",
    low="生命余量已经很小，先拉开并确认能否回复，再接资源。",
    fire="近四秒本人吃过塔伤。先脱离塔火，再看兵线和接应是否还在。",
    burst="本人短时间内明显掉血且受到英雄伤害。先确保能退。",
    numbers="可见对手比附近己方人数多。深入或在原地多等都可能被包围。",
    control="当前受限或控制状态不明确，无法确认能否边打边退。",
    nearby="附近仍有可见对手。先看队友站位，不能把暂时停手当成战斗结束。",
    fog="有对手刚在身边消失。重新确认去向和出口再决定是否留场。",
    defend_wave="可接触的敌兵就在掉血的己塔旁。先处理这条线，收入和守塔可以兼顾。清完再看压力。",
    check_defense="附近己塔正在掉血，未确认眼前这条线能安全解压。先核守方人数和压力来源。",
    only="目前只有这一处线野资源满足就近接触条件。到达前再查沿途视野。",
    closer="缺少完整步行估时，先比较同一暂停下的可见距离。沿途风险还会改变取舍。",
    tie="两处发育机会同样近，兵线可能很快被处理，先接线再复查野区。",
    sooner="这处发育资源预计更早进入接触范围，可以减少转场空档。",
    none="三条路的证据都不够。查兵线、守方位置和回撤方向后再动。",
    too_long="即使自己直接过去，仍要在塔前等很久。先收拢，等有效信息更新。",
    other_tower="远处己塔在掉血，眼前还得等兵。保留转身空间，同时看能否回防。",
    **{"continue": "本人刚打过塔，兵线和接应还在。可以接着压，塔火转向自己就走。"},
    pressure="敌塔近期在掉血，已有我方兵且附近有人接应。优先利用这段推进机会。",
    before_push="这笔发育有机会在自己和兵线都到塔前接上。打完要重新看塔，不能保证两头都赶上。",
    present="我方兵已经到塔旁，附近有队友。先确认塔在打谁，再靠过去。",
    wait="我方兵在向塔靠近，附近有队友，可以在塔外短等。兵停住或守方露面就重选。",
    check_return="直退可能遇到对手或经过塔区。先看侧面能否撤出，再决定要不要压塔。",
    converge="按可见速度，靠近时兵也能到塔旁。沿途再看兵有没有被截住。",
)
BLOCK = dict(
    unseen="缺少可见目标",
    no_wave="没兵到塔，也缺可靠的到塔时间",
    no_speed="本人移速依据不足，空等时间未知",
    alone="身边和塔边都没看到队友接应",
    far="超出就近比较的 1800 范围",
    guarded="目标或靠近路线上有可见对手",
    lost="附近对手刚消失",
    crossing="靠近时会经过敌塔近区",
    **{"return": "示意退路有敌情或塔区风险"},
)
FLIP = dict(
    tower="我方兵被截、接应离开、对手回防或自己吃塔伤，就停止推进。",
    creep="线被队友处理或出口被堵就别贪。收完先看塔压是否还在。",
    neutral="野怪消失、换区路线失去视野或有兵能直接解塔压，就重新选路。",
)
STATE = dict(
    ready="已比较",
    unfinished="尚未确认安静",
    boundary="到观察边界",
    duplicate="与另一信号重叠",
    alert="已转入新信号",
    jump="位置跳变",
)
STOP = dict(
    complete="原到场观察到期",
    truncated="原录像观察窗结束",
    resumed="局部再次交手",
    jump="位置跳变",
    alert="出现新支援信号",
    death="本人死亡",
    identity="实体变化",
    gap="定位中断",
)
OPEN = dict(
    wait_possible="先在塔外停留，兵到后才首次打塔。与等兵相符",
    with_wave="暂停时兵已在塔旁，随后先打塔",
    continued="安静期已打过塔，暂停后延续压塔",
    hit_tower="先打塔，无法证明确实在等兵",
    collected_left="先收兵钱，随后离开首段打兵的位置",
    line_left="先打兵再移开，缺少离开前的新收款证据",
    line="先打兵，还不能确认清完就走",
    wild_shift="先打野怪，首次命中时已离开原地一段距离",
    wild="先打野怪，无法确认换区",
    later_wild="安静期已出过手，暂停后先打野怪",
    mixed="同秒命中多类目标，先后未定",
    unobserved="截断前未见本人打塔、兵或野怪",
)
PROOF = dict(
    new="接触、命中及对账齐全",
    earlier="接触或命中在暂停前",
    near="仅能连到接触",
    unlocated="未连到附近目标",
    unchecked="账目未核齐",
    other="其他收入，来源未细分",
)
LABEL = dict(forks="同一岔路", practice="接续到场练习", review="工作区匿名复盘")
LIMITS = (
    "只比较当时能看见的条件。直线接近时间不含寻路和出手，没人露面仍可能有风险。"
    "没有给未走的路线估算收益。"
)
MONEY = (
    "逐笔列出本人收到的金币。只有接触、命中和收款均在本段且账目对平的线野钱才计入小计。"
    "不能据此证明清完整波、指定营地或拆塔。"
)


def seconds(t):
    return "未知" if t is None else f"{t:g} 秒"


def _age(n):
    return "近 20 秒无记录" if n is None else f"{n} 秒前"


def _when(t):
    return "未见" if t is None else clock(t)


def title(kind, v):
    if kind == "tower":
        g = v["options"]["tower"]
        if g and g["wave"]:
            return "带兵推塔"
    return CALL[kind]


def context(v):
    since = v["previous"]
    income = (
        f"上笔线野收入在 {v['at'] - since} 秒前"
        if since is not None
        else f"到场后 {v['at'] - v['farm_since']} 秒未见线野收入"
    )
    speed = v["rate"]
    route = (
        "移速或路径资料不足"
        if not speed or not speed["reference"]
        else f"步行参考速度 {speed['reference']:g}，取自"
        + ("近期位移" if speed["recent"] else "移动字段")
    )
    far = "未核" if v["distant"] is None else str(v["distant"])
    state = [
        f"生命 {percent(v['hp'])} · 魔法 {percent(v['mana'])}",
        f"附近队友 {v['friends']} · 对手 {v['foes']}",
        "附近敌人消失记录 · " + _age(v["fog"]),
        f"掉血己塔 · 近处 {v['defend']} · 远处 {far}",
        income,
        route,
    ]
    if v["controlled"]:
        state.append("行动受限或状态不明")
    if v["recent_scroll"] is not None:
        state.append(f"{clock(v['recent_scroll'])} 有传送施放记录")
    if v["fire"] or v["pushing"]:
        state.append(f"近四秒本人打塔 {v['pushing']} 次，受塔伤 {v['fire']} 次")
    return state


def _risk(r):
    out = []
    if r["threats"]:
        out.append(f"可见对手 {r['threats']} 名")
    if r["fog"] is not None and r["fog"] != r["return_fog"]:
        out.append(f"对手最后露面距今 {r['fog']} 秒")
    if r["crossing"]:
        out.append("靠近时经过敌塔近区")
    if r["return_fog"] and r["return_fog"] == r["fog"]:
        out.append(f"进退路线附近 {r['fog']} 秒前有对手露面")
    if r["return_foes"] is None:
        out.append("退路资料不足")
    elif r["return_tower"] or r["return_foes"]:
        out.append("示意退路经过塔区或可见对手附近")
    elif r["return_fog"] is not None:
        if r["return_fog"] != r["fog"]:
            out.append(f"退路附近 {r['return_fog']} 秒前有对手露面")
    else:
        out.append("示意退路未见敌情")
    return "，".join(out) + "。"


def card(p, key):
    v = p["view"]
    cost = p["decision"]["costs"][key]
    r = v["options"][key]
    targets = dict(tower="附近的可见敌塔", creep="可见的敌兵", neutral="可见的野怪")
    if not r:
        facts = [f"没找到{targets[key]}。", "无法确认可接上的资源和出口。"]
    else:
        d = r["distance"]
        if key == "tower":
            loss = r["loss"]
            trend = (
                "近四秒变化未核"
                if loss is None
                else (f"近四秒净降 {loss:g} 个百分点" if loss > 0 else "近四秒未见净降")
            )
            wave = (
                f"塔旁有 {r['wave']} 只我方兵，无需等兵"
                if r["wave"]
                else "兵还没到，到塔时间未知"
                if r["eta"] is None
                else f"我方兵约 {seconds(r['eta'])}后进入塔旁范围"
            )
            facts = [
                f"敌塔相距 {d}，生命 {percent(r['hp'])}，{trend}。",
                f"{wave}。塔旁队友 {r['teammates']} 名。",
            ]
            if r["exit_allies"] is not None and "return" in cost["block"]:
                if r["exit_allies"]:
                    facts.append(f"附近有 {r['exit_allies']} 名队友在塔外回撤方向，可再查接应。")
                else:
                    facts.append("塔外回撤方向未见合适的附近队友。")
        else:
            label, n = ("敌兵", v["near_line"]) if key == "creep" else ("野怪", v["near_wild"])
            facts = [f"最近{label}相距 {d}，650 内有 {n} 只。"]
            if key == "creep":
                facts.append(
                    {
                        True: "这只兵在掉血己塔附近。",
                        False: "未见这只兵压到掉血己塔。",
                        None: "与己塔的相对位置未核。",
                    }[r["relief"]]
                )
            else:
                facts.append("能否换区，还要查离开原地后的路径。")
            if r["support"] is not None:
                facts[-1] += f"目标附近队友 {r['support']} 名。"
        facts.append(_risk(r))
    return dict(
        key=key,
        title=title(key, v),
        facts=facts,
        walk=r and r["walk"],
        wait=cost["wait"],
        ready=cost["ready"],
        extra=cost["extra"],
        onward=bool(r and r.get("via_risk")),
        blocks=[BLOCK[k] for k in cost["block"]],
        edge=r.get("edge") if r else None,
        flip=FLIP[key],
    )


def side_summary(team, side):
    totals = team["summary"]
    count = totals["points"]
    if team["role"] != "qualified":
        return f"{side}方未通过原一号位规则，不选替代人。"
    return (
        f"{side}方 {totals['signals']} 个信号中，{totals['arrived']} 个到场或原已在场。"
        f"保留 {count} 个战后起点，其中 {totals['initial_comparable']} 个起点三路都可考虑。"
        f"连同后续共 {totals['seconds']} 次逐秒暂停，{totals['visible']} 次三类目标都可见，"
        f"{totals['nearby']} 次都在 1800 内，{totals['unblocked']} 次逐路检查均未发现阻碍。"
        f"再考虑本人状态、塔压与等待上限，{totals['comparable']} 次三路都满足默认条件。"
        "相邻暂停可能来自同一段交手。"
    )


def coverage(team):
    out = []
    for item in team["index"]:
        marks = [
            f"{clock(g['last'])} 交手后"
            + ("在 " + clock(g["at"]) + " " if g["at"] else "")
            + STATE[g["state"]]
            for g in item["bouts"]
        ]
        if not marks:
            marks = ["没有后续片段" if item["state"] == "absent" else "到场后未核到局部交手"]
        out.append(f"{clock(item['signal'])} · {ENTRY[item['entry']]} · " + "，".join(marks))
    return out


def lead(c):
    direct = (
        "这段只看到附近队友交手" if c["direct"] is None else f"本人最后交手 {clock(c['direct'])}"
    )
    return (
        f"信号 {clock(c['signal'])}　{direct}　局部最后交手 {clock(c['last'])}　"
        f"暂离确认 {clock(c['at'])}"
    )


def _batch(rows):
    if not rows:
        return "截至本段结束未核到"
    key = rows[0]["paid"], rows[0]["batch"]
    return (
        clock(key[0])
        + " · "
        + "、".join(
            f"{KINDS[p['kind']]} +{p['gold']}" for p in rows if (p["paid"], p["batch"]) == key
        )
    )


def following(c, at):
    """Payment clocks move with a later pause. Only the reveal accesses this structure."""
    actual = c["actual"]
    rows = [p for p in actual["money"]["rows"] if p["paid"] >= at]
    proved = [p for p in rows if p["proof"] == "new" and min(p["damage"], p["contact"]) >= at]
    hit = next((s for s in actual["steps"] if s["at"] >= at), None)
    course = None
    if hit:
        p = c["pauses"][hit["at"] - c["at"]]
        selected = title(p["decision"]["call"], p["view"])
        course = (
            f"{clock(hit['at'])} 首次命中"
            + "和".join(KINDS[k] for k in hit["kinds"])
            + f"。命中秒开始时的默认建议为{selected}。"
        )
    return dict(
        hit=course or "本段余下时间未核到本人线、野、塔命中。",
        first=_batch(rows),
        strict=_batch(proved),
    )


def payment(p):
    details = PROOF[p["proof"]]
    if p["contact"] is not None:
        details += f" · 接触 {clock(p['contact'])} · 命中 {_when(p['damage'])}"
    return f"{clock(p['paid'])} 第 {p['batch']} 批 · {KINDS[p['kind']]} +{p['gold']} · {details}"


def _leg(leg):
    word = {"creep": "打兵", "neutral": "打野", "tower": "打塔"}
    text = "、".join(word[k] for k in leg["kinds"])
    if leg["first"] != leg["last"]:
        text += f"至 {clock(leg['last'])}"
    if leg["gold"]:
        text += f"，能连到这段命中的收款 +{leg['gold']}"
    if leg["left"] is not None:
        text += f"，{clock(leg['left'])} 已移开超过 1000"
    return text + "。"


def _forecast(f):
    msg = f"预计 {seconds(f['eta'])} 后进塔旁范围。"
    if f["early"] is not None:
        msg += f"{clock(f['early'])} 本人已在这座塔近区，塔旁还没有我方兵。"
    if f["entry"] is not None:
        msg += f"{clock(f['entry'])} 首次看到我方兵进圈。"
    if f["matched"] is not None:
        msg += f"同一只兵在 {clock(f['matched'])} 进入塔旁范围，相隔 {f['matched'] - f['at']} 秒。"
    else:
        msg += {
            "tower": "塔的可见记录中断。",
            "unit": "该兵的连续轨迹中断。",
            "cut": "观察已截断。",
        }[f["reason"]] + "不能核实该兵到达。"
    return msg


def story(c):
    a = c["actual"]
    rows = a["money"]["rows"]
    changes = []
    prev = None
    for p in c["pauses"]:
        d, v = p["decision"], p["view"]
        tag = d["call"], d["reason"], title(d["call"], v)
        if tag != prev:
            changes.append([v["at"], tag[2] + "。" + WHY[tag[1]]])
            prev = tag
    cut = clock(a["end"]) + " " + STOP[a["stop"]] + "。"
    if a["cut"]:
        cut += f"边界秒另有 {a['cut']['packets']} 笔入账，该秒的命中和收入不归给前一段。"
    prior = "、".join(
        clock(r["at"]) + " 命中" + "和".join(KINDS[k] for k in r["kinds"]) for r in a["prior"]
    )
    exposure = "、".join(clock(t) for t in a["fire"])
    contacts = "　".join(f"{KINDS[k]}附近 {_when(a['zone']['nearby'][k])}" for k in ROUTES)
    totals = a["money"]["total"]
    return dict(
        opening=OPEN[a["opening"]] + "。",
        prior="安静期内" + (prior + "。" if prior else "未见本人打塔、兵或野。"),
        contacts=contacts,
        end=cut,
        fire=f"受塔伤的秒数共 {len(a['fire'])} 个。" + exposure,
        legs=[[leg["first"], _leg(leg)] for leg in a["legs"]],
        forecasts=[[f["at"], _forecast(f)] for f in a["forecasts"]],
        changes=changes,
        packets=[payment(r) for r in rows],
        total=f"兵线 +{totals.get('creep', 0)}　野区 +{totals.get('neutral', 0)}",
    )


def label(data, local):
    if set(data) != ({"review"} if local else {"forks", "practice"}):
        raise ValueError("Report scope changed")
    return "工作区匿名复盘 · 请勿外传" if local else "独立构造练习 · 无真实对局"


def sensitivity(d, v):
    late = d["late"]
    if not late:
        return ""
    change = "我方兵晚 1 秒到塔" if late["subject"] == "wave" else "接近所选目标多花 1 秒"
    effect = "仍倾向" if late["call"] == d["call"] else "会改选"
    return f"若{change}，{effect}{title(late['call'], v)}。"


def _section(c):
    p = c["pauses"][0]
    d, v = p["decision"], p["view"]
    a = story(c)
    now = following(c, c["at"])
    variants = d["variants"]["4"]
    yield "### " + clock(c["at"])
    yield lead(c)
    yield "　".join(context(v))
    yield f"**{title(d['call'], v)}**　" + WHY[d["reason"]] + sensitivity(d, v)
    for k in ROUTES:
        r = card(p, k)
        why = "、".join(r["blocks"])
        if k == "tower" and r["wait"] is not None:
            why += f"　额外等兵 {seconds(r['wait'])}"
        if r["extra"] is not None:
            why += f"　绕去同一处野怪多 {seconds(r['extra'])}，另加实际停留。"
            if r["onward"]:
                why += "转野途中有风险信号。"
        yield (
            f"- **{r['title']}**　"
            + "".join(r["facts"])
            + f"就位估时 {seconds(r['ready'])}。"
            + why
            + "　"
            + r["flip"]
        )
    yield "　".join(FOCUS[k] + "倾向" + title(variants[k]["call"], v) for k in PRIORITIES)
    yield "**揭晓**　" + a["opening"] + a["prior"] + now["hit"]
    yield a["contacts"]
    yield f"首批入账　{now['first']}　首批可核新线野收入　{now['strict']}"
    yield "本段可核线野小计　" + a["total"]
    for key, heading in (
        ("legs", "实际走向"),
        ("forecasts", "兵线到塔复查"),
        ("changes", "何时改判"),
    ):
        if a[key]:
            yield "**" + heading + "**"
            yield "\n".join(f"- {clock(t)}　{line}" for t, line in a[key])
    if a["packets"]:
        yield "**逐笔核对**"
        yield "\n".join("- " + row for row in a["packets"])
    yield a["fire"] + "　" + a["end"]


def groups(data):
    for key, book in data.items():
        for side, team in zip("甲乙", book["teams"], strict=True):
            yield key + "-" + ("a" if side == "甲" else "b"), LABEL[key], side, team


def notebook(data, *, local=False):
    lines = [
        "# 战后下一步去哪",
        label(data, local),
        LIMITS,
        MONEY,
        "等兵时先留在敌塔近区外。三条路都用接近到 650 的时间作参照。"
        "默认比较允许额外等 4 秒。每段首笔与小计按这段最初暂停计算，复查时不跨段累加。",
    ]
    for _, name, side, team in groups(data):
        lines.extend([f"## {name} · {side}方", side_summary(team, side)])
        if team["index"]:
            lines.append("\n".join("- " + s for s in coverage(team)))
        for c in team["cases"]:
            lines.extend(_section(c))
    return "\n\n".join(lines) + "\n"
