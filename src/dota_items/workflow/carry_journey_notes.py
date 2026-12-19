"""Chinese prompts from the paused view and independently phrased retrospective evidence."""

LABELS = {
    "creep": "收线",
    "neutral": "刷野",
    "mixed": "线野同秒",
    "combat": "英雄交锋",
    "sighting": "接近资源",
    "support": "支援到场并交战",
    "approach": "靠近受击点",
    "refill": "回泉并恢复",
    "fountain": "泉水附近",
    "respawn": "阵亡后重返泉水",
}
ROLE = {
    "incomplete_lane": "队内分路记录不完整",
    "ambiguous_lane": "队内有人的主要分路不唯一",
    "pair_missing": "优势路人数不等于二",
    "hits_missing": "15 分钟正补缺失",
}
ACCOUNTS = {
    "entity_gap": "身份断档或换代",
    "missing_counter": "缺累计值",
    "counter_decreased": "累计值回退",
    "gold_unconfirmed": "收款归属或金额未确认",
    "positive_packet_only": "仅有付款记录",
    "increase_no_positive_packet": "仅累计值增加",
    "amount_differs": "金额有差额",
    "truncated": "观察窗截断",
    "unlocated": "缺同类连续接触",
    "zero_no_positive_packet": "双方均为零",
    "matched": "金额一致",
    "balanced": "两类均对齐",
    "linked": "接触与收款对齐",
}
SIGNAL = {
    "already_near": "信号出现时已在场",
    "unlocated": "信号出现时本人位置不可用",
    "interrupted": "到场前跟踪中断",
    "truncated": "不足 20 秒，保留为未知",
    "not_seen_near": "20 秒内未进入范围",
    "near_only": "进入范围，未核到对原对手的伤害",
    "near_then_damage": "进入范围，随后打到原对手",
}
PAUSE = {
    "signal": "队友受击点可定位时",
    "cast": "事后找到道具记录的那一秒开始时",
    "resumed": "中断后重新定位时",
    "lookback": "向前回看 20 秒",
    "previous": "衔接上一次活动",
    "opening": "观察开始",
}


def clock(t):
    return f"{t // 60:02}:{t % 60:02}"


def span(a, b):
    return clock(a) if a == b else f"{clock(a)}–{clock(b)}"


def cell(point):
    x, y = point
    return f"格 ({x:+d}, {y:+d})"


def percent(v):
    if v is None:
        return "未知"
    return "不足 1%" if 0 < v < 1 else f"{v}%"


def role_text(proof):
    state = proof["status"]
    if state == "qualified":
        return (
            f"五人分路可核。优势路两人中，15:00 正补领先 {proof['gap']}。"
            f"入选者存活的 {proof['alive_seconds']} 秒里，有 {proof['lane_seconds']} 秒在优势路。"
        )
    reason = f"两人正补只差 {proof['gap']}，未到 25" if state == "small_gap" else ROLE[state]
    return f"{reason}。身份未定，不生成替代路线。"


def _visible(s, k, outer=False):
    unit = s["outside" if outer else "nearest"][k]
    label = "敌方兵" if k == "creep" else "野怪"
    if unit is None:
        return f"没有看见{'外圈' if outer else ''}{label}"
    place = "外圈" if outer else ""
    return f"最近的{place}{label}相距约 {unit['distance']}，其附近可见敌人 {unit['threats']} 名"


def options(s):
    """This function takes exactly one as-of snapshot, without a route or role argument."""
    rivals, age = s["threats"], s["last_seen_age"]
    if rivals:
        risk = f"1200 内可见 {rivals} 名敌人、{s['friends']} 名队友，先查退路和控制距离。"
    elif age is not None:
        risk = f"附近有敌人最后出现于 {age} 秒前。现在看不见，去向未知。"
    elif s["recent_hits"]:
        risk = (
            f"此前 {s['history_seconds']} 秒本人有 {s['recent_hits']} 条可见受击记录，"
            "先核对追击是否结束。"
        )
    else:
        risk = "附近暂未看到敌人。先核对入口视野和消失的对手。"
    if s["at_fountain"]:
        refill = "已在泉水附近。看是否还要恢复，核对离开后能否接到下一波。"
    else:
        refill = (
            f"生命{percent(s['hp'])}，魔法{percent(s['mana'])}。"
            "比较就地续航和回泉时间，先确认安全撤离手段。"
        )
    if s["alert_age"] is not None:
        ally = (
            f"{s['alert_age']} 秒前定位到队友受击点，现距约 {s['alert_distance']}。"
            "先查队友能否坚持到场，再看是否来得及多收一笔。"
        )
    else:
        ally = "当前没有入选的队友受击点。若考虑靠队，先确认交战位置和到场时间。"
    return dict(
        risk=risk,
        choices={
            "收线": _visible(s, "creep") + "。核对兵线交汇和撤离方向。",
            "转野": _visible(s, "neutral") + "。核对营地是否可打，能否赶回下一波。",
            "换区": _visible(s, "creep", True)
            + "。"
            + _visible(s, "neutral", True)
            + "。核对过路视野。",
            "回补": refill,
            "支援": ally,
        },
    )


