"""Compare a conditional new swing with the observed life of one serial-bound creep."""

import hashlib
import math
import re
from bisect import bisect_right
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from statistics import median

from dota_items.data.resource_identity import kv_scalar
from dota_items.data.source_io import parse_source_json, read_source_bytes

# Registered 7.42a game-file mirror. Only an explicitly present hero value is used.
HERO_KV = Path(__file__).resolve().parents[3] / "knowledge/game-files/snapshots/2026-12-01"
MANIFEST_SHA = "a1a14dd18403f7d58a46b1c0c425b19012dca0845a503be6b537571f107796c4"
HERO_REGISTRY = (
    Path(__file__).resolve().parents[3]
    / "knowledge/hero-capabilities/versions/7.42a/hero-registry.json"
)
HERO_REGISTRY_SHA = "97fc67cd1918d9520eee18dc1159893ce63fac42c80510792c061a1ab3540878"
ATTACK_ACTIVITIES = {1503, 1504}
ASSUMPTIONS = [
    "假设锚点立即下达普通攻击，沿用之前的攻速和转身表现，且没有控制、取消、闪避或新的攻击修正。",
    "等待上一击恢复时可能同时转身。给出的区间涵盖两者重叠和先后执行，并为录像采样留余量。",
    "计算朝准兵的方向。远程飞行使用当前中心距与参考弹速，模型假定放出前兵仍可攻击，之后目标移动可改变飞行时间。",
    "对照对象是录像中这只兵的存活、掉血和死亡；改操作可能改变其他单位的行动。",
]


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def _positive(value):
    return number(value) and value > 0


def _point(value):
    if value and number(value.get("x")) and number(value.get("y")):
        return {"x": value["x"], "y": value["y"]}
    return None


def _read(path, digest):
    payload = read_source_bytes(path)
    if hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError("Attack timing source fingerprint changed")
    return payload


@lru_cache(maxsize=1)
def _assets():
    manifest = parse_source_json(_read(HERO_KV / "manifest.json", MANIFEST_SHA))
    return {row["file"]: row["sha256"] for row in manifest["records"]}


@lru_cache(maxsize=150)
def _hero_reference(hero):
    relative = f"sources/scripts/npc/heroes/{hero}.txt"
    digest = _assets().get(relative)
    if not digest:
        return {}
    text = _read(HERO_KV / relative, digest).decode("utf-8-sig")
    result = {"source_sha256": digest}
    for key in ("AttackAnimationPoint", "ProjectileSpeed"):
        try:
            result[key] = float(kv_scalar(text, ("DOTAHeroes", hero, key)))
        except ValueError:
            # An omitted or ambiguous field cannot supply a hero-specific value.
            continue
    return result


def _row(kind, status, label, detail, lo=None, hi=None, *, origin=None, point=None, tick=None):
    return {
        "kind": kind,
        "status": status,
        "label": label,
        "detail": detail,
        "lo": lo,
        "hi": hi,
        "origin": _point(origin),
        "point": _point(point),
        "tick": tick,
    }


def _unknown(kind, label, detail):
    return _row(kind, "unknown", label, detail)


def _angle(a, b):
    return abs((a - b + 180) % 360 - 180)


def _yaw(actor):
    yaw = (actor or {}).get("yaw")
    if isinstance(yaw, (list, tuple)) and len(yaw) == 3:
        yaw = yaw[1]
    return yaw if number(yaw) else None


def _sample_width(past):
    gaps = [
        b["dt"] - a["dt"]
        for a, b in pairwise(past)
        if a.get("actor") and b.get("actor") and 0 < b["dt"] - a["dt"] <= 0.2
    ]
    return max(gaps[-15:], default=0)


def _turn(frames, a, target):
    yaw = _yaw(a)
    if yaw is None:
        return None, "当秒没有可核对的身体朝向。"
    angle = _angle(math.degrees(math.atan2(target["y"] - a["y"], target["x"] - a["x"])), yaw)
    prefix = f"当秒朝向 {yaw:.1f}°，转至目标中心的夹角 {angle:.1f}°。"
    if angle == 0:
        return 0.0, prefix
    speeds = []
    for old, new in pairwise(frames):
        delta = new["dt"] - old["dt"]
        u, v = _yaw(old["actor"]), _yaw(new["actor"])
        if u is None or v is None or not 0 < delta <= 0.2:
            continue
        arc = _angle(u, v)
        # Exclude tiny quantization steps and single-sample orientation snaps.
        if 5 <= arc <= 90:
            speeds.append(arc / delta)
    if len(speeds) < 3:
        return None, prefix + "此前有效的转向样本不足。"
    speed = median(sorted(speeds)[-3:])
    return angle / speed, prefix + f"按本人此前最快三段有效转动的中位速度 {speed:.0f}°/秒试算。"


