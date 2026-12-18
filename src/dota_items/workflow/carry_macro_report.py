"""Standalone, script-free reading view. Render named count fields only."""

from base64 import b64encode
from hashlib import sha256
from html import escape
from pathlib import Path

from dota_items.data.source_io import read_source_bytes
from dota_items.storage import inside

ROOT = Path(__file__).absolute().parents[3]

ROUTES = {
    "stay_lane": "贴近兵线",
    "move_to_jungle": "朝营地走",
    "unknown_route": "走向未明",
}


def _n(value):
    if type(value) is not int or value < 0:
        raise ValueError("Expected an anonymous count")
    return f"{value:,}"


def _range(bounds):
    return f"{_n(bounds['min'])}–{_n(bounds['max'])}"


def _table(title, columns, rows):
    headers = "".join(f'<th scope="col">{escape(c)}</th>' for c in columns)
    body = ""
    for name, *values in rows:
        cells = "".join(
            f'<td data-col="{escape(col)}">{_n(value)}</td>'
            for col, value in zip(columns[1:], values, strict=True)
        )
        body += f'<tr><th scope="row">{escape(name)}</th>{cells}</tr>\n'
    style = "wide" if len(columns) > 3 else "compact"
    return (
        f'<table class="{style}"><caption>{escape(title)}</caption>'
        f"<thead><tr>{headers}</tr></thead><tbody>{body}</tbody></table>"
    )


def _switch(key, label, choices):
    buttons, panels = [], []
    for i, (name, content) in enumerate(choices):
        uid = f"{key}-{i}"
        checked = " checked" if not i else ""
        buttons.append(
            f'<input type="radio" name="{key}" id="{uid}"{checked}>'
            f'<label for="{uid}">{escape(name)}</label>'
        )
        panels.append(f'<div class="pane">{content}</div>')
    return (
        f'<fieldset class="options"><legend>{label}</legend>'
        + "".join(buttons + panels)
        + "</fieldset>"
    )


def _path(*items):
    content = "".join(f"<li><b>{_n(v)}</b><small>{label}</small></li>" for v, label in items)
    return f'<ol class="path">{content}</ol>'


def _bar(*items):
    total = sum(value for value, label in items)
    if not total:
        return ""
    labels = blocks = ""
    x = 0
    for (value, label), color in zip(items, ("#057962", "#ecae54", "#7c7399"), strict=True):
        labels += f"<span>{label} {_n(value)}</span>"
        blocks += f'<rect x="{x}" width="{value}" height="1" fill="{color}"/>'
        x += value
    return (
        f'<figure><svg aria-hidden="true" viewBox="0 0 {total} 1" preserveAspectRatio="none">'
        f'{blocks}</svg><figcaption class="key">{labels}</figcaption></figure>'
    )


def _article(label, title, content):
    return f'<article><h3>{title}</h3><p class="caption">{label}</p>{content}</article>'


def _section(anchor, tag, title, intro, body):
    return f"""
<section id="{anchor}" aria-labelledby="{anchor}-title">
  <div class="heading"><span class="tag">{tag}</span><h2 id="{anchor}-title">{title}</h2></div>
  <p class="muted">{intro}</p>{body}
</section>"""


def _opportunities(report, when):
    rows = report["groups"]
    total = rows["all"]["total"]["cases"]
    complete = rows["all"][when]["cases"]
    recognized = rows["known_route"][when]["cases"]
    overlap = report["matches_by_observed_route"][when]
    coverage = _table(
        "同一批起点，分别检查移动和后果",
        ["六秒走法", "起点", "后果可查", "后果欠缺", "可查场数"],
        [
            (
                label,
                rows[k]["total"]["cases"],
                rows[k][when]["cases"],
                rows[k]["total"]["cases"] - rows[k][when]["cases"],
                rows[k][when]["matches"],
            )
            for k, label in ROUTES.items()
        ],
    )
    path = _path(
        (total, "一号位代理起点"),
        (complete, "两类收入和生死可查"),
        (recognized, "还可识别实际走法"),
    )
    chart = _bar(
        (recognized, "两者齐全"),
        (complete - recognized, "有后果，走向未明"),
        (total - complete, "后果欠缺"),
    )
    unknown = [
        _n(rows[k][when]["cases"])
        for k in ("ambiguous_geometry", "jump_before_commitment", "interrupted_before_commitment")
    ]
    return f"""
{path}{chart}{coverage}
<p class="caption">可查场数按行去重。同一场可能先贴线，后来转野，也可能是两边的不同玩家。
其中 {_n(overlap["both"])} 场同时见到两种走法和对应后果。</p>
<div class="rule"><b>先看哪些片段</b>后果可查、走向未明的 {_n(complete - recognized)} 个起点中，
{unknown[0]} 个移动轨迹不够明确，{unknown[1]} 个发生跳移，{unknown[2]} 个观察中断。
可优先回看第一组后续接了哪一处资源。</div>"""


