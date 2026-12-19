"""Retrospective evidence and money explanations. Shared by Markdown and the offline page."""

from dota_items.data.carry_exit_farm import after

from .carry_exit_notes import (
    CALL,
    ENTRY,
    EVIDENCE,
    KINDS,
    LIMITS,
    MONEY,
    approach,
    context,
    decision,
    facts,
    time,
)
from .carry_journey_notes import clock, role_text, span

STOP_TEXT = dict(
    complete="已跟完 60 秒",
    death="本人进入濒死或死亡状态",
    gap="本人定位中断",
    identity="本人实体变化",
    truncated="到观察边界",
)
ASSESS = dict(
    nearby="只见附近英雄交手，未见本人直接打人或被打，无法据此判断本人停手。",
    press_on="持续警报后仍有同目标跟进与伤害，优先回看能否更早停追。",
    exchange="持续警报后还打到了人。可能是反打或延迟伤害，继续追击的证据不足。",
    eased="警报持续期间，确认秒之后没再看到本人打人。仍需看走位与是否遭到追击。",
    watch="未见持续的撤出警报。目标消失或队友脱离危险后，及时换任务。",
    unconfirmed="观察中断前还不能确认局部交手已停。不要把片段结束当成主动撤退。",
)
STATE = dict(
    repeated="有连续发育证据",
    mixed="与交手、塔区行动或位置跳变交错",
    isolated="局部进账，连刷证据不足",
    carryover="接触或命中早于本段",
    short="前后观察不足",
    split="位置不连续或超出同一区域",
)
HITS = dict(
    local="局部英雄交手",
    outgoing="本人打人",
    incoming="本人被打",
    original="命中原施压者",
    ally_in="原队友受击",
    travel_cast="位移类施放",
    creep="打兵",
    neutral="打野",
    tower="本人打塔",
    tower_in="本人受到塔伤",
    ally_down="原队友死亡记录",
    opponent_down="原施压者死亡记录",
)


def payment(bank, ids):
    if not ids:
        return "未见"
    entries = [bank[i] for i in ids]
    if len({(p["paid"], p["batch"]) for p in entries}) != 1:
        raise ValueError("First receipts must share a reception tick")
    return (
        clock(entries[0]["paid"])
        + " "
        + "、".join(f"{KINDS[p['kind']]} +{p['gold']}" for p in entries)
    )


def detail(p, windows):
    if p["kind"] == "other":
        return "仅有正额记录，不归为线野或推塔收益"
    if p["status"] != "linked":
        return {"unlocated": "计数对平，未找到附近接触", "truncated": "缺结尾计数"}.get(
            p["status"], "双通道未对平，保留收包"
        )
    proof = next(w for w in windows if w["start"] <= p["paid"] < w["end"])
    return (
        f"接触 {time(p['contact'])}，同类伤害 {time(p['damage'])}。"
        f"{span(proof['start'], proof['end'])} 对账，"
        f"兵线 {proof['creep']['delta']}，野区 {proof['neutral']['delta']} 金"
    )


def clocks(s, bank):
    def row(name, moment):
        return dict(
            label=name,
            start=moment["start"],
            first=payment(bank, moment["first"]),
            farm=payment(bank, moment["resource"]),
            linked=payment(bank, moment["contact"]),
            verified=payment(bank, moment["struck"]),
        )

    out = [row("到场起", s["trail"]["arrival"])]
    if s["bouts"]:
        first = s["bouts"][0]
        out.append(row("末次局部交手次秒起", first["post"]))
        if first["released"]:
            out.append(row("暂离确认起", first["released"]))
    return out


def sensitivity(s, bank):
    """Keep the money cutoff in step with the quiet threshold being compared."""
    payments = [bank[i] for i in s["trail"]["ids"]]
    result = {}
    for delay, groups in s["gaps"].items():
        out = []
        for g in groups:
            moment = after(payments, g["quiet"])
            out.append(
                dict(
                    **g,
                    first_payment=payment(bank, moment["first"]) if moment else "暂离未确认",
                    verified=payment(bank, moment["struck"]) if moment else "暂离未确认",
                )
            )
        result[delay] = out
    return result


def _pressure(s, w):
    at = w["at"]
    p = s["pauses"][at - s["pauses"][0]["at"]]
    view = facts(p)
    msg = f"{clock(at)} 仍需停追，生命 {view['hp']}。" + decision(p)["reason"]
    if w["free"] is None:
        msg += "这段未核实可自由移动。"
    elif w["free"] > at:
        msg += f"{clock(w['free'])} 才未见控制线索。"
    if w["chase"]:
        msg += f"{span(w['chase'][0], w['chase'][-1])} 有 {len(w['chase'])} 秒跟进迹象。"
    elif w["attacks"]:
        msg += f"其后有 {len(w['attacks'])} 秒打到英雄，最晚 {clock(w['attacks'][-1])}。"
    elif w["same"]:
        msg += "警报同秒的伤害单列，无法认定下令顺序。"
    return msg


