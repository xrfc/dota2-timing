"""Opening safe-lane waves: freeze team-visible claims, then follow a distinct pair of cohorts."""

import hashlib
import json
import math
from collections import Counter

LANES = {2: "bot", 3: "top"}
# These side-lane staging areas come from live build-6999 opening entities.
# Membership additionally requires a matching native handle at the launch time
# and displacement out of that staging area; first sight at the front is insufficient.
ORIGINS = {
    (2, "bot"): (-3648, -6112),
    (3, "bot"): (6272, 3648),
    (2, "top"): (-6608, -4064),
    (3, "top"): (3168, 5792),
}
ANCHORS = range(40, 551, 30)
SHIFT = 425
CONTACT = 480
ACCESS = 650
HORIZON = 49
MOVE = {"push": "向敌方推进", "hold": "原地附近", "retreat": "向己方回收"}
ACCESS_YES, ACCESS_NO = "接到兵线", "未接到兵线"
LABELS = {
    "hold": "交汇保持",
    "push": "交汇推远",
    "retreat": "交汇回收",
    "pull": "兵野交战实证",
    "pull_candidate": "疑似拉野",
    "unknown": "交汇未知",
}


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["y"] - b["y"])


def _position(p):
    return {"x": p["x"], "y": p["y"]}


def _mid(a, b):
    return {"x": round((a["x"] + b["x"]) / 2, 2), "y": round((a["y"] + b["y"]) / 2, 2)}


def _progress(p, team):
    return (p["x"] + p["y"]) / math.sqrt(2) * (1 if team == 2 else -1)


def _direction(delta):
    return "push" if delta > SHIFT else "retreat" if delta < -SHIFT else "hold"


def _in_lane(p, team):
    return (p["x"] - p["y"]) * (1 if team == 2 else -1) > 3000


def _find(units, key):
    return next((u for u in units if u["id"] == key), None)


def _actor(history, team):
    presence = Counter()
    for f in history:
        presence.update(h["id"] for h in f["heroes"] if h["team"] == team and _in_lane(h, team))
    frame = history[-1]
    allies = [
        h
        for h in frame["heroes"]
        if h["team"] == team and presence[h["id"]] >= 8 and type(h.get("lh")) is int
    ]
    allies.sort(key=lambda h: (-h["lh"], h["id"]))
    if len(allies) < 2 or allies[0]["lh"] < allies[1]["lh"] + 2:
        return None
    return allies[0]


def _front(frame, team, actor):
    units = [c for c in frame["creeps"] if _in_lane(c, team) and _d(c, actor) <= 1800]
    own = [c for c in units if c["team"] == team]
    enemy = [c for c in units if c["team"] == 5 - team]
    pairs = [(a, b) for a in own for b in enemy if _d(a, b) <= 700]
    if not pairs:
        return None
    a, b = min(pairs, key=lambda pair: (_d(*pair), pair[0]["id"], pair[1]["id"]))
    return {**_mid(a, b), "own_id": a["id"], "enemy_id": b["id"]}


def _balance(frame, center, team):
    units = [c for c in frame["creeps"] if _d(c, center) <= 1000 and _in_lane(c, team)]
    out = {}
    for label, side in (("own", team), ("enemy", 5 - team)):
        group = [c for c in units if c["team"] == side]
        has_hp = all(isinstance(c.get("max_hp"), (float, int)) and c["max_hp"] > 0 for c in group)
        out[label] = {
            "n": len(group),
            "hp_units": round(sum(c["hp"] / c["max_hp"] for c in group), 3) if has_hp else None,
            "ids": sorted(c["id"] for c in group),
        }
    return out


def _panel(key, label, text):
    return {"key": key, "label": label, "text": text}


def _shot(frame, center, follow=()):
    # Show all visible heroes. Keep nearby soldiers and camps; those are the
    # people/units used to read the chosen lane. Combat events stay in evidence.
    return {
        "t": frame["t"],
        "heroes": frame["heroes"],
        "enemies": frame.get("enemies", []),
        **{
            k: [u for u in frame[k] if _d(u, center) <= 2700 or u["id"] in follow]
            for k in ("creeps", "neutrals")
        },
    }


