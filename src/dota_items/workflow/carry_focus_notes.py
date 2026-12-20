"""The offline and text editions share the same short explanation and evidence links."""

from . import carry_pace_notes as pace
from . import carry_recovery_notes as recovery
from .carry_focus_questions import HINT, advice, question
from .carry_journey_notes import clock, role_text

GROUPS = dict(pace="连续发育", recovery="交手后回刷", review="工作区匿名复盘")
EXPLAIN = (
    "按同一名一号位的本方视野，复查 10:00 至 25:00 前。"
    "优先看有时限、交接失效或任务冲突的决定，再找不同类型的取舍。"
    "每次选择只占一处，最多三处，不按金额排序。"
)
LIMITS = (
    "选题使用赛后证据。暂停判断只用当时画面和此前动作。"
    "附近同类命中无法锁定补刀对象。复查秒数不能折算成损失。"
)
EMPTY = "没有同时具备可比较条件与后续动作的决定，保留空缺。"
PROOF = {**recovery.PROOF, "earlier": "暂停前出手", "resumed": "与动身后第一下相符"}
FLAGS = dict(
    multiple="同类目标不唯一",
    lost="目标跟踪中断",
    vision="敌情或队友位置不连续",
    pressure="队友承压",
)
DISPOSITION = dict(
    limit="同段有候选，本次只列前三处",
    overlap="与入选决定重叠",
    passive="尚未看到本人主动交手",
    open="没有单独可核的恢复命中",
    weak="缺少可比较的选择或后续依据",
)
SIGNS = {
    **pace.MARK,
    "cast": "施放传送类道具",
    "fight": "本人打到英雄",
    "attacked": "本人受击",
    "near_tower": "在相符的敌塔附近打塔",
}
STOPPERS = {**pace.CUT, **recovery.STATUS, "new_task": "另有新任务", "next": "下一处复盘开始"}


def _pace_link(group):
    if group.startswith("recovery-"):
        return None
    return "carry-pace.html#" + group.replace("pace-", "exercise-") + "-"


def _links(group, at, case):
    links = []
    if base := _pace_link(group):
        links.append(dict(label="整段发育", href=base + str(at)))
    if case:
        code = group.replace("pace-", "prior-").replace("recovery-", "exercise-")
        links.append(
            dict(label="战后恢复", href=f"carry-recovery.html#{code}-{case['origin']}-{case['at']}")
        )
    return links


def _route(a):
    events = []
    seen = set()
    for entry in a["path"]:
        at = entry["at"]
        signals = [SIGNS[k] for k in entry["signs"] if k not in seen]
        seen.update(entry["signs"])
        if at in (a["hit"], a["resume"]):
            signals.extend(pace.ACT[k] for k in entry["work"])
        if signals:
            events.append(dict(at=at, label="、".join(signals)))
    return events


def _receipts(m):
    titles = dict(first="先到账", farm="首批线野", link="与第一下相符", resumed="动身后命中")
    for b in m["batches"]:
        roles = [v for k, v in titles.items() if m[k] == b["number"]]
        lines = []
        for p in b["lines"]:
            when = "" if p["hit"] is None else f"，命中 {clock(p['hit'])}"
            lines.append(f"{pace.KINDS[p['kind']]} +{p['gold']}（{PROOF[p['proof']]}{when}）")
        yield dict(
            at=b["at"], label=f"第 {b['order']} 批 · " + " / ".join(roles), text="、".join(lines)
        )


def _paid(a, m):
    if a["hit"] is None:
        return "未见本人在线野附近出手，不能用到账倒推恢复时间。"
    if m["link"] is None:
        return "本段未核到与第一下相符的收款。"
    b = next(b for b in m["batches"] if b["number"] == m["link"])
    linked = sum(p["gold"] for p in b["lines"] if p["proof"] == "first")
    return f"{clock(b['at'])} 首批与该次命中相符的线野收入 +{linked}。"


def _facts(r):
    parts = []
    if r["step"] is not None:
        parts.append(f"较上秒移动 {r['step']:g}")
    for k, label in (("outgoing", "打到英雄"), ("incoming", "受到攻击")):
        if r[k]:
            parts.append(f"{label} {r[k]} 次")
    for k, v in sorted(r["actions"].items()):
        label = dict(**pace.KINDS, tower="塔", travel_cast="位移", tower_in="受塔击")[k]
        parts.append(f"{label} {v} 次")
    parts.extend(pace.MARK[k] for k in r["marks"])
    return dict(
        at=r["at"], activity=pace.ACT[r["activity"]], detail="、".join(parts) or "没有其他动作记录"
    )


