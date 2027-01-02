# 7.42a录像事实报告

2026-12-01：把已验收的3场7.42a/build6999录像转成离线事实页面，支持按英雄、时间与变化类型检查。入口是本地 `reports/patch742a-fact-report-20261201/r2/index.html`；数据和报告留在本机，不随Git分发。只消费已有bundle，没有重新下载或解析demo。

报告展示全知录像观察：生命、魔法、等级、现金余额、装备槽位及相邻秒的状态变化。它不代表玩家当时可知的信息，也不提供行动评价、建议、训练输入或评分资格。正式知识仍是7.41f，真实模型兼容矩阵仍为空；现有7.41f复盘入口与冻结26来源保持原状。

## 来源与展示口径

3场ID为9113015077、9113015048、9113014938，时长分别2384、2038、2739秒；合计7164个游戏内秒点、71640次英雄观察。每场10英雄全部保留，不推断一号位，不按英雄缺口补采。采集按高分全英雄选择、排位、非U133留出规则执行；均为7.42a/6999，平均段位档位75，没有Largo。这是工程样本，不能估计总体准确率。

来源引用固定manifest与真实比赛ID。整组引用的U133排除、补丁及声明build先检查，再打开载荷；之后重算完整bundle质量与独立当前producer身份。`state`和`extras`都完整读取并复验，不拿manifest自称的producer当可信期望值。5380条历史适配诊断保留，其中5360条是赛前秒点、20条是第二场超过元数据时长的2039秒；游戏内核心覆盖完整不等于所有字段语义均已认证。

| 内容 | 当前设置 | 局限与备选 |
|---|---|---|
| 检查点 | 默认每60秒，含0秒和最后一秒；可显式设置1–3600秒 | 折线是检查点概览，不能重现检查点之间每次变化；提高频率会增加产物大小 |
| 等级、生死状态、装备变化 | 比较每对相邻秒；保留前后值与两条来源引用 | 只说明变化发生在观察间隔内；缺失期间不猜测事件，生死状态保留原枚举 |
| 现金余额 | `reliable_gold + unreliable_gold`，两项都有效才求和 | 不是收入、净资产或行动收益；缺失保持null，负值保留并诊断 |
| 装备 | 按0–16槽位记录物品名；未知与空槽区分 | 变化可能是移动、转交、消耗或合成，不能直接记购买/出售；不采用原始`purchase_time`作游戏秒 |
| 位置 | JSON保留源值，标记`source_state_values_uninterpreted`；页面不显示位置 | 没有世界地图坐标转换、树身份或视野含义 |
| extras | 核验兵线/攻城小兵、监视者、前哨、扫描字段覆盖 | 不证明营地库存、刷新或有效视野机制 |
| 页面 | 英雄/时间/指标筛选、缺失折线断开、每类列表前200条并显示计数 | 完整检查点与变化在JSON内；200是页面显示上限，不是数据删减 |

本轮发现标准化`economy_log.gold`的71690个观察全部为0，而state的两类金币有实际数值，因此不使用该旧字段。标准化经济时间还存在同秒重复与缺0秒情形；净资产时间线留待独立时钟核验。旧生产者和产物不回写。来源行号是**去掉JSONL头之后的零起始`data_row_index`**；`t`和JSON pointer同时保留。装备变化引用指向完整原始items对象，报告中的from/to是其槽位物品名投影。

实测逐项对账1230个英雄检查点、628次等级变化、696次生死状态变化及2621次槽位变化，缺失/负值均0。独立审计`r1-independent-audit-v2.json`与严格`read_report`重建均通过；251个来源/实现文件和7个输出摘要一致。历史r1回执SHA256为`488f37315bb3f4ff66822efbe3e31ea59561a65498c58ca05fd22a3018b6137d`；当前r2为`f9f7205b1f1caec357779f50db40a0aa0c1b334e845f4732259ee25cfe7a97df`。r2只更新页面及其生产者指纹，3份事实JSON与r1逐字节相同，旧r1不覆盖。

## 分层与接口

| 层 | 入口 | 职责 |
|---|---|---|
| shared/data | `replay_facts.project_facts` | 纯投影，完整时间/10人身份校验，缺失与负值诊断，相邻变化和行级溯源 |
| shared/data | `replay_fact_view.render_report` | 白名单、安全嵌入JSON、hash CSP、离线HTML；不展示账号、玩家名或原始错误文本 |
| awareness/workflow | `replay_fact_report.publish_report` / `read_report` | 非留出/精确版本政策、独立producer、来源闭包、确定性发布与严格读回 |
| awareness/scripts | `build_replay_fact_report.py` | 薄CLI；JS/CSS在`scripts/replay_fact_report_assets/` |

发布产生`index.html`、每场`<match_id>.json/.html`和`receipt.json`。回执固定spec、输入、解析兼容层、来源与所有生产者/页面资产，以及7个输出的SHA256。读取会从原始bundle重算JSON和HTML，核对整个输出目录；修改内容后仅重签摘要不能绕过检查。已存在目录、额外文件、symlink、生产期间来源漂移均拒绝。源码改变会令旧报告严格读回失配，需要明确的新版本或迁移，不能悄悄换摘要。

```bash
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/build_replay_fact_report.py \
  --spec /home/node/.openclaw/workspace/work/dota2-timing/reports/patch742a-fact-report-20261201/spec.json \
  --spec-sha256 255e9610c9b05dec8ffcb4ac3ccbc476a2a8a43fd8d56c9dc4694ec5a33592f2 \
  --output /home/node/.openclaw/workspace/work/dota2-timing/reports/patch742a-fact-report-20261201/r3
```

