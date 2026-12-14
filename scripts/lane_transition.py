"""Publish an offline engineering review of one player's route across minutes 10–15."""

import argparse
import gzip
import hashlib
import json
import tempfile
from collections import Counter
from html import escape
from pathlib import Path

from dota_items.data.atomic_directory import publish_directory
from dota_items.data.lane_transition import build_review
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.storage import file_hash

KINDS = {"lane": "线兵", "neutral": "中立生物"}
PHASES = (("进入第十分钟", 570, 599), ("十至十五分钟", 600, 899), ("十五分钟以后", 900, 930))


def clock(second):
    minutes, seconds = divmod(second, 60)
    return f"{minutes:02d}:{seconds:02d}"


def checked_build(summary, review):
    parser = summary["parser"]
    base = summary["quality"]["base"]
    build = parser["game_build"]
    if (
        summary["match_id"] != review["match_id"]
        or parser["match_id"] != review["match_id"]
        or base["normalized_duration"] != review["duration"]
        or type(build) is not int
        or build <= 0
        or base["observed_build"] != build
        or parser["truncated_at_tick"] is not None
        or parser["parse_error"] is not None
        or summary["quality"]["status"] != "passed"
    ):
        raise ValueError("Parser receipt disagrees with match, build, duration or quality")
    return build


def phase_summary(review):
    rows = []
    for label, start, end in PHASES:
        samples = [s for s in review["samples"] if start <= s["second"] <= end]
        hits = Counter(h["kind"] for h in review["hits"] if start <= h["second"] <= end)
        rows.append(
            {
                "label": label,
                "start": start,
                "end": end,
                "sample_seconds": len(samples),
                "lane_damage_events": hits["lane"],
                "neutral_damage_events": hits["neutral"],
            }
        )
    return rows


def trajectory_figure(samples):
    """Project original X and Y with one scale and mark the four phase endpoints."""
    xs, ys = zip(*(row["position"] for row in samples), strict=True)
    scale = min(570 / max(1, max(xs) - min(xs)), 230 / max(1, max(ys) - min(ys)))
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    points = {
        row["second"]: (320 + (x - cx) * scale, 148 - (y - cy) * scale)
        for row, x, y in zip(samples, xs, ys, strict=True)
    }
    colors = ("#17613e", "#1f65a4", "#a3461c")
    lines = []
    for (_, start, end), color in zip(PHASES, colors, strict=True):
        segment = (point for t, point in points.items() if start - 1 <= t <= end)
        coords = " ".join(f"{x:.2f},{y:.2f}" for x, y in segment)
        lines.append(f'<polyline points="{coords}" stroke="{color}" fill="none"/>')
    for index, second in enumerate((570, 600, 900, 930), 1):
        x, y = points[second]
        lines.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="6" fill="white" stroke="#22322d"/>'
            f'<text x="{x + 7:.2f}" y="{y - 6:.2f}" stroke="white" stroke-width="3" '
            f'paint-order="stroke" font-weight="bold">{index}</text>'
        )
    return (
        '<figure><svg viewBox="0 0 640 300" role="img" aria-label="同一名玩家逐秒坐标轨迹">'
        + "".join(lines)
        + "</svg><figcaption>局部录像坐标，横纵等比，上方为 Y 增大方向。"
        "① 09:30　② 10:00　③ 15:00　④ 15:30。"
        '<span style="color:#17613e">绿色为十分钟前</span>，'
        '<span style="color:#1f65a4">蓝色为十至十五分钟</span>，'
        '<span style="color:#a3461c">棕色为十五分钟后</span>。'
        "连线连接相邻秒的采样点。</figcaption></figure>"
    )