def outcome_text(window):
    status = window["status"]
    if status == "truncated":
        return "观察窗截断，收入与生存不作判断"
    amounts = window["amounts"]
    pay = (
        f"兵线 {amounts['creep']} 金、野怪 {amounts['neutral']} 金"
        if amounts is not None
        else ACCOUNTS[status] + "，收入未知"
    )
    life = {"death": "核到阵亡", "no_death_record": "未见阵亡记录", "unconfirmed": "生存未核准"}
    return pay + "，" + life[window["life"]]


def _payments(rows):
    labels = {"creep": "兵线", "neutral": "野怪"}
    parts = []
    for k, label in labels.items():
        selected = [r for r in rows if r["kind"] == k]
        if not selected:
            continue
        amount = sum(r["gold"] for r in selected)
        parts.append(f"{label} {len(selected)} 笔共 {amount} 金")
    return "、".join(parts)


def signal_text(row, receipts):
    t, entry = row["signal"], row["entry"]
    prefix = f"{clock(t)} 队友受击点可定位。"
    if entry is None:
        result = prefix + SIGNAL[row["status"]] + "。"
        if row["status"] == "not_seen_near":
            settled = [
                p
                for p in receipts
                if p["status"] == "linked" and t <= p["contact"] <= p["paid"] < row["after"]["end"]
            ]
            if settled:
                result += f"其间可核到{_payments(settled)}，不能据此认定主动放弃支援。"
        return result
    way = row["on_way"]
    linked = [receipts[i] for i in way["receipts"]]
    if linked:
        times = span(min(r["paid"] for r in linked), max(r["paid"] for r in linked))
        prefix += f"{times} 有{_payments(linked)}，接触和收款都在信号与到场之间。"
    elif way["amounts"] is not None and not any(way["amounts"].values()):
        prefix += "信号到首次进入前，两类收入均为零。"
    else:
        prefix += "信号到首次进入前，没有同时核到接触和收款的片段。"
    prefix += f"{clock(entry)} 首次进入受击点 1200 内，历时 {entry - t} 秒。"
    if row["jumped"]:
        prefix += "途中有位移断点。"
    shared = row["shared"]
    if shared["ally"] != "ally_present":
        label = "队友已在范围外" if shared["ally"] == "ally_elsewhere" else "途中队友跟踪中断"
        return prefix + label + "，不能确认共同在场。"
    prefix += "队友仍在范围内。"
    if shared["ally_hit_again"]:
        prefix += "共同在场时队友再次受到原对手伤害。"
    if shared["first_hit"] is not None:
        return prefix + f"{clock(shared['first_hit'])} 本人在共同在场期间打到原对手。"
    return prefix + "共同在场期间未核到本人对原对手的伤害。"


def _path(stage):
    edge = stage["leg"]
    status = edge["status"]
    if status == "continuous":
        if edge["start"] == edge["end"]:
            return "观察起点。"
        return (
            f"从 {clock(edge['start'])} 到 {clock(edge['end'])} 的位置连续，"
            f"相隔 {edge['end'] - edge['start']} 秒，两处相距约 {edge['distance']}。"
        )
    if status == "jump":
        return (
            f"从 {clock(edge['start'])} 到 {clock(edge['end'])} 相距约 {edge['distance']}，"
            f"中间有 {edge['jumps']} 次位移断点，经过未知。"
        )
    return {
        "identity": "实体改变，重新观察。",
        "life": "中间有死亡状态，不连接为主动路线。",
        "gap": "位置记录不全，中间经过未知。",
    }[status]


def _change(stage):
    change = stage["resource_change"]
    if change is None:
        return ""
    relation = change["relation"]
    before = "、".join(LABELS[k] for k in change["previous"])
    origin = f"上次有收款的资源接触在第 {change['number']} 段（{before}）。"
    why = {
        "zone": "与上次资源接触相距超过 1000，两处目标不重合，支持换区。",
        "near": "两次资源接触相距不超过 1000，只讨论局部变化。",
        "overlap": "虽然相距较远，仍见同一目标，不能确认换区。",
        "return": "曾离开超过 1000，现又回到原接触点 650 内。",
        "jump": "两次资源接触之间有位移断点，只比较两端。",
        "identity": "两次收款间实体改变，不能连接。",
        "life": "两次收款间有死亡状态，不能推断主动转场。",
        "gap": "两次收款间跟踪中断，转场经过未知。",
    }[relation]
    return origin + why


