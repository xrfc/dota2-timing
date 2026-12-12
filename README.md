# Dota 2 离线分析与机器学习实践

[兵线交汇 V0.2](docs/wave-state-ablation.md) 在 30 场开发资料中比较 12 种特征组合。前沿位置和兵力差两项合用达到 57.96% 场均准确率，下一步核查两条优势路的空间表示。

[兵线预测的对照实验](docs/lane-forecast.md)复算一刀与整波的历史界限，并在另一批 30 场开发录像上单独试跑。交汇的六变量模型值得复核，接线暂保留简单参照。

第六批在 36 场新职业赛上检验远程攻击的发射时钟。原生时钟使整体日志误差从 58.40 降至 55.04 毫秒，核心代理却从 51.61 升至 52.74 毫秒。保留原时钟。[比较方法、竞争窗口和判断](docs/carry-timing.md#第六批攻击时钟)

第五批 20 场新职业赛中，远程发射可匹配的伤害证据从 226 次增至 1,004 次，覆盖率达到 27.21%。直接确认某一发命中仍缺少证据。[归因、时间误差和半秒正补缺证](docs/carry-timing.md#第五批远程伤害归因)

一号位模型在第四批 20 场独立职业赛中降低了 1 秒正补概率的校准误差，开发组未能复现这一改善。继续沿用第三批模型。[校准、缺证和远程命中核验](docs/carry-timing.md#第四批校准与命中证据)

一号位补刀研究已在另外 20 场职业赛检验半秒余血变化、跨时限的累计正补概率和远程发射时间。研究结果仅描述实际玩法下的观察。[第三批独立验证](docs/carry-timing.md#第三批独立比赛验证)

一号位补刀研究从前十分钟的可见敌方线兵取样，逐版检验血量、在途普攻、攻击间隔与补刀时间窗。新批次按比赛划分为 30 场开发、20 场验证。[六版模型与复验命令](docs/carry-timing.md) · [首批发射后半秒实验](docs/projectile-flight-calibration.md)

整波、出刀窗口及同兵时序的集成入口与六例盲看，见[运行说明](docs/attack-arrival.md#跨地图复盘与六例盲看)。

一号位对线复盘可从同一只残血兵看上一击、转身抬手、弹道和死亡的先后。覆盖原地射程与血量同时达标的 71 段。[本机地图与复核口径](docs/attack-arrival.md)

一号位接线后，逐秒查看残血兵、本人射程、辅助和五个敌人的最后露头。覆盖原整波档案中接到兵线且补刀计数未增加的 516 段。[出刀复盘地图与判读依据](docs/last-hit-window.md)

一号位复盘按对局进度开发。当前可以从一整波兵入手，看局面如何变化，并用下一波的交汇位置和本人接线情况检验当时判断。[整波地图与使用方法](docs/whole-wave-review.md)

当前主线是 7.42a 一号位赛后决策复盘，按一局的进程开发，先看对线时的一波兵，依据后八秒的录像自动核验当秒判断。[对线自动核验](docs/lane-decision-assessment.md)。已完成 140 场开发比较，60 场独立验收仍封存。[一号位开发路线与地图入口](docs/development-plan-2026-10-30.md#一号位按对局进程开发) · [当前状态](docs/current-status.md) · [架构集成与验证](docs/integration-review-2026-12-09.md)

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
