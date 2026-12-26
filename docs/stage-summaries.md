# 阶段总结索引与完整性

## 12 月 26 日 F2 高代价失误选例器与单场宏微观体检联动

- **范围与成果**：在分支 `antigravity/carry-f2-selector-20261226` 完成 `sources/carry_replay_pilot.py` 6 项确定性边界加固、F1 试读双题包只读预检与[四栏减负卡片草案](decision-framework.md#f1-交互减负与单条失误卡片字段规范草案2026-12-26)、`data/carry_checkup/{selector,evaluation}.py` 零拟合 F2 选例器（含 `scripts/carry_checkup.py evaluate-f2 --verify`），并打通单场体检卡 Top 3–5 关键决策切片四栏 HTML 展示；同步更新 `architecture.py` 与 `docs/architecture.md` 模块计数。
- **证据与局限**：140 场开发集（2,074 时点）公开聚合回执见[carry-mistake-selector-20261226.json](acceptance/carry-mistake-selector-20261226.json)（零模型拟合、零访问 60 场验收集）。赛后联合定位器 `Precision@3 = 1.0000`（`n=79`，61 场空选），显著高于 Uniform / Distance / Hindsight 基线；纯事前风险排序（0 事后信息）死亡命中率 `0.1055` 未击败 Uniform（`0.1151`，配对差 `-0.0096 [-0.0432, +0.0228]`），已诚实保留负结果并注明 `book-v2` 缺实时 BKB/TP/技能 CD。本地 2 场授权个人录像离线回测产物仅留未跟踪 `reports/personal-carry-checkup-20261226/`。
- **接续条件**：用户审阅 2 场新版 HTML 报告、确认 F1 减负规范及是否合并分支；`60` 场独立验收继续封存，正式知识仍为 `7.41f`，路线 A 暂缓。

## 12 月 25 日独立最新解析环境与一号位录像桥接深化（模块 A）

- **范围与成果**：按[用户决定](decisions/2026-12-25-carry-replay-bridge-and-latest-env.md)完成 12-23 两分支合入并推送 `main`（`a35ccaf`）；在未跟踪独立环境 `.venv-replay-latest`（`gem-dota==0.18.2`）下打通 `sources/carry_replay_pilot.py` 的 `--parser-python` 子进程隔离桥接，修复 `game_times_min` 分钟对齐，补齐 10/15/20/25 分钟节点曲线与 15–35 分钟阵亡事前上下文（半区、死前 5 秒敌方可见/消失人数、BKB 四态与风险标签），并升级 `data/carry_checkup/` 规则与自包含 HTML 渲染器。主 `.venv`（`0.10.0`）与 `pyproject.toml` 保持冻结不变。
- **证据与局限**：`tests/test_carry_checkup.py`、`tests/test_architecture.py`（43 项）与 Ruff 全过；2 场授权个人录像（build `7045` 斯拉克败局 + build `7046` 巨魔赢局）经子进程桥接完整无截断解析并生成本地 HTML/JSON 体检卡（未入库）。半区由对角线近似划分、敌方视野取死前 5 秒事件重放、BKB 冷却按 95 秒保守窗口推估（未直读实体技能冷却），相关边界已在报告中明示。
- **接续条件**：用户复核 2 场本地 HTML 体检卡后，进入 **F2（140 场开发集高代价典型失误选例器）**；`60` 场独立验收继续封存。

## 12 月 23 日轻量一号位赛后体检卡与双场录像桥接试点

- **范围与成果**：按[用户决定](decisions/2026-12-23-carry-checkup-and-replay-pilot.md)实现 `data/carry_checkup/`（四维体检规则 + 自包含中文 HTML/JSON 渲染器）、`sources/carry_replay_pilot.py`（带截断/版本门禁的离线录像桥接）、`workflow/carry_checkup.py` 与 `scripts/carry_checkup.py`（`demo` / `checkup` / `batch`），并登记至 `architecture.py` 与 `docs/architecture.md`。未改动 `007` 交付清单绑定文件与 `.venv` 锁定依赖。
- **证据与局限**：离线单测与架构/交付校验全过；20 场本地脱敏结算批量回测完整产出 HTML/JSON 报告；2 场授权录像实测为 Valve build `7046` / `7049`，锁定 6999 的 `gem-dota==0.10.0` 于 tick `3822` / `4448` 触发 `BufferReadError`，桥接器按证据边界返回 `decoder_incompatible`，未伪造时间线数据。
- **接续条件**：若需完整解出 build `7046` / `7049` 的 10 分钟补刀、精确出装秒数与 15–35 分钟阵亡窗口，需单独授权新建独立解析虚拟环境（不改动主 `.venv` / `pyproject.toml`）。

## 12 月 23 日目标用户实盘复盘与 F1–F3 权重校准

- **范围与成果**：结合目标用户近期 20 场 7.42a 天梯一号位公开结算统计与 7.42a 公开分段对照，在[计划 §7](development-plan-2026-10-30.md#2026-12-23-目标用户近期实盘复盘对-f1f3-的重心与权重校准)、[当前状态](current-status.md)与[学习笔记](../learning/docs/project-ml-notes.md#从目标用户-20-场实盘看指标代理偏差与非对称代价2026-12-23)中完成 F1–F3 研发重心与指标权重校准，并在[计划 §8](development-plan-2026-10-30.md#8-待办池不在当前里程碑执行)登记轻量赛后出装/BKB/加点体检卡及对局强度/英雄生态位分层候选项。本轮为纯文档与研发方向维护，不涉及代码逻辑、模型参数或冻结产物变更。
- **证据与局限**：统计源自 20 场脱敏聚合指标（单排 10 场 + 跨分段双排 10 场，均未触发逐秒录像解析，不含 10 分钟补刀与具体成装秒数；个人账号、场次与本地 JSON 仅保留于未跟踪路径，不进入仓库）。
- **接续条件**：继续按 F1 真人试读优先推进；轻量出装体检卡与 F3 真实录像桥接试点均须用户单独确认范围后再实施，60 场独立验收继续封存。

## 12 月 20 日代码收敛重构与开发前瞻治理

按[用户决定](decisions/2026-12-20-refactoring-and-roadmap-focus.md)完成：① 本地 `main` 快进合并 `006`（`db621c7`）并清理积压本地分支（3 个历史草稿保留 `archive/*` 标签）；② 历史机制 v2–v26 / 派生 v2–v17 收敛为 `mechanics_facts_history.py`、`mechanics_profiles_history.py`、`scripts/build_mechanics_history.py`、`tests/test_mechanics_history.py`，路线 A 9 个早期购买脚本合并为 `scripts/purchase_legacy_cli.py`；③ 活跃平铺模块子包化为 `data/decision_match/`、`workflow/decision_match/`、`data/wave/`，并在 `scripts/review_casebook.py` 新增标准库 `entrypoints` 子命令；④ 72 篇已结案历史过渡文档归档至 `docs/archive/history/` 并同步重写全库链接；⑤ 确立“合成沙盒封顶令”“反碎片化工程准则”与 **F1 真人试读 → F2 高确定性典型失误选例器 → F3 最小真实录像桥接试点**。数据口径、模型与 60 场封存状态未改变。公开维护版登记为 [007](acceptance/decision-progression-20261220-007/manifest.json)（`4872889`，148 份源码，11 条命令摘要不变）。

## 12 月 16 日复盘代码维护

按[用户决定](decisions/2026-12-16-debt-maintenance.md)分项维护，进度只见[计划 §7](development-plan-2026-10-30.md#7-状态表唯一进度来源)。[D1 普通练习和赛后账本](carry-integration.md#连续练习和跨题复习)已分开，160 个起点逐项核对，局限和下一步命令见[验证记录](validation-and-delivery.md#复盘代码维护验证)。

[D2 离线验据](carry-integration.md#怎样复核窗口结论)从主问题确认证据反查结论，保留原有主张和失败对照。可运行 `PYTHONPATH=src .venv/bin/python -m pytest tests/test_decision_match_proof.py`。验证范围限合成输入。

[D2、D3 联动反例](carry-integration.md#同时核对过程和结果)同时改写清营和最终结论，首次能进入完整报告。现按窗口核对行程与最早抵达，收款要求出手与命中可唯一归属。运行 `tests/test_decision_match_{proof,action_chain}.py`，独立变体和[两端对照](validation-and-delivery.md#复盘代码维护验证)已通过。仅对公开练习有效。

[D3 支援](carry-integration.md#按支援先后核对到场)分开核对到场、参战和实收，兼顾重试与同刻冲突。用 `tests/test_decision_match_support.py` 从两处支援题核对合成时序，实际录像归属仍无新增证据。

[D4 正补读数](carry-integration.md#核对正补读数)在已披露批次核对起始读数和事件。用 `tests/test_decision_match_counts.py` 检查同钟、乱序、缺值和跨生命段，维持单题首看边界。

[D5 估时与当前窗](carry-integration.md#从估时表回到原窗口)在桌面和触摸设备标明不同入口核对的时间。用 `tests/decision_match_browser.cjs` 配合专用浏览器复跑。原有估时、证据和窗口保持一致。

[D6 浏览器验证](carry-integration.md#浏览器验收)已把静态检查、缺端口跳过、发布实走分开。专用 Chrome 执行四项，实际视口回执和[复跑命令](validation-and-delivery.md#复盘代码维护验证)可复核。工作流权限受限，保留独立发布命令。Playwright 自动启动方式未经本机验证。

[Windows 公开发布测试](validation-and-delivery.md#复盘代码维护验证)已在专用端口由原生 Python 和 Node 实跑 4 项。Linux 的独立进程检查会在收集阶段发现归档耦合。复跑命令为 `py -3 -B tests/decision_cdp.py`。未扩大旧归档支持范围。

[D7 公开交付](carry-integration.md#复算已登记的公开交付)已从原提交在空目录核对 002 的 11 条命令和全部起点。使用校验器的 `--release 002 --recorded`，直接以工作区复算旧清单会暴露实际改动。后续登记见下文。

[D8 协议](carry-integration.md#核对六段协议)已对照八个节点、模拟时钟、窗口、目标、事件和 19 类未知说明。运行 `tests/test_decision_match_protocol.py` 及 D6 实走。页面与离线判定保留独立实现，真实语义仍待对应来源。

[003 维护版](acceptance/decision-progression-20261216-003/manifest.json) 固定 D1–D8 的实现。Windows 本机和 WSL 已按登记重算。可用 `scripts/verify_decision_delivery.py --release 003 --recorded` 复核历史副本。仅证明工程可重复，研究效果仍待验证。

[004 试包](acceptance/decision-progression-20261216-004/manifest.json)的 11 条命令通过，Windows 测试仍发现连接中止。修复后连续 3,000 次缺少来源的请求均收到 403，原票据仍可用。[005 维护版](acceptance/decision-progression-20261216-005/manifest.json)已在 Windows 和 WSL 从独立副本复算 11 条命令，复核 13、900、160 个起点，保留原有成绩。包内测试范围和完整工程分别见[维护验证](validation-and-delivery.md#复盘代码维护验证)。

[006 浏览器验收](acceptance/decision-progression-20261216-006/manifest.json) 修正一次滚动后的空白步骤栏截图。检查六个步骤按钮，单独遮住按钮会令测试失败。启动方式、可用题目与评估口径不变。执行 `python -B -S scripts/verify_decision_delivery.py` 核对当前版本。

## 12 月 15 日两步受限覆盖核验

[用户决定](decisions/2026-12-15-carry-public-progression.md)与[范围、分母、保留和下一项研究选择](carry-transition.md#一次受限的真实覆盖核验)。身份通过后另批的统计执行一次，结果只在本机按顺位与总计交付。[系统保护和合成验收](validation-and-delivery.md#一次性适配的验收边界)可供复核。已停止，不重跑、不扩样。另经单独决定核对过一次[首场准备清单](carry-motion.md#需要重新解析时的最小方案)，缺可继续核对的原生字段登记即停。未启动录像读取和双遍重解析。

## 12 月 15 日一号位六段练习

[跨平台补修](validation-and-delivery.md#公开命令在-windows-与-wsl-的复验)从原生 Windows 已能启动但无法复算合成覆盖的反例入手。使用[相同入口](carry-integration.md#沿一局从接线走到回守)，命令与三层交付由[标准库脚本](../tests/test_decision_public_delivery.py)检查。保留原始输出和档案读入边界。

[六段逐题总结](carry-integration.md#六段练习逐题核对)列 401 场从接线、一刀、整波、离路、支援到推进的入口、证据、单条件对照与退路。[事前核验](carry-integration.md#先锁问题再看结果) 74/116，低于同题全猜是 78/116。[赛后选例](carry-integration.md#赛后重点能找回多少参照)前五匹配 22/43，均匀 25/43。仅合成工程。[首次失败、实测、复算与恢复](validation-and-delivery.md#六段公开练习验收)，各组独立记数。

## 12 月 15 日六段预排

[2026-12-15 六段练习事前核对](carry-integration.md#六段练习的事前核对表)。固定 160 个决策起点和 31 个赛后参照，开发验收另记。

## 12 月 15 日独立反例与证据下界

[重复款、代次、代表段与争野秒桶](carry-transition.md#能证明到哪一步)在 `27f5696` 复现。[新分母](carry-transition.md#完整观察与足够证据)分开记录肯定、否定、未知和冲突，保留 [002 捕获](acceptance/decision-feasibility-synthetic-002.json)。[验收](validation-and-delivery.md#中心第二版证据验收)与[用户决定](decisions/2026-12-15-carry-public-progression.md)另列，未验证真实覆盖。

## 12 月 15 日一号位复盘证据和连续行为

| 阶段 | 成果与复核入口 | 局限和接续条件 |
|---|---|---|
| 证据关联 | [目标营、接线、断点与末帧](carry-transition.md#估时和接线如何核到同一对象)，含 900 个起点和截止时间正反例 | 估时只比可连续核到的首次目标营访问，不能恢复缺帧内走位 |
| 选例评价 | [逐题追溯和漏例](carry-transition.md#哪些片段没有进入前五)，[补充占位协议](validation-and-delivery.md#连续筛选的占位修正与独立回归设计) | 10/18 是开发参照召回，新增回归不计入原分数 |
| 验证准备 | [名单预登记](carry-transition.md#三场来源怎样提前锁定)、[逐项证据](carry-transition.md#十二条规则逐项还缺什么)、[金额和分母](carry-transition.md#收入为何对不上) | 合成 9000 玩家秒无法判定任何完整规则，当时[真实范围](carry-transition.md#真实前三场只读验证的授权提案)待决定，后续见本页[核验总结](#12-月-15-日两步受限覆盖核验) |
| 交互与交付 | [跨营练习路径](carry-integration.md#连续五分钟练习)、[独立浏览器与串行检查](validation-and-delivery.md#一号位证据与连续行为复验) | 浏览器模拟触控。没有检验实体手机或学习效果 |

## 12 月 15 日复盘中心集成

[#166 的审查与复验](carry-integration.md#组合验收记录)覆盖连续与单点练习。[操作结束后的反例](carry-transition.md#操作记录先结束时还能确认接线吗)补查线区边界、再次进营和迟到确认。[验收依据](validation-and-delivery.md#复盘中心集成复验)包括合成请求、浏览器和公开复算。原参照未重写，真实覆盖和学习效果仍待单独验证。[本轮决定](decisions/2026-12-15-review-center-integration.md) · [学习记录](../learning/docs/project-ml-notes.md#动作日志结束后还知道什么)

## 12 月 14 日连续决策与行为证据

| 阶段 | 可重做的结果 | 局限和接续条件 |
|---|---|---|
| 绑定原始事实 | [分趟、分营地、分时钟](carry-transition.md#行程怎样绑定到原始记录)，[原始名称与实体更新冲突](attack-arrival.md#从收到受伤事件到能够确认) | 来自合成轨迹及内存消息，缺原件或更新冲突时不能确认归属 |
| 连续五分钟 | [三场 900 秒](carry-transition.md#连续五分钟的决策和证据)，[四种方法及两轮误差](carry-transition.md#四种筛选方法怎样比较) | 开发者参照 10/18，遗漏对线和节奏，须独立找片验证 |
| 交互 | [六步练习、按秒定位、赛后来源与恢复](carry-integration.md#连续五分钟练习)，[本机浏览器复验与交付回执](validation-and-delivery.md#连续决策的工程复验) | 未验证实体手机或玩家学习效果 |
| 研究准备 | [七类方案和反事实反例](review-742a-study.md#连续复盘对下一种模型提出了什么要求)，[空输入与合成 9000 玩家秒](carry-transition.md#三场证据覆盖演练) | 真实逐例用途、人工核对及研究选择待用户决定。未执行 |

[本轮决定](decisions/2026-12-14-decision-center.md#连续决策阶段) · [学习记录](../learning/docs/project-ml-notes.md#连续五分钟里什么算一次判断) · [当前进度](development-plan-2026-10-30.md#7-状态表唯一进度来源)

## 12 月 14 日过渡期复盘中心

| 阶段 | 实际交付与证据 | 仍不能确认 |
|---|---|---|
| 起步和修复 | [旧 PR 审查与组合](carry-integration.md#组合验收记录)、[Gem 同包顺序](attack-arrival.md#原生包的六种先后关系)、[分类实收](review-q17.md#同起点的两档金币怎样核对)、[逐只归属](carry-transition.md#多人争夺同一只野怪)、[视野对照](review-742a-study.md#同一帧为什么会有两种最近距离) | 原生发次能否贯通真实事件 |
| 统一案例 | [决策的七类信息](decision-framework.md#一次决定的七类信息)与[13 项选择](carry-transition.md#当时知道多少) | 未选行动后果、正式角色 |
| 离线与接线 | [两次估时](carry-transition.md#两场过渡期练习)、[轨迹与后续兵群](carry-transition.md#什么才算清完又接线) | 真实路线可达性、撤退安全 |
| 每场筛选 | [去重及逐场验收](carry-transition.md#合成筛选验收)，[可再生成的证据](acceptance/decision-center-synthetic-001.json) | 真实逐场命中和英雄差异 |
| 玩家入口与验证 | [六步练习、浏览器、启动和恢复](carry-integration.md#打开一号位复盘中心) | 个人录像导入与玩家学习效果 |
| 研究复审 | [单项收入排序和九个对照](review-742a-study.md#短序列能否随局势改变路线排序)、[真实片段验证提案](carry-transition.md#如何检验真实片段的学习价值) | 没有新训练或独立验收 |

[分阶段十一问](../learning/docs/project-ml-notes.md#从复盘中心学会核对自己的判断) · [用户决定与实现选择](decisions/2026-12-14-decision-center.md) · [计划 §7 与交付记录](development-plan-2026-10-30.md#7-状态表唯一进度来源)

## 既有主题总结

12 月 14 日[多人争夺同一只野怪](carry-transition.md#多人争夺同一只野怪)复核敌方抢到、技能致死、同秒多笔及缺失引用。服务与浏览器共用合成反例，真实争夺覆盖未知。

12 月 14 日[#163、#164 组合验收](carry-integration.md#组合验收记录)登记保留的分支、提交、验收与历史兼容范围。[从出手核对到逐只实收](carry-transition.md#从出手核对到逐只实收)记录第七个合成片段和反例。[原生消息与归档审查](carry-motion.md#现有录像能核到哪一步)分开说明哪些字段可读、哪些已丢失、哪些只能另行核实。[授权边界](decisions/2026-12-14-attack-attribution.md) · [为什么同一输入不能恢复不同真值](../learning/docs/project-ml-notes.md#2026-12-14-两条不同的攻击为什么会留下同一行记录) [开局回调对照](attack-arrival.md#同一条受伤消息在两个入口有何不同)记录旧接口缺陷、合成转换验证和不改写旧产物的原因。

12 月 14 日[六个 PR 主线组合](carry-integration.md#组合验收记录)记录架构冲突、保留分支、文件树与工程验收。[进入营地后能核实什么](carry-transition.md#接近资源后能核对到哪一步)记录原 140 场匿名资源、伤害与入账的共同覆盖，同名歧义、[入账差异分组](carry-transition.md#金额差异集中在哪些观察条件)、复算和无法确认具体普攻的原因。[授权范围](decisions/2026-12-14-transition-resources.md) · [学习笔记](../learning/docs/project-ml-notes.md#2026-12-14-从入账倒查和从接触往后看)。增补[共同证据的覆盖上限](carry-transition.md#只核准金币能补齐多少间隔)，避免把同时缺多类证据的间隔重复计数。

12 月 13 日[从同一时刻分步复盘](carry-transition.md#从同一时刻分步复盘)记录五个独立合成片段、行为证据、窗口分母与浏览器验收，含死亡日志冲突、迟到回执和同一秒内不同来源时钟矛盾的反例。追加[行动证据检查](carry-transition.md#合成验收与恢复)，覆盖起点可见实体、进营地边界、操作与收入记录长短不同等情形。[#156](https://github.com/xrfc/dota2-timing/pull/156) 已合并，保留原分支。实际行为口径和学习效果尚未验证。

12 月 14 日在上述入口增补[野怪金币核对](carry-transition.md#野怪金币能归到哪一刀)。第六例对照可见资源、伤害、类别到账和目标归属。记录缺计数、同秒多目标、两笔入账与错配恢复的合成验收。

12 月 13 日[角色未知时的指定槽位观察](carry-transition.md#角色未知时还能追踪谁)记录身份、实体、时钟、合成反例和原 140 场匿名复算。420000 个玩家秒中 378793 个可定位。没有用槽位推断经济角色或行动。[上一轮组合复审 #155](https://github.com/xrfc/dota2-timing/pull/155)

12 月 13 日[原地图的窗末状态、正补和冷却](lane-decision-assessment.md#第二轮核查与兼容展示)、[目标兵生命记录终点](attack-arrival.md#生命记录终点能证明什么)与[四图书签](carry-integration.md#四图切换和刷新)记录第二轮核查、合成回归、真实浏览器验证与历史兼容范围。

12 月 13 日[一号位组合复审](carry-integration.md#本轮审查能验证到哪一步)登记适用范围、现有入口、工程验收和研究限制。[分方向配对 #154](https://github.com/xrfc/dota2-timing/pull/154)

12 月 13 日[按实际方向核对](wave-geometry.md#传播在哪些方向多答对了)登记样本、逐段配对、指标与使用限制。[八秒页距离与揭晓 #153](https://github.com/xrfc/dota2-timing/pull/153)

12 月 13 日[跨图关联缺失时的核验](carry-integration.md#跨图关联没有加载)说明问题范围、复现方法、修复和限制。

12 月 13 日[八秒页距离取整](lane-decision-assessment.md#两个距离显示相同为什么判断有远近)登记核对方法、适用范围与局限。[两种配对覆盖 #152](https://github.com/xrfc/dota2-timing/pull/152)

12 月 13 日[正补死亡包与伤害计分](carry-motion.md#伤害计分里有多少发也配上了正补死亡包)登记核对方法、适用范围与局限。[接线窗口核查 #151](https://github.com/xrfc/dota2-timing/pull/151)

12 月 13 日[接线缺证和完整窗](wave-geometry.md#静态距离能筛出较容易漏线的片段吗)登记核对方法、适用范围与局限。[中期视野与死亡证据 #150](https://github.com/xrfc/dota2-timing/pull/150)

12 月 13 日[短窗冲突和长窗死亡](review-q17.md#为什么二十秒无法核对而三十秒确认死亡)登记核对方法、适用范围与局限。

12 月 13 日[行为与后果的研究设计](review-742a-study.md#下一步怎样区分行动后果和建议)登记四个合成反例与新实验待定条件。[玩家学习评估](review-q17.md#怎样检验玩家是否学会)单列处理，未收集回答。

12 月 13 日[中期地图与视野](review-q17.md#当秒能看见和能定位的敌人)登记核对方法、适用范围与局限。[四图合成回归 #149](https://github.com/xrfc/dota2-timing/pull/149)

12 月 13 日[历史书签的案例切换](carry-integration.md#手工定位地图后浏览器切回旧例)登记核对方法、适用范围与局限。

12 月 16 日 D9 [三个独立地图入口的交付和揭晓](carry-integration.md#三个独立地图入口的交付和揭晓)。复核合成请求与响应，整波、出刀等用户揭晓后才取实况，攻击到达保留事后回看。原件和修订分开核验，未读真实档案。

12 月 13 日[四图合成回归](carry-integration.md#没有本机档案时怎样检查跨图浏览)登记核对方法、适用范围与局限。[八秒计数 #148](https://github.com/xrfc/dota2-timing/pull/148)

12 月 13 日[八秒窗末计数与伤害证据](lane-decision-assessment.md#窗末未存活与未检出的伤害)登记核对方法、适用范围与局限。[交汇方向取整 #147](https://github.com/xrfc/dota2-timing/pull/147)

12 月 13 日[交汇方向与约数](whole-wave-review.md#为什么显示约-425-仍然前推)登记核对方法、适用范围与局限。[增援进度门槛 #146](https://github.com/xrfc/dota2-timing/pull/146)

12 月 13 日[交汇时差](wave-geometry.md#交汇时间的差异来自哪里)登记核对方法、适用范围与局限。

12 月 13 日[前推所需进度](wave-geometry.md#前推需要多少己方增援进度)登记核对方法、适用范围与局限。[弹道编号核对 #145](https://github.com/xrfc/dota2-timing/pull/145)

12 月 13 日[弹道编号的证据](attack-arrival.md#同一弹道编号能否确认是哪次发射)登记核对方法、适用范围与局限。[一号位开发复审 #144](https://github.com/xrfc/dota2-timing/pull/144)

12 月 13 日[一号位开发复审](current-status.md#审查后的开发建议)列出可复验的开发结果及局限。[四图键盘操作 #143](https://github.com/xrfc/dota2-timing/pull/143)

12 月 13 日[四图键盘操作](carry-integration.md#用键盘逐步展开证据)登记核对方法、适用范围与局限。[公开汇总核验 #142](https://github.com/xrfc/dota2-timing/pull/142)

12 月 13 日[公开指标来源及文档核对](carry-integration.md#公开指标怎样对账)覆盖两组开发研究，各自复算。[位置和传播](wave-geometry.md#只靠位置能筛出多少前推)单列无实况提示、同段差异和待登记假设。

12 月 13 日[只用公开表复算开局](carry-integration.md#只用仓库内的公开表复核)登记核对方法、适用范围与局限。[Windows 四图入口 #141](https://github.com/xrfc/dota2-timing/pull/141)

12 月 13 日[Windows 四图入口](carry-integration.md#在-windows-打开四图复盘)登记核对方法、适用范围与局限。[过渡期四表核对 #140](https://github.com/xrfc/dota2-timing/pull/140)

12 月 13 日[仅用公开汇总核查过渡期](carry-transition.md#仅有公开表能核对到哪一步)核对相邻时间段、按阵营和分钟的分母，以及总数相符但段长矛盾的反例。[接线距离取整 #139](https://github.com/xrfc/dota2-timing/pull/139)

12 月 13 日[接线兵和交汇兵](whole-wave-review.md#青色圈为什么和交汇兵不同)登记核对方法、适用范围与局限。

12 月 13 日[接线距离的取整](whole-wave-review.md#预计接线的-950-和实况的-650)登记核对方法、适用范围与局限。[接线漏报核对 #138](https://github.com/xrfc/dota2-timing/pull/138)

12 月 13 日[原 140 场接线漏报](wave-geometry.md#本人会不会接到下一波)登记核对方法、适用范围与局限。[中期选例提示 #137](https://github.com/xrfc/dota2-timing/pull/137)

12 月 13 日[两档死亡证据与事前目录](review-q17.md#跨窗口原值与首页选择)涵盖真实协议的合成反例、公开分母和退回原版入口。下述示例选择保留为历史记录。

12 月 13 日[中期示例和收入归属](review-q17.md#同一示例的提示和未知走法的实收)登记核对方法、适用范围与局限。[原件路径核验 #136](https://github.com/xrfc/dota2-timing/pull/136)

12 月 13 日[补刀原件复核](carry-motion.md#预检和直接复算认哪些原件)登记核对方法、适用范围与局限。[整波补刀区间 #135](https://github.com/xrfc/dota2-timing/pull/135)

12 月 13 日[交汇前后的补刀](whole-wave-review.md#交汇前后各补到多少)登记核对方法、适用范围与局限。[四册核验 #134](https://github.com/xrfc/dota2-timing/pull/134)

12 月 13 日[四册离线核验](carry-integration.md#先查本机的四册资料)登记核对方法、适用范围与局限。[上阶段过渡期复核 #133](https://github.com/xrfc/dota2-timing/pull/133)

12 月 13 日[过渡期存活证据](carry-transition.md#可见和存活各需什么证据)登记核对方法、适用范围与局限。[攻击指令 #132](https://github.com/xrfc/dota2-timing/pull/132)

12 月 13 日[受令单位与实际出手](attack-arrival.md#怎样读攻击指令)登记核对方法、适用范围与局限。[接线与敌情 #131](https://github.com/xrfc/dota2-timing/pull/131)

12 月 13 日[接线前的时间与敌情](last-hit-window.md#接线前看得到哪些信息)登记核对方法、适用范围与局限。[跨图返回 #130](https://github.com/xrfc/dota2-timing/pull/130)

12 月 13 日[整波返回与换例](carry-integration.md#换例和筛选后怎样返回)登记核对方法、适用范围与局限。[本机复盘入口 #129](https://github.com/xrfc/dota2-timing/pull/129)

12 月 13 日[复盘命令核验](carry-integration.md#本机复盘先选哪个入口)分开查看、只读核对与另行生成。登记 CLI 解析和复验限制。[整波当量 #128](https://github.com/xrfc/dota2-timing/pull/128)

12 月 13 日[整波推线依据](whole-wave-review.md#为什么图上相差一只仍可能预计保持)登记显示精度、交汇方向与距离界限复核。[兵野定位 #127](https://github.com/xrfc/dota2-timing/pull/127)

12 月 13 日[兵野标记和同名伤害](whole-wave-review.md#怎样找疑似拉野的两只单位)登记原 355 段证据定位、缺失位置及局部图绘制检查。[四图示例 #126](https://github.com/xrfc/dota2-timing/pull/126)

12 月 13 日[四图示例](carry-integration.md#找一个能在四张图对上的例子)在原三段中按目录顺序选一段，记录事后选择的影响与回退方式。[八秒事件对照 #125](https://github.com/xrfc/dota2-timing/pull/125)

12 月 13 日[八秒事件与指定对手](lane-decision-assessment.md#伤害记录和施法记录各在数什么)交叉核对站位与判断册，复现归属缺口的合成边界。保留原评分。

12 月 12 日[复盘地图的浏览器后退](carry-integration.md#浏览器前进和后退时的案例)登记核对方法、适用范围与局限。[四图复盘 #123](https://github.com/xrfc/dota2-timing/pull/123)

12 月 12 日[四图复盘与同秒同兵往返](carry-integration.md#从八秒判断对照整波与同兵出刀)登记原四份发布资料、同秒与交汇窗口区别、访问顺序、往返核验和回退方式。

12 月 12 日[整秒选帧边界](lane-forecast.md#恰早六个时钟步时会怎样)用 51 项合成测试核对时间差和末秒完整性，原试跑分数保持不变。

12 月 12 日[逐兵核对十秒进度](wave-geometry.md#同一只兵的十秒进度)比较同一组内可加的均值与原按波计算的误差，列出双份复验与可见性边界。

12 月 12 日[公开交汇指标复算](wave-state-ablation.md#公开汇总可以复核哪些指标)记录分档权重、频率参照与配对门槛，未重建逐场分数。[八秒预期说明 #119](https://github.com/xrfc/dota2-timing/pull/119)

12 月 12 日[对线八秒预期与依据](lane-decision-assessment.md#预期标签和下面的依据怎样读)复核原有预期、缺证与实况显示，保留四种入口。[配对时间边界 #118](https://github.com/xrfc/dota2-timing/pull/118)

12 月 12 日[补刀配对的合成边界](carry-motion.md#哪些输入会改变唯一配对)覆盖时间戳与同刻消息的两条路径，保留原发布结果。[书签与筛选 #117](https://github.com/xrfc/dota2-timing/pull/117)

12 月 12 日[书签、筛选与迟到请求](carry-integration.md#换例和筛选后怎样返回)记录三层独立与跨图页面的选例和恢复验收。[Windows 入口 #116](https://github.com/xrfc/dota2-timing/pull/116)

12 月 12 日[Windows 启动器与旧页面识别](carry-integration.md#启动器如何识别旧地图)列出五层服务核对、失败提示和回退方式。[采样区间与时序展示 #115](https://github.com/xrfc/dota2-timing/pull/115)

12 月 12 日[两张地图上的时间与位置](carry-integration.md#采样区间和事件位置)核对独立、跨图和旧版入口，保留原评分。[增援身份 #114](https://github.com/xrfc/dota2-timing/pull/114)

12 月 12 日[决策时和事后的增援](wave-geometry.md#事前和事后看的是同一批兵吗)核对原始身份与中位数，列出两种选兵规则及视角限制。[复盘册的分步揭晓 #113](https://github.com/xrfc/dota2-timing/pull/113)

12 月 12 日[开发复盘册的两步揭晓与切例](review-q17.md#先看当时再分两步揭晓)记录原件校验、12444 项显示核对与原版回退。[前沿覆盖 #112](https://github.com/xrfc/dota2-timing/pull/112)

12 月 12 日[可见兵和代理附近的前沿](carry-transition.md#线上有兵离人还有多远)给出 84000 个阵营秒的缺证分解和复验办法。[逐帧读取 #111](https://github.com/xrfc/dota2-timing/pull/111)

12 月 12 日[过渡期逐帧快照与连续段](carry-transition.md#复用逐秒对象与错误段长)记录错误段长反例、合成穷举及旧结果复验。[传播终点 #110](https://github.com/xrfc/dota2-timing/pull/110)

12 月 12 日[传播终点与前推漏判](wave-geometry.md#前推漏判发生在什么时候)给出逐波终止分类、涉及场数与位移分解。回退使用原 140 场入口。[地图局部兵数 #109](https://github.com/xrfc/dota2-timing/pull/109)

12 月 12 日[局部可见兵数复核](whole-wave-review.md#地图上的兵数以哪里为准)按二维半径核对原发布画面，单列额外追踪的远兵。另见[逐波轨迹与确认时刻 #108](https://github.com/xrfc/dota2-timing/pull/108)。

12 月 12 日[交汇确认与轨迹统计](wave-geometry.md#预测何时停止录像何时确认)复验两个资料组的原输出，收紧直接调用时的错误处理。上一项[中期覆盖核查 #107](https://github.com/xrfc/dota2-timing/pull/107)。

12 月 12 日[中期走法与后果覆盖](review-q17.md#路线和后果分别缺了什么)分别核对 20、30 秒截断和死亡冲突，汇总不披露逐局记录。上一项[补刀配对与竞争 #106](https://github.com/xrfc/dota2-timing/pull/106)。

12 月 13 日[具体攻击和玩家正补归属](carry-motion.md#哪一发拿到了这只兵)用三组合成记录核对普通近战、多人发射与同索引不同代。公开交集和缺档数不变，尚无真实逐发归因率。

12 月 12 日[第四至六批的配对与竞争](carry-motion.md#从发射到伤害哪些记录能配上)核对 5184 发和其中 1440 发可计分记录。两个观察时刻的竞争净差为 60 发，不能直接解释为 60 发改变分组。[原件预检 #105](https://github.com/xrfc/dota2-timing/pull/105)

12 月 12 日[原件清点与时钟复核](carry-motion.md#复验与交接)检查 91 份原件。公开表和合成档案已核，原 30 场逐发复算仍缺档。上一项[跨图实况与书签 #104](https://github.com/xrfc/dota2-timing/pull/104)已合入。

12 月 12 日[跨图实况与书签复验](carry-integration.md#从整波往返同一只兵)核查本窗口揭示前的请求、失败重试与跨例切换。限定于已选开发案例。另见[交集计数 #103](https://github.com/xrfc/dota2-timing/pull/103)。

12 月 12 日[开局两个时间窗的计数交集](carry-case-links.md)复核 243 个共有点，保留 2 个缺证。八秒内增加的 11 刀均在原窗结束后才观察到，不能归因到目标兵。[前一阶段的身份沿用核查 #102](https://github.com/xrfc/dota2-timing/pull/102)

12 月 12 日[5、10、20 秒沿用诊断](carry-transition.md#能沿用上一次明确的人选多久)全部覆盖同一批 132 场的 326 段。三档分别增加 1539、2897、5177 个阵营秒。按能核对的段数计算，换人比例始终为 49 / 235。未改正式角色。[前置核查 PR #101](https://github.com/xrfc/dota2-timing/pull/101)

12 月 12 日[单候选的当秒位置和队友](carry-transition.md#一人达标时线上还有谁)核对 36159 个单候选阵营秒。3553 个候选人在路外，3236 个候选人和其他队友都在路上。原表全部 6804 个标量和新增 216 个交叉格通过独立复算。

12 月 12 日[从对线到中期的证据边界](carry-transition.md)核对原 140 场 10:00 至 14:59。42000 帧齐全，84000 个阵营秒中 38418 个能算开局角色代理，10316 个有合格前沿。未借用 15 分钟时的角色，未训练。[已合并 PR #100](https://github.com/xrfc/dota2-timing/pull/100)

12 月 12 日[同一局面四层对账](carry-case-links.md)覆盖原 491 段判断，45 段有同秒同兵窗口，3 段有同一决策时刻的到达分析，2 段目标同时属于该波登记兵群。核查结果仅用于揭晓后复盘。 [已合并 PR #99](https://github.com/xrfc/dota2-timing/pull/99)

12 月 12 日[发射前目标移动与竞争](carry-motion.md)复核 5184 发的计分覆盖率。原档案读取与时间隔离通过合成验证。真实运动方向待原开发档案。 [已合并 PR #98](https://github.com/xrfc/dota2-timing/pull/98)

12 月 12 日[兵线 V0.3](wave-geometry.md)分开核对原 140 场的 2268 次交汇与职业赛 30 场的 455 次交汇。简化传播漏掉中间带和偏敌方带的全部 521 次前推。未训练新模型。 [已合并 PR #97](https://github.com/xrfc/dota2-timing/pull/97)

12 月 12 日组合 #85–#95，核对原 88 个兵秒、三层导航、五张地图的启动检查及答卷导出边界。全库结果见对应交付记录。[范围与复验](carry-integration.md) [已合并 PR #96](https://github.com/xrfc/dota2-timing/pull/96)

12 月 12 日完成交汇六变量的 12 组五折消融，60 次开发拟合。位置与兵力差组合显示互补信息。两阵营相对传播参照的分类增益存在差异，概率改善差尚不确定。[阶段总结和零拟合复验](wave-state-ablation.md) · [完整结果](acceptance/wave-state-ablation-001.json)

12 月 12 日复算 #89、#90 七项历史预测界限，完成独立的 30 场整波开发试跑，交汇可评 455 段、到场可评 433 段。预定主候选未过门槛。[阶段总结、限制与复验](lane-forecast.md) · [完整汇总](acceptance/lane-forecast-pilot-001.json)

第六批完成 30 场开发、36 场独立验证。固定伤害证据和日志终点，比较三种发射时间。全体与核心代理均未达到采用条件。同一模拟刻出手与两秒内存在竞争的结果不同。[时钟、竞争与复算](carry-timing.md#第六批攻击时钟)

第五批完成 30 场开发、20 场独立验证。飘字偏低 1 点时，用日志与相邻包核对。新增 778 发验证配对，其中 170 发无其他来源竞争且只有一个候选提示。[归因与缺证审计](carry-timing.md#第五批远程伤害归因)

第四批在 30 场开发和 20 场新验证赛检验三时限概率校准。仅验证组总体达标，半秒高概率组未达标。严格伤害代理和正补死亡包分开报告。[第四批校准与命中证据](carry-timing.md#第四批校准与命中证据)

第三批 20 场中，半秒余血变化树在全部比赛优于沿用当前血量，三时限正补概率的顺序冲突从 1,185 降为零。远程时间校正通过的是死亡包代理，无法定位实际命中。[独立验证、支持量与复算方法](carry-timing.md#第三批独立比赛验证)

一号位补刀阶段完成 50 场新录像。验证组共 76,165 个候选时点，V6 在 17/20 场改善了 V5 的半秒正补 Brier，平均增益仍低于事前门槛。[六版模型和复验](carry-timing.md)

新录像的两个弹道终点因覆盖不足留在开发阶段。半秒线兵存活通过六场冻结验证，绝对概率校准仍待改进。[校准阶段记录](archive/history/projectile-flight-calibration.md)

前十分钟的 1,323 次验证场发射中，半血以上的兵只有 4 次确认在半秒内死亡，1 次缺证。冻结概率为 7.2%，实际比例最高为 1.4%。[时钟、计数及四档缺证范围](archive/history/projectile-flight-calibration.md#前十分钟的回顾核查)

一号位云端集成先验收三层地图、盲看答卷和抬手复核工具，原机逐例验收与玩家反馈分别登记。[范围和运行方法](attack-arrival.md#跨地图复盘与六例盲看)

12 月 11 日从原地够得着的 71 段追溯攻击时序。逐只兵对齐实况与条件到达时间，记录可核实的先后以及未能归因的来源。[阶段总结](attack-arrival.md)

一号位接线后，逐秒查看残血兵、本人射程、辅助和五个敌人的最后露头。覆盖原整波档案中接到兵线且补刀计数未增加的 516 段。[出刀复盘地图与判读依据](last-hit-window.md)

12 月 11 日，一号位复盘从一刀推进到一整波。140 场共有 2,727 段入选。可评分的交汇判断吻合 971/2,268，接线判断吻合 1,632/2,128，疑似拉野 355 段。[方法、覆盖、验证与接续](whole-wave-review.md)

12 月 11 日建立“一刀要不要帮打”的八秒录像自动核验。可逐条查看冻住的当秒判断、录像观察和缺证位置。[本阶段结果及复现](lane-decision-assessment.md)

12 月 11 日完成一号位复盘路线整理，核对两个现有地图的来源与时间范围，确认 10:00–14:59 缺少两者之间的复盘片段。一次早期案例反馈用于发现页面缺项。连续动作的读法见[主题总结](decision-framework.md#用一波兵复盘动作顺序)，执行顺序见[计划 §7](development-plan-2026-10-30.md#一号位按对局进程开发)。

[对线期补刀与协同换血的地图复盘](lane-trade-review.md)记录原 140 场前十分钟的来源、选例条件、覆盖、地图验证和本地入口。

12 月 10 日全量地图复盘册补回敌方五人的历史视野与一塔信息。玩家可从本场已知事实判断继续吃兵的暴露风险。[证据、验证与局限](review-q17.md#敌方最后露头与一塔附近的兵线)

12 月 10 日按本场、本阵营、决策秒预制全量地图复盘册。逐段核对六秒走法和六项实际后果，沿用原开发人口。浏览器验收与真人试读分开记录。[范围、核验与恢复](review-q17.md#全部开发比赛的地图复盘册)

12 月 10 日八例玩家试读恢复 7.42a/build 6999 的本场决策秒地图。八例共 381 个本人、队友、可见敌人与兵线标记，与原答、评分和实际后果分别绑定。[地图版入口与证据](review-q17.md#八例决策秒地图)

12 月 10 日从原 140 场开发报告冻结 8 场各一例、四项量表和逐例风险解释门槛。只在本机保存锁定的原话。准备阶段与真人理解评分分别记录。[覆盖与主持说明](review-q17.md#八例玩家试读主持说明)

12 月 10 日完成野怪正值金额与营地距离核查。覆盖 2074 个时点，逐场剔除会改变残差差值的方向。原路线识别率在近组较高，冻结五折结果，真实拟合 0 次。[阶段总结、局限及命令](review-camp-distance.md)

12 月 10 日[原路线设计](development-plan-2026-10-30.md#post-q18-roadmap)列明金额诊断的适用范围和两项停止条件。12 月 14 日按[旧 PR 审查范围](decisions/2026-12-14-open-pull-requests.md)对照原聚合回执与后续诊断，保留失败证据和未启动项。

12 月 10 日 Q18 正式开发完成原五个外折，15 次内折发生树和 5 次系数拟合全部记入唯一账本。发生概率更准，野怪收入未通过开发门槛，转野正值尾部仍受固定金额限制。最终拟合 0 次，60 场继续封存。[本阶段总结与零拟合复验](review-neutral-occurrence-plan.md#2026-12-10-正式开发实验) · [预检](acceptance/review-q18-preflight-20261210.json) · [完整开发汇总](acceptance/review-q18-20261210.json)

12 月 10 日 Q18 核对一个外折的逐键来源，并以合成数据演练概率与金币配对、20 个拟合位置及三项收入否决条件。真实拟合 0 次。[结论、局限与复验](review-neutral-occurrence-plan.md#2026-12-10-方案审查与合成验证)

12 月 16 日 D10 [旧版接口验证](review-study-recovery.md#冻结调用与合成接口检查)。合成检查覆盖七个返回值、加载后再核、合成实体归属与坐标。冻结来源保持原摘要。实际录像或模型兼容性暂无新增结论。

12月9日 AD5 完成公开 Gem 发行包与冻结目录的逐文件比对，新版准备已接入只读预检。[来源、操作与证据范围](review-study-recovery.md#ad5-固定解析环境的重建与预检)

12月9日 AD4 使用合成中断核验开发准备、Q17 拟合扣费与一次验收消费。[状态转换与复验](review-study-recovery.md)

12 月 16 日 D11 [计划状态和文档导航](development-plan-2026-10-30.md#2026-12-16-计划状态和文档导航维护)已补历史替代记录并检查维护文档的站内链接。覆盖范围与例外见[复验说明](validation-and-delivery.md#文档导航复验)。

[11个PR的合并审查与架构债](integration-review-2026-12-09.md)记录12月9日组合范围和架构复验。下文保留12月1–2日各主题当时的合并状态。

本页汇总阶段总结与证据入口，供回顾和交接；当前任务顺序仍只在[计划§7](development-plan-2026-10-30.md#7-状态表唯一进度来源)维护。每个阶段收尾时更新原主题文档的总结，并在本页登记；不按会话重复创建状态页。用户要求见[阶段总结决定](decisions/2026-12-01-stage-summaries.md)。

## 阶段总结应覆盖什么

沿用[交付标准与模板](validation-and-delivery.md#阶段总结模板)：目标与授权、数据/版本范围、实际交付、验证与证据、局限/未决、复现入口、决定/学习点、下一步。没有涉及模型或真实数据的阶段写明不适用及理由；涉及数据或模型时说明当前口径、选择理由、局限和备选。

实施、自动验收、实际使用验收、合并和研究能力分别记录。必要验收未做时，阶段写“实现完成／验收待补”，并给出待做动作；文档齐全和测试数量都不能替代实际验证。暂停或未完成的阶段也须留总结，说明已做到哪里和接续条件。

## 近期阶段覆盖核查（2026-12-01至12-02）

检查对象为已合入main的#63–#66、已完成的3场6999回归，以及尚未合并的[事实报告#67](https://github.com/xrfc/dota2-timing/pull/67)。#67按固定提交`cdc6b61e3079d2be439b9ad75a4518af398a1112`读取；它的实现和文档尚不属于main。机制复核随后扩展到第7批，当前累计427条已审阅、未审阅0，固定提交和各批历史计数见下表。以下为文档核查快照，不是新的执行排期。

| 阶段 | 总结与验证入口 | 文档覆盖和剩余工作 |
|---|---|---|
| 五项工程证据组合，#63含#58–#62 | [组合总结](archive/history/evidence-integration-20261201.md) · [验收](acceptance/evidence-integration-20261201.json) | 目标、五项范围、保留历史方式、测试/来源核验、能力边界和后续均有记录；已合并 |
| 7.42a独立来源与差异，#64 | [主题总结](patch742a-source-delta.md) · [验收](acceptance/patch742a-source-delta-20261201.json) | 固定来源、覆盖人口、API版本缺口、差异、命令和测试完整；旧“回归待做”语句已标为阶段历史；已合并 |
| 7.42a机制来源连续性，#65 | [主题总结](patch742a-mechanics-continuity.md) · [验收](acceptance/patch742a-mechanics-20261201.json) | 3292行、2069复用候选/427工程复核、旧裁定/14行条件、严格读取与限制清楚；已合并，机制正式准入仍关闭 |
| 上游7.42地图补缺，#66 | [主题总结](map742-upstream-supplement.md) · [验收](acceptance/map742-upstream-20261201.json) · [65/66组合](acceptance/patch742a-integration-20261201.json) | 来源、对账、8350高度差、格网/营地解释和未证机制完整；已合并，原生树ID兼容不扩大 |
| 3场7.42a/6999工程回归 | [独立阶段总结](archive/history/replay742a-regression.md) · [可分发摘要](acceptance/replay742a-regression-20261201.json) | 本次补齐：此前预算与结果分散在决定、计划和本地报告；现在集中记录筛选/排除、累计用量、时钟诊断、覆盖缺口与复核入口；采集已结束 |
| 7.42a离线事实报告，#67 | [固定版本文档](https://github.com/xrfc/dota2-timing/blob/cdc6b61e3079d2be439b9ad75a4518af398a1112/docs/replay-fact-report.md) · [固定验收摘要](https://github.com/xrfc/dota2-timing/blob/cdc6b61e3079d2be439b9ad75a4518af398a1112/docs/acceptance/replay-facts-browser-20261201.json) | r2实现、全量自动检查和真实Windows Chrome验收完成：262项交互断言、22张截图、8张助手视觉核对，修复窄屏溢出与刻度过小；3份事实JSON不变。PR未合并，不冒称用户人工体验完成 |
| 首批41条机制证据审阅 | [阶段总结](patch742a-mechanics-continuity.md#2026-12-01阶段总结首批41条证据审阅) · [摘要](acceptance/patch742a-mechanics-batch1-20261201.json) | 18条来源差异解释、22条范围缩窄建议、1条力丸背刺保留阻断；只读证据阶段已完成，后续严格消费者见下行；原427队列与正式准入不变 |
| 首批41条机制审阅严格复验，#69 | [严格接口阶段总结](https://github.com/xrfc/dota2-timing/blob/40faea55b145270a7b7720575f0745d66b057aad/docs/mechanics-review-consumer.md) · [固定验收](https://github.com/xrfc/dota2-timing/blob/40faea55b145270a7b7720575f0745d66b057aad/docs/acceptance/mechanics-review-consumer-20261202.json) | 已发布r1并完成1732来源/生产者复验、41行独立对账、137项真实Chrome检查和全量回归；原427条队列及正式准入不变，PR未合并 |
| 第二批21条冷却/耗魔参数证据，#70 | [第二批参数阶段总结](https://github.com/xrfc/dota2-timing/blob/7836c51723e6452b5789d16bbd887fd2de77e55a/docs/mechanics-parameter-review.md) · [固定验收](https://github.com/xrfc/dota2-timing/blob/7836c51723e6452b5789d16bbd887fd2de77e55a/docs/acceptance/mechanics-parameter-review-20261202.json) | 6技能的官方说明、24完整双语API对象和12完整KV定义完成数值对账；实际发布/严格读回、独立审计和全量验收通过。与首批41条无重叠，累计审阅62条，原427工程队列及正式准入不变；PR未合并 |
| 第三批20条直接参数审阅包，#71 | [第三批固定包总结](https://github.com/xrfc/dota2-timing/blob/d97174cc16958c217d922716c071af46eec548a8/docs/mechanics-review-packet.md) · [固定验收](https://github.com/xrfc/dota2-timing/blob/d97174cc16958c217d922716c071af46eec548a8/docs/acceptance/mechanics-review-packet-20261202.json) | 8主体20行，30完整API对象、16KV定义、9条直接说明；1726文件完整复验、独立审计与全量验收通过。保留成长项API覆盖缺口及单条冰眼旧引文冲突，累计覆盖82条；原427生效队列不变，PR未合并 |
| 第四批27条范围/伤害/移速审阅包，#71接续 | [第四批固定包总结](https://github.com/xrfc/dota2-timing/blob/c579221a170d6997cff867b7a1f9f6cd09c24c45/docs/mechanics-review-packet-batch4.md) · [第四批验收](https://github.com/xrfc/dota2-timing/blob/c579221a170d6997cff867b7a1f9f6cd09c24c45/docs/acceptance/mechanics-review-packet-batch4-20261202.json) | 7主体27行，28完整API对象、14KV定义、7条说明；44数值差异（含8添加/8删除）及1文本变化。双包完整复验、独立审阅与全量验收通过；保留条件、两条历史措辞冲突和旧补丁批准边界。累计覆盖109条、尚余318条，原427队列不变；沿用同PR验证器，第三批包不改，PR未合并 |
| 第5批79条完整来源变化，#71接续 | [逐行总结](https://github.com/xrfc/dota2-timing/blob/f10b46048a6d195264fe4ea24167d90af88f7be5/docs/reviews/patch742a-completion-batch5-20261202.md) · [全部复核阶段总结](https://github.com/xrfc/dota2-timing/blob/f10b46048a6d195264fe4ea24167d90af88f7be5/docs/mechanics-review-completion.md) · [固定验收](https://github.com/xrfc/dota2-timing/blob/f10b46048a6d195264fe4ea24167d90af88f7be5/docs/acceptance/mechanics-review-completion-20261202.json) | 24主体79行，50来源变化／12作用域上下文／17缺口；完整来源、逐行条件、原阻断及下一动作分别留存。累计覆盖188／未审阅239。三包独立审计、五包CLI及全量通过；原427生效队列不变，PR未合并 |
| 第6批142条英雄与天赋作用域，#71接续 | [逐行总结](https://github.com/xrfc/dota2-timing/blob/f10b46048a6d195264fe4ea24167d90af88f7be5/docs/reviews/patch742a-completion-batch6-20261202.md) · [全部复核阶段总结](https://github.com/xrfc/dota2-timing/blob/f10b46048a6d195264fe4ea24167d90af88f7be5/docs/mechanics-review-completion.md) · [固定验收](https://github.com/xrfc/dota2-timing/blob/f10b46048a6d195264fe4ea24167d90af88f7be5/docs/acceptance/mechanics-review-completion-20261202.json) | 50主体142行，136作用域上下文／6缺口；完整来源、逐行条件、原阻断及下一动作分别留存。累计覆盖330／未审阅97。三包独立审计、五包CLI及全量通过；原427生效队列不变，PR未合并 |
| 第7批97条反射、复制与工程依赖，#71接续 | [逐行总结](https://github.com/xrfc/dota2-timing/blob/f10b46048a6d195264fe4ea24167d90af88f7be5/docs/reviews/patch742a-completion-batch7-20261202.md) · [全部复核阶段总结](https://github.com/xrfc/dota2-timing/blob/f10b46048a6d195264fe4ea24167d90af88f7be5/docs/mechanics-review-completion.md) · [固定验收](https://github.com/xrfc/dota2-timing/blob/f10b46048a6d195264fe4ea24167d90af88f7be5/docs/acceptance/mechanics-review-completion-20261202.json) | 30主体97行，3来源变化／68作用域上下文／26缺口；完整来源、逐行条件、原阻断及下一动作分别留存。累计覆盖427／未审阅0；第7批使用仅修正字段名文字的r2。三包独立审计、五包CLI及全量通过；原427生效队列不变，PR未合并 |
| 优先补证及前批遗留，#72 | [机制补证阶段总结](https://github.com/xrfc/dota2-timing/blob/2f1266500cea3b3dad48e483996a851f5454ed8f/docs/mechanics-followup.md) · [41主体与63对照](https://github.com/xrfc/dota2-timing/blob/2f1266500cea3b3dad48e483996a851f5454ed8f/docs/reviews/mechanics-followup-20261202.md) · [固定验收](https://github.com/xrfc/dota2-timing/blob/2f1266500cea3b3dad48e483996a851f5454ed8f/docs/acceptance/mechanics-followup-20261202.json) | 49优先缺口＋前四批48遗留＝97行/41主体；全109筛查的其余61行不视为通过。1591主体引用、63未执行对照、1739文件CLI、95专项及4504项pytest等全量通过，10117文件无漂移。PA字段/Open Wounds时长等勘误作为新记录；候选未自动应用，身份/反射/运行缺口保留，PR未合并 |

共同授权入口为[7.42a开发决定](decisions/2026-12-01-patch742a-development.md)，学习记录在[项目笔记](../learning/docs/project-ml-notes.md)。原六阶段及补入的九步机制阶段均有上述八类信息；本次对回归文档补齐后，不再依赖聊天回忆预算和结果。事实报告现已有真实浏览器操作与截图证据；新增首批41条只读机制审阅及后续严格消费者，均有独立阶段证据；第5–7批接续完成318条后累计覆盖427条、未审阅0；本轮53来源变化、216上下文、49明确缺口，见[49条优先补证清单](https://github.com/xrfc/dota2-timing/blob/f10b46048a6d195264fe4ea24167d90af88f7be5/knowledge/mechanics/reviews/patch742a-completion-20261202/followups-r2.json)。覆盖闭合不改变正式准入，所有原阻断保留。

## 本次发现与维护结果

| 维度 | 核查结论 | 处理 |
|---|---|---|
| 技术记录与来源 | 最近主题有明确版本、输入、产物、数值和局限，较完整 | 保留原主题和固定验收，不重写历史结果 |
| 阶段可查找性 | 原索引分散，3场回归缺独立总结 | 建立本索引，补回归主题与可分发摘要 |
| 当前流程一致性 | 部分指南仍指旧roadmap、main单分支和逐次推送许可 | 统一到计划§7及U135；共享工作区按实际冲突协调 |
| 完成状态 | 自动检查、实际UI验收、PR合并容易被一个“完成”覆盖 | 明确#67自动及真实浏览器验收通过、PR未合并；首批机制证据准备和严格消费者已分别验收，正式准入未改变 |
| 自动文档检查 | 已有索引/文件链接检查 | 不验证锚点、外部URL、本地忽略目录是否齐备，也不判断正文事实；须配合内容核查 |
| 新机器复现 | 原录像、报告和冻结模型不随Git分发 | 公开摘要可审阅；实际重建仍需本地来源、固定环境和历史Git对象，未声称干净克隆即可复现 |

首次语义核查覆盖近期六阶段与当前协作/交付入口，后续补入首批机制证据、严格接口及第二至七批来源与机制核验及优先补证；更早阶段仅检查总结入口存在，未逐份重审全部历史结论。不使用文件数量或链接通过率推算“文档完成百分比”。

本次文档维护验证：43项文档链接、架构和冻结入口检查通过，`git diff --check`通过；回归原总结及15项引用、固定compat清单摘要复验通过。上述为首次纯文档验证；随后#67在其独立功能分支完成r2全量和真实浏览器验收，本分支只按固定提交更新摘要。41条机制证据只读复验未改生产标签。交付采用独立文档主题PR，合并仍按U135；严格生产接口已另行验收，接续本批外工程项；具体排期见计划§7。

## 更早阶段的回顾入口

| 阶段 | 主入口 | 阅读边界 |
|---|---|---|
| 2026-11-28研究、B5、M1与27个PR集成 | [阶段收尾](archive/history/integration-closeout-2026-11-28.md) | 原337场已评分，26来源冻结；完整PR清单和实际冲突保留 |
| 2026-11-27六轮7.42适配与架构复核 | [阶段总结](archive/history/development-review-2026-11-27.md) | 日期快照内的未合并/下一步按当时解释，当前状态读计划§7 |
| U191行动后果研究 | [研究结果](archive/history/outcome-autotrain.md) | 独立评分与因果收益边界分别记录 |
| B5复盘、评分器与营地条件 | [B5评分器](archive/history/b5-decision-scoring.md) · [营地条件](archive/history/b5-camp-conditions.md) | 实现、案例与真实玩家反馈分开，未完成反馈保留 |
| 行动模型迁移M1 | [M1契约与纯推理](action-model-m1.md) | M2–M4尚未完成，真实兼容矩阵为空 |
| 早期路线A与MK | [历史阶段记录](archive/history/plan-history.md) · [M1数据卡](m1-data-card.md) · [M2结果](m2-results.md) · [M2b结果](m2b-results.md) · [机制维护](archive/history/knowledge-maintenance.md) | 作为历史入口保留，本次不认证所有旧阶段均已满足现行总结模板 |

2026-12-02第二批登记：本阶段文档分支串行全量4409项pytest、22项unittest及Ruff/格式/Node通过，10110文件前后无漂移。随后只补最终排期和验收文字，生产源码与资产未改；这些检查不包含#70独立分支的113项新测试，不将两分支通过数累加。

2026-12-02第三批登记：本阶段文档分支串行4409项pytest、22项unittest及Ruff/格式/Node再次通过，10110文件无漂移；随后只补本条验收文字。#71的4520项pytest和1726文件复验在其独立分支完成，不将不同分支计数累加或称为组合验收。

2026-12-02第四批登记：本阶段文档分支串行4409项pytest、22项unittest及Ruff/格式/Node通过，10110文件无漂移；192.587秒。随后仅补本条验收文字，生产源码与资产未改。#71第三、四批当前4570项pytest及双包1728／1727文件复验在其功能分支完成，不将不同分支结果相加或称为组合验收。

2026-12-02全部队列登记：本阶段文档分支串行全量4409项pytest、22项unittest及Ruff／格式／Node通过，10110文件无漂移，190.802秒。随后仅补本条验收文字并重查文档链接。#71固定提交`f10b46048a6d195264fe4ea24167d90af88f7be5`的4632项pytest及第3–7批五包完整复验在其功能分支完成；两个分支的测试数不相加，不称为未合并PR的组合验收。

当前补证阶段：[PR #72](https://github.com/xrfc/dota2-timing/pull/72)从main独立完成97行静态补证与63个最小对照准备，完整原行、候选和全部门禁保留。前序427条审阅覆盖仍为427／0，但49条优先缺口并未据此全部解决。下一阶段准备候选事实修订审查，并在可核验目标版本环境中按对照取证；具体限制见[机制补证阶段总结](https://github.com/xrfc/dota2-timing/blob/2f1266500cea3b3dad48e483996a851f5454ed8f/docs/mechanics-followup.md)。

2026-12-02优先补证登记：本阶段文档分支串行全量4409项pytest、22项unittest及Ruff／格式／Node通过，10110文件无漂移，190.472秒。随后仅补本条验收文字并复查链接。#72固定提交`2f1266500cea3b3dad48e483996a851f5454ed8f`的4504项pytest、1739文件复验和95专项在其功能分支完成；不能相加或称为未合并PR的组合验收。