def _sha(obj):
    return hashlib.sha256(
        json.dumps(
            obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def _freeze(mid, team, f, hist, actor, front):
    t = f["t"]
    balance = _balance(f, front, team)
    own, enemy = balance["own"], balance["enemy"]
    gap = (
        None
        if own["hp_units"] is None or enemy["hp_units"] is None
        else own["hp_units"] - enemy["hp_units"]
    )
    direction = None if gap is None else "push" if gap >= 1 else "retreat" if gap <= -1 else "hold"
    description = (
        f"前沿周围1000单位内，己方{own['n']}兵、敌方{enemy['n']}兵。"
        "用每只可见兵的当前生命除以最大生命，再分方求和。"
    )
    if gap is not None:
        description += (
            f"己方{own['hp_units']:.1f}，敌方{enemy['hp_units']:.1f}。"
            "相差至少一只满血兵才预计移动。"
        )
    offset = 650 if direction == "push" else -650 if direction == "retreat" else 0
    delta = offset * (1 if team == 2 else -1) / math.sqrt(2)
    target = {"x": front["x"] + delta, "y": front["y"] + delta}
    predicted_access = (
        None if direction is None else ACCESS_YES if _d(actor, target) <= 950 else ACCESS_NO
    )
    near_neutrals = [n for n in f["neutrals"] if _d(n, front) <= 1800]
    allies = [h for h in f["heroes"] if h["team"] == team]
    camp_support = any(_d(n, h) <= 700 for n in near_neutrals for h in allies)
    options = [
        _panel(
            "hold", "控线", "当前前沿在地图标记处。若双方兵力接近，核对下一波是否在其附近交汇。"
        ),
        _panel("push", "推线", description + "己兵占优时预测交汇向敌方移动。"),
        _panel(
            "pull",
            "拉野",
            f"前沿1800单位内可见野怪{len(near_neutrals)}只，"
            + (
                "有己方英雄距其中一只不超过700。"
                if camp_support
                else "缺少同时靠近这些野怪的己方英雄证据。"
            )
            + "是否把线兵带到野怪旁，要跟踪兵和野怪。",
        ),
    ]
    action = (
        options[2]
        if camp_support and direction == "push"
        else options[1]
        if direction == "push"
        else options[0]
    )
    claims = [
        {
            **_panel(
                "meeting",
                "下一波交汇",
                description + "相对当前前沿沿进攻方向投影，前后425单位内视为附近。",
            ),
            "expected": MOVE.get(direction),
        },
        {
            **_panel(
                "access",
                "本人能否接线",
                f"以预计交汇方位作650单位的方向偏移（附近则不偏移）；"
                f"本人距该参照点{_d(actor, target):.0f}。950以内预计能接近下一波。",
            ),
            "expected": predicted_access,
        },
    ]
    case = {
        "id": f"{mid}-{team}-{t}",
        "match": mid,
        "team": team,
        "lane": LANES[team],
        "t": t,
        "actor": actor["id"],
        "actor_lh": actor["lh"],
        "front": front,
        "balance": balance,
        "action": action,
        "options": options,
        "claims": claims,
        "launch": t - 10,
        "frames": [_shot(x, front) for x in hist if x["t"] in (t - 12, t - 6, t)],
        "text": "当秒按安全路在场及可见补刀领先识别核心。三种处理都可考虑，玩家意图未知。",
    }
    return {**case, "fingerprint": _sha(case)}


def _timeline(frames):
    by_t = {f["t"]: f for f in frames}
    if len(by_t) != len(frames) or any(k < 0 or k >= 600 for k in by_t):
        raise ValueError("expected unique opening seconds")
    return by_t


def freeze_match(match, team, frames, *, screening=None):
    """One opportunity per side per new wave; screen using only that anchor and its past."""
    if team not in LANES:
        raise ValueError("unknown team")
    by_t = _timeline(frames)
    stats = dict(considered=0, eligible=0, no_actor=0, no_front=0)
    result = []
    for t in ANCHORS:
        stats["considered"] += 1
        hist = [by_t[s] for s in range(t - 29, t + 1) if s in by_t]
        actor = _actor(hist, team) if t in by_t else None
        if actor is None:
            stats["no_actor"] += 1
            continue
        front = _front(by_t[t], team, actor)
        if front is None:
            stats["no_front"] += 1
            continue
        result.append(_freeze(match, team, by_t[t], hist, actor, front))
        stats["eligible"] += 1
    if screening is not None:
        screening.update(stats)
    return result


def _cohorts(frames, owner, lane):
    x, y = ORIGINS[owner, lane]
    home = {"x": x, "y": y}
    first_seen = {}
    first_outside = {}
    for t, frame in sorted(frames.items()):
        for creep in frame["creeps"]:
            if creep["team"] != owner:
                continue
            first_seen.setdefault(creep["id"], t)
            if _d(creep, home) > 520:
                first_outside.setdefault(creep["id"], t)
    result = {}
    for launch in range(0, 571, 30):
        f = frames.get(launch)
        if not f:
            continue
        staged = {
            c["id"]
            for c in f["creeps"]
            if c["team"] == owner
            and _d(c, home) <= 520
            and first_seen[c["id"]] > launch - 30
            and first_outside.get(c["id"], launch + 1) > launch
        }
        departed = {}
        for sec in range(launch + 1, launch + 10):
            for c in frames.get(sec, {}).get("creeps", ()):
                if c["id"] in staged and c["id"] not in departed and _d(c, home) >= 850:
                    departed[c["id"]] = sec
        if len(departed) >= 2:
            result[launch] = departed
    return result


def prepare_followup(team, frames, opposing_frames):
    ours = _timeline(frames)
    lane = LANES[team]
    return {
        "team": team,
        "frames": ours,
        "own_cohorts": _cohorts(ours, team, lane),
        "enemy_cohorts": _cohorts(_timeline(opposing_frames or []), 5 - team, lane),
    }


def _closest(frame, own, enemy):
    a = [c for c in frame["creeps"] if c["id"] in own]
    b = [c for c in frame["creeps"] if c["id"] in enemy]
    return min(((_d(c, d), c["id"], d["id"], _mid(c, d)) for c in a for d in b), default=None)


def _meeting(frames, launch, end, own, enemy):
    # Require observed separation in the preceding second, then two seconds
    # of near contact. An enemy first revealed already in contact has no bracket.
    last = None
    pending = None
    for t in range(launch + 1, end + 1):
        pair = _closest(frames[t], own, enemy) if t in frames else None
        if pair and pair[0] <= CONTACT:
            if pending:
                return pending
            previous = frames.get(t - 1, {}).get("creeps", ())
            a, b = _find(previous, pair[1]), _find(previous, pair[2])
            if last is None or last[0] <= CONTACT or a is None or b is None:
                # The first observable approach lacked a boundary. Never claim
                # that a later re-encounter was their first meeting.
                return None
            pending = {
                "t": t,
                **pair[3],
                "own_id": pair[1],
                "enemy_id": pair[2],
                "distance": round(pair[0]),
                "prior_distance": round(last[0]),
            }
        else:
            pending = None
        last = pair
    return None


def _access(frames, actor, team, meeting, enemy, end):
    if not meeting:
        return None, {"t": None, "text": "缺少已核验的下一波交汇，无法确定接线窗口。"}
    start, stop = meeting["t"], min(end, meeting["t"] + 12)
    continuous = stop == start + 12
    lh = []
    touch = None
    for t in range(start, stop + 1):
        frame = frames.get(t, {})
        hero = _find(frame.get("heroes", ()), actor)
        foes = [c for c in frame.get("creeps", ()) if c["id"] in enemy and c["team"] == 5 - team]
        if hero and type(hero.get("lh")) is int:
            lh.append((t, hero["lh"]))
        if not hero or not foes:
            continuous = False
        elif touch is None:
            near = min(foes, key=lambda c: _d(c, hero))
            if _d(near, hero) <= ACCESS:
                touch = (t, near["id"], round(_d(near, hero)))
    val = ACCESS_YES if touch else ACCESS_NO if continuous else None
    diff = lh[-1][1] - lh[0][1] if lh and lh[0][0] == start and lh[-1][0] == stop else None
    info = (
        f"{touch[0]}秒距该批可见敌兵{touch[2]}单位。"
        if touch
        else "完整12秒内始终在可见的该批敌兵650单位以外。"
        if continuous
        else "视野、兵或本人位置不连续，接线未知。"
    )
    info += (
        f"该窗本人补刀增量{diff}，计数无法指认某只兵。"
        if diff is not None
        else "该窗补刀增量未知。"
    )
    return val, {
        "t": touch[0] if touch else None,
        "enemy_id": touch[1] if touch else None,
        "start": start,
        "end": stop,
        "last_hits": diff,
        "text": info,
    }


def _pull(frames, team, launch, own, prior, front, start, end):
    """Find a lane departure and visible camp interaction without guessing player intent."""
    route = []
    for t in range(max(0, launch - 30), start + 1, 2):
        route.extend(c for c in frames.get(t, {}).get("creeps", ()) if c["id"] in prior)
    if not route or not own:
        return None
    last_on_route = {}
    contacts = {}
    neutral_hits = []
    candidate = None
    for t in range(max(launch, start - 12), end + 1):
        f = frames.get(t)
        if not f:
            contacts.clear()
            continue
        wave = [c for c in f["creeps"] if c["id"] in own]
        allies = [h for h in f["heroes"] if h["team"] == team]
        for ev in f.get("events", ()):
            if ev.get("attacker") in {h["id"] for h in allies} and ev.get("target_team") == 4:
                neutral_hits.append((t, ev["target"], ev["attacker"]))
        seen = {}
        for c in wave:
            for n in f["neutrals"]:
                dist = _d(c, n)
                if dist > 450:
                    continue
                key = (c["id"], n["id"])
                since, c0, n0 = contacts.get(key, (t, c, n))
                seen[key] = (since, c0, n0)
                if t < start or _d(n, front) > 2600:
                    continue
                # Direct visible damage attributed to these unit types + teams
                # proves an interaction at type level, not a unique target handle.
                direct = any(
                    (e["attacker"], e["attacker_team"], e["target"], e["target_team"])
                    in ((c["name"], team, n["name"], 4), (n["name"], 4, c["name"], team))
                    for e in f.get("events", ())
                )
                unique = (
                    direct
                    and sum(
                        _d(a, b) <= 450
                        for a in f["creeps"]
                        if a["team"] == team and a["name"] == c["name"]
                        for b in f["neutrals"]
                        if b["name"] == n["name"]
                    )
                    == 1
                )
                if unique and t > since and (c["hp"] < c0["hp"] or n["hp"] < n0["hp"]):
                    return {
                        "key": "pull",
                        "t": t,
                        "contact_t": since,
                        "creep_id": c["id"],
                        "neutral_id": n["id"],
                        "text": f"{t}秒，已认证到该波的己兵与野怪相距{dist:.0f}；"
                        "仅此可见近对符合兵种和阵营伤害，且有单位掉血。日志无目标句柄。",
                    }
                last = last_on_route.get(c["id"])
                if not last or not 1 <= t - last[0] <= 18 or _d(c, last[1]) < 350:
                    continue
                if any(_d(c, p) < 400 for p in route):
                    continue
                camp_hit = next(
                    (
                        a
                        for a in reversed(neutral_hits)
                        if 0 <= t - a[0] <= 12
                        and a[1] == n["name"]
                        and any(h["id"] == a[2] and _d(h, n) <= 900 for h in allies)
                    ),
                    None,
                )
                if (
                    candidate is None
                    and t - since >= 2
                    and camp_hit
                    and _d(n0, n) >= 110
                    and (c["hp"] < c0["hp"] or n["hp"] < n0["hp"])
                ):
                    candidate = {
                        "key": "pull_candidate",
                        "t": t,
                        "contact_t": since,
                        "camp_hit_t": camp_hit[0],
                        "route_t": last[0],
                        "creep_id": c["id"],
                        "neutral_id": n["id"],
                        "text": f"{last[0]}秒该兵仍在前波路线上。"
                        f"{camp_hit[0]}秒己方英雄对同名野怪造成伤害；"
                        f"{t}秒线兵已偏离参照轨迹至少400单位，与移动的野怪持续接近且有单位掉血。"
                        "无法从日志认定该线兵的攻击目标。",
                    }
        contacts = seen
        for c in wave:
            if any(_d(c, p) <= 180 for p in route):
                last_on_route[c["id"]] = (t, c)
    return candidate


def _check(claim, observed, detail):
    expected = claim["expected"]
    verdict = (
        "unknown"
        if observed is None or expected is None
        else "supported"
        if observed == expected
        else "contradicted"
    )
    return {**claim, "observed": observed, "verdict": verdict, "text": detail}


def _visible_creep_hits(frames, start, finish, actor, team):
    """Require a matching native lane/siege name at either end of the damage interval."""
    count = 0
    for sec in range(start + 1, finish + 1):
        frame = frames.get(sec, {})
        events = [
            e
            for e in frame.get("events", ())
            if e["attacker"] == actor
            and e["attacker_team"] == team
            and e["target_team"] == 5 - team
        ]
        if events:
            visible_names = {
                creep["name"]
                for sample in (frames.get(sec - 1, {}), frame)
                for creep in sample.get("creeps", ())
                if creep["team"] == 5 - team and creep["name"]
            }
            count += sum(e["target"] in visible_names for e in events)
    return count


def grade_wave(before, frames, opposing_frames=None, index=None):
    if before["fingerprint"] != _sha({k: v for k, v in before.items() if k != "fingerprint"}):
        raise ValueError("wave forecast fingerprint mismatch")
    team, t, actor, front = before["team"], before["t"], before["actor"], before["front"]
    index = index if index is not None else prepare_followup(team, frames, opposing_frames)
    if index["team"] != team:
        raise ValueError("wave perspective mismatch")
    timeline = index["frames"]
    origin = timeline[t]
    if _shot(origin, front) != before["frames"][-1]:
        raise ValueError("follow-up anchor differs from the frozen scene")
    launch = before["launch"]
    end = t + HORIZON
    own = index["own_cohorts"].get(launch, {})
    enemy = index["enemy_cohorts"].get(launch, {})
    target = _meeting(timeline, launch, end, own, enemy) if own and enemy else None
    if target and target["t"] <= t:
        target = None
    aim = before["claims"]
    delta = None if not target else _progress(target, team) - _progress(front, team)
    direction = "unknown" if delta is None else _direction(delta)
    if target:
        target["shift"] = round(delta, 1)
    where = (
        f"{target['t']}秒，双方该波实体由分离到连续两秒相距不超过{CONTACT}，"
        f"首个近接点相对原前沿沿进攻方向移动{delta:+.0f}单位。"
        if target
        else "没有看到双方该批出兵从分离到持续近接的完整边界，交汇记未知。"
    )
    val, access = _access(timeline, actor, team, target, enemy, end)
    finish = target["t"] if target else end
    sample = timeline.get(finish, {})
    balance = _balance(sample, front, team) if sample else None
    farm_start = before["actor_lh"]
    endpoint = _find(sample.get("heroes", ()), actor)
    farm = endpoint["lh"] - farm_start if endpoint and type(endpoint.get("lh")) is int else None
    hits = _visible_creep_hits(timeline, t, finish, actor, team)
    base = before["balance"]
    text = f"{t}秒原前沿有己方{base['own']['n']}、敌方{base['enemy']['n']}只可见兵。"
    if balance:
        text += f"{finish}秒相同范围有己方{balance['own']['n']}、敌方{balance['enemy']['n']}只。"
    text += f"期间本人的可核实打兵正伤害{hits}条；"
    text += f"本人补刀数增加{farm}。" if farm is not None else "本人补刀增量未知。"
    evidence = [
        _panel("balance", "原前沿的兵数和本人操作", text),
        _panel(
            direction, LABELS[direction], where + "记录交汇结果；有意控线或主动推线仍需动作证据。"
        ),
    ]
    pull = _pull(
        timeline, team, launch, own, index["own_cohorts"].get(launch - 30, {}), front, t, end
    )
    if pull:
        evidence.append(_panel(pull["key"], LABELS[pull["key"]], pull["text"]))
    else:
        evidence.append(
            _panel(
                "pull_unknown",
                "拉野证据不足",
                "未取得足够的兵野伤害或偏线追踪链。野区视野外的交战仍未知。",
            )
        )
    watched = {t, t + 8, t + 16, t + 24, t + 32, t + 40, end}
    if target:
        watched.update([target["t"] - 1, target["t"], target["t"] + 1])
    if access["t"] is not None:
        watched.add(access["t"])
    if pull:
        watched.update(pull[k] for k in ("t", "contact_t", "camp_hit_t", "route_t") if k in pull)
    cohorts = {
        "launch": launch,
        "lane": LANES[team],
        "own": own,
        "enemy": enemy,
        "identity_basis": (
            "出发秒在各方本路起点520内，随后9秒移出850。排除早一波已见或曾离开起点的实体。"
            "两方出发证据仅用于事后认证批次；交汇和接线只看本方视角。"
        ),
    }
    return {
        "id": before["id"],
        "match": before["match"],
        "team": team,
        "start": t,
        "end": end,
        "fingerprint": before["fingerprint"],
        "action": _panel(direction, LABELS[direction], where),
        "checks": [_check(aim[0], MOVE.get(direction), where), _check(aim[1], val, access["text"])],
        "keys": [direction] + ([pull["key"]] if pull else []),
        "meeting": target,
        "access": access,
        "cohorts": cohorts,
        "balance": balance,
        "farm": farm,
        "hero_creep_hits": hits,
        "pull": pull,
        "evidence": evidence,
        "frames": [
            _shot(timeline[s], front, own.keys() | enemy.keys())
            for s in sorted(watched)
            if t <= s <= end and s in timeline
        ],
        "text": "两波之间的实际观察；换一种处理的结果仍未知。",
    }


def outcome_keys(after):
    return list(after["keys"])


def summarize_waves(pairs):
    pairs = [
        ({"id": b["id"]}, {k: a[k] for k in ("id", "match", "checks", "keys")}) for b, a in pairs
    ]
    if len({b["id"] for b, a in pairs}) != len(pairs) or any(b["id"] != a["id"] for b, a in pairs):
        raise ValueError("duplicate or mismatched wave outcomes")
    metrics = []
    for i, key, label, baseline in (
        (0, "meeting", "下一波交汇", MOVE["hold"]),
        (1, "access", "本人能否接线", ACCESS_YES),
    ):
        checks = [(a["match"], a["checks"][i]) for _, a in pairs]
        eligible = [(mid, c) for mid, c in checks if c["verdict"] != "unknown"]
        scores = Counter(c["verdict"] for _, c in checks)
        metrics.append(
            dict(
                key=key,
                label=label,
                scored=len(eligible),
                matches=len({m for m, _ in eligible}),
                supported=scores["supported"],
                contradicted=scores["contradicted"],
                unknown=scores["unknown"],
                baseline_correct=sum(c["observed"] == baseline for _, c in eligible),
                baseline=baseline,
                baseline_scored=len(eligible),
            )
        )
    counts = Counter(key for _, a in pairs for key in outcome_keys(a))
    return {
        "cases": len(pairs),
        "matches": len({a["match"] for _, a in pairs}),
        "metrics": metrics,
        "outcomes": {k: counts[k] for k in LABELS},
        "references": LABELS,
    }