def _is_attack_anim(e, identity):
    return (
        e["kind"] == "animation"
        and e.get("source_id") == identity
        and e.get("activity") in ATTACK_ACTIVITIES
        and _positive(e.get("castpoint"))
        and _positive(e.get("playbackrate"))
    )


def _timing_parts(anchor, native, past, here):
    actor, target = here["actor"], here["creep"]
    identity, tick = native["actor_id"], here["tick"]
    width = _sample_width(past)
    last = actor.get("last_attack_time")
    elapsed = here["raw_time"] - last if _positive(last) and number(here.get("raw_time")) else None
    if elapsed is not None and elapsed >= 0:
        previous = _row(
            "previous_attack",
            "observed",
            "本人上一次攻击释放时钟",
            "原生攻击时钟保留上次攻击的游戏时间；单凭时钟不能确定目标。",
            -elapsed,
            -elapsed,
        )
    else:
        elapsed = None
        previous = _unknown(
            "previous_attack", "上一次普通攻击时间未知", "缺少可与当前录像时钟对齐的原生攻击值。"
        )
    if elapsed is not None:
        position = next((f for f in reversed(past) if f["dt"] <= -elapsed), None)
        if position and -elapsed - position["dt"] <= width and _point(position["actor"]):
            previous.update(origin=_point(position["actor"]), position_tick=position["tick"])
            previous["detail"] += "地图取释放前相邻采样的本人位置。"
    events = [e for e in native["events"] if e["tick"] < tick]
    profile = _hero_reference(anchor["actor"])
    anim = None
    if elapsed is not None and width and _positive(profile.get("AttackAnimationPoint")):
        for event in reversed(events):
            if not _is_attack_anim(event, identity):
                continue
            cast, rate = event["castpoint"], event["playbackrate"]
            if (
                abs(event["dt"] + cast + elapsed) <= width * 2
                and abs(cast * rate - profile["AttackAnimationPoint"]) <= 0.02
            ):
                anim = event
                break
    actor_pos, victim_pos = _point(actor), _point(target)
    if _positive(actor.get("bat")) and anim:
        period = actor["bat"] / anim["playbackrate"]
        ready_at = max(0.0, anim["dt"] + period)
        cast = anim["castpoint"]
        ready = _row(
            "ready",
            "conditional",
            "等待下一击可以起手",
            f"上次配对抬手 {anim['dt']:+.3f} 秒，原生间隔 {actor['bat']:.3f} 秒"
            f"÷该次倍率 {anim['playbackrate']:.3f}，条件周期 {period:.3f} 秒。",
            0,
            ready_at,
            origin=actor_pos,
        )
        windup = _row(
            "windup",
            "conditional",
            "按上次实测抬手时长试算",
            f"本人上次普通攻击动画标出的出手点为 {cast:.3f} 秒，已核对原生攻击时钟及英雄动作点。",
        )
    else:
        ready_at = cast = None
        ready = _unknown(
            "ready",
            "剩余攻击间隔未知",
            "缺少能与本人上次攻击时钟、英雄动作点配对的攻击动画或基础攻击间隔。",
        )
        windup = _unknown(
            "windup", "本次抬手时长未知", "没有把面板的基础动作点直接当作当秒实际时长。"
        )
    turn_s, turn_text = _turn(past, actor, target)
    turn = (
        _unknown("turn", "转身用时未知", turn_text)
        if turn_s is None
        else _row(
            "turn",
            "conditional",
            "转向这只兵的时间参考",
            turn_text,
            0.0,
            turn_s,
            origin=actor_pos,
            point=victim_pos,
        )
    )
    turn.update(facing_deg=_yaw(actor), origin=actor_pos, point=victim_pos)
    turn["duration_s"] = turn_s
    windup["duration_s"] = cast
    ready["duration_s"] = ready_at
    cap = actor.get("attack_cap")
    if cap == 1:
        flight_s = 0.0
        flight = _row(
            "projectile",
            "observed",
            "近战攻击没有飞行段",
            "当秒原生攻击种类为近战。这是普通攻击的飞行用时，不代表总用时为零。",
        )
    elif cap == 2:
        shots = [
            e
            for e in events
            if e["kind"] == "projectile"
            and e.get("source_id") == identity
            and e.get("is_attack") is True
            and _positive(e.get("speed"))
        ]
        speed = shots[-1]["speed"] if shots else profile.get("ProjectileSpeed")
        basis = "本人最近一次可核的普通攻击弹速" if shots else "该英雄存档的基础弹速"
        flight_s = (
            math.hypot(target["x"] - actor["x"], target["y"] - actor["y"]) / speed
            if _positive(speed)
            else None
        )
        flight = (
            _row(
                "projectile",
                "conditional",
                "远程普通攻击飞行参考",
                f"按{basis} {speed:g} 单位/秒与当前距离，静止目标约需 {flight_s:.3f} 秒。",
                origin=actor_pos,
                point=victim_pos,
            )
            if flight_s is not None
            else _unknown("projectile", "弹道时间未知", "没有可核对的参考弹速。")
        )
    else:
        flight_s = None
        flight = _unknown("projectile", "攻击种类未知", "当秒近战或远程形态未核实。")
    flight["duration_s"] = flight_s
    arrival = _unknown(
        "arrival", "假设此刻出刀的到达时间未知", "转身、恢复、抬手、弹道或采样精度仍有缺口。"
    )
    if all(number(v) for v in (cast, ready_at, turn_s, flight_s)) and width:
        # A turn may overlap recovery. The previous swing START, not its release,
        # is the period origin. Do not charge the previous wind-up twice.
        start_lo = max(0.0, max(ready_at, turn_s) - width)
        start_hi = ready_at + turn_s + width
        release_lo = start_lo + cast
        release_hi = start_hi + cast + width
        windup.update(lo=start_lo, hi=release_hi, origin=actor_pos, point=victim_pos)
        if cap == 2:
            flight.update(lo=release_lo, hi=release_hi + flight_s)
        arrival = _row(
            "arrival",
            "conditional",
            "假设此刻下达新攻击的到达区间",
            f"条件到达约 +{release_lo + flight_s:.3f}–{release_hi + flight_s:.3f} 秒。"
            f"采样步长约 {width:.3f} 秒。",
            release_lo + flight_s,
            release_hi + flight_s,
            origin=actor_pos,
            point=victim_pos,
        )
    return {
        "previous_attack": previous,
        "ready": ready,
        "turn": turn,
        "windup": windup,
        "flight": flight,
        "arrival": arrival,
    }