`r1`、`r2`已发布，不可覆盖；示例的新目录也须尚不存在。spec采用`replay-fact-report-spec/1`，精确字段为`schema/patch/game_build/compat/references/checkpoint_seconds`；references采用已有`replay-bundle-reference/1`。来源路径、spec和receipt都要用预先固定的SHA256读取：

```python
from dota_items.workflow.replay_fact_report import read_report

documents = read_report(
    {"path": "/absolute/report/receipt.json", "sha256": "<固定回执摘要>"},
    repository_root="/home/node/.openclaw/workspace/work/dota2-timing",
    purpose="engineering_facts",
)
```

读回用途只有`engineering_facts`，不能由调用参数开放训练、评分或行动建议。底层调用约定见[压缩包消费](archive/history/replay-bundle-consumption.md)，新报告不放宽旧7.41f地图消费者的补丁门禁。

## 验收与下一出口

[r1历史验收摘要](archive/acceptance/replay-facts-20261201.json)保留首次和整合后结果；[r2浏览器与产物验收](archive/acceptance/replay-facts-browser-20261201.json)记录当前页面、真实浏览器检查和固定摘要。

专项98项Python测试及7组Node断言通过，覆盖缺失与负值、身份先行、完整通道消费、独立producer、重签篡改、来源漂移、输出闭包及发布竞争。真实3场发布、严格读回与独立原始行对照记录在`reports/patch742a-fact-report-20261201/`。基于#64的首次全量验收4397项pytest、22项unittest及Ruff/Node通过，10099文件前后无漂移（`validation/full-check.json`）。#65/#66已分别按授权合入main；最终组合4507项pytest、22项unittest及Ruff/格式/Node通过，10117文件前后无漂移（`final-validation/full-check.json`）；这些自动化结果与下面的真实浏览器验收分别记录。

机制复核和地图补缺已分别通过[PR #65](https://github.com/xrfc/dota2-timing/pull/65)、[PR #66](https://github.com/xrfc/dota2-timing/pull/66)按用户明确授权合入main，并保留所有分支；merge commit分别为 `3b35f606af1146ab3a602956ce404be76af79c36`、`3cfa085eb7edefc953771e1bf705e7cbe9ca66fd`。#65/#66组合实际4409项pytest、22项unittest及Ruff/Node通过，10104文件无漂移（238.356秒），与各自4373/4335项pytest分别记录。1738个来源/产物文件严格复验通过，见[组合验收摘要](archive/acceptance/patch742a-integration-20261201.json)及本地 `reports/patch742a-next-stage-20261201/combined-artifact-read.json`（SHA256 `edcb894119bbd69b453e20262cc3dad3e0b12753bd6bfa6f6803f98d61ce6649`）。事实报告最初从已合并#64的main独立开发，现接续整合新main，事实报告新PR尚未合并；来源、机制、地图与事实报告的能力门禁仍分别保留。组合检查表在`reports/patch742a-next-stage-20261201/integration-review.json`。

427条工程复核项已按证据缺口分组，下一项工程复核先处理18条仅原始文字变化（5项技能），再处理23条英雄基础属性范围（全能骑士14、力丸9）；既有25条用户待决和71条证据待补另列。3场中英雄出现只说明可查素材，不能证明技能触发；兽王Thunderhide、狼人Pack Hunter在旧3292行中无对应主体，单列新增候选。完整分组依据见`reports/patch742a-next-stage-20261201/mechanics-triage.json`，不据此自动准入。开发次序以[计划§7](development-plan-2026-10-30.md#7-状态表唯一进度来源)为准。

## 2026-12-01阶段总结：真实浏览器验收与窄屏修复

目标是在已批准的3场工程录像上验收真实页面交互，无新增采集或数据用途。Windows Chrome 158.0.8127.88的无头模式通过CDP发送鼠标和键盘输入，实测3页30英雄的切换、计数及首点生命/余额；每页默认英雄另核对4种完整趋势序列和3种变化筛选（合计3英雄、12条趋势序列）。同时核对时间边界与5种非法输入、200条显示提示、来源展开和断网直接打开本地HTML。262项断言通过，生成22张截图，其中8张经助手视觉检查；页面外部请求、脚本和CSP错误均0。覆盖390、1280、1440像素宽度，不声称完成用户人工体验、触屏或读屏器验收。

真实浏览器确认r1首页表格在390像素撑出整页，900单位SVG缩小时刻度过小。r2把首页表格放入可聚焦的横向滚动区域，趋势图按可用宽度重算坐标，调整窗口只重画图，不折叠已展开的证据。回归新增窗口变化保留状态用例，Node断言组由7增至8；r2严格读回及独立原始行对账通过，1230检查点和3945条变化总量不变。真实三场没有缺失趋势点，缺失断线仍仅有专项单元测试覆盖。

本地复现：使用Windows Node运行`reports/patch742a-fact-report-20261201/browser-acceptance-r2/browser.cjs`（固定r2、临时回环服务及独立Chrome配置，完成后关闭）；独立对账运行`PYTHONDONTWRITEBYTECODE=1 .venv/bin/python reports/patch742a-fact-report-20261201/audit_raw_report_r2.py`。完整输入、脚本及截图SHA见验收摘要。源码变更后不能用新生产者冒充旧r1精确重现，应读取当前r2或在新目录发布。

本次最终全量4507项pytest、22项unittest及Ruff/格式/Node通过，10119文件前后无漂移，197.324秒（`browser-validation/full-check.json`）；与此前r1组合验收分别保存。

本阶段代码、产物和浏览器验收已完成；PR #67尚未合并，正式知识仍7.41f。下一出口是把首批18条来源文字差异与23条属性范围的逐行审查固化为独立工程复核资产；来源解释、范围缩窄建议和正式准入分别记录。
