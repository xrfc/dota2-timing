# Dota 2 离线分析与机器学习实践

**[一号位这局最值得回看的决定](learning/exercises/carry-focus.html#pace-a-all)**　用 10–25 分钟的一条连续路线，挑出一至三处有依据的取舍。先试[步行已晚要不要交 TP](learning/exercises/carry-focus.html#pace-a-660-pause)，再比[两段同样长的战后等待](docs/carry-focus.md#什么时候该恢复发育)。公开页只用构造题。[使用说明](docs/carry-focus.md) · [复验](docs/validation-and-delivery.md#一号位关键决定复验)

**[打完这波，还能再留两秒吗？](learning/exercises/carry-recovery.html#exercise-a-870-876-pause)**　先看队友、塔压和下一波兵，切换直走与绕行，再揭晓构造练习中的走法、首次命中和收款时刻。[三个构造对照](docs/carry-recovery.md) · [复验](docs/validation-and-delivery.md#交战后恢复发育复验)

**[两笔收入之间，时间去了哪里？](learning/exercises/carry-pace.html)**　沿同一名一号位看支援、离场、收线、转野、换区、交接和回防。点选实收间隔，分开核对实际任务、重新出手和下一笔到账。先试[两段同为 20 秒的路线](learning/exercises/carry-pace.html#exercise-a-800)。[阅读说明](docs/carry-pace.md)

**[接线人撤走，值得交 TP 回防吗？](learning/exercises/carry-defense.html)**　走回去已经晚了。逐座检查落点和余程，看看换人接手、对侧换塔或继续打野的条件。先选再揭晓相符轨迹、到位和本人收款。[时间与判断依据](docs/carry-defense.md)

**[换区打野后，下一波线谁来接？](learning/exercises/carry-relay.html)**　从一号位的视角，比较再打一组、现在回线和让队友接线。逐秒看队友转身时自己还来不来得及补位，核对本人后续实收。[复盘方法](docs/carry-relay.md) · [构造练习复验](docs/validation-and-delivery.md#换区接线复验)

**[打完架，等兵推塔、清线再走还是转野？](learning/exercises/carry-routes.html)**　同一秒比较三条路，到塔外要等多久、收兵能否缓解塔压、转野后退路怎样。可以逐秒重选，再看本人命中和实际入账。[三题对照](docs/carry-routes.md) · [离线复验](docs/validation-and-delivery.md#战后选路复验)

**[到场后，什么时候该停追？](learning/exercises/carry-exit.html)**　沿一号位的支援路线继续。先选追击、掩护、转塔或回去发育，再看最后交手、暂时脱离和下一笔实收。[怎么判断](docs/carry-exit.md) · [离线复验](docs/validation-and-delivery.md#到场和退出交战复验)

**[队友接战，还要再收一波吗？](learning/exercises/carry-response.html)**　先对比立即支援和再等两秒，再检查第一次碰兵时的位移、预计到场时间、队友承压和地图目标。离线页有五个独立构造的对照情景。[判断依据与边界](docs/carry-response.md) · [复验](docs/validation-and-delivery.md#支援时机复验)

**[从对线末期跟到中期](learning/exercises/carry-journey.html)**　先在第 2 段试选下一站，再到“全程路线”看换区、回补与支援前后的收款。构造练习可以离线操作。[角色核对和每次改道的依据](docs/carry-journey.md) · [复验方法](docs/validation-and-delivery.md#连续路线复验)。

**[一号位发育路线与支援](learning/exercises/carry-macro.html)**　直接打开离线页。先切换 20 秒和 30 秒，再看“野怪收入”。原 140 场开发组里，180 个朝营地走的起点有 51 个随后 30 秒没有野怪收入。贴线后也可能刷到野。用[刷钱或支援](learning/exercises/carry-macro.html#choice)对照继续收线、顺路刷野和立即靠近队友的前提。[真实录像复盘说明](docs/carry-macro.md)分开记录单场匿名解析和一号位代理汇总。单场文件不随仓库分发。

**[一号位复盘中心](docs/carry-integration.md#沿一局从接线走到回守)** 从同一局的第一波兵练到后期回守。先做判断和估时，再看操作、结果与事件依据。也可主动打开赛后重点或本场总结。四个公开入口都用合成场景，不需要录像，不保存作答。当前未提供个人录像导入或实时辅助。

本工作站可双击 [Windows 启动器](scripts/open_review_center.cmd)，在打开的本机页面点“按对局进程”。使用下方固定端口时，在仓库根目录运行

```bash
PYTHONPATH=src .venv/bin/python scripts/review_casebook.py center --port 18773
```

只有源码时也能用[系统 Python 或 Windows PowerShell 启动](docs/carry-integration.md#沿一局从接线走到回守)。打开[按对局进程](http://127.0.0.1:18773/match/)，走完 [401 场六段练习](docs/carry-integration.md#六段练习逐题核对)。换 402 场只改一个前提，试 403 场的缺证与空场，最后在 410 场看回守。十场共 160 个起点，另有 03:08 的支援和 35:40 的整波。[复算与对照](docs/carry-integration.md#先锁问题再看结果)保留了预判和选例未胜过简单办法的结果。

**[010 交汇后的这一刀](docs/carry-integration.md#交汇后的这一刀)**　401 场 00:46，揭晓后点“核对交汇后的出刀”。原题能确认收到了 38 金，无法查出哪一发致死。点“查看对应练习”，在独立副本中从指令、前摇、发射追到命中、扣血、正补和收款。把确认时刻往回调一步，试一次“本步自测”。

**[009 从拉野到收款](docs/carry-integration.md#从拉野到收款)**　选 401 场 00:46，揭晓实况后点“核对整波经过”。同一只兵单独一行，上一批和下一批分开。试着把截止调到 20 秒，再跳到下一条确认。切换 408 场，看看为什么同样收到 38 金，前面却连不上。

**[008 跨场练习](docs/carry-integration.md#跨场练习与赛后查证)**　进入[另外 24 场合成对局](http://127.0.0.1:18773/transfer/)。先练 501 场 00:18 的接线，切到 508 场比较 00:41 和 00:42 的收款依据。做完打开 511 场的“本场总结”，从分题复习找回没进前五的 19:00 支援风险。时间估计和分题复习都没通过预设的跨场检查，默认保留原顺序。

只想看一个具体错例，可以直接打开[兵线交汇与站位对照图](learning/exercises/transfer-waves.html)。在 502 场把假设距离调到 500，再加 1 单位。此页含答案，随仓库单独提供。[看图方法](docs/carry-integration.md#对照整波的交汇与站位)

原有三场连续练习和两场 13 个单点仍可独立操作。

**[007 的预判与分题复习](docs/carry-integration.md#先猜结果再改等待时间)**　试 401 场 19:00 支援，先猜能否参战，再拖动等待时间。从 7 秒改到 8 秒，看传送估计怎样越过截止点。对照 405 场 38:10 的撤离，估时有余也会失败。做完再点“本场总结”，比较原顺序与分题复习。

在仓库根运行 `.venv/bin/python -B -S scripts/verify_decision_delivery.py --release 010 --recorded`，从本机登记提交 `33ace6ef` 提取文件，在空目录核对[公开副本、22 条命令和全部起点](docs/carry-integration.md#复算已登记的公开交付)。加 `--bundle dota-review-public-010.zip` 可导出[独立包](docs/validation-and-delivery.md#出刀复盘验收)。解压后先读 `START.txt`。三份离线报告都含答案。`ATTACKS.html` 可对照 68 道原题和 42 道出刀练习，`WAVES.html` 可复查整波经过，`REPORT.html` 可看跨场结果。

[维护版 006](docs/acceptance/decision-progression-20261216-006/manifest.json) 逐题隔离相邻后果，[从原始事件核对行程与收款](docs/carry-integration.md#同时核对过程和结果)，区分[当前窗口和 30 秒估时对照](docs/carry-integration.md#从估时表回到原窗口)。

打开[连续五分钟](http://127.0.0.1:18773/continuous/)，选择 301 场，拖到 10:13 后点“定位”，自己估清野和回程时间。再从 13:10 看同一营地的两次进出。也可回到[单点练习](http://127.0.0.1:18773/)比较 201 场的 11:55 和 13:05。[操作与恢复](docs/carry-integration.md#连续五分钟练习) · [片段筛选对照](docs/carry-transition.md#四种筛选方法怎样比较) · [真实验证准备](docs/carry-transition.md#三场证据覆盖演练) · [模型能判断什么](docs/review-742a-study.md#短序列能否随局势改变路线排序)

想检查估时对应哪一站，可在 301 场选 [12:26 的两座营地](docs/carry-transition.md#估时和接线如何核到同一对象)。填清野 6 秒、回程 4 秒。看完操作与结果，点开估时表中的入营时刻，对照地图和事件里的营地号。另见[八个未进前五的例子](docs/carry-transition.md#哪些片段没有进入前五)。

**[本机复盘先选哪个入口](docs/carry-integration.md#本机复盘先选哪个入口)**　开局可从四图示例看同一只兵，中期用分步复盘册。只有公开仓库时，可直接[复核交汇指标](docs/wave-state-ablation.md#公开汇总可以复核哪些指标)。

主线为一号位赛后决策复盘。开局研究把下一波交汇、接线和出刀时序分别核对，再通过地图返回同一只兵。原 140 场开发资料与另选的 30 场职业赛分开，原 60 场独立验收继续封存。

[项目审查和开发建议](docs/current-status.md#审查后的开发建议) · [本工作站四图复盘](docs/carry-integration.md#在-windows-打开四图复盘) · [仅用公开表复算](docs/carry-integration.md#只用仓库内的公开表复核)

| 想了解的问题 | 从这里开始 |
|---|---|
| 下一波会在哪里相遇 | [预测与参照](docs/lane-forecast.md) · [六变量与阵营差异](docs/wave-state-ablation.md) · [回收和前推误判](docs/wave-geometry.md) |
| 现在出刀是否赶得上 | [整波](docs/whole-wave-review.md) · [出刀窗口](docs/last-hit-window.md) · [同一只兵的时序](docs/attack-arrival.md) |
| 出手、到达与补到如何区分 | [八秒核验](docs/lane-decision-assessment.md) · [同一只兵的四层对账](docs/carry-case-links.md) · [补刀模型六批比较](docs/carry-timing.md) · [发射前运动与竞争](docs/carry-motion.md) |
| 进了营地就能确认打到野了吗 | [进入范围、看见野怪、发生伤害和获得金币](docs/carry-transition.md#接近资源后能核对到哪一步) · [只有公开仓库时如何核对](docs/carry-transition.md#怎样复算资源核查) |
| 对线和中期如何衔接 | [10 至 15 分钟的证据边界](docs/carry-transition.md) · [只有一个候选时线上还有谁](docs/carry-transition.md#一人达标时线上还有谁) · [中期研究](docs/review-742a-study.md) |
| 没有录像，怎样练习一次判断 | [合成局面](docs/carry-transition.md#从同一时刻分步复盘) · 选择或跳过，再看操作和结果。对照 [14:20 按类别看金币](docs/carry-transition.md#野怪金币能归到哪一刀)和 [14:24 查致死一击](docs/carry-transition.md#从出手核对到逐只实收) |
| 如何复查整套工程 | [集成与命令](docs/carry-integration.md) · [当前状态](docs/current-status.md) · [开发进程](docs/development-plan-2026-10-30.md#一号位按对局进程开发) |

只做**赛前准备**和**赛后复盘**，不做实战实时辅助。这个项目也是用户学习机器学习的实践：数据、标签、划分、模型和指标的关键选择都写在文档里。

**入口**：[开发计划](docs/development-plan-2026-10-30.md)（唯一进度：§7）· [架构](docs/architecture.md) · [决策记录](docs/decisions/README.md) · [文档索引](docs/README.md) · [变更记录](CHANGELOG.md)

**边开发边学习**：[模型开发与 B 站讲解技能](docs/ml-experiment-guide.md)：解释选型、准备实验卡、复盘阶段结果，提炼带来源与条件的视频学习卡。使用 `$dota-ml-experiment-guide`；首版提供流程和模板，未采集视频或启动真实训练。

## 项目结构：共享底座＋两条线（U37，2026-11-01）

| 线 | 做什么 | 当前状态 |
|---|---|---|
| **共享底座** | 来源读取与采集预算、存储与哈希、契约、录像解析与清洗、**MK机制知识**（官方原文→机制规则→推导）、通用评估 | MK初版完成；已取得7.42a双语来源、完整差异与6999安装资源身份。正式知识仍为7.41f |
| **路线A 推荐** | 机器学习相关的阵容、出装、针对装、对线推荐；复盘里“同线上表现的出装时间对照”（U13） | M1完成、M2结案；路线A整体暂缓（U166），恢复由用户决定 |
| **路线B 意识决策** | 差异化方向：防被抓、是否参团、集合抓人，只用当时可知的信息评价决策 | 当前主线为一号位行动复盘；见[行动架构](docs/decision-framework.md)及[当前状态](docs/current-status.md) |

产品C（赛后复盘）由两线合并展示，但两线的模型、数据和验收各自独立。用户主玩1号位和5号位、优势路，传奇段位；参照节奏以超凡以上为准（U7）。

## 当前可用

| 入口 | 线 | 内容 | 限制 |
|---|---|---|---|
| `scripts/coach_app.py`（8780） | A | “出装节奏参照”和“赛前·针对装”两页，高分段基线 | 主宰支持阵容与已见装备输入；机制触发及行为参照，非最优装备模型 |
| `scripts/replay_viewer.py` | B | 13场录像的全知/天辉/夜魇回放 | 证据浏览工具，不给建议 |
| `scripts/lane_decision_review_v2.py` | B | 生成当前7.41f复盘报告 | bundle需整批复验；旧目录须显式选择，未验证生产者 |
| `scripts/outcome_viewer.py` | B | 查看B5三场玩家样例，首屏给出动作比较与建议不足原因；可切换先自己判断 | 当前无明确动作建议；历史报告无输入收据，真人理解反馈尚未完成 |
| `scripts/review_lane_trade.py` | B | 对线期补刀或帮打的己方视角地图，判断后看实际记录 | [打开说明与数据覆盖](docs/lane-trade-review.md) |
| `scripts/review_study.py` | B | 7.42a一号位开发报告，分步展示当时证据、行动和后果 | 只有30秒creep收入通过开发门槛，详见[研究结果](docs/review-742a-study.md) |
| `scripts/build_replay_fact_report.py` | 共享 | 3场6999离线事实报告 | 全知录像观察仅用于事实核对。[报告口径](docs/replay-fact-report.md) |
| `scripts/b5_experiment.py` | B | 检查新任务协议、准备标签、运行合成模型比较 | 本轮不拟合真实数据；[实验说明](docs/b5-experiment.md) |
| `scripts/decision_review.py`（8768–8770） | B | R1两个历史支援/刷钱案例 | 历史人工案例，非训练标签 |
| `knowledge/mechanics/` | 共享 | 机制词表v15、复核后事实v26、规则v13、派生层v17（档案、克制关系候选，草稿），统一入口`current.json`、交叉复核记录 | 初版已完成；正式入口仍为7.41f，7.42候选待验收 |

7.42候选地图与行动资产见[适配说明](docs/patch-review-assets.md)，八场营地、目标复活与视野见[补证说明](docs/patch-evidence-followup.md)。[决策时证据接口](docs/patch-decision-evidence.md)按实际时间/tick和观察队伍过滤信息；[机制准入](docs/mechanics-evidence-admission.md)已消费14条补证，保留条件和交互门。

八场[昼夜与viewer证据](docs/viewer-wire-and-tree-identity.md)、[弹道核验](docs/viewer-projectile-motion.md)和[原生树核验](docs/tree-identity-crossbuild-audit.md)已有实测。6993完整树身份和有效视距待补。7.42a的[来源差异](docs/patch742a-source-delta.md)、[地图](docs/map742-upstream-supplement.md)和[七项安装资源身份](docs/resource-identity-742a.md)按各自用途核验，正式知识入口仍为7.41f。

模型和冻结数据不随Git分发（`data/`、`reports/`是本地证据），干净克隆不能直接复现真实预测。

## 快速开始

Python 3.11+。新环境首次安装（已有`.venv`直接复用，不重复安装）：

```bash
python scripts/bootstrap.py --dev --data --replay
```

```bash
python coach.py --workspace coach-workspace/demo demo
```

```bash
python scripts/check.py
```

`demo`生成6场synthetic比赛与事实报告，不执行真实训练；Node.js 22用于前端与学习区的JS检查。已有本地冻结产物时启动8780：

```bash
PYTHONPATH=src .venv/bin/python scripts/coach_app.py --port 8780
```

其他命令见[脚本导航](scripts/README.md)；Windows用`.venv\Scripts\python.exe`并先设`$env:PYTHONPATH = "src"`。

## 代码组织

```text
src/dota_items/
  sources/      外部来源（OpenDota、Gem录像解析）           ┐
  data/         证据、清洗、可知性、快照、MK机制知识          │ 每个模块在 architecture.py
  contracts/    标准库契约   handoff/  只读交接包             │ 登记“线”（共享/A/B）与状态
  modeling/     训练、估计器、制品、推理、评估               │ （active / maintenance）
  experiments/  整局实验编排（仅维护）  workflow/ coach工作区  │
  recommendation/ 7.41f规则原型（仅维护）                    ┘
scripts/  命令入口与本地页面     tests/  工程回归     knowledge/  带来源的公开知识
learning/ 学习材料与练习         examples/  合成/手工案例     docs/  文档（archive/为历史）
```

依赖规则：层之间沿用原有约束（如data不导入modeling，contracts只用标准库）；线之间**共享底座不导入任一线，A、B两线互不导入**。两者都由`tests/test_architecture.py`强制。冻结产物的指纹记录源码路径，所以重构采用原地归类、不搬文件，详见[架构](docs/architecture.md)§5。

## 开发边界

- 真实训练、联网采集、新数据用途、划分变更、新增依赖，每次都须用户单独授权（计划§2 Q7）。
- 产物写入新的带日期目录，不覆盖旧产物；哈希失配不能忽略，生产者迁移须显式登记。
- 行为预测不等于最佳决策；工程检查通过不等于游戏语义认证；证据不足时写“未知”。
- 协作规则见[AGENTS.md](AGENTS.md)与[贡献指南](CONTRIBUTING.md)；临时环境中的AI按[临时分支契约](docs/handoff/ai-temp-branch-contract.md)工作。

[学习入口](learning/README.md) · [MIT许可证](LICENSE)

包版本仍为0.4.0。2026-11-01之前的README（含10/26–10/27逐轮增量说明）可用`git log -p README.md`查看，[2026-10-26整理前README](docs/archive/2026-10-26/INDEX.md)另有逐字节快照。