def _ongoing(native, here):
    previous = [e for e in native["events"] if e["tick"] < here["tick"]]
    identity = native["actor_id"]
    anim = None
    for e in previous:
        if e.get("source_id") != identity:
            continue
        if _is_attack_anim(e, identity):
            anim = e
        elif e["kind"] == "animation_end":
            anim = None
    pending = bool(anim and anim["dt"] + anim["castpoint"] > 0)
    state = here["actor"].get("unit_state")
    # Previous registered replay studies found disarm/stun/hex signals here.
    # Treat those signals conservatively; their 6999 cause/duration is unverified.
    state_signal = type(state) is int and bool(state & ((1 << 1) | (1 << 5) | (1 << 6)))
    if state_signal:
        return "控制状态位已出现，当前能否开始新普通攻击及何时解除尚未核实。"
    if pending:
        return "锚点前本人已起手，上一动画的出手点尚未到达。换令会继续还是取消这次动作未知。"
    return None


def _reach(future, hero, radius, release):
    """Retrospective sampled path support for a stationary attacker (no counterfactual tracking)."""
    relevant = [f for f in future if f["dt"] <= release]
    after = next((f for f in future if f["dt"] >= release), None)
    if after and after is not relevant[-1]:
        relevant.append(after)
    if not after or any(not _point(f["creep"]) for f in relevant):
        return None
    distances = [
        math.hypot(f["creep"]["x"] - hero["x"], f["creep"]["y"] - hero["y"]) for f in relevant
    ]
    return max(distances) <= radius


def _alive(creep):
    return bool(creep and creep.get("life") == 0 and _positive(creep.get("hp")))