def _summary(p):
    q, a, m = p["question"], p["actual"], p["money"]
    hit = a["hit"]
    if hit is None:
        first = f"追到 {clock(a['last'])} 的本人动作。"
    else:
        kinds = next(e["work"] for e in a["path"] if e["at"] == hit)
        first = f"{clock(hit)} 首次" + "、".join(pace.ACT[k] for k in kinds) + "。"
    if q["stage"] == "support" and hit is not None and a["resume"] != hit:
        first += "动身后的出手另核。"
        if a["resume"] is not None:
            first += f"{clock(a['resume'])} 再次打到线野。"
    return first + _paid(a, m)


def _lesson(p):
    q, a = p["question"], p["actual"]

    def first(key):
        return next((s["at"] for s in a["path"] if key in s["signs"]), None)

    if q["stage"] == "defense" and first("landed"):
        msg = f"{clock(first('landed'))} 位移与传塔相符。"
        if at := first("arrive"):
            msg += f"距决定 {at - q['at']} 秒到接线点。"
        if first("defended"):
            msg += "随后核到本人在同批兵附近出手。"
        return msg
    if q["stage"] == "support":
        when = first("toward_ally")
        if when is None:
            return "未能同时确认朝受击点和移动中的队友靠近，单凭两人靠近不能判定支援。"
        time = f"{clock(when)} 首次看到本人同时向队友和原受击点靠近。"
        if a["hit"] and a["hit"] < when:
            return "动身前先打了资源。" + time
        return time
    if q["call"] == "withdraw" and first("fight"):
        return (
            f"已出现撤退信号，{clock(first('fight'))} 本人仍打到英雄。回看当时有无掩护或脱身需要。"
        )
    if q["call"] == "cover":
        return "队友仍受压，不能把这段时间都算作可以省掉的等待。"
    if p["revision"]:
        v = p["revision"]
        new = advice(v["stage"], v["prompt"])["call"]
        return f"{clock(v['at'])} 当时的判断转为“{new}”。核对具体是哪项条件变了。"
    if r := p["recovery"]:
        info = r["assessment"]
        if info["review_from"]:
            return f"出手前连续 {info['tail']} 秒满足复查条件。先看攻击间隔和走位，不能直接判慢。"
        if info["status"] == "walking":
            return "已观察到接近目标的过程，走到附近和能立即出手还要分开核对。"
    return HINT[q["cue"]]


def _review(p):
    a, m, r = p["actual"], p["money"], p["recovery"]
    before = m["before"]
    text = []
    if p["revision"]:
        v = p["revision"]
        updated = advice(v["stage"], v["prompt"])
        text.append(f"{clock(v['at'])} 条件变化，转为“{updated['call']}”。" + updated["why"])
    if r:
        text.append(f"{clock(r['origin'])} 局部交手。" + recovery.diagnosis(r))
        if r["entry"]:
            text.append(recovery.entry_text(r["entry"]))
    if before:
        text.append(
            f"暂停前最近的线野收入在 {clock(before['at'])}，"
            f"第 {before['order']} 批 +{before['gold']}。"
        )
    stop = "next" if m["end"] < a["end"] else a["stop"]
    text.append(f"收款只查到 {clock(m['end'] - 1)}，{STOPPERS[stop]}。同秒可分批，同批不排先后。")
    return text


def _card(group, p):
    q = p["question"]
    a = p["actual"]
    at = q["at"]
    count = a["until"] - at
    window = "出手前" if a["hit"] is not None else "至最后可核动作"
    hint = HINT[q["cue"]]
    if p["recovery"] and p["recovery"]["assessment"]["review_from"] == at:
        hint += "已逐秒确认出手前有连续一段值得回看。"
    return dict(
        pause=question(q, p["prior"]),
        advice=advice(q["stage"], q["prompt"]),
        result=dict(
            rank=p["rank"],
            lesson=_lesson(p),
            hint=hint,
            summary=_summary(p),
            allocation=f"{window} {count} 秒。" + pace.allocation(a["budget"]) + "。"
            if count
            else "暂停当秒已有出手，没有完整的等待秒。",
            route=_route(a),
            batches=list(_receipts(p["money"])),
            notes=_review(p),
            links=_links(group, at, p["recovery"]),
            frames=[_facts(r) for r in p["trace"]],
        ),
    )