def _position_one(public):
    routes = public["position_one_from_900"]
    switch = _switch(
        "horizon",
        "哪些时段要能核对后果",
        [
            (name, _opportunities(routes, key))
            for key, name in (("both_complete", "两段都查"), ("20", "20 秒"), ("30", "30 秒"))
        ],
    )
    all_rows = routes["groups"]["all"]
    positions = _n(routes["match_seconds"])
    cases = _n(all_rows["total"]["cases"])
    return _section(
        "position-one",
        "开发组 · 15:00 起",
        "接线之后，哪些选择能回到录像核实？",
        f"{_n(public['matches'])} 场 · 7.42a · 统计包含 25 分钟以后的决策。"
        "切换观察时长，查看同一起点的实际走法、兵线和野怪收入及生死记录。",
        f"""<div class="card">{switch}
<details><summary>一号位是怎样判断的</summary>
<p>按 1–10 分钟的位置判断优势路。只有两名稳定候选且 15 分钟正补差至少 25 时，
才用正补更多的玩家代表一号位。角色是代理判断，不能提前到第 10 分钟使用。</p>
<p>共 {positions} 个场次时刻、{cases} 个玩家起点。
只有 20 秒可查的有 {_n(all_rows["only_20"])} 个，只有 30 秒可查的有
{_n(all_rows["only_30"])} 个，两段都不全的有 {_n(all_rows["neither"])} 个。
沿用原研究的后果可用口径，未要求每一段的累计增量都与事件合计相等。</p>
</details></div>""",
    )


def _income(public):
    paid = public["neutral_income_30"]

    def rate(row):
        if not row["observed"]:
            return "无可核对的起点"
        return f"{row['positive'] / row['observed']:.1%}"

    def view(band):
        rows = paid[band]
        lane, move = rows["stay_lane"], rows["move_to_jungle"]
        table = _table(
            "只看野怪金币的累计增量",
            ["开头六秒", "可核对", "有收入", "零收入", "缺少终点"],
            [
                (ROUTES[key], row["observed"], row["positive"], row["zero"], row["missing"])
                for key, row in (("move_to_jungle", move), ("stay_lane", lane))
            ],
        )
        return f"""
{table}<p>朝营地走的起点中，<b class="em">{_n(move["zero"])} 个</b>没有野怪收入。
反过来看，{_n(move["positive"] + lane["positive"])} 个有野怪收入的起点里，
开头六秒仍贴线的有 <b class="em">{_n(lane["positive"])} 个</b>。</p>
<p class="caption">按各自可核对的起点计算，有野怪收入的比例分别为朝营地走 {rate(move)}、
贴线 {rate(lane)}。缺少终点的留在最后一列。两组当时的局面不同，不能用比例差估计改道收益。</p>"""

    switch = _switch(
        "distance",
        "当时距最近营地",
        [(label, view(key)) for key, label in (("all", "全部"), ("near", "较近"), ("far", "较远"))],
    )
    both = paid["matches_with_positive_income"]["both"]
    return _section(
        "receipts",
        "开发组 · 固定看 30 秒",
        "朝营地走，后来收到野怪金币了吗？",
        "两个窗口从同一个起点开始。用前六秒识别走向，用前 30 秒核对野怪金币。",
        f"""<div class="card">{switch}
<p class="rule"><b>同场回看</b>原 {_n(public["matches"])} 场里，
有 {_n(both)} 场在不同起点分别见到贴线和朝营地走，两种走法后都出现过野怪收入。
先贴线仍可能随后去刷野，朝营地走也可能改道。
不能用金币推断本人在哪个营地动手，或比较没走的路线。</p></div>""",
    )