def render(review, phases, build):
    def cells(values):
        return "<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in values) + "</tr>"

    phase_rows = "".join(
        cells(
            (
                f"{clock(p['start'])}–{clock(p['end'])}",
                f"{p['sample_seconds']} 秒",
                p["lane_damage_events"],
                p["neutral_damage_events"],
            )
        )
        for p in phases
    )
    milestones = [
        s
        for s in review["samples"]
        if s["second"] % 60 == 0 or s["second"] in (review["start"], review["end"])
    ]
    trajectory = "".join(
        cells((clock(s["second"]), *s["position"], s["last_hits"])) for s in milestones
    )
    sightings = []
    states = {"visible": "可见", "hidden": "已隐入视野", "unknown": "未知"}
    for checkpoint in review["perspectives"]:
        for enemy in checkpoint["enemies"]:
            seen = enemy["last_seen"]
            last_position = (
                f"{clock(seen['time'])} · ({seen['x']}, {seen['y']})"
                if seen is not None
                else "无已核实位置"
            )
            sightings.append(
                cells(
                    (
                        clock(checkpoint["second"]),
                        f"槽位 {enemy['player_slot']} · 英雄 {enemy['hero_id']}",
                        states.get(enemy["visibility"], "未知"),
                        last_position,
                        f"{seen['age_seconds']} 秒" if seen is not None else "—",
                    )
                )
            )
    changes = []
    for change in review["transitions"]:
        previous, current = change["previous"], change["current"]
        changes.append(
            cells(
                (
                    f"{clock(previous['second'])} · {KINDS[previous['kind']]}",
                    f"{clock(current['second'])} · {KINDS[current['kind']]}",
                    f"{previous['target']} → {current['target']}",
                    f"{previous['source_ref']} → {current['source_ref']}",
                )
            )
        )
    build_label = f"解析收据标记的 build {build}" if build is not None else "未提供 build 收据"
    match_id, slot = review["match_id"], review["player_slot"]
    hero = escape(review["hero_name"])
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>十至十五分钟复盘 · {match_id}</title>
<style>
body{{max-width:62rem;margin:2rem auto;padding:0 1rem;color:#182a28;background:#fbfcfa;
font:1rem/1.6 system-ui,sans-serif}}h1,h2{{line-height:1.25}}h2{{margin:2rem 0 .4rem}}
figure{{margin:1rem 0}} svg{{width:100%;max-height:26rem;background:#f3f6f3;stroke-width:2}}
table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}
td,th{{padding:.5rem;text-align:left;border-bottom:1px solid #cad9d2}}
th{{background:#e8f2ec}}details{{margin:1rem 0}}summary{{cursor:pointer;font-weight:bold}}
div{{overflow-x:auto}}a{{color:#125d4e}}
</style>
<main><h1>十至十五分钟的兵线与中立生物接触</h1>
<p>比赛 {match_id} · 玩家槽位 {slot} · {hero} · {build_label}</p>
<p>这份赛后工程记录连接同一名玩家在 09:30–15:30 的位置、累计补刀和本人造成伤害的目标。
记录限于具有己方可见标记的相应伤害事件。位置采用录像坐标。</p>
<h2>三段时间的实际记录</h2>
<table><thead><tr><th>比赛时间</th><th>位置与经济采样</th><th>线兵伤害条数</th>
<th>中立生物伤害条数</th></tr></thead><tbody>{phase_rows}</tbody></table>
<p>伤害条数按日志逐条计数。一只兵可能出现多次。伤害归属或可见性缺证时，
无法由这些记录断定清营、离线时刻或另一条路线的收益。</p>
<h2>本人位置轨迹</h2>{trajectory_figure(review["samples"])}
<h2>逐分钟坐标</h2>
<table><thead><tr><th>比赛时间</th><th>X</th><th>Y</th><th>累计补刀</th></tr>
</thead><tbody>{trajectory}</tbody></table>
<details><summary>检查己方视野记录（{len(review["perspectives"])} 个时点）</summary>
<p>取检查时点之前已结束的整秒。坐标取最后一次能在己方视野核实的位置，
并列出距检查时点的秒数。一塔状态、营地库存及撤退路径通行性在本页均未知。</p>
<div><table><thead><tr><th>检查时点</th><th>敌方英雄</th><th>视野状态</th>
<th>最后可见时间和位置</th><th>距检查时点</th></tr></thead><tbody>{"".join(sightings)}</tbody>
</table></div></details>
<details><summary>按时间查看相邻记录的目标类型变化（{len(changes)} 处）</summary>
<div><table><thead><tr><th>前一记录</th><th>后一记录</th><th>游戏内目标名</th><th>录像引用</th>
</tr></thead><tbody>{"".join(changes)}</tbody></table></div></details>
<p><a href="review.json">逐秒数据与伤害引用</a> · <a href="receipt.json">输入摘要与覆盖记录</a></p>
</main></html>"""


def publish(normalized, slot, output, summary_path=None):
    if output.exists():
        raise FileExistsError(output)
    normalized_hash = file_hash(normalized)
    with gzip.open(normalized, "rb") as stream:
        match = parse_source_json(stream.read())
    review = build_review(match, slot)
    if file_hash(normalized) != normalized_hash:
        raise ValueError("Normalized input changed during review")
    sources = {"normalized_gzip_sha256": normalized_hash}
    build = None
    if summary_path is not None:
        payload = read_source_bytes(summary_path)
        build = checked_build(parse_source_json(payload), review)
        sources["separate_parser_summary_sha256"] = hashlib.sha256(payload).hexdigest()
    phases = phase_summary(review)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        staging = Path(temporary) / "review"
        staging.mkdir()
        (staging / "index.html").write_text(render(review, phases, build), encoding="utf-8")
        (staging / "review.json").write_text(
            json.dumps(review, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
        )
        receipt = {
            "schema": "lane-transition-engineering/1",
            "match_id": review["match_id"],
            "player_slot": slot,
            "parser_summary_build": build,
            "sources": sources,
            "coverage": phases,
            "files": {f: file_hash(staging / f) for f in ("index.html", "review.json")},
        }
        (staging / "receipt.json").write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        publish_directory(staging, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--normalized", type=Path, required=True, help="normalized.json.gz")
    parser.add_argument("--player-slot", type=int, required=True)
    parser.add_argument("--parser-summary", type=Path, help="separate smoke-test summary.json")
    parser.add_argument("--output", type=Path, required=True, help="new local output directory")
    args = parser.parse_args()
    publish(args.normalized, args.player_slot, args.output, args.parser_summary)
    print(args.output / "index.html")


if __name__ == "__main__":
    main()
