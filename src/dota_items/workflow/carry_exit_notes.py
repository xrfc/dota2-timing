"""Language for the pause. This module has no access to later events or money."""

from .carry_journey_notes import clock, percent
from .carry_response_notes import ADVICE, FAMILY, GATES, PATTERN, REASON

KINDS = dict(
    creep="兵线",
    neutral="野区",
    tower="防御塔",
    other="其他正额",
    tower_in="受到塔伤",
    combat="局部交手",
    travel="移动或停留",
    mixed="线野交错",
    home="泉水附近",
)
ENTRY = dict(
    joined="后来到场",
    present="原已在场",
    site_only="只到原地点",
    outside="未到场",
    unlocated="本人定位缺失",
    interrupted="途中中断",
    truncated="观察不足",
)
CALL = dict(
    chase="继续追击",
    cover="掩护撤退",
    push="转推防御塔",
    farm="回去发育",
    withdraw="停追撤出",
    hold="停步观察",
    defend="就近守塔",
    regroup="收拢站位",
    unknown="暂不判断",
)
RISK = dict(
    low="本人生命只剩 35% 或更低，优先找出口。",
    burst="近四秒净掉血至少 20 个百分点，期间有可见英雄伤害。先拉开再看。",
    fire="近四秒被对方塔打到。先摆脱塔火，等兵线和承伤条件改变再靠近。",
    numbers="近处可见对手多于本方在场人数，先缩到队友能接应的位置。",
    missing="本人生命比例不明，先核对状态，不能据此支持深入。",
)
RECHECK = dict(
    chase="对手消失、拉不开优势或进入无兵掩护的塔区，就停追。",
    cover="留在队友与威胁之间。队友拉开后一起退，不为补伤害继续深入。",
    push="先看谁在吃塔伤。兵线消失、自己被塔打到或守方回到塔下就停。",
    farm="先接近可见且附近没看到对手的资源。视野或队友压力变化就重看。",
    withdraw="先脱离当前威胁。若正受控，等能移动再执行，别预设能直接传走。",
    hold="等视野和控制状态更新，自身可动、目标明确后再换任务。",
    defend="靠近己方掉血的塔，先确认能否清兵和谁能接应。",
    regroup="没有足够证据支持深入。沿有视野的方向靠拢，再找线野。",
    unknown="补齐状态后再作选择。",
)
# Each rejection concerns one option, independently of the overall priority.
OPTIONS = dict(
    chase=dict(
        candidate="近期打过或威胁队友的低血对手正在拉开，仍在近处。",
        unseen="附近没有看得见且近期交过手或威胁队友的目标。",
        lost_track="对手轨迹不连续，无法确认拉开方向。",
        stationary="看得见交手对象，还没看到足够的拉开位移。",
        unknown_hp="正在拉开的目标血量不明。",
        healthy="拉开的可见目标尚不满足低血条件。",
        dive="已靠近敌塔，塔边没看到己方兵。",
        exposed="自己的生命余量或人数条件不足。",
    ),
    cover=dict(
        candidate="队友仍在近处受压，已有回撤、低血或遭多人攻击的迹象。",
        apart="原队友已远离，或连续定位中断。",
        quiet="近四秒未见这名队友再受英雄伤害。",
        missing_threat="虽有受击记录，此刻还看不到可接应的施压者。",
        nearby="队友还在近处，需要继续看血量和回撤方向。",
    ),
    push=dict(
        candidate="敌塔旁有己方兵，附近及这座塔旁未见守方英雄。",
        no_tower="没看到可转推的附近敌塔。",
        no_wave="塔边没看到己方兵。",
        contested="本人或有兵的塔附近仍能看到对手。",
        fog="附近对手刚从视野中消失，先确认守方动向。",
    ),
    farm=dict(
        candidate="近处可见线野，至少一处周围没看到对手。",
        unseen="附近还没看到可转去的兵线或野怪。",
        contested="自己或可选资源附近仍有可见对手。",
        fog="附近对手刚消失，先查去路。",
        dive="仍在敌塔近区，先离开塔下。",
    ),
)
LIMITS = (
    "先按暂停秒开头作判断，不读取这一秒稍后收到的事件。15:00 正补只用来回看身份。"
    "1200 内算靠近，没看到敌人也可能有风险。"
)
EVIDENCE = (
    "两秒位移和同一目标的伤害只能提示追击或掩护。受控、持续伤害与技能延迟可能使动作晚于决定。"
    "停手、暂时没有局部英雄伤害、离开塔火和恢复发育分开看。"
)
MONEY = (
    "正额按接收顺序列出，同一时点并列。其他正额不猜来源。线野收款要与两类累计计数对账，"
    "再查前六秒内同一连续段的可见接触和同类命中，不指认某只单位。片段可能重叠，金额不能跨片相加。"
)


def time(t):
    return "未见" if t is None else clock(t)


def context(case):
    e, op = case["entry"], case["approach"]
    origin = f"{clock(e['signal'])} 队友接战。起初判断为“{ADVICE[op['direction']][0]}”。"
    if e["kind"] == "present":
        return f"{clock(e['signal'])} 队友接战时，本人已在附近。"
    if e["at"] is not None:
        link = f"{clock(e['at'])} 靠近移动中的队友，距信号 {e['at'] - e['signal']} 秒。"
    elif e["kind"] == "site_only":
        link = f"{clock(e['fixed'])} 到过原受击点附近，未核实赶上这名队友。"
    else:
        link = ENTRY[e["kind"]] + "，没有可核的到场时刻。"
    return origin + link


