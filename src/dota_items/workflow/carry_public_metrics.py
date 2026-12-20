"""A read-only index of published counts. No historical case, archive or model readers."""

from collections import Counter
from hashlib import sha256
from math import isclose
from pathlib import Path

from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.data.wave import history as wave_comparison
from dota_items.storage import inside

ROOT = Path(__file__).absolute().parents[3]
# Immutable report bytes only. A replacement requires a new, explicit version.
PINS = {
    "wave-history-003": "182d4799b2b0290c1f2e0a0dba21140ed433e48e46b64caa01032aa82c7b79a6",
    "wave-directions-003": "2fcd09e86c7395ea792bb892347350bc61d527b37111332b615e87f12e43b831",
    "wave-thresholds-003": "d4abd1d2bfb5b1134f3ea4672c0bcd004e171c4b69ff6a1b6cd29fd62d499dd6",
    "wave-stops-003": "424751d1db2ce97f7c7f04b21cae5380c89330346e3272e5de15007fe6933c24",
    "lane-forecast-001": "409d1c9cee4904edc8509939c9adcceb7eeedfa56bf5e679f89e09a3ccaf0b54",
    "lane-assessment-events-001": "d8c982502f3057c9aaa2eb514fc68cd3"
    "c6e3b000fbc1b115d4e59109ee628473",
    "carry-case-links-002": "d7ced9da0afed6b30244b956c85994aff55941cfb75ad1509840c3381afd68ad",
    "carry-transition-coverage-001": "ef0ce2db8e62317734c636b27585635f"
    "ecf594ebedbc3011f38d94848ca557e5",
    "carry-transition-players-001": "80fb9ce7cd573648e8314fa09bdf70e5"
    "16663f9b8061773c6e182d3b48298d0a",
    "carry-route-coverage-001": "c381e71ffce17c902c362163f5bb60ad41ab73ee6b41a82a0a5257b7e85dc553",
    "carry-clock-006": "61a70faf045b3de0b7937dd9549f6d2e5d2cfa61ef4c3199fcf1940ec697857d",
    "carry-endpoints-007": "9e963b0af4008b8b584201d66aa36e8856bd1a2a9b171842380b9142e0c6f259",
    "review-study-development-20261203": "002fb5ff31b062be2a2f33a9411948b0"
    "f0537e41a656534ac1841b2ea8b50e03",
    "review-q17-20261208": "4596c83bc18d622d4cbc7f0c338a208d16cc6a8d868382b5cd719f162d39f1f9",
    "review-q18-20261210": "8a57d6f8fa64deb977559d4a3c44582806be4e619533ffe48f641d62473d0c5d",
}
PAGES = (
    "lane-decision-assessment",
    "carry-case-links",
    "carry-transition",
    "review-q17",
    "review-742a-study",
    "carry-motion",
    "wave-geometry",
    "current-status",
)
HISTORY = "wave-history-003"
STOPS = "wave-stops-003"
DIRECTIONS = "wave-directions-003"
THRESHOLDS = "wave-thresholds-003"
ENDPOINTS = "carry-endpoints-007"
CLOCK = "carry-clock-006"
DEVELOPMENT = "review-study-development-20261203"
Q17 = "review-q17-20261208"
Q18 = "review-q18-20261210"


class PublicMismatch(ValueError):
    """Only schema and registered file names can be surfaced by the CLI."""


def _require(ok, message):
    if not ok:
        raise PublicMismatch(message)


def _inputs(script):
    paths = {k: inside(ROOT, f"docs/acceptance/{k}.json") for k in PINS}
    pages = {k: inside(ROOT, f"docs/{k}.md") for k in PAGES}
    _require(
        Path(script).absolute() == inside(ROOT, "scripts/verify_carry_public.py")
        and all(p.is_file() for p in (Path(script), *paths.values(), *pages.values())),
        "Missing public inputs or different checkout",
    )
    tables = {}
    for name, path in paths.items():
        raw = read_source_bytes(path)
        _require(
            sha256(raw).hexdigest() == PINS[name], f"请核对 docs/acceptance/{name}.json 的摘要。"
        )
        tables[name] = parse_source_json(raw)
    for name in (STOPS, DIRECTIONS, THRESHOLDS):
        _require(tables[name]["historical_sha256"] == PINS[HISTORY], "Wave history changed")
    for name in (DIRECTIONS, THRESHOLDS):
        _require(tables[name]["stops_sha256"] == PINS[STOPS], "Wave stops changed")
    _require(tables[ENDPOINTS]["source_sha256"]["clock"] == PINS[CLOCK], "Clock source changed")
    return tables, {k: read_source_bytes(p).decode("utf-8").splitlines() for k, p in pages.items()}


