"""Chinese prompts depend only on the original scene, never on ranking or later actions."""

from . import carry_pace_notes as pace
from . import carry_recovery_notes as recovery
from .carry_exit_notes import RECHECK
from .carry_journey_notes import clock, percent
from .carry_response_notes import ADVICE
from .carry_routes_notes import seconds

THEME = dict(
    support="支援",
    fight="交战取舍",
    objective="塔与兵线",
    route="收线转野",
    relay="交接",
    defense="回防",
    recovery="恢复发育",
)
TITLE = dict(
    support="现在动身，还是再收一点？",
    exit="这次交手还值得留吗？",
    route="打完以后，下一站去哪？",
    relay="这一波要自己回去接吗？",
    defense="步行已晚，值得交 TP 吗？",
    nearby="兵和野都在身边，先看哪边？",
)
VOTE = dict(
    support=["现在接应", "先收眼前资源", "先核目标压力"],
    exit=["继续追击", "掩护队友", "先撤离", "转向塔线"],
    route=["等兵推塔", "清线再走", "直接转野"],
    relay=["再打一组", "自己回线", "让队友接线"],
    defense=["交 TP 补位", "找另一人接手", "在对侧换塔或发育"],
    nearby=["先收线", "先打野", "先核安全"],
)
RECOVER = dict(
    fight=("队友还在承压，能先回去刷吗？", ["先接应队友", "先回到资源旁", "先撤到安全处"]),
    objective=("再留两秒，兵线还赶得上吗？", ["继续压塔", "先顾己塔兵线", "转入野区"]),
    route=("先收线还是转野？", ["先接线", "先打野", "继续观察"]),
    recovery=("现在能重新出手了吗？", ["接近可见资源", "再留两秒", "先确认退路"]),
)
HINT = dict(
    failed="原接线安排失效。步行已晚，传送、换人和留在对侧的代价不同。",
    deadline="留场时间或路程改变后，按时接线的判断可能改变。",
    competing="接战与眼前的地图目标同时需要人。",
    pressured="可以把队友承压和本人手边的资源放在一起比较。",
    shared="有具体队友可以接线，值得核对本人留在对侧的条件。",
    cover="队友仍在承压。要确认什么时候可以离开。",
    objectives="塔压和发育可以在同一时点比较。",
    pursuit="有继续追击的线索，也要核对回撤条件。",
    detour="回线有时间限制，绕去打野可能用掉余量。",
    resource="当时能同时比较回线和转野。",
    respond="有可估时的接战信号，值得核对何时动身。",
    leave="有交战压力和本人危险信号，需要决定何时撤出。",
    together="两类资源同时出现，值得核对顺序。",
    **{"return": "交手已安静，附近有可以重新接近的目标。"},
)


def _resource_facts(view):
    facts = [f"上次局部交手后已过 {view['since']} 个完整安静秒。"]
    for a in view["ally"]["pressure"]:
        facts.append(
            f"队友距你 {a['distance']}，生命 {percent(a['hp'])}，"
            f"{a['age']} 秒前受击。近四秒见 {a['attackers']} 名攻击者。"
            + ("正在向泉水方向撤。" if a["back"] else "")
        )
    if view["push"]:
        facts.append(recovery.safety(view)[-1])
    for kind, label in (("creep", "敌兵"), ("neutral", "野怪")):
        o = view["options"][kind]
        if not o:
            continue
        text = f"最近{label}相距约 {o['distance']}，直走到附近约 {seconds(o['direct'])}。"
        if o["blocks"]:
            text += "、".join(recovery.BLOCK[k] for k in o["blocks"]) + "。"
        if o["wave"]:
            w = o["wave"]
            text += f"预计 {seconds(w['eta'])} 后进己塔区，往进塔处直走约 {seconds(w['direct'])}。"
        facts.append(text)
    return facts


def question(q, prior=()):
    stage, p = q["stage"], q["prompt"]
    facts = [pace.snapshot(q["scene"])]
    if prior:
        actions = [clock(r["at"]) + " " + "、".join(pace.ACT[k] for k in r["work"]) for r in prior]
        facts.insert(0, "此前 30 秒内的线野出手　" + " → ".join(actions) + "。")
    if stage == "recovery":
        title, options = RECOVER[q["theme"]]
        facts.extend(_resource_facts(p["view"]))
        if q["theme"] == "objective" and p["view"]["defending"]:
            title = "己塔在掉血，先顾哪边？"
        elif q["theme"] == "objective" and q["cue"] != "deadline":
            title = "塔前还有任务，还是先回去刷？"
            options = ["跟兵压塔", "转回兵线", "转入野区"]
    else:
        title, options = TITLE[stage], VOTE[stage]
        if stage != "nearby":
            facts.append(pace.problem(p))
        if stage == "defense":
            facts.append(
                f"步行余量 {seconds(p['margin'])}。传塔试算 {seconds(p['eta'])}，"
                f"余量 {seconds(p['spare'])}。"
            )
        if stage == "support" and not (q["scene"]["line"] or q["scene"]["wild"]):
            title = "要不要为这次接战改道？"
            options = ["先靠近队友", "继续原路线", "等位置更新"]
    return dict(time=q["at"], theme=THEME[q["theme"]], title=title, facts=facts, votes=options)


def _margin(t):
    if t == 0:
        return "刚好赶上"
    return ("预计晚 " if t < 0 else "预计余 ") + seconds(abs(t))


def _travel(p):
    lines = []
    for r in p["choice"]["trials"]:
        if r["margin"] is None or r["delay"] not in (0, 2):
            continue
        path = "直走" if r["path"] == "direct" else "多走两成"
        delay = "立即走" if not r["delay"] else "留两秒"
        lines.append(dict(path=path, delay=delay, margin=_margin(r["margin"])))
    return lines


def advice(stage, p):
    if stage == "nearby":
        return dict(
            call="先核分工和退路",
            why="只知道两种资源都在附近，无法判断哪一边先消失。",
            change="有队友已经在清线或眼前出现危险时，重看另一侧。",
            trials=[],
        )
    if stage == "recovery":
        choice = p["choice"]
        change = "队友再受击、目标失察或退路受威胁时，先停下重看。"
        if choice["call"] == "cover":
            change = "队友脱离压力且退路还在时，再转去接资源。"
        elif choice["variant"]:
            change = "留场或绕路用完余量时，马上重查来兵。零余量也没有容错。"
        elif choice["call"] in ("tower", "defend"):
            change = "塔压消退或守方露面时，重新看兵线和野区。"
        return dict(
            call=recovery.CALL[choice["call"]],
            why=recovery.WHY[choice["reason"]],
            change=change,
            trials=_travel(p),
        )
    value = pace.prompt(p)
    change = dict(
        route="兵线被截、队友离开或撤离路线有威胁时，重新选路。",
        relay="接线人转身或兵线加快时，立即重算本人回线余量。",
        defense="落点不安全就暂停传送。若另一人已经到位，重新评估对侧资源。",
    )
    if stage == "support":
        when = ADVICE[p["call"]][2]
    elif stage == "exit":
        when = RECHECK[p["call"]]
    else:
        when = change[stage]
    return dict(call=value["name"], why=value["why"], change=when, trials=[])
