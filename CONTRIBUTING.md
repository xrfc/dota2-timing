# 开发与贡献

## 当前入口（2026-12-01）

- 进度与任务：[开发计划](docs/development-plan-2026-10-30.md)§0、§7；架构：[架构](docs/architecture.md)。旧的“总路线/数据/模型三份主文档”说法已被开发计划替代，下文保留为历史约定。
- 新增模块或脚本：按层放进现有包，在`src/dota_items/architecture.py`登记**线**（`shared`/`recommend`/`awareness`）和**状态**（`active`/`maintenance`）。共享底座不导入任一线，A、B两线互不导入；`tests/test_architecture.py`会检查。
- 不搬迁被冻结指纹记录的源码文件；物理整理须先登记生产者迁移并单独提出（架构§5）。
- 文档：新增`docs/`文件要列入[文档索引](docs/README.md)，用户决定写入`docs/decisions/`并列入其README；`tests/test_docs_links.py`检查索引完整和相对链接。
- 每阶段维护总结并登记[阶段索引](docs/stage-summaries.md)，使用[交付模板](docs/validation-and-delivery.md#阶段总结模板)；实现、自动验收、实际使用验收及合并状态分别报告。

当前Git流程按U135：保留单worktree，从最新`origin/main`开单主题分支，可提交、推送该分支并开PR；合并PR、推送main和删除分支仍须用户明确同意。保留其他改动，只在实际文件冲突处协调；不重建旧数据/模型双工作区。10月30日单main清理只作[历史记录](docs/archive/history/git-maintenance-2026-10-30.md)，现行流程见[分支契约](docs/handoff/ai-temp-branch-contract.md)。

> 2026-10-27目标同步：当前产品贡献优先服务“位置＋装备→注意地图／保守／激进走位复盘”，开发流程见[总路线](docs/roadmap.md)。提交时区分事实证据、规则原型、学习模型与建议有效性；不得混入隐藏/未来信息，历史实验协议和用户学习勾选不改。

## 模块维护

先读[维护指南](docs/modular-maintenance.md)，定位模块再改动；复用现有环境。新增算法在estimators，来源校验在data.validation，workflow负责组合，handoff只读，contracts不引入业务层。
使用scripts/check.py对应modeling/data/recommendation scope，最终串行全量验收；新增测试核对scope归属，脚本和公共文件仍需all检查。
冻结生产者的兼容副本是有parity测试的例外，不为消除重复破坏历史证据。首次安装示例不授权覆盖现有环境；Git操作遵循上面的U135范围。

当前进度与下一步以[计划§7](docs/development-plan-2026-10-30.md#7-状态表唯一进度来源)为准；旧总路线、数据/模型主文档与[规则质量评审](docs/archive/history/recommendation-quality-review.md)保留各阶段背景。规则权重不是模型，汇总一致不是成装认证。
默认通过主题分支和PR交付，不自动合并、部署或发布；本次具体授权见决定记录。
新增审计功能需保持：缺失不转负例、固定采样不换场、来源表示方式明确、诊断不解除训练门禁。

学习计划、练习与个人记录统一放在 [learning/](learning/README.md)。工程贡献以本指南和工程 ToDo 为准。

## 环境与检查

Python 3.11+。在仓库根目录执行：

```bash
python scripts/bootstrap.py --replay --data --dev
python scripts/check.py
python coach.py --workspace coach-workspace/dev-check demo
python coach.py --workspace coach-workspace/dev-check doctor
```

检查入口自动选择 `.venv`，跨平台使用同一命令；云端会话启动时会按 [`.agents/environment.json`](.agents/environment.json) 自动执行幂等安装并将 `.venv/bin` 加入 `PATH`。可用 `--scope engineering` 或 `--scope learning` 选择检查范围；安装 Node.js 22+ 后执行 JavaScript 检查。只开发 JSON 工作流可不安装 `--replay`；真实回放解析需要它。测试和 demo 不要求 CUDA、PyTorch 或 API key。

CI 在 Ubuntu Python 3.11/3.12 执行完整检查；Windows Python 3.12 执行工作流测试、独立学习检查与 demo，见[配置](.github/workflows/ci.yml)。具体测试边界见[验证与交付](docs/validation-and-delivery.md)。

## 仓库结构与维护约定

```text
src/dota_items/       正式工程包、数据源适配与工作流
tests/              工程回归测试
scripts/            CLI、采集、审计与检查入口（见scripts/README.md）
docs/               工程设计、契约、操作、验收与 ToDo
learning/           全部学习资料、可视化、实验、模板和学习测试
knowledge/          公开知识快照、来源记录、待核验解释与冷启动候选
configs/            工程配置示例
examples/           明确标注的公开合成输入
coach.py            自动使用 venv 的工程启动入口
```

新增文件按职责放入现有目录；不保留手工复制的模块、文档副本或空占位目录。正式包只从 `src/` 构建，工程测试放 `tests/`，学习生成器测试放 `learning/tests/`，知识模块的来源／解释／候选边界测试随模块维护并由统一 learning scope 执行。每份文档维护一项主职责，相同命令和验收状态通过链接引用；历史实现通过 Git 查看；文档整理前的必要原文快照允许放docs/archive并附哈希，不作为活跃文档维护。

`build/`、`dist/`、缓存和环境属于可再生输出；`coach-workspace/`、`data/`、`reports/` 是工程数据/产物，`learning/output/` 是学习产物，均不提交。清理时可删除已确认的构建和缓存；用户回放、工作区、模型和笔记需先备份，不当作缓存删除。不要创建另一个源码目录来保存生成产物。

## 代码边界

- `storage.py` 维护数据源与工作流共用的文件指纹和存储基础操作。
- `sources/` 负责外部读取、Gem 解析和观测导出。
- `normalize.py / domain.py / analysis.py / report.py` 保留购买事实管线。
- `workflow/` 负责工作区、质量校验、快照、任务协议和模型报告。
- `recommendation/` 负责独立阵容契约、知识/策略值对象、文件适配器、纯推荐核心与报告。
  正式推荐不导入回放/训练模块，英雄和位置范围由策略配置声明；渲染不维护第二套规则。
- 训练算法通过适配器接入，不把 PyTorch 作为基础 CLI 的强制依赖。

新增或修改接口时同时更新[数据契约](docs/data-contracts.md)、适配器模板及有意义的边界测试。更改缓存/快照含义时明确版本兼容策略；禁止原地修改已冻结的数据来让旧哈希继续通过。

推荐接口变更更新[推荐契约](docs/archive/history/recommendation-contracts.md)及对应知识/策略版本。
现有6个推荐案例已用于开发；不得反复调参后把它们称为独立质量测试。

## 数据与验证

使用明确标注的 synthetic fixture 编写可公开的自动化测试。真实回放、玩家数据、大型模型权重、工作区和密钥不应进入提交；默认忽略规则只覆盖项目约定路径，使用自定义目录时自行检查 `git status`。

真实数据核验需要保存来源、补丁、解析环境和人工对照记录；可不公开回放本体。模型效果必须在独立比赛上验证，不能把桩程序接口测试或同局样本当成泛化结果。

公开知识的冻结来源及明确未准入的可再生候选可放入 `knowledge/`，第三方内容保持来源及权利说明，不适用“所有生成输出都忽略”的规则；不将真实回放或完整玩家资料迁入其中。用户要求本轮及后续成果同步仓库，路径映射、证据边界和维护约定见[知识维护](docs/archive/history/knowledge-maintenance.md)。

## 提交要求

说明触发问题、最终行为、验证结果和剩余限制。文档变更应核对命令、路径和相对链接；无需为纯文字改动增加镜像实现的测试。

检查完成后提交到开发分支，PR描述围绕最终变更。同步[计划§7](docs/development-plan-2026-10-30.md#7-状态表唯一进度来源)、[当前摘要](docs/current-status.md)、[阶段总结](docs/stage-summaries.md)和[变更记录](CHANGELOG.md)，不要仅把规划写成完成。现有代码与文档有差异时，以代码核验结果修正文档并记录尚未满足的验收条件。