def _opening(t, add):
    source = "lane-assessment-events-001"
    events = t[source]
    counts = events["common_counts"]
    n = events["cases"]
    missing = counts["last_hit_windows_unknown"]
    known = counts["last_hit_windows_known"]
    lower = events["windows"]["unknown_total_with_increase"]
    tasks = t["lane-forecast-001"]["tasks"]
    alive = tasks["self_alive"]
    _require(
        n == missing + known == alive["scored"]
        and tasks["farm"]["scored"] == known + lower
        and alive["original"]["constant"] == "yes"
        and not alive["unknown"],
        "Opening denominator changed",
    )
    add(
        "last_hit.total",
        (source,),
        known,
        n,
        "八秒窗末正补数可用",
        "缺终点时，仍可能确认增加下界",
        {"missing_endpoint": missing},
    )
    add(
        "last_hit.increase",
        (source, "lane-forecast-001"),
        known + lower,
        n,
        "八秒内是否增加可核对",
        "无法据此指定哪只兵",
        {"missing_without_positive_lower_bound": missing - lower},
        lower_bound_only=lower,
    )
    # The expected-positive marginal is published only in the topic table.
    predicted = 53
    actual = n - alive["original"]["correct"]
    errors = n - alive["rule_correct"]
    tp, odd = divmod(actual + predicted - errors, 2)
    _require(not odd and 0 <= tp <= min(predicted, actual), "Impossible survival margins")
    cm = dict(tp=tp, fp=predicted - tp, fn=actual - tp, tn=n - errors - tp)
    for name, base in (("precision", predicted), ("recall", actual)):
        add(
            "self_preservation." + name,
            ("lane-forecast-001",),
            tp,
            base,
            "优先自保与窗末未存活的交集",
            "旧未存活合并濒死与死亡，不能推算死亡事件或建议成效",
            {},
            confusion=cm,
            additional_source="docs/lane-decision-assessment.md",
            expected_not_alive=predicted,
        )
    source = "carry-case-links-002"
    links = t[source]
    _require(links["counts"]["knives"] == n, "Mismatched casebook population")
    for key, meaning in (
        ("window_target", "同秒同目标出刀窗口"),
        ("arrival_tick", "同目标同原生刻"),
        ("arrival_tick_in_cohort", "再核对同一兵批"),
        ("arrival_tick_contained_in_cohort", "再要求完整八秒"),
    ):
        cell = links["coverage"][key]
        _require(
            cell["multiple"] == 0 and cell["unique"] + cell["none"] == n,
            "Link multiplicity changed",
        )
        add(
            "links." + key,
            (source,),
            cell["unique"],
            n,
            meaning,
            "事后关联范围，不能用来选择盲看时刻",
            {"no_corresponding_record": cell["none"]},
            matches=cell["matches"],
        )


def _transition(t, add):
    source = "carry-transition-coverage-001"
    c = t[source]["all"]
    add(
        "role.proxy",
        (source,),
        c["proxy"],
        c["seconds"],
        "沿用开局代理能选人的阵营秒",
        "代理覆盖不衡量身份正确率",
        {k: n for k, n in c["proxy_statuses"].items() if k != "proxy"},
    )
    add(
        "role.front",
        (source,),
        c["front"],
        c["seconds"],
        "有本人附近合格前沿的阵营秒",
        "缺前沿不排除移动事件",
        {k: c[k] for k in ("front_absent_in_view", "front_unassessed")},
    )
    source = "carry-transition-players-001"
    table = t[source]
    a = table["all"]
    seconds = table["stop_exclusive"] - table["start"]
    slots = a["match_slots"]
    hist = {int(k): n for k, n in a["located_run_samples"].items()}
    located = a["statuses"]["located"]
    _require(
        table["source_sha256"] == t["carry-transition-coverage-001"]["source_sha256"]
        and a["player_seconds"] == slots * seconds == sum(a["statuses"].values())
        and sum(k * n for k, n in hist.items()) == located
        and max(hist) <= seconds,
        "Mismatched player seconds",
    )
    add(
        "player.located",
        (source,),
        located,
        a["player_seconds"],
        "可定位的玩家秒",
        "全部槽位，未推角色",
        {k: v for k, v in a["statuses"].items() if k != "located"},
        match_slots=slots,
        located_runs=sum(hist.values()),
        fully_located_slots=hist.get(seconds, 0),
        samples_per_slot=seconds,
    )
    for h in (6, 8, 20, 30):
        windows = sum(max(0, k - h) * n for k, n in hist.items())
        total = slots * (seconds - h)
        add(
            f"player.continuous_{h}",
            (source,),
            windows,
            total,
            f"{h} 秒连续定位窗口",
            "同一实体的相邻窗口重叠，仅反映定位覆盖",
            {"not_continuously_located": total - windows},
            points=h + 1,
        )