def approach(case):
    e, op = case["entry"], case["approach"]
    return (
        f"原接应记录为“{PATTERN[op['pattern']]}”。"
        f"原地点 {time(e['fixed'])}，移动队友 {time(e['at'])}。"
    )


def _reason(v):
    choice = v["choice"]
    key = choice["call"]
    if choice["risk"]:
        return RISK[choice["risk"]]
    if key in OPTIONS:
        text = OPTIONS[key]["candidate"]
        if key == "farm":
            text += " 可先看" + "、".join(KINDS[k] for k in choice["resources"]) + "。"
        return text
    if key == "defend":
        return "本方附近的塔在连续观察中净掉血，先处理防守。"
    if key == "regroup":
        return "当前没有明确的追击、掩护、转塔或转线野条件。"
    if choice["unavailable"] or v["actor"]["disarmed"]:
        return "有控制或缴械线索，或控制状态不明。先核能否行动。"
    if choice["urgent"]:
        return "身边的队友刚受击，先看清施压者和队友的下一步。"
    if choice["hot"]:
        return "最近两秒附近还有英雄交手，暂时别走深。"
    return "近处仍有可见对手，缺少继续深入的充分依据。"


def decision(v):
    key = v["choice"]["call"]
    return dict(
        key=key,
        title=CALL[key],
        reason=_reason(v),
        recheck=RECHECK[key],
        options={k: OPTIONS[k][state] for k, state in v["choice"]["options"].items()},
    )


def _control(p):
    conditions = p["control"]
    if conditions is None:
        return "控制状态未知"
    flags = [REASON[k] for k in conditions]
    if p["disarmed"]:
        flags.append("缴械")
    return "、".join(flags) if flags else "未见定身、眩晕、变形或缴械"


def _loss(x):
    if x is None:
        return "四秒血量变化待核"
    return f"四秒净降 {x:g} 个百分点" if x > 0 else "四秒内未见净掉血"


def _knows(ally):
    if not ally:
        return "队友连续定位中断，不能认定已撤走或阵亡。"
    motion = ally["home_gain"]
    drift = (
        "回撤方向待核"
        if motion is None
        else f"两秒向己方泉水拉近 {motion}"
        if motion > 0
        else "两秒内未靠近泉水"
    )
    return (
        f"相距 {ally['gap']}，近四秒受击 {ally['hits']} 次，来自 {ally['attackers']} 名对手。"
        f"{drift}，{_loss(ally['loss'])}。"
    )


def _enemy(r):
    flags = [
        "原施压者" if r["original"] else "其他对手",
        f"相距 {r['gap']}",
        f"生命 {percent(r['hp'])}",
    ]
    if r["away"] is None:
        flags.append("方向待核")
    elif r["fleeing"]:
        flags.append(f"两秒拉开 {r['away']}")
    if r["follows"]:
        flags.append(f"本人跟进 {r['advance']}")
    if r["threat"] and r["screen"]:
        flags.append("本人在队友与威胁之间")
    return "，".join(flags) + "。"


def _tower(g):
    label = "敌塔" if g["opposing"] else "己塔"
    force = "己方" if g["opposing"] else "敌方"
    return (
        f"{label}相距 {g['gap']}，生命 {percent(g['hp'])}，{_loss(g['loss'])}。"
        f"塔边有{force}兵 {g['creeps']} 个、{force}英雄 {g['heroes']} 名。"
    )


def _resource(kind, value):
    name = "敌方兵" if kind == "creep" else "野怪"
    if value is None:
        return f"未见{name}"
    return f"{name}相距 {value['distance']}，周围可见对手 {value['threats']} 名"


def facts(v):
    p, a, r = v["actor"], v["ally"], v["recent"]
    gear = p["movement"]
    moves = [FAMILY[o["family"]] + " " + GATES[o["state"]] for o in gear["options"]]
    if gear["items_incomplete"]:
        moves.append("有栏位待核")
    if gear["recent_scroll"] is not None:
        moves.append(clock(gear["recent_scroll"]) + " 有传送类记录")
    travel = "，".join(moves) if moves else "未识别出可核的位移"
    return dict(
        hp=percent(p["hp"]),
        mana=percent(p["mana"]),
        friends=p["friends"],
        foes=p["foes"],
        ally=percent(a["hp"]) if a else "失联",
        actor=f"{_loss(p['loss'])}。{_control(p)}。{travel}。",
        partner=_knows(a),
        damage=(
            f"前四秒本人受到英雄伤害 {r['incoming']} 次，"
            f"打到英雄 {r['outgoing']} 次，受到塔伤 {r['tower_in']} 次。"
        ),
        enemies=[_enemy(z) for z in v["enemies"]],
        towers=[_tower(z) for z in v["towers"]],
        resources="。".join(_resource(k, p["nearest"][k]) for k in ("creep", "neutral")) + "。",
        fog=None
        if p["last_seen_age"] is None
        else f"有对手最后在此附近露面距今 {p['last_seen_age']} 秒，当前已不可见。",
    )
