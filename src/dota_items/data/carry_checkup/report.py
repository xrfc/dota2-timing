"""Self-contained Chinese HTML report renderer for Position 1 checkups."""

from __future__ import annotations

import html
from typing import Any

_CSS = """
body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", sans-serif;
  background: #0f1419; color: #e6edf3; margin: 0; padding: 24px; line-height: 1.55;
}
.wrap { max-width: 980px; margin: 0 auto; }
.card {
  background: #161d26; border: 1px solid #263241; border-radius: 10px;
  padding: 18px 20px; margin-bottom: 16px;
}
h1, h2, h3 { margin: 0 0 10px; font-weight: 600; }
.badge {
  display: inline-block; padding: 2px 8px; border-radius: 999px;
  font-size: 12px; font-weight: 600; margin-right: 6px;
}
.win { background: #143d28; color: #56d364; }
.loss { background: #491d22; color: #ff7b72; }
.sev-high { background: #491d22; color: #ff7b72; }
.sev-medium { background: #4a3513; color: #e3b341; }
.sev-low { background: #1d354d; color: #79c0ff; }
.sev-info { background: #263241; color: #c9d1d9; }
.grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 10px; margin-top: 10px;
}
.kpi { background: #0f1419; border: 1px solid #263241; border-radius: 8px; padding: 10px 12px; }
.kpi .label { font-size: 12px; color: #8b949e; }
.kpi .val { font-size: 20px; font-weight: 700; margin-top: 2px; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { padding: 8px 10px; border-bottom: 1px solid #263241; text-align: left; }
th { color: #8b949e; font-weight: 600; }
.muted { color: #8b949e; font-size: 13px; }
.finding { border-left: 3px solid #30363d; padding: 8px 12px; margin: 10px 0; background: #111820; }
.finding.high { border-left-color: #f85149; }
.finding.medium { border-left-color: #d29922; }
.finding.low { border-left-color: #58a6ff; }
.slice {
  border: 1px solid #263241; border-left: 3px solid #58a6ff;
  border-radius: 8px; padding: 12px 14px; margin: 10px 0; background: #111820;
}
.slice-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 8px; margin-top: 8px; font-size: 13px;
}
.slice-col {
  background: #0f1419; border: 1px solid #263241; border-radius: 6px; padding: 8px 10px;
}
.slice-col .label { font-size: 11px; color: #8b949e; margin-bottom: 4px; font-weight: 600; }
"""