def _midgame(t, add):
    source = "carry-route-coverage-001"
    g = t[source]["groups"]
    all_cases = g["all"]
    n = all_cases["total"]["cases"]
    unknown = g["unknown_route"]
    reasons = {
        k: g[k]["total"]["cases"]
        for k in ("ambiguous_geometry", "jump_before_commitment", "interrupted_before_commitment")
    }
    add(
        "route.known",
        (source,),
        g["known_route"]["total"]["cases"],
        n,
        "六秒几何规则有结论",
        "不能确认转野、清野或玩家意图",
        reasons,
    )
    for key, group in (("all", all_cases), ("unknown_route", unknown)):
        count = group["total"]["cases"]
        both = group["both_complete"]["cases"]
        add(
            "outcomes.both." + key,
            (source,),
            both,
            count,
            "同一时点两档实收和生死均可核验",
            "两窗重叠，已知结果不补全路线",
            {"at_least_one_incomplete": count - both},
        )
    _require(
        t[Q17]["cases"]
        == t[DEVELOPMENT]["development_cases"]
        == t[Q18]["denominators"]["total"]
        == n
        and t[Q17]["outcome"] == "closed_without_promotion"
        and t[Q18]["status"] == "development_not_promoted",
        "Different development result",
    )
    received = all_cases["30"]["income_available"]["cases"]
    add(
        "income.observed",
        (source,),
        received,
        n,
        "未来 30 秒实际收入可核验",
        "不限制实际走法",
        {"truncated": all_cases["30"]["truncated"]["cases"]},
    )
    for name, meaning in (
        ("income_creep_30", "实际路线下的兵线及相关单位收入，含敌方召唤物"),
        ("income_neutral_30", "实际路线下的野怪收入"),
        ("risk_death_30", "当前局面未来 30 秒死亡风险"),
    ):
        support = t[Q17]["denominators"][name]
        c = t[DEVELOPMENT]["tasks"][name]["comparisons"]["sequence"]
        base, model = c["baseline_metrics"], c["candidate_metrics"]
        _require(
            support["total"] == n
            and support["known"] == base["samples"] == model["samples"]
            and support["known_matches"] == model["matches"] == base["matches"]
            and base["weighting"]
            == model["weighting"]
            == "equal_matches; equal_cases_within_match",
            "Different task denominator",
        )
        if name.startswith("income"):
            _require(
                received - support["missing_reasons"]["unknown_action"]
                == support["known"]
                == t[Q18]["denominators"]["known"],
                "Route condition changed",
            )
        else:
            _require(
                support["known"] == all_cases["30"]["available"]["cases"],
                "Death denominator changed",
            )
        gain = (base["primary"] - model["primary"]) / base["primary"]
        _require(
            isclose(gain, c["paired"]["relative_improvement"]), "Recomputed improvement changed"
        )
        add(
            "support." + name,
            (DEVELOPMENT, Q17, Q18),
            support["known"],
            n,
            meaning,
            "原短序列开发比较，Q17 和 Q18 未提升为可用模型。没有独立效果或因果收益结论",
            support["missing_reasons"],
            matches=support["known_matches"],
            original_sequence=dict(
                metric=c["metric"],
                baseline=base["primary"],
                candidate=model["primary"],
                relative_improvement=gain,
                eligible=c["eligible"],
                reasons=c["reasons"],
                weighting=model["weighting"],
            ),
        )