def _audit(code, report):
    c = report["counts"]
    text = (
        f"逐秒找到 {c['eligible']} 个有动作可查的暂停。"
        f"与入选决定重叠 {c['overlap']} 个，排在前三之外 {c['overflow']} 个，"
        f"保留 {c['selected']} 处。"
        f"另有 {sum(c['unobserved'].values())} 个暂停缺少相符的后续动作。"
        f"局部交手 {c['contacts']} 秒，共 {c['bouts']} 段。"
    )
    details = []
    for r in report["contacts"]:
        who = recovery.ROLES[r["involvement"]]
        status = recovery.STATUS[r["status"]]
        selected = (
            f"同段归入第 {r['included']} 处" if r["included"] else DISPOSITION[r["disposition"]]
        )
        keys = [f"{FLAGS[k]} {len(v)} 秒" for k, v in sorted(r["flags"].items())]
        key = code.replace("pace-", "prior-").replace("recovery-", "exercise-")
        stamp = f"carry-recovery.html#{key}-{r['at']}"
        details.append(
            dict(
                at=r["at"], text=f"{who} · {status} · {selected}", flags="、".join(keys), href=stamp
            )
        )
    return dict(text=text, contacts=details)


COLOURS = dict(
    lane=("收线", ("creep",)),
    camp=("打野", ("neutral",)),
    fight=("交战", ("battle",)),
    mission=("支援和塔线", ("support", "tower", "tp", "cast", "return")),
    walk=("移动", ("walk", "small")),
    base=("泉边", ("refill", "respawn", "fountain")),
    lost=("阵亡或断点", ("dead", "gap", "jump")),
    misc=("其余观察", ("near", "unknown", "remote", "mixed", "near_fight", "fire", "wait")),
)


def _series(code, source):
    classes = {k: tag for tag, (_, keys) in COLOURS.items() for k in keys}
    runs = []
    durations = {}
    for row in source["runs"]:
        name = classes[row["activity"]]
        durations[name] = durations.get(name, 0) + row["end"] - row["start"]
        runs.append(
            [row["start"], row["end"], name, pace.ACT[row["activity"]], pace.CUT.get(row["cut"])]
        )
    cash = {}
    for b in source["batches"]:
        line = f"第 {b['order']} 批 " + pace.amount(b["gold"])
        cash.setdefault(str(b["at"]), []).append(line)
    legend = [
        [name, title, durations[name]] for name, (title, _) in COLOURS.items() if name in durations
    ]
    return dict(runs=runs, cash=cash, legend=legend, href=_pace_link(code))


def project(data, local=False):
    keys = ("review",) if local else ("pace", "recovery")
    if set(data) != set(keys):
        raise ValueError("Cannot mix local and exercise reports")
    teams = []
    for key in keys:
        for letter, name, team in zip("ab", "甲乙", data[key]["teams"], strict=True):
            code = f"{key}-{letter}"
            report = team["report"]
            cards = [_card(code, p) for p in report["picks"]] if report else []
            teams.append(
                dict(
                    code=code,
                    name=GROUPS[key] + f" · {name}方",
                    role=role_text(team["role"]),
                    cards=cards,
                    series=_series(code, report["sequence"]) if report else None,
                    audit=_audit(code, report) if report else None,
                )
            )
    return dict(
        teams=teams,
        overview=local,
        scope="工作区匿名复盘 · 请勿外传" if local else "独立构造练习 · 无真实对局",
        rules=EXPLAIN,
        limits=LIMITS,
        empty=EMPTY,
    )


def notebook(data, *, local=False):
    model = project(data, local)
    out = ["# 一号位的关键决定 · " + model["scope"], EXPLAIN, LIMITS]
    for team in model["teams"]:
        out.extend(["## " + team["name"], team["role"]])
        if team["series"]:
            out.append(
                "主要活动按秒归类，"
                + "、".join(f"{k} {v} 秒" for _, k, v in team["series"]["legend"])
                + "。"
            )
        if not team["cards"]:
            if team["audit"]:
                out.append(EMPTY)
            continue
        for card in team["cards"]:
            p, d, r = card["pause"], card["advice"], card["result"]
            out.extend(
                [
                    f"### {clock(p['time'])}　{p['title']}（复查顺序 {r['rank']}）",
                    r["hint"],
                    "".join(p["facts"]),
                    " / ".join(p["votes"]),
                    f"**{d['call']}**　{d['why']}{d['change']}",
                ]
            )
            if d["trials"]:
                out.append(
                    "。".join(t["delay"] + t["path"] + "，" + t["margin"] for t in d["trials"])
                    + "。"
                )
            out.extend(
                [
                    " → ".join(clock(s["at"]) + " " + s["label"] for s in r["route"]),
                    r["allocation"],
                    r["summary"],
                ]
            )
            out.extend(f"- {clock(b['at'])} {b['label']}　{b['text']}" for b in r["batches"])
            if r["lesson"] != r["hint"]:
                out.append(r["lesson"])
            out.extend(r["notes"])
            out.append(" · ".join(f"[{k['label']}]({k['href']})" for k in r["links"]))
        out.append(team["audit"]["text"])
    return "\n\n".join(out) + "\n"