def _esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _render_replay_section(replay: dict[str, Any]) -> str:
    status = replay.get("status", "not_provided")
    if status == "not_provided":
        return (
            '<div class="card"><h2>录像时间线证据（阶段 C 桥接）</h2>'
            '<p class="muted">未提供离线录像，当前仅基于公开结算统计；'
            "10 分钟补刀、精确出装秒数与阵亡前视野保持未知。</p></div>"
        )
    if status == "decoder_incompatible":
        return (
            '<div class="card"><h2>录像时间线证据（解码器版本不兼容）</h2>'
            f'<p class="muted">检测到录像构建版本 <code>{_esc(replay.get("game_build"))}</code> '
            f"在当前锁定解析器 <code>{_esc(replay.get('parser_version'))}</code> 下于 "
            f"tick <code>{_esc(replay.get('truncated_at_tick'))}</code> 提前截断"
            f"（<code>{_esc(replay.get('error'))}</code>）。按证据边界不伪造局部数值，"
            "时间线保持未知。</p></div>"
        )
    if status != "ok":
        return (
            '<div class="card"><h2>录像时间线证据</h2>'
            f'<p class="muted">状态：{_esc(status)}（{_esc(replay.get("error", ""))}）</p></div>'
        )
    m10 = replay.get("minute_10") or {}
    milestones = replay.get("milestones") or []
    purchases = replay.get("key_purchases") or []
    deaths = replay.get("death_windows") or []
    mid = replay.get("midgame_death_summary") or {}
    parser_mode = "独立解析环境" if replay.get("parser_mode") == "subprocess" else "主环境进程内"

    milestone_html = ""
    if milestones:
        m_rows = "".join(
            f"<tr><td>{m.get('minute')} 分钟</td>"
            f"<td>{_esc(m.get('lh') if m.get('lh') is not None else '未知')}</td>"
            f"<td>{_esc(m.get('net_worth') if m.get('net_worth') is not None else '未知')}</td>"
            f"<td>{_esc(m.get('tower_damage') if m.get('tower_damage') is not None else '未知')}"
            "</td></tr>"
            for m in milestones
        )
        milestone_html = (
            '<h3 style="margin-top:14px">关键节点进度（补刀 / 净值 / 累计塔伤）</h3>'
            "<table><thead><tr><th>节点</th><th>补刀</th><th>净值</th><th>累计塔伤</th></tr></thead>"
            f"<tbody>{m_rows}</tbody></table>"
        )

    mid_html = ""
    if mid:
        mid_html = (
            '<div class="grid" style="margin-bottom:12px">'
            f'<div class="kpi"><div class="label">15–35m 阵亡次数</div>'
            f'<div class="val">{_esc(mid.get("total_deaths", 0))}</div></div>'
            f'<div class="kpi"><div class="label">敌方半区阵亡</div>'
            f'<div class="val">{_esc(mid.get("enemy_side_deaths", 0))}</div></div>'
            f'<div class="kpi"><div class="label">敌方≥4消失深线死</div>'
            f'<div class="val">{_esc(mid.get("fog_deep_deaths", 0))}</div></div>'
            f'<div class="kpi"><div class="label">15–35m 无 BKB 死</div>'
            f'<div class="val">{_esc(mid.get("no_bkb_deaths", 0))}</div></div>'
            f'<div class="kpi"><div class="label">疑似未开 BKB 死</div>'
            f'<div class="val">{_esc(mid.get("unused_bkb_deaths", 0))}</div></div>'
            "</div>"
        )

    purch_rows = (
        "".join(
            f"<tr><td>{_esc(p.get('time_str'))}</td><td>{_esc(p.get('item_key'))}</td></tr>"
            for p in purchases
        )
        or '<tr><td colspan="2" class="muted">无关键成品购买记录</td></tr>'
    )

    def _vis_text(d: dict[str, Any]) -> str:
        vis = d.get("enemies_visible_5s_before")
        miss = d.get("enemies_missing_5s_before")
        dead_est = d.get("enemies_dead_5s_before")
        miss_alive = d.get("enemies_missing_alive_5s_before")
        if vis is None or miss is None:
            return "未知"
        if dead_est is not None and miss_alive is not None:
            return f"可见 {vis} / 存活消失 {miss_alive} / 读秒 {dead_est}"
        return f"可见 {vis} / 消失 {miss}"

    def _attacker_text(d: dict[str, Any]) -> str:
        atk = str(d.get("attacker") or "unknown").removeprefix("npc_dota_hero_")
        ac = d.get("assist_count")
        if isinstance(ac, int) and ac > 0:
            return f"{atk} (+{ac}助攻)"
        return atk

    death_rows = (
        "".join(
            f"<tr><td>{_esc(d.get('time_str'))}</td>"
            f"<td>{_esc(d.get('phase'))}</td>"
            f"<td>{_esc(d.get('zone_label', '位置未知'))}</td>"
            f"<td>{_esc(_vis_text(d))}</td>"
            f"<td>{_esc(d.get('bkb_label', '未知'))}</td>"
            f"<td>{_esc(_attacker_text(d))}</td>"
            f"<td>{_esc('；'.join(d.get('high_cost_risk_tags') or []) or '—')}</td></tr>"
            for d in deaths
        )
        or '<tr><td colspan="7" class="muted">无记录阵亡窗口</td></tr>'
    )
    m10_lh = m10.get("lh") if m10.get("lh") is not None else "未知"
    m10_nw = m10.get("net_worth") if m10.get("net_worth") is not None else "未知"
    return (
        '<div class="card"><h2>录像时间线证据（已离线解析）</h2>'
        f'<p class="muted">构建版本 {_esc(replay.get("game_build"))} · 解析器 '
        f"{_esc(replay.get('parser_version'))}（{_esc(parser_mode)}）· "
        f"10 分钟补刀 {_esc(m10_lh)} · 10 分钟净值 {_esc(m10_nw)}</p>"
        f"{mid_html}"
        f"{milestone_html}"
        '<h3 style="margin-top:14px">关键装备完成时刻</h3>'
        f"<table><thead><tr><th>时刻</th><th>装备</th></tr></thead><tbody>{purch_rows}</tbody></table>"
        '<h3 style="margin-top:14px">逐次阵亡上下文（事前视野 / 半区 / BKB 状态）</h3>'
        "<table><thead><tr>"
        "<th>时刻</th><th>阶段</th><th>半区</th><th>死前5s敌情</th>"
        "<th>BKB 状态</th><th>击杀来源</th><th>15–35m 风险标记</th>"
        "</tr></thead>"
        f"<tbody>{death_rows}</tbody></table></div>"
    )