def _context(public):
    distance, vision = public["camp_distance"], public["visibility"]
    bands = _table(
        "从兵线到最近营地",
        ["距离", "起点", "认出走法", "朝营地走", "两种都见的场数"],
        [
            (
                label,
                row["cases"],
                row["known_route"]["cases"],
                row["move_to_jungle"]["cases"],
                row["matches_by_observed_route"]["both"],
            )
            for label, row in (("较近", distance["near"]), ("较远", distance["far"]))
        ],
    )
    camp = _article(
        "按原研究各折的距离阈值分组，尚未筛选后果完整性。",
        "营地在附近，里面有野吗？",
        f"""{bands}<p class="caption">同一场在近、远两组内都出现两种走法的有
{_range(distance["matches_with_both_routes_in_each_band"])} 场。汇总表能给出范围，
无法确认具体是哪几场。</p>
<p>先核对当时能看见什么，再看走过去以后有没有收入。距离只说明地图位置。</p>""",
    )
    fog = _article(
        "当前没有敌方位置，可能包括敌人死亡或位置资料不全。",
        "看不见敌人，能继续接线吗？",
        f"""<p><b class="em">{_n(vision["no_current_enemy_position"])} 个起点</b>没有当前敌方位置。
其中还能核对两段后果的有 {_range(vision["no_position_and_both_outcomes"])} 个。</p>
<p>另按可见位判断，五名敌人全部隐藏的有 {_n(vision["all_five_hidden"])} 个起点。
其中 {_n(vision["all_hidden_near_standing_enemy_t1"])} 个还能在本人或兵线附近
800 范围内确认有敌方一塔。</p>
<p class="rule"><b>回看条件</b>检查最后露头、队友接应和撤离路线。视野空白不能证明安全。</p>""",
    )
    return _section(
        "context",
        "开发组 · 15:00 起",
        "决定前，先查地图和视野",
        "分组沿用同一批一号位代理决策。两张汇总没有逐例对应关系。",
        f'<div class="twin">{camp}{fog}</div>',
    )


def _coverage(public):
    early = public["all_slots_600_to_899"]
    camp = early["camp"]

    def panel(h):
        row = early["windows"][h]
        return (
            _bar(
                (row["located"], "可连续定位"),
                (row["gap"], "有观察缺口"),
                (row["tail"], "越过边界"),
            )
            + f"""<p>要求同一实体连续 {_n(int(h) + 1)} 个采样点可定位。
扣除单秒位移超过 700 的片段后，有 <b>{_range(row["without_jump"])}</b> 个起点仍可用。
原表只给出跳移总数，无法精确定位每次跳移。</p>"""
        )

    switch = _switch("span", "连续跟踪多长时间", [(f"{h} 秒", panel(h)) for h in ("6", "20", "30")])
    path = _path(
        (camp["entries"], "进入营地范围"),
        (camp["first_contact"], "六秒内接近可见野怪"),
        (camp["contact_damage_receipt"], "还能核到伤害和实收"),
    )
    return _section(
        "early",
        "开发组 · 10:00–14:59",
        "能连续跟住同一名玩家吗？",
        f"{_n(early['slots'])} 个场次槽位，覆盖双方所有位置。每秒都可作为起点，相邻窗口会重叠。",
        f"""<div class="card">{switch}
<details><summary>另看进入营地后的六秒</summary>
{path}<p>首次接近按 650 范围内的可见野怪计。入营时已接近的有 {_n(camp["at_entry"])} 次，
稍后才接近的有 {_n(camp["later"])} 次。后者仍按原六秒截止。
同类伤害与收款可以并存，具体击杀哪只野怪仍不确定。</p></details></div>""",
    )