def _actions(s):
    """Non-exclusive clues. Collapse adjacent seconds but retain distinct opponent roles."""
    result = []
    for row in s["actions"]:
        t = row["at"]
        for c in row["clues"]:
            key = c["kind"]
            label = "原施压者" if c["original"] else "另一名对手"
            prior = next(
                (r for r in reversed(result) if r["kind"] == key and r["role"] == label), None
            )
            if prior and t == prior["last"] + 1:
                prior["last"] = t
                continue
            if key == "chase":
                msg = (
                    f"两秒内{label}距本人原位拉开 {c['away']}，本人朝其现位置走近 {c['advance']}。"
                    f"{clock(c['hit'])} 本人打到该对手。"
                )
            else:
                how = "本人反打" if c["out"] else "本人受到该对手伤害"
                msg = (
                    f"{clock(c['threat'])} {label}打到队友。队友两秒向泉水拉近 {c['home_gain']}，"
                    f"本人处在两者之间，{clock(c['hit'])} {how}。只能确认掩护迹象。"
                )
            result.append(dict(kind=key, role=label, start=t, last=t, text=msg))
    return result


def turn(s):
    result = []
    if not s["bouts"]:
        return ["到场后没有可核的局部英雄伤害，不设停手时点。"]
    for i, g in enumerate(s["bouts"], 1):
        result.append(
            f"第 {i} 段 {span(g['first'], g['last'])}。"
            f"本人最后打人 {time(g['last_outgoing'])}，最后直接交手 {time(g['last_direct'])}。"
            f"暂离确认 {time(g['quiet'])}，再交手 {time(g['resumed'])}。" + ASSESS[g["assessment"]]
        )
        result.extend(_pressure(s, w) for w in g["warnings"])
        if g["same"]:
            result.append("末次交手同秒有正额入账，单列在明细，未计入其后首笔。")
    return result


def region(part):
    result = f"{STATE[part['state']]}。"
    if part["confirmed"] is not None:
        result += f"到 {time(part['confirmed'])} 才看够后五秒。"
    if part["same_area"] is not None:
        where = "仍在" if part["same_area"] else "已离开"
        result += f"{where}信号前最近的发育区，相距约 {part['from_source']}。"
    if part["jump"]:
        result += "途中出现位置跳变，不能补成连续走路。"
    if part["resumed"]:
        result += "此前或同秒又见局部交手。"
    return result


def summary(s):
    route = s["trail"]
    text = STOP_TEXT[s["stop"]] + "。"
    if route["life"] == "death":
        text += "死亡记录和状态变化已对上。"
    if route["status"] == "balanced":
        amounts = route["amounts"]
        text += f"整段兵线 {amounts['creep']}、野区 {amounts['neutral']} 金与累计计数对平。"
    else:
        text += "整段线野计数未能核实，不能把缺失当作零收入。"
    return text


def later(t, bank):
    lookup = t["later"]
    if not lookup:
        return None
    if lookup["first"]:
        return "另向后查到线野收包 " + payment(bank, lookup["first"]) + "。不延长行动判断。"
    blocker = {"life": "生命变化", "jump": "位置跳变", "combat": "新信号或交手", **STOP_TEXT}
    return (
        "本段未见后续线野收款，查找到"
        + clock(lookup["at"])
        + " 因"
        + blocker[lookup["reason"]]
        + "停止。"
    )


def _advice(s):
    """Select a moment to review. The recommendation itself was frozen at that second."""
    if not s["bouts"]:
        return "没有局部英雄交手的证据。只重看当时能否接应和换任务。"
    bout = s["bouts"][0]
    if bout["last_direct"] is None:
        return ASSESS["nearby"]
    warnings = bout["warnings"]
    start = s["pauses"][0]["at"]
    if warnings:
        chosen = max(
            warnings, key=lambda w: (bool(w["chase"]), bool(w["attacks"]), w["until"] - w["at"])
        )
        t = chosen["at"]
        row = s["pauses"][t - start]
        text = f"重点回看 {clock(t)} 的停追提示。" + decision(row)["reason"]
        if chosen["free"] is None or chosen["free"] > t:
            text += "控制条件仍需核对，不能假定能直接离开。"
        if chosen["chase"]:
            text += f"到 {clock(chosen['chase'][-1])} 仍有跟进迹象。"
        return text
    prefix = ""
    for p, q in zip(s["pauses"], s["pauses"][1:], strict=False):
        if bout["quiet"] is not None and q["at"] > bout["quiet"]:
            break
        key = p["choice"]["call"]
        if key in ("chase", "cover") and q["choice"]["call"] != key:
            prefix = f"{clock(p['at'])} 还能考虑{CALL[key]}。"
            return (
                prefix
                + clock(q["at"])
                + " 改为"
                + decision(q)["title"]
                + "。"
                + decision(q)["reason"]
            )
    if bout["quiet"] is None:
        return ASSESS["unconfirmed"]
    first = next(
        (
            v
            for v in s["pauses"]
            if v["at"] >= bout["last"] + 1 and v["choice"]["call"] in ("push", "farm", "withdraw")
        ),
        None,
    )
    if first and (bout["resumed"] is None or first["at"] < bout["resumed"]):
        tip = decision(first)
        return f"{clock(first['at'])} 可考虑{tip['title']}。" + tip["reason"]
    return ASSESS["watch"]