def _dead(creep):
    return bool(creep and (creep.get("life") in (1, 2) or creep.get("hp") == 0))


def _life(future):
    last_live = None
    for f in future:
        creep = f["creep"]
        if _dead(creep):
            if last_live is None:
                raise ValueError("Dead target without an observed living anchor")
            return _row(
                "death",
                "observed",
                "这只兵的死亡区间",
                f"前一端该实体还有 {last_live['creep']['hp']} 血，后一端首次见到零血或死亡状态。"
                "两端之间无法细排。",
                last_live["dt"],
                f["dt"],
                point=creep,
                tick=f["tick"],
            )
        if _alive(creep):
            last_live = f
    if last_live is None:
        raise ValueError("Missing live creep at the decision")
    return _row(
        "death",
        "unknown",
        "未见同一实体的死亡端点",
        "录像只核实到这次存活；离开观测、被移除和前十分钟截止均不能替代死亡。",
        last_live["dt"],
        None,
        point=last_live["creep"],
        tick=last_live["tick"],
    )


def _health_rows(frames):
    rows = []
    for prev, curr in pairwise(frames):
        old, new = prev["creep"], curr["creep"]
        if not (_alive(old) and new and number(new.get("hp")) and new["hp"] < old["hp"]):
            continue
        rows.append(
            _row(
                "hp",
                "observed",
                f"目标掉血 {old['hp']} → {new['hp']}",
                "两次采样之间的净掉血可核实，一次变化可能包括多个单位的伤害。",
                prev["dt"],
                curr["dt"],
                point=new,
                tick=curr["tick"],
            )
        )
    return rows


@lru_cache(maxsize=1)
def _hero_names():
    registry = parse_source_json(_read(HERO_REGISTRY, HERO_REGISTRY_SHA))
    return {hero["npc_name"]: hero["name_zh"] for hero in registry["heroes"]}


def _source_label(e, actor_id, observer):
    if not e.get("source_id"):
        return "来源未知单位"
    if e["source_id"] == actor_id:
        return "本人"
    team = e.get("source_team")
    side = ("己方" if team == observer else "敌方") if team in (2, 3) else ""
    source = e.get("source_class") or ""
    name = e.get("source_name") or ""
    if "Tower" in source:
        tower = re.fullmatch(r"npc_dota_(?:goodguys|badguys)_tower([1-4])_(top|mid|bot)", name)
        if tower:
            lane = {"top": "上路", "mid": "中路", "bot": "下路"}[tower[2]]
            return side + lane + "一二三四"[int(tower[1]) - 1] + "塔"
        return side + "防御塔"
    if "Creep" in source:
        unit = {"melee": "近战兵", "ranged": "远程兵", "flagbearer": "旗帜兵", "siege": "攻城车"}
        return side + unit.get(name.rsplit("_", 1)[-1], "小兵")
    if "Hero" in source:
        return side + _hero_names().get(name, "英雄")
    return side + "其他单位"