def _render_decision_slices(slices: list[dict[str, Any]], replay_status: str) -> str:
    if not slices:
        if replay_status == "ok":
            note = "本局未触发高确定性 Top 3–5 关键失误切片（宁缺毋滥，不强凑误报）。"
        else:
            note = "未提供兼容离线录像，无法生成逐时刻回看切片；当前仅展示公开结算宏观体检卡。"
        return (
            '<div class="card"><h2>Top 3–5 关键决策回看切片（F1 减负四栏卡）</h2>'
            f'<p class="muted">{_esc(note)}</p></div>'
        )
    cards = []
    for idx, sl in enumerate(slices, 1):
        sig_html = "<br>".join(_esc(s) for s in (sl.get("known_signals") or []))
        bound_html = "；".join(_esc(b) for b in (sl.get("boundaries") or []))
        cards.append(
            '<div class="slice">'
            f'<div><span class="badge sev-high">#{idx}</span>'
            f"<strong>{_esc(sl.get('category_label'))}</strong> "
            f'<span class="muted">（{_esc(sl.get("moment_and_location"))}）</span></div>'
            '<div class="slice-grid">'
            f'<div class="slice-col"><div class="label">1. 时刻与地图位置</div>'
            f"{_esc(sl.get('moment_and_location'))}</div>"
            f'<div class="slice-col"><div class="label">2. 当时可知关键信号</div>'
            f"{sig_html or '未知'}</div>"
            f'<div class="slice-col"><div class="label">3. 实际高代价后果</div>'
            f"{_esc(sl.get('consequence'))}</div>"
            f'<div class="slice-col"><div class="label">4. 可执行替代动作与边界</div>'
            f"<div>{_esc(sl.get('action'))}</div>"
            f"<div class='muted' style='margin-top:4px'>{bound_html}</div></div>"
            "</div></div>"
        )
    return (
        '<div class="card">'
        f"<h2>Top {len(slices)} 关键决策回看切片（F1 减负四栏卡）</h2>"
        '<p class="muted">仅保留「时刻位置 → 当时可知信号 → 实际代价 → 替代动作与未知边界」；'
        "事后结果仅用于选例定位，未选路线后果不可观测。</p>"
        f"{''.join(cards)}</div>"
    )


def render_checkup_html(report: dict[str, Any]) -> str:
    """Render a single-match Position 1 checkup into a standalone HTML page."""
    hero = report["hero"]
    metrics = report["metrics"]
    items = report["items"]
    ctx = report["match_context"]
    res_cls = "win" if report["result"] == "win" else "loss"
    res_txt = "胜" if report["result"] == "win" else "负"

    findings_html = ""
    if report["findings"]:
        for item in report["findings"]:
            sev = item["severity"]
            findings_html += (
                f'<div class="finding {_esc(sev)}">'
                f'<span class="badge sev-{_esc(sev)}">{_esc(sev.upper())}</span>'
                f"<strong>{_esc(item['title'])}</strong>"
                f"<div class='muted' style='margin-top:4px'>依据：{_esc(item['evidence'])}</div>"
                f"<div style='margin-top:4px'>建议：{_esc(item['action'])}</div>"
                "</div>"
            )
    else:
        findings_html = '<p class="muted">未触发高代价硬伤规则（仍可结合录像检查局部细节）。</p>'

    inv_text = ", ".join(items["inventory"]) if items["inventory"] else "无"
    threats_text = ", ".join(items["enemy_threats"]) if items["enemy_threats"] else "无已登记强控"
    limits_html = "".join(f"<li>{_esc(line)}</li>" for line in report.get("limitations", []))

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>一号位赛后体检 · {_esc(hero["name_cn"])}</title>
  <style>{_CSS}</style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h1>
        <span class="badge {res_cls}">{res_txt}</span>
        {_esc(hero["name_cn"])}（{_esc(hero["archetype_label"])}）
      </h1>
      <div class="muted">
        时长 {_esc(report["duration_min"])} 分钟 · 阵营 {_esc(report["side"])} ·
        {_esc(ctx["label"])} · BKB：{"有" if items["has_bkb"] else "无"} ·
        魔晶：{"有" if items["has_shard"] else "无"}
      </div>
      <div class="grid">
        <div class="kpi"><div class="label">K / D / A</div>
          <div class="val">{metrics["kills"]} / {metrics["deaths"]} / {metrics["assists"]}</div>
        </div>
        <div class="kpi"><div class="label">补刀/分（同英雄分位）</div>
          <div class="val">{metrics["lh_per_min"]} ({metrics["lh_benchmark_pct"]}%)</div>
        </div>
        <div class="kpi"><div class="label">GPM（同英雄分位）</div>
          <div class="val">{metrics["gpm"]} ({metrics["gpm_benchmark_pct"]}%)</div>
        </div>
        <div class="kpi"><div class="label">建筑伤害（塔伤）</div>
          <div class="val">{metrics["tower_damage"]}</div>
        </div>
        <div class="kpi"><div class="label">参战率 / 伤害占比</div>
          <div class="val">{metrics["kp_pct"]}% / {metrics["hd_share_pct"]}%</div>
        </div>
      </div>
      <p class="muted" style="margin-top:12px">
        终局装备：{_esc(inv_text)}<br>
        敌方高威胁先手/爆发：{_esc(threats_text)}
      </p>
    </div>

    <div class="card">
      <h2>30 秒赛后体检结论（按代价排序）</h2>
      {findings_html}
    </div>

    {
        _render_decision_slices(
            report.get("decision_slices") or [],
            str((report.get("replay_evidence") or {}).get("status", "not_provided")),
        )
    }

    {_render_replay_section(report.get("replay_evidence") or {})}

    <div class="card">
      <h2>证据与口径说明</h2>
      <ul class="muted">{limits_html}</ul>
    </div>
  </div>