def _cloud(t, add):
    data = t[ENDPOINTS]
    n = data["launch_groups"]["all"]
    cells = data["all_launches"]
    _require(
        data["directions_available"] is False
        and data["explicit_hit_pairs"] == 0
        and sum(cells.values()) == n["launches"]
        and sum(t[CLOCK]["development"]["builds"].values()) == data["matches"],
        "Different development endpoints",
    )
    for key, only, title in (
        ("damage_scored", "damage_only", "伤害计分"),
        ("credited_death", "credited_death_only", "正补死亡包配对"),
    ):
        _require(cells[only] + cells["both"] == n[key], "Endpoint marginal mismatch")
        add(
            "shots." + key,
            (ENDPOINTS, CLOCK),
            n[key],
            n["launches"],
            title + "覆盖",
            "按发射计数，不能外推为补刀成功率",
            {"not_paired": n["launches"] - n[key]},
        )
        add(
            "shots.both_given_" + key,
            (ENDPOINTS, CLOCK),
            cells["both"],
            n[key],
            "两类配对交集占" + title + "的比例",
            "不能据此认定该发致死",
            {},
        )


def _wave(t, add):
    sources = (HISTORY, DIRECTIONS, STOPS, THRESHOLDS)
    wave = wave_comparison.published(*(t[k] for k in sources))
    overall = wave["overall"]
    add(
        "wave.scored",
        sources,
        t[HISTORY]["overall"]["scored"],
        overall["selected"],
        "已选交汇中实况可评分",
        "另有未入选候选，见筛选表",
        t[HISTORY]["unknown_reasons"],
        screening=t[HISTORY]["screening"],
    )
    for name, rule, unscored in (
        ("position", wave["position_only"], wave["position_only"]["unscored_alerts"]),
        ("mechanism", overall["rules"]["mechanism"], wave["change"]["unscored_retained"]),
    ):
        p = rule["push_only"]["by_class"]["push"]
        add(
            "wave." + name + ".precision",
            sources,
            p["tp"],
            p["predicted"],
            "可评分提醒中实况前推的比例",
            "未评分提醒不计对错。按段事后比较，不能外推",
            {"alerts_missing_truth": unscored},
            selected_alerts=p["predicted"] + unscored,
        )
        add(
            "wave." + name + ".recall",
            sources,
            p["tp"],
            p["support"],
            "可确认前推中得到提示的比例",
            "未观察到交汇的片段类别不明",
            {"missing_truth_all_classes": overall["unscored"]},
        )
    add(
        "wave.blocked",
        sources,
        wave["missed"]["initially_blocked"],
        wave["missed"]["all"],
        "前推漏报中受初始投影限制的比例",
        "只适用原速度、投影、初始分离与阻挡规则",
        {},
    )
    return wave