def _follow(s, bank):
    trail = s["trail"]
    contacts = s["bouts"]
    events = []
    if contacts:
        first = contacts[0]
        events.append((first["last"], "首段最后一次局部交手"))
        if first["quiet"] is not None:
            events.append((first["quiet"], "确认暂离"))
        if first["resumed"] is not None:
            events.append((first["resumed"], "附近再次交手"))
    tower = s["switches"]["tower"]["hit"]
    if tower is not None:
        p = s["pauses"][tower - s["pauses"][0]["at"]]
        msg = "本人开始打塔"
        if p["choice"]["call"] != "push":
            msg += "，当时建议" + decision(p)["title"]
            offer = s["switches"]["tower"]["offer"]
            if offer is not None and offer > tower:
                events.append((offer, "首次满足转推条件"))
        events.append((tower, msg))
    origin = contacts[0]["post"] if contacts else trail["arrival"]
    label = "交手后首笔" if contacts else "到场后首笔"
    for key, name in (("first", label), ("struck", "有新接触与命中的首笔线野收入")):
        ids = origin[key]
        if ids and (key == "first" or ids != origin["first"]):
            t = bank[ids[0]]["paid"]
            events.append((t, name + "为 " + payment(bank, ids).removeprefix(clock(t) + " ")))
    steady = next((g for g in trail["groups"] if g["state"] == "repeated"), None)
    if steady:
        action = "收线" if steady["kind"] == "creep" else "打野"
        events.append((steady["last"], f"这一段连续{action}共对上 {steady['gold']} 金"))
    tail = ""
    if trail["groups"] and not steady:
        tail = "有线野进账，尚不足以确认连续发育。"
    elif not origin["first"] and origin["start"] < s["end"]:
        tail = "余下观察里未见正额收款。"
    return "".join(f"{clock(t)} {v}。" for t, v in sorted(events, key=lambda p: p[0])) + tail


def changes(s):
    out = []
    for k in ("chase", "cover"):
        row = s["stress"]["motion"][k]
        if not row["base"]:
            continue
        extra = "，要求同一对手近三秒打过队友" if k == "cover" else ""
        stays = row["strict"]
        verdict = f"仍有 {len(stays)} 秒满足" if stays else "不再满足，只保留位置与伤害事实"
        out.append(
            f"{CALL[k]}迹象原有 {len(row['base'])} 秒。把两秒位移从 200 提到 300"
            f"{extra}，{verdict}。"
        )
    return out


def thresholds(s):
    out = ["固定近四秒和其他条件，调整低血比例与净掉血百分点，列出持续警报的确认及结束时刻。"]
    for v in s["stress"]["alerts"]:
        spans = "、".join(span(a, b) for a, b in v["spans"]) or "没有持续警报"
        out.append(f"生命至多 {v['hp']}%，或净降至少 {v['loss']} 个百分点并受到英雄伤害。{spans}。")
    return out


def _events(s):
    notes = []
    for k in ("travel_cast", "original", "opponent_down", "ally_down", "tower_in", "tower"):
        times = [a["at"] for a in s["actions"] if k in a["hits"]]
        if times:
            extra = f"，最后一次 {clock(times[-1])}" if len(times) > 1 else ""
            notes.append(f"{clock(times[0])} 首见{HITS[k]}{extra}。")
    return notes