</body>
</html>
"""


def render_batch_html(summary: dict[str, Any]) -> str:
    """Render a multi-match batch Position 1 checkup summary page."""
    avg_w = summary["averages"]["win"]
    avg_l = summary["averages"]["loss"]
    bkb = summary["bkb_split"]

    rows_html = ""
    for r in summary["matches"]:
        res_cls = "win" if r["result"] == "win" else "loss"
        res_txt = "胜" if r["result"] == "win" else "负"
        top_titles = "；".join(f["title"] for f in r["findings"][:2]) or "无高代价硬伤"
        rows_html += (
            "<tr>"
            f'<td><span class="badge {res_cls}">{res_txt}</span></td>'
            f"<td>{_esc(r['hero']['name_cn'])}</td>"
            f"<td>{_esc(r['duration_min'])}m</td>"
            f"<td>{r['metrics']['kills']}/{r['metrics']['deaths']}/{r['metrics']['assists']}</td>"
            f"<td>{r['metrics']['lh_per_min']}</td>"
            f"<td>{r['metrics']['gpm']}</td>"
            f"<td>{r['metrics']['tower_damage']}</td>"
            f"<td>{'有' if r['items']['has_bkb'] else '无'}</td>"
            f"<td>{_esc(top_titles)}</td>"
            "</tr>"
        )

    flag_rows = "".join(
        f"<tr><td><code>{_esc(k)}</code></td><td>{v}</td></tr>"
        for k, v in summary["flag_counts"].items()
    )

    record_label = f"{summary['wins']}胜 {summary['losses']}负 ({summary['win_rate_pct']}%)"
    wb = bkb["with_bkb"]
    nb = bkb["without_bkb"]
    bkb_label = f"{wb['wins']}W-{wb['losses']}L / {nb['wins']}W-{nb['losses']}L"

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>一号位批量赛后体检（{summary["total_matches"]} 场）</title>
  <style>{_CSS}</style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h1>一号位批量赛后体检（{summary["total_matches"]} 场）</h1>
      <div class="grid">
        <div class="kpi"><div class="label">总战绩</div>
          <div class="val">{record_label}</div>
        </div>
        <div class="kpi"><div class="label">胜/负 补刀/分</div>
          <div class="val">{avg_w["lh_per_min"]} / {avg_l["lh_per_min"]}</div>
        </div>
        <div class="kpi"><div class="label">胜/负 GPM</div>
          <div class="val">{avg_w["gpm"]} / {avg_l["gpm"]}</div>
        </div>
        <div class="kpi"><div class="label">胜/负 塔伤均值</div>
          <div class="val">{avg_w["tower_damage"]} / {avg_l["tower_damage"]}</div>
        </div>
        <div class="kpi"><div class="label">有 BKB / 无 BKB 战绩</div>
          <div class="val">{bkb_label}</div>
        </div>
      </div>
    </div>

    <div class="card">
      <h2>高频触发项统计</h2>
      <table><thead><tr><th>规则码</th><th>场次</th></tr></thead><tbody>{flag_rows}</tbody></table>
    </div>

    <div class="card">
      <h2>逐场明细</h2>
      <table>
        <thead>
          <tr><th>胜负</th><th>英雄</th><th>时长</th><th>KDA</th><th>补刀/分</th><th>GPM</th><th>塔伤</th><th>BKB</th><th>首要体检项</th></tr>
        </thead>
        <tbody>{rows_html}</tbody>
      </table>
    </div>
  </div>
</body>
</html>
"""
