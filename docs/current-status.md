# 当前状态（2026-12-08）

**当前待审阅的是野怪收入发生概率校准方案。** 用户已选定研究问题。拟逐折复用Q17原金额树，用15棵内折发生树产生校准分数，拟合5个单系数校准器，最多20次开发拟合。当前为方案阶段，真实拟合0次，60场继续封存。[有界方案与失败出口](review-neutral-occurrence-plan.md)

**Q17 已按失败路径结案，60场独立验收未开启。** 原140场／2074时点上，两个新候选完成全部35次开发拟合，最终拟合0次。野怪收入两阶段树MAE改善1.44%，P90退化；死亡风险校准短序列Brier改善2.66%，五箱ECE退化。三个30秒任务仍只有原creep短序列通过开发门槛。用户已批准在三个任务及完整组合达标后验收一次，本轮条件未满足。[已获准并完成的零拟合诊断](review-q17-diagnostics.md)复现927个野怪收入预测；发生概率在两端过于极端，转野正值尾部的金额误差也较大。死亡低风险箱1878例／139场，贡献78.2%的ECE。下一轮候选与人工理解试验待决定。[指标、反例与学习复盘](review-q17.md#开发结果与失败复盘) · [机器收据](acceptance/review-q17-20261208.json)。

当前主题为[7.42a一号位复盘研究](review-742a-study.md)，草稿[PR #77](https://github.com/xrfc/dota2-timing/pull/77)。用户已批准最多200场新录像、140开发/60独立验收、先30场检查、保留原件及新版单独训练；[决定](decisions/2026-12-02-review-742a-study.md)。关机安排已取消。

**前三项架构债工程完成：**按[新增授权](decisions/2026-12-07-review-study-architecture.md)，AD1协议／复合候选、AD2模型／消费者／展示身份、AD3训练推理边界已新增独立实现，见[接口、命令与验证记录](review-study-architecture.md)。组合通过5119项pytest、22项unittest及Ruff／全部Node，10191文件验收期间无漂移；11248项研究文件摘要不变。旧冻结链保留，合成工程入口不接管真实研究，未新训练或解封60场。AD4–AD8继续按[阶段复核](development-review-2026-12-07.md)维护；Q17后续实施见页首。

**12月3日原研究与12月7日提案的历史基线如下。** [原候选方案](review-742a-study.md#下一轮实验具体方案2026-12-07待确认)已按12月8日决定执行。

**140场开发准备、预检和七任务固定五折比较已完成；仅30秒creep收入的短序列模型通过开发门槛，完整效果目标尚未达到，60场独立验收继续封存。** [开发结果](acceptance/review-study-development-20261203.json)覆盖2074个时点：两个30秒收入任务各927个有效标签，30秒死亡2046个。creep包含召唤物，不能解释为纯兵线金币。详细指标、局限和下一轮建议见[开发比较结果](review-742a-study.md#完整开发预检与固定模型比较)。本轮已按未达标路径收尾：文案修正后的同协议重跑保持7份完整开发结果、7份选择和1份模型字节完全相同；组合014通过4955项pytest、22项unittest及Ruff/全部Node，10170文件验收期间无漂移。此处为原轮次记录，后续Q17结果见页首。

[新版先导](acceptance/review-study-pilot-v3-20261203.json)的465个案例逐项核对通过：仅静态mana按已核验的解码变化，案例键、其他特征、标签、缺失及原收入差额不变。[前三场完整原帧对账](acceptance/review-study-decoder-real-20261203.json)另覆盖7557帧、50案例，不扩大为全部30场原帧逐字段证明。

显式条件方案已接入公开报告/2，[组合012](acceptance/review-study-conditional-plans-20261203.json)通过4954项pytest、22项unittest及Ruff/全部Node，10165文件无漂移。新capture/3报告的[真实页面核验](acceptance/review-study-plans-browser-v3-20261203.json)已通过标准27项及条件/技能64项，覆盖1440px桌面和390px窄屏。具体目标、未知前提和并列方案分别展示，不授予当前可执行性或路线相对优先；模型效果仍待验收。

另修正云端检出没有本机兼容包时的测试假设：已安装Gem的回归继续完整运行，固定包额外回归在来源缺失时明确跳过；[组合013](acceptance/review-study-ci-portability-20261203.json)通过4955项pytest、22项unittest及Ruff/全部Node，10167文件无漂移。提交`fda4f4e8`的[云端复验](https://github.com/xrfc/dota2-timing/actions/runs/47084891168)已三项全通过：3.11/3.12各4936通过、19跳过，Windows通过；生产实现未改。见[环境边界](review-742a-study.md#云端解码器回归的环境边界)。

| 阶段 | 当前状态与下一步 |
|---|---|
| 200场原件 | [140开发＋60验收原件已到齐](acceptance/review-study-collection-20261203.json)；另保留3场历史排除原件。原件齐全不等于解析准备完成。 |
| 首30场 capture/3 重提取与复查 | 已通过。465案例全部保留，只有mana列预期变化；210路线已知，四收入任务各209有效，30秒风险459有效。 |
| 完整140场开发准备 | 已完成，2074案例；来源、首30绑定、七任务支持量和五折输入检查通过。原3场历史排除及全部旧产物保留，无新增替换或排除。 |
| 开发模型比较 | 已完成。creep收入短序列MAE从126.97降至118.42，改善6.74%并冻结；neutral收入仅改善0.75%且P90退化，死亡风险改善2.68%且ECE退化，两项未通过。三族均完成五折，未因优化失败退出。 |
| Q17两个有界对照 | 两个候选均完成五折、支持量通过；两项均未满足效果门槛，最终拟合0次。 |
| 冻结后60场一次独立验收 | 未开启、未消费。只有一个主任务冻结，不满足三个主任务全部通过的门槛；不把此状态说成独立验收失败。 |
| 有证据的结论与真实页面复核 | 全140场2074案例新报告已完成；标准27项＋模型/条件65项真实页面检查通过，24张截图已查看。页面明确属于开发数据，缺失估计不按零；开发回看和条件方案不证明独立效果或换路线的因果收益。 |

旧v2报告的浏览器标准27项＋技能补充33项通过仅为历史页面证据；本轮capture/3新报告已单独核验。旧先导、v2来源资格和浏览器记录见[历史实施记录](review-742a-study.md#新时钟30场先导与当前技能来源)，不计为本轮新版输入或模型效果通过。

2026-12-02技能主题：当前分支 `codex/ml-experiment-guide-20261202` 从已含#66的 `origin/main`（`3cfa085`）独立开发[模型与 B 站讲解学习技能](ml-experiment-guide.md)，实现为说明、模板与文档，无视频采集、训练或知识准入。验收见[本轮回执](acceptance/ml-experiment-guide-20261202.json)，不沿用下方历史测试数。

本地另有 `codex/b5-experiment-contract-20261202` 的实现 `0941323` 与验收收尾 `1a23a46`，尚未纳入本技能分支；其任务拆分、合成比较与三场试读不等于真实拟合或旧模型迁移完成。查看该主题须核实对应检出/固定提交；当前分支缺少其文件不代表工作未做。下面保留12月1日研究/工程事实，原“待合并#66”状态由本段基线核实替代。

主线为一号位意识决策复盘，路线A按U166暂停。此页记录事实；执行顺序、下一步和停止条件只见[计划§7](development-plan-2026-10-30.md#7-状态表唯一进度来源)。

执行顺序、下一步与停止条件只看[开发计划§7](development-plan-2026-10-30.md#7-状态表唯一进度来源)。这里分开记录工作区、分支验收、main与正式开放，不用一个“完成”替代四件事。

| 事实 | 本次核验 |
|---|---|
| 工作区/暂存 | 当前B5主题`codex/b5-input-preflight-20261202`，本轮跟踪改动已提交，暂存区为空。未知未跟踪`.codex-remote-attachments/`保留。VPK另在#73资源分支，未混入本分支。 |
| 分支检查 | B5首屏结论展示被测提交`f4efe3c`全量4436项pytest及unittest/Ruff/格式/Node通过，10112文件前后无漂移；17项Python专项与11项Node检查通过。[展示验收](acceptance/b5-conclusion-20261202.json)另出；此前整批输入预检、真实bundle31片段和三模式反例见[历史输入验收](acceptance/b5-input-preflight-20261202.json)。 |
| main合入 | 2026-12-02串行fetch核实`origin/main=3cfa085`，#63–#66已合入。本次B5 #74仍开放，VPK #73独立交付，两项修复未合入main，没有删除分支。 |
| 正式开放 | 正式知识仍7.41f。7.42/7.42a完整复盘、运行机制准入、跨补丁模型建议均未开放；真实运行对照0，正式准入否。 |

| 已有能力/证据 | 限制 |
|---|---|
| B5三场109候选、65可复盘片段、29双动作展示；v2输入整批预检和分步揭晓已实现 | 已收到页面不直白反馈，新增首屏估计取舍与暂缓建议原因；具体片段理解反馈尚缺，三份历史SHA不变 |
| U191固定开发与原337场单次评分；M1纯推理与版本契约已实现 | 原337场不能重评为独立验收；M2–M4待交付，真实兼容矩阵为空，未证明因果行动优势 |
| 7.42a双语256文件、149装备响应/566目录、6999镜像132文件、92条说明与3292行连续性复核、3场6999工程回归 | 来源复用不等于机制准入；API精确版本仍需独立绑定 |
| 6999原生2394树表与6989 XYZ双射；八场viewer协议52487片段及候选格网、弹道实体核验 | 6993全表兼容、技能归属及有效视距未认证；不重复采集6999树表 |
| [资源身份#73](https://github.com/xrfc/dota2-timing/pull/73)七成员及Bear 1888静态关联；独立修复纯预载外卷依赖 | Portal原文及Bear父层1961缺口仍在；427队列及63个未执行运行对照不减少，旧包不更新 |

冻结26来源、原337场评分状态及[正式7.41f入口](../knowledge/mechanics/current.json)保持原有边界。[来源成果](patch742a-source-delta.md) · [机制复核](patch742a-mechanics-continuity.md) · [架构](architecture.md) · [文档索引](README.md)。

| 工作区/暂存 | 资源身份主题`codex/patch742a-resource-identity-20261202`；本轮跟踪改动已提交，暂存区为空。未知未跟踪`.codex-remote-attachments/`保留。B5另在`codex/b5-input-preflight-20261202`提交，不混入本分支。 |
| 分支检查 | VPK被测提交`90c5ea6`通过全量4560项pytest及unittest/Ruff/格式/Node，10119文件前后无漂移；专项151项通过。全检命令/日志及前后指纹见[独立新验收](acceptance/resource-identity-preload-20261202.json)。旧4549项检查仅属于`afd3454`历史版本，不代替新修复验收。 |
| main合入 | 2026-12-02串行fetch核实`origin/main=3cfa085`，#63–#66已合入。#67–#73仍开放；本次B5与VPK修复没有合入main，没有删除分支。 |
| 正式开放 | 正式知识仍7.41f。7.42/7.42a完整复盘、运行机制准入、跨补丁模型建议均未开放；真实运行对照0，正式准入否。 |

| 已有能力/证据 | 限制 |
|---|---|
| B5三场109候选、65可复盘片段、29双动作展示；输入预检及分步揭晓修复在独立B5主题，真实7.41f bundle新生成31片段 | 第二/三场真人理解反馈尚缺；旧三份报告无输入收据并保持原SHA，三场不是新的独立最终评价 |
| U191固定开发与原337场单次评分；M1纯推理与版本契约已实现 | 原337场不能重评为独立验收；M2–M4待交付，真实兼容矩阵为空，未证明因果行动优势 |
| 7.42a双语256文件、149装备响应/566目录、6999镜像132文件、92条说明与3292行连续性复核、3场6999工程回归 | 来源复用不等于机制准入；API精确版本仍需独立绑定 |
| 6999原生2394树表与6989 XYZ双射；八场viewer协议52487片段及候选格网、弹道实体核验 | 6993全表兼容、技能归属及有效视距未认证；不重复采集6999树表 |
| [资源身份](resource-identity-742a.md)七成员及Bear 1888静态关联；新实现区分纯预载与真实外卷依赖 | Portal原文及Bear父层1961缺口仍在；427队列及63个未执行运行对照不减少，旧包不更新 |

冻结26来源、原337场评分状态及[正式7.41f入口](../knowledge/mechanics/current.json)保持原有边界。[来源成果](patch742a-source-delta.md) · [机制复核](patch742a-mechanics-continuity.md) · [架构](architecture.md) · [文档索引](README.md)。

主线为**一号位意识决策复盘**（U167、U190），路线 A 按 U166 暂缓。执行顺序只看[开发计划 §7](development-plan-2026-10-30.md#7-状态表唯一进度来源)。2026-11-28的 #30–#56 共27个PR已完成[阶段集成](integration-closeout-2026-11-28.md)。本轮 #58–#62 已通过[PR #63](https://github.com/xrfc/dota2-timing/pull/63)合入main，来源[PR #64](https://github.com/xrfc/dota2-timing/pull/64)也已按明确授权合并，机制来源复核[PR #65](https://github.com/xrfc/dota2-timing/pull/65)已按新增授权合入main；地图补缺[PR #66](https://github.com/xrfc/dota2-timing/pull/66)已通过组合验收并按授权合并。所有分支保留。

主线为**一号位意识决策复盘**（U167、U190），路线 A 按 U166 暂缓。执行顺序只看[开发计划 §7](development-plan-2026-10-30.md#7-状态表唯一进度来源)。2026-11-28的 #30–#56 共27个PR已完成[阶段集成](integration-closeout-2026-11-28.md)。本轮 #58–#62 已通过[PR #63](https://github.com/xrfc/dota2-timing/pull/63)合入main，来源[PR #64](https://github.com/xrfc/dota2-timing/pull/64)也已按明确授权合并，机制来源复核[PR #65](https://github.com/xrfc/dota2-timing/pull/65)已按新增授权合入main；地图补缺[PR #66](https://github.com/xrfc/dota2-timing/pull/66)已按明确授权合入main。所有分支保留。

| 状态问题 | 本次核实结果 |
|---|---|
| 工作区是否暂存/提交 | 主题分支 `codex/b5-experiment-contract-20261202`：实现已提交，验收回执与状态页作为单独收尾提交；无待暂存实现，未知未跟踪目录保留 |
| 哪个提交通过分支检查 | 实现提交 `0941323ee4098316dbd4951574796de3336ebc0d`：4494项pytest及全库其余检查通过，10121个文件前后无漂移；[新回执](acceptance/b5-experiment-20261202.json)绑定命令、日志、前后指纹。收尾提交只更新本页与验收记录 |
| 是否合入main | 本主题未合入；本次Git核实的 `origin/main` 为 `3cfa085eb7edefc953771e1bf705e7cbe9ca66fd`，已包含#66及此前#63–#65 |
| 是否正式开放 | 否。新实验只做合成拟合与已有数据准备；正式知识仍7.41f，真实模型兼容矩阵为空，7.42/7.42a完整复盘与新行动建议未开放 |
| 部分 | 已完成 | 当前限制 |
|---|---|---|
| 行动后果研究 U191 | 73场先导、固定开发集训练与比较、冻结后原337场留出单次评分；[研究结果](outcome-autotrain.md) | 预测实际行动后果，不证明未选行动的因果收益；337场不能再作新的独立验收 |
| B5 本机复盘 | 三场7.41f，109候选、65可评片段、29段双动作展示；工作台、地图、试用记录和反馈核对 | 第二、三场实际玩家反馈待补；三场是回归，不是独立最终评价 |
| B5 条件证据 | 1169场、15005机会的分类实收与297差额格对账；179149次事前可见单位观察和营地条件核验 | 可见单位不等于完整营地库存；收益闭合不等于所有机制已知 |
| 模型低耦合迁移 | [M1契约与纯推理](action-model-m1.md)完成，版本身份／兼容矩阵／支持周期设计完成 | M2–M4未完成；真实兼容矩阵为空，未批准跨补丁产品建议 |
| 旧B5录像消费 | 精确补丁／build、分阶段续跑、摘要复验、gzip多通道包及显式消费 | 该冻结通道消费7.41f，入口为 `lane_decision_review_v2.py`；不能概括为所有复盘只支持7.41f |
| 独立7.42a研究流水线 | `review_study.py`串联有界研究、140场开发比较与分步报告 | 仅creep候选通过开发门槛；完整独立效果未验收，60场仍封存；不自动升级旧B5通道或取得行动排序资格 |
| 7.42 工程适配 | 固定8场build6993；地图几何、营地、目标、决策时证据、树与viewer补证 | 正式知识仍7.41f；7.42完整复盘、行动排序及训练未开放 |
| 7.42a 来源与差异 | #64已合并；独立双语256文件、149装备原响应及566项目录、6999镜像132文件、127英雄登记表与92条说明；[实现](patch742a-source-delta.md) | API版本未自证；来源一致不自动等于机制准入 |
| 7.42a 机制复核 | [#65](https://github.com/xrfc/dota2-timing/pull/65)已按授权合入main；3292行逐行来源连续性，2069来源复用候选、427工程复核、700排除、71证据待补、25既有待决；[实现](patch742a-mechanics-continuity.md) | 保留14行工程条件与8行历史批准，目标补丁用户批准仍0；来源复用不等于机制准入 |
| 上游7.42地图补缺 | [#66](https://github.com/xrfc/dota2-timing/pull/66)已按授权合入main；28营地配置、4命名目标点、7禁眼区域及10河流feature候选；2394树XYZ与47964阻挡格与本地一致；[实现](map742-upstream-supplement.md) | 保留旧28营地区域及8350格高度差异，不覆盖本地地图，不认证6993原生树ID或升级时刻 |

7.42 当前候选准入为 **2496可用／700排除／96未准入**，用户批准仍8行。本轮五项成果及边界：

| 当前成果 | 已有证据 | 仍未证明 |
|---|---|---|
| [B5新实验](b5-experiment.md) | 独立登记行为、分类收益、无动作条件风险七任务；已有1169场/15005机会元数据预检；三场37机会准备；均值/三帧树/序列合成比较 | 未做全人口新标签准备、真实拟合或新独立效果验收；收益时序模型合成五折均触及迭代上限，不称收敛 |
| U191研究与旧模型 | 73场先导、固定开发集比较、冻结后原337场单次评分；[研究结果](outcome-autotrain.md) | 行动间因果优势；原337场不能再次当作新的独立验收 |
| B5玩家页面 | 原三场109候选、65可评片段、29段双动作展示；页面改进独立在[PR #74](https://github.com/xrfc/dota2-timing/pull/74)，本主题未混入其代码 | 第二/三场真人理解仍待反馈；用户已指出原页面不够直白，代码隔离测试不等于玩家看懂 |
| B5分类实收与条件证据 | 固定1169场15005机会，297差额格已有历史对账；179149次事前可见单位观察及[营地条件](b5-camp-conditions.md) | 可见不等于库存，静态通路不等于可达/可清；本轮只引用历史闭合，不重做原始录像审计 |
| 模型迁移 | [M1契约与纯推理](action-model-m1.md)已集成 | 新B5合成实验不代替旧家族迁移验收；M3真实制品转换和M4应用门禁未完成 |
| 7.42a来源与机制来源复核 | [独立来源与差异](patch742a-source-delta.md)、[机制来源连续性](patch742a-mechanics-continuity.md)、[上游地图补缺](map742-upstream-supplement.md)已取得并入main；三场6999工程回归完成 | 来源复用不等于正式机制准入；真实运行对照、完整视野与部分实体/树身份仍待补 |
| 昼夜来源ID派生（#58） | 八场17368帧，保留旧原值、signed zigzag ID、时间与旗标；[接口](viewer-wire-and-tree-identity.md#2026-11-30昼夜来源id显式派生) | 全局HeroID_t／draft迁移、昼夜相位、施法者及有效视距 |
| viewer协议片段（#59） | 52487段，覆盖1232014次有效槽位观察；399次有效期间type变化单独切段 | 槽位／片段不等于技能身份 |
| viewer候选格网（#60） | 每格64、两轴下边界−9472；后五场固定公式复核2240次同格；161条唯一同格弹道中半径31相等／130不等 | 同包同格不认证来源对应或半径单位 |
| 弹道轨迹与实体（#61） | 1216条可比较发射找到83对候选，仅2对有后续变格；[报告](viewer-projectile-motion.md) | 连续运动、技能归属和有效视距证据仍不足 |
| 原生树表（#62） | 7.42a／6999的2394棵与旧6989地图XYZ完整对应；6993录像150个栖树ID可查表，87稳定段支持86个局部关联；[跨build核验](tree-identity-crossbuild-audit.md) | 2244棵没有ID观测、2308棵没有稳定段支持；英雄位置不是树原点，6993全表兼容仍未认证 |

八场S1补扫4018事件无树事件，不代表实际没有砍树。不重复采集6999树表。上游已更新至 `2376f9770e8365318fb94231bf1a36c82636acbb`（7.42），#66已据此对照；根目录旧`mapdata.json`仍是7.41，仅登记`data/`新来源。11月30日[查询摘要](acceptance/map-upstream-20261130.json)保留历史，不再代表最新状态。

按用户接受的排期，#58–#62已通过#63合入main；本轮独立7.42a来源、完整差异和能力登记已完成；全库4299项pytest等检查通过，10086文件无漂移。用户已批准并完成3场7.42a/build6999工程回归，7164秒state/extras行、核心字段缺失0；5380条adapter诊断全部归因为开局前或时长外尾端样本，不训练、不评分。记录见本地 `reports/patch742a-mechanics-20261201/replay-execution/acceptance-final.json`。机制来源复核已通过PR #65合入main：2069来源复用候选、427工程复核，原主题4373项pytest等检查通过、10097文件无漂移，见[机制复核](patch742a-mechanics-continuity.md)。地图补缺PR #66已按授权合并，组合验收4409项pytest、22项unittest及Ruff/Node通过，10104文件无漂移；上述单主题通过数不代替组合验收。M2–M4的合成工程验证可并行推进。树身份与有效视野按具体能力保留门禁，不阻塞独立来源、解析准备和其他事实功能。新的训练目标、收益权衡、跨版本训练与新独立验收数据仍须明确研究决定。

按用户接受的排期，#58–#62已通过#63合入main；本轮独立7.42a来源、完整差异和能力登记已完成；全库4299项pytest等检查通过，10086文件无漂移。用户已批准并完成3场7.42a/build6999工程回归，7164秒state/extras行、核心字段缺失0；5380条adapter诊断全部归因为开局前或时长外尾端样本，不训练、不评分。记录见本地 `reports/patch742a-mechanics-20261201/replay-execution/acceptance-final.json`。机制来源复核已通过PR #65合入main：2069来源复用候选、427工程复核，原主题4373项pytest等检查通过、10097文件无漂移，见[机制复核](patch742a-mechanics-continuity.md)。地图补缺PR #66已按授权合入main，组合验收4409项pytest、22项unittest及Ruff/Node通过，10104文件无漂移；上述单主题通过数不代替组合验收。M2–M4的合成工程验证可并行推进。树身份与有效视野按具体能力保留门禁，不阻塞独立来源、解析准备和其他事实功能。新的训练目标、收益权衡、跨版本训练与新独立验收数据仍须明确研究决定。

事实报告[PR #67](https://github.com/xrfc/dota2-timing/pull/67)已完成r2和真实Chrome验收，固定提交`cdc6b61e3079d2be439b9ad75a4518af398a1112`：4507项pytest、22项unittest等全量通过，262项浏览器检查；#67、阶段文档[PR #68](https://github.com/xrfc/dota2-timing/pull/68)及首批41条严格机制审阅[PR #69](https://github.com/xrfc/dota2-timing/pull/69)均待合并。

当前继续[第二批参数证据](mechanics-parameter-review.md)：6技能21条冷却/耗魔相关旧行，核对官方说明、完整双语API和KV，保留旧标签、条件与原阻断。与首批41条无重叠，累计审阅覆盖62条、尚有365条未覆盖；原427工程队列和正式准入不变。本主题已完成实际发布/严格读回、1724文件复验、113专项和全量4522项pytest/22项unittest等检查，10113文件无漂移。独立分支待合并，不包含#67–#69的代码或组合验收。

事实报告[PR #67](https://github.com/xrfc/dota2-timing/pull/67)已完成r2和真实Chrome验收，固定提交`cdc6b61e3079d2be439b9ad75a4518af398a1112`：4507项pytest、22项unittest等全量通过，10119文件无漂移；262项浏览器检查、22张截图中8张助手视觉核对。原r1保留、3份事实JSON不变；本地入口`reports/patch742a-fact-report-20261201/r2/index.html`。#67与阶段文档[PR #68](https://github.com/xrfc/dota2-timing/pull/68)均尚未合并，代码/文档按各自固定提交审阅。

按用户接受的排期，#58–#62已通过#63合入main；本轮独立7.42a来源、完整差异和能力登记已完成；全库4299项pytest等检查通过，10086文件无漂移。用户已批准并完成3场7.42a/build6999工程回归，7164秒state/extras行、核心字段缺失0；5380条adapter诊断全部归因为开局前或时长外尾端样本，不训练、不评分。记录见本地 `reports/patch742a-mechanics-20261201/replay-execution/acceptance-final.json`。机制来源复核已通过PR #65合入main：2069来源复用候选、427工程复核，原主题4373项pytest等检查通过、10097文件无漂移，见[机制复核](patch742a-mechanics-continuity.md)。地图补缺PR #66已按授权合并，组合验收4409项pytest、22项unittest及Ruff/Node通过，10104文件无漂移；上述单主题通过数不代替组合验收。M2–M4的合成工程验证可并行推进。树身份与有效视野按具体能力保留门禁，不阻塞独立来源、解析准备和其他事实功能。新的训练目标、收益权衡、跨版本训练与新独立验收数据仍须明确研究决定。

首批41条机制证据已只读核对：18条解释文字差异，22条建议限定范围缩窄，力丸背刺1条因敏捷基数变化保留阻断。[严格审阅接口](mechanics-review-consumer.md)现已完成，r1实际发布、严格读回及1732文件复验通过；98专项、137浏览器检查、全量4507项pytest与22项unittest等通过，10115文件无漂移。原427条队列与正式准入不变，下一项为本批外386条工程项；新主题PR尚未合并。

事实报告[PR #67](https://github.com/xrfc/dota2-timing/pull/67)已完成r2、全量与真实Chrome验收；阶段索引[PR #68](https://github.com/xrfc/dota2-timing/pull/68)、首批41条严格接口[PR #69](https://github.com/xrfc/dota2-timing/pull/69)、第二批21条参数复核[PR #70](https://github.com/xrfc/dota2-timing/pull/70)均已保存，尚未合并。各独立分支验收不冒称组合结果。

按用户最新要求已完成[剩余318条全覆盖](mechanics-review-completion.md)：104主体分为第5批79行来源变化、第6批142行英雄/天赋范围、第7批97行交互及工程依赖，沿用[PR #71](https://github.com/xrfc/dota2-timing/pull/71)固定包接口。前四批109条与旧包保留；本轮三批与前序互斥，累计427条、未审阅0；53条来源变化、216条作用域上下文、49条明确缺口均有逐行解释和后续动作。五包CLI及独立交叉审查通过，全量4632项pytest、22项unittest及Ruff／格式／Node通过，10135文件无漂移。覆盖完成不等于准入或运行时兼容。原427生效工程队列、正式7.41f知识入口、26冻结来源及337场评分状态不变。

事实报告已推送为[PR #67](https://github.com/xrfc/dota2-timing/pull/67)，并接入#65/#66合并后的main；该PR仍未合并，其代码不在当前main内。固定提交`cdc6b61e3079d2be439b9ad75a4518af398a1112`已完成r2全量回归及真实Windows Chrome验收：262项交互断言通过，22张截图中8张经助手视觉核对；修复手机宽度下的溢出与刻度缩小。3份事实JSON保持不变，未声称用户人工体验验收。本地入口为 `reports/patch742a-fact-report-20261201/r2/index.html`，详见[固定验收摘要](https://github.com/xrfc/dota2-timing/blob/cdc6b61e3079d2be439b9ad75a4518af398a1112/docs/acceptance/replay-facts-browser-20261201.json)。

7.42候选2496可用／700排除／96未准入，用户批准仍8行。6999原生2394树与6989地图XYZ双射已核验；6993全表兼容仍未认证，不重复采集6999。[昼夜/viewer](viewer-wire-and-tree-identity.md)与[树身份局限](tree-identity-crossbuild-audit.md)保留各自证据等级。

26个冻结来源、原337场评分状态、旧身份包及三份原始玩家报告保持原字节。VPK复验修复为独立[PR #73](https://github.com/xrfc/dota2-timing/pull/73)，不计入本主题验收。[历史集成总结](integration-closeout-2026-11-28.md) · [架构](architecture.md) · [文档索引](README.md)。

本次文档核查与[阶段总结索引](stage-summaries.md)已补齐近期六阶段导航和[三场回归总结](replay742a-regression.md)，并纠正旧流程指引；浏览器验收以#67实际运行证据为准；首批41条[机制审阅](patch742a-mechanics-continuity.md#2026-12-01阶段总结首批41条证据审阅)已完成证据准备：18来源解释、22范围建议、1保留阻断；后续[PR #69](https://github.com/xrfc/dota2-timing/pull/69)已完成严格消费者、实际发布/读回、137项Chrome检查和独立对账，[严格接口阶段总结](https://github.com/xrfc/dota2-timing/blob/40faea55b145270a7b7720575f0745d66b057aad/docs/mechanics-review-consumer.md)记录全部验收。首批之后的386条由下述第二批继续推进，原427生效队列及正式准入未改；该PR尚未合并。

[架构](architecture.md) · [文档索引](README.md) · [机制准入](mechanics-evidence-admission.md)。现有8场可继续工程核验；26个冻结来源、原337场评分状态及正式7.41f知识入口保持原有边界。

2026-12-02当前接续：前阶段已累计审阅427条、未审阅0，固定证据在[PR #71](https://github.com/xrfc/dota2-timing/pull/71)，尚未合并。本轮按用户要求推进[49条优先补证与前批遗留](mechanics-followup.md)，逐行筛查前四批109条后将具体问题与原始来源绑定，形成候选修订和最小运行对照；49条加前批48条，共97行/41主体已形成来源补证和修订候选、63个未执行对照；1739文件实际复验及95专项通过，串行全量4504项pytest、22项unittest及Ruff／格式／Node通过，10117文件前后无漂移。原427生效队列、正式7.41f入口和历史批准保留。

第二批参数证据已在[PR #70](https://github.com/xrfc/dota2-timing/pull/70)完成：6技能21条，24完整API对象、12KV定义及官方说明逐项对账，原条件与阻断保留；[第二批参数阶段总结](https://github.com/xrfc/dota2-timing/blob/7836c51723e6452b5789d16bbd887fd2de77e55a/docs/mechanics-parameter-review.md)。累计审阅覆盖62条，第二批完成时未覆盖365条，已由下述第三批接续；正式准入不变。本分支仅记录固定提交，不包含该主题实现。

第三批固定审阅包已在[PR #71](https://github.com/xrfc/dota2-timing/pull/71)完成：8主体20条直接参数，完整来源复验与独立审计通过，成长项API覆盖缺口和单条冰眼旧引文冲突保留；[第三批固定包总结](https://github.com/xrfc/dota2-timing/blob/d97174cc16958c217d922716c071af46eec548a8/docs/mechanics-review-packet.md)。第三批完成时累计覆盖82条，未覆盖345条，已由下述第四批接续；原427生效队列与正式准入不变，本分支仅引用固定提交。

第四批在同一[PR #71](https://github.com/xrfc/dota2-timing/pull/71)完成7主体27条，复用固定包验证器，第三批包字节不变；[第四批固定包总结](https://github.com/xrfc/dota2-timing/blob/c579221a170d6997cff867b7a1f9f6cd09c24c45/docs/mechanics-review-packet-batch4.md)及[第四批验收](https://github.com/xrfc/dota2-timing/blob/c579221a170d6997cff867b7a1f9f6cd09c24c45/docs/acceptance/mechanics-review-packet-batch4-20261202.json)记录双包完整复验、独立审阅与全量验收。第四批完成时累计覆盖109条、尚余318条，已由下述第5–7批接续；保留形态/神杖条件、战斗专注两条历史引文冲突和旧批准边界，原427生效队列不变。本分支仅引用固定提交。

前阶段：剩余318条已全部完成来源与语义复核，累计427／未审阅0。第5–7批为79／142／97行、共104主体，53来源变化、216作用域上下文、49明确缺口；见[全部复核阶段总结](https://github.com/xrfc/dota2-timing/blob/f10b46048a6d195264fe4ea24167d90af88f7be5/docs/mechanics-review-completion.md)、[固定验收](https://github.com/xrfc/dota2-timing/blob/f10b46048a6d195264fe4ea24167d90af88f7be5/docs/acceptance/mechanics-review-completion-20261202.json)及[49条优先补证清单](https://github.com/xrfc/dota2-timing/blob/f10b46048a6d195264fe4ea24167d90af88f7be5/knowledge/mechanics/reviews/patch742a-completion-20261202/followups-r2.json)。五包CLI、独立审查及4632项pytest等全量通过，原427生效队列、71补证、25既有裁决、正式7.41f入口和26冻结来源不变。本分支只引用[PR #71](https://github.com/xrfc/dota2-timing/pull/71)固定提交`f10b46048a6d195264fe4ea24167d90af88f7be5`，尚未合并，不代表运行时兼容。该项已由下述优先补证阶段接续。

当前：[PR #72](https://github.com/xrfc/dota2-timing/pull/72)已完成49条优先缺口＋48条前批遗留的静态补证，97行/41主体、63个未执行对照，见[机制补证阶段总结](https://github.com/xrfc/dota2-timing/blob/2f1266500cea3b3dad48e483996a851f5454ed8f/docs/mechanics-followup.md)及[41主体与63对照](https://github.com/xrfc/dota2-timing/blob/2f1266500cea3b3dad48e483996a851f5454ed8f/docs/reviews/mechanics-followup-20261202.md)。前四批109条均筛查，其余61条不另立问题仍保留门禁。1739文件CLI、独立审查及4504项pytest等通过，10117文件无漂移，见[固定验收](https://github.com/xrfc/dota2-timing/blob/2f1266500cea3b3dad48e483996a851f5454ed8f/docs/acceptance/mechanics-followup-20261202.json)。候选未自动改旧事实，原427生效队列及正式7.41f入口保持；数字身份与运行交互仍待证，本分支仅引用固定提交。