def _visit(visit):
    reason = {
        "respawn": (
            "死亡状态和阵亡记录相符，按重生单列。"
            if visit.get("death_confirmed")
            else "此前处于死亡状态，阵亡记录未核准，不算主动回补。"
        ),
        "initial": "开始观察时已在泉水附近。",
        "unknown": "到达前的状态或泉水位置无法对齐。",
        "jump": "本人存活时越过一处位移断点进入泉水附近，位移方式未证实。",
        "continuous": "本人存活且位置连续，进入泉水附近。",
    }[visit["arrival"]]

    def gain(k):
        value = visit[k]
        return "未核准" if value is None else f"{value:+d}%"

    return (
        f"{span(visit['start'], visit['last'])} 距本方泉水不超过 1000。"
        + reason
        + f"按各自固定上限算，生命净变 {gain('hp')}，魔法净变 {gain('mana')}。"
    )


def _evidence(stage, route):
    parts = []
    receipts = route["ledger"]["receipts"]
    linked = [receipts[i] for i in stage["receipts"]]
    if stage["response"] is not None:
        parts.append(signal_text(route["signals"][stage["response"]], receipts))
    if stage["visit"] is not None:
        parts.append(_visit(route["visits"][stage["visit"]]))
    if linked:
        pay = span(min(r["paid"] for r in linked), max(r["paid"] for r in linked))
        hits = sum(r["damage"] is not None for r in linked)
        front = sum(bool(r["front"]) for r in linked)
        parts.append(f"{pay} 核对到{_payments(linked)}，其中 {hits} 笔还有同类伤害记录。")
        if "creep" in stage["farm"]:
            parts.append(f"{front} 笔接触时还看到本方兵线前沿。")
    if stage["incoming"] or stage["outgoing"]:
        parts.append(f"对英雄的可见伤害记录 {stage['outgoing']} 条，受击 {stage['incoming']} 条。")
    if stage["seen"]:
        nearby = "和".join("敌方兵" if k == "creep" else "野怪" for k in stage["seen"])
        parts.append(f"连续至少 3 秒靠近{nearby}，该段未连上可核收款。")
    return "".join(parts)


def _why(stage):
    """Separate conditional alternatives at the pause from conclusions verifiable later."""
    view, site, kind = stage["snapshot"], stage["site"], stage["kind"]
    if kind == "respawn" or stage["pause_reason"] == "resumed":
        return "此前路径不可连续追踪。只从重新定位处比较下一站，不把前后差异解释为改道。"
    if kind in ("support", "approach"):
        return (
            f"信号出现时相距约 {view['alert_distance']}，本人 650 内有兵 {view['near_line']}、"
            f"野怪 {view['near_wild']}。可比较立即靠队与再收一笔，缺队友能撑多久及可用位移。"
        )
    if kind in ("refill", "fountain"):
        return (
            f"暂停时生命{percent(view['hp'])}，魔法{percent(view['mana'])}，"
            f"此前 {view['history_seconds']} 秒受击 {view['recent_hits']} 条。"
            "需比较撤回与就地恢复，不能据此认定回城动机。"
        )
    if kind == "combat":
        return (
            f"暂停时本人附近可见敌人 {view['threats']} 名，交锋位置附近当时可见 {site['foes']} 名。"
            "接战前可比较撤出和等队友，仍缺技能和先手信息。"
        )
    if kind == "mixed":
        return "两类接触在同一秒，先后无法判定。查接下来哪类资源还可见、哪一侧有退路。"
    if kind == "sighting":
        return (
            f"暂停时附近可见 {view['near_line']} 个兵、{view['near_wild']} 个野怪。"
            "后续接近仍不足以确认收款，需再查可攻击目标与退路。"
        )
    other = "兵" if kind == "neutral" else "野怪"
    here = view["near_line" if kind == "neutral" else "near_wild"]
    target = "野怪" if kind == "neutral" else "敌方兵"
    note = (
        f"暂停时在后来接触点 650 内已能看到 {site[kind]} 个{target}，"
        f"该处附近可见敌人 {site['foes']} 名。"
        if site[kind]
        else f"暂停时看不到后来接触点 650 内的{target}，不能用后来的收款解释出发。"
    )
    if view["alert_age"] is not None:
        return (
            note
            + f"同时有队友受击信号，核对再收一笔会不会错过约 {view['alert_distance']} 外的现场。"
        )
    if here:
        return note + f"原处附近另有 {here} 个{other}，可比较就近处理与转场时间。"
    return note + f"原处附近未见{other}，可再查下一波与入口视野。"


