# 下一轮开发 Prompt · 一号位复盘证据校验

请在 `dota2-timing` 中实际完成下一轮开发、反例验证、工程验收和文档同步。用中文汇报。不使用项目限定的 skill。先独立核实下面的判断，已修复的问题只补必要回归，不要为了复现旧结果回退代码。

## 目标与依据

让玩家在 10:00–14:59 回看时能核实自己的估时、行动和结果是否对应同一对象。遇到观察缺口，保留有来源的单项事实，解释为什么无法作出更强的判断。让开发者能够说明一条提示从哪里来、在哪一步未被展示、哪些字段仍然不足。

1. 先读项目协作规则、[当前状态](../current-status.md)、[唯一执行计划 §0 和 §7](../development-plan-2026-10-30.md#7-状态表唯一进度来源)、[独立验收](../carry-transition.md#合并后独立验收)、[工程协议](../validation-and-delivery.md#连续决策工程评价协议2026-12-14首轮评分前固定)、[架构](../architecture.md)和[研究边界](../decisions/2026-12-14-decision-center.md#连续决策阶段)。确认当前分支、未提交修改和已有 PR。`9c8029d` 是复现基线，以实际最新提交为开发起点。
2. 先给简短计划，声明会改哪些文件，再持续实现。按仓库单工作区规则串行操作 Git、共享文件与最终验收。遵循现有功能分支和草稿 PR 流程，保留其他人的修改，不合并、不推送 main、不删除分支。
3. 保留路线 B、离线练习、六步揭晓、赛后选例和首看隔离。复用现有 `.venv`。本轮以源码、公开汇总、空输入和合成案例完成开发。禁止读取真实逐例材料开展新验证、补采、重解析、改动冻结产物、推定真实角色、改变研究人群或划分、训练调参、解封 60 场、安装新依赖或留存玩家作答。遇到新的研究选择，列为待决定，继续独立工程任务。

## 第一阶段　先让三个错误有失败测试，再修复

### 1. 估时必须指向同一座营地

检查 `data/decision_options.py`、`workflow/review_casebook_ui/center-panels.js` 的 `timingWitnesses` 和估时表，沿着观察、行动、结果、赛后摘要检查同一事实的所有展示位置。

- 复现 301 场 12:26，选择“清理营地”，清野填 6 秒，回程填 4 秒。观察时目标为营地 9，步行估计 1.1 秒，起点已在营地 10，后者 +3 秒清营。营地 9 在 +5 秒才进入，无清营确认。当前表错误显示入营未确认、清营 3 秒。
- 在观察阶段确定估时目标。事后用同一英雄实体、行程、访问、营地号及原始事件核对。即使访问了其他营，也不能用其他营的时间完成这张表。多次访问同一营时，明确哪次可比较以及何时无法判断。不得根据最终收益挑选成功的访问。清营时间必须来自对应访问，清后回线也必须有证据。
- 让页面明确显示目标营、比较的是哪次访问、进入和清营所用的时钟。上述案例应显示 9 号营入营 +5 秒、清营和清后返线未确认，10 号营 +3 秒仍在该营的事件明细中。两种行动“进入野区”“清理营地”均验。
- 遍历 900 个起点。重点回归 301 场 12:25–12:29 的五个起点，覆盖起点已在营中、未访问目标营、同营重入、跨营返回、先有其他营清营、缺记录及延迟确认。增加实际浏览器断言。禁止针对场次、秒数或固定营地号写判断。

### 2. 返线以后到收款发生以前，使用一致的连续性条件

检查 [decision_trips.py](../../src/dota_items/data/decision_trips.py#L142) 的 `_lane_interruption`、`_next_credit`、相应事件生成和 [center-trips.js](../../src/dota_items/workflow/review_casebook_ui/center-trips.js)。从 [late_lane_credit](../../tests/test_decision_journeys.py) 开始，在仓库根用 `PYTHONPATH=src:tests .venv/bin/python -B -` 运行下列内存变体。把复现逻辑整理成正式测试，避免复制整套生产实现。

```python
from dataclasses import replace
from test_decision_journeys import HOLD_LANE, late_lane_credit, run
from dota_items.contracts.decision_trace import Activity, DecisionCase, Trace

case = late_lane_credit(((-300, -4300), (-40, -4300), *HOLD_LANE[2:]))
frames = list(case.results.trace.frames)
for i, x in [(11, -355), (12, -575)]:
    old = frames[i]
    frames[i] = replace(
        old, actor=replace(old.actor, position=(x, -4300)),
        units=tuple(u for u in old.units if u.target not in case.point.wave),
        wave=old.wave if i == 12 else (), focus=old.focus if i == 12 else None,
    )
signals = tuple(s for s in case.action.trace.signals if s.occurred.second < 725)
out = replace(case.results, trace=replace(case.results.trace, frames=tuple(frames)))
for end in (10, 11, 12):
    action = Activity(Trace(tuple(frames[:end+1]), signals))
    print(end, [c.kind for c in run(DecisionCase(frames[0], action, out))])
```

- 当前结果依次为空、空、`clear_and_catch`。在三组中保持相同结果轨迹，+10 已回线，+12 离参考点 575，+13 回到 300，+20 获得 41 金。三组均不得给这趟清野接线的正面评价。应保留已核实的收款和清营。
- 只检查相应返线至该笔收入发生时的必要区间。增加 500 与 501、原兵群消失、重新进营、实体换代、缺位置，以及先收款再离线、随后才确认的对照。不能因为收款之后的移动否定已完成的行程，也不能提前揭示收入。不得把合成半径当成真实游戏规则。

### 3. 观察中断时不得把两个动作归为同一次争野

- 检查 `decision_trips.competing_shots` 与 `center-trips.js`。从 `decision_stream.selection(301, 736)` 取连续六帧。将首个攻击信号的发生、接收、确认同步改为 `_clock(737, 3)`，只保留 739 秒队友对 `(412, 1)` 的 86 点伤害。保留原来的额外营地和线区中心，两层共享帧。
- 对 738 秒分别测试连续、有时钟的 `visibility_unknown`、无 tick 的 `missing_frame`。基线分别为触发、不触发、触发。后两种都应保留双方独立事实，不确认同一次争夺。秒级边界足以否定连续性时，不能因缺 tick 略过中断，秒内先后不能确认时保留未知。
- 增加同秒不同时钟、延迟回执、双方顺序相反、攻击取消、换代、离营再进、替换目标的反例。验证 Python、JS、结果时间线、重点和摘要一致。另统计争夺跨断点的实际检查分母，不复用行程检查的 0/58。

可用同一 Python 命令重放以下基线。索引只用于取出当前夹具的两条原始事件，正式测试应同时核对它们的类型、实体和时间。

```python
from dataclasses import replace
from dota_items.workflow import decision_stream as stream
from dota_items.workflow.decision_center import DecisionCase, _review, outcome_view

k = stream.selection(301, 736)
a, b = stream.activity(k).trace, stream.results(k).trace
for status in ("original", "missing_frame", "visibility_unknown"):
    frames = list(a.frames[:6])
    if status != "original":
        orig = frames[2].actor
        clocks = (None, None) if status == "missing_frame" else (orig.tick, orig.net_tick)
        actor = stream.PlayerSample(k.player, 738, *clocks, status)
        frames[2] = stream.DecisionPoint(actor, (), None, camp=frames[0].camp, unit_feed=False)
    t = stream._clock(737, 3)
    shot = replace(a.signals[0], occurred=t, received=t, known=t)
    context = dict(extra_camps=a.extra_camps, lane_center=a.lane_center)
    action = stream.Activity(stream.Trace(tuple(frames), (shot,), **context), span=30)
    result = stream.Results(stream.Trace(tuple(frames), (b.signals[1],), **context))
    case = DecisionCase(frames[0], action, result)
    _, cues, _ = _review(case, outcome_view(case), stream.situation(frames[0]))
    print(status, [c.kind for c in cues])
```

每个修复给出修复前失败、修复后通过、保留正常行为的最小反例。不要靠隐藏页面字段或关闭筛选消除错误。

## 第二阶段　把筛选的取舍解释清楚

1. 用 `decision_audit`、`decision_metrics`、`decision_segments` 和 `decision_highlights` 复算四种方法。保留原 13 例、连续参照 `001`、连续结果 `001/002`、覆盖报告 `001` 的原文件与历史含义。旧报告如因修复发生变化，先给出按场、按秒、按规则的原因，再用新版本记录，不覆盖旧值。原参照只用于离线计分。
2. 将[逐层核对](../carry-transition.md#哪些片段没有进入前五)变成可复算报告。基线为 357 条原始提示、300 条有独立资格、30 个行为代表、26 个去重候选、10 个展示。区分提示数、独立事件数、匹配参照数与实显数。分别记录每场、每个主题以及未入选原因。保留 303 空场和空分母，缺证、无候选、不触发分别表达。
3. 为 `turn`、`wait` 核对提示真正指向的事件。为 `fresh` 解释为什么没有当前兵群时不满足既有条件。为其余五个漏例列出候选、代表秒、未入选原因。不要放宽触发条件、改答案或突破每场五条来消除漏报。复核风险 5/8、正面 4/4 和实显命中 10/10 的不同分母。原参照已用于开发，不评价真实玩家。
4. 从 `tests/test_decision_metrics.py` 取 `common` 和 `early` 两项参照，同时把 610 秒的 `tower`、612 秒的 `support` 交给 `measure`。当前最大一对一分配命中 2/2，却因所有可选参照有交集而计多占 1/2。明确分配身份、共享直接事件、未命中与身份未知各怎么算。分别测试两条独立参照、同一参照重复、同源重复、同一实体换代、无参照及输入顺序改变。不能把所有匹配成功的条目直接视为互相独立。
5. 为上述情况增加不参与现有排序调试的独立合成回归。若另建评价协议，运行前先登记并说明与旧口径的可比范围。保留失败案例，避免把新增用例宣称为盲评。

## 第三阶段　让三场覆盖演练能支持后续决策

这里只允许空输入和合成输入。保持真实目录拒绝、无自动发现、无真实回退，禁止为了准备检查而打开原始名单或逐例资料。

- **名单顺序。** 对照 `review_study_app.py` 的 `sample_matches` 与 `whole_wave_inputs.py` 的编号排序。用合成 140 项名单构造原顺序不同于编号排序的情形。为未来输入提供独立的预登记顺序校验，逐项绑定前三场、版本、来源与窗口摘要。逆序、整体重排、缺场、重复、替补、分区错误、摘要冲突均须拒绝。不得从待核输入反推预期顺序。保留现有固定合成命令的可复现性。
- **证据清单。** 将 12 条完整规则逐项列出所需来源、实体版本、玩家视角、时钟、观察区间、必需字段、降级条件和对应测试。区分“适配器尚未绑定”“来源有字段但该窗缺失”“来源明确未提供”“需要另行核查”。现在的 0/9000 是统一占位。无完整证据时保留未知，弱问题的可判率和触发率单列。
- **对账。** 在 `transition_receipts` 和 `decision_pilot` 之间保留截断、实体断点、计数缺失、倒退、归属不明、单边有增量、金额不同、双方为零和正额匹配等互斥原因。按场、按资源分别闭合分母。检查合成计数 32→1→32、回执 32 改成 41 的变体。变体使用独立的合成来源及预期摘要，绝不绕过原摘要校验。
- **统计语义。** `creep_joint_6s` 只表示起点附近有对应类别目标、同窗存在合格伤害回执且正额分类收款匹配。保留同窗不同 tick、同名不同实体、先后顺序不同、边界和重叠窗口反例。不得外推同包、同一只兵、本人致死一击或因果关系。
- **资源与隐私。** 空输入预排 0、场表为空、比率未知。三场合成捕获各十个匿名槽位、600–899 秒，共 9000 玩家秒、8970 对相邻秒。禁止使用第 900 秒推角色。校验预算、结构、来源和时钟，失败不产生部分报告。输出只留匿名计数和原因。三场连续教学练习的 900 秒不得混入这里。
- **真实验证仅交提案。** 单列需要用户决定的有序名单依据、可读字段、用途、只读边界、匿名输出、保存期限、单核 60 分钟和 250 MiB 预算、异常处置。任何真实适配、人工通读、原生字段探查、训练或独立验收都另行决定。本轮不要执行。

## 验收和交付

按影响范围维护数据、工作流、消费端及测试。新模块或脚本须登记架构。不要让数据层依赖工作流，不在展示层复制评分参照。更新原主题文档、计划 §7、阶段索引、变更记录与学习笔记，写清哪些已验证、哪些仍未知。

在仓库根目录运行下列基础检查，并加入本轮新增测试。服务检查需允许本机回环。真实浏览器验收按[独立配置说明](../validation-and-delivery.md#连续决策的工程复验)单独运行。

```bash
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY
export NO_PROXY='*' no_proxy='*'
.venv/bin/python -m pytest -q tests/test_decision_journeys.py tests/test_decision_stream.py tests/test_decision_center.py tests/test_decision_center_service.py tests/test_decision_metrics.py tests/test_decision_pilot.py tests/test_decision_income.py tests/test_attack_arrival_v2.py
.venv/bin/python scripts/review_casebook.py center-audit
.venv/bin/python scripts/review_casebook.py continuous-audit
.venv/bin/python scripts/review_casebook.py feasibility-empty
.venv/bin/python scripts/review_casebook.py feasibility-synthetic
.venv/bin/python scripts/verify_carry_public.py
.venv/bin/python scripts/verify_carry_public.py --metrics
.venv/bin/python scripts/verify_carry_public.py --resources
.venv/bin/python scripts/check.py --scope all
```

- 在独立浏览器配置用 1440、1280、768、390、320 宽检查键盘和模拟触控。走完整六步，检查跨营估时、事件定位、跨行程、摘要返回、切例清空、请求失败恢复、缺证和空场。保留必要本机截图，说明哪些尺寸已实测。
- 最终全量串行执行，前后比较 HEAD、Git 工作区、索引和包括未跟踪源码的文件指纹。出现漂移须重新验收。不得用专项与全量相加宣传测试规模。
- 最终交付按问题列出修复前后证据、对照样例、文件和报告入口。给一条玩家可复走的操作路径。分别说明工程检查、游戏语义、研究结论和玩家学习效果。保留未解决的风险、授权边界、分支和 PR 状态。
- 以“玩家看到的估时、操作和结果能否逐项追溯到正确对象”为首要验收标准。前五命中率保持满分不属于验收条件。