def _event_row(e, native, frame):
    """Wire messages are post-sample observations at their tick, not damage interpolation."""
    ident, target = native["actor_id"], native["target"]
    kind = e["kind"]
    exact = e.get("target_id") == target
    own = e.get("source_id") == ident
    who = _source_label(e, ident, native["team"])
    pos = (e.get("target_xy") or frame["creep"]) if exact else None
    origin = e.get("source_xy") or (frame["actor"] if own else None)
    if kind == "order" and exact and e.get("order_type") == 4:
        key, label, detail = (
            "command",
            f"{who}下令攻击这只兵",
            "录像的攻击目标索引当时对应同一实体。下令后仍可能被取消。",
        )
    elif _is_attack_anim(e, ident):
        key, label, detail = (
            "windup",
            "本人开始攻击动画",
            f"动画出手点 {e['castpoint']:.3f} 秒，播放倍率 {e['playbackrate']:.3f}。"
            "动画消息没有目标。",
        )
    elif kind in ("entity_hurt", "entity_killed", "last_hit") and exact:
        key = "damage" if kind == "entity_hurt" else "kill"
        label = {
            "entity_hurt": "目标受击事件",
            "entity_killed": "目标被击杀事件",
            "last_hit": "目标最后一击事件",
        }[kind]
        detail = f"消息绑定该兵，来源为{who}（实体 {e.get('source_id') or '未知'}）。"
    elif kind == "projectile" and exact:
        noun = "普攻弹道" if e.get("is_attack") is True else "追踪弹道"
        key, label, detail = (
            "projectile",
            f"{who}的{noun}指向这只兵",
            f"源实体 {e.get('source_id') or '未知'}，目标实体 {target}，"
            f"弹速 {e.get('speed') or '未知'}。发射与命中分别核对。",
        )
    elif kind == "projectile_end" and exact:
        key, label, detail = (
            "projectile",
            "追踪弹道终止",
            f"与发射时的弹道编号 {e.get('handle')} 配对；销毁原因和是否造成伤害未知。",
        )
    elif kind == "projectile_dodge" and exact:
        key, label, detail = (
            "projectile",
            "目标出现躲避弹道消息",
            "不能由消息单独确定本次躲掉的是哪一发。",
        )
    elif kind == "overhead" and exact and e.get("alert_type") in (0, 1, 17, 18):
        attributed = e.get("source_player_hero_id")
        if e["alert_type"] == 18:
            key = (
                "own_damage"
                if e.get("source_player_is_actor")
                else ("other_attack" if attributed else "damage")
            )
            label = (
                "本人控制者"
                if key == "own_damage"
                else "其他控制者"
                if key == "other_attack"
                else "来源未知"
            ) + "对该兵的出伤提示"
        elif e["alert_type"] == 17:
            key, label = "damage", "该兵位置出现入伤提示"
        elif e["alert_type"] == 0:
            key, label = (
                "gold",
                ("本人" if e.get("player_is_actor") else "其他或未知玩家") + "获得该兵金币提示",
            )
        else:
            key, label = "deny", "该兵出现反补提示"
        detail = f"数值 {e.get('value')}，消息目标绑定实体 {target}。"
        if e["alert_type"] in (17, 18):
            detail += "提示可以定位受击兵，控制者关联不能单独区分英雄普攻、技能或受控单位。"
    else:
        return None
    return _row(
        key, "observed", label, detail, e["dt"], e["dt"], origin=origin, point=pos, tick=e["tick"]
    )


def _actual(native, frames):
    ticks = [f["tick"] for f in frames]
    rows = []
    orders = {}
    for e in native["events"]:
        i = bisect_right(ticks, e["tick"]) - 1
        if i < 0:
            continue
        row = _event_row(e, native, frames[i])
        if row is None:
            continue
        if row["kind"] == "command":
            identity = (e.get("source_id"), e.get("target_id"))
            prior = orders.get(identity)
            if prior and e["dt"] - prior["hi"] <= 0.25:
                prior.update(
                    hi=e["dt"],
                    detail="同一单位多次下达同目标攻击指令，区间列出首尾，期间仍可能改令。",
                )
                continue
            orders[identity] = row
        rows.append(row)
    return rows


def _check(anchor, native):
    if any(native[k] != anchor[k] for k in ("case_id", "match", "team", "actor", "t", "target")):
        raise ValueError("Timing evidence belongs to a different target or observer")
    frames = native["frames"]
    ticks = [f["tick"] for f in frames]
    if (
        not frames
        or ticks != sorted(set(ticks))
        or any(
            not number(f["dt"]) or (i and f["dt"] < frames[i - 1]["dt"])
            for i, f in enumerate(frames)
        )
    ):
        raise ValueError("Invalid native sample sequence")
    index = bisect_right(ticks, native["anchor_tick"]) - 1
    if index < 0 or ticks[index] != native["anchor_tick"] or frames[index]["dt"] != 0:
        raise ValueError("Missing registered decision tick")
    here = frames[index]
    for raw, expected in (
        (here["actor"], anchor["snapshot"]["actor"]),
        (here["creep"], anchor["creep"]),
    ):
        if (
            not _alive(raw)
            or not _point(raw)
            or any(raw[k] != expected[k] for k in ("x", "y", "hp"))
        ):
            raise ValueError("Different actor or creep at native timing anchor")
    if (
        anchor["creep"]["id"] != native["target"]
        or anchor["creep"]["hp_band"] not in ("within_low", "within_roll")
        or anchor["creep"]["status"] != "in_range"
    ):
        raise ValueError("Unregistered last-hit candidate")
    return index