def _documentation(pages, m, wave, t):
    """Validate the registered numeric rows, independent of surrounding prose."""
    checked = Counter()

    def verify(page, first, *fields):
        rows = [s for s in pages[page] if s.startswith("| " + first + " |")]
        _require(
            len(rows) == 1 and all(str(f) in rows[0] for f in fields),
            f"请核对 docs/{page}.md 的「{first}」行。",
        )
        checked[page] += 1

    page = "lane-decision-assessment"
    life = m["self_preservation.precision"]
    cm = life["confusion"]
    verify(
        page,
        "本人在窗末存活",
        f"| {cm['fn'] + cm['tn']} | {life['expected_not_alive']} | 0 | {sum(cm.values())} |",
    )
    verify(page, "优先自保", f"| {cm['tp']} | {cm['fp']} |")
    verify(page, "预期存活", f"| {cm['fn']} | {cm['tn']} |")
    for label, key in (
        ("同人同秒落在零补刀增量窗口，目标身份与状态相同", "window_target"),
        ("同秒同目标且到达分析的决策锚点 tick 一致", "arrival_tick"),
    ):
        f = m["links." + key]
        verify("carry-case-links", label, f"| {f['numerator']} | {f['matches']} |")
    for label, key, part in (
        ("可定位的存活英雄，玩家秒", "player.located", "numerator"),
        ("全部玩家秒", "player.located", "denominator"),
        ("能按旧规则选出候选", "role.proxy", "numerator"),
        ("全部阵营秒", "role.proxy", "denominator"),
    ):
        verify("carry-transition", label, f"| {m[key][part]} |")
    for label, group in (
        ("留线", "stay_lane"),
        ("转野", "move_to_jungle"),
        ("走向含混", "ambiguous_geometry"),
        ("坐标跳变", "jump_before_commitment"),
        ("判定前失去可用位置", "interrupted_before_commitment"),
    ):
        row = t["carry-route-coverage-001"]["groups"][group]
        values = [row["total"]["cases"]] + [
            row[h][why]["cases"]
            for why in ("truncated", "event_state_conflict")
            for h in ("20", "30")
        ]
        verify("review-q17", label, "| " + " | ".join(map(str, values)) + " |")
    for label, key, digits in (
        ("creep收入，含召唤物", "income_creep_30", 4),
        ("neutral收入", "income_neutral_30", 4),
        ("死亡风险", "risk_death_30", 6),
    ):
        f = m["support." + key]
        c = f["original_sequence"]
        verify(
            "review-742a-study",
            label,
            f"| {f['numerator']}／{f['matches']} |",
            f"{c['baseline']:.{digits}f}",
            f"| {c['candidate']:.{digits}f}（{c['relative_improvement']:.2%}） |",
        )
    cells = t[ENDPOINTS]["all_launches"]
    verify("carry-motion", "伤害可计分", f"| {cells['both']} | {cells['damage_only']} |")
    verify("carry-motion", "伤害未配对", f"| {cells['credited_death_only']} | {cells['neither']} |")
    for label, key in (("仅位置提示", "position"), ("传播提示", "mechanism")):
        p = m[f"wave.{key}.precision"]
        r = m[f"wave.{key}.recall"]
        verify(
            "wave-geometry",
            label,
            f"| {p['denominator']} | {p['numerator']} | "
            f"{p['denominator'] - p['numerator']} | {p['value']:.2%} | "
            f"{r['value']:.2%} | {p['missing_count']} |",
        )
    old = wave["overall"]["rules"]
    verify(
        "current-status",
        "查清前推漏报的原因",
        *(
            f"{old[k]['published_equal_match_direction_accuracy']:.2%}"
            for k in ("always_hold", "legacy", "mechanism")
        ),
        f"{m['wave.blocked']['denominator']} 个漏判中有 {m['wave.blocked']['numerator']} 个",
    )
    verify(
        "current-status",
        "独立核对角色代理",
        f"{m['role.proxy']['value']:.2%}",
        f"{m['role.front']['value']:.2%}",
    )
    verify(
        "current-status",
        "分别核对伤害和正补",
        f"{m['shots.damage_scored']['denominator']} 发中",
        f"{m['shots.damage_scored']['numerator']} 发符合伤害计分",
        f"{m['shots.credited_death']['numerator']} 发配到正补死亡包",
        f"{cells['both']} 发同时配上",
    )
    return dict(checked)


def report(script):
    """Return only public, historical diagnostics after all checks succeed."""
    tables, pages = _inputs(script)
    metrics = {}

    def add(key, sources, n, d, meaning, limits, missing, **detail):
        cloud = sources[0] == ENDPOINTS
        _require(
            key not in metrics
            and type(n) is int
            and type(d) is int
            and 0 <= n <= d
            and d > 0
            and all(type(v) is int and v >= 0 for v in missing.values()),
            "Invalid metric",
        )
        metrics[key] = dict(
            metric_id=key,
            experiment_id=sources[0],
            status="historical_development",
            dataset_scope="云端 30 场开发组" if cloud else "原 140 场开发组",
            patch=None if cloud else "7.42a",
            build=tables[CLOCK]["development"]["builds"] if cloud else {"6999": 140},
            source_artifact=[f"docs/acceptance/{s}.json" for s in sources],
            numerator=n,
            denominator=d,
            unit="fraction",
            value=n / d,
            missing_count=sum(missing.values()),
            exclusion_reasons=missing,
            interpretation=meaning,
            limitations=limits,
            **detail,
        )

    _opening(tables, add)
    _transition(tables, add)
    _midgame(tables, add)
    _cloud(tables, add)
    wave = _wave(tables, add)
    checked = _documentation(pages, metrics, wave, tables)
    return dict(
        schema="carry-public-metrics/1",
        real_fits=0,
        development_only=True,
        scope="仅核对固定的公开汇总和文档行。历史开发分数不作独立效果结论。",
        artifacts={
            f"docs/acceptance/{k}.json": dict(sha256=h, schema=tables[k].get("schema"))
            for k, h in PINS.items()
        },
        checked_rows=checked,
        metrics=metrics,
        wave_comparison=wave,
    )