def _observed(lane, horizon):
    outcomes = lane["outcomes"]
    later = lane["after_six"]

    def detail(action):
        key = f"{action}_{horizon}"
        return outcomes.get(key, {}), later.get(key, {})

    def line(action):
        key = "unknown" if action == "unknown_route" else action
        outcome, follow = detail(key)
        return (
            ROUTES[action],
            lane["actions"].get(key, 0),
            outcome.get("complete", 0),
            follow.get("contact_then_paid_creep", 0),
            follow.get("contact_then_paid_neutral", 0),
            follow.get("outgoing_hero_damage", 0),
            outcome.get("confirmed_deaths", 0),
        )

    row, follow = detail("move_to_jungle")
    _, unclear = detail("unknown")
    total_paid = row.get("confirmed_mixed", 0) + row.get("confirmed_neutral", 0)
    path = _path(
        (row.get("complete", 0), "朝营地走且后果可查"),
        (follow.get("seen_near_neutral", 0), "随后靠近可见野怪"),
        (follow.get("contact_then_paid_neutral", 0), "接近后六秒内收到野怪金币"),
    )
    outcomes_table = _table(
        "从第 6 秒起继续看，哪些事在途中发生了",
        ["走向", "起点", "后果可查", "接兵后收款", "接野后收款", "对英雄造成伤害", "死亡"],
        [line(k) for k in ROUTES],
    )
    return f"""
<h3>朝营地走，{horizon} 秒内能接上野怪收入吗？</h3>
{path}
<p>只看整段实收，有 <b class="em">{_n(total_paid)} 次</b> 收到过野怪金币。
为核实移动过程，另从第 6 秒起查本人是否进入可见野怪 650 范围，再看是否收款。
有 {_n(follow.get("path_cut", 0))} 次途中失去连续定位或发生跳移，保留中断前已确认的部分。</p>
{outcomes_table}
<p class="caption">后果可查要求两类收入均对账，生命状态与死亡记录也一致。接兵、接野与交战可以重合。
接兵、接野和交战只算第 6 秒起仍能跟到的部分。死亡按整个窗口计。
判定接近后收款不能证明击杀了特定单位。</p>
<p class="rule"><b>走向不明还能看什么</b>后果可查的 {_n(unclear.get("checked", 0))} 个起点里，
有 {_n(unclear.get("any_activity", 0))} 个能核到接触资源后收款或对英雄造成伤害，
两者都有也只计一次。另有 {_n(unclear.get("none_before_cut", 0))} 个到中断时仍缺证，
{_n(unclear.get("none_continuous", 0))} 个跟完也未见这两类记录。保留原来的未知走向。</p>"""


def _lane(local):
    lane = local["lane_contact"]
    context, reasons = lane["at_contact"], lane["reasons"]
    switch = _switch(
        "follow",
        "从接线起向后核对",
        [(h + " 秒", _observed(lane, h)) for h in ("30", "20")],
    )
    return _section(
        "lane",
        "单场 · 10:00–24:59",
        "接线之后去了哪，收到了什么？",
        f"按本人和本方看得见的兵线距离，选出 {_n(context['contacts'])} 个接线起点。"
        f"其中 {_n(context['no_enemy_seen'])} 个看不到存活敌方英雄位置。每人相邻起点至少隔 30 秒。",
        f"""<div class="card">{switch}
<details><summary>为什么有些片段没有判断去向</summary>
<p>先看本人在己方兵线前端附近，且附近能看到存活敌兵。前六秒沿用贴线和向营地移动的几何条件。
有 {_n(reasons.get("ambiguous_geometry", 0))} 次走向含糊，
{_n(reasons.get("jump_before_commitment", 0))} 次在确认方向前跳移，
{_n(reasons.get("interrupted_before_commitment", 0))} 次中断，
{_n(reasons.get("truncated", 0))} 次超过观察边界。</p>
<p>当时选点不使用后续收入。接近资源后有收款是首次试跑后追加的检查，方向判断保持原样。</p>
</details></div>""",
    )


