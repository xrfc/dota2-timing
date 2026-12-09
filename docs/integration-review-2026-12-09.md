# 2026-12-09 开放 PR 与架构审查

本轮审查从 main 的 `3cfa085` 开始。GitHub 查询到 11 个开放 PR，目标均为 main，各头提交的 Linux 3.11、3.12 和 Windows 检查已通过，无未解决审阅线程。11 个分支独立从同一个基线开出。集成采用保留每个原始头提交的 merge commit，以便逐个核对祖先关系和最终 GitHub 状态。[本次授权](decisions/2026-12-09-review-and-merge.md)

| PR | 固定头 | 审查重点与证据 |
|---|---|---|
| [#67](https://github.com/xrfc/dota2-timing/pull/67) | `cdc6b61` | 三场 6999 全知事实报告、来源重建与输出身份。[报告与公开回执](replay-fact-report.md) |
| [#68](https://github.com/xrfc/dota2-timing/pull/68) | `3f17617` | 阶段历史的证据与当前执行入口分开维护。[阶段索引](stage-summaries.md) |
| [#69](https://github.com/xrfc/dota2-timing/pull/69) | `40faea5` | 首批41行的登记来源、固定回执及严格读取。[审阅接口](mechanics-review-consumer.md) |
| [#70](https://github.com/xrfc/dota2-timing/pull/70) | `7836c51` | 第二批21行的参数差异、旧行和作用域。[逐项验证](mechanics-parameter-review.md) |
| [#71](https://github.com/xrfc/dota2-timing/pull/71) | `f10b460` | 第三至七批固定包共365行，合计覆盖427行审阅队列。[完成记录](mechanics-review-completion.md) |
| [#72](https://github.com/xrfc/dota2-timing/pull/72) | `2f12665` | 97行补证和63个未执行对照，保留正式准入与运行验证状态。[补证接口](mechanics-followup.md) |
| [#73](https://github.com/xrfc/dota2-timing/pull/73) | `ef22218` | 6999安装资源身份，区分纯预载、内嵌和外卷成员。历史生产者记录按原版本读取。[资源身份](resource-identity-742a.md) |
| [#74](https://github.com/xrfc/dota2-timing/pull/74) | `8a29cb3` | 旧B5整批输入预检、显式旧目录、未来动作／结果分步展示。工程入口的演进登记只适用于新输出。[B5说明](lane-decision-review.md) |
| [#75](https://github.com/xrfc/dota2-timing/pull/75) | `1a23a46` | 7.41f实验将行为、条件收入和死亡分成独立任务。检查契约、数据、模型与编排的依赖边界。[B5实验](b5-experiment.md) |
| [#76](https://github.com/xrfc/dota2-timing/pull/76) | `7f62f2b` | 项目学习技能、实验卡与视频知识卡。学习内容与正式机制和训练标签分别维护。[技能说明](ml-experiment-guide.md) |
| [#77](https://github.com/xrfc/dota2-timing/pull/77) | `9a22dc1` | 7.42a研究的版本化契约、分步报告、Q17累计拟合和一次验收边界。[研究架构](review-study-architecture.md)与[Q17结果](review-q17.md) |

## 本次整改

- 事实报告和研究页面分别扩展了同一检查脚本。全量、工程和数据检查现在按约定目录发现前端脚本、浏览器验收脚本及全部 Node 单测，逐项执行并保留各自的退出状态。旧版汇总取非负最大值，子进程被信号终止时可能误报成功。新回归覆盖子进程被终止后其余检查通过的情况。
- 组合后的模块表与登记表失配，首页出现重复的B5入口及来自不同分支的状态和排期。根据实际登记重新生成模块数，架构表集中列出研究、B5、事实报告和机制复验入口，脚本导航链接到同一节。专项回归检查登记、唯一入口和导航锚点。
- 第一次架构专项在旧统计表上报错。各PR独有的文件在初次组合时逐一核对 Git 对象，均与对应头提交一致。共享登记、测试范围和页面入口另行复核。

## 架构债的当前安排

| 项目 | 当前状态与下一次实施条件 |
|---|---|
| AD1–AD3 协议、工件身份与纯推理 | 新接口已完成工程验证。Q17已使用新版候选完成有界开发，两任务均未晋级。研究效果、消费者兼容和正式行动排序分别核验。 |
| AD4 准备与恢复 | 新版已共用同一接纳函数，并提供 Q17 已扣步骤恢复。已签名的生产者保留原身份。[中断状态、预算与验收](review-study-recovery.md) |
| AD5 解析环境 | 本机与公开 wheel 重建逐项一致。新版准备在登记尝试前核验解析身份，接线依赖 #79。[复建、合成检查与原生 build 边界](review-study-recovery.md#ad5-固定解析环境的重建与预检) |
| AD6 旧模型和CLI依赖 | M2–M4按原迁移设计推进，新消费者需真实等价证据。两个历史捕获CLI的动态调用在新生产者版本迁移时替换。 |
| AD7 报告交付 | 三场全知事实、旧B5和新版研究的输入、用途及揭示规则各有契约。后续共用交付代码时，保留各自的适配器并验证载荷等价。 |
| AD8 导航和验收 | 当前入口矩阵已有自动回归，完整库内文件链接和索引继续由共享专项检查。历史文档的所有标题锚点仍未纳入。 |

## 可复验的检查

在仓库根使用现有环境。第一条在独立进程核验本机固定的 Gem 兼容包，列出清单摘要、已核验源码数量、实际导入位置及依赖版本。第二条对已安装 Gem 和本机固定兼容包分别检查 6999 构建号与字段解码。缺少本机兼容包的环境只能提供已安装分支的证据。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=data/replay-pilot-2026-10-22/compat-v1:src .venv/bin/python -m dota_items.workflow.replay_processing --identity --compat data/replay-pilot-2026-10-22/compat-v1
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_review_study_decoder.py
```

本机逐一严格读回三场事实报告、第一至七批机制材料及97行补证包。Gem清单固定190个Python文件，实际加载路径匹配；架构、文档、入口身份与6999解码专项共140项通过。原11248项可复验的开发产物与账本文件相对既有清单无差异。

正式知识仍为7.41f，旧337场已评分，真实兼容矩阵为空。工程集成保留7.42a开发结果和60场封存状态。Q18待独立研究授权。每个PR的历史验收见上表；本次组合的稳定窗口日志保存在本机 `reports/integration-prs-20261209/`。