def flanks(stage, receipts):
    connections = []
    for field in ("prior", "following"):
        link = stage["neighbors"][field]
        if link is None:
            continue
        incoming = field == "prior"
        items = [receipts[i] for i in link["receipts"]]
        edge = link["edge"]
        gap = edge["end"] - edge["start"]
        way = {
            "continuous": "位置连续",
            "jump": "有位移断点",
            "gap": "存在缺测",
            "life": "有死亡状态",
            "identity": "发生换代",
        }[edge["status"]]
        if incoming:
            note = f"上一笔在 {clock(link['at'])}，{_payments(items)}。距本段开始 {gap} 秒，{way}。"
        else:
            received = span(min(r["paid"] for r in items), max(r["paid"] for r in items))
            note = (
                f"从 {clock(edge['start'])} 往后 {gap} 秒，{clock(link['at'])} "
                f"再次接触资源，{way}。{received} 收到{_payments(items)}。"
            )
        connections.append(dict(text=note, numbers=link["numbers"]))
    return connections


def chapter(row):
    line, wild = row["linked"]["creep"], row["linked"]["neutral"]
    return (
        f"接触与付款对齐 {row['attached']}/{row['payments']} 笔，"
        f"兵线 {line} 金、野怪 {wild} 金。"
        f"核到换区 {row['changes']} 次、队友受击信号 {row['alerts']} 次。"
    )


def describe(stage, route):
    label = LABELS[stage["kind"]]
    change = stage["resource_change"]
    if stage["kind"] == "respawn" and not route["visits"][stage["visit"]]["death_confirmed"]:
        label = "死亡状态后出现在泉水附近"
    if (
        stage["kind"] in ("creep", "neutral")
        and change
        and change["status"] == "continuous"
        and len(stage["farm"]) == len(change["previous"]) == 1
        and change["previous"] != stage["farm"]
    ):
        label = "收线后转野" if stage["farm"] == ["neutral"] else "刷野后收线"
    if change and change["relation"] in ("zone", "return"):
        label = ("换区" if change["relation"] == "zone" else "折返") + " · " + label
    return dict(
        title=label,
        path=_path(stage) + _change(stage),
        evidence=_evidence(stage, route),
        flanks=flanks(stage, route["ledger"]["receipts"]),
        why=_why(stage),
        after=outcome_text(stage["after"]),
    )


def notebook(data):
    """Plain text companion for an authorized local report. No input identifiers."""
    lines = [
        "# 一号位发育路线核对",
        "",
        "仅限本工作区。10:00–24:59。身份按 15:00 赛后回选。"
        "暂停点取自事后分段，不能当成下令时刻。只讨论可见条件，不判动机或最优打法。",
        "",
        "坐标为每边 1000 游戏单位的粗格。金额只含兵线和野怪。"
        "后 20 秒从该段首个活动点算，窗口可能重叠，不能加总。",
    ]
    for letter, row in zip(("甲", "乙"), data["teams"], strict=True):
        lines += ["", f"## {letter}", "", role_text(row["role"])]
        route = row["route"]
        if not route:
            continue
        lines += ["", "按收款时间分组，只合计能对上接触的钱。换区按到达时间分组。", ""]
        for period in route["phases"]:
            lines.append("- " + span(period["start"], period["end"] - 1) + "　" + chapter(period))
        for stage in route["stages"]:
            note = describe(stage, route)
            s = stage["snapshot"]
            timing = span(stage["start"], stage["last"])
            lines += [
                "",
                f"### {stage['number']} · {timing} · {note['title']}",
                "",
                f"- {clock(s['at'])} 暂停，{cell(s['cell'])}。生命{percent(s['hp'])}，"
                f"魔法{percent(s['mana'])}，附近有兵 {s['near_line']}、野怪 {s['near_wild']}。"
                + options(s)["risk"],
                f"- 到达{cell(stage['cell'])}。{note['path']}{note['evidence']}",
                f"- {note['why']}",
                f"- 从段首往后 20 秒，{note['after']}。",
                *["- " + link["text"] for link in note["flanks"]],
            ]
        lines += ["", f"### {letter}的队友受击信号", ""]
        for signal in route["signals"]:
            lines.append(
                "- "
                + signal_text(signal, route["ledger"]["receipts"])
                + "信号后 20 秒，"
                + outcome_text(signal["after"])
                + "。"
            )
    return "\n".join(lines) + "\n"
