# 五项证据工作的组合验收

2026-12-01，按用户接受的开发排期，先把五个独立主题组合到 `codex/evidence-integration-20261201`。基线为 `origin/main` 的 `8b76ac13ed21099bb8df5475f3e5b9bb5262165d`。本页记录代码整合，不替代[计划§7](../../development-plan-2026-10-30.md#7-状态表唯一进度来源)的当前进度。

| PR | 固定主题head | 能力与边界 |
|---|---|---|
| [#58](https://github.com/xrfc/dota2-timing/pull/58) | `85ee9bb0a303a310dafef8f59121b57284f927fb` | 昼夜来源signed ID登记派生；未改变全局parser/draft |
| [#59](https://github.com/xrfc/dota2-timing/pull/59) | `cc5dacc1f8ec870b4f5e9a0a5c477fed1bd1bf50` | 52487个协议片段；不等于技能身份 |
| [#60](https://github.com/xrfc/dota2-timing/pull/60) | `d9f87fdd0624a0e1a4bf2c286dd074c6113f7072` | 64单位候选格网；不认证半径单位 |
| [#61](https://github.com/xrfc/dota2-timing/pull/61) | `8cc5aae2e15256197bd12e953adf78137fa3a02f` | 1365条弹道创建/销毁与实体核对；方向有效样本不足 |
| [#62](https://github.com/xrfc/dota2-timing/pull/62) | `cda4ff0190f5fc6bac397b151748d4c24ec8fe50` | 6999原生2394树表与6993局部对照；全表跨build兼容未知 |

## 整合方式

保留五个主题head作为祖先，以merge commit连接，不改写已推送历史。#61的严格读取需要#59固定提交中的历史生产者Git blob；保留祖先关系使这些对象随完整Git历史分发，不能只复制最终文件并假设浅克隆含有所需历史。

生产源码的共享修改仅为架构登记和混合测试scope，取新增项并集；13个新模块、4个新脚本都保留。文档按最新证据消除重复当前状态，同时保留各轮日期、实测值和验收限制。冻结26来源逐字节核验，独立主题源码及本地旧回执不改。

## 验收

最终串行验收命令为 `PYTHONPATH=src .venv/bin/python scripts/check.py --scope all`。运行前后对全部跟踪及未忽略的未跟踪文件计算SHA，包含新源码；本机HTTP测试需要允许本地socket。本次组合全量通过：4248项pytest、22项学习／知识unittest、Ruff／格式与Node检查，9270个跟踪及未忽略文件前后无漂移。独立复验487个唯一路径、4个历史Git blob和26冻结来源均匹配；五个head可达，13模块／4脚本登记完整。验收运行记录位于本地 `reports/evidence-integration-20261201/`，可分发摘要见[验收记录](../../acceptance/evidence-integration-20261201.json)。用户明确同意后，已通过[PR #63](https://github.com/xrfc/dota2-timing/pull/63)合入main（`1e387c88eccecc3b483b351bcbf04675c00f6ec4`），#58–#62均已标记合并；所有分支保留。

本轮没有新比赛下载、真实训练、留出重评、正式知识提升或模型兼容矩阵填充。组合通过只能证明这些工程实现可共同工作，不证明7.42或7.42a已具备正式行动建议能力。

下一项为独立7.42a来源与差异资产。字母补丁包含机制修改；无版本字段的当前API数据仅作候选来源，不伪装为精确6999文件。具体研究决定继续按[本轮用户决定](../../decisions/2026-12-01-patch742a-development.md)执行。
