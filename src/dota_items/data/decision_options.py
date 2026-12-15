"""Synthetic deliberation aids. These are questions to test, never research labels."""

from dataclasses import asdict
from math import dist

from dota_items.contracts.decision_case import DecisionPoint
from dota_items.contracts.decision_context import Situation

from .decision_conditions import candidates, skill_state

# Conditions are facts at this instant. A possible benefit or risk never sets a status.
_GUIDES = {
    "last_hit": (
        "留线补刀",
        "wave attack access exit",
        "补到眼前的兵",
        "停手时被消耗",
        "等攻击前摇与弹道",
        "暂缓转点",
        "兵先死或侧面来人时改看退路",
    ),
    "hold": (
        "控线",
        "wave position equilibrium exit",
        "让下波靠近己方",
        "敌人有时间合围",
        "观察本波交战到下波交汇",
        "少一次快速清线机会",
        "对手开始推线时重看兵量",
    ),
    "push": (
        "主动推线",
        "wave attack clearance exit",
        "为转点腾时间",
        "站位接近敌塔",
        "清线后还要留出撤离时间",
        "下波可能更远",
        "敌人消失或清线手段进入冷却时重算",
    ),
    "trade": (
        "换血",
        "enemy attack support exit",
        "压低对方补兵空间",
        "反手控制或小兵仇恨",
        "核对双方下一次出手",
        "可能错过残血兵",
        "对方支援露头时先重估人数",
    ),
    "cover": (
        "掩护队友",
        "ally support escape exit",
        "给队友撤离空间",
        "自己进入集火范围",
        "看队友离开前能否接上",
        "暴露自己位置",
        "队友已退远时重看必要性",
    ),
    "retreat": (
        "后撤",
        "position fallback escape exit",
        "拉开危险距离",
        "侧翼可能被封",
        "估算到撤退点的步行时间",
        "暂时让出兵线",
        "看到封路或追击者时重选方向",
    ),
    "enter": (
        "进入野区",
        "position camp route exit",
        "接近下一处资源",
        "到场时可能已空",
        "步行到营地范围的下界",
        "路上无法在线补刀",
        "库存过期或有人先到时先看替代点",
    ),
    "clear": (
        "清理营地",
        "camp route attack camp_clear exit",
        "获得中立单位资源",
        "被抢或消耗过大",
        "到场后另算清理时间",
        "可能误下一波",
        "竞速者出现或下波提前时重算",
    ),
    "return": (
        "返回兵线",
        "next_wave access exit",
        "接续兵线资源",
        "回程遇伏",
        "比较回程与下波到达时间",
        "放弃剩余野怪",
        "原路失去视野时重看接线点",
    ),
    "rotate": (
        "换路发育",
        "other_lane transport exit",
        "换到可接资源",
        "跨区途中受阻",
        "比较换区和兵线存续时间",
        "放弃本区刷新",
        "队友接走目标兵线时重新判断",
    ),
    "base": (
        "回泉补给",
        "position transport exit",
        "恢复状态和补给",
        "返程时窗口消失",
        "去程、恢复、回场都要计时",
        "离开当前区域",
        "有安全补给或原路受阻时重算",
    ),
    "assist": (
        "支援队友",
        "ally support transport escape",
        "改变局部人数",
        "抵达时战斗已结束",
        "估算抵达前队友能否坚持",
        "放弃当前发育",
        "队友后撤或落点被控时改判",
    ),
    "objective": (
        "争夺地图目标",
        "objective support transport exit",
        "争取目标控制",
        "位置暴露、被包夹",
        "比较赶路和目标窗口",
        "无法同时接线",
        "敌方人数或目标状态变化时重看",
    ),
}
OPTIONS = tuple(_GUIDES)


def guide():
    """Static vocabulary and reflection questions, shared with the browser."""
    return [
        dict(
            code=code,
            label=label,
            needs=needs.split(),
            benefit=gain,
            risk=risk,
            timing=timing,
            cost=cost,
            reconsider=reconsider,
        )
        for code, (label, needs, gain, risk, timing, cost, reconsider) in _GUIDES.items()
    ]


def options(point: DecisionPoint, situation: Situation):
    """Retain each prerequisite separately. No synthesized feasibility score."""
    situation.bind(point)
    actor = point.actor
    held = {c["name"]: c["status"] for route in candidates(point) for c in route["conditions"]}
    heroes = tuple(u.target.team for u in point.units if u.target.kind == "hero")
    status = {
        "position": "met" if actor.position else "unknown",
        "wave": held["lane_resource_present"],
        "attack": held["attack_ready"],
        "access": held["lane_accessible"],
        "clearance": held["lane_clearance_feasible"],
        "camp": held["camp_resource_present"],
        "route": held["jungle_route_reachable"],
        "camp_clear": held["camp_clearance_feasible"],
        "escape": skill_state(point) if situation.escape_slot is not None else "unknown",
        "ally": "met" if actor.player.observer_team in heroes else "unknown",
        "enemy": "met" if 5 - actor.player.observer_team in heroes else "unknown",
        "fallback": "met" if situation.retreat else "unknown",
        "next_wave": "met" if situation.next_wave_eta is not None else "unknown",
        "objective": "met" if situation.objective_eta is not None else "unknown",
        "exit": "unknown",
        "transport": "unknown",
        "equilibrium": "unknown",
        "other_lane": "unknown",
        "support": "unknown",
    }
    plan = []
    for item in guide():
        key = item["code"]
        # Lower bound assumes the stated current speed stays constant on foot.
        seconds = None
        if actor.position and situation.speed:
            if key == "retreat" and situation.retreat:
                seconds = dist(actor.position, situation.retreat) / situation.speed
            elif key in ("enter", "clear") and point.camp:
                seconds = (
                    max(0, dist(actor.position, point.camp.center) - point.camp.radius)
                    / situation.speed
                )
        plan.append(
            dict(
                **{k: v for k, v in item.items() if k != "needs"},
                needs=[dict(code=name, status=status[name]) for name in item["needs"]],
                walk_seconds=None if seconds is None else round(seconds, 1),
            )
        )
    return dict(situation=asdict(situation), options=plan)