def _farm(local):
    farm = local["farming"]
    legs, pairs, triples = farm["legs"], farm["pairs"], farm["triples"]
    money = farm["reconciliation"]
    table = _table(
        "只串同一槽位的相邻两段",
        ["上段 → 下段", "兵线", "野怪"],
        [
            (label, pairs.get(k + "_to_creep", 0), pairs.get(k + "_to_neutral", 0))
            for k, label in (("creep", "兵线"), ("neutral", "野怪"))
        ],
    )
    valid = legs.get("creep", 0) + legs.get("neutral", 0)
    linked = sum(pairs.values()) - pairs.get("unlinked", 0)
    audit = _article(
        "固定半分钟一段。两类金币都用累计增量和接收事件对账。",
        "先核对两笔账",
        f"""<p><b class="em">{_n(money.get("balanced", 0))} 段</b>通过对账，
其中 {_n(money.get("paid_none", 0))} 段两类都没有正收入，
{_n(money.get("paid_mixed", 0))} 段两类都有。</p>
<p>另有 {_n(money.get("amount_differs", 0))} 段金额不一致，
{_n(legs.get("truncated", 0))} 段需要 25:00 的终点。
缺口保留，不算零收入。</p>
<details><summary>为什么只连接 {_n(valid)} 段</summary>
<p>通过对账后，按顺序排除定位不全 {_n(legs.get("not_located", 0))} 段、
跳移 {_n(legs.get("jump", 0))} 段、双类收入 {_n(legs.get("mixed", 0))} 段、
无收入 {_n(legs.get("none", 0))} 段和未见对应接触 {_n(legs.get("no_contact", 0))} 段。
收款前六秒内需见到同类目标，且不能跨段找证据。</p></details>""",
    )
    links = _article(
        "只连接位置连续、有对应可见接触、且只有一类正收入的段。",
        "收线后再刷野，能接回下一波吗？",
        f"""{table}<p class="caption">{_n(sum(pairs.values()))} 对相邻段中，
{_n(linked)} 对可以这样连接。不能把缺一段的记录跳过去连接。</p>
<p>再往后看一段。连续三段依次核到兵线、野怪、兵线收入的有
<b class="em">{_n(triples.get("creep_neutral_creep", 0))} 组</b>。
这能确认收入次序，实际回到哪条线还要另查。</p>""",
    )
    return _section(
        "farm",
        "单场 · 连续发育",
        "收线、刷野和返线能串起来吗？",
        "按固定时间段检查收入次序，和上面的接线起点分开计数。",
        f'<div class="twin">{audit}{links}</div>',
    )