def analyze(anchor, native):
    """Build the pre-anchor timing reference first, then compare it to the actual target."""
    i = _check(anchor, native)
    frames = native["frames"]
    here = frames[i]
    parts = _timing_parts(anchor, native, frames[: i + 1], here)
    ongoing = _ongoing(native, here)
    if ongoing:
        parts["arrival"] = _unknown("arrival", "假设新起一刀的到达时间未知", ongoing)
    parts["death"] = _life(frames[i:])
    arr, death = parts["arrival"], parts["death"]
    verdict = "unknown"
    headline = "现有证据不足以排定假设到达和死亡的先后"
    held_in_range = None
    release = parts["windup"]["hi"]
    if release is not None:
        held_in_range = _reach(frames[i:], here["actor"], anchor["creep"]["range"], release)
    if arr["hi"] is None:
        detail = arr["detail"]
    elif arr["hi"] < death["lo"] and held_in_range is not True:
        detail = "时间参照早于最后一次存活，但录像中的兵离开原地参考射程，或射程观测不完整。"
    elif arr["hi"] < death["lo"]:
        verdict = "conditional_before"
        headline = "按所列条件，这一刀有时间在兵死前到达"
        detail = f"假设到达最晚约 +{arr['hi']:.3f} 秒；这只兵到 +{death['lo']:.3f} 秒仍确实活着。"
    elif death["hi"] is not None and arr["lo"] > death["hi"]:
        verdict = "conditional_late"
        headline = "按所列条件，这一刀赶不上录像中的死亡"
        detail = f"假设到达最早约 +{arr['lo']:.3f} 秒；到 +{death['hi']:.3f} 秒已核实这只兵死亡。"
    else:
        detail = "可行到达与死亡时间的分辨率重叠，或只见到了存活下界。"
    hp = _health_rows(frames)
    actual = _actual(native, frames)
    for a, b in pairwise(frames):
        older = (a["actor"] or {}).get("lh")
        newer = (b["actor"] or {}).get("lh")
        if number(older) and number(newer) and newer > older:
            actual.append(
                _row(
                    "last_hits",
                    "observed",
                    f"本人正补 {older} → {newer}",
                    "累计计数记录，不单独绑定此兵。",
                    a["dt"],
                    b["dt"],
                    origin=b["actor"],
                    tick=b["tick"],
                )
            )
    same_name = sum(e["kind"] == "combat" for e in native["events"])
    uncertain = _unknown(
        "other_attack",
        "其他单位的每一击能否指认",
        f"有 {same_name} 条同名兵种伤害或死亡日志。缺少实体编号时，受击者和施伤者配对未知。"
        "能绑定的提示和追踪弹道在时序中逐条列出。",
    )
    mark = _row(
        "anchor",
        "observed",
        "当秒判断点",
        f"目标 {here['creep']['hp']} 血，距兵 {anchor['creep']['distance']:.1f} 单位，"
        f"参考射程 {anchor['creep']['range']:g}。",
        0,
        0,
        origin=here["actor"],
        point=here["creep"],
        tick=here["tick"],
    )
    mark["facing_deg"] = _yaw(here["actor"])
    old_shots = sum(
        e["kind"] == "projectile"
        and e.get("source_id") == native["actor_id"]
        and e.get("target_id") == native["target"]
        and e.get("is_attack") is True
        and e["tick"] < here["tick"]
        for e in native["events"]
    )
    if old_shots:
        mark["detail"] += f"此前已观察到本人向它发射 {old_shots} 发普攻弹道；新一刀另计。"
    if ongoing:
        mark["detail"] += ongoing
    timeline = [mark, *parts.values(), *hp, *actual, uncertain]
    timeline.sort(key=lambda row: (row["lo"] is None, row["lo"] or 0))
    return {
        **{k: anchor[k] for k in ("case_id", "match", "team", "actor", "t", "target")},
        "verdict": verdict,
        "headline": headline,
        "detail": detail,
        "components": parts,
        "assumptions": list(ASSUMPTIONS),
        "timeline": timeline,
        "anchor_tick": here["tick"],
        "held_in_range_until_release": held_in_range,
        "ongoing_attack_or_control": ongoing,
        "evidence_counts": {
            "hp_drops": len(hp),
            "earlier_own_projectiles_to_target": old_shots,
            "same_name_logs": same_name,
            "other_damage_alerts": sum(r["kind"] == "other_attack" for r in actual),
            "own_damage_alerts": sum(r["kind"] == "own_damage" for r in actual),
            "observed_death": int(death["hi"] is not None),
        },
    }