def lines(s, bank):
    """Common projection for the revealed chronology. All payment IDs are local joins."""
    trail = s["trail"]
    legs = trail["legs"]
    return dict(
        summary=summary(s),
        brief=[t for t in (_advice(s), _follow(s, bank)) if t],
        turn=turn(s) + _events(s),
        motion=changes(s),
        thresholds=thresholds(s),
        clues=_actions(s),
        clocks=clocks(s, bank),
        comparisons=sensitivity(s, bank),
        later=later(trail, bank),
        groups=[
            dict(
                first=p["first"],
                last=p["last"],
                gold=p["gold"],
                kind=KINDS[p["kind"]],
                caption=region(p),
                contact=p["contact"],
                distance=p["from_fight"],
            )
            for p in trail["groups"]
        ],
        legs=[
            dict(
                start=p["start"],
                last=p["last"],
                name=KINDS[p["kind"]],
                marks="，".join(f"{HITS[k]} {p['marks'][k]}" for k in HITS if k in p["marks"]),
                jump=bool(p["marks"].get("jump")),
                distance=p["distance"],
                near="、".join(KINDS[k] for k in p["near"]),
            )
            for p in legs
        ],
    )


def _write(s, ledger):
    bank = {p["id"]: p for p in ledger["payments"]}
    story = lines(s, bank)
    rows = [*story["brief"], "", story["summary"], "", *["- " + r for r in story["turn"]]]
    for r in story["clues"]:
        rows.append(f"- {span(r['start'], r['last'])} {CALL[r['kind']]}迹象。{r['text']}")
    rows.extend(
        [
            "",
            "| 无局部英雄伤害 | 第一次确认 | 再交手 | 确认后首笔 | 接触及命中均在确认后的首笔 |",
            "|---|---|---|---|---|",
        ]
    )
    for n, groups in story["comparisons"].items():
        if groups:
            g = groups[0]
            rows.append(
                f"| {n} 秒 | {time(g['quiet'])} | {time(g['resumed'])} | "
                f"{g['first_payment']} | {g['verified']} |"
            )
    rows.extend(["", "**换一组门槛再看**", "", *story["motion"], *story["thresholds"]])
    rows.extend(["", "**当时的选择**", ""])
    for run in s["runs"]:
        p = s["pauses"][run["start"] - s["pauses"][0]["at"]]
        option = decision(p)
        status = facts(p)
        rows.append(
            f"- {span(run['start'], run['last'])} {option['title']}。"
            f"段首生命 {status['hp']}，近处敌 {status['foes']}、友 {status['friends']}。"
            f"{option['reason']}{option['recheck']}"
        )
    rows.extend(
        [
            "",
            "**第一段交手之后**",
            "",
            "| 任务 | 首次列为可选 | 靠近 | 本人首次打到 |",
            "|---|---|---|---|",
        ]
    )
    for k in ("tower", "creep", "neutral"):
        v = s["switches"][k]
        contact = time(v["contact"]) if k != "tower" else "见塔区证据"
        rows.append(f"| {KINDS[k]} | {time(v['offer'])} | {contact} | {time(v['hit'])} |")
    rows.extend(
        [
            "",
            "| 观察起点 | 首笔正额 | 首笔线野 | 有段内接触 | 再要求段内命中 |",
            "|---|---|---|---|---|",
        ]
    )
    for r in story["clocks"]:
        rows.append(
            f"| {clock(r['start'])} {r['label']} | {r['first']} | {r['farm']} | "
            f"{r['linked']} | {r['verified']} |"
        )
    rows.append("")
    for p in story["groups"]:
        rows.append(f"- {span(p['first'], p['last'])} {p['kind']} +{p['gold']} 金。{p['caption']}")
    if story["later"]:
        rows.append(story["later"])
    rows.extend(["", "**后续路线**", ""])
    for p in story["legs"]:
        prefix = "位置跳变后，" if p["jump"] else ""
        note = p["marks"] or f"首末相距约 {p['distance']}"
        rows.append(f"- {span(p['start'], p['last'])} {prefix}{p['name']}。{note}。")
    if s["trail"]["ids"]:
        rows.extend(["", "**到场后收款明细**", ""])
        for key in s["trail"]["ids"]:
            p = bank[key]
            rows.append(f"- {payment(bank, [key])}。{detail(p, ledger['windows'])}。")
    return rows


def notebook(data):
    rows = [
        "# 一号位到场以后",
        "",
        LIMITS,
        "",
        EVIDENCE,
        "",
        MONEY,
        "",
        "以下按信号排序。首段局部英雄交手结束后再看换任务，默认需五个完整安静秒。",
    ]
    for label, side in zip("甲乙", data["teams"], strict=True):
        rows.extend(["", f"## {label}方", "", role_text(side["role"])])
        for c in side["cases"]:
            e = c["entry"]
            rows.extend(
                [
                    "",
                    f"### {clock(e['signal'])}　{ENTRY[e['kind']]}",
                    "",
                    context(c) + approach(c),
                    "",
                ]
            )
            if c["study"]:
                rows.extend(_write(c["study"], side["ledger"]))
            else:
                rows.append("不能判断到场后的选择，不归入退出交战的分母。")
    return "\n".join(rows).rstrip() + "\n"