def _support(local):
    support = local["support"]
    joint = support["together"]
    rows, counts, paid = support["candidates"], support["responses"], support["farming"]
    hits = counts.get("near_then_damage", 0)
    path = _path(
        (rows.get("outside", 0), "起初在范围外"),
        (counts.get("near_only", 0) + hits, "随后 20 秒进入原地点附近"),
        (hits, "靠近后对原攻击者造成可见伤害"),
    )
    before = sum(paid.get("before_" + k, 0) for k in ("creep", "neutral", "mixed"))
    came = paid.get("paid_before_near_only", 0) + paid.get("paid_before_near_then_damage", 0)
    signals = rows.get("signals", 0)
    return _section(
        "support",
        "单场 · 队友遇袭",
        "队友遇袭，我当时在做什么？",
        f"{_n(signals)} 次可见受击信号，对应 {_n(signals * 4)} 个队友观察。"
        f"{_n(rows.get('already_near', 0))} 个已在 1,200 范围内，"
        f"{_n(rows.get('unlocated', 0))} 个无法定位。以下只追踪其余人。",
        f"""<div class="card">{path}
<p>先回看前 20 秒。有 <b class="em">{_n(before)} 个</b>观察能确认此前刚有发育收入，
其中 {_n(came)} 个后来靠近，{_n(paid.get("paid_before_near_then_damage", 0))} 个还核到了交战。
有 {_n(paid.get("paid_both_near_then_damage", 0))} 个既核到交战，前后两个窗口也都有发育收入。</p>
<p>遇袭信号出现时，有 {_n(joint.get("resource_at_signal", 0))} 个观察能在本人附近看到敌兵或野怪。
其中 {_n(joint.get("from_resource_near", 0))} 个接近原地点，
{_n(joint.get("from_resource_then_damage", 0))} 个随后还击中了原攻击者。</p>
<details open><summary>赶到时，受击队友还在附近吗？</summary>
<p>首次进入范围时，{_n(joint.get("ally_present", 0))} 个观察能确认队友还在，
{_n(joint.get("ally_elsewhere", 0))} 个能确认队友已在别处，
{_n(joint.get("ally_interrupted", 0))} 个无法连续跟踪队友。</p>
<p>只跟到两人有一人离开范围或 20 秒截止，
{_n(joint.get("ally_hit_again", 0))} 个观察中队友又受到原对手伤害，
{_n(joint.get("actor_hit_enemy", 0))} 个观察中本人对原对手造成伤害。
两种记录都有的共 <b>{_n(joint.get("both_damage_records", 0))} 个</b>。</p></details>
<p class="rule"><b>如何判断值不值得去</b>要再看队友能撑多久、传送是否可用、落点是否安全，
以及留下能收什么。仅凭距离和一次后果，无法判断哪种选择更好。</p>
<details><summary>未靠近、记录中断和传送怎样区分</summary>
<p>每队相隔至少 30 秒再取一次信号。在伤害包后的第一个采样点固定受击队友的位置。
{_n(counts.get("not_seen_near", 0))} 个完整观察未见靠近，
{_n(counts.get("interrupted", 0))} 个到场前中断，{_n(counts.get("truncated", 0))} 个超过观察边界。
靠近前或靠近时有 {_n(rows.get("jump_before_or_at_entry", 0))} 个出现大位移，方式未知。
没有伤害记录也可能发生过治疗、控制或掩护。</p></details></div>""",
    )


def render(public, local=None):
    css = read_source_bytes(inside(ROOT, "learning/assets/carry-macro.css")).decode()
    if "</style" in css.lower():
        raise ValueError("Unsafe end of stylesheet")
    style_hash = b64encode(sha256(css.encode()).digest()).decode()
    intro = "原 140 场开发组 · 公开计数复核。用接线时的可见条件和事后证据判断哪些问题值得回看。"
    links = []
    chapters = []
    if local is not None:
        intro = (
            "一场公开测试录像 · 900 个游戏秒 · 十个槽位。缺少开局分路史，角色未知。"
            "下方另列原 140 场的一号位代理决策。"
        )
        links.extend([("lane", "接线去向"), ("farm", "连续发育"), ("support", "队友遇袭")])
        chapters.extend([_lane(local), _farm(local), _support(local)])
    links.extend(
        [
            ("position-one", "一号位决策"),
            ("receipts", "野怪收入"),
            ("context", "地图与视野"),
            ("early", "前期定位"),
        ]
    )
    chapters.extend([_position_one(public), _income(public), _context(public), _coverage(public)])
    nav = "".join(f'<a href="#{key}">{title}</a>' for key, title in links)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none';
 form-action 'none'; img-src data:; style-src 'sha256-{style_hash}'">
<link rel="icon" href="data:,">
<title>一号位发育路线与支援 · 真实录像复盘</title>
<style>{css}</style>
</head>
<body>
<header><div class="frame">
<div class="brand"><svg aria-hidden="true" width="32" height="32" viewBox="0 0 32 32">
<path d="M5 26L16 6L27 26M5 26H27" fill="none" stroke="currentColor" stroke-width="2"/>
<g fill="currentColor"><circle cx="5" cy="26" r="4"/><circle cx="16" cy="6" r="4"/></g>
<circle cx="27" cy="26" r="4" fill="#ffd184"/></svg>
DOTA 2 <span>真实录像复盘</span></div>
<h1>一号位发育路线与支援</h1><p>{intro}</p>
<nav aria-label="跳到复盘问题">{nav}</nav>
</div></header>
<main class="frame">{"".join(chapters)}</main>
<footer class="frame">匿名汇总 · 各节分母单独计算。移动方向、实际收入和支援意图要分开判断。
没有训练或读取封存集。此页离线可用，不发送任何数据。</footer>
</body>
</html>
"""
